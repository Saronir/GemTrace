#include "gemtrace/birefringence.hpp"
#include "sapphire.hpp"
#include "gemtrace/lighting.hpp"
#include "gemtrace/source_polarization.hpp"
#include "gemtrace/renderer.hpp"
#include <sstream>
#include <iomanip>
#include "gemtrace/spectrum.hpp"
#include <algorithm>
#include <atomic>
#include <chrono>
#include <exception>
#include <mutex>
#include <stdexcept>
#include <thread>

namespace gemtrace {
namespace {
struct CrystalCamera {
    Vec3 eye,forward,right,up;
    double tan_half=0,aspect=1;
    CrystalCamera(const Mesh& mesh,const RenderConfig& c) {
        const auto bb=bounds(mesh);const Vec3 center=(bb.lo+bb.hi)*.5;
        const double yaw=radians(c.yaw_deg),elevation=radians(c.elevation_deg);
        const Vec3 out{std::cos(elevation)*std::sin(yaw),std::sin(elevation),std::cos(elevation)*std::cos(yaw)};
        forward=-out;right=normalize(cross(forward,Vec3{0,1,0}));up=cross(right,forward);
        tan_half=std::tan(radians(c.fov_deg)*.5);aspect=static_cast<double>(c.width)/c.height;
        double distance=0;
        for(Vec3 v:mesh.vertices) {
            const auto p=v-center;
            distance=std::max(distance,dot(p,out)+1.14*std::max(std::abs(dot(p,right))/(tan_half*aspect),std::abs(dot(p,up))/tan_half));
        }
        eye=center+out*orbit_distance(distance,c);
    }
    Ray ray(double x,double y,const RenderConfig& c) const {
        return {eye,normalize(forward+right*((2*x/c.width-1)*aspect*tan_half)+up*((1-2*y/c.height)*tan_half))};
    }
};
void add_stats(RenderStats& a,const RenderStats& b) {
    a.paths+=b.paths;a.primary_hits+=b.primary_hits;a.surface_hits+=b.surface_hits;a.tir_events+=b.tir_events;
    a.escaped+=b.escaped;a.roulette_terminated+=b.roulette_terminated;a.depth_terminated+=b.depth_terminated;
    a.absorbed+=b.absorbed;a.medium_errors+=b.medium_errors;
    a.crystal_ordinary_segments+=b.crystal_ordinary_segments;
    a.crystal_extraordinary_segments+=b.crystal_extraordinary_segments;
    a.crystal_mode_conversions+=b.crystal_mode_conversions;
}
double source_response(const crystal::Wave& wave,const lighting::Environment<double>& environment,
                       const lighting::SourcePolarizer<double>& filter,double camera_factor) {
    const auto d=wave.direction;
    const gpu::Vec3<double> backward{d.x,d.y,d.z};
    const auto source=filter.stokes(backward);
    const auto b1=gpu::stokes_basis(-backward),b2=gpu::cross(-backward,b1);
    const auto a=crystal::dot(wave.electric,Vec3{b1.x,b1.y,b1.z});
    const auto b=crystal::dot(wave.electric,Vec3{b2.x,b2.y,b2.z});
    const auto correlation=a*std::conj(b);
    // Lorentz reciprocity: the reverse E field is transposed against the
    // physical source coherency matrix. Hence the V term has the minus sign.
    const double response=.5*(source.i*(std::norm(a)+std::norm(b))+
        source.q*(std::norm(a)-std::norm(b))+2*source.u*correlation.real()-2*source.v*correlation.imag());
    if(!std::isfinite(response)||response < -1e-12) throw std::runtime_error("Nonphysical crystal source polarization response");
    return camera_factor*std::max(0.0,response)*environment.radiance(backward);
}
double crystal_path(Ray ray,const Bvh& bvh,const crystal::Medium& medium,PrincipalAbsorption absorption,
                    const lighting::Environment<double>& environment,const lighting::SourcePolarizer<double>& filter,
                    const sapphire::Crystal* art,double blue,
                    const RenderConfig& c,Vec3 camera_right,double epsilon,Rng& rng,RenderStats& stats) {
    // A camera without an analyzer sums two orthogonal detection channels.
    // Sampling either with probability 1/2 yields camera_factor=2. A linear
    // analyzer detects only its chosen channel and keeps camera_factor=1.
    const Vec3 physical=-ray.direction;
    Vec3 horizontal=normalize(camera_right-physical*dot(physical,camera_right));
    const Vec3 vertical=cross(physical,horizontal);
    const double angle=c.analyzer_enabled ? radians(c.analyzer_angle_deg) : (rng.uniform()<.5 ? 0 : pi*.5);
    auto wave=crystal::isotropic_wave(ray.direction,crystal::field(horizontal*std::cos(angle)+vertical*std::sin(angle)));
    const double camera_factor=c.analyzer_enabled ? 1 : 2;
    const crystal::Medium air;
    bool inside=false;
    double weight=1,radiance=0;
    for(int depth=0;depth<c.max_depth;++depth) {
        Hit hit;
        if(!bvh.intersect(ray,epsilon*.1,infinity,hit)) {
            if(inside) {++stats.medium_errors;return radiance;}
            ++stats.escaped;
            // A dark studio matte on camera misses only. Transmitted and
            // reflected paths still see the full, bright environment.
            if(depth==0&&c.background=="backlit")
                return .006*camera_factor*.5*(c.source_polarizer_enabled?.5:1.);
            return radiance+weight*source_response(wave,environment,filter,camera_factor);
        }
        ++stats.surface_hits;
        if(depth==0) {++stats.primary_hits;}
        if(hit.front_face==inside) {++stats.medium_errors;return radiance;}
        if(inside) {
            if(wave.mode==crystal::Mode::Ordinary)++stats.crystal_ordinary_segments;
            if(wave.mode==crystal::Mode::Extraordinary)++stats.crystal_extraordinary_segments;
            const double alpha=crystal::segment_absorption(wave,medium.axis,
                                                           absorption.perpendicular,absorption.parallel);
            if(art)art->travel(ray,hit.t,alpha,blue,weight,radiance);
            else weight*=std::exp(-alpha*hit.t);
            if(weight==0) {++stats.absorbed;return radiance;}
        }
        const Vec3 normal=inside ? hit.outward_normal : -hit.outward_normal;
        crystal::BoundaryResult boundary;
        try {boundary=crystal::scatter_boundary(wave,normal,inside?medium:air,inside?air:medium);}
        catch(const std::exception& e) {
            throw std::runtime_error(std::string(e.what())+" [depth="+std::to_string(depth)+", inside="+(inside?"true":"false")+"]");
        }
        if(inside&&boundary.transmitted_power==0) ++stats.tir_events;
        double available=boundary.power_sum;
        if(depth==0) {
            // Convex first-surface reflection escapes immediately. Evaluate it
            // directly and sample only the genuinely split transmitted rays.
            for(int j=0;j<boundary.count;++j) if(!boundary.branches[j].transmission) {
                const auto& b=boundary.branches[j];
                radiance+=weight*b.power*source_response(b.wave,environment,filter,camera_factor);
            }
            available=boundary.transmitted_power;
        }
        if(!(available>0)) {++stats.escaped;return radiance;}
        const double pick=rng.uniform()*available;
        double cumulative=0;const crystal::Branch* chosen=nullptr;
        for(int j=0;j<boundary.count;++j) {
            const auto& b=boundary.branches[j];
            if(depth==0&&!b.transmission)continue;
            cumulative+=b.power;chosen=&b;
            if(pick<cumulative)break;
        }
        if(!chosen) throw std::runtime_error("Crystal boundary produced no selectable branch");
        weight*=available;
        if(inside&&!chosen->transmission&&
           ((wave.mode==crystal::Mode::Ordinary&&chosen->wave.mode==crystal::Mode::Extraordinary)||
            (wave.mode==crystal::Mode::Extraordinary&&chosen->wave.mode==crystal::Mode::Ordinary)))
            ++stats.crystal_mode_conversions;
        if(chosen->transmission)inside=!inside;
        wave=chosen->wave;
        // Geometric rays follow energy, not the extraordinary wave normal.
        // Offset toward the known new medium, including near tangencies.
        ray={hit.position+hit.outward_normal*(inside?-epsilon:epsilon),wave.direction};
        if(depth>=8) {
            const double survival=std::clamp(weight,.05,.95);
            if(rng.uniform()>=survival) {++stats.roulette_terminated;return radiance;}
            weight/=survival;
        }
    }
    ++stats.depth_terminated;return radiance;
}
} // namespace

RenderResult render_crystal_cpu(const Mesh& mesh,const Material& material,const RenderConfig& c,
                               const std::function<void(int)>& progress) {
    validate_render_config(c);
    if(c.birefringence!="uniaxial"||!material.is_uniaxial())
        throw std::invalid_argument("Uniaxial transport requires an enabled paired-index material");
    if(c.backend=="hip"||c.precision=="float"||c.device>=0)
        throw std::invalid_argument("Experimental uniaxial transport requires CPU double and automatic device selection");
    if(!c.polarization||c.mode!="beauty")
        throw std::invalid_argument("Experimental uniaxial transport requires polarized beauty rendering");
    if(c.pleochroism=="on" && !material.is_pleochroic())
        throw std::invalid_argument("Pleochroism requires --material pink-sapphire or tourmaline");
    if((c.trans_zoning||c.silk>0)&&material.polarized_profile!=PolarizedProfile::PinkSapphire)
        throw std::invalid_argument("Use --material pink-sapphire for zoning or rutile silk");
    validate_mesh(mesh);
    const auto begin=std::chrono::steady_clock::now();
    const Bvh bvh(mesh);const CrystalCamera camera(mesh,c);
    const auto environment=make_lighting(c);const auto filter=make_source_polarizer(c);
    const auto illuminant=illuminant_for_config(c);
    const double normalization=cie_y_integral()/photopic_integral(illuminant);
    const double wavelength_weight=400/cie_y_integral();
    const double no_ref=material.ior_ordinary(550),ne_ref=material.ior_extraordinary(550);
    const double ay=radians(c.optic_axis_yaw_deg),ae=radians(c.optic_axis_elevation_deg);
    const Vec3 axis=normalize(Vec3{std::cos(ae)*std::sin(ay),std::sin(ae),std::cos(ae)*std::cos(ay)});
    const auto bb=bounds(mesh);const double epsilon=length(bb.hi-bb.lo)*1e-8;
    std::optional<sapphire::Crystal> art;
    if(c.trans_zoning||c.silk>0) {
        const double filter_power=(c.analyzer_enabled?.5:1.)*(c.source_polarizer_enabled?.5:1.);
        art.emplace(bb,axis,ay,c.trans_zoning,c.silk,environment,filter_power);
    }
    RenderResult result;result.width=c.width;result.height=c.height;result.backend="cpu";result.precision="double";
    result.backend_message="Experimental incoherent uniaxial transport on CPU double";
    result.illuminant_name=illuminant.name;result.illuminant_description=illuminant.description;
    result.illuminant_white_xyz=source_white_xyz(illuminant);
    result.linear_rgb.resize(static_cast<std::size_t>(c.width)*c.height);
    const int thread_count=std::min(c.height,c.threads?c.threads:static_cast<int>(std::max(1u,std::thread::hardware_concurrency())));
    std::atomic<int> next_row{0},completed{0};std::atomic<bool> failed{false};
    std::mutex mutex;std::exception_ptr error;int reported=-1;
    std::vector<std::thread> workers;
    const auto worker=[&]() {
        RenderStats local;
        try {
            int y;
            while(!failed&&(y=next_row.fetch_add(1))<c.height) {
                for(int x=0;x<c.width;++x) {
                    const auto index=static_cast<std::size_t>(y)*c.width+x;
                    Rng rng(c.seed+UINT64_C(0xd1b54a32d192ed03)*(index+1));Vec3 sum{};
                    for(int base=0;base<c.spp;) {
                        const int group=std::min(8,c.spp-base);
                        const double shift=group==8 ? (base/8+rng.uniform())/(c.spp/8) : rng.uniform();
                        const double jitter_y=rng.uniform(),jitter_x=rng.uniform();
                        const Ray ray=camera.ray(x+jitter_x,y+jitter_y,c);
                        const auto packet_seed=rng.next();
                        for(int lane=0;lane<group;++lane) {
                            const double wavelength=380+400*(lane+shift)/group;
                            const double no=no_ref+c.dispersion_scale*(material.ior_ordinary(wavelength)-no_ref);
                            const double ne=ne_ref+c.dispersion_scale*(material.ior_extraordinary(wavelength)-ne_ref);
                            auto absorption=material.principal_absorption(wavelength);
                            if(c.pleochroism=="off") absorption.parallel=absorption.perpendicular;
                            absorption.perpendicular*=c.absorption_scale;
                            absorption.parallel*=c.absorption_scale;
                            const double source=normalization*illuminant.relative_power(wavelength);
                            if(!std::isfinite(no)||!std::isfinite(ne)||no<1||ne<1||
                               !std::isfinite(absorption.perpendicular)||absorption.perpendicular<0||
                               !std::isfinite(absorption.parallel)||absorption.parallel<0||
                               !std::isfinite(source)||source<0) throw std::invalid_argument("Invalid paired-index crystal spectrum");
                            ++local.paths;Rng path_rng(packet_seed);
                            double response;
                            try {response=crystal_path(ray,bvh,{no,ne,axis},absorption,environment,filter,
                                art?&*art:nullptr,c.trans_zoning?c.absorption_scale*sapphire::blue_loss(wavelength):0,
                                c,camera.right,epsilon,path_rng,local);}
                            catch(const std::exception& e) {
                                std::ostringstream message;
                                message<<std::setprecision(17)<<e.what()<<" [pixel="<<x<<","<<y<<" sample="<<base+lane<<" wavelength_nm="<<wavelength<<" seed="<<c.seed<<"]";
                                throw std::runtime_error(message.str());
                            }
                            if(!std::isfinite(response)||response<0) throw std::runtime_error("Invalid crystal radiance");
                            sum+=cie_xyz(wavelength)*(response*source*wavelength_weight);
                        }
                        base+=group;
                    }
                    const auto pixel=xyz_to_linear_srgb(sum/static_cast<double>(c.spp));
                    if(!finite(pixel))throw std::runtime_error("Nonfinite crystal film");
                    result.linear_rgb[index]=pixel;
                }
                const int done=completed.fetch_add(1)+1;
                if(progress) {
                    std::lock_guard<std::mutex> lock(mutex);const int percent=100*done/c.height;
                    if(percent>=reported+5||percent==100) {reported=percent;progress(percent);}
                }
            }
        } catch(...) {failed=true;std::lock_guard<std::mutex> lock(mutex);if(!error)error=std::current_exception();}
        std::lock_guard<std::mutex> lock(mutex);add_stats(result.stats,local);
    };
    try {for(int i=0;i<thread_count;++i)workers.emplace_back(worker);}
    catch(...) {failed=true;for(auto& worker_thread:workers)worker_thread.join();throw;}
    for(auto& worker_thread:workers)worker_thread.join();
    if(error)std::rethrow_exception(error);
    result.stats.seconds=std::chrono::duration<double>(std::chrono::steady_clock::now()-begin).count();
    result.stats.threads=thread_count;
    return result;
}
} // namespace gemtrace
