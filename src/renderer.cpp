#include "camera.hpp"
#include "measurement.hpp"
#include "gemtrace/sampling.hpp"
#include "gemtrace/renderer.hpp"
#include "gemtrace/lighting.hpp"
#include "gemtrace/source_polarization.hpp"
#include "gemtrace/spectrum.hpp"
#include "gemtrace/polarization.hpp"
#include <array>
#include <atomic>
#include <chrono>
#include <exception>
#include <mutex>
#include <stdexcept>
#include <thread>

namespace gemtrace {
Illuminant illuminant_for_config(const RenderConfig& c) {
    if(!c.illuminant_csv.empty()) {
        if(c.illuminant!="auto") throw std::invalid_argument("Choose --illuminant or --illuminant-csv");
        return load_illuminant_csv(c.illuminant_csv);
    }
    std::string name=c.illuminant;
    if(name=="auto") name=c.light=="warm" ? "a" :
        (c.light=="office" ? "office" : (c.light=="uniform" ? "e" : "d65"));
    return make_illuminant(name,c.temperature_kelvin);
}
namespace {
struct SpectralPoint { Vec3 xyz; double n=1, sigma=0, source=0, emission=0; };
class Environment {
public:
    explicit Environment(const RenderConfig& c) : lighting(make_lighting(c)),polarizer(make_source_polarizer(c)) {}
    double radiance(Vec3 direction) const {
        return lighting.radiance({direction.x,direction.y,direction.z});
    }
    Stokes incident(Vec3 direction) const {
        const auto value=polarizer.stokes({direction.x,direction.y,direction.z});
        return {value.i,value.q,value.u,value.v};
    }
private:
    lighting::Environment<double> lighting;
    lighting::SourcePolarizer<double> polarizer;
};
class SpectralLut {
public:
    SpectralLut(const Material& m,const RenderConfig& c,const Illuminant& source,const FluorescenceSource& glow)
        : material(m), config(c), illuminant(source) {
        normalization=cie_y_integral()/photopic_integral(source)*c.fluorescence.visible();
        const double nref=m.ior(550);
        for(int i=0;i<=400;++i) {
            const double w=380.0+i;
            const double n=nref+c.dispersion_scale*(m.ior(w)-nref);
            if(!std::isfinite(n)||n<1) throw std::invalid_argument("Dispersion scale produces an index below air or a nonfinite value");
            points[i]={cie_xyz(w),n,m.absorption(w)*c.absorption_scale+c.fluorescence.extinction(),
                       source.relative_power(w)*normalization,glow.emission[i]};
            if(!std::isfinite(points[i].sigma)||points[i].sigma<0) throw std::invalid_argument("Invalid absorption coefficient");
        }
    }
    SpectralPoint at(double wavelength) const {
        double x=std::clamp(wavelength-380.0,0.0,400.0);
        int i=std::min(399,static_cast<int>(x));
        double t=x-i;
        const auto& a=points[i]; const auto& b=points[i+1];
        SpectralPoint result{a.xyz*(1-t)+b.xyz*t,a.n*(1-t)+b.n*t,
                             a.sigma*(1-t)+b.sigma*t,a.source*(1-t)+b.source*t,
                             a.emission*(1-t)+b.emission*t};
        // Preserve arbitrarily spaced measured CSV features. The observer,
        // standard illuminants and analytic material presets use the 1 nm LUT.
        if(material.index_model==IndexModel::Tabulated) {
            const double nref=material.ior(550);
            result.n=nref+config.dispersion_scale*(material.ior(wavelength)-nref);
            result.sigma=material.absorption(wavelength)*config.absorption_scale;
            if(!std::isfinite(result.n)||result.n<1) throw std::invalid_argument("Dispersion scale produces invalid custom material index");
        }
        // Analytic source curves use the same function as their normalization
        // integral, avoiding a mismatch from interpolating an auxiliary LUT.
        if(!config.illuminant_csv.empty() || illuminant.model==IlluminantModel::Blackbody ||
           illuminant.model==IlluminantModel::SyntheticOffice)
            result.source=illuminant.relative_power(wavelength)*normalization;
        return result;
    }
private:
    std::array<SpectralPoint,401> points;
    const Material& material;
    const RenderConfig& config;
    const Illuminant& illuminant;
    double normalization=1;
};
using detail::Camera;
struct PathResult {
    double radiance=0, weight=0, path_mm=0, surface_reflection_weight=0;
    double inverse_survival=1;
    Stokes stokes;
    Vec3 exit_direction;
    bool primary_hit=false, entered=false, escaped=false;
};
PathResult trace(Ray ray,const Bvh& bvh,const Environment& environment,
                 const SpectralPoint& spectral,const RenderConfig& c,double epsilon,
                 Vec3 camera_right,Rng& rng,RenderStats& stats) {
    PathResult result;
    double throughput=1, eta_scale=1;
    bool inside=false;
    Mueller response=Mueller::identity();
    if(c.polarization) {
        const Vec3 physical_direction=-ray.direction;
        response=frame_rotation(physical_direction,stokes_basis(physical_direction),camera_right);
    }
    auto response_light=[&](const Mueller& matrix,Vec3 direction) {
        if(!c.polarization) return Stokes{throughput,0,0,0};
        return (c.source_polarizer_enabled ? matrix*environment.incident(direction) :
                unpolarized_column(matrix))*throughput;
    };
    for(int depth=0;depth<c.max_depth;++depth) {
        Hit hit;
        if(!bvh.intersect(ray,epsilon*.1,infinity,hit)) {
            if(inside) { ++stats.medium_errors; return result; }
            ++stats.escaped;
            const auto light=response_light(response,ray.direction);
            result.escaped=true; result.weight=std::max(0.0,light.i);
            result.exit_direction=ray.direction;
            result.stokes+=light*(environment.radiance(ray.direction)*spectral.source);
            result.radiance=result.stokes.i;
            return result;
        }
        ++stats.surface_hits;
        if(depth==0) { result.primary_hit=true; ++stats.primary_hits; }
        if(hit.front_face==inside) { ++stats.medium_errors; return result; }
        if(inside) {
            result.path_mm+=hit.t;
            // Integrate the isotropic source toward the camera before updating
            // throughput. The Mueller chain includes transmission and TIR, and
            // throughput already contains the in-medium radiance factor 1/n².
            if(spectral.emission>0) {
                const double distance=spectral.sigma>0 ?
                    -std::expm1(-spectral.sigma*hit.t)/spectral.sigma : hit.t;
                const auto light=c.polarization ? unpolarized_column(response) : Stokes{1,0,0,0};
                result.stokes+=light*(throughput*spectral.emission*distance);
                result.radiance=result.stokes.i;
            }
            throughput*=std::exp(-spectral.sigma*hit.t);
            if(throughput==0) { ++stats.absorbed; return result; }
        }
        const Vec3 normal=hit.front_face ? hit.outward_normal : -hit.outward_normal;
        const double eta_i=inside ? spectral.n : 1, eta_t=inside ? 1 : spectral.n;
        const double cosine=std::clamp(-dot(ray.direction,normal),0.0,1.0);
        const double eta=eta_i/eta_t;
        const bool tir=eta_i!=eta_t && eta*eta*(1-cosine*cosine)>=1;
        const double fresnel=fresnel_dielectric(cosine,eta_i,eta_t);
        Vec3 next;
        if(depth==0) {
            // For a convex solid the first reflected ray is guaranteed to
            // escape. Evaluate that branch exactly, then trace transmission.
            // This avoids noisy white surface glints on absorbing stones.
            const Vec3 reflected=normalize(reflect(ray.direction,normal));
            const Stokes reflected_response=c.polarization ?
                response_light(response*interface_mueller(ray.direction,reflected,normal,eta_i,eta_t,true),reflected) :
                Stokes{throughput*fresnel,0,0,0};
            result.surface_reflection_weight=std::max(0.0,reflected_response.i);
            result.stokes+=reflected_response*(environment.radiance(reflected)*spectral.source);
            result.radiance=result.stokes.i;
            if(fresnel>=1) {
                ++stats.escaped; result.escaped=true;result.exit_direction=reflected;
                return result;
            }
            if(!refract(ray.direction,normal,eta_i,eta_t,next)) {
                ++stats.medium_errors;return result;
            }
            if(c.polarization) response=response*interface_mueller(ray.direction,next,normal,eta_i,eta_t,false);
            else throughput*=1-fresnel;
            throughput*=eta*eta;
            eta_scale/=eta*eta;
            inside=true;result.entered=true;
        } else if(tir||rng.uniform()<fresnel) {
            next=reflect(ray.direction,normal);
            if(c.polarization) {
                const double pdf=tir ? 1.0 : fresnel;
                response=(response*interface_mueller(ray.direction,next,normal,eta_i,eta_t,true))/pdf;
            }
            if(tir) ++stats.tir_events;
        } else {
            if(!refract(ray.direction,normal,eta_i,eta_t,next)) {
                // Disagreement after selecting a transmitted branch cannot be
                // repaired by silently substituting a differently weighted ray.
                ++stats.medium_errors;return result;
            } else {
                // Fresnel is already the branch probability: do not multiply
                // by (1-F) again. Radiance eta factors cancel on complete
                // outside -> gemstone -> outside paths.
                if(c.polarization) response=(response*interface_mueller(ray.direction,next,normal,eta_i,eta_t,false))/(1-fresnel);
                throughput*=eta*eta;
                eta_scale/=eta*eta;
                inside=!inside;
                if(inside) result.entered=true;
            }
        }
        const double side=dot(next,hit.outward_normal)>=0 ? 1 : -1;
        ray={hit.position+hit.outward_normal*(side*epsilon),normalize(next)};
        if(depth>=8) {
            // Consume the same draw under either policy. Forced continuation
            // has probability one, so its inverse probability weight is one.
            const double draw=rng.uniform();
            if(tir && c.keep_tir) continue;
            const double polarization_weight=c.polarization ? std::max(0.0,response(0,0)) : 1.0;
            const double survival=std::clamp(throughput*eta_scale*polarization_weight,.05,.95);
            if(draw>=survival) { ++stats.roulette_terminated; return result; }
            if(c.influence) result.inverse_survival/=survival;
            throughput/=survival;
        }
    }
    ++stats.depth_terminated;
    return result;
}
void add_stats(RenderStats& a,const RenderStats& b) {
    a.paths+=b.paths; a.primary_hits+=b.primary_hits; a.surface_hits+=b.surface_hits;
    a.tir_events+=b.tir_events; a.escaped+=b.escaped;
    a.roulette_terminated+=b.roulette_terminated; a.depth_terminated+=b.depth_terminated;
    a.absorbed+=b.absorbed; a.medium_errors+=b.medium_errors;
}
Vec3 path_color(double value) {
    value=std::clamp(value,0.0,1.0);
    if(value<.5) return Vec3{.025,.04,.2}*(1-2*value)+Vec3{.04,.7,.65}*(2*value);
    return Vec3{.04,.7,.65}*(2-2*value)+Vec3{1,.5,.02}*(2*value-1);
}
} // namespace

void validate_render_config(const RenderConfig& c) {
    if((c.keep_tir||c.influence) && (c.backend!="cpu" || c.precision=="float" ||
       c.mode!="beauty" || c.birefringence!="off" || c.fluorescence.enabled()))
        throw std::invalid_argument("TIR continuation and influence require passive scalar-index CPU double beauty");
    if(c.packet_size<1||c.packet_size>32||!std::has_single_bit(unsigned(c.packet_size)))
        throw std::invalid_argument("--packet-size must be 1, 2, 4, 8, 16 or 32");
    if(c.pixel_sampler!="iid"&&c.pixel_sampler!="stratified"&&c.pixel_sampler!="sobol")
        throw std::invalid_argument("Unknown pixel sampler");
    if(c.wave_sampler!="packet"&&c.wave_sampler!="jittered"&&c.wave_sampler!="iid")
        throw std::invalid_argument("Unknown wavelength sampler");
    const bool study=c.wavelength_seed||c.packet_size!=8||c.pixel_sampler!="iid"||c.wave_sampler!="packet";
    if(study && (c.backend!="cpu" || c.precision=="float" ||
                 c.mode!="beauty" || c.birefringence!="off" || c.spp%c.packet_size))
        throw std::invalid_argument("Research sampling requires CPU double, scalar-index beauty and whole packets");
    if(c.pixel_sampler!="iid"&&!std::has_single_bit(unsigned(c.spp/c.packet_size)))
        throw std::invalid_argument("Spatial designs require a power-of-two camera count");
    if(!std::isfinite(c.camera_distance_mm)||c.camera_distance_mm<0||c.camera_distance_mm>1e6)
        throw std::invalid_argument("Invalid camera distance in mm");
    if(c.width<1||c.height<1||c.width>8192||c.height>8192||c.spp<1||c.spp>1048576||
       c.max_depth<2||c.max_depth>4096||c.threads<0||c.threads>1024 ||
       !std::isfinite(c.absorption_scale)||c.absorption_scale<0 ||
       !std::isfinite(c.dispersion_scale)||c.dispersion_scale<0 ||
       !std::isfinite(c.fov_deg)||c.fov_deg<5||c.fov_deg>120 ||
       !std::isfinite(c.yaw_deg)||!std::isfinite(c.elevation_deg)||std::abs(c.elevation_deg)>89.9 ||
       !std::isfinite(c.temperature_kelvin)||c.temperature_kelvin<500||c.temperature_kelvin>100000 ||
       !std::isfinite(c.analyzer_angle_deg) ||
       !std::isfinite(c.source_polarizer_angle_deg)||std::abs(c.source_polarizer_angle_deg)>3600 ||
       !std::isfinite(c.optic_axis_yaw_deg)||std::abs(c.optic_axis_yaw_deg)>3600 ||
       !std::isfinite(c.optic_axis_elevation_deg)||std::abs(c.optic_axis_elevation_deg)>90)
        throw std::invalid_argument("Invalid render settings");
    if(c.backend!="cpu"&&c.backend!="hip"&&c.backend!="auto")
        throw std::invalid_argument("--backend must be cpu, hip or auto");
    if(c.precision!="auto"&&c.precision!="float"&&c.precision!="double")
        throw std::invalid_argument("--precision must be auto, float or double");
    if(c.device < -1 || c.device > 1023)
        throw std::invalid_argument("--device must be auto or a nonnegative device index");
    if(c.gpu_batch_spp<8||c.gpu_batch_spp>4096||c.gpu_batch_spp%8!=0)
        throw std::invalid_argument("--gpu-batch-spp must be a multiple of 8 between 8 and 4096");
    if(!std::isfinite(c.silk)||c.silk<0||c.silk>3)
        throw std::invalid_argument("--silk must lie in [0,3]");
    if((c.trans_zoning||c.silk>0)&&c.birefringence!="uniaxial")
        throw std::invalid_argument("Sapphire zoning and silk require --birefringence uniaxial");
    if(c.pleochroism!="auto"&&c.pleochroism!="on"&&c.pleochroism!="off")
        throw std::invalid_argument("--pleochroism must be auto, on or off");
    if(c.pleochroism=="on" && c.birefringence!="uniaxial")
        throw std::invalid_argument("--pleochroism on requires --birefringence uniaxial");
    if(c.birefringence!="off"&&c.birefringence!="uniaxial")
        throw std::invalid_argument("--birefringence must be off or uniaxial");
    if(c.birefringence=="uniaxial") {
        if(c.backend=="hip"||c.precision=="float"||c.device>=0)
            throw std::invalid_argument("Uniaxial crystal transport requires CPU double and device auto; choose backend cpu or auto, precision double or auto");
        if(!c.polarization||c.mode!="beauty")
            throw std::invalid_argument("Uniaxial crystal transport requires polarization on and beauty mode");
    }
    if(c.mode!="beauty"&&c.mode!="normals"&&c.mode!="pathlength"&&c.mode!="leakage"&&c.mode!="dolp"&&c.mode!="docp") throw std::invalid_argument("Unknown rendering mode");
    if(!c.polarization && (c.analyzer_enabled||c.source_polarizer_enabled||c.mode=="dolp"||c.mode=="docp")) throw std::invalid_argument("Polarizers and polarization diagnostics require --polarization on");
    if(c.analyzer_enabled&&c.mode!="beauty") throw std::invalid_argument("Use --analyzer none for diagnostic modes; they describe the light before an analyzer");
    validate_fluorescence(c.fluorescence);
    if(c.fluorescence.enabled()&&(c.mode!="beauty"||c.birefringence!="off"))
        throw std::invalid_argument("N3 fluorescence requires isotropic beauty mode");
    validate_lighting_config(c);
    validate_source_polarizer_config(c);
}

RenderResult render_cpu(const Mesh& mesh,const Material& material,const RenderConfig& c,
                        const std::function<void(int)>& progress) {
    validate_render_config(c);
    if(c.birefringence=="uniaxial") return render_crystal_cpu(mesh,material,c,progress);
    if(c.precision=="float") throw std::invalid_argument("The CPU reference uses double precision; choose --precision auto or double");
    validate_mesh(mesh);
    const auto begin=std::chrono::steady_clock::now();
    const Bvh bvh(mesh);
    const Camera camera(mesh,c);
    const Environment environment(c);
    const Illuminant source=illuminant_for_config(c);
    const auto glow=make_fluorescence(mesh,material,c.fluorescence);
    const SpectralLut spectral_lut(material,c,source,glow);
    const auto bb=bounds(mesh);
    const double size=length(bb.hi-bb.lo), epsilon=size*1e-8;
    const double spectral_weight=400.0/cie_y_integral();
    RenderResult result; result.width=c.width;result.height=c.height;
    result.pump=glow.budget;
    result.backend="cpu";result.precision="double";
    result.illuminant_name=source.name;
    result.illuminant_description=source.description;
    result.illuminant_white_xyz=source_white_xyz(source);
    result.linear_rgb.resize(static_cast<std::size_t>(c.width)*c.height);
    if(c.influence) result.leaders.resize(result.linear_rgb.size());
    const int thread_count=std::min(c.height,c.threads ? c.threads : static_cast<int>(std::max(1u,std::thread::hardware_concurrency())));
    std::atomic<int> next_row{0}, completed{0};
    std::atomic<bool> failed{false};
    std::exception_ptr error;
    std::mutex mutex;
    int reported=-1;
    std::vector<std::thread> workers;
    const bool stratified=c.pixel_sampler=="stratified",sobol=c.pixel_sampler=="sobol";
    const bool packet=c.wave_sampler=="packet",independent=c.wave_sampler=="iid";
    auto worker=[&]() {
        RenderStats local;
        try {
            int y;
            while(!failed && (y=next_row.fetch_add(1))<c.height) {
                for(int x=0;x<c.width;++x) {
                    const auto index=static_cast<std::size_t>(y)*c.width+x;
                    Rng rng(c.seed+UINT64_C(0xd1b54a32d192ed03)*(index+1));
                    Rng spectrum_rng(c.wavelength_seed.value_or(c.seed)+UINT64_C(0x94d049bb133111eb)*(index+1));
                    const sampling::PixelSequence design(c.spp/c.packet_size,
                        c.seed+UINT64_C(0x8cb92baa3f3d8dd7)*(index+1));
                    Vec3 sum{};
                    Vec3 without_peak{};
                    auto* leader=c.influence ? &result.leaders[index] : nullptr;
                    Stokes polarization_sum;
                    double path_sum=0, path_weight=0;
                    for(int base=0;base<c.spp;) {
                        const int group_size=c.mode=="beauty" ? std::min(c.packet_size,c.spp-base) : 1;
                        // Consume the legacy draw even in the independent spectrum experiment.
                        // Pixel jitter and path seeds then stay identical for the same camera seed.
                        const double old_shift=rng.uniform();
                        const double offset=packet&&c.wavelength_seed ? spectrum_rng.uniform() : old_shift;
                        const int k=base/c.packet_size;
                        const int positions=c.spp/c.packet_size;
                        const double shift=group_size==c.packet_size ? (k+offset)/positions : offset;
                        // Sequence RNG draws explicitly. Y then X preserves the
                        // v0.2 GCC stream and is now consistent on HIP/Clang too.
                        double jitter_y=rng.uniform();
                        double jitter_x=rng.uniform();
                        if(stratified||sobol) {
                            const auto xy=sobol ? design.sobol(k) : design.stratified(k,jitter_x,jitter_y);
                            jitter_x=xy.first;
                            jitter_y=xy.second;
                        }
                        const Ray ray=camera.ray(x+jitter_x,y+jitter_y,c.width,c.height);
                        const auto packet_seed=rng.next();
                        // Common random numbers correlate each packet's spectral
                        // paths, reducing chromatic noise. Each lane still
                        // traces its own wavelength-dependent refractions.
                        // A partial final packet independently covers the band.
                        for(int lane=0;lane<group_size;++lane) {
                        // Jittered keeps one wavelength per global bin with a fresh
                        // offset per lane. IID draws with replacement over the band.
                        const double wavelength=packet ? 380.0+400.0*(lane+shift)/group_size :
                            380.0+400.0*(independent ? spectrum_rng.uniform() :
                                (lane+(k+spectrum_rng.uniform())/positions)/group_size);
                        Rng path_rng(packet_seed);
                        ++local.paths;
                        if(c.mode=="normals") {
                            Hit h;
                            if(bvh.intersect(ray,epsilon*.1,infinity,h)) {
                                ++local.primary_hits; ++local.surface_hits;
                                sum+=(h.outward_normal+Vec3{1})*.5;
                            }
                            continue;
                        }
                        const auto spectral=spectral_lut.at(c.mode=="beauty" ? wavelength : 550);
                        const auto hits=local.surface_hits,tirs=local.tir_events;
                        const auto p=trace(ray,bvh,environment,spectral,c,epsilon,camera.right,path_rng,local);
                        if(!finite(p.stokes)) throw std::runtime_error("Nonfinite Stokes transport");
                        if(c.mode=="beauty") {
                            const double intensity=c.analyzer_enabled ? analyzer_intensity(p.stokes,c.analyzer_angle_deg) : p.stokes.i;
                            const Vec3 contribution=spectral.xyz*(intensity*spectral_weight);
                            if(leader) {
                                const double y_path=detail::xyz(xyz_to_linear_srgb(contribution)).y/c.spp;
                                leader->squared_y+=y_path*y_path;
                                if(leader->sample<0 || y_path>leader->peak_y) {
                                    leader->sample=base+lane;
                                    leader->hits=int(local.surface_hits-hits);
                                    leader->tir=int(local.tir_events-tirs);
                                    leader->path_mm=p.path_mm;
                                    leader->wavelength_nm=wavelength;
                                    leader->inverse_survival=p.inverse_survival;
                                    leader->peak_y=y_path;
                                    // This prefix contains every earlier sample, including
                                    // the previous peak. No subtraction of large numbers.
                                    without_peak=sum;
                                } else without_peak+=contribution;
                            }
                            sum+=contribution;
                        }
                        else if(c.mode=="dolp"||c.mode=="docp") polarization_sum+=p.stokes;
                        else if(c.mode=="leakage" && p.primary_hit) {
                            // Direction diagnostic at 550 nm; no source weighting.
                            sum+=Vec3{.1,.25,1}*p.surface_reflection_weight;
                            if(p.escaped && p.entered) {
                                if(p.exit_direction.y<0) sum+=Vec3{1,.04,.015}*p.weight;
                                else sum+=Vec3{.025,.85,.16}*p.weight;
                            }
                        } else if(c.mode=="pathlength"&&p.primary_hit&&p.escaped&&p.entered) {
                            path_sum+=p.path_mm*p.weight; path_weight+=p.weight;
                        }
                        }
                        base+=group_size;
                    }
                    Vec3 pixel=sum/static_cast<double>(c.spp);
                    if(leader) leader->omitted_rgb=xyz_to_linear_srgb(without_peak/double(c.spp));
                    if(c.mode=="beauty") pixel=xyz_to_linear_srgb(pixel);
                    if(c.mode=="pathlength") pixel=path_weight>0 ? path_color(path_sum/path_weight/(2*size)) : Vec3{};
                    // Sum incoherent Stokes radiances before taking a degree.
                    // Averaging per-path polarization degrees would be biased.
                    if(c.mode=="dolp") pixel=Vec3{degree_of_linear_polarization(polarization_sum)};
                    if(c.mode=="docp") pixel=Vec3{std::abs(degree_of_circular_polarization(polarization_sum))};
                    if(!finite(pixel)) throw std::runtime_error("Nonfinite radiance produced");
                    result.linear_rgb[index]=pixel;
                }
                const int count=completed.fetch_add(1)+1;
                if(progress) {
                    std::lock_guard<std::mutex> lock(mutex);
                    const int percent=100*count/c.height;
                    if(percent>=reported+5||percent==100) { reported=percent; progress(percent); }
                }
            }
        } catch(...) {
            failed=true;
            std::lock_guard<std::mutex> lock(mutex);
            if(!error) error=std::current_exception();
        }
        std::lock_guard<std::mutex> lock(mutex);
        add_stats(result.stats,local);
    };
    // If thread creation fails, join already-started workers before propagating.
    try { for(int i=0;i<thread_count;++i) workers.emplace_back(worker); }
    catch(...) { failed=true; for(auto& t:workers) t.join(); throw; }
    for(auto& t:workers) t.join();
    if(error) std::rethrow_exception(error);
    result.stats.seconds=std::chrono::duration<double>(std::chrono::steady_clock::now()-begin).count();
    result.stats.threads=thread_count;
    return result;
}

double orbit_distance(double auto_fit,const RenderConfig& c) {
    if(c.camera_distance_mm==0) return auto_fit;
    if(c.camera_distance_mm<auto_fit)
        throw std::invalid_argument("Camera distance is too short for the auto-fit safety margin");
    return c.camera_distance_mm;
}

// A midpoint exposure is a linear combination of scene radiances. Each time
// sample gets complete wavelength packets and a separate independent stream.
// The same seed schedule at every pose reduces temporal Monte Carlo flicker.
RenderResult render_exposure(const Mesh& mesh,const Material& material,const RenderConfig& c,
                             const std::vector<double>& elevations,
                             const std::function<void(int)>& progress) {
    validate_render_config(c);
    if(elevations.empty() || elevations.size()>64 || c.mode!="beauty" ||
       c.influence || c.fluorescence.enabled() || c.wavelength_seed)
        throw std::invalid_argument("Exposure requires 1..64 elevations and passive beauty transport");
    const int count=static_cast<int>(elevations.size());
    if(c.spp%(count*c.packet_size))
        throw std::invalid_argument("Each shutter sample must receive whole wavelength packets");
    auto part=c;
    part.spp/=count;
    for(double angle:elevations) {
        part.elevation_deg=angle;
        validate_render_config(part);
        // Validate the full shutter before tracing its first sample.
        if(c.camera_distance_mm>0) (void)detail::Camera(mesh,part);
    }
    RenderResult sum;
    for(int i=0;i<count;++i) {
        part.elevation_deg=elevations[i];
        part.seed=c.seed+0x9e3779b97f4a7c15ULL*std::uint64_t(i);
        auto r=render(mesh,material,part,[&](int p){
            if(progress) progress((100*i+p)/count);
        });
        if(r.stats.medium_errors)
            throw std::runtime_error("Geometry/medium consistency failure in shutter sample "+std::to_string(i));
        if(i==0) {
            sum=std::move(r);
            continue;
        }
        if(r.backend!=sum.backend||r.precision!=sum.precision||r.device_id!=sum.device_id)
            throw std::runtime_error("Backend changed during shutter integration");
        for(std::size_t j=0;j<sum.linear_rgb.size();++j)
            sum.linear_rgb[j]+=r.linear_rgb[j];
        auto& s=sum.stats;
        add_stats(s,r.stats);
        s.seconds+=r.stats.seconds;
        s.float_medium_errors+=r.stats.float_medium_errors;
        s.replayed_pixels+=r.stats.replayed_pixels;
        s.crystal_ordinary_segments+=r.stats.crystal_ordinary_segments;
        s.crystal_extraordinary_segments+=r.stats.crystal_extraordinary_segments;
        s.crystal_mode_conversions+=r.stats.crystal_mode_conversions;
    }
    for(auto& v:sum.linear_rgb) v=v/double(count);
    return sum;
}
} // namespace gemtrace
