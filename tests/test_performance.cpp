#include "gemtrace/performance.hpp"
#include "gemtrace/spectrum.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>

using namespace gemtrace;
namespace {
int checks=0;
void expect(bool ok,const char* message) {
    ++checks;
    if(!ok)throw std::runtime_error(message);
}
void near(double observed,double expected,double tol,const char* message) {
    expect(std::abs(observed-expected)<=tol,message);
}
void accounting(const Performance& m) {
    near(m.upper+m.lower+m.glare+m.absorbed+m.residual,1,2e-12,"Directional energy");
    expect(m.interior_pixels>0 && m.paths>0,"Empty mask");
    for(auto a:{m.upper,m.lower,m.glare,m.residual,m.absorbed,m.contrast,m.extinction,m.scintillation,
                m.view.window(),m.worst_window})
        expect(a>=0&&a<=1+1e-12,"Fraction range");
    double worst=0;
    for(const auto& v:m.sweep) {
        expect(v.hits>0&&v.direct<=v.hits&&v.table_direct<=v.table_hits&&v.table_direct<=v.direct,"Sweep counts");
        worst=std::max(worst,v.window());
    }
    near(worst,m.worst_window,0,"Worst window aggregation");
}
}
int main() {
    try {
        Mesh box;
        box.vertices={{-1,-1,-1},{1,-1,-1},{1,1,-1},{-1,1,-1},
                      {-1,-1,1},{1,-1,1},{1,1,1},{-1,1,1}};
        box.triangles={{0,2,1},{0,3,2},{4,5,6},{4,6,7},{0,1,5},{0,5,4},
                       {3,7,6},{3,6,2},{0,4,7},{0,7,3},{1,2,6},{1,6,5}};
        validate_mesh(box);
        const Bvh slab(box);
        for(double n:{1.,1.5,2.42})for(double sigma:{0.,.35,4.}) {
            const auto s=trace_directional(slab,{{.1,4,0},{0,-1,0}},n,sigma,1e-9,128);
            const double r=std::pow((n-1)/(n+1),2),t=std::exp(-2*sigma);
            const double trans=(1-r)*(1-r)*t/(1-r*r*t*t);
            expect(s.table&&s.hit&&s.direct,"Direct path through slab");
            near(s.glare,r,1e-13,"Slab reflection");
            near(s.lower,trans,3e-9,"Multiple internal transmissions");
            near(s.upper,trans*r*t,3e-9,"Internal return");
            near(s.upper+s.lower+s.glare+s.absorbed+s.residual,1,1e-12,"Slab balance");
        }
        auto cap=trace_directional(slab,{{.1,4,0},{0,-1,0}},1.5,0,1e-9,2);
        near(cap.residual,.96*.04,1e-12,"Depth limit must leave residual");
        RenderConfig c;
        c.width=c.height=20; c.spp=16; c.max_depth=192; c.threads=2; c.elevation_deg=89.9;c.yaw_deg=0;
        auto mat=make_material("diamond");
        for(const auto& name:cut_names()) {
            const auto stone=make_cut(name,default_cut_parameters(name));
            const auto test=measure(stone,mat,c,{});
            accounting(test.metrics);
            expect(test.metrics.paths==3*20*20*16,"Three matched images");
            expect(test.window.linear_rgb.size()==400 && test.paths.linear_rgb.size()==400,"Map size");
            expect(test.metrics.view.table_hits>0,"Face-up table");
        }
        auto mesh=make_cut("emerald",default_cut_parameters("emerald"));
        auto a=measure(mesh,mat,c,{});
        c.threads=1;c.exposure=5;
        auto b=measure(mesh,mat,c,{});
        near(a.metrics.brightness,b.metrics.brightness,0,"Exposure and workers changed Y");
        near(a.metrics.scintillation,b.metrics.scintillation,0,"Paired seed");
        near(a.metrics.fire,b.metrics.fire,0,"Fire repeat");
        expect(a.metrics.fire>0&&a.metrics.scintillation>0,"Inactive diagnostics");
        c.dispersion_scale=0;c.light="uniform";c.spp=64;
        mat.index_model=IndexModel::Tabulated;
        mat.samples={{380,1,0},{780,1,0}};
        const auto m=measure(mesh,mat,c,{}).metrics;
        accounting(m);
        near(m.brightness,1,.01,"Unit source, index matched");
        near(m.glare,0,0,"Index match glare");
        near(m.view.window(),1,0,"Index match direct window");
        near(m.fire+m.scintillation,0,0,"Disabled dispersion and uniform source");
        c.light_fill=0;
        const auto dark=measure(mesh,mat,c,{}).metrics;
        expect(dark.extinction==1&&dark.brightness==0&&dark.contrast==0&&dark.chroma==0,"Black frame");
        c.light_fill=1;
        c.elevation_deg=-80;
        expect(!measure(box,mat,c,{}).metrics.view.table_window(),"Hidden table must be null");
        c.elevation_deg=89;
        c.light="dark-field";c.dispersion_scale=1;
        expect(measure(mesh,mat,c,{}).metrics.scintillation==0,"Axial light rotation");
        bool rejected=false;
        try {measure(mesh,mat,c,{800,10,10});}catch(const std::invalid_argument&){rejected=true;}
        expect(rejected,"Probe limits");
        std::cout<<"PASS "<<checks<<" performance checks, slab series, mask, all cuts, paired renders and energy\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<"FAIL: "<<e.what()<<'\n';return 1;}
}
