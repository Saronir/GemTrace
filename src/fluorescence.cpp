#include "gemtrace/fluorescence.hpp"
#include "gemtrace/geometry.hpp"
#include "gemtrace/material.hpp"
#include "gemtrace/spectrum.hpp"
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <vector>

namespace gemtrace {
namespace {
// Illustrative N3 photon density, including a broadened zero-phonon line
// and the blue vibronic band. The renderer interpolates 1 nm samples.
double n3(double nm) {
    if(nm<410||nm>650) return 0;
    auto peak=[nm](double center,double width) {
        const double t=(nm-center)/width;
        return std::exp(-.5*t*t);
    };
    return .82*peak(415,1.4)+.46*peak(429,4)+.55*peak(439,5)
          +peak(450,10)+.57*peak(470,24)+.15*peak(504,34);
}

// Area-stratified points and cosine-weighted directions integrate a uniform
// UV radiance over the entire convex surface. Split reflected and transmitted
// power deterministically. Only the internal branch can hit the stone again.
PumpBudget pump(const Mesh& mesh,const Material& material,const FluorescenceSettings& s) {
    PumpBudget b;
    if(s.uv_power==0) return b;
    const Bvh bvh(mesh);
    const auto bb=bounds(mesh);
    const double epsilon=length(bb.hi-bb.lo)*1e-8;
    // The visible index model stops at 380 nm. Use its violet endpoint
    // as a fixed UV proxy, independent of the visible dispersion control.
    const double n=material.ior(380);
    const double mu=s.n3_absorption+s.uv_loss;
    std::vector<double> area;
    area.reserve(mesh.triangles.size());
    double total=0;
    for(const auto& t:mesh.triangles) {
        const auto a=mesh.vertices[t[0]];
        total+=.5*length(cross(mesh.vertices[t[1]]-a,mesh.vertices[t[2]]-a));
        area.push_back(total);
    }
    b.rays=4096;
    b.incident=pi*total*400*s.uv_power;
    const double packet=b.incident/b.rays;
    Rng rng(0x4e335556); // identical pump samples across paired renders
    std::size_t index=0;
    double absorbed=0;
    for(int i=0;i<b.rays;++i) {
        const double target=total*(i+.5)/b.rays;
        while(area[index]<target) ++index;
        const auto t=mesh.triangles[index];
        const auto a=mesh.vertices[t[0]], e1=mesh.vertices[t[1]]-a, e2=mesh.vertices[t[2]]-a;
        const Vec3 normal=normalize(cross(e1,e2));
        const double r=std::sqrt(rng.uniform()), u=rng.uniform();
        const Vec3 p=a+(e1*(1-u)+e2*u)*r;
        const double azimuth=2*pi*rng.uniform(), sin2=rng.uniform();
        const double cosine=std::sqrt(1-sin2);
        const Vec3 tangent=normalize(e1);
        const auto incident=(tangent*std::cos(azimuth)+cross(normal,tangent)*std::sin(azimuth))
                           *std::sqrt(sin2)-normal*cosine;
        Vec3 direction;
        if(!refract(incident,normal,1,n,direction))
            throw std::runtime_error("UV entry refraction failed");
        const double reflected=packet*fresnel_dielectric(cosine,1,n);
        b.reflected+=reflected;
        double power=packet-reflected;
        Ray ray{p-normal*epsilon,direction};
        for(int bounce=0;bounce<128&&power>packet*1e-10;++bounce) {
            Hit h;
            if(!bvh.intersect(ray,epsilon*.1,infinity,h)||h.front_face)
                throw std::runtime_error("UV path lost the internal medium");
            const double loss=power*(-std::expm1(-mu*h.t));
            absorbed+=loss;
            power-=loss;
            const double f=fresnel_dielectric(dot(ray.direction,h.outward_normal),n,1);
            b.escaped+=power*(1-f);
            power*=f;
            ray={h.position-h.outward_normal*epsilon,normalize(reflect(ray.direction,h.outward_normal))};
        }
        b.residual+=power;
    }
    b.absorbed_n3=mu>0 ? absorbed*(s.n3_absorption/mu) : 0;
    b.absorbed_other=absorbed-b.absorbed_n3;
    return b;
}
} // namespace

void validate_fluorescence(const FluorescenceSettings& s) {
    if(s.model!="off"&&!s.enabled())
        throw std::invalid_argument("--fluorescence must be off or n3");
    if(!(s.uv_power>=0&&s.uv_power<=10&&s.visible_scale>=0&&s.visible_scale<=1&&
         s.quantum_yield>=0&&s.quantum_yield<=1&&s.quenching>=0&&s.quenching<=1&&
         s.n3_absorption>=0&&s.n3_absorption<=100&&s.uv_loss>=0&&s.uv_loss<=100&&
         s.visible_extinction>=0&&s.visible_extinction<=100))
        throw std::invalid_argument("Use UV power 0..10, visible scale/yield/quenching 0..1 and loss coefficients 0..100 per mm");
}
FluorescenceSource make_fluorescence(const Mesh& mesh,const Material& m,const FluorescenceSettings& s) {
    validate_fluorescence(s);
    FluorescenceSource source;
    if(!s.enabled()) return source;
    if(m.index_model!=IndexModel::DiamondSellmeier)
        throw std::invalid_argument("N3 fluorescence requires diamond, yellow-diamond or blue-diamond");
    const auto volume=inspect_mesh(mesh).volume_mm3;
    if(!(volume>0)) throw std::invalid_argument("Fluorescence requires a positive volume");
    auto& b=source.budget;
    b=pump(mesh,m,s);
    // Quantum yield counts photons. The Stokes shift costs energy even when
    // every absorbed pump photon generates one emitted photon.
    double norm=0;
    for(int i=0;i<=400;++i) norm+=n3(380+i);
    for(int i=0;i<=400;++i) {
        const double nm=380+i;
        const double power=b.absorbed_n3*s.yield()*(n3(nm)/norm)*(pump_nm/nm);
        b.emitted+=power;
        source.emission[i]=power/(4*pi*volume);
    }
    return source;
}
} // namespace gemtrace
