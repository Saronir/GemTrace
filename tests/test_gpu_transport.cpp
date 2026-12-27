#include "gemtrace/gpu_transport.hpp"
#include "gemtrace/hip_backend.hpp"
#include <algorithm>
#include <bit>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>

using namespace gemtrace;

namespace {
void require(bool condition,const std::string& message) {
    if(!condition) throw std::runtime_error(message);
}
Mesh cube() {
    Mesh mesh;
    mesh.name="Portable transport test cube";
    mesh.vertices={{-1,-1,-1},{1,-1,-1},{1,1,-1},{-1,1,-1},
                   {-1,-1,1},{1,-1,1},{1,1,1},{-1,1,1}};
    mesh.triangles={{0,2,1},{0,3,2},{4,5,6},{4,6,7},
                    {0,1,5},{0,5,4},{3,7,6},{3,6,2},
                    {0,4,7},{0,7,3},{1,2,6},{1,6,5}};
    return mesh;
}
double luminance(Vec3 value) { return dot(value,Vec3{.2126729,.7151522,.0721750}); }
double mean_luminance(const RenderResult& result) {
    double sum=0;
    for(const auto pixel:result.linear_rgb) sum+=luminance(pixel);
    return sum/result.linear_rgb.size();
}
void check_paths(const RenderResult& result,int spp,bool normals=false) {
    const auto& s=result.stats;
    require(s.paths==static_cast<std::uint64_t>(result.width)*result.height*spp,"Requested sample count was not traced exactly");
    require(s.medium_errors==0,"A closed convex solid produced a medium-state error");
    for(const auto pixel:result.linear_rgb) require(finite(pixel),"Portable transport produced a nonfinite pixel");
    if(!normals) require(s.escaped+s.absorbed+s.roulette_terminated+s.depth_terminated+s.medium_errors==s.paths,
        "Terminal path accounting does not sum to the requested sample count");
}
double maximum_error(const RenderResult& a,const RenderResult& b) {
    require(a.linear_rgb.size()==b.linear_rgb.size(),"Mismatched comparison image dimensions");
    double result=0;
    for(std::size_t i=0;i<a.linear_rgb.size();++i) for(int channel=0;channel<3;++channel)
        result=std::max(result,std::abs(a.linear_rgb[i][channel]-b.linear_rgb[i][channel]));
    return result;
}
double relative_rms_error(const RenderResult& a,const RenderResult& b) {
    double error=0,power=0;
    for(std::size_t i=0;i<a.linear_rgb.size();++i) for(int channel=0;channel<3;++channel) {
        const double difference=a.linear_rgb[i][channel]-b.linear_rgb[i][channel];
        error+=difference*difference;power+=a.linear_rgb[i][channel]*a.linear_rgb[i][channel];
    }
    return std::sqrt(error/std::max(power,1e-30));
}
bool bitwise_equal(const RenderResult& a,const RenderResult& b) {
    if(a.linear_rgb.size()!=b.linear_rgb.size()) return false;
    for(std::size_t i=0;i<a.linear_rgb.size();++i) for(int channel=0;channel<3;++channel)
        if(std::bit_cast<std::uint64_t>(a.linear_rgb[i][channel])!=std::bit_cast<std::uint64_t>(b.linear_rgb[i][channel])) return false;
    const auto& x=a.stats;const auto& y=b.stats;
    return x.paths==y.paths && x.primary_hits==y.primary_hits && x.surface_hits==y.surface_hits &&
        x.tir_events==y.tir_events && x.escaped==y.escaped && x.roulette_terminated==y.roulette_terminated &&
        x.depth_terminated==y.depth_terminated && x.absorbed==y.absorbed && x.medium_errors==y.medium_errors;
}

bool same_trajectories(const RenderStats& x,const RenderStats& y) {
    return x.paths==y.paths && x.primary_hits==y.primary_hits && x.surface_hits==y.surface_hits &&
        x.tir_events==y.tir_events && x.escaped==y.escaped && x.roulette_terminated==y.roulette_terminated &&
        x.depth_terminated==y.depth_terminated && x.absorbed==y.absorbed && x.medium_errors==y.medium_errors;
}

void lighting_transport_checks() {
    RenderConfig config;
    config.backend="cpu";config.precision="double";config.threads=1;
    config.width=12;config.height=12;config.spp=256;config.max_depth=192;
    config.illuminant="d65";
    const auto gem=make_cut("round");
    const auto material=make_material("diamond");
    const auto studio=render(gem,material,config);
    const auto studio_float=gpu::render_portable<float>(gem,material,config);
    RenderResult soft_window;
    for(const std::string preset:{"soft-window","light-tent","stripboxes","adjusted-soft-window"}) {
        config.light=preset=="adjusted-soft-window" ? "soft-window" : preset;
        if(preset=="adjusted-soft-window") {
            config.light_rotation_deg=37;config.light_size=1.35;config.light_fill=.4;config.light_softness=.2;
        }
        const auto reference=render(gem,material,config);
        const auto portable_double=gpu::render_portable<double>(gem,material,config);
        const auto portable_float=gpu::render_portable<float>(gem,material,config);
        check_paths(reference,config.spp);check_paths(portable_double,config.spp);check_paths(portable_float,config.spp);
        require(reference.stats.primary_hits>reference.stats.paths/3 && reference.stats.surface_hits>reference.stats.primary_hits &&
                reference.stats.tir_events>0,preset+" fixture did not exercise gemstone transport");
        require(mean_luminance(reference)>.01,preset+" produced no meaningful illuminated film");
        require(same_trajectories(studio.stats,reference.stats),preset+" changed CPU optical trajectories");
        require(same_trajectories(studio_float.stats,portable_float.stats),preset+" changed float optical trajectories");
        const double double_error=maximum_error(reference,portable_double);
        const double float_error=relative_rms_error(reference,portable_float);
        double peak=0;
        for(const auto pixel:reference.linear_rgb) for(int channel=0;channel<3;++channel)
            peak=std::max(peak,std::abs(pixel[channel]));
        const double float_peak_error=maximum_error(reference,portable_float)/std::max(peak,1e-30);
        require(double_error<1e-9,preset+" portable double lighting differs from the CPU reference");
        // Rare float facet/path differences affect more than evaluation of the
        // same direction. The tent fixture exposes a v0.3.1 long-path split at
        // pixel 44, packet 12, lane 5 (53 double versus 40 float surface hits).
        // Guard both the whole film and its peak without weakening old gates.
        require(float_error<.005 && float_peak_error<.05,
            preset+" portable float lighting differs excessively from the CPU reference: RMS="+
            std::to_string(float_error)+", peak="+std::to_string(float_peak_error));
        if(preset=="soft-window") soft_window=reference;
        if(preset=="adjusted-soft-window")
            require(relative_rms_error(soft_window,reference)>.05,"Lighting controls did not materially change the rendered illumination");
        std::cout<<"PASS "<<preset<<" shared lighting transport: double max="<<double_error
                 <<", float relative RMS="<<float_error<<", float peak error="<<float_peak_error
                 <<", unchanged optical paths\n";
    }
}

void new_cut_material_transport_checks() {
    RenderConfig config;
    config.backend="cpu";config.precision="double";config.threads=1;
    config.width=12;config.height=8;config.spp=137;config.max_depth=192;
    config.yaw_deg=71;config.elevation_deg=14;config.seed=918273;
    config.light="dark-field";config.background="dark";config.light_fill=0;
    config.illuminant="d65";config.birefringence="off";
    auto filtered=config;
    filtered.source_polarizer_enabled=true;filtered.source_polarizer_angle_deg=37;
    filtered.analyzer_enabled=true;filtered.analyzer_angle_deg=73;
    for(const std::string cut:{"oval","pear","marquise","asscher","baguette","trillion"}) {
        const auto mesh=make_cut(cut,default_cut_parameters(cut));
        double maximum_double_error=0;
        for(const std::string name:{"quartz","moissanite"}) {
            // New low/high-index families stress different refraction/TIR
            // paths. Birefringence is explicitly off: these checks exercise
            // the portable isotropic backend, not crystal-ray execution.
            const auto material=make_material(name);
            const auto check=[&](const RenderResult& result,const std::string& state) {
                const std::string label=cut+"/"+name+" "+result.precision+" "+state;
                require(result.backend=="portable-host",label+" did not identify portable host execution");
                check_paths(result,config.spp);
                const auto& stats=result.stats;
                require(stats.depth_terminated==0,label+" reached the depth cap");
                require(stats.primary_hits>stats.paths/16 && stats.surface_hits>stats.primary_hits && stats.tir_events>0,
                    label+" missed meaningful internal gemstone transport");
                require(mean_luminance(result)>1e-8,label+" produced an empty dark-field image");
                require(stats.crystal_ordinary_segments==0 && stats.crystal_extraordinary_segments==0 &&
                        stats.crystal_mode_conversions==0,label+" silently enabled a different optical model");
            };
            const auto precise=gpu::render_portable<double>(mesh,material,config);
            const auto narrow=gpu::render_portable<float>(mesh,material,config);
            const auto precise_filtered=gpu::render_portable<double>(mesh,material,filtered);
            const auto narrow_filtered=gpu::render_portable<float>(mesh,material,filtered);
            check(precise,"unfiltered");check(narrow,"unfiltered");
            check(precise_filtered,"source/camera filters");check(narrow_filtered,"source/camera filters");
            require(same_trajectories(precise.stats,precise_filtered.stats) && same_trajectories(narrow.stats,narrow_filtered.stats),
                cut+"/"+name+" filters changed the sampled trajectories");
            // An ideal source polarizer followed by an analyzer is passive.
            // This whole-path check is independent of the chosen Stokes basis.
            require(mean_luminance(precise_filtered)<=mean_luminance(precise)+1e-9 &&
                    mean_luminance(narrow_filtered)<=mean_luminance(narrow)+1e-8,
                cut+"/"+name+" passive filters increased total photopic radiance");
            if(name=="quartz") {
                const auto reference=render(mesh,material,filtered);
                check_paths(reference,config.spp);
                maximum_double_error=maximum_error(reference,precise_filtered);
                require(maximum_double_error<1e-9,
                    cut+" filtered dark-field portable double differs from the CPU reference: "+std::to_string(maximum_double_error));
            }
        }
        std::cout<<"PASS new "<<cut<<" portable float/double dark-field, quartz/moissanite, source/camera filters: "
                 <<"8 renders x "<<config.width*config.height*config.spp<<" paths, zero medium/depth errors, CPU-double max="
                 <<maximum_double_error<<'\n';
    }
}

template<class Real> void batch_checks(const Mesh& mesh,const Material& material,RenderConfig config) {
    config.width=3;config.height=3;
    for(const int spp:{1,7,8,9,63,64,65,137}) {
        config.spp=spp;
        const auto a=gpu::render_portable<Real>(mesh,material,config,8);
        const auto b=gpu::render_portable<Real>(mesh,material,config,64);
        const auto c=gpu::render_portable<Real>(mesh,material,config,4096);
        check_paths(a,spp);
        require(bitwise_equal(a,b) && bitwise_equal(a,c),"Pixel or path counters depend on GPU sample batch size");
    }
}

template<class Real> void grazing_spawn_check() {
    gpu::Hit<Real> hit;
    hit.position={0,1,0};hit.outward_normal={0,1,0};
    const gpu::Vec3<Real> tangent{1,0,0};
    require(gpu::dot(tangent,hit.outward_normal)==Real(0),"Grazing spawn regression is not tangent");
    const auto reflected_inside=gpu::spawn_ray(hit,tangent,true,Real(1e-5));
    const auto outgoing_outside=gpu::spawn_ray(hit,tangent,false,Real(1e-5));
    require(gpu::dot(reflected_inside.origin-hit.position,hit.outward_normal)<Real(0),
        "A grazing inside reflection spawned outside its known medium");
    require(gpu::dot(outgoing_outside.origin-hit.position,hit.outward_normal)>Real(0),
        "A grazing outside ray spawned inside the solid");
}

void critical_exit_checks() {
    // Steps at 0 degrees elevation. These rounded vectors are from the ninth
    // intersection of pixel 33874, packet 1, lane 2 in a 320 x 320 preview.
    using V=gpu::Vec3<float>;
    const V wi{-.855553388596f,-.360791504383f,.371291995049f};
    const V n{.830681443214f,.556747972965f,-4.48614218673e-16f};
    constexpr float index=0x1.37500ep+1f;
    for(float eta:{index,index+.000006f}) {
        V next;
        gpu::DielectricAmplitudes<float> a;
        require(gpu::resolve_critical(wi,n,-gpu::dot(wi,n),eta,1.f,a,next),
                "Near-critical event skipped numerical refinement");
        const Vec3 incident=normalize(Vec3{wi.x,wi.y,wi.z}),normal=normalize(Vec3{n.x,n.y,n.z});
        const double st=eta*length(cross(incident,normal));
        require(a.total_internal_reflection==(st>=1) && a.total_internal_reflection==(eta>index),
                "Near-critical classification disagrees with normalized Snell angle");
        const auto reflected=gpu::normalize(gpu::reflect(wi,n));
        const auto r=gpu::interface_mueller(wi,reflected,n,eta,1.f,true,&a);
        if(a.total_internal_reflection) {
            require(a.ts==0 && a.tp==0 && std::abs(r(0,0)-1)<1e-6,"TIR leaked power");
        } else {
            require(std::abs(gpu::dot(next,n)+std::sqrt(1-st*st))<2e-7 &&
                    std::abs(gpu::length(next)-1)<2e-7,"Transmitted direction disagrees with Snell angle");
            const auto t=gpu::interface_mueller(wi,next,n,eta,1.f,false,&a);
            require(t(0,0)>0 && std::abs(r(0,0)+t(0,0)-1)<1e-6,"Lost near-critical transmitted power");
        }
    }

    RenderConfig c;
    c.width=c.height=320;c.spp=64;c.yaw_deg=13;c.elevation_deg=0;
    c.light_fill=.2;c.light_size=1.4;c.light_rotation_deg=32;
    c.source_polarizer_enabled=c.analyzer_enabled=true;c.analyzer_angle_deg=90;
    c.fluorescence.model="n3";c.fluorescence.uv_power=.25;
    c.fluorescence.visible_scale=.6;c.fluorescence.quantum_yield=.75;
    const gpu::HostScene<float> scene(make_cut("asscher",default_cut_parameters("asscher")),make_material("diamond"),c);
    const auto view=scene.view();
    const gpu::Ray<float> ray{view.camera.eye,{-0x1.2ffe54p-5f,0x1.6e7cd2p-4f,-0x1.fd97a6p-1f}};
    auto spectral=view.spectrum.at(491.746);
    spectral.n=index;
    // The preview drew reflection. Select transmission on the same ray to
    // exercise the old FMA failure without a multi-million-ray test.
    gpu::Rng rng(259);
    gpu::PathStats stats;
    const auto p=gpu::trace(ray,view,spectral,rng,stats);
    require(stats.surface_hits>=9 && stats.tir_events>=7 && !stats.medium_errors &&
            stats.escaped+stats.roulette_terminated+stats.depth_terminated+stats.absorbed==1 &&
            gpu::finite(p.stokes),"Side-on Asscher ray lost its medium");
    std::cout<<"PASS side-on fluorescent Asscher and both sides of the critical angle\n";
}

void replay_checks() {
    RenderConfig c;
    c.width=8;c.height=6;c.spp=17;c.elevation_deg=0;
    c.fluorescence.model="n3";
    const auto mesh=make_cut("old-european",default_cut_parameters("old-european"));
    const auto material=make_material("diamond");
    const gpu::HostScene<float> first(mesh,material,c);
    const gpu::HostScene<double> precise(mesh,material,c);
    std::vector<gpu::PixelAccum> film(c.width*c.height);
    for(std::size_t i=0;i<film.size();++i) gpu::accumulate_packets(first.view(),i,0,3,film[i]);
    const auto initial=gpu::finish_host_result(first,film);
    const auto reference=gpu::render_portable<double>(mesh,material,c);
    const std::vector<std::uint32_t> bad{19,28};
    int calls=0;
    const auto replay=[&](const auto& indices) {
        ++calls;
        require(indices==bad,"Double replay selected the wrong pixels");
        std::vector<gpu::PixelAccum> clean(indices.size());
        for(std::size_t j=0;j<indices.size();++j)
            for(int h=0;h<3;++h) gpu::accumulate_packets(precise.view(),indices[j],h,1,clean[j]);
        return clean;
    };
    gpu::check_medium(first.settings,film,true,replay);
    require(calls==0,"Clean film triggered a replay");
    for(auto i:bad) {
        auto& p=film[i];
        p.sum={1e8,1e8,1e8};p.stats={};p.stats.paths=17;p.stats.medium_errors=2;
        p.stats.escaped=15;p.first_medium_sample=7;
    }
    auto must_fail=[&](auto settings,bool automatic,auto callback) {
        try { (void)gpu::check_medium(settings,film,automatic,callback); }
        catch(const std::runtime_error&) { return; }
        throw std::runtime_error("Invalid or strict-precision film was accepted");
    };
    must_fail(first.settings,false,replay);
    must_fail(precise.settings,true,replay);
    require(calls==0,"Explicit precision or a failed double pass triggered a retry");
    for(int fault=0;fault<5;++fault) {
        must_fail(first.settings,true,[&](const auto& indices) {
            auto result=replay(indices);
            auto& p=result.back();
            if(fault==0) {p.stats={};p.stats.paths=p.stats.medium_errors=17;}
            if(fault==1) --p.stats.paths;
            if(fault==2) p.error=1;
            if(fault==3) p.sum.x=std::numeric_limits<double>::quiet_NaN();
            if(fault==4) result.pop_back();
            return result;
        });
        require(film[bad.front()].sum.x==1e8,"Failed retry partially overwrote the original film");
    }
    const auto retry=gpu::check_medium(first.settings,film,true,replay);
    require(retry.pixels==2 && retry.failed_paths==4,"Missing original medium error counts");
    const auto repaired=gpu::finish_host_result(first,film);
    check_paths(repaired,c.spp);
    for(std::size_t i=0;i<film.size();++i) {
        const auto& expected=i==bad[0]||i==bad[1] ? reference : initial;
        require(length(repaired.linear_rgb[i]-expected.linear_rgb[i])==0,
                "Replay changed an unaffected pixel or the original sample stream");
    }
    std::cout<<"PASS selective double replay, partial packet, strict modes and failed retry checks\n";
}

void round_girdle_packet_checks() {
    // These two primary packets exposed a nearest-hit ordering reversal in the
    // original float backend. Keep the user's full camera/RNG configuration,
    // but replay only the sixteen affected paths in this ordinary host suite.
    RenderConfig config;
    config.backend="hip";config.precision="float";
    config.width=256;config.height=256;config.spp=256;config.max_depth=192;
    config.seed=42;config.gpu_batch_spp=64;config.mode="beauty";
    config.light="studio";config.illuminant="d65";
    config.yaw_deg=25;config.elevation_deg=65;config.fov_deg=30;
    config.polarization=true;config.analyzer_enabled=false;
    const gpu::HostScene<float> scene(make_cut("round"),make_material("diamond"),config);
    const auto view=scene.view();
    struct Fixture { std::size_t pixel;int packet; };
    for(const Fixture fixture:{Fixture{17885,0},Fixture{37099,14}}) {
        gpu::PixelAccum accum{};
        gpu::accumulate_packets(view,fixture.pixel,fixture.packet,1,accum);
        const auto& stats=accum.stats;
        const std::string label="Float round girdle packet at pixel "+std::to_string(fixture.pixel)+": ";
        require(stats.paths==8 && stats.primary_hits==8 && stats.surface_hits>=16,
            label+"did not trace all eight entry/exit paths");
        require(accum.error==0 && stats.medium_errors==0,
            label+"failed spectral or medium consistency");
        require(gpu::finite(accum.sum) && gpu::finite(gpu::finalize_pixel(view.settings,accum)),
            label+"produced nonfinite film");
        require(stats.escaped+stats.absorbed+stats.roulette_terminated+stats.depth_terminated==8,
            label+"terminal accounting did not preserve all eight paths");
    }
    std::cout<<"PASS exact float round-girdle entry/exit packets (16 paths)\n";
}

template<class Real> void physical_checks(const Mesh& mesh,RenderConfig config) {
    // Match the runtime gate's sustained default-camera furnace. The larger
    // float fixture also exercises rare precision-sensitive surface events.
    config.width=16;config.height=16;config.spp=2048;config.max_depth=192;
    config.light="uniform";config.illuminant="e";config.yaw_deg=25;config.elevation_deg=65;
    const auto clear=gpu::render_portable<Real>(mesh,make_material("diamond"),config);
    check_paths(clear,config.spp);
    const double furnace=mean_luminance(clear);
    require(std::abs(furnace-1)<.01,"Portable clear dielectric fails the white-furnace check");
    require(clear.stats.depth_terminated==0,"Furnace check is biased by the maximum path depth");
    auto material=make_material("diamond");material.absorption_base_per_mm=.35;
    const auto absorbing=gpu::render_portable<Real>(mesh,material,config);
    check_paths(absorbing,config.spp);
    require(mean_luminance(absorbing)<furnace-.1,"Passive absorption did not reduce radiance");

    Material matched;matched.index_model=IndexModel::Tabulated;matched.samples={{380,1,0},{780,1,0}};
    config.width=3;config.height=3;config.spp=2048;config.yaw_deg=0;config.elevation_deg=0;config.fov_deg=5;
    const auto slab_clear=gpu::render_portable<Real>(mesh,matched,config);
    matched.samples={{380,1,.4},{780,1,.4}};
    const auto slab_absorbing=gpu::render_portable<Real>(mesh,matched,config);
    check_paths(slab_clear,config.spp);check_paths(slab_absorbing,config.spp);
    const double transmission=luminance(slab_absorbing.linear_rgb[4])/luminance(slab_clear.linear_rgb[4]);
    require(std::abs(transmission-std::exp(-.8))<.0002,"Portable index-matched slab fails Beer-Lambert attenuation");

    config.width=8;config.height=8;config.spp=65;config.yaw_deg=25;config.elevation_deg=65;config.fov_deg=30;
    config.light="studio";config.illuminant="d65";
    const auto gem=make_cut("round");
    const auto unfiltered=gpu::render_portable<Real>(gem,make_material("diamond"),config);
    config.analyzer_enabled=true;config.analyzer_angle_deg=17;
    const auto analyzer_a=gpu::render_portable<Real>(gem,make_material("diamond"),config);
    config.analyzer_angle_deg=107;
    const auto analyzer_b=gpu::render_portable<Real>(gem,make_material("diamond"),config);
    check_paths(unfiltered,config.spp);check_paths(analyzer_a,config.spp);check_paths(analyzer_b,config.spp);
    double identity_error=0,contrast=0;
    for(std::size_t i=0;i<unfiltered.linear_rgb.size();++i) for(int channel=0;channel<3;++channel) {
        identity_error=std::max(identity_error,std::abs(analyzer_a.linear_rgb[i][channel]+analyzer_b.linear_rgb[i][channel]-unfiltered.linear_rgb[i][channel]));
        contrast=std::max(contrast,std::abs(analyzer_a.linear_rgb[i][channel]-analyzer_b.linear_rgb[i][channel]));
    }
    require(identity_error<1e-11,"Orthogonal portable analyzers fail linear radiance identity");
    require(contrast>.001,"Portable analyzer check did not exercise polarization");
    std::cout<<"PASS "<<(std::is_same_v<Real,float> ? "float" : "double")
             <<" furnace Y="<<furnace<<", slab transmission="<<transmission<<", analyzer error="<<identity_error<<'\n';
}

struct TemporarySource {
    std::filesystem::path directory,path;
    TemporarySource() {
        directory=std::filesystem::temp_directory_path()/
            ("gemtrace-gpu-source-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
        std::filesystem::create_directory(directory);path=directory/"narrow.csv";
        std::ofstream out(path);
        out<<"wavelength_nm,relative_power\n380,0.05\n530.123,0.05\n530.123000005,100000000\n530.12300001,0.05\n780,0.05\n";
        if(!out) throw std::runtime_error("Could not write temporary illuminant fixture");
    }
    ~TemporarySource() { std::error_code ignored;std::filesystem::remove_all(directory,ignored); }
};

template<class Real> void spectral_checks(const Mesh& mesh,RenderConfig config,const TemporarySource& csv) {
    config.illuminant="auto";config.illuminant_csv=csv.path.string();
    Material custom;custom.index_model=IndexModel::Tabulated;
    custom.samples={{380,1.2,.01},{530.123,1.2,.01},{530.123000005,1.7,.8},{530.12300001,1.2,.01},{780,1.2,.01}};
    const gpu::HostScene<Real> scene(mesh,custom,config);
    const double wavelength=530.123000005;
    const auto sampled=scene.view().spectrum.at(wavelength);
    const double expected_source=scene.source.relative_power(wavelength)*cie_y_integral()/photopic_integral(scene.source);
    const double tolerance=std::is_same_v<Real,float> ? 2e-7 : 2e-14;
    require(std::abs(static_cast<double>(sampled.n)-custom.ior(wavelength))<tolerance*2,"Custom sub-float-resolution material index knot was lost");
    require(std::abs(static_cast<double>(sampled.sigma)-custom.absorption(wavelength))<tolerance,"Custom narrow absorption knot was lost");
    require(std::abs(static_cast<double>(sampled.source)/expected_source-1)<tolerance,"Custom narrow illuminant knot was lost");
    require(scene.material_knots.size()==custom.samples.size() && scene.source_knots.size()==scene.source.samples.size(),
        "Original CSV knots were replaced by a one-nanometre approximation");
    config.width=4;config.height=4;config.spp=17;
    const auto custom_cpu=render(mesh,custom,config);
    const auto custom_portable=gpu::render_portable<Real>(mesh,custom,config);
    check_paths(custom_portable,config.spp);
    require(relative_rms_error(custom_cpu,custom_portable)<(std::is_same_v<Real,float> ? 1e-4 : 1e-10),
        "Custom material/source transport differs from the CPU reference");
    config.illuminant_csv.clear();config.temperature_kelvin=2875;
    for(const std::string name:{"blackbody","office"}) {
        config.illuminant=name;
        const gpu::HostScene<Real> analytic(mesh,make_material("diamond"),config);
        for(const double nm:{380.0001,447.4231,550.314159,779.9999}) {
            const double expected=analytic.source.relative_power(nm)*cie_y_integral()/photopic_integral(analytic.source);
            require(std::abs(static_cast<double>(analytic.view().spectrum.at(nm).source)/expected-1)<tolerance,
                "Analytic source was evaluated through an auxiliary LUT");
        }
    }
}
} // namespace

int main() {
    try {
        const auto mesh=cube(),gem=make_cut("round");
        const auto material=make_material("diamond");
        grazing_spawn_check<float>();grazing_spawn_check<double>();
        std::cout<<"PASS grazing spawn origins remain in the post-interface medium\n";
        round_girdle_packet_checks();
        critical_exit_checks();
        replay_checks();
        RenderConfig config;
        config.backend="cpu";config.precision="double";config.threads=1;
        config.width=8;config.height=8;config.spp=129;config.max_depth=128;
        for(const std::string mode:{"beauty","normals","pathlength","leakage","dolp","docp"}) {
            config.mode=mode;
            const auto reference=render(gem,material,config);
            const auto portable_double=gpu::render_portable<double>(gem,material,config);
            const auto portable_float=gpu::render_portable<float>(gem,material,config);
            check_paths(reference,config.spp,mode=="normals");check_paths(portable_double,config.spp,mode=="normals");
            check_paths(portable_float,config.spp,mode=="normals");
            const double double_error=maximum_error(reference,portable_double);
            const double float_error=relative_rms_error(reference,portable_float);
            require(double_error<1e-9,"Portable double differs from CPU transport in "+mode+": "+std::to_string(double_error));
            require(float_error<.001,"Portable float differs excessively from CPU transport in "+mode+": "+std::to_string(float_error));
            std::cout<<"PASS "<<mode<<" CPU/portable double max="<<double_error<<", float relative RMS="<<float_error<<'\n';
        }
        config.mode="beauty";
        lighting_transport_checks();
        new_cut_material_transport_checks();
        for(const std::string cut:{"round","old-european","cushion","radiant","emerald"}) {
            auto varied=config;varied.width=12;varied.height=8;varied.spp=137;
            varied.yaw_deg=71;varied.elevation_deg=14;varied.seed=918273;
            for(const std::string preset:{"diamond","ruby","grey-spinel"}) {
                const auto result=gpu::render_portable<float>(make_cut(cut),make_material(preset),varied);
                require(result.stats.medium_errors==0,cut+"/"+preset+" produced "+std::to_string(result.stats.medium_errors)+" float medium-state errors");
                check_paths(result,varied.spp);
            }
        }
        std::cout<<"PASS float closed-medium accounting across five cuts and three materials\n";
        batch_checks<double>(mesh,material,config);batch_checks<float>(mesh,material,config);
        std::cout<<"PASS batch-size bitwise invariance and exact partial packet sample counts\n";
        physical_checks<double>(mesh,config);physical_checks<float>(mesh,config);
        const TemporarySource csv;
        spectral_checks<double>(mesh,config,csv);spectral_checks<float>(mesh,config,csv);
        std::cout<<"PASS original narrow CSV material/source knots and direct analytic illuminants\n";

        auto bad=config;bad.width=0;
        bool rejected=false;
        try { gpu::HostScene<float> invalid(mesh,material,bad); }
        catch(const std::invalid_argument&) { rejected=true; }
        require(rejected,"Direct portable API accepted invalid image dimensions");
        auto malformed=material;malformed.index_model=IndexModel::Tabulated;
        malformed.samples={{780,1.5,0},{380,1.5,0}};
        rejected=false;
        try { gpu::HostScene<float> invalid(mesh,malformed,config); }
        catch(const std::invalid_argument&) { rejected=true; }
        require(rejected,"Direct portable API accepted unsorted custom knots");

        if(const char* requested=std::getenv("GEMTRACE_TEST_HIP");requested && std::string(requested)=="1") {
            require(hip_backend_compiled(),"GEMTRACE_TEST_HIP=1 requires a HIP-enabled build");
            require(!hip_devices().empty(),"GEMTRACE_TEST_HIP=1 requires an accessible HIP GPU");
            config.width=8;config.height=8;config.spp=129;config.backend="hip";
            for(const std::string precision:{"float","double"}) {
                config.precision=precision;config.gpu_batch_spp=8;
                const auto a=render_hip(gem,material,config);
                config.gpu_batch_spp=64;
                const auto b=render_hip(gem,material,config);
                check_paths(a,config.spp);check_paths(b,config.spp);
                require(bitwise_equal(a,b),"Real HIP results changed with sample batch size");
                const auto host=precision=="double" ? gpu::render_portable<double>(gem,material,config) : gpu::render_portable<float>(gem,material,config);
                require(relative_rms_error(host,a)<.025,"Real HIP result differs excessively from shared host transport");
                require(a.backend=="hip" && a.precision==precision && a.device_id>=0 && !a.device_name.empty(),"Real HIP result omitted provenance");
                std::cout<<"PASS device "<<precision<<" transport on "<<a.device_name<<'\n';
            }
        } else {
            std::cout<<"SKIP HIP device execution (set GEMTRACE_TEST_HIP=1 on a HIP build with an accessible GPU)\n";
        }
        std::cout<<"All portable GPU transport checks passed.\n";
        return 0;
    } catch(const std::exception& error) {
        std::cerr<<"GPU transport test failed: "<<error.what()<<'\n';return 1;
    }
}
