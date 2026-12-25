#include "gemtrace/source_polarization.hpp"
#include "gemtrace/renderer.hpp"
#include "gemtrace/polarization.hpp"
#include "gemtrace/gpu_transport.hpp"
#include <algorithm>
#include <bit>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>

using namespace gemtrace;
namespace {
using D=gpu::Vec3<double>;
void require(bool value,const std::string& message) {
    if(!value) throw std::runtime_error(message);
}
Vec3 host(D v) { return {v.x,v.y,v.z}; }
D device(Vec3 v) { return {v.x,v.y,v.z}; }
Stokes host(gpu::Stokes<double> value) { return {value.i,value.q,value.u,value.v}; }
double max_difference(gpu::Stokes<double> a,gpu::Stokes<double> b) {
    return std::max({std::abs(a.i-b.i),std::abs(a.q-b.q),std::abs(a.u-b.u),std::abs(a.v-b.v)});
}
D direction(int i,int count) {
    const double z=1-2*(i+.5)/count;
    const double r=std::sqrt(1-z*z),phi=i*2.39996322972865332;
    return {r*std::cos(phi),r*std::sin(phi),z};
}
D rotate(D v) {
    const auto axis=normalize(Vec3{1,2,3});
    const double c=std::cos(.723),s=std::sin(.723);
    const auto a=host(v);
    return device(a*c+cross(axis,a)*s+axis*(dot(axis,a)*(1-c)));
}

// Independent electric-vector projection, then direct coherency-to-Stokes
// conversion. It does not use the shared helper's Mueller frame rotation.
gpu::Stokes<double> electric_oracle(const lighting::SourcePolarizer<double>& source,D backward) {
    const auto k=normalize(-host(backward));
    auto a=host(source.pass_axis)-k*dot(host(source.pass_axis),k);
    if(length(a)<=64*std::numeric_limits<double>::epsilon())
        a=host(source.fallback_axis)-k*dot(host(source.fallback_axis),k);
    a=normalize(a);
    const auto e1=stokes_basis(k),e2=cross(k,e1);
    const double first=dot(a,e1),second=dot(a,e2);
    return {.5,.5*(first*first-second*second),first*second,0};
}

void factory_and_malus_checks() {
    RenderConfig c;c.source_polarizer_enabled=true;
    for(const double yaw:{-125.,0.,31.,350.}) for(const double elevation:{-73.,0.,62.,89.}) {
        c.yaw_deg=yaw;c.elevation_deg=elevation;
        const Vec3 out{std::cos(radians(elevation))*std::sin(radians(yaw)),std::sin(radians(elevation)),
                       std::cos(radians(elevation))*std::cos(radians(yaw))};
        const auto right=normalize(cross(-out,Vec3{0,1,0}));
        for(int source_angle=-180;source_angle<=360;source_angle+=15) {
            c.source_polarizer_angle_deg=source_angle;
            const auto source=make_source_polarizer(c);
            const auto world=source.stokes(device(-out));
            const auto camera=frame_rotation(out,stokes_basis(out),right)*host(world);
            require(camera.i==.5,"Ideal source filter does not transmit exactly half of unpolarized power");
            require(std::abs(degree_of_linear_polarization(camera)-1)<2e-14 && camera.v==0,
                    "Ideal source filter does not produce complete linear polarization");
            for(int analyzer=-90;analyzer<=360;analyzer+=15) {
                const double expected=.5*std::pow(std::cos(radians(source_angle-analyzer)),2);
                const double measured=analyzer_intensity(camera,analyzer);
                require(std::abs(expected-measured)<2e-14,"Paraxial source/analyzer pair violates Malus law");
                const double orthogonal=analyzer_intensity(camera,analyzer+90);
                require(std::abs(measured+orthogonal-.5)<2e-14,
                        "Orthogonal analyzer outputs do not conserve filtered source intensity");
            }
        }
    }
    c.source_polarizer_angle_deg=0;
    const auto zero=make_source_polarizer(c);
    c.source_polarizer_angle_deg=3600;
    const auto turns=make_source_polarizer(c);
    require(gpu::length(zero.pass_axis-turns.pass_axis)==0,"Full source-polarizer turns changed its axis");
    std::cout<<"PASS camera-angle convention, 50% transmission, complete linear state and Malus law\n";
}

void field_checks() {
    RenderConfig c;c.source_polarizer_enabled=true;c.source_polarizer_angle_deg=37;
    c.yaw_deg=61;c.elevation_deg=-22;
    const auto source=make_source_polarizer(c);
    const auto narrow=lighting::convert<float>(source);
    const auto copied=lighting::convert<double>(source);
    double oracle_error=0,float_error=0,covariance_error=0;
    const lighting::SourcePolarizer<double> rotated{1,rotate(source.pass_axis),rotate(source.fallback_axis)};
    for(int i=0;i<40000;++i) {
        const auto ray=direction(i,40000);
        const auto actual=source.stokes(ray),expected=electric_oracle(source,ray);
        oracle_error=std::max(oracle_error,max_difference(actual,expected));
        require(actual.i==.5 && actual.v==0 && gpu::physical_stokes(actual,1e-13),
                "Filtered directional source violates its Stokes power bound");
        const auto other=copied.stokes(ray);
        for(int channel=0;channel<4;++channel)
            require(std::bit_cast<std::uint64_t>(actual[channel])==std::bit_cast<std::uint64_t>(other[channel]),
                    "Double filter data conversion changed an output bit");
        const auto small=narrow.stokes({static_cast<float>(ray.x),static_cast<float>(ray.y),static_cast<float>(ray.z)});
        require(gpu::finite(small) && gpu::physical_stokes(small,2e-6f),"Float source Stokes is invalid");
        float_error=std::max(float_error,max_difference(actual,{small.i,small.q,small.u,small.v}));
        const auto turned=rotated.stokes(rotate(ray));
        const auto transformed=gpu::frame_rotation(-rotate(ray),rotate(gpu::stokes_basis(-ray)),
                                                   gpu::stokes_basis(-rotate(ray)))*actual;
        covariance_error=std::max(covariance_error,max_difference(turned,transformed));
    }
    require(oracle_error<5e-13,"Source helper disagrees with independent electric-vector projection");
    require(float_error<5e-5,"Float/double source-polarizer field disagreement exceeds tolerance");
    require(covariance_error<5e-13,"Source field is not covariant under a rigid rotation");
    std::cout<<"PASS directional electric-field oracle: max="<<oracle_error
             <<", float max="<<float_error<<", rotation covariance max="<<covariance_error<<'\n';
}

void pole_and_disabled_checks() {
    lighting::SourcePolarizer<double> source{1,{1,0,0},{0,0,1}};
    for(const double sign:{-1.,1.}) {
        const D ray{sign,0,0};
        const auto actual=source.stokes(ray),expected=electric_oracle(source,ray);
        require(max_difference(actual,expected)<1e-14 && actual.i==.5 &&
                std::abs(gpu::degree_of_linear_polarization(actual)-1)<1e-14,
                "Parallel-axis pole does not use the camera-relative fallback");
        const auto narrow=lighting::convert<float>(source).stokes({static_cast<float>(sign),0,0});
        require(gpu::finite(narrow) && narrow.i==.5f && std::abs(gpu::degree_of_linear_polarization(narrow)-1)<1e-6f,
                "Float parallel-axis pole is not a finite half-power linear state");
    }
    require(!gpu::finite(source.stokes({0,0,0})),"Invalid propagation must remain a visible nonfinite error");
    source.enabled=0;
    for(int i=0;i<1000;++i) {
        const auto s=source.stokes(direction(i,1000));
        require(s.i==1 && s.q==0 && s.u==0 && s.v==0,"Disabled source filter changed unpolarized illumination");
    }
    std::cout<<"PASS pole convention, invalid direction reporting and exact disabled source state\n";
}

void validation_checks() {
    RenderConfig c;c.source_polarizer_enabled=true;
    const auto rejects=[](const RenderConfig& config) {
        bool rejected=false;
        try { (void)make_source_polarizer(config); } catch(const std::invalid_argument&) { rejected=true; }
        require(rejected,"Invalid source-polarizer configuration was accepted");
    };
    for(const double angle:{-3600.1,3600.1,std::numeric_limits<double>::infinity(),std::numeric_limits<double>::quiet_NaN()}) {
        c.source_polarizer_angle_deg=angle;rejects(c);
    }
    c.source_polarizer_angle_deg=0;c.polarization=false;rejects(c);
    c.polarization=true;c.yaw_deg=std::numeric_limits<double>::quiet_NaN();rejects(c);
    c.yaw_deg=0;c.elevation_deg=90;rejects(c);
    c=RenderConfig{};
    require(!make_source_polarizer(c).enabled,"Source polarizer is not disabled by default");
    for(const double angle:{-3600.,0.,3600.}) {
        c.source_polarizer_enabled=true;c.source_polarizer_angle_deg=angle;
        require(make_source_polarizer(c).enabled,"Valid source angle endpoint was rejected");
    }
    std::cout<<"PASS source-polarizer validation and defaults\n";
}

Mesh cube() {
    Mesh mesh;
    mesh.name="Source-polarizer verification cube";
    mesh.vertices={{-1,-1,-1},{1,-1,-1},{1,1,-1},{-1,1,-1},
                   {-1,-1,1},{1,-1,1},{1,1,1},{-1,1,1}};
    mesh.triangles={{0,2,1},{0,3,2},{4,5,6},{4,6,7},
                    {0,1,5},{0,5,4},{3,7,6},{3,6,2},
                    {0,4,7},{0,7,3},{1,2,6},{1,6,5}};
    for(std::uint32_t i=0;i<mesh.triangles.size();++i) mesh.facet_ids.push_back(i/2);
    return mesh;
}
double luminance(Vec3 pixel) { return dot(pixel,Vec3{.2126729,.7151522,.0721750}); }
double peak(const RenderResult& image) {
    double value=0;
    for(const auto& pixel:image.linear_rgb)
        for(int channel=0;channel<3;++channel) value=std::max(value,std::abs(pixel[channel]));
    return value;
}
void check_image(const RenderResult& image,const RenderConfig& c) {
    const auto& s=image.stats;
    require(s.paths==static_cast<std::uint64_t>(c.width)*c.height*c.spp,"Filter fixture did not trace all requested paths");
    require(s.primary_hits>s.paths/4,"Filter fixture has insufficient gemstone coverage");
    require(s.medium_errors==0 && s.depth_terminated==0,"Filter fixture has a medium error or truncated path");
    require(s.paths==s.escaped+s.roulette_terminated+s.absorbed+s.depth_terminated+s.medium_errors,
            "Filter fixture terminal accounting is incomplete");
    for(const auto pixel:image.linear_rgb) require(finite(pixel),"Filter fixture film is nonfinite");
}
template<class Renderer>
void rendered_checks(const std::string& name,Renderer renderer,double tolerance) {
    const auto mesh=cube();
    Material matched;
    matched.index_model=IndexModel::Tabulated;matched.samples={{380,1,0},{780,1,0}};
    RenderConfig c;c.backend="cpu";c.precision="double";c.threads=1;
    c.width=6;c.height=6;c.spp=256;c.max_depth=192;
    c.light="uniform";c.illuminant="e";c.yaw_deg=23;c.elevation_deg=51;c.fov_deg=30;
    const auto original=renderer(mesh,matched,c);check_image(original,c);
    c.source_polarizer_enabled=true;
    const auto filtered=renderer(mesh,matched,c);check_image(filtered,c);
    c.analyzer_enabled=true;c.analyzer_angle_deg=0;
    const auto parallel=renderer(mesh,matched,c);check_image(parallel,c);
    c.analyzer_angle_deg=90;
    const auto crossed=renderer(mesh,matched,c);check_image(crossed,c);
    c.analyzer_angle_deg=45;
    const auto diagonal=renderer(mesh,matched,c);check_image(diagonal,c);
    double half_error=0,parallel_error=0,crossed_error=0,diagonal_error=0;
    for(std::size_t i=0;i<original.linear_rgb.size();++i) for(int channel=0;channel<3;++channel) {
        const double ref=original.linear_rgb[i][channel];
        half_error=std::max(half_error,std::abs(filtered.linear_rgb[i][channel]-.5*ref));
        parallel_error=std::max(parallel_error,std::abs(parallel.linear_rgb[i][channel]-.5*ref));
        crossed_error=std::max(crossed_error,std::abs(crossed.linear_rgb[i][channel]));
        diagonal_error=std::max(diagonal_error,std::abs(diagonal.linear_rgb[i][channel]-.25*ref));
    }
    const double scale=std::max(1.,peak(original));
    require(std::max({half_error,parallel_error,crossed_error,diagonal_error})<tolerance*scale,
            name+" index-matched transport violates 50% loss / Malus law");

    // An opaque plate at Brewster incidence isolates the directly evaluated
    // first reflection. Source s polarization should retain almost all of the
    // unpolarized reflection, while source p polarization should extinguish it.
    auto plate=cube();
    for(auto& vertex:plate.vertices) { vertex.x*=10;vertex.z*=10;vertex.y*=.1; }
    Material black;
    black.index_model=IndexModel::Tabulated;black.samples={{380,1.5,10000},{780,1.5,10000}};
    c.width=3;c.height=3;c.spp=512;c.fov_deg=5;c.yaw_deg=0;c.elevation_deg=90-std::atan(1.5)*180/pi;
    c.analyzer_enabled=false;c.source_polarizer_enabled=false;
    const auto reflection=renderer(plate,black,c);check_image(reflection,c);
    c.source_polarizer_enabled=true;c.source_polarizer_angle_deg=0;
    const auto s_reflection=renderer(plate,black,c);check_image(s_reflection,c);
    c.source_polarizer_angle_deg=90;
    const auto p_reflection=renderer(plate,black,c);check_image(p_reflection,c);
    const double reference_y=luminance(reflection.linear_rgb[4]);
    const double s_ratio=luminance(s_reflection.linear_rgb[4])/reference_y;
    const double p_ratio=luminance(p_reflection.linear_rgb[4])/reference_y;
    require(reference_y>.01 && s_ratio>.98 && s_ratio<1.02 && p_ratio<.002 && p_ratio>=-tolerance,
            name+" source filter was not applied correctly to the deterministic first reflection");

    // Straight index-matched rays see only the central black field. A faceted
    // dielectric must redirect some of the oblique annular illumination.
    c.width=12;c.height=12;c.spp=256;c.fov_deg=30;c.yaw_deg=25;c.elevation_deg=65;
    c.light="dark-field";c.background="dark";c.light_fill=0;c.illuminant="d65";
    c.source_polarizer_enabled=false;
    const auto empty_field=renderer(mesh,matched,c);check_image(empty_field,c);
    require(peak(empty_field)==0,name+" direct field is not dark without refractive contrast");
    const auto gem=make_cut("round");const auto diamond=make_material("diamond");
    const auto darkfield=renderer(gem,diamond,c);check_image(darkfield,c);
    require(darkfield.stats.surface_hits>darkfield.stats.primary_hits && darkfield.stats.tir_events>0 &&
            peak(darkfield)>.01,name+" dark-field image did not exercise illuminated gemstone transport");
    c.source_polarizer_enabled=true;c.source_polarizer_angle_deg=37;
    const auto dark_polarized=renderer(gem,diamond,c);check_image(dark_polarized,c);
    c.analyzer_enabled=true;c.analyzer_angle_deg=17;
    const auto a=renderer(gem,diamond,c);check_image(a,c);
    c.analyzer_angle_deg=107;
    const auto b=renderer(gem,diamond,c);check_image(b,c);
    double sum_error=0;
    for(std::size_t i=0;i<darkfield.linear_rgb.size();++i) for(int channel=0;channel<3;++channel)
        sum_error=std::max(sum_error,std::abs(a.linear_rgb[i][channel]+b.linear_rgb[i][channel]-dark_polarized.linear_rgb[i][channel]));
    require(sum_error<5e-12*std::max(1.,peak(dark_polarized)),name+" orthogonal analyzer images do not sum to polarized incident film");
    std::cout<<"PASS "<<name<<" actual transport: matched half/Malus max="
             <<std::max({half_error,parallel_error,crossed_error,diagonal_error})
             <<", reflected s/unpol="<<s_ratio<<", p/unpol="<<p_ratio
             <<", dark-field peak="<<peak(darkfield)<<", analyzer sum error="<<sum_error<<'\n';
}
} // namespace

int main() {
    try {
        factory_and_malus_checks();field_checks();pole_and_disabled_checks();validation_checks();
        rendered_checks("CPU double",[](const Mesh& mesh,const Material& m,const RenderConfig& c) { return render_cpu(mesh,m,c); },1e-11);
        rendered_checks("portable double",[](const Mesh& mesh,const Material& m,const RenderConfig& c) { return gpu::render_portable<double>(mesh,m,c); },1e-11);
        rendered_checks("portable float",[](const Mesh& mesh,const Material& m,const RenderConfig& c) { return gpu::render_portable<float>(mesh,m,c); },2e-5);
        std::cout<<"All illumination-polarizer checks passed.\n";
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<"Source-polarization test failed: "<<e.what()<<'\n';return 1;
    }
}
