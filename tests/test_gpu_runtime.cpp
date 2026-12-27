#include "gemtrace/hip_backend.hpp"
#include "gemtrace/optimizer.hpp"
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>

using namespace gemtrace;
namespace {
void require(bool ok,const std::string& text) {if(!ok)throw std::runtime_error(text);}
Mesh cube() {
    Mesh m;m.name="GPU validation slab";
    m.vertices={{-1,-1,-1},{1,-1,-1},{1,1,-1},{-1,1,-1},{-1,-1,1},{1,-1,1},{1,1,1},{-1,1,1}};
    m.triangles={{0,2,1},{0,3,2},{4,5,6},{4,6,7},{0,1,5},{0,5,4},{3,7,6},{3,6,2},{0,4,7},{0,7,3},{1,2,6},{1,6,5}};
    for(std::uint32_t i=0;i<m.triangles.size();++i)m.facet_ids.push_back(i/2);
    return m;
}
double y(Vec3 v) {return dot(v,Vec3{.2126729,.7151522,.0721750});}
double mean_y(const RenderResult& r) {double s=0;for(const auto& p:r.linear_rgb)s+=y(p);return s/r.linear_rgb.size();}
void check(const RenderResult& r,const RenderConfig& config) {
    require(r.backend=="hip"&&r.device_id>=0&&!r.device_name.empty(),"Result is not an identified HIP render");
    require(r.precision==config.precision,"GPU render did not use the requested arithmetic precision");
    require(r.width==config.width&&r.height==config.height&&
            r.linear_rgb.size()==static_cast<std::size_t>(config.width)*config.height,"GPU film dimensions are incorrect");
    const auto& s=r.stats;
    require(s.paths==static_cast<std::uint64_t>(config.width)*config.height*config.spp,
            "GPU render did not trace the requested sample count");
    require(s.medium_errors==0,"GPU render has medium-state errors");
    require(s.paths==s.escaped+s.roulette_terminated+s.depth_terminated+s.absorbed+s.medium_errors,"GPU terminal accounting mismatch");
    for(const auto& p:r.linear_rgb)require(finite(p),"GPU output contains nonfinite values");
}
bool same_trajectories(const RenderResult& a,const RenderResult& b) {
    const auto& x=a.stats;const auto& y=b.stats;
    return x.paths==y.paths&&x.primary_hits==y.primary_hits&&x.surface_hits==y.surface_hits&&
        x.tir_events==y.tir_events&&x.escaped==y.escaped&&x.roulette_terminated==y.roulette_terminated&&
        x.depth_terminated==y.depth_terminated&&x.absorbed==y.absorbed&&x.medium_errors==y.medium_errors;
}
bool identical(const RenderResult& a,const RenderResult& b) {
    if(a.linear_rgb.size()!=b.linear_rgb.size())return false;
    for(std::size_t i=0;i<a.linear_rgb.size();++i)for(int k=0;k<3;++k)
        if(std::bit_cast<std::uint64_t>(a.linear_rgb[i][k])!=std::bit_cast<std::uint64_t>(b.linear_rgb[i][k]))return false;
    return same_trajectories(a,b);
}

struct LightingCase {const char* name;bool adjusted;};
constexpr std::array<LightingCase,4> lighting_cases{{
    {"soft-window",false},{"light-tent",false},{"stripboxes",false},{"soft-window",true}
}};

RenderConfig lighting_config(const LightingCase& fixture) {
    RenderConfig c;
    c.backend="hip";c.precision="double";c.threads=1;
    c.width=12;c.height=12;c.spp=256;c.max_depth=192;c.seed=42;c.gpu_batch_spp=64;
    c.light=fixture.name;c.illuminant="d65";c.background="dark";c.mode="beauty";
    c.yaw_deg=25;c.elevation_deg=65;c.fov_deg=30;
    c.polarization=true;c.analyzer_enabled=false;
    if(fixture.adjusted) {
        c.light_rotation_deg=37;c.light_size=1.35;c.light_fill=.4;c.light_softness=.2;
    }
    return c;
}

double center_y(const RenderResult& r) {
    double sum=0;int count=0;
    for(int py=r.height/3;py<2*r.height/3;++py)for(int px=r.width/3;px<2*r.width/3;++px) {
        sum+=y(r.linear_rgb[static_cast<std::size_t>(py)*r.width+px]);++count;
    }
    return sum/count;
}

void check_lighting_image(const RenderResult& r,const RenderConfig& c,const std::string& label) {
    const auto expected=static_cast<std::uint64_t>(c.width)*c.height*c.spp;
    require(r.width==c.width&&r.height==c.height&&
            r.linear_rgb.size()==static_cast<std::size_t>(c.width)*c.height,label+": film dimensions differ");
    const auto& s=r.stats;
    require(s.paths==expected,label+": requested path count differs");
    require(s.medium_errors==0&&s.depth_terminated==0,label+": medium error or depth termination");
    require(s.escaped+s.roulette_terminated+s.absorbed==s.paths,label+": incomplete terminal accounting");
    require(s.primary_hits>s.paths/4&&s.surface_hits>s.primary_hits&&s.tir_events>0,
            label+": fixture did not exercise substantial gemstone transport");
    for(const auto& pixel:r.linear_rgb)require(finite(pixel),label+": nonfinite film");
    // This crop lies inside the gem. A visible background cannot satisfy it.
    require(center_y(r)>.001,label+": gemstone interior is dark");
}

struct ImageError {double relative_rms=0,relative_peak=0;};
ImageError image_error(const RenderResult& reference,const RenderResult& actual) {
    require(reference.linear_rgb.size()==actual.linear_rgb.size(),"Lighting comparison dimensions differ");
    double difference_squared=0,reference_squared=0,maximum_difference=0,maximum_reference=0;
    for(std::size_t i=0;i<reference.linear_rgb.size();++i)for(int channel=0;channel<3;++channel) {
        const double a=reference.linear_rgb[i][channel],b=actual.linear_rgb[i][channel],difference=a-b;
        difference_squared+=difference*difference;reference_squared+=a*a;
        maximum_difference=std::max(maximum_difference,std::abs(difference));
        maximum_reference=std::max(maximum_reference,std::abs(a));
    }
    return {std::sqrt(difference_squared/std::max(reference_squared,1e-30)),
            maximum_difference/std::max(maximum_reference,1e-30)};
}

void lighting_checks(const Mesh& gem,const Material& material) {
    RenderResult default_cpu;
    std::array<RenderResult,2> default_gpu;
    for(std::size_t fixture_index=0;fixture_index<lighting_cases.size();++fixture_index) {
        const auto fixture=lighting_cases[fixture_index];
        const std::string label=std::string(fixture.name)+(fixture.adjusted?" adjusted":" default");
        auto c=lighting_config(fixture);
        auto cpu_config=c;cpu_config.backend="cpu";cpu_config.precision="double";
        const auto reference=render(gem,material,cpu_config);
        require(reference.backend=="cpu"&&reference.precision=="double","Lighting reference is not the CPU double renderer");
        check_lighting_image(reference,cpu_config,"CPU "+label);
        if(fixture_index==0)default_cpu=reference;
        else {
            require(same_trajectories(default_cpu,reference),"Lighting changed CPU transport trajectories");
            require(image_error(default_cpu,reference).relative_rms>.05,"Lighting preset or controls did not change CPU radiance");
        }
        std::size_t precision_index=0;
        for(const auto precision:{"double","float"}) {
            c.precision=precision;
            const auto actual=render(gem,material,c);check(actual,c);
            check_lighting_image(actual,c,std::string(precision)+" GPU "+label);
            const auto error=image_error(reference,actual);
            const bool is_double=c.precision=="double";
            // These exact 256-spp fixtures reach 0.00279 RMS / 0.03233 peak
            // error in ordinary and FMA host float builds: one long internal
            // path differs from double. Bound both the full film and outliers,
            // leaving margin for device arithmetic; keep double much tighter.
            const double rms_limit=is_double?1e-8:.01;
            const double peak_limit=is_double?1e-7:.075;
            if(!(error.relative_rms<rms_limit&&error.relative_peak<peak_limit)) {
                std::ostringstream message;
                message<<precision<<" GPU lighting differs from CPU for "<<label
                       <<" (relative RMS="<<error.relative_rms<<", relative peak="<<error.relative_peak<<")";
                throw std::runtime_error(message.str());
            }
            if(fixture_index==0)default_gpu[precision_index]=actual;
            else {
                require(same_trajectories(default_gpu[precision_index],actual),"Lighting changed GPU transport trajectories");
                require(image_error(default_gpu[precision_index],actual).relative_rms>.05,
                        "Lighting preset or controls did not change GPU radiance");
            }
            std::cout<<"PASS "<<precision<<" GPU lighting "<<label<<": CPU relative RMS="
                     <<error.relative_rms<<", relative peak="<<error.relative_peak
                     <<", center Y="<<center_y(actual)<<'\n';
            ++precision_index;
        }
    }
}

double film_peak(const RenderResult& image) {
    double peak=0;
    for(const auto& pixel:image.linear_rgb)for(int channel=0;channel<3;++channel)
        peak=std::max(peak,std::abs(pixel[channel]));
    return peak;
}

void check_feature_image(const RenderResult& image,const RenderConfig& config,const std::string& label,
                         std::uint64_t primary_divisor=4) {
    require(image.width==config.width&&image.height==config.height&&
            image.linear_rgb.size()==static_cast<std::size_t>(config.width)*config.height,
            label+": incorrect film dimensions");
    const auto& stats=image.stats;
    require(stats.paths==static_cast<std::uint64_t>(config.width)*config.height*config.spp,
            label+": requested sample count was not traced exactly");
    require(stats.primary_hits>stats.paths/primary_divisor,label+": insufficient gemstone coverage ("+
            std::to_string(stats.primary_hits)+" of "+std::to_string(stats.paths)+" paths)");
    require(stats.medium_errors==0&&stats.depth_terminated==0,label+": medium error or depth termination");
    require(stats.paths==stats.escaped+stats.roulette_terminated+stats.absorbed,
            label+": incomplete terminal accounting");
    require(stats.crystal_ordinary_segments==0&&stats.crystal_extraordinary_segments==0&&
            stats.crystal_mode_conversions==0,label+": isotropic fixture recorded crystal transport");
    for(const auto& pixel:image.linear_rgb)require(finite(pixel),label+": nonfinite film");
}

// Renderer injection lets the same small fixtures be checked on portable-host
// transport without changing or claiming the identity of an actual HIP result.
template<class Renderer>
void source_darkfield_checks(const std::string& label,const std::string& precision,Renderer renderer) {
    const auto mesh=cube();
    Material matched;matched.index_model=IndexModel::Tabulated;matched.samples={{380,1,0},{780,1,0}};
    RenderConfig c;c.backend="hip";c.precision=precision;c.threads=1;
    c.width=6;c.height=6;c.spp=256;c.max_depth=192;c.seed=42;c.gpu_batch_spp=64;
    c.light="uniform";c.illuminant="e";c.yaw_deg=23;c.elevation_deg=51;c.fov_deg=30;
    c.polarization=true;c.birefringence="off";
    const auto render_checked=[&](const Mesh& shape,const Material& material,const std::string& name) {
        auto result=renderer(shape,material,c);
        check_feature_image(result,c,label+" "+name);
        return result;
    };
    const auto original=render_checked(mesh,matched,"matched reference");
    require(original.stats.surface_hits==2*original.stats.primary_hits&&original.stats.tir_events==0&&
            original.stats.escaped==original.stats.paths,label+": matched slab did not traverse both interfaces");
    require(center_y(original)>.1,label+": matched reference has no transmitted light");
    c.source_polarizer_enabled=true;c.source_polarizer_angle_deg=0;
    const auto filtered=render_checked(mesh,matched,"source filter");
    c.analyzer_enabled=true;c.analyzer_angle_deg=0;
    const auto parallel=render_checked(mesh,matched,"parallel analyzer");
    c.analyzer_angle_deg=90;
    const auto crossed=render_checked(mesh,matched,"crossed analyzer");
    c.analyzer_angle_deg=45;
    const auto diagonal=render_checked(mesh,matched,"45-degree analyzer");
    require(same_trajectories(original,filtered)&&same_trajectories(original,parallel)&&
            same_trajectories(original,crossed)&&same_trajectories(original,diagonal),
            label+": filters changed index-matched trajectories");
    double half_error=0,parallel_error=0,crossed_error=0,diagonal_error=0;
    for(std::size_t i=0;i<original.linear_rgb.size();++i)for(int channel=0;channel<3;++channel) {
        const double reference=original.linear_rgb[i][channel];
        half_error=std::max(half_error,std::abs(filtered.linear_rgb[i][channel]-.5*reference));
        parallel_error=std::max(parallel_error,std::abs(parallel.linear_rgb[i][channel]-.5*reference));
        crossed_error=std::max(crossed_error,std::abs(crossed.linear_rgb[i][channel]));
        diagonal_error=std::max(diagonal_error,std::abs(diagonal.linear_rgb[i][channel]-.25*reference));
    }
    const double tolerance=precision=="double"?1e-11:2e-5;
    const double scale=std::max(1.,film_peak(original));
    require(std::max({half_error,parallel_error,crossed_error,diagonal_error})<tolerance*scale,
            label+": source filter violates half-power transmission or Malus law");
    std::cout<<"PASS "<<label<<" source half-power/Malus: half="<<half_error/scale
             <<", parallel="<<parallel_error/scale<<", crossed="<<crossed_error/scale
             <<", diagonal="<<diagonal_error/scale<<'\n';

    // Absorption suppresses the continued path, isolating source filtering at
    // the deterministic first-reflection endpoint rather than only at escape.
    auto plate=mesh;for(auto& vertex:plate.vertices){vertex.x*=10;vertex.z*=10;vertex.y*=.1;}
    Material black;black.index_model=IndexModel::Tabulated;black.samples={{380,1.5,10000},{780,1.5,10000}};
    c.width=3;c.height=3;c.spp=512;c.fov_deg=5;c.yaw_deg=0;c.elevation_deg=90-std::atan(1.5)*180/pi;
    c.analyzer_enabled=false;c.source_polarizer_enabled=false;
    const auto reflection=render_checked(plate,black,"Brewster reference");
    require(reflection.stats.absorbed>0,label+": Brewster plate did not absorb continued paths");
    c.source_polarizer_enabled=true;c.source_polarizer_angle_deg=0;
    const auto s_reflection=render_checked(plate,black,"Brewster source s");
    c.source_polarizer_angle_deg=90;
    const auto p_reflection=render_checked(plate,black,"Brewster source p");
    require(same_trajectories(reflection,s_reflection)&&same_trajectories(reflection,p_reflection),
            label+": source filter changed absorbing-plate trajectories");
    const double reference_y=y(reflection.linear_rgb[4]);
    require(reference_y>.01,label+": Brewster reference is dark");
    const double s_ratio=y(s_reflection.linear_rgb[4])/reference_y;
    const double p_ratio=y(p_reflection.linear_rgb[4])/reference_y;
    require(s_ratio>.98&&s_ratio<1.02&&p_ratio<.002&&p_ratio>=-tolerance,
            label+": source polarizer was not applied correctly to first reflection");
    std::cout<<"PASS "<<label<<" source-filtered first reflection: s/unpolarized="
             <<s_ratio<<", p/unpolarized="<<p_ratio<<'\n';

    c.width=12;c.height=12;c.spp=256;c.fov_deg=30;c.yaw_deg=25;c.elevation_deg=65;
    c.light="dark-field";c.background="dark";c.light_fill=0;c.illuminant="d65";
    c.source_polarizer_enabled=false;
    const auto empty_field=render_checked(mesh,matched,"matched dark field");
    require(empty_field.stats.surface_hits==2*empty_field.stats.primary_hits&&
            empty_field.stats.escaped==empty_field.stats.paths&&empty_field.stats.tir_events==0,
            label+": matched dark-field fixture did not transmit through the slab");
    require(film_peak(empty_field)==0,label+": matched dark field is not exactly black");
    const auto gem=make_cut("round");const auto diamond=make_material("diamond");
    const auto darkfield=render_checked(gem,diamond,"diamond dark field");
    require(darkfield.stats.surface_hits>darkfield.stats.primary_hits&&darkfield.stats.tir_events>0&&
            film_peak(darkfield)>.01,label+": dark field did not illuminate real gemstone transport");
    c.source_polarizer_enabled=true;c.source_polarizer_angle_deg=37;
    const auto polarized=render_checked(gem,diamond,"polarized diamond dark field");
    require(film_peak(polarized)>.01,label+": polarized gemstone field is dark");
    c.analyzer_enabled=true;c.analyzer_angle_deg=17;
    const auto a=render_checked(gem,diamond,"dark-field analyzer 17");
    c.analyzer_angle_deg=107;
    const auto b=render_checked(gem,diamond,"dark-field analyzer 107");
    require(same_trajectories(darkfield,polarized)&&same_trajectories(polarized,a)&&same_trajectories(polarized,b),
            label+": source/analyzer changed gemstone trajectories");
    double sum_error=0,contrast=0;
    for(std::size_t i=0;i<polarized.linear_rgb.size();++i)for(int channel=0;channel<3;++channel) {
        sum_error=std::max(sum_error,std::abs(a.linear_rgb[i][channel]+b.linear_rgb[i][channel]-polarized.linear_rgb[i][channel]));
        contrast=std::max(contrast,std::abs(a.linear_rgb[i][channel]-b.linear_rgb[i][channel]));
    }
    const double polarized_scale=std::max(1.,film_peak(polarized));
    require(sum_error/polarized_scale<(precision=="double"?1e-11:2e-6),
            label+": orthogonal analyzers do not conserve the source-polarized film");
    require(contrast>.001,label+": source/analyzer fixture has no polarization contrast");
    std::cout<<"PASS "<<label<<" dark field: matched peak="<<film_peak(empty_field)
             <<", gem peak="<<film_peak(darkfield)<<", source+analyzer sum error="<<sum_error/polarized_scale
             <<", contrast="<<contrast<<'\n';
}

struct NewCutCase {const char* cut;const char* material;};
constexpr std::array<NewCutCase,6> new_cut_cases{{
    {"oval","quartz"},{"pear","moissanite"},{"marquise","quartz"},
    {"asscher","moissanite"},{"baguette","quartz"},{"trillion","moissanite"}
}};

template<class Renderer>
void new_cut_checks(const std::string& label,const std::string& precision,Renderer renderer) {
    RenderConfig c;c.backend="hip";c.precision=precision;c.threads=1;
    c.width=12;c.height=8;c.spp=137;c.max_depth=192;c.seed=918273;c.gpu_batch_spp=64;
    c.yaw_deg=71;c.elevation_deg=14;c.fov_deg=30;
    c.light="dark-field";c.background="dark";c.light_fill=0;c.illuminant="d65";
    c.mode="beauty";c.polarization=true;c.birefringence="off";
    for(const auto& fixture:new_cut_cases) {
        const auto shape=make_cut(fixture.cut,default_cut_parameters(fixture.cut));
        const auto material=make_material(fixture.material);
        const std::string name=label+" "+fixture.cut+"/"+fixture.material;
        c.source_polarizer_enabled=false;c.analyzer_enabled=false;
        const auto unfiltered=renderer(shape,material,c);
        // These side-view elongated cuts cover 20--45% of the fixed frame.
        // More than one sixth of all paths must still enter the gemstone.
        check_feature_image(unfiltered,c,name+" unfiltered",6);
        c.source_polarizer_enabled=true;c.source_polarizer_angle_deg=37;
        c.analyzer_enabled=true;c.analyzer_angle_deg=73;
        const auto filtered=renderer(shape,material,c);
        check_feature_image(filtered,c,name+" source/analyzer",6);
        require(same_trajectories(unfiltered,filtered),name+": filters changed optical trajectories");
        for(const auto* image:{&unfiltered,&filtered}) {
            require(image->stats.surface_hits>image->stats.primary_hits&&image->stats.tir_events>0,
                    name+": insufficient internal dielectric transport");
            require(mean_y(*image)>1e-8,name+": dark field did not produce a nonzero gemstone image");
        }
        const double tolerance=precision=="double"?1e-10:2e-5;
        require(mean_y(filtered)<=mean_y(unfiltered)+tolerance*std::max(1.,mean_y(unfiltered)),
                name+": passive source/camera filters amplified the image");
        std::cout<<"PASS "<<name<<" (isotropic): paths="<<unfiltered.stats.paths
                 <<", primary="<<unfiltered.stats.primary_hits<<", surfaces="<<unfiltered.stats.surface_hits
                 <<", TIR="<<unfiltered.stats.tir_events<<", medium="<<unfiltered.stats.medium_errors
                 <<", depth="<<unfiltered.stats.depth_terminated<<", Y="<<mean_y(unfiltered)
                 <<", filtered Y="<<mean_y(filtered)<<'\n';
    }
}
}
int main(int argc,char** argv) {
    bool required=false;
    for(int i=1;i<argc;++i) {
        if(std::string(argv[i])=="--require-device")required=true;
        else {std::cerr<<"Usage: test_gpu_runtime [--require-device]\n";return 2;}
    }
    try {
        std::string unavailable;
        if(!hip_backend_compiled())unavailable="HIP backend is not compiled";
        else if(hip_devices().empty())unavailable="No HIP device detected";
        if(!unavailable.empty()) {
            std::cout<<(required?"FAIL: ":"SKIP: ")<<unavailable<<"; GPU execution has not been validated\n";
            return required?1:77;
        }
        const auto mesh=cube();const auto gem=make_cut("round",CutParams{});
        for(const auto precision:{"double","float"}) {
            auto custom=default_cut_parameters("old-european");
            custom.table_ratio=.465;custom.crown_angle_deg=38;custom.pavilion_angle_deg=42;
            custom.culet_ratio=.02;custom.lower_half_ratio=.50;
            RenderConfig face;
            face.backend="hip";face.precision=precision;face.width=face.height=64;
            face.spp=32;face.elevation_deg=89.9;face.max_depth=192;
            face.observer_deg=15;face.observer_opacity=.75;
            const auto adjusted=render(make_cut("old-european",custom),make_material("diamond"),face);
            check(adjusted,face);
            require(adjusted.stats.tir_events>0&&mean_y(adjusted)>0,"No signal from adjusted OEC");
            // Explicit precision disables automatic replay. Exercise the
            // side-on viewer camera with both the open culet and crossed filters.
            for(const std::string cut:{"old-european","asscher"}) {
                auto shape=default_cut_parameters(cut);
                RenderConfig side;
                side.backend="hip";side.precision=precision;side.width=side.height=320;
                side.spp=64;side.elevation_deg=0;side.fluorescence.model="n3";
                if(cut=="old-european") {
                    shape.culet_ratio=.12;
                    side.light="soft-window";side.light_fill=.05;side.light_size=1.1;side.light_rotation_deg=20;
                    side.fluorescence.uv_power=.30;side.fluorescence.visible_scale=.24;
                    side.fluorescence.quantum_yield=.8;
                } else {
                    side.yaw_deg=13;side.light_fill=.2;side.light_size=1.4;side.light_rotation_deg=32;
                    side.source_polarizer_enabled=side.analyzer_enabled=true;side.analyzer_angle_deg=90;
                    side.fluorescence.uv_power=.25;side.fluorescence.visible_scale=.60;
                    side.fluorescence.quantum_yield=.75;
                }
                const auto result=render(make_cut(cut,shape),make_material("diamond"),side);
                check(result,side);
                require(result.stats.replayed_pixels==0 && result.stats.tir_events>0 &&
                        result.pump.emitted>0 && mean_y(result)>0,"Invalid side-on HIP transport");
                std::cout<<"PASS "<<precision<<" HIP "<<cut<<" at 0 degrees, "
                         <<result.stats.paths<<" paths, zero medium errors\n";
            }
            RenderConfig c;c.backend="hip";c.precision=precision;
            c.width=16;c.height=16;c.spp=2048;c.max_depth=192;c.light="uniform";
            const auto furnace=render(mesh,make_material("diamond"),c);check(furnace,c);
            require(furnace.stats.primary_hits>0&&furnace.stats.surface_hits>furnace.stats.primary_hits,
                    "GPU furnace did not exercise transmission through the dielectric");
            require(furnace.stats.tir_events>0,"GPU diamond furnace did not exercise total internal reflection");
            require(std::abs(mean_y(furnace)-1)<.006,"GPU white furnace is outside tolerance");
            require(furnace.stats.depth_terminated==0,"GPU furnace hit its depth cap");
            std::cout<<"PASS "<<precision<<" GPU furnace Y="<<mean_y(furnace)<<" on "<<furnace.device_name<<'\n';

            auto glow=c;
            glow.spp=128;
            glow.fluorescence.model="n3";
            glow.fluorescence.visible_scale=0;
            glow.fluorescence.visible_extinction=.07;
            const auto uv=render(gem,make_material("diamond"),glow);
            check(uv,glow);
            require(uv.pump.emitted>0&&mean_y(uv)>0,"GPU UV-only render was dark");
            glow.fluorescence.quenching=.5;
            const auto half=render(gem,make_material("diamond"),glow);
            check(half,glow);
            require(same_trajectories(half,uv)&&std::abs(mean_y(half)/mean_y(uv)-.5)<1e-6,
                    "GPU quenching or path pairing failed");
            glow.fluorescence.quenching=1;
            const auto dark=render(gem,make_material("diamond"),glow);
            check(dark,glow);
            require(mean_y(dark)==0&&dark.pump.absorbed_n3>0,"GPU full quenching failed");
            std::cout<<"PASS "<<precision<<" GPU N3 emission and extinction\n";

            // Run the new measurement and search paths on an actual device.
            // The directional quadrature always uses the CPU reference.
            auto study=c;
            study.spp=32;study.light="soft-window";study.elevation_deg=89.9;
            SearchSettings search;
            search.table_span=search.crown_span=0;
            search.confirm=1;
            const auto result=optimize("round",CutParams{},make_material("diamond"),study,{},search);
            check(result.base,study);
            require(result.feasible==3&&result.winner>=0&&result.rows[result.winner].confirmation,
                    "GPU optimization failed to recheck a feasible design");
            const auto& first=result.rows.front();
            require(first.metrics->paths==3*result.base.stats.paths&&first.confirmation->paths==4*first.metrics->paths,
                    "GPU analysis sample counts differ");
            const auto& m=*first.confirmation;
            require(m.probe_grid==4&&std::abs(m.upper+m.lower+m.glare+m.absorbed+m.residual-1)<1e-9,
                    "GPU analysis has an invalid directional reference");
            search.weights=preset_weights("fire");
            search.min_return=.74;
            const auto constrained=optimize("round",CutParams{},make_material("diamond"),study,{},search);
            check(constrained.base,study);
            require(constrained.winner>=0&&constrained.feasible>0&&constrained.feasible<3,
                    "GPU return constraint did not separate feasible and excluded designs");
            const auto& chosen=constrained.rows[constrained.winner];
            require(chosen.metrics&&chosen.confirmation&&chosen.metrics->upper>=search.min_return&&
                    chosen.confirmation->upper>=search.min_return,"GPU winner below minimum return");
            for(const auto& row:constrained.rows)if(row.confirmation&&row.rejection.empty())
                require(row.confirmation->fire<=chosen.confirmation->fire,"Wrong GPU maximum-fire winner");
            auto n3=study;
            n3.fluorescence.model="n3";
            n3.fluorescence.uv_power=.3;
            n3.fluorescence.visible_scale=.45;
            n3.fluorescence.quantum_yield=.8;
            search.weights=preset_weights("glow");
            const auto emission=optimize("round",CutParams{},make_material("diamond"),n3,{},search);
            check(emission.base,n3);
            require(emission.winner>=0&&emission.rows[emission.winner].confirmation.has_value(),
                    "GPU glow recheck failed");
            const auto& lit=*emission.rows[emission.winner].confirmation;
            require(lit.fluorescence&&lit.fluorescence->delta_y>0&&lit.upper>=search.min_return,
                    "GPU glow signal or return floor failed");
            require(emission.rows.front().metrics->upper==first.metrics->upper,
                    "Emitted light changed passive return");
            for(const auto& row:emission.rows)if(row.confirmation&&row.rejection.empty())
                require(row.confirmation->fluorescence->delta_y<=lit.fluorescence->delta_y,
                        "Wrong GPU maximum-glow winner");
            std::cout<<"PASS "<<precision<<" GPU optical measurements and cut optimization\n";

            Material matched;matched.index_model=IndexModel::Tabulated;matched.samples={{380,1,0},{780,1,0}};
            c.width=3;c.height=3;c.spp=4096;c.elevation_deg=0;c.yaw_deg=0;c.fov_deg=5;
            const auto clear=render(mesh,matched,c);check(clear,c);
            require(clear.stats.primary_hits>0&&clear.stats.surface_hits==2*clear.stats.primary_hits,
                    "GPU index-matched slab did not traverse entry and exit surfaces");
            require(clear.stats.tir_events==0&&clear.stats.escaped==clear.stats.paths,
                    "GPU index-matched clear slab did not transmit every path without TIR");
            matched.samples={{380,1,.4},{780,1,.4}};
            const auto absorbing=render(mesh,matched,c);check(absorbing,c);
            require(same_trajectories(clear,absorbing),"Moderate slab absorption changed the paired geometric trajectories");
            require(y(clear.linear_rgb[4])>0,"GPU slab reference pixel is dark");
            const double transmission=y(absorbing.linear_rgb[4])/y(clear.linear_rgb[4]);
            require(std::abs(transmission-std::exp(-.8))<.00025,"GPU slab attenuation fails analytic reference");
            std::cout<<"PASS "<<precision<<" GPU slab transmission="<<transmission<<'\n';

            c.width=12;c.height=12;c.spp=256;c.light="studio";c.illuminant="d65";
            c.yaw_deg=25;c.elevation_deg=65;c.fov_deg=30;
            const auto total=render(gem,make_material("diamond"),c);check(total,c);
            c.analyzer_enabled=true;c.analyzer_angle_deg=0;
            const auto horizontal=render(gem,make_material("diamond"),c);check(horizontal,c);
            c.analyzer_angle_deg=90;
            const auto vertical=render(gem,make_material("diamond"),c);check(vertical,c);
            require(same_trajectories(total,horizontal)&&same_trajectories(total,vertical),
                    "A camera analyzer changed the paired transport trajectories");
            double err=0,scale=1,contrast=0;
            for(std::size_t i=0;i<total.linear_rgb.size();++i)for(int k=0;k<3;++k) {
                err=std::max(err,std::abs(horizontal.linear_rgb[i][k]+vertical.linear_rgb[i][k]-total.linear_rgb[i][k]));
                scale=std::max(scale,std::abs(total.linear_rgb[i][k]));
                contrast=std::max(contrast,std::abs(horizontal.linear_rgb[i][k]-vertical.linear_rgb[i][k]));
            }
            require(err/scale<(std::string(precision)=="double"?1e-11:2e-6),"GPU orthogonal analyzers do not conserve radiance");
            require(contrast>.001,"GPU analyzer check did not exercise polarized contrast");
            std::cout<<"PASS "<<precision<<" GPU analyzer relative sum error="<<err/scale<<", contrast="<<contrast<<'\n';

            c.analyzer_enabled=false;c.width=8;c.height=8;c.spp=65;c.gpu_batch_spp=8;
            const auto small=render(gem,make_material("diamond"),c);check(small,c);
            c.gpu_batch_spp=64;
            const auto large=render(gem,make_material("diamond"),c);check(large,c);
            require(identical(small,large),"GPU image or trajectory counters change with batch partition");
            std::cout<<"PASS "<<precision<<" GPU batch partition and partial packet\n";

            auto plate=mesh;for(auto& v:plate.vertices){v.x*=10;v.z*=10;v.y*=.1;}
            Material glass;glass.index_model=IndexModel::Tabulated;glass.samples={{380,1.5,10000},{780,1.5,10000}};
            c.width=3;c.height=3;c.spp=1024;c.mode="dolp";c.light="uniform";c.illuminant="e";
            c.yaw_deg=0;c.elevation_deg=90-std::atan(1.5)*180/pi;c.fov_deg=5;
            const auto brewster=render(plate,glass,c);check(brewster,c);
            require(brewster.stats.primary_hits>0&&brewster.stats.absorbed>0,
                    "GPU Brewster fixture did not reflect from and absorb within the plate");
            require(brewster.linear_rgb[4].x>.995&&brewster.linear_rgb[4].x<=1.00001,"GPU Brewster reflection polarization failed");
            std::cout<<"PASS "<<precision<<" GPU Brewster DoLP="<<brewster.linear_rgb[4].x<<'\n';
        }
        lighting_checks(gem,make_material("diamond"));
        const auto native_renderer=[](const Mesh& shape,const Material& material,const RenderConfig& config) {
            auto result=render(shape,material,config);check(result,config);return result;
        };
        for(const std::string precision:{"double","float"}) {
            source_darkfield_checks(precision+" GPU",precision,native_renderer);
            new_cut_checks(precision+" GPU",precision,native_renderer);
        }
        // The smaller optical fixtures passed on the RX 9070 while v0.3's
        // float nearest-hit calculation still reversed two very short entry /
        // exit pairs in this full scene. Preserve the user's exact workload.
        RenderConfig regression;
        regression.backend="hip";regression.precision="float";
        regression.width=256;regression.height=256;regression.spp=256;
        regression.max_depth=192;regression.seed=42;
        regression.light="studio";regression.illuminant="d65";
        regression.yaw_deg=25;regression.elevation_deg=65;regression.fov_deg=30;
        regression.gpu_batch_spp=64;
        const auto full_scene=render(gem,make_material("diamond"),regression);
        check(full_scene,regression);
        require(full_scene.stats.primary_hits>0&&full_scene.stats.surface_hits>full_scene.stats.primary_hits&&
                full_scene.stats.tir_events>0,"GPU full-scene regression did not exercise gemstone transport");
        require(full_scene.stats.depth_terminated==0,"GPU full-scene regression hit its depth cap");
        require(mean_y(full_scene)>0,"GPU full-scene regression produced a dark image");
        std::cout<<"PASS float GPU full-scene geometry: "<<full_scene.stats.paths
                 <<" paths, "<<full_scene.stats.medium_errors<<" medium errors on "<<full_scene.device_name<<'\n';
        std::cout<<"Actual HIP device execution checks passed for double and float paths\n";
        return 0;
    } catch(const std::exception& e) {std::cerr<<"GPU runtime test failed: "<<e.what()<<'\n';return 1;}
}
