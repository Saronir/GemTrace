#pragma once
#include "gemtrace/performance.hpp"
#include "gemtrace/spectrum.hpp"
#include <stdexcept>

namespace gemtrace::detail {
struct ProbeOptics { double eps,n,sigma; };

inline ProbeOptics probe_optics(const Mesh& mesh,const Material& material,
                                const RenderConfig& c,const ProbeSettings& settings) {
    const auto b=bounds(mesh);
    const double eps=length(b.hi-b.lo)*1e-8;
    const double n0=material.ior(550);
    const double n=n0+c.dispersion_scale*(material.ior(settings.wavelength_nm)-n0);
    const double sigma=c.absorption_scale*material.absorption(settings.wavelength_nm)+c.fluorescence.extinction();
    if(!std::isfinite(n)||n<1||!std::isfinite(sigma)||sigma<0)
        throw std::invalid_argument("Invalid optical coefficients at probe wavelength");
    return {eps,n,sigma};
}

inline Vec3 window_colour(const DirectionalSample& s) {
    if(!s.hit) return {};
    return s.direct ? Vec3{.06,.68,.8} :
        (s.table ? Vec3{.19,.21,.26} : Vec3{.033,.043,.055});
}

// The optional lighting callback receives each escaped ray and its energy.
// It has no access to the counters. Measurement uses a no-op callback.
template<class Escape>
DirectionalSample trace_probe(const Bvh& bvh,Ray ray,double n,double sigma,
                              double epsilon,int max_depth,bool window_only,Escape escape) {
    DirectionalSample s;
    Hit h;
    if(!bvh.intersect(ray,epsilon*.1,infinity,h)) return s;
    if(!h.front_face) throw std::runtime_error("Probe camera starts inside the mesh");
    s.hit=true;
    s.table=h.outward_normal.y>=1.-1e-10;
    const auto normal=h.outward_normal;
    s.glare=fresnel_dielectric(-dot(ray.direction,normal),1,n);
    escape(reflect(ray.direction,normal),s.glare);
    Vec3 next;
    if(!refract(ray.direction,normal,1,n,next)) {
        s.residual=1-s.glare;
        return s;
    }
    ray={h.position-normal*epsilon,next};
    double energy=1-s.glare;
    // A ray transmitted out of a convex polished stone cannot re-enter.
    // Split that branch exactly and continue the single reflected branch.
    for(int depth=1;depth<max_depth;++depth) {
        if(!bvh.intersect(ray,epsilon*.1,infinity,h)||h.front_face)
            throw std::runtime_error("Directional probe lost the internal medium");
        const double before=energy;
        energy*=std::exp(-sigma*h.t);
        s.absorbed+=before-energy;
        if(refract(ray.direction,-h.outward_normal,n,1,next)) {
            if(depth==1) s.direct=next.y<0;
            const double reflected=fresnel_dielectric(dot(ray.direction,h.outward_normal),n,1);
            (next.y>=0 ? s.upper : s.lower)+=energy*(1-reflected);
            escape(next,energy*(1-reflected));
            energy*=reflected;
        }
        if(window_only||energy<1e-9) break;
        ray={h.position-h.outward_normal*epsilon,normalize(reflect(ray.direction,h.outward_normal))};
    }
    s.residual=energy;
    return s;
}
} // namespace gemtrace::detail
