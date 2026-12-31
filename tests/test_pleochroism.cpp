#include "gemtrace/birefringence.hpp"
#include "gemtrace/renderer.hpp"
#include "gemtrace/spectrum.hpp"
#include "../src/sapphire.hpp"
#include <algorithm>
#include <cmath>
#include <iostream>
#include <stdexcept>

using namespace gemtrace;
namespace {
void require(bool ok,const char* message) {
    if(!ok) throw std::runtime_error(message);
}
void near(double x,double y,double tol,const char* message) {
    require(std::abs(x-y)<=tol,message);
}

void spectra_test() {
    const auto pink=make_material("pink-sapphire"),tour=make_material("tourmaline");
    const auto p=pink.principal_absorption(550);
    near(p.perpendicular,.223,1e-14,"GIA o-ray cm to mm conversion");
    near(p.parallel,.075,1e-14,"GIA e-ray cm to mm conversion");
    const auto t=tour.principal_absorption(550);
    // Interpolate halfway between the plotted 540 and 560 nm data.
    near(std::exp(-.437*t.perpendicular),std::pow(10.,-.36),1e-10,"Rosina E perpendicular slab transmission");
    near(std::exp(-.437*t.parallel),std::pow(10.,-.095),1e-10,"Rosina E parallel slab transmission");
    for(const auto& name:material_names()) {
        const auto material=make_material(name);
        require(material.is_pleochroic()==(name=="pink-sapphire"||name=="tourmaline"),"Profile classification");
        for(int i=0;i<=800;++i) {
            double nm=380+i*.5;
            const auto a=material.principal_absorption(nm);
            require(std::isfinite(a.parallel)&&std::isfinite(a.perpendicular)&&
                    a.parallel>=0&&a.perpendicular>=0,"Non-passive spectral pair");
            require(a.perpendicular==material.absorption(nm),"Scalar fallback changed");
            if(!material.is_pleochroic())require(a.parallel==a.perpendicular,"Legacy split");
        }
    }
    std::cout<<"PASS measured knots, decimal optical depth, interpolation, scalar presets\n";
}

void wave_test() {
    using namespace crystal;
    const Medium m{1.64,1.62,{0,1,0}};
    auto loss=[&](const Wave& wave){return segment_absorption(wave,m.axis,.1,1.1);};
    const auto o=eigenwave(m,{0,0,1},Mode::Ordinary);
    const auto e=eigenwave(m,{0,0,1},Mode::Extraordinary);
    near(loss(o),.1,1e-15,"Ordinary attenuation");
    near(loss(e),1.1,1e-15,"Extraordinary attenuation");
    const auto oblique=eigenwave(m,{0,1,1},Mode::Extraordinary);
    // D . k = 0. With equal y,z wave-normal components |Ey/Ez| = no^2/ne^2.
    const double ratio=std::pow(m.ordinary/m.extraordinary,4);
    near(loss(oblique),.1+ratio/(1+ratio),1e-13,"Field projection versus angle shortcut");
    near(loss(reversed(oblique)),loss(oblique),1e-14,"Reciprocal attenuation");
    near(segment_absorption(oblique,-m.axis,.1,1.1),loss(oblique),1e-14,"Axis reversal");
    auto complex=oblique;
    for(auto& z:complex.electric)z*=Complex{0,3};
    near(loss(complex),loss(oblique),1e-14,"Field normalization or complex phase");
    const auto axial=scatter_boundary(isotropic_wave(m.axis,field({1,0,0})),m.axis,Medium{},m);
    bool seen=false;
    for(int i=0;i<axial.count;++i)if(axial.branches[i].transmission) {
        const auto& wave=axial.branches[i].wave;
        require(wave.mode==Mode::Degenerate,"Axial branches should be coherent");
        near(loss(wave),.1,1e-15,"Axial polarization");
        seen=true;
    }
    require(seen,"No axial transmission");
    std::cout<<"PASS principal, oblique, complex, reversed and axial fields\n";
}

Mesh slab() {
    Mesh m;
    m.vertices={{-1,-1,-1},{1,-1,-1},{1,1,-1},{-1,1,-1},{-1,-1,1},{1,-1,1},{1,1,1},{-1,1,1}};
    m.triangles={{0,2,1},{0,3,2},{4,5,6},{4,6,7},{0,1,5},{0,5,4},{3,7,6},{3,6,2},{0,4,7},{0,7,3},{1,2,6},{1,6,5}};
    for(std::uint32_t i=0;i<m.triangles.size();++i)m.facet_ids.push_back(i/2);
    return m;
}

void account(const RenderResult& r) {
    const auto& s=r.stats;
    require(s.medium_errors==0&&s.depth_terminated==0&&
            s.paths==s.escaped+s.roulette_terminated+s.absorbed,"Terminal accounting");
    for(const auto v:r.linear_rgb)require(finite(v),"Non-finite pixel");
}

void plate_test(const Material& m) {
    // Independent two-sided uniform field solution. The first surface returns R.
    // After each pass another reflection multiplies the remaining power by R*T.
    RenderConfig c;
    c.width=c.height=3;c.spp=16384;c.threads=3;c.max_depth=256;
    c.yaw_deg=c.elevation_deg=0;c.fov_deg=5;c.optic_axis_elevation_deg=90;
    c.light="uniform";c.illuminant="e";c.birefringence="uniaxial";
    c.analyzer_enabled=true;
    for(bool parallel:{false,true}) {
        c.analyzer_angle_deg=parallel?90:0;
        double expected=0;
        for(int i=0;i<4000;++i) {
            const double w=380+(i+.5)*.1;
            const double n=parallel?m.ior_extraordinary(w):m.ior_ordinary(w);
            const auto a=m.principal_absorption(w);
            const double R=std::pow((n-1)/(n+1),2);
            const double T=std::exp(-2*(parallel?a.parallel:a.perpendicular));
            expected+=.5*cie_xyz(w).y*(R+(1-R)*(1-R)*T/(1-R*T))*.1/cie_y_integral();
        }
        const auto r=render(slab(),m,c);
        account(r);
        const auto Y=dot(r.linear_rgb[4],Vec3{.2126729,.7151522,.0721750});
        std::cout<<"Plate "<<m.name<<" "<<(parallel?"parallel":"perpendicular")
                 <<": predicted "<<expected<<" traced "<<Y<<"\n";
        near(Y,expected,.003,"Analyzer-resolved plate outside tolerance");
    }
}

void zoning_test() {
    const auto all=sapphire::fractions(-1,1);
    near(all.clear,.20,1e-14,"Clear band width");
    near(all.pink,.40,1e-14,"Pink band width");
    near(all.blue,.40,1e-14,"Blue band width");
    for(double mid:{-.81,-.59,-.20,0.,.16,.62,.73}) {
        const auto a=sapphire::fractions(-1,mid),b=sapphire::fractions(1,mid);
        for(auto field:{&sapphire::Zones::clear,&sapphire::Zones::pink,&sapphire::Zones::blue})
            near((1+mid)*(a.*field)+(1-mid)*(b.*field),2*(all.*field),1e-13,"Segment subdivision");
    }
    near(sapphire::fractions(.6,.6).blue,.5,1e-14,"Grazing a softened boundary");
    near(sapphire::fractions(-.4,-.4).pink,1.,1e-14,"Constant pink segment");
    near(sapphire::fractions(0,0).clear,1.,1e-14,"Constant clear segment");
    require(sapphire::blue_loss(700)>sapphire::blue_loss(450),"Blue spectral selectivity");
}

void cut_test(const Material& m) {
    RenderConfig c;
    c.width=c.height=14;c.spp=192;c.max_depth=256;c.threads=1;
    c.birefringence="uniaxial";c.pleochroism="on";c.light="light-tent";
    c.optic_axis_yaw_deg=66;c.optic_axis_elevation_deg=31;
    c.absorption_scale=.25;
    const auto mesh=make_cut("round");
    auto run=[&](){auto r=render(mesh,m,c);account(r);return r;};
    const auto a=run();
    require(a.stats.crystal_mode_conversions>0,"No mode conversion");
    auto diff=[](const RenderResult& x,const RenderResult& y){
        double d=0;
        for(std::size_t i=0;i<x.linear_rgb.size();++i)
            d+=length(x.linear_rgb[i]-y.linear_rgb[i]);
        return d/x.linear_rgb.size();
    };
    c.threads=3;c.pleochroism="auto";
    near(diff(a,run()),0,0,"Changing thread count or auto changed result");
    c.pleochroism="off";
    auto b=run();
    require(diff(a,b)>.01,"Paired attenuation had no effect");
    c.pleochroism="on";c.optic_axis_elevation_deg=87;
    require(diff(a,run())>.01,"Axis rotation had no effect");
    c.absorption_scale=0;
    auto transparent=run();
    c.pleochroism="off";
    near(diff(transparent,run()),0,0,"Zero concentration should remove dichroism");
    if(m.name=="pink-sapphire") {
        c.trans_zoning=true;
        near(diff(transparent,run()),0,0,"Zero concentration should remove zoning");
        c.absorption_scale=1;
        c.pleochroism="auto";
        auto zoned=run();
        c.trans_zoning=false;
        require(diff(zoned,run())>.01,"Zoning had no effect");
        c.trans_zoning=true;c.background="backlit";c.silk=.25;
        const auto silk=run();
        c.threads=1;
        near(diff(silk,run()),0,0,"Silk should be deterministic across thread counts");
        c.silk=0;
        require(diff(silk,run())>.001,"Silk had no effect");
        // Verify the scatter source independently of stochastic roulette.
        lighting::Environment<double> env;
        env.mode=lighting::EnvironmentMode::Uniform;env.fill=1;
        sapphire::Crystal crystal({{-1,-1,-1},{1,1,1}},{0,1,0},0,true,1,env,1);
        double strongest=1;
        for(int i=0;i<100;++i) {
            double w=1,L=0;
            crystal.travel({{i*.02-.99,-1,0},{0,1,0}},2,0,0,w,L);
            near(w+L,1,1e-12,"Silk must preserve a uniform radiance field");
            strongest=std::min(strongest,w);
        }
        require(strongest<std::exp(-.24),"Only unresolved haze was sampled");
    }
    std::cout<<"PASS "<<m.name<<" conversions, toggles, rotation, determinism and path closure\n";
}
} // namespace

int main() {
    try {
        spectra_test();wave_test();zoning_test();
        for(const auto& name:{"pink-sapphire","tourmaline"}) {
            auto m=make_material(name);
            plate_test(m);cut_test(m);
        }
    } catch(const std::exception& e) { std::cerr<<e.what()<<'\n';return 1; }
}
