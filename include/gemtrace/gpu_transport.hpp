#pragma once

// The production HIP kernel and portable host tests execute the same transport
// functions below. Only HostScene and render_portable use host containers; all
// data reachable by a SceneView are immutable, trivially copyable records.
#include "gemtrace/gpu_core.hpp"
#include "gemtrace/lighting.hpp"
#include "gemtrace/source_polarization.hpp"
#include "gemtrace/renderer.hpp"
#include "gemtrace/spectrum.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <vector>

namespace gemtrace::gpu {

enum class RenderMode : int { Beauty, Normals, PathLength, Leakage, DoLP, DoCP };
using EnvironmentMode=lighting::EnvironmentMode;
enum class SourceMode : int { Lut, Custom, Blackbody, Office };

struct PathStats {
    std::uint64_t paths=0, primary_hits=0, surface_hits=0, tir_events=0;
    std::uint64_t escaped=0, roulette_terminated=0, depth_terminated=0;
    std::uint64_t absorbed=0, medium_errors=0;
};

template<class Real> struct SpectralPoint {
    Vec3<Real> xyz;
    Real n=1, sigma=0, source=0, emission=0;
};

// Original CSV abscissae deliberately remain double in float-path mode. A
// sub-nanometre feature must not disappear when its two knots round together.
struct MaterialKnot { double wavelength_nm, n, absorption_per_mm; };
struct SourceKnot { double wavelength_nm, relative_power; };

GPU_HD inline double source_log_expm1(double value) {
    return value>50.0 ? value : ::log(::expm1(value));
}
GPU_HD inline double source_blackbody(double wavelength,double kelvin) {
    constexpr double c2=1.4387768775039338e7;
    return ::exp(5.0*::log(560.0/wavelength)+source_log_expm1(c2/(560.0*kelvin))
                 -source_log_expm1(c2/(wavelength*kelvin)));
}
GPU_HD inline double source_gaussian(double wavelength,double center,double width) {
    const double t=(wavelength-center)/width;
    return ::exp(-.5*t*t);
}

template<class Real> struct SpectralView {
    const SpectralPoint<Real>* points=nullptr; // Exactly 401 one-nanometre entries.
    const MaterialKnot* material_knots=nullptr;
    const SourceKnot* source_knots=nullptr;
    std::uint32_t material_count=0, source_count=0;
    SourceMode source_mode=SourceMode::Lut;
    double normalization=1, n_reference=1, dispersion_scale=1, absorption_scale=1;
    double temperature_kelvin=6500;

    GPU_HD SpectralPoint<Real> at(double wavelength) const {
        const double position=gpu::clamp(wavelength-380.0,0.0,400.0);
        const int i=gpu::min(399,static_cast<int>(position));
        const Real t=static_cast<Real>(position-i);
        const auto& a=points[i]; const auto& b=points[i+1];
        SpectralPoint<Real> result{a.xyz*(Real(1)-t)+b.xyz*t,
            a.n*(Real(1)-t)+b.n*t,a.sigma*(Real(1)-t)+b.sigma*t,
            a.source*(Real(1)-t)+b.source*t,a.emission*(Real(1)-t)+b.emission*t};
        if(material_count) {
            std::uint32_t low=0, high=material_count;
            while(low<high) {
                const auto middle=low+(high-low)/2;
                if(material_knots[middle].wavelength_nm<wavelength) low=middle+1;
                else high=middle;
            }
            const auto& upper=material_knots[gpu::min(low,material_count-1)];
            double n=upper.n, sigma=upper.absorption_per_mm;
            if(low && upper.wavelength_nm!=wavelength) {
                const auto& lower=material_knots[low-1];
                const double f=(wavelength-lower.wavelength_nm)/(upper.wavelength_nm-lower.wavelength_nm);
                n=lower.n+f*(upper.n-lower.n);
                sigma=lower.absorption_per_mm+f*(upper.absorption_per_mm-lower.absorption_per_mm);
            }
            result.n=static_cast<Real>(n_reference+dispersion_scale*(n-n_reference));
            result.sigma=static_cast<Real>(sigma*absorption_scale);
        }
        if(source_mode==SourceMode::Custom) {
            std::uint32_t low=0, high=source_count;
            while(low<high) {
                const auto middle=low+(high-low)/2;
                if(source_knots[middle].wavelength_nm<wavelength) low=middle+1;
                else high=middle;
            }
            const auto& upper=source_knots[gpu::min(low,source_count-1)];
            double power=upper.relative_power;
            if(low && upper.wavelength_nm!=wavelength) {
                const auto& lower=source_knots[low-1];
                const double f=(wavelength-lower.wavelength_nm)/(upper.wavelength_nm-lower.wavelength_nm);
                power=(1.0-f)*lower.relative_power+f*upper.relative_power;
            }
            result.source=static_cast<Real>(power*normalization);
        } else if(source_mode==SourceMode::Blackbody) {
            result.source=static_cast<Real>(source_blackbody(wavelength,temperature_kelvin)*normalization);
        } else if(source_mode==SourceMode::Office) {
            result.source=static_cast<Real>((.08+.9*source_gaussian(wavelength,447,12)
                +1.15*source_gaussian(wavelength,555,61)+.4*source_gaussian(wavelength,610,46))*normalization);
        }
        return result;
    }
};

template<class Real> using Softbox=lighting::Softbox<Real>;
template<class Real> using Environment=lighting::Environment<Real>;

template<class Real> struct Camera {
    Vec3<Real> eye, forward, right, up;
    Real tan_half=0, aspect=1;
    GPU_HD Ray<Real> ray(double x,double y,int width,int height) const {
        return {eye,normalize(forward+right*((Real(2)*static_cast<Real>(x)/Real(width)-Real(1))*aspect*tan_half)
                    +up*((Real(1)-Real(2)*static_cast<Real>(y)/Real(height))*tan_half))};
    }
};

template<class Real> struct TransportSettings {
    int width=0,height=0,spp=0,max_depth=0;
    std::uint64_t seed=0;
    RenderMode mode=RenderMode::Beauty;
    bool polarization=true, analyzer_enabled=false;
    double analyzer_cosine=1, analyzer_sine=0, spectral_weight=1;
    Real epsilon=0, size=0;
};

template<class Real> struct SceneView {
    const Node<Real>* nodes=nullptr;
    const Triangle<Real>* triangles=nullptr;
    std::uint32_t node_count=0;
    Camera<Real> camera;
    Environment<Real> environment;
    SpectralView<Real> spectrum;
    TransportSettings<Real> settings;
    lighting::SourcePolarizer<Real> source_polarizer;
};

template<class Real>
GPU_HD Stokes<Real> environment_response(const Mueller<Real>& response,const SceneView<Real>& scene,
                                         Vec3<Real> direction,Real throughput) {
    if(!scene.settings.polarization) return {throughput,0,0,0};
    return (scene.source_polarizer.enabled ? response*scene.source_polarizer.stokes(direction) :
            unpolarized_column(response))*throughput;
}

template<class Real> struct PathResult {
    Real radiance=0,weight=0,path_mm=0,surface_reflection_weight=0;
    Stokes<Real> stokes;
    Vec3<Real> exit_direction;
    bool primary_hit=false,entered=false,escaped=false;
};

template<class Real>
GPU_HD Ray<Real> spawn_ray(const Hit<Real>& hit,Vec3<Real> next,bool inside,Real epsilon) {
    // The sampled interface branch already determines the target medium.
    // At grazing incidence the outgoing normal dot can be exactly zero, or
    // round to the wrong sign in float; it cannot choose a reliable offset.
    const Real side=inside ? Real(-1) : Real(1);
    return {hit.position+hit.outward_normal*(side*epsilon),normalize(next)};
}

// A float dot product and the dot of the re-normalized vectors can straddle
// the critical angle. Resolve that narrow band before drawing a branch. The
// same discriminant supplies the sampling probability, Snell direction and
// Mueller amplitudes. The band triggers refinement, never forced reflection.
template<class Real>
GPU_HD bool resolve_critical(Vec3<Real> incident,Vec3<Real> normal,Real cosine,
                             Real eta_i,Real eta_t,DielectricAmplitudes<Real>& optics,
                             Vec3<Real>& transmitted) {
    if(!(eta_i>eta_t)) return false;
    const Real relative=eta_t/eta_i;
    if(abs((Real(1)-cosine*cosine)-relative*relative)>Real(16)*epsilon<Real>()) return false;

    const auto wi=normalize(Vec3<double>{incident.x,incident.y,incident.z});
    const auto n=normalize(Vec3<double>{normal.x,normal.y,normal.z});
    const double ci=clamp(-dot(wi,n),0.,1.);
    const auto a=dielectric_amplitudes(ci,double(eta_i),double(eta_t));
    optics={{Real(a.rs.re),Real(a.rs.im)},{Real(a.rp.re),Real(a.rp.im)},
            Real(a.ts),Real(a.tp),a.total_internal_reflection,Real(a.transmitted_cosine)};
    if(!a.total_internal_reflection) {
        const auto out=normalize((wi+n*ci)*(double(eta_i)/eta_t)-n*a.transmitted_cosine);
        transmitted={Real(out.x),Real(out.y),Real(out.z)};
    }
    return true;
}

// Static dispatch keeps the ordinary HIP and portable builds SDK-independent.
// Only the nearest triangle query changes in the experimental HIP RT kernel.
struct SoftwareTraversal {
    template<class Real>
    GPU_HD bool operator()(const Ray<Real>& ray,const SceneView<Real>& scene,Hit<Real>& hit) const {
        return intersect(ray,scene.nodes,scene.node_count,scene.triangles,
                         scene.settings.epsilon*Real(.1),gpu::infinity<Real>(),hit);
    }
};

template<class Real,class Traversal=SoftwareTraversal>
GPU_HD PathResult<Real> trace(Ray<Real> ray,const SceneView<Real>& scene,
                             const SpectralPoint<Real>& spectral,Rng& rng,PathStats& stats,
                             Traversal closest={}) {
    const auto& c=scene.settings;
    PathResult<Real> result;
    Real throughput=1,eta_scale=1;
    bool inside=false;
    Mueller<Real> response=Mueller<Real>::identity();
    if(c.polarization) {
        const auto physical_direction=-ray.direction;
        response=frame_rotation(physical_direction,stokes_basis(physical_direction),scene.camera.right);
    }
    for(int depth=0;depth<c.max_depth;++depth) {
        Hit<Real> hit;
        if(!closest(ray,scene,hit)) {
            if(inside) { ++stats.medium_errors;return result; }
            ++stats.escaped;
            const auto light=environment_response(response,scene,ray.direction,throughput);
            result.escaped=true; result.weight=gpu::max(Real(0),light.i);
            result.exit_direction=ray.direction;
            result.stokes+=light*(scene.environment.radiance(ray.direction)*spectral.source);
            result.radiance=result.stokes.i;
            return result;
        }
        ++stats.surface_hits;
        if(depth==0) { result.primary_hit=true; ++stats.primary_hits; }
        if(hit.front_face==inside) { ++stats.medium_errors;return result; }
        if(inside) {
            result.path_mm+=hit.t;
            // Same pre-attenuation segment integral as the CPU reference.
            if(spectral.emission>Real(0)) {
                const Real distance=spectral.sigma>Real(0) ?
                    -::expm1(-spectral.sigma*hit.t)/spectral.sigma : hit.t;
                const auto light=c.polarization ? unpolarized_column(response) : Stokes<Real>{1,0,0,0};
                result.stokes+=light*(throughput*spectral.emission*distance);
                result.radiance=result.stokes.i;
            }
            throughput*=gpu::exp(-spectral.sigma*hit.t);
            if(throughput==Real(0)) { ++stats.absorbed; return result; }
        }
        const auto normal=hit.front_face ? hit.outward_normal : -hit.outward_normal;
        const Real eta_i=inside ? spectral.n : Real(1),eta_t=inside ? Real(1) : spectral.n;
        const Real cosine=gpu::clamp(-dot(ray.direction,normal),Real(0),Real(1));
        const Real eta=eta_i/eta_t;
        Vec3<Real> next;
        DielectricAmplitudes<Real> optics;
        const bool refined=resolve_critical(ray.direction,normal,cosine,eta_i,eta_t,optics,next);
        const bool tir=refined ? optics.total_internal_reflection :
            eta_i!=eta_t && eta*eta*(Real(1)-cosine*cosine)>=Real(1);
        const Real fresnel=refined ? clamp(Real(.5)*(norm(optics.rs)+norm(optics.rp)),Real(0),Real(1)) :
            fresnel_dielectric(cosine,eta_i,eta_t);
        if(depth==0) {
            const auto reflected=normalize(reflect(ray.direction,normal));
            const auto reflected_response=c.polarization ?
                environment_response(response*interface_mueller(ray.direction,reflected,normal,eta_i,eta_t,true),scene,reflected,throughput) :
                Stokes<Real>{throughput*fresnel,0,0,0};
            result.surface_reflection_weight=gpu::max(Real(0),reflected_response.i);
            result.stokes+=reflected_response*(scene.environment.radiance(reflected)*spectral.source);
            result.radiance=result.stokes.i;
            if(fresnel>=Real(1)) {
                ++stats.escaped; result.escaped=true; result.exit_direction=reflected;
                return result;
            }
            if(!refract(ray.direction,normal,eta_i,eta_t,next)) { ++stats.medium_errors;return result; }
            if(c.polarization) response=response*interface_mueller(ray.direction,next,normal,eta_i,eta_t,false);
            else throughput*=Real(1)-fresnel;
            throughput*=eta*eta;
            eta_scale/=eta*eta;
            inside=true;result.entered=true;
        } else if(tir || rng.uniform()<static_cast<double>(fresnel)) {
            next=reflect(ray.direction,normal);
            if(c.polarization) {
                const Real pdf=tir ? Real(1) : fresnel;
                response=(response*interface_mueller(ray.direction,next,normal,eta_i,eta_t,true,
                    refined ? &optics : nullptr))/pdf;
            }
            if(tir) ++stats.tir_events;
        } else {
            if(!refined&&!refract(ray.direction,normal,eta_i,eta_t,next)) { ++stats.medium_errors;return result; }
            if(c.polarization) response=(response*interface_mueller(ray.direction,next,normal,eta_i,eta_t,false,
                refined ? &optics : nullptr))/(Real(1)-fresnel);
            throughput*=eta*eta;
            eta_scale/=eta*eta;
            inside=!inside;
            if(inside) result.entered=true;
        }
        ray=spawn_ray(hit,next,inside,c.epsilon);
        if(depth>=8) {
            const Real polarization_weight=c.polarization ? gpu::max(Real(0),response(0,0)) : Real(1);
            const Real survival=gpu::clamp(throughput*eta_scale*polarization_weight,Real(.05),Real(.95));
            if(rng.uniform()>=static_cast<double>(survival)) { ++stats.roulette_terminated;return result; }
            throughput/=survival;
        }
    }
    ++stats.depth_terminated;
    return result;
}

// Accumulators stay double even with float optical arithmetic. This both avoids
// long-render summation drift and fixes the summation order across batch sizes.
struct PixelAccum {
    Vec3<double> sum;
    Stokes<double> polarization_sum;
    double path_sum=0,path_weight=0;
    PathStats stats;
    std::uint32_t error=0;
    std::uint32_t first_medium_sample=0;
};

GPU_HD inline int packet_count(int spp,RenderMode mode) {
    return mode==RenderMode::Beauty ? (spp+7)/8 : spp;
}

template<class Real,class Traversal=SoftwareTraversal>
GPU_HD void accumulate_packets(const SceneView<Real>& scene,std::size_t pixel_index,
                                int first_packet,int count,PixelAccum& accum,Traversal closest={}) {
    if(accum.error) return;
    const auto& c=scene.settings;
    const int x=static_cast<int>(pixel_index%static_cast<std::size_t>(c.width));
    const int y=static_cast<int>(pixel_index/static_cast<std::size_t>(c.width));
    // Every camera packet consumes exactly four SplitMix draws, independently
    // of its spectral lanes and all decisions made by the paths themselves.
    Rng rng(c.seed+UINT64_C(0xd1b54a32d192ed03)*(static_cast<std::uint64_t>(pixel_index)+1));
    rng.advance(static_cast<std::uint64_t>(first_packet)*4);
    const int end=gpu::min(first_packet+count,packet_count(c.spp,c.mode));
    for(int packet=first_packet;packet<end;++packet) {
        const int base=c.mode==RenderMode::Beauty ? packet*8 : packet;
        const int group_size=c.mode==RenderMode::Beauty ? gpu::min(8,c.spp-base) : 1;
        const double shift=group_size==8 ? (base/8+rng.uniform())/(c.spp/8) : rng.uniform();
        // Preserve the v0.2 GCC camera stream, while removing its dependence on
        // unspecified C++ function-argument evaluation order across compilers.
        const double jitter_y=rng.uniform(),jitter_x=rng.uniform();
        const auto ray=scene.camera.ray(x+jitter_x,y+jitter_y,c.width,c.height);
        const auto packet_seed=rng.next();
        for(int lane=0;lane<group_size;++lane) {
            const double wavelength=380.0+400.0*(lane+shift)/group_size;
            Rng path_rng(packet_seed);
            ++accum.stats.paths;
            if(c.mode==RenderMode::Normals) {
                Hit<Real> hit;
                if(closest(ray,scene,hit)) {
                    ++accum.stats.primary_hits; ++accum.stats.surface_hits;
                    accum.sum+=Vec3<double>{static_cast<double>(hit.outward_normal.x)+1,
                        static_cast<double>(hit.outward_normal.y)+1,static_cast<double>(hit.outward_normal.z)+1}*.5;
                }
                continue;
            }
            const auto spectral=scene.spectrum.at(c.mode==RenderMode::Beauty ? wavelength : 550.0);
            if(!gpu::finite(spectral.xyz) || !gpu::finite(spectral.n) || spectral.n<Real(1) ||
               !gpu::finite(spectral.sigma) || spectral.sigma<Real(0) ||
               !gpu::finite(spectral.source) || spectral.source<Real(0)) {
                accum.error=2; return;
            }
            const auto previous_errors=accum.stats.medium_errors;
            const auto p=trace(ray,scene,spectral,path_rng,accum.stats,closest);
            if(!previous_errors && accum.stats.medium_errors)
                accum.first_medium_sample=static_cast<std::uint32_t>(base+lane);
            if(!gpu::finite(p.stokes)) { accum.error=1;return; }
            const Stokes<double> light{static_cast<double>(p.stokes.i),static_cast<double>(p.stokes.q),
                                      static_cast<double>(p.stokes.u),static_cast<double>(p.stokes.v)};
            if(c.mode==RenderMode::Beauty) {
                const double intensity=c.analyzer_enabled ?
                    .5*(light.i+light.q*c.analyzer_cosine+light.u*c.analyzer_sine) : light.i;
                accum.sum+=Vec3<double>{static_cast<double>(spectral.xyz.x),static_cast<double>(spectral.xyz.y),
                    static_cast<double>(spectral.xyz.z)}*(intensity*c.spectral_weight);
            } else if(c.mode==RenderMode::DoLP || c.mode==RenderMode::DoCP) accum.polarization_sum+=light;
            else if(c.mode==RenderMode::Leakage && p.primary_hit) {
                accum.sum+=Vec3<double>{.1,.25,1}*static_cast<double>(p.surface_reflection_weight);
                if(p.escaped && p.entered) {
                    if(p.exit_direction.y<Real(0)) accum.sum+=Vec3<double>{1,.04,.015}*static_cast<double>(p.weight);
                    else accum.sum+=Vec3<double>{.025,.85,.16}*static_cast<double>(p.weight);
                }
            } else if(c.mode==RenderMode::PathLength && p.primary_hit && p.escaped && p.entered) {
                accum.path_sum+=static_cast<double>(p.path_mm)*static_cast<double>(p.weight);
                accum.path_weight+=static_cast<double>(p.weight);
            }
        }
    }
}

GPU_HD inline Vec3<double> diagnostic_path_color(double value) {
    value=gpu::clamp(value,0.0,1.0);
    if(value<.5) return Vec3<double>{.025,.04,.2}*(1-2*value)+Vec3<double>{.04,.7,.65}*(2*value);
    return Vec3<double>{.04,.7,.65}*(2-2*value)+Vec3<double>{1,.5,.02}*(2*value-1);
}
template<class Real>
GPU_HD Vec3<double> finalize_pixel(const TransportSettings<Real>& c,const PixelAccum& a) {
    auto pixel=a.sum/static_cast<double>(c.spp);
    if(c.mode==RenderMode::Beauty) pixel={3.2404542*pixel.x-1.5371385*pixel.y-.4985314*pixel.z,
        -.9692660*pixel.x+1.8760108*pixel.y+.0415560*pixel.z,
        .0556434*pixel.x-.2040259*pixel.y+1.0572252*pixel.z};
    if(c.mode==RenderMode::PathLength)
        pixel=a.path_weight>0 ? diagnostic_path_color(a.path_sum/a.path_weight/(2*static_cast<double>(c.size))) : Vec3<double>{};
    if(c.mode==RenderMode::DoLP) pixel=Vec3<double>{a.polarization_sum.i>0 ?
        ::hypot(a.polarization_sum.q,a.polarization_sum.u)/a.polarization_sum.i : 0};
    if(c.mode==RenderMode::DoCP) pixel=Vec3<double>{a.polarization_sum.i>0 ?
        ::fabs(a.polarization_sum.v/a.polarization_sum.i) : 0};
    return pixel;
}

inline void add_path_stats(RenderStats& a,const PathStats& b) {
    a.paths+=b.paths; a.primary_hits+=b.primary_hits; a.surface_hits+=b.surface_hits;
    a.tir_events+=b.tir_events; a.escaped+=b.escaped; a.roulette_terminated+=b.roulette_terminated;
    a.depth_terminated+=b.depth_terminated; a.absorbed+=b.absorbed; a.medium_errors+=b.medium_errors;
}

template<class Real> inline Vec3<Real> convert(gemtrace::Vec3 value) {
    return {static_cast<Real>(value.x),static_cast<Real>(value.y),static_cast<Real>(value.z)};
}

// Host preparation validates once, constructs the same median BVH partitions as
// the CPU reference, and lays them out in its right-first traversal order.
template<class Real> struct HostScene {
    std::vector<Node<Real>> nodes;
    std::vector<Triangle<Real>> triangles;
    std::array<SpectralPoint<Real>,401> points;
    std::vector<MaterialKnot> material_knots;
    std::vector<SourceKnot> source_knots;
    Illuminant source;
    PumpBudget pump;
    Camera<Real> camera;
    Environment<Real> environment;
    lighting::SourcePolarizer<Real> source_polarizer;
    SpectralView<Real> spectrum;
    TransportSettings<Real> settings;

    static Real checked_scalar(double value,const char* label) {
        const auto result=static_cast<Real>(value);
        if(!std::isfinite(value) || !std::isfinite(static_cast<double>(result)))
            throw std::invalid_argument(std::string(label)+" cannot be represented at the selected GPU precision; try --precision double");
        return result;
    }

    HostScene(const Mesh& mesh,const Material& material,const RenderConfig& c) {
        static_assert(std::is_same_v<Real,float> || std::is_same_v<Real,double>);
        validate_render_config(c);
        if(c.birefringence!="off")
            throw std::invalid_argument("HIP and portable isotropic transport do not support uniaxial crystal mode");
        validate_mesh(mesh);
        if(mesh.triangles.size()>UINT32_MAX/2) throw std::invalid_argument("Mesh exceeds HIP BVH index capacity");
        if(material.samples.size()>UINT32_MAX) throw std::invalid_argument("Material table exceeds HIP index capacity");
        if(material.index_model==IndexModel::Tabulated) {
            if(material.samples.size()<2 || material.samples.front().wavelength_nm>380 || material.samples.back().wavelength_nm<780)
                throw std::invalid_argument("Custom material must cover 380--780 nm with at least two samples");
            for(std::size_t i=0;i<material.samples.size();++i) {
                const auto& sample=material.samples[i];
                if(!std::isfinite(sample.wavelength_nm) || !(sample.wavelength_nm>0) ||
                   (i && !(sample.wavelength_nm>material.samples[i-1].wavelength_nm)) ||
                   !std::isfinite(sample.n) || sample.n<1 || !std::isfinite(sample.absorption_per_mm) || sample.absorption_per_mm<0)
                    throw std::invalid_argument("Custom material knots must have increasing finite wavelengths, index >= 1 and finite nonnegative absorption");
                material_knots.push_back({sample.wavelength_nm,sample.n,sample.absorption_per_mm});
            }
        }
        source=illuminant_for_config(c);
        const double photopic=photopic_integral(source);
        if(!(photopic>0) || !std::isfinite(photopic)) throw std::invalid_argument("Illuminant must have positive finite photopic power");
        const auto glow=make_fluorescence(mesh,material,c.fluorescence);
        pump=glow.budget;
        spectrum.normalization=cie_y_integral()/photopic*c.fluorescence.visible();
        spectrum.n_reference=material.ior(550);
        spectrum.dispersion_scale=c.dispersion_scale;
        spectrum.absorption_scale=c.absorption_scale;
        spectrum.temperature_kelvin=source.temperature_kelvin;
        if(!c.illuminant_csv.empty()) {
            spectrum.source_mode=SourceMode::Custom;
            if(source.samples.size()>UINT32_MAX) throw std::invalid_argument("Illuminant table exceeds HIP index capacity");
            for(const auto& knot:source.samples) source_knots.push_back({knot.wavelength_nm,knot.relative_power});
        } else if(source.model==IlluminantModel::Blackbody) spectrum.source_mode=SourceMode::Blackbody;
        else if(source.model==IlluminantModel::SyntheticOffice) spectrum.source_mode=SourceMode::Office;
        for(int i=0;i<=400;++i) {
            const double wavelength=380.0+i;
            const double n=spectrum.n_reference+c.dispersion_scale*(material.ior(wavelength)-spectrum.n_reference);
            const double sigma=material.absorption(wavelength)*c.absorption_scale+c.fluorescence.extinction();
            if(!std::isfinite(n) || n<1 || !std::isfinite(sigma) || sigma<0)
                throw std::invalid_argument("Invalid GPU material index or absorption coefficient");
            points[static_cast<std::size_t>(i)]={convert<Real>(cie_xyz(wavelength)),checked_scalar(n,"Refractive index"),
                checked_scalar(sigma,"Absorption"),checked_scalar(source.relative_power(wavelength)*spectrum.normalization,"Source power"),
                checked_scalar(glow.emission[i],"Fluorescence")};
        }
        for(const auto& sample:material_knots) {
            if(sample.wavelength_nm<380 || sample.wavelength_nm>780) continue;
            const double n=spectrum.n_reference+c.dispersion_scale*(sample.n-spectrum.n_reference);
            if(n<1) throw std::invalid_argument("Dispersion scale produces invalid custom material index");
            checked_scalar(n,"Custom refractive index");
            checked_scalar(sample.absorption_per_mm*c.absorption_scale,"Custom absorption");
        }
        for(const auto& sample:source_knots)
            if(sample.wavelength_nm>=380 && sample.wavelength_nm<=780)
                checked_scalar(sample.relative_power*spectrum.normalization,"Custom source power");

        const auto bb=gemtrace::bounds(mesh);
        const double size=gemtrace::length(bb.hi-bb.lo);
        settings.width=c.width;settings.height=c.height;settings.spp=c.spp;settings.max_depth=c.max_depth;settings.seed=c.seed;
        settings.mode=c.mode=="normals" ? RenderMode::Normals : c.mode=="pathlength" ? RenderMode::PathLength :
            c.mode=="leakage" ? RenderMode::Leakage : c.mode=="dolp" ? RenderMode::DoLP : c.mode=="docp" ? RenderMode::DoCP : RenderMode::Beauty;
        settings.polarization=c.polarization;settings.analyzer_enabled=c.analyzer_enabled;
        const double analyzer_angle=gemtrace::radians(std::remainder(c.analyzer_angle_deg,180.0));
        settings.analyzer_cosine=std::cos(2*analyzer_angle);settings.analyzer_sine=std::sin(2*analyzer_angle);
        settings.spectral_weight=400.0/cie_y_integral();settings.size=checked_scalar(size,"Mesh size");
        double coordinate_scale=size;
        for(const auto& vertex:mesh.vertices) coordinate_scale=std::max({coordinate_scale,std::abs(vertex.x),std::abs(vertex.y),std::abs(vertex.z)});
        const double offset=std::is_same_v<Real,float> ? std::max(size*16*std::numeric_limits<Real>::epsilon(),coordinate_scale*4*std::numeric_limits<Real>::epsilon()) : size*1e-8;
        if(!(size>0) || !(offset>0) || offset>size*.001)
            throw std::invalid_argument("Mesh position or extent is not resolvable at the selected GPU precision; recenter the mesh or use --precision double");
        settings.epsilon=checked_scalar(offset,"Ray offset");
        build_bvh(mesh,coordinate_scale);

        set_camera(mesh,c);
        environment=lighting::convert<Real>(make_lighting(c));
        source_polarizer=lighting::convert<Real>(make_source_polarizer(c));
    }

    // Reuse the uploaded geometry and spectrum while rocking a fixed scene.
    void set_camera(const Mesh& mesh,const RenderConfig& c) {
        const auto bb=gemtrace::bounds(mesh);
        const auto center=(bb.lo+bb.hi)*.5;
        const double yaw=gemtrace::radians(c.yaw_deg),elevation=gemtrace::radians(c.elevation_deg);
        const gemtrace::Vec3 out{std::cos(elevation)*std::sin(yaw),std::sin(elevation),std::cos(elevation)*std::cos(yaw)};
        const auto forward=-out,right=gemtrace::normalize(gemtrace::cross(forward,gemtrace::Vec3{0,1,0})),up=gemtrace::cross(right,forward);
        const double tan_half=std::tan(gemtrace::radians(c.fov_deg)*.5),aspect=static_cast<double>(c.width)/c.height;
        double distance=0;
        for(const auto& vertex:mesh.vertices) {
            const auto p=vertex-center;
            distance=std::max(distance,gemtrace::dot(p,out)+1.14*std::max(std::abs(gemtrace::dot(p,right))/(tan_half*aspect),std::abs(gemtrace::dot(p,up))/tan_half));
        }
        camera={convert<Real>(center+out*gemtrace::orbit_distance(distance,c)),convert<Real>(forward),convert<Real>(right),convert<Real>(up),
                checked_scalar(tan_half,"Camera field of view"),checked_scalar(aspect,"Camera aspect ratio")};
        if(!gpu::finite(camera.eye)) throw std::invalid_argument("Camera position cannot be represented at the selected GPU precision");
    }

    SceneView<Real> view() const {
        auto spectral=spectrum;
        spectral.points=points.data();spectral.material_knots=material_knots.data();spectral.source_knots=source_knots.data();
        spectral.material_count=static_cast<std::uint32_t>(material_knots.size());
        spectral.source_count=static_cast<std::uint32_t>(source_knots.size());
        return {nodes.data(),triangles.data(),static_cast<std::uint32_t>(nodes.size()),camera,environment,spectral,settings,source_polarizer};
    }

private:
    void build_bvh(const Mesh& mesh,double coordinate_scale) {
        struct BuildPrimitive { Triangle<Real> triangle; gemtrace::Vec3 centroid; gemtrace::Aabb box; };
        struct BuildNode { gemtrace::Aabb box; std::uint32_t first=0,count=0,left=0,right=0; };
        std::vector<BuildPrimitive> primitives;
        std::vector<BuildNode> temporary;
        primitives.reserve(mesh.triangles.size());temporary.reserve(mesh.triangles.size()*2);
        for(std::uint32_t i=0;i<mesh.triangles.size();++i) {
            const auto t=mesh.triangles[i];
            const auto a=mesh.vertices[t[0]],b=mesh.vertices[t[1]],c=mesh.vertices[t[2]];
            const auto e1=b-a,e2=c-a,normal=gemtrace::normalize(gemtrace::cross(e1,e2));
            BuildPrimitive p;
            // Canonical shared endpoints keep the float watertight edge tests
            // consistent across adjacent triangles. Reconstructing b/c from
            // independently rounded edges can introduce a sub-ULP seam.
            p.triangle={convert<Real>(a),convert<Real>(e1),convert<Real>(e2),convert<Real>(normal),i,
                        convert<Real>(b),convert<Real>(c)};
            if(!gpu::finite(p.triangle.a) || !gpu::finite(p.triangle.e1) || !gpu::finite(p.triangle.e2) ||
               !gpu::finite(p.triangle.b) || !gpu::finite(p.triangle.c) ||
               !(gpu::length(gpu::cross(p.triangle.e1,p.triangle.e2))>Real(0)) ||
               !(gpu::length(gpu::cross(p.triangle.b-p.triangle.a,p.triangle.c-p.triangle.a))>Real(0)))
                throw std::invalid_argument("Mesh triangle cannot be represented at selected GPU precision; use --precision double");
            p.centroid=(a+b+c)/3.0;
            p.box.lo=gemtrace::min_components(a,gemtrace::min_components(b,c));
            p.box.hi=gemtrace::max_components(a,gemtrace::max_components(b,c));
            const double pad=std::max({1e-12,gemtrace::length(p.box.hi-p.box.lo)*1e-12,
                std::is_same_v<Real,float> ? coordinate_scale*64*std::numeric_limits<Real>::epsilon() : 0.0});
            p.box.lo=p.box.lo-gemtrace::Vec3{pad};p.box.hi=p.box.hi+gemtrace::Vec3{pad};
            primitives.push_back(p);
        }
        const auto build=[&](auto&& self,std::uint32_t first,std::uint32_t count)->std::uint32_t {
            const auto index=static_cast<std::uint32_t>(temporary.size());temporary.push_back({});
            gemtrace::Aabb box,centroids;
            for(std::uint32_t i=first;i<first+count;++i) {
                box.lo=gemtrace::min_components(box.lo,primitives[i].box.lo);box.hi=gemtrace::max_components(box.hi,primitives[i].box.hi);
                centroids.lo=gemtrace::min_components(centroids.lo,primitives[i].centroid);centroids.hi=gemtrace::max_components(centroids.hi,primitives[i].centroid);
            }
            temporary[index].box=box;
            if(count<=4) { temporary[index].first=first;temporary[index].count=count;return index; }
            const auto extent=centroids.hi-centroids.lo;
            const int axis=extent.x>=extent.y && extent.x>=extent.z ? 0 : extent.y>=extent.z ? 1 : 2;
            const auto middle=first+count/2;
            std::nth_element(primitives.begin()+first,primitives.begin()+middle,primitives.begin()+first+count,
                [axis](const auto& a,const auto& b){return a.centroid[axis]<b.centroid[axis];});
            const auto left=self(self,first,middle-first),right=self(self,middle,first+count-middle);
            temporary[index].left=left;temporary[index].right=right;return index;
        };
        build(build,0,static_cast<std::uint32_t>(primitives.size()));
        nodes.reserve(temporary.size());triangles.reserve(primitives.size());
        for(const auto& p:primitives) triangles.push_back(p.triangle);
        const auto flatten=[&](auto&& self,std::uint32_t index)->void {
            const auto destination=static_cast<std::uint32_t>(nodes.size());
            const auto& node=temporary[index];
            nodes.push_back({convert<Real>(node.box.lo),convert<Real>(node.box.hi),node.first,node.count,0});
            if(!node.count) { self(self,node.right);self(self,node.left); }
            nodes[destination].escape=static_cast<std::uint32_t>(nodes.size());
        };
        flatten(flatten,0);
    }
};

struct MediumReplay {
    std::uint64_t pixels=0, failed_paths=0;
};

// Only Automatic precision may promote a failed pixel. Rebuild its complete
// sample stream in order so a failed lane never leaves a partial contribution.
// The production callback runs on the same HIP device as the initial pass.
template<class Real,class Replay>
inline MediumReplay check_medium(const TransportSettings<Real>& settings,
                                 std::vector<PixelAccum>& film,bool automatic,Replay replay) {
    std::vector<std::uint32_t> indices;
    MediumReplay report;
    const auto location=[&](std::size_t i,const PixelAccum& p) {
        return "pixel ("+std::to_string(i%settings.width)+","+std::to_string(i/settings.width)+
            "), sample "+std::to_string(p.first_medium_sample)+", seed "+std::to_string(settings.seed);
    };
    const auto complete=[&](const PixelAccum& p) {
        const auto& s=p.stats;
        return !p.error && s.paths==static_cast<std::uint64_t>(settings.spp) &&
            s.escaped+s.absorbed+s.roulette_terminated+s.depth_terminated+s.medium_errors==s.paths &&
            gpu::finite(finalize_pixel(settings,p));
    };
    for(std::size_t i=0;i<film.size();++i) {
        const auto& p=film[i];
        if(!p.stats.medium_errors) continue;
        if(!complete(p)) throw std::runtime_error("Invalid GPU film at "+location(i,p));
        report.failed_paths+=p.stats.medium_errors;
        indices.push_back(static_cast<std::uint32_t>(i));
    }
    if(indices.empty()) return report;
    const auto first=indices.front();
    if(!automatic || !std::is_same_v<Real,float>) {
        throw std::runtime_error("Geometry/medium consistency failure: "+std::to_string(report.failed_paths)+
            " paths, first at "+location(first,film[first])+
            (std::is_same_v<Real,float> ? ". Try --precision auto or double." : ". Double precision failed.")+
            " No image saved.");
    }
    const auto replacements=replay(indices);
    if(replacements.size()!=indices.size()) throw std::runtime_error("Incomplete HIP double replay");
    for(std::size_t j=0;j<indices.size();++j) {
        const auto& p=replacements[j];
        if(p.stats.medium_errors || !complete(p))
            throw std::runtime_error("Geometry/medium consistency failure after HIP double replay at "+
                location(indices[j],p)+". No image saved.");
    }
    for(std::size_t j=0;j<indices.size();++j) film[indices[j]]=replacements[j];
    report.pixels=indices.size();
    return report;
}

template<class Real>
inline RenderResult finish_host_result(const HostScene<Real>& scene,const std::vector<PixelAccum>& accum) {
    if(accum.size()!=static_cast<std::size_t>(scene.settings.width)*scene.settings.height)
        throw std::invalid_argument("GPU film dimensions do not match the prepared scene");
    RenderResult result;
    result.width=scene.settings.width;result.height=scene.settings.height;
    result.pump=scene.pump;
    result.illuminant_name=scene.source.name;result.illuminant_description=scene.source.description;
    result.illuminant_white_xyz=source_white_xyz(scene.source);
    result.linear_rgb.resize(accum.size());
    for(std::size_t i=0;i<accum.size();++i) {
        if(accum[i].error) throw std::runtime_error(std::string("GPU transport produced ")+
            (accum[i].error==2 ? "an invalid spectral sample" : "nonfinite Stokes radiance")+" at pixel "+std::to_string(i));
        const auto pixel=finalize_pixel(scene.settings,accum[i]);
        if(!gpu::finite(pixel)) throw std::runtime_error("GPU transport produced nonfinite output at pixel "+std::to_string(i));
        result.linear_rgb[i]={pixel.x,pixel.y,pixel.z};add_path_stats(result.stats,accum[i].stats);
    }
    return result;
}

// A deterministic host execution path for parity/physics tests. This helper is
// never selected as a fallback when a production HIP operation fails.
template<class Real>
inline RenderResult render_portable(const Mesh& mesh,const Material& material,const RenderConfig& c,int batch_spp=64) {
    if(batch_spp<8 || batch_spp>4096 || batch_spp%8)
        throw std::invalid_argument("Portable batch size must be a multiple of eight in [8,4096]");
    HostScene<Real> scene(mesh,material,c);
    const auto view=scene.view();
    std::vector<PixelAccum> accum(static_cast<std::size_t>(c.width)*c.height);
    const int total_packets=packet_count(c.spp,view.settings.mode);
    const int packets_per_batch=view.settings.mode==RenderMode::Beauty ? batch_spp/8 : batch_spp;
    for(int first=0;first<total_packets;first+=packets_per_batch)
        for(std::size_t pixel=0;pixel<accum.size();++pixel) accumulate_packets(view,pixel,first,packets_per_batch,accum[pixel]);
    auto result=finish_host_result(scene,accum);
    result.backend="portable-host";result.precision=std::is_same_v<Real,float> ? "float" : "double";
    result.stats.threads=1;
    return result;
}

static_assert(std::is_trivially_copyable_v<SceneView<float>>);
static_assert(std::is_trivially_copyable_v<SceneView<double>>);
static_assert(std::is_trivially_copyable_v<PixelAccum>);

} // namespace gemtrace::gpu
