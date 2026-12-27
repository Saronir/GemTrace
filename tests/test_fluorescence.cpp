#include "gemtrace/gpu_transport.hpp"
#include "gemtrace/performance.hpp"
#include <cmath>
#include <iostream>
#include <limits>
#include <stdexcept>

using namespace gemtrace;
namespace {
void expect(bool ok,const char* message) {
    if(!ok) throw std::runtime_error(message);
}
void near(double a,double b,double tol,const char* message) {
    if(!(std::abs(a-b)<=tol)) {
        std::cerr<<a<<" vs "<<b<<" tolerance "<<tol<<'\n';
        throw std::runtime_error(message);
    }
}
template<class F> void rejects(F action) {
    try { action(); }
    catch(const std::invalid_argument&) { return; }
    throw std::runtime_error("Accepted invalid N3 configuration");
}
double luminance(const RenderResult& r) {
    double y=0;
    for(auto v:r.linear_rgb) y+=dot(v,{.2126729,.7151522,.0721750});
    return y/r.linear_rgb.size();
}
void compare(const RenderResult& a,const RenderResult& b,double scale=1,double tol=0) {
    expect(a.linear_rgb.size()==b.linear_rgb.size()&&a.stats.medium_errors==0,"Invalid render");
    for(std::size_t i=0;i<a.linear_rgb.size();++i)
        near(length(a.linear_rgb[i]-b.linear_rgb[i]*scale),0,tol,"Image mismatch");
}
void check_pump(const Mesh& mesh,const Material& material) {
    FluorescenceSettings f;
    f.model="n3";
    f.uv_loss=.1;
    f.quenching=.4;
    const auto source=make_fluorescence(mesh,material,f);
    const auto& b=source.budget;
    const auto shape=inspect_mesh(mesh);
    near(b.incident,pi*shape.surface_area_mm2*400*f.uv_power,1e-8,"Incident radiometry");
    near((b.reflected+b.escaped+b.absorbed_n3+b.absorbed_other+b.residual)/b.incident,1,1e-11,"Pump energy closure");
    near(b.absorbed_n3/b.absorbed_other,4,1e-12,"Competing absorption");
    expect(b.residual/b.incident<1e-7&&b.emitted>0&&b.emitted<b.absorbed_n3*f.yield(),"Stokes loss");
    double power=0,photons=0;
    for(int i=0;i<=400;++i) {
        const double p=source.emission[i]*4*pi*shape.volume_mm3;
        expect(p>=0&&(!(380+i<=pump_nm)||p==0),"Invalid spectral density");
        power+=p;
        photons+=p*(380+i)/pump_nm;
    }
    near(power,b.emitted,1e-9,"Volume normalization");
    near(photons,b.absorbed_n3*.3,1e-9,"Photon yield");
    expect(source.emission[415-380]>source.emission[420-380]&&
           source.emission[450-380]>source.emission[500-380],"N3 band shape");
    f.uv_loss=0;
    const auto clear=make_fluorescence(mesh,material,f).budget;
    expect(clear.emitted>b.emitted&&clear.absorbed_other==0,"Competing UV attenuation");
    f.quenching=1;
    const auto silent=make_fluorescence(mesh,material,f).budget;
    expect(silent.absorbed_n3==clear.absorbed_n3&&silent.emitted==0,"Quenching changed excitation");
    f.n3_absorption=0;
    const auto passive=make_fluorescence(mesh,material,f).budget;
    expect(passive.absorbed_n3==0&&passive.emitted==0,"Zero UV absorption");
    near((passive.reflected+passive.escaped+passive.residual)/passive.incident,1,1e-11,"Lossless UV");
}

// An exactly normal ray through a 2 mm slab, stopped at the far interface.
// This isolates a single emitting segment and its radiance transport factor.
void check_segment() {
    Mesh box;
    box.vertices={{-1,-1,-1},{1,-1,-1},{1,1,-1},{-1,1,-1},{-1,-1,1},{1,-1,1},{1,1,1},{-1,1,1}};
    box.triangles={{0,2,1},{0,3,2},{4,5,6},{4,6,7},{0,1,5},{0,5,4},{3,7,6},{3,6,2},{0,4,7},{0,7,3},{1,2,6},{1,6,5}};
    for(unsigned i=0;i<box.triangles.size();++i)box.facet_ids.push_back(i/2);
    RenderConfig c;
    c.yaw_deg=c.elevation_deg=0;
    c.max_depth=2;
    const gpu::HostScene<double> host(box,make_material("diamond"),c);
    auto scene=host.view();
    const double n=2.4, d=2-scene.settings.epsilon;
    const double t=1-std::pow((n-1)/(n+1),2);
    for(bool polar:{false,true}) for(double mu:{0.,1.e-12,.4,1000.}) {
        scene.settings.polarization=polar;
        gpu::Rng rng(42);
        gpu::PathStats stats;
        const gpu::SpectralPoint<double> point{{},n,mu,0,.3};
        const auto path=gpu::trace<double>({{.1,.2,3},{0,0,-1}},scene,point,rng,stats);
        const double integral=mu>0 ? -std::expm1(-mu*d)/mu : d;
        near(path.stokes.i,t*.3*integral/(n*n),2e-14,"Analytic volume integral");
        near(path.radiance,path.stokes.i,0,"Radiance at early cutoff");
        expect(stats.medium_errors==0&&stats.surface_hits==2,"Slab intersections");
    }
}
void check_transport(const Mesh& mesh,const Material& m) {
    RenderConfig c;
    c.width=c.height=20;c.spp=64;c.threads=2;c.seed=109;
    c.light="stripboxes";c.light_fill=.2;c.elevation_deg=89.9;
    const auto passive=render(mesh,m,c);
    auto& f=c.fluorescence;
    f.model="n3";f.uv_power=0;
    compare(render(mesh,m,c),passive);
    f.uv_power=.5;f.quenching=1;
    compare(render(mesh,m,c),passive);
    const auto black=measure(mesh,make_material("yellow-diamond"),c,{});
    const auto& q=black.metrics.fluorescence.value();
    expect(q.delta_y==0&&q.delta_contrast==0&&q.delta_extinction==0&&q.dark_lift==0&&q.color_shift==0,
           "Full quenching must recover all passive measurements exactly");
    f.quenching=0;f.quantum_yield=0;
    compare(render(mesh,m,c),passive);
    f.quantum_yield=.5;f.n3_absorption=0;
    compare(render(mesh,m,c),passive);
    f.n3_absorption=.4;
    const auto lit=measure(mesh,m,c,{});
    compare(lit.uv_off,passive);
    const auto& delta=lit.metrics.fluorescence.value();
    expect(delta.delta_y>0&&delta.dark_lift>0&&delta.delta_contrast<0,"Expected brightening and contrast loss");
    expect(lit.metrics.paths==4*passive.stats.paths,"Paired pass accounting");
    auto off=c; off.fluorescence.model="off";
    const auto baseline=measure(mesh,m,off,{});
    expect(lit.metrics.upper==baseline.metrics.upper&&lit.metrics.lower==baseline.metrics.lower,"Emission counted as return");
    near(delta.uv_off_brightness,baseline.metrics.brightness,1e-14,"Baseline Y");
    near(delta.uv_off_contrast,baseline.metrics.contrast,0,"Baseline contrast");
    near(delta.uv_off_extinction,baseline.metrics.extinction,0,"Baseline dark area");
    f.visible_scale=0;
    const auto glow=render(mesh,m,c);
    compare(glow,lit.emission,1,1.e-12);
    expect(luminance(glow)>0,"UV-only render dark");
    for(std::size_t i=0;i<glow.linear_rgb.size();++i) {
        expect(dot(glow.linear_rgb[i],{.2126729,.7151522,.0721750})>=-1e-12,"Negative glow luminance");
        if(i==0)expect(length(glow.linear_rgb[i])==0,"Emission outside silhouette");
    }
    c.threads=1;
    compare(render(mesh,m,c),glow);
    f.quenching=.75;
    compare(render(mesh,m,c),glow,.25);
    f.quenching=0;f.uv_power=1;
    compare(render(mesh,m,c),glow,2);
    f.uv_power=.5;
    c.source_polarizer_enabled=true;
    compare(render(mesh,m,c),glow); // the UV lamp is independent
    c.analyzer_enabled=true;
    auto pair=render(mesh,m,c);
    c.analyzer_angle_deg=90;
    auto cross=render(mesh,m,c);
    for(std::size_t i=0;i<pair.linear_rgb.size();++i)pair.linear_rgb[i]+=cross.linear_rgb[i];
    compare(pair,glow,1,1.e-12);
    c.source_polarizer_enabled=c.analyzer_enabled=false;
    f.visible_extinction=.3;
    const auto attenuated=render(mesh,m,c);
    expect(luminance(attenuated)<luminance(glow),"Visible absorption failed");
    expect(luminance(render(mesh,make_material("yellow-diamond"),c))<luminance(attenuated),"Body colour did not reabsorb emission");
    const auto portable=gpu::render_portable<double>(mesh,m,c,16);
    near(luminance(portable),luminance(attenuated),1e-10,"Portable double parity");
    const auto single=gpu::render_portable<float>(mesh,m,c,32);
    near(luminance(single)/luminance(attenuated),1,.01,"Portable float parity");
    compare(gpu::render_portable<float>(mesh,m,c,8),single);
    c.polarization=false;
    f.visible_scale=.5;
    c.illuminant="blackbody";
    const auto scalar=render(mesh,m,c);
    near(luminance(gpu::render_portable<double>(mesh,m,c)),luminance(scalar),1e-10,"Scalar parity");
    rejects([&]{render(mesh,make_material("sapphire"),c);});
    c.mode="pathlength";
    rejects([&]{render(mesh,m,c);});
    c.mode="beauty";
    for(auto v:{-1.,1.001,std::numeric_limits<double>::quiet_NaN()}) {
        f.quenching=v;
        rejects([&]{validate_render_config(c);});
    }
}
} // namespace
int main() {
    try {
        const auto mesh=make_cut("round");
        const auto diamond=make_material("diamond");
        check_pump(mesh,diamond);
        check_segment();
        check_transport(mesh,diamond);
        std::cout<<"PASS diamond fluorescence, quenching, attenuation and paired optics\n";
    } catch(const std::exception& e) {
        std::cerr<<"FAIL: "<<e.what()<<'\n';
        return 1;
    }
}
