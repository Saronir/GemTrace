#include "gemtrace/lighting.hpp"
#include "gemtrace/renderer.hpp"
#include "gemtrace/sampling.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <vector>

using namespace gemtrace;

static void require(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}

static double integral(const lighting::Environment<double>& rig) {
    double sum = 0;
    for (int i=0; i<rig.box_count; ++i) {
        const auto& box=rig.boxes[i];
        sum+=box.intensity*box_solid_angle(box.half_w,box.half_h,rig.softness);
    }
    return sum;
}

int main() {
    for (unsigned n=1; n<=1024; n*=2) {
        sampling::PixelSequence seq(n,19), other(n,20);
        require(seq.sobol(0)!=other.sobol(0),"Shifts are identical");
        std::vector<int> grid(n), x(n), y(n), net(n);
        for (unsigned i=0; i<n; ++i) {
            auto [u,v]=seq.stratified(i,.36,.93);
            require(u>=0 && v>=0 && u<1 && v<1,"Stratum outside pixel");
            require(++grid[unsigned(u*seq.nx)+seq.nx*unsigned(v*seq.ny)]==1,"Repeated stratum");
            auto [a,b]=seq.sobol(i);
            require(a>0 && b>0 && a<1 && b<1,"Sobol position outside pixel");
            require(++x[unsigned(a*n)]==1 && ++y[unsigned(b*n)]==1,"Sobol projection collided");
            require(++net[unsigned(a*seq.nx)+seq.nx*unsigned(b*seq.ny)]==1,"Repeated dyadic cell");
        }
    }
    require(std::abs(box_solid_angle(1,1,0)-2*std::acos(-1.)/3)<1e-13,"Cube solid angle");
    // Integrate tangent-plane coverage against dOmega independently of the size mixture.
    constexpr double w=.47,h=.63,s=.45;
    constexpr int samples=800;
    double sum=0;
    for (int i=0;i<samples;++i) for (int j=0;j<samples;++j) {
        const double a=(i+.5)/samples,b=(j+.5)/samples;
        sum+=lighting::smoothstep((1-a)/s)*lighting::smoothstep((1-b)/s)/
            std::pow(1+w*w*a*a+h*h*b*b,1.5);
    }
    require(std::abs(box_solid_angle(w,h,s)-4*w*h*sum/(samples*samples))<1e-8,"Feathered panel integral");
    for (const auto* name : {"studio","soft-window","stripboxes"}) {
        RenderConfig c;
        c.light=name;
        const double initial=integral(make_lighting(c));
        require(initial>0,"Empty rig");
        c.box_power="fixed";
        c.light_size=1.4;
        c.box_width=2; c.box_height=.55; c.box_balance=.45;
        c.light_fill=2; c.light_softness=.66; c.observer_deg=20;
        require(std::abs(initial-integral(make_lighting(c)))<1e-11,"Panel power drift");
    }
    std::cout<<"Spatial sequences and source normalization passed\n";
}
