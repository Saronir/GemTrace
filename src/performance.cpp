#include "measurement.hpp"
#include "gemtrace/performance.hpp"
#include "gemtrace/spectrum.hpp"
#include "camera.hpp"
#include "probe.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <stdexcept>
#include <vector>

namespace gemtrace {
double detector_pitch(double fov, int height) {
    if (!(height>0 && fov>0 && fov<180)) throw std::invalid_argument("Bad detector geometry");
    return 2*std::atan(std::tan(radians(fov)*.5)/height)/radians(1./60);
}

namespace {
std::vector<double> detector_kernel(const RenderResult& film,double fov,double fwhm) {
    if(fwhm==0) return {};
    const int w=film.width,h=film.height;
    if (!(fwhm>0 && fwhm<=600 && w>0 && h>0 && film.linear_rgb.size()==std::size_t(w)*h))
        throw std::invalid_argument("Expected a full image and detector FWHM in 0..600 arcmin");
    // Convert angular FWHM at the optical axis to a width on the tangent plane.
    const double px=2*std::tan(radians(fwhm/120))/(2*std::tan(radians(fov)*.5)/h);
    const double sigma=px/std::sqrt(8*std::log(2.));
    if (!(sigma<=64)) throw std::invalid_argument("PSF exceeds 64 pixel sigma. Increase field of view or reduce blur.");
    if (sigma<1e-6) return {};
    const int radius=int(std::ceil(4*sigma));
    std::vector<double> kernel;
    double total=0;
    for (int d=-radius;d<=radius;++d) {
        const double a=std::sqrt(2.)*sigma;
        const double weight=.5*(std::erf((d+.5)/a)-std::erf((d-.5)/a));
        kernel.push_back(weight); total+=weight;
    }
    for (auto& k:kernel) k/=total;
    return kernel;
}
} // namespace

void apply_detector(RenderResult& film,double fov,double fwhm) {
    const auto kernel=detector_kernel(film,fov,fwhm);
    if(kernel.empty()) return;
    const int w=film.width,h=film.height,radius=int(kernel.size()/2);
    // Linear RGB and XYZ commute with this achromatic operator. Include real
    // background pixels. Replicate only beyond the boundary of the full film.
    std::vector<Vec3> temp(film.linear_rgb.size());
    for (int axis=0;axis<2;++axis) {
        for (int y=0;y<h;++y) for(int x=0;x<w;++x) {
            Vec3 signal{};
            for(int d=-radius;d<=radius;++d) {
                const int j=std::clamp(y+axis*d,0,h-1)*w+std::clamp(x+(1-axis)*d,0,w-1);
                signal+=film.linear_rgb[j]*kernel[d+radius];
            }
            temp[std::size_t(y)*w+x]=signal;
        }
        film.linear_rgb.swap(temp);
    }
}

DirectionalSample trace_directional(const Bvh& bvh,Ray ray,double n,double sigma,
                                    double epsilon,int max_depth,bool window_only) {
    return detail::trace_probe(bvh,ray,n,sigma,epsilon,max_depth,window_only,[](Vec3,double){});
}
namespace {
struct LuminanceStats {
    double contrast=0, extinction=0, p10=0;
};
LuminanceStats summarize(std::vector<double>& ys,double mean) {
    std::sort(ys.begin(),ys.end());
    const auto lo=ys[(ys.size()-1)/10], hi=ys[(ys.size()-1)*9/10];
    const auto dark=std::count_if(ys.begin(),ys.end(),[&](double y){return y<=mean*.1;});
    return {hi+lo>0 ? (hi-lo)/(hi+lo) : 0, double(dark)/ys.size(), lo};
}
void check_render(const RenderResult& r,Performance& m) {
    const auto& s=r.stats;
    if(s.medium_errors||s.escaped+s.absorbed+s.depth_terminated+s.roulette_terminated!=s.paths)
        throw std::runtime_error("Invalid analysis path accounting");
    m.paths+=s.paths;
    m.surface_hits+=s.surface_hits;
    m.tir_events+=s.tir_events;
    m.roulette_terminated+=s.roulette_terminated;
    m.render_seconds+=s.seconds;
    m.depth_terminated+=s.depth_terminated;
    m.replayed_pixels+=s.replayed_pixels;
    m.float_medium_errors+=s.float_medium_errors;
}
// The inner product of a blurred film and an interior mask equals the
// inner product of the input film and the transpose-filtered mask. With
// replicated edges the transpose must scatter into clamped coordinates.
std::vector<double> detector_mass(const RenderResult& film,const std::vector<bool>& mask,
                                  double fov,double fwhm) {
    std::vector<double> mass(mask.begin(),mask.end());
    const auto kernel=detector_kernel(film,fov,fwhm);
    if(kernel.empty())return mass;
    const int w=film.width,h=film.height,radius=int(kernel.size()/2);
    std::vector<double> temp(mask.size());
    for(int axis=1;axis>=0;--axis) {
        std::fill(temp.begin(),temp.end(),0.);
        for(int y=0;y<h;++y)for(int x=0;x<w;++x) {
            const double a=mass[y*w+x];
            if(!a)continue;
            for(int d=-radius;d<=radius;++d) {
                const int j=std::clamp(y+axis*d,0,h-1)*w+std::clamp(x+(1-axis)*d,0,w-1);
                temp[j]+=a*kernel[d+radius];
            }
        }
        mass.swap(temp);
    }
    return mass;
}

// Exact deletion of the single largest contributor to the measured Y sum.
// Only the copy in out.omitted changes. All captured signals remain native.
void measure_influence(Measurement& out, const RenderResult& reference,
                       const std::vector<bool>& mask,double fov,double fwhm) {
    const auto& film=out.beauty;
    const auto& m=out.metrics;
    const auto mass=detector_mass(film,mask,fov,fwhm);
    std::size_t best=0;
    double peak=-1, squares=0;
    for(std::size_t i=0;i<mass.size();++i)if(mass[i]>0) {
        const auto& r=film.leaders.at(i);
        const double y=mass[i]*r.peak_y;
        if(y>peak) {peak=y;best=i;}
        squares+=mass[i]*mass[i]*r.squared_y;
    }
    const auto& path=film.leaders[best];
    auto& d=out.influence.emplace();
    d.x=int(best%film.width); d.y=int(best/film.width);
    d.sample=path.sample; d.hits=path.hits; d.tir=path.tir;
    d.wavelength_nm=path.wavelength_nm; d.path_mm=path.path_mm;
    d.inverse_survival=path.inverse_survival;
    d.interior_pixels=m.interior_pixels;
    const double total=m.brightness*m.interior_pixels;
    if(total>0) {
        d.share=peak/total;
        d.squared_share_sum=squares/(total*total);
        d.effective_paths=1/d.squared_share_sum;
    }
    if(!(peak>=0 && d.share<=1+1e-9 && d.squared_share_sum<=1+1e-9 &&
         std::isfinite(d.effective_paths) && std::isfinite(d.inverse_survival)))
        throw std::runtime_error("Invalid path concentration");

    auto& omitted=out.omitted;
    omitted.linear_rgb[best]=path.omitted_rgb;
    apply_detector(omitted,fov,fwhm);
    double sum=0,fire=0,weight=0;
    for(std::size_t i=0;i<mask.size();++i)if(mask[i]) {
        const auto a=detail::xyz(omitted.linear_rgb[i]);
        const auto f=detail::xyz(reference.linear_rgb[i]);
        const double w=std::max(0.,std::min(a.y,f.y));
        sum+=std::max(0.,a.y);
        fire+=w*length(detail::uv(a)-detail::uv(f)); weight+=w;
    }
    d.omitted_fire=weight>0 ? fire/weight : 0;
    d.omitted_brightness=sum/m.interior_pixels;
    if(!std::isfinite(d.omitted_fire)||!std::isfinite(sum)||
       std::abs(total-sum-peak)>1e-9*std::max(1.,total))
        throw std::runtime_error("Single-path omission failed brightness closure");
    std::size_t dark=0;
    for(std::size_t i=0;i<mask.size();++i)if(mask[i]) {
        const double a=std::max(0.,detail::xyz(film.linear_rgb[i]).y);
        const double b=std::max(0.,detail::xyz(omitted.linear_rgb[i]).y);
        const bool below=b<=.1*d.omitted_brightness;
        dark+=below;
        d.changed_pixels+=a!=b;
        d.dark_flips+=below!=(a<=.1*m.brightness);
    }
    d.omitted_extinction=double(dark)/m.interior_pixels;
    // Avoid retaining diagnostics for every source pixel in the centre film.
    std::vector<PixelInfluence>().swap(out.beauty.leaders);
}
void add_sample(WindowView& view, const DirectionalSample& s) {
    if(!s.hit) return;
    ++view.hits;
    view.direct+=s.direct;
    view.table_hits+=s.table;
    view.table_direct+=s.table&&s.direct;
}
void directional(const Mesh& mesh,const Material& material,const RenderConfig& c,
                 const ProbeSettings& settings,Measurement& out,std::vector<bool>& mask,bool sweep) {
    const Bvh bvh(mesh);
    const auto [eps,n,sigma]=detail::probe_optics(mesh,material,c,settings);
    auto& m=out.metrics;
    const int grid=settings.grid;
    const double subpixel_weight=1./(grid*grid);
    m.probe_grid=grid;
    m.view.yaw=c.yaw_deg;
    m.view.elevation=c.elevation_deg;
    const detail::Camera camera(mesh,c);
    for(auto* img:{&out.window,&out.paths}) {
        img->width=c.width; img->height=c.height;
        img->linear_rgb.resize(std::size_t(c.width)*c.height);
    }
    // All four corners must intersect. A convex silhouette then covers the
    // whole pixel, excluding antialiased background from the spectral metrics.
    std::vector<bool> last(c.width+1),now(c.width+1);
    for(int y=0;y<=c.height;++y) {
        for(int x=0;x<=c.width;++x) {
            Hit h;
            now[x]=bvh.intersect(camera.ray(x,y,c.width,c.height),eps*.1,infinity,h);
            if(!y||!x) continue;
            const auto i=std::size_t(y-1)*c.width+(x-1);
            mask[i]=now[x]&&now[x-1]&&last[x]&&last[x-1];
            for(int u=0;u<grid;++u) for(int v=0;v<grid;++v) {
                const auto ray=camera.ray(x-(u+.5)/grid,y-(v+.5)/grid,c.width,c.height);
                const auto s=trace_directional(bvh,ray,n,sigma,eps,c.max_depth);
                if(!s.hit) continue;
                add_sample(m.view,s);
                m.upper+=s.upper; m.lower+=s.lower; m.glare+=s.glare;
                m.absorbed+=s.absorbed; m.residual+=s.residual;
                out.paths.linear_rgb[i]+=Vec3{s.lower,s.upper,s.glare}*subpixel_weight;
                out.window.linear_rgb[i]+=detail::window_colour(s)*subpixel_weight;
            }
        }
        last.swap(now);
    }
    if(!m.view.hits) throw std::runtime_error("No projected stone samples");
    for(auto* x:{&m.upper,&m.lower,&m.glare,&m.absorbed,&m.residual}) *x/=m.view.hits;
    if(!sweep)return;
    // Sweep covers near-normal incidence and four azimuths at one tilt.
    // Use the same deterministic grid, without following reflections.
    for(int i=0;i<5;++i) {
        auto cc=c;
        cc.elevation_deg=i==0 ? 89.9 : 90-settings.tilt_deg;
        cc.yaw_deg=std::remainder(c.yaw_deg+90*std::max(0,i-1),360.);
        auto& v=m.sweep[i];
        v.yaw=cc.yaw_deg; v.elevation=cc.elevation_deg;
        const detail::Camera angled(mesh,cc);
        for(int y=0;y<cc.height*grid;++y) for(int x=0;x<cc.width*grid;++x) {
            auto ray=angled.ray((x+.5)/grid,(y+.5)/grid,cc.width,cc.height);
            add_sample(v,trace_directional(bvh,ray,n,sigma,eps,c.max_depth,true));
        }
        if(!v.hits) throw std::runtime_error("No tilt samples");
        m.worst_window=std::max(m.worst_window,v.window());
    }
}
} // namespace
Measurement detail::measure_view(const Mesh& mesh,const Material& material,const RenderConfig& c,
                    const ProbeSettings& settings,const std::function<void(int)>& progress,
                    std::vector<bool>& mask,bool sweep,const Performance* cached,RenderResult* frozen_out) {
    using Clock=std::chrono::steady_clock;
    const auto start=Clock::now();
    validate_render_config(c);
    if(c.mode!="beauty")throw std::invalid_argument("Analysis requires beauty mode");
    if(c.width<12||c.height<12||c.width>1024||c.height>1024||c.spp<8||c.spp%c.packet_size)
        throw std::invalid_argument("Analysis needs 12..1024 pixels per side and at least 8 spp in whole packets");
    if(settings.grid!=2&&settings.grid!=4&&settings.grid!=8)
        throw std::invalid_argument("Use a directional grid of 2, 4 or 8 samples per axis");
    if(!(settings.wavelength_nm>=380&&settings.wavelength_nm<=780&&
         settings.tilt_deg>=.1&&settings.tilt_deg<=60&&
         settings.rotation_deg>=0&&settings.rotation_deg<=180))
        throw std::invalid_argument("Use a 380..780 nm probe, 0.1..60 degree tilt and 0..180 degree light turn");
    Measurement out;
    auto& m=out.metrics;
    const bool paired=c.fluorescence.enabled();
    const int span=paired ? 20 : 27;
    auto pass=[&](RenderConfig rc,int base) {
        if(base) rc.influence=false;
        auto r=render(mesh,material,rc,[&](int p){if(progress)progress(base+p*span/100);});
        check_render(r,m);
        if(rc.influence) {
            out.omitted.width=r.width; out.omitted.height=r.height;
            out.omitted.linear_rgb=r.linear_rgb;
        }
        apply_detector(r,rc.fov_deg,settings.detector_fwhm);
        if(base&&(r.backend!=out.beauty.backend||r.precision!=out.beauty.precision||r.device_id!=out.beauty.device_id))
            throw std::runtime_error("Compute device changed during analysis");
        return r;
    };
    out.beauty=pass(c,0);
    auto rotated=c, frozen=c;
    rotated.light_rotation_deg=std::remainder(c.light_rotation_deg+settings.rotation_deg,360.);
    frozen.dispersion_scale=0;
    const bool moves=settings.rotation_deg!=0 && c.light!="uniform" && c.light!="dark-field";
    RenderResult shifted,reference;
    if(moves) shifted=pass(rotated,span);
    if(c.dispersion_scale!=0) reference=pass(frozen,span*2);
    if(paired) {
        auto off=c;
        off.fluorescence.uv_power=0; // retain passive attenuation and visible light
        out.uv_off=pass(off,span*3);
        auto& glow=out.emission;
        glow.width=c.width;
        glow.height=c.height;
        glow.linear_rgb.resize(out.beauty.linear_rgb.size());
        for(std::size_t i=0;i<glow.linear_rgb.size();++i)
            glow.linear_rgb[i]=out.beauty.linear_rgb[i]-out.uv_off.linear_rgb[i];
    }
    if(progress)progress(81);
    // The scalar passive probe and silhouette do not depend on the source rig.
    if(cached) {
        m.probe_grid=cached->probe_grid;
        m.view=cached->view; m.sweep=cached->sweep; m.worst_window=cached->worst_window;
        m.upper=cached->upper; m.lower=cached->lower; m.glare=cached->glare;
        m.absorbed=cached->absorbed; m.residual=cached->residual;
    } else {
        mask.resize(out.beauty.linear_rgb.size());
        directional(mesh,material,c,settings,out,mask,sweep);
    }
    std::vector<double> ys,off_ys;
    Vec3 off_sum{};
    double off_y_sum=0;
    double sum=0,change=0,pair_sum=0,fire=0,fire_weight=0;
    for(std::size_t i=0;i<mask.size();++i) {
        if(!mask[i])continue;
        const auto a=xyz(out.beauty.linear_rgb[i]);
        const auto b=moves ? xyz(shifted.linear_rgb[i]) : a;
        const auto f=c.dispersion_scale!=0 ? xyz(reference.linear_rgb[i]) : a;
        if(!finite(a)||!finite(b)||!finite(f)) throw std::runtime_error("Nonfinite spectral measurement");
        const auto y=std::max(0.,a.y),other=std::max(0.,b.y);
        ys.push_back(y); sum+=y; m.mean_xyz+=a;
        if(paired) {
            const auto passive=xyz(out.uv_off.linear_rgb[i]);
            if(!finite(passive)) throw std::runtime_error("Nonfinite UV-off reference");
            off_sum+=passive;
            off_ys.push_back(std::max(0.,passive.y));
            off_y_sum+=off_ys.back();
        }
        change+=std::abs(y-other);
        pair_sum+=y+other;
        const auto weight=std::max(0.,std::min(y,f.y));
        fire+=weight*length(uv(a)-uv(f));
        fire_weight+=weight;
    }
    m.interior_pixels=ys.size();
    if(ys.empty()) throw std::invalid_argument("No interior pixels. Increase the analysis resolution.");
    m.mean_xyz=m.mean_xyz/double(ys.size());
    m.brightness=sum/ys.size();
    m.scintillation=pair_sum>0 ? change/pair_sum : 0;
    m.fire=fire_weight>0 ? fire/fire_weight : 0;
    m.chroma=sum>0 ? length(uv(m.mean_xyz)-uv(out.beauty.illuminant_white_xyz)) : 0;
    const auto lit=summarize(ys,m.brightness);
    m.contrast=lit.contrast;
    m.extinction=lit.extinction;
    if(c.influence) measure_influence(out,reference,mask,c.fov_deg,settings.detector_fwhm);
    if(paired) {
        const auto off_mean=off_sum/double(ys.size());
        // Match the main Y sum and division exactly, including the clamp.
        // Vec3 divides via a reciprocal, which can give a spurious tiny delta.
        const double off_y=off_y_sum/ys.size();
        const auto off=summarize(off_ys,off_y);
        m.fluorescence=FluorescenceComparison{
            off_y,off.contrast,off.extinction,
            m.brightness-off_y,m.contrast-off.contrast,m.extinction-off.extinction,
            lit.p10-off.p10,off_y>0&&m.brightness>0 ? length(uv(m.mean_xyz)-uv(off_mean)) : 0};
    }
    for(double x:{m.brightness,m.contrast,m.fire,m.scintillation,m.chroma,m.extinction,
                  m.upper,m.lower,m.glare,m.absorbed,m.residual})
        if(!std::isfinite(x))throw std::runtime_error("Nonfinite optical metric");
    m.seconds=std::chrono::duration<double>(Clock::now()-start).count();
    if(frozen_out) *frozen_out=std::move(reference);
    if(progress)progress(100);
    return out;
}

} // namespace gemtrace
