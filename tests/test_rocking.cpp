#include "gemtrace/lighting.hpp"
#include "gemtrace/optimizer.hpp"
#include <algorithm>
#include <cmath>
#include <iostream>
#include <stdexcept>

using namespace gemtrace;
namespace {
int checks=0;
void expect(bool ok,const char* why) {
    ++checks;
    if(!ok)throw std::runtime_error(why);
}
void near(double a,double b) {expect(std::abs(a-b)<1e-10,"Numerical mismatch");}
template<class Operation> void reject(Operation op) {
    try {op();}catch(const std::invalid_argument&) {++checks;return;}
    throw std::runtime_error("Invalid request accepted");
}
}
int main() try {
    Signals a={{{1,1,1},6},{{.25,.25,.25},4},{{9,9,9},9}},b=a;
    near(compare_facets(a,b).motion,0);
    b[0]={{.5,.5,.5},3};
    b[1].xyz={.1,.25,.25};
    b[2].pixels=0;
    auto delta=compare_facets(a,b);
    expect(delta.matched==2&&delta.colour>0,"Visibility and hue");
    near(delta.motion,1.5/6.5);
    near(delta.flash_area,3./7);
    near(compare_facets(b,a).motion,delta.motion);
    reject([&]{compare_facets(a,{});});
    near(aset_band(-.01).y,0);near(aset_band(0).y,1);
    near(aset_band(std::sin(radians(45))).x,1);
    near(aset_band(std::sin(radians(74.99))).x,1);
    near(aset_band(std::sin(radians(75))).z,1);near(aset_band(1).z,1);

    RenderConfig c;
    c.width=c.height=16;c.spp=8;c.threads=2;c.max_depth=192;
    c.yaw_deg=90;c.elevation_deg=0;c.light="uniform";
    const auto clear=make_lighting(c);
    c.observer_deg=15;c.observer_opacity=.75;
    auto light=make_lighting(c);
    near(light.radiance({1,0,0}),clear.radiance({1,0,0})*.25);
    near(light.radiance({0,0,1}),clear.radiance({0,0,1}));
    near(lighting::convert<float>(light).radiance({1,0,0}),.25);
    c.yaw_deg=0;
    near(make_lighting(c).radiance({0,0,1}),.25);
    c.observer_opacity=0;
    near(make_lighting(c).radiance({0,0,1}),1);
    c.observer_opacity=2;reject([&]{validate_lighting_config(c);});
    c.observer_opacity=.75;c.elevation_deg=89.9;c.yaw_deg=25;c.light="studio";

    const auto base=default_cut_parameters("round");
    const auto mesh=make_cut("round",base);
    const auto mat=make_material("diamond");
    ProbeSettings s;
    s.frames=3;s.axes=2;s.rotation_deg=0;s.lights={"studio","stripboxes"};
    {
        // Compare the interior-mask transpose against direct application of
        // the same PSF to every source pixel. A broad kernel reaches the
        // replicated image edges so a symmetric gather would be incorrect.
        auto study=c;
        study.influence=true;
        auto probe=s;
        probe.axes=1;probe.lights.clear();
        std::vector<std::size_t> mask;
        probe.signal_writer=[&](int pane,std::size_t i,int,Vec3,Vec3) {
            if(pane==1)mask.push_back(i);
        };
        const auto raw=render_cpu(mesh,mat,study);
        expect(raw.leaders.size()==256,"Missing wavelength diagnostics");
        for(double blur:{0.,600.}) {
            probe.detector_fwhm=blur;
            mask.clear();
            const auto arc=measure(mesh,mat,study,probe);
            const auto& pane=arc.metrics.rocking->panes[1];
            const auto& d=pane.influence.value();
            expect(d.interior_pixels==mask.size(),"Influence silhouette");
            double peak=-1,squares=0;
            int index=-1;
            for(int j=0;j<256;++j) {
                RenderResult impulse;
                impulse.width=impulse.height=16;
                impulse.linear_rgb.resize(256);
                impulse.linear_rgb[j]={1,0,0};
                apply_detector(impulse,study.fov_deg,blur);
                double mass=0;
                for(auto i:mask)mass+=impulse.linear_rgb[i].x;
                const auto& candidate=raw.leaders[j];
                squares+=mass*mass*candidate.squared_y;
                if(candidate.peak_y*mass>peak) {
                    peak=candidate.peak_y*mass;
                    index=j;
                }
            }
            const double total=pane.brightness*mask.size();
            expect(index==16*d.y+d.x && d.sample==raw.leaders[index].sample,"Detector leader");
            near(d.share,peak/total);
            near(d.squared_share_sum,squares/(total*total));
            near(d.effective_paths*d.squared_share_sum,1.);
            near(d.omitted_brightness,pane.brightness*(1-d.share));
            expect(d.omitted_motion>=0 && d.omitted_motion<=1 && d.tir<=d.hits &&
                   d.inverse_survival>=1 && d.changed_pixels>0 && d.dark_flips<=mask.size(),"Influence bounds");
            auto plain=study;
            plain.influence=false;
            plain.threads=1;
            const auto control=measure(mesh,mat,plain,probe);
            expect(control.metrics.surface_hits==arc.metrics.surface_hits &&
                   control.metrics.roulette_terminated==arc.metrics.roulette_terminated &&
                   control.metrics.tir_events==arc.metrics.tir_events,"Diagnostics changed the path stream");
            for(std::size_t j=0;j<256;++j)
                near(length(arc.beauty.linear_rgb[j]-control.beauty.linear_rgb[j]),0);
            near(arc.metrics.fire,control.metrics.fire);
            near(arc.metrics.rocking->motion,control.metrics.rocking->motion);
        }
        study.keep_tir=true;
        const auto changed=measure(mesh,mat,study,probe);
        expect(changed.metrics.paths==6*16*16*8 && changed.metrics.surface_hits>0,
               "Continuation changed the path count");
        study.backend="auto";reject([&]{validate_render_config(study);});
        study.backend="cpu";study.birefringence="uniaxial";reject([&]{validate_render_config(study);});
        study.birefringence="off";
        probe.frames=1;probe.signal_writer={};reject([&]{measure(mesh,mat,study,probe);});
        probe.frames=3;probe.rotation_deg=1;reject([&]{measure(mesh,mat,study,probe);});
        probe.rotation_deg=0;study.dispersion_scale=0;reject([&]{measure(mesh,mat,study,probe);});
    }
    {
        auto probe=s;
        probe.axes=1;
        probe.lights.clear();
        auto split=c;
        split.wavelength_seed=123;
        split.dispersion_scale=0;
        std::vector<Signals> replay(3,Signals(mesh.triangles.size()+1));
        probe.signal_writer=[&](int pane,std::size_t pixel,int facet,Vec3 a,Vec3 b) {
            expect(pixel<256 && pane>=0 && pane<3 && finite(a),"Bad signal coordinates");
            near(length(a-b),0);
            auto& value=replay.at(pane).at(facet);
            value.xyz+=a;
            ++value.pixels;
        };
        const auto recorded=measure(mesh,mat,split,probe).metrics;
        near(recorded.fire,0);
        for(auto& frame:replay)for(auto& f:frame)if(f.pixels)f.xyz=f.xyz/double(f.pixels);
        for(int i=1;i<3;++i)
            near(compare_facets(replay[i-1],replay[i]).motion,
                 recorded.rocking->panes[i].change->motion);
        probe.frames=1;
        reject([&]{measure(mesh,mat,split,probe);});
    }
    {
        // Nested trajectories sample the same camera at every shared tilt.
        auto probe=s;
        probe.axes=1;probe.lights.clear();probe.tilt_deg=8;
        auto split=c;
        split.spp=8;split.wavelength_seed=19;
        probe.frames=33;
        const auto dense=measure(mesh,mat,split,probe).metrics;
        expect(dense.rocking->panes.size()==33 && dense.rocking->transitions==32,"Dense arc size");
        for(int i=0;i<33;++i)near(dense.rocking->panes[i].tilt,-8+i*.5);
        probe.frames=5;
        const auto coarse=measure(mesh,mat,split,probe).metrics;
        for(int i=0;i<5;++i){
            const auto& a=dense.rocking->panes[8*i];
            const auto& b=coarse.rocking->panes[i];
            near(a.brightness,b.brightness);near(a.fire,b.fire);near(a.extinction,b.extinction);
        }
        probe.frames=35;
        reject([&]{measure(mesh,mat,split,probe);});
    }
    const auto maps=render_maps(mesh,mat,c,s);
    near(maps.bands.x+maps.bands.y+maps.bands.z+maps.below+maps.unresolved,1);
    expect(maps.bands.x>0&&maps.bands.y>0&&maps.bands.z>0,"Empty angular band");
    int serial=0,progress=-1;
    auto result=measure(mesh,mat,c,s,[&](int p){expect(p>=progress&&p<=100,"Progress");progress=p;},
        [&](int index,const RenderResult& frame,const RenderResult& heat){
            expect(index==serial++&&frame.linear_rgb.size()==256&&heat.linear_rgb.size()==256,"Frame alignment");
        });
    const auto& m=result.metrics;
    const auto& r=*m.rocking;
    expect(progress==100&&serial==12&&r.panes.size()==12&&r.transitions==8,"Wrong panel count");
    expect(r.motion>0&&r.motion<=1&&r.flash_area<=1&&r.min_motion<=r.motion,"Motion bounds");
    double fire=0,ret=0,motion=0,min_ret=1,min_fire=1,ext=0;
    ProbeSettings single;single.rotation_deg=0;
    int i=0;
    for(const auto& p:r.panes) {
        expect(p.axis==i/6&&p.frame==(i/2)%3&&p.rig==s.lights[i%2],"Pane order");
        expect(p.change.has_value()==(p.frame!=0),"Transition crosses an axis or rig");
        near(p.tilt,(p.frame-1)*8.);
        if(p.change)motion+=p.change->motion;
        auto view=c;
        view.yaw_deg=p.yaw;view.elevation_deg=p.elevation;view.light=p.rig;
        const auto plain=measure(mesh,mat,view,single);
        near(p.upper,plain.metrics.upper);near(p.fire,plain.metrics.fire);
        near(p.window,plain.metrics.view.window());
        if(i==2)near(plain.metrics.view.window(),m.view.window());
        fire+=p.fire;ret+=p.upper;min_ret=std::min(min_ret,p.upper);
        min_fire=std::min(min_fire,p.fire);ext=std::max(ext,p.extinction);
        expect(m.worst_window>=p.window,"Missed pane window");
        ++i;
    }
    near(m.upper,ret/12);near(m.fire,fire/12);near(r.min_fire,min_fire);
    near(r.min_return,min_ret);near(r.max_extinction,ext);near(r.motion,motion/8);
    c.threads=1;
    const auto again=measure(mesh,mat,c,s).metrics;
    near(again.rocking->motion,r.motion);near(m.fire,again.fire);
    s.axes=1;s.frames=1;
    auto stationary=measure(mesh,mat,c,s).metrics;
    expect(stationary.rocking->transitions==0&&stationary.rocking->min_motion==0,"Static light series moved");
    s.axes=2;reject([&]{measure(mesh,mat,c,s);});
    s.frames=4;reject([&]{measure(mesh,mat,c,s);});
    s.frames=3;s.lights={"studio","studio"};reject([&]{measure(mesh,mat,c,s);});
    s.lights.clear();s.axes=1;
    c.elevation_deg=70;reject([&]{measure(mesh,mat,c,s);});c.elevation_deg=89.9;
    SearchSettings search;
    search.crown_span=search.pavilion_span=0;search.confirm=0;
    search.weights=preset_weights("motion");
    auto run=[&](ProbeSettings probe){return optimize("round",base,mat,c,probe,search);};
    reject([&]{run({});});
    search.risk=.25;
    auto grid=run(s);
    const auto& mid=*grid.rows.front().metrics;
    near(grid.rows.front().score,.75*mid.rocking->motion+.25*mid.rocking->min_motion);
    expect(mid.rocking->min_return<mid.upper,"Need different facet returns");
    search.min_return=.5*(mid.upper+mid.rocking->min_return);
    expect(run(s).rows.front().rejection.empty(),"Mean incorrectly rejected");
    search.worst_limits=true;
    expect(!run(s).rows.front().rejection.empty(),"Worst constraint ignored");
    search.weights=preset_weights("robust");search.min_return=0;search.risk=1.01;
    reject([&]{run(s);});
    std::cout<<"PASS "<<checks<<" rocking, observer, angular budget and risk checks\n";
    return 0;
} catch(const std::exception& ex) {
    std::cerr<<"FAIL "<<ex.what()<<'\n';
    return 1;
}
