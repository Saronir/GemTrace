#include "measurement.hpp"
#include "camera.hpp"
#include "gemtrace/lighting.hpp"
#include <chrono>
#include <set>
#include <stdexcept>

namespace gemtrace {
using detail::xyz;
using detail::uv;

Transition compare_facets(const Signals& a,const Signals& b) {
    if(a.size()!=b.size()) throw std::invalid_argument("Facet topology changed during rocking");
    Transition result;
    double light=0,colour_weight=0,area=0;
    for(std::size_t i=0;i<a.size();++i) {
        const auto w=std::min(a[i].pixels,b[i].pixels);
        if(!w)continue; // hidden facets never contribute a false on/off event
        const auto l=a[i].xyz,r=b[i].xyz;
        const double y=std::max(0.,l.y),z=std::max(0.,r.y);
        ++result.matched;
        area+=w;
        const double delta=std::abs(y-z);
        result.motion+=w*delta;
        light+=w*(y+z);
        const double c=w*std::min(y,z);
        result.colour+=c*length(uv(l)-uv(r));
        colour_weight+=c;
        // A twofold change with a minimum absolute luminance excursion.
        if(delta>=.1 && std::max(y,z)>=2*std::min(y,z))result.flash_area+=w;
    }
    if(light>0)result.motion/=light;
    if(colour_weight>0)result.colour/=colour_weight;
    if(area>0)result.flash_area/=area;
    return result;
}

namespace {
struct FacetMap {
    std::vector<int> labels;
    std::size_t count=0;
    FacetMap(const Mesh& mesh,const Bvh& bvh,const RenderConfig& c,const std::vector<bool>& mask)
        : labels(mask.size(),-1) {
        const detail::Camera camera(mesh,c);
        const auto box=bounds(mesh);
        const double eps=length(box.hi-box.lo)*1e-9;
        for(int y=0;y<c.height;++y)for(int x=0;x<c.width;++x) {
            const std::size_t i=std::size_t(y)*c.width+x;
            if(!mask[i])continue;
            Hit h;
            if(!bvh.intersect(camera.ray(x+.5,y+.5,c.width,c.height),eps,infinity,h))
                throw std::runtime_error("Rocking interior pixel missed the stone");
            const auto id=mesh.facet_ids.empty()?h.triangle_index:mesh.facet_ids.at(h.triangle_index);
            if(id>mesh.triangles.size())throw std::invalid_argument("Expected compact facet IDs");
            labels[i]=int(id);
        }
        count=mesh.triangles.size()+1;
    }
    Signals read(const RenderResult& film) const {
        Signals signals(count);
        for(std::size_t i=0;i<labels.size();++i)if(labels[i]>=0) {
            auto& f=signals[labels[i]];
            f.xyz+=xyz(film.linear_rgb[i]);
            ++f.pixels;
        }
        for(auto& f:signals)if(f.pixels)f.xyz=f.xyz/double(f.pixels);
        return signals;
    }
    void save(int index,const FrameWriter& output,const RenderResult& film,
              const Signals& before,const Signals& now,bool reverse) const {
        RenderResult aligned,heat;
        aligned.width=heat.width=film.width;
        aligned.height=heat.height=film.height;
        heat.linear_rgb.resize(labels.size());
        aligned.linear_rgb.resize(labels.size());
        // Opposite azimuth reverses both camera axes. Undo that roll for playback.
        for(std::size_t i=0;i<labels.size();++i) {
            const auto j=reverse?labels.size()-1-i:i;
            aligned.linear_rgb[j]=film.linear_rgb[i];
            if(labels[i]<0)continue;
            const auto id=labels[i];
            heat.linear_rgb[j]={.025,.03,.04};
            if(before.empty()||!before[id].pixels)continue;
            const auto a=std::max(0.,before[id].xyz.y),b=std::max(0.,now[id].xyz.y);
            const auto delta=(b-a)/(.02+a+b);
            heat.linear_rgb[j]+=(delta>0?Vec3{1,.44,.08}:Vec3{.05,.4,1})*std::abs(delta);
        }
        output(index,aligned,heat);
    }
};

void accumulate(Performance& dst,const Performance& src,double w) {
    dst.mean_xyz+=src.mean_xyz*w;
    dst.upper+=w*src.upper; dst.lower+=w*src.lower; dst.glare+=w*src.glare;
    dst.absorbed+=w*src.absorbed; dst.residual+=w*src.residual;
    dst.brightness+=w*src.brightness; dst.fire+=w*src.fire; dst.contrast+=w*src.contrast;
    dst.extinction+=w*src.extinction; dst.scintillation+=w*src.scintillation; dst.chroma+=w*src.chroma;
    dst.worst_window=std::max({dst.worst_window,src.worst_window,src.view.window()});
    dst.paths+=src.paths; dst.depth_terminated+=src.depth_terminated;
    dst.surface_hits+=src.surface_hits; dst.tir_events+=src.tir_events;
    dst.roulette_terminated+=src.roulette_terminated;
    dst.render_seconds+=src.render_seconds;
    dst.replayed_pixels+=src.replayed_pixels; dst.float_medium_errors+=src.float_medium_errors;
    auto& r=*dst.rocking;
    r.min_return=std::min(r.min_return,src.upper);
    r.min_fire=std::min(r.min_fire,src.fire);
    r.min_brightness=std::min(r.min_brightness,src.brightness);
    r.max_extinction=std::max(r.max_extinction,src.extinction);
    if(src.fluorescence) {
        if(!dst.fluorescence)dst.fluorescence.emplace();
        auto& a=*dst.fluorescence;
        const auto& b=*src.fluorescence;
        a.uv_off_brightness+=w*b.uv_off_brightness; a.uv_off_contrast+=w*b.uv_off_contrast;
        a.uv_off_extinction+=w*b.uv_off_extinction; a.delta_y+=w*b.delta_y;
        a.delta_contrast+=w*b.delta_contrast; a.delta_extinction+=w*b.delta_extinction;
        a.dark_lift+=w*b.dark_lift; a.color_shift+=w*b.color_shift;
        r.max_contrast_loss=std::max(r.max_contrast_loss,-b.delta_contrast);
    }
}
} // namespace

Measurement measure(const Mesh& mesh,const Material& material,const RenderConfig& c,
                    const ProbeSettings& s,const std::function<void(int)>& progress,const FrameWriter& writer) {
    std::vector<bool> mask;
    if(s.frames<1||s.frames>33||s.frames%2==0||(s.axes!=1&&s.axes!=2)||(s.axes>1&&s.frames==1))
        throw std::invalid_argument("Use 1 or 3..33 odd frames and one or two axes for rocking");
    if(s.signal_writer && s.frames<3)
        throw std::invalid_argument("Linear signal export requires at least three rocking frames");
    if(c.influence && (s.frames<3||s.rotation_deg!=0||c.dispersion_scale==0))
        throw std::invalid_argument("Influence requires at least three rocking frames, --turn 0 and nonzero dispersion");
    if(!s.ensemble())return detail::measure_view(mesh,material,c,s,progress,mask,true);
    validate_render_config(c);
    if(s.frames>1&&(c.elevation_deg!=89.9||!(s.tilt_deg>=.1*(s.frames/2) && s.tilt_deg<=60)))
        throw std::invalid_argument("Rocking requires face-up elevation 89.9 and angular steps of at least 0.1 degree");
    const auto start=std::chrono::steady_clock::now();
    auto rigs=s.lights;
    if(rigs.empty())rigs.push_back(c.light);
    std::set<std::string> names;
    for(auto& rig:rigs) {
        if(!names.insert(rig).second)throw std::invalid_argument("Repeated light in --lights");
        auto check=c;check.light=rig;validate_lighting_config(check);
    }
    const int count=int(rigs.size())*s.frames*s.axes;
    const double w=1./count;
    const Bvh bvh(mesh);
    Measurement centre;
    Performance aggregate;
    auto& r=aggregate.rocking.emplace();
    r.frames=s.frames; r.axes=s.axes;
    int index=0;
    std::string backend,precision;
    int device=-1;
    for(int axis=0;axis<s.axes;++axis) {
        std::vector<Signals> previous(rigs.size());
        for(int i=0;i<s.frames;++i) {
            const int midpoint=s.frames/2;
            const double tilt=midpoint?s.tilt_deg*(i-midpoint)/midpoint:0;
            auto view=c;
            if(midpoint) {
                view.yaw_deg=std::remainder(c.yaw_deg+90*axis+(tilt<0?180:0),360.);
                view.elevation_deg=tilt==0?89.9:90-std::abs(tilt);
            }
            Performance cached;
            std::optional<FacetMap> facets;
            for(std::size_t k=0;k<rigs.size();++k,++index) {
                view.light=rigs[k];
                const bool reference=!axis && i==midpoint && !k;
                RenderResult frozen;
                auto pane=detail::measure_view(mesh,material,view,s,[&](int p){
                    if(progress)progress((index*100+p)/count);
                },mask,reference,k?&cached:nullptr,s.signal_writer?&frozen:nullptr);
                const auto& film=pane.beauty;
                if(!index){backend=film.backend;precision=film.precision;device=film.device_id;}
                if(backend!=film.backend||precision!=film.precision||device!=film.device_id)
                    throw std::runtime_error("Compute device changed within rocking study");
                const auto& m=pane.metrics;
                if(!k) {
                    cached=m;
                    facets.emplace(mesh,bvh,view,mask);
                }
                if(s.signal_writer) {
                    const auto& reference_rgb=view.dispersion_scale!=0?frozen.linear_rgb:film.linear_rgb;
                    for(std::size_t pixel=0;pixel<mask.size();++pixel)if(mask[pixel]) {
                        s.signal_writer(index,pixel,facets->labels[pixel],xyz(film.linear_rgb[pixel]),
                                        xyz(reference_rgb.at(pixel)));
                    }
                }
                auto signals=facets->read(film);
                Pane item{rigs[k],axis,i,tilt,view.yaw_deg,view.elevation_deg,
                          m.upper,m.view.window(),m.extinction,m.brightness,m.fire,m.scintillation,{},pane.influence};
                if(item.influence) {
                    if(i) item.influence->omitted_motion=compare_facets(previous[k],facets->read(pane.omitted)).motion;
                    pane.omitted={};
                    pane.influence.reset();
                }
                if(i) {
                    const auto delta=compare_facets(previous[k],signals);
                    if(!delta.matched)throw std::runtime_error("No shared facets. Increase resolution or use closer views");
                    item.change=delta;
                    r.motion+=delta.motion;r.colour+=delta.colour;r.flash_area+=delta.flash_area;
                    r.min_motion=std::min(r.min_motion,delta.motion);
                    ++r.transitions;
                }
                if(writer)facets->save(index,writer,film,previous[k],signals,tilt<0);
                previous[k]=std::move(signals);
                accumulate(aggregate,m,w);
                r.panes.push_back(item);
                if(reference)centre=std::move(pane);
            }
        }
    }
    if(r.transitions) {
        r.motion/=r.transitions;r.colour/=r.transitions;r.flash_area/=r.transitions;
    } else r.min_motion=0;
    aggregate.probe_grid=s.grid;
    aggregate.interior_pixels=centre.metrics.interior_pixels;
    aggregate.view=centre.metrics.view; aggregate.sweep=centre.metrics.sweep;
    aggregate.seconds=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();
    centre.metrics=std::move(aggregate);
    return centre;
}
} // namespace gemtrace
