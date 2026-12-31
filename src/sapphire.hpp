#pragma once
// Illustrative zoned corundum and rutile silk. All positions are in the stone,
// and distances are in mm. No image coordinates enter the material.
#include "gemtrace/geometry.hpp"
#include "gemtrace/lighting.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

namespace gemtrace::sapphire {
struct Zones { double clear,pink,blue; };

// The primitive of a softened step makes integrated absorption invariant to
// segment reversal or subdivision, including paths crossing several bands.
inline double outside(double lo,double hi,double edge) {
    constexpr double blur=.045;
    auto primitive=[](double x) {
        if(x<=-blur)return 0.;
        if(x>=blur)return x;
        return (x+blur)*(x+blur)/(4*blur);
    };
    auto integral=[&](double x){return primitive(x-edge)-primitive(-x-edge);};
    if(std::abs(hi-lo)<1e-7)
        return std::clamp(.5+(std::abs(.5*(lo+hi))-edge)/(2*blur),0.,1.);
    return std::clamp((integral(hi)-integral(lo))/(hi-lo),0.,1.);
}
inline Zones fractions(double a,double b) {
    const double coloured=outside(a,b,.20);
    const double blue=std::min(coloured,outside(a,b,.60));
    return {1-coloured,coloured-blue,blue};
}
inline double blue_loss(double nm) {
    // A deliberately cyan-biased long-wavelength absorber, not a specimen fit.
    return .006+.255/(1+std::exp((562.-nm)/18.));
}

// Thin finite bundles at three depths. Each family has a 1-D index over the
// coordinate perpendicular to its needles, so only local candidates are visited.
struct Family {
    static constexpr int bins=1024;
    struct Needle {double x,y,half_length,radius,opacity;};
    std::vector<std::vector<Needle>> rows;
    int bin(double y)const{return std::clamp(int((y+1)*.5*bins),0,bins-1);}
    void add(Needle n) {
        if(rows.empty())rows.resize(bins);
        for(int i=bin(n.y-n.radius);i<=bin(n.y+n.radius);++i)rows[i].push_back(n);
    }
    double depth(double x,double y)const {
        if(rows.empty())return 0;
        double sum=0;
        for(auto n:rows[bin(y)]) {
            const double w=std::abs(y-n.y)/n.radius;
            if(w>=1)continue;
            const double l=std::abs(x-n.x)/n.half_length;
            if(l<1)sum+=n.opacity*(1-w*w)*std::min(1.,(1-l)*5.);
        }
        return sum;
    }
};

struct Crystal {
    struct Layer {double height;std::array<Family,3> families;};
    std::array<Layer,3> layers{};
    struct Direction {Vec3 axis,across;std::array<double,129> light;};
    std::array<Direction,3> directions{};
    Vec3 centre,normal;
    double half_z,inv_radius,silk,ambient=0;
    bool zoned;

    Crystal(const Aabb& bb,Vec3 c,double yaw,bool flag,double amount,
            const lighting::Environment<double>& env,double filter_power)
        :centre((bb.lo+bb.hi)*.5),normal(c),half_z((bb.hi.z-bb.lo.z)*.5),
         inv_radius(2./length(bb.hi-bb.lo)),silk(amount),zoned(flag) {
        if(!silk)return;
        const Vec3 u{std::cos(yaw),0,-std::sin(yaw)},v=cross(u,c);
        for(int k=0;k<3;++k) {
            auto& f=directions[k];
            const double phi=radians(12.+60*k);
            f.axis=u*std::cos(phi)+v*std::sin(phi);
            f.across=cross(c,f.axis);
            // A long cylinder approximately preserves the axial component of
            // the direction. Tabulate the light around that cone. Use a mix
            // of broad and peak response for unresolved glossy reflections.
            for(int j=0;j<=128;++j) {
                const double p=(j-64)/64.,r=std::sqrt(1-p*p);
                double mean=0,peak=0;
                for(int i=0;i<64;++i) {
                    const double a=2*pi*i/64;
                    const auto d=f.axis*p+(c*std::cos(a)+f.across*std::sin(a))*r;
                    const double light=filter_power*env.radiance({d.x,d.y,d.z});
                    mean+=light/64;
                    peak=std::max(peak,light);
                }
                f.light[j]=std::lerp(mean,peak,.73);
                ambient+=mean/(129*3);
            }
        }
        // Geometry has its own fixed random stream. It survives resampling,
        // changing the exposure and orbiting the camera.
        Rng rng(177319);
        const Vec3 h=(bb.hi-bb.lo)*.5;
        const double extent=std::abs(c.x)*h.x+std::abs(c.y)*h.y+std::abs(c.z)*h.z;
        for(int j=0;j<3;++j) {
            auto& layer=layers[j];
            layer.height=extent*std::array<double,3>{-.22,.26,.68}[j];
            for(int i=0;i<100;++i) {
                const double x=1.8*rng.uniform()-.9,y=1.8*rng.uniform()-.9;
                const int count=3+int(16*rng.uniform());
                const int dominant=int(3*rng.uniform());
                for(int t=0;t<count;++t) {
                    const int k=rng.uniform()<.58?dominant:int(3*rng.uniform());
                    const auto& f=directions[k];
                    const Vec3 p=u*(x+.16*(rng.uniform()-.5))+v*(y+.16*(rng.uniform()-.5));
                    const double a=rng.uniform();
                    layer.families[k].add({dot(p,f.axis),dot(p,f.across),
                        .008+.085*a*a*a,.0005+.0012*rng.uniform(),.15+1.85*rng.uniform()});
                }
            }
        }
    }

    // Camera-to-light compositing of extinction and a depolarized, single
    // scatter source. Treat the external field as the local illumination.
    void travel(Ray ray,double distance,double pink,double blue,double& weight,double& value)const {
        const Vec3 p=ray.origin-centre;
        const double z=p.z/half_z,dz=ray.direction.z/half_z;
        double last=0;
        auto advance=[&](double t) {
            const double len=t-last;
            const auto f=zoned?fractions(z+dz*last,z+dz*t):Zones{0,1,0};
            const double loss=pink*f.pink+blue*f.blue;
            const double haze=silk*(.020+.10*f.clear);
            const double total=loss+haze;
            const double T=std::exp(-total*len);
            if(haze>0)value+=weight*(1-T)*(haze/total)*ambient;
            weight*=T;
            last=t;
        };
        const double cosine=dot(ray.direction,normal);
        if(silk>0&&std::abs(cosine)>1e-10) {
            const double start=dot(p,normal);
            for(int j=0;j<3;++j) {
                const auto& layer=layers[cosine>0?j:2-j];
                const double t=(layer.height-start)/cosine;
                if(t<0||t>=distance)continue;
                const Vec3 q=(p+ray.direction*t)*inv_radius;
                double tau=0,source=0;
                for(int k=0;k<3;++k) {
                    const auto& f=directions[k];
                    const double opacity=layer.families[k].depth(dot(q,f.axis),dot(q,f.across));
                    if(opacity<=0)continue;
                    const double idx=std::clamp(64*(1+dot(ray.direction,f.axis)),0.,128.);
                    const int lo=std::min(127,int(idx));
                    source+=opacity*std::lerp(f.light[lo],f.light[lo+1],idx-lo);
                    tau+=opacity;
                }
                if(tau>0) {
                    advance(t);
                    const double T=std::exp(-silk*tau);
                    value+=weight*(1-T)*(source/tau);
                    weight*=T;
                }
            }
        }
        advance(distance);
    }
};
} // namespace gemtrace::sapphire
