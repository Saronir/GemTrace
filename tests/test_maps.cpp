#include "gemtrace/performance.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>

using namespace gemtrace;
namespace {
void expect(bool condition,const char* message) {
    if(!condition)throw std::runtime_error(message);
}
template<class Func> void reject(Func f) {
    try {f();}catch(const std::invalid_argument&){return;}
    throw std::runtime_error("Invalid map settings accepted");
}
void identical(const RenderResult& a,const RenderResult& b) {
    expect(a.width==b.width&&a.height==b.height&&a.linear_rgb.size()==b.linear_rgb.size(),"Map shape");
    for(std::size_t i=0;i<a.linear_rgb.size();++i) {
        const Vec3 delta=a.linear_rgb[i]-b.linear_rgb[i];
        expect(delta.x==0&&delta.y==0&&delta.z==0,"Map parity");
    }
}
}
int main() try {
    RenderConfig c;
    c.width=18;c.height=16;c.spp=8;c.elevation_deg=-22;c.yaw_deg=33;c.max_depth=192;c.threads=3;
    auto p=default_cut_parameters("old-european");
    p.culet_ratio=.12;
    const auto m=make_cut("old-european",p);
    const auto mat=make_material("diamond");
    ProbeSettings probe;
    for(int grid:{2,4,8}) {
        probe.grid=grid;
        probe.wavelength_nm=grid==2?550:450;
        c.fluorescence.model=grid==4?"n3":"off";
        c.fluorescence.visible_extinction=.015;
        const auto reference=measure(m,mat,c,probe);
        int last=0;
        const auto maps=render_maps(m,mat,c,probe,[&](int percent){
            expect(percent>last&&percent<=100,"Monotonic map progress");
            last=percent;
        });
        expect(last==100&&maps.threads==3,"Workers or progress");
        expect(maps.hits==reference.metrics.view.hits&&maps.primary_rays==18u*16*grid*grid,"Ray counts");
        identical(maps.paths,reference.paths);
        identical(maps.window,reference.window);
        auto single=c;
        single.threads=1;single.spp=32;single.seed=123;single.exposure=1;
        single.fluorescence.uv_power=3;
        single.fluorescence.quenching=1;
        const auto again=render_maps(m,mat,single,probe);
        identical(maps.paths,again.paths);
        identical(maps.pride,again.pride);
        identical(maps.window,again.window);
        bool pink=false,blue=false,white=false;
        for(Vec3 rgb:maps.pride.linear_rgb) {
            expect(finite(rgb),"Finite colours");
            pink|=rgb.x>.25&&rgb.x>1.3*rgb.z;
            blue|=rgb.z>.25&&rgb.z>1.4*rgb.x;
            white|=std::min({rgb.x,rgb.y,rgb.z})>.6;
        }
        expect(pink&&blue&&white,"Pride palette");
    }
    c.elevation_deg=0;
    for(const auto& cut:cut_names()) {
        const auto mesh=make_cut(cut,default_cut_parameters(cut));
        const auto maps=render_maps(mesh,mat,c,{});
        expect(maps.hits>0&&maps.hits<maps.primary_rays,"Side-on coverage");
    }
    probe.grid=16;
    expect(render_maps(m,mat,c,probe).primary_rays==18*16*256,"Dense grid");
    bool propagated=false;
    try {render_maps(m,mat,c,{},[](int){throw std::runtime_error("progress error");});}
    catch(const std::runtime_error& e){propagated=std::string(e.what())=="progress error";}
    expect(propagated,"Worker exception lost");
    for(int grid:{0,3,32}) {
        probe.grid=grid;
        reject([&]{render_maps(m,mat,c,probe);});
    }
    probe.grid=1;probe.wavelength_nm=900;
    reject([&]{render_maps(m,mat,c,probe);});
    c.width=4097;reject([&]{render_maps(m,mat,c,{});});
    c.width=16;c.backend="hip";reject([&]{render_maps(m,mat,c,{});});
    std::cout<<"PASS maps, linear parity, deterministic sampling, trans palette and side-on cuts\n";
    return 0;
} catch(const std::exception& e) {
    std::cerr<<"FAIL: "<<e.what()<<'\n';
    return 1;
}
