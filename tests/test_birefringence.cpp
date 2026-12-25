#include "gemtrace/birefringence.hpp"
#include "gemtrace/polarization.hpp"
#include "gemtrace/renderer.hpp"
#include "gemtrace/spectrum.hpp"
#include <algorithm>
#include <cmath>
#include <iostream>
#include <stdexcept>

using namespace gemtrace;
namespace {
int checks=0;
double worst_energy=0,worst_residual=0,worst_reciprocity=0;
void require(bool condition,const char* message) { ++checks;if(!condition)throw std::runtime_error(message); }
void near(double a,double b,double tolerance,const char* message) { require(std::abs(a-b)<tolerance,message); }
crystal::Field sum(crystal::Field a,crystal::Field b) {for(int i=0;i<3;++i)a[i]+=b[i];return a;}
crystal::Field scale(crystal::Field a,crystal::Complex b) {for(auto& x:a)x*=b;return a;}
double transmitted(const crystal::BoundaryResult& result,crystal::Mode mode) {
    double value=0;for(int i=0;i<result.count;++i)if(result.branches[i].transmission&&result.branches[i].wave.mode==mode)value+=result.branches[i].power;return value;
}
void verify(const crystal::BoundaryResult& result,const crystal::Wave& incoming,Vec3 n,
            const crystal::Medium& incident,const crystal::Medium& target) {
    near(result.power_sum,1,3e-10,"Boundary energy is not conserved");
    worst_energy=std::max(worst_energy,std::abs(result.power_sum-1));
    worst_residual=std::max(worst_residual,result.max_boundary_residual);
    const Vec3 tangent=incoming.wavevector-n*dot(incoming.wavevector,n);
    for(int j=0;j<result.count;++j) {
        const auto& b=result.branches[j];
        require(b.power>=0&&std::isfinite(b.power),"Invalid outgoing power");
        const auto medium=b.transmission?target:incident;
        require(crystal::dispersion_residual(medium,b.wave)<2e-11,"Outgoing wave violates Maxwell equation");
        require(length((b.wave.wavevector-n*dot(b.wave.wavevector,n))-tangent)<2e-11,"Tangential phase matching failed");
        require((b.transmission?1:-1)*dot(b.wave.direction,n)>-1e-12,"Energy direction points into wrong half-space");
    }
}
void isotropic_checks() {
    const crystal::Medium air{1,1,{0,1,0}},glass{1.7,1.7,{.3,.6,.8}};
    const Vec3 n{0,0,1},s{0,1,0};
    for(double angle:{0.,1.,20.,45.,60.,80.,89.}) {
        const Vec3 d{std::sin(radians(angle)),0,std::cos(radians(angle))};
        const auto fresnel=dielectric_amplitudes(d.z,1,1.7);
        for(int polarization=0;polarization<2;++polarization) {
            const Vec3 e=polarization ? normalize(cross(d,s)) : s;
            const auto wave=crystal::isotropic_wave(d,crystal::field(e));
            const auto boundary=crystal::scatter_boundary(wave,n,air,glass);
            verify(boundary,wave,n,air,glass);
            const double expected=polarization ? std::norm(fresnel.rp) : std::norm(fresnel.rs);
            near(1-boundary.transmitted_power,expected,2e-12,"Isotropic limit differs from analytic Fresnel power");
            for(int j=0;j<boundary.count;++j) if(boundary.branches[j].transmission) {
                Vec3 expected_direction;
                require(refract(d,-n,1,1.7,expected_direction),"Independent Snell refraction failed");
                require(length(expected_direction-boundary.branches[j].wave.direction)<2e-12,"Isotropic limit has wrong direction");
            }
        }
    }
    const auto e=sum(crystal::field(Vec3{0,1,0}),scale(crystal::field(Vec3{std::cos(radians(55)),0,-std::sin(radians(55))}),crystal::Complex(0,1)));
    const auto wave=crystal::isotropic_wave({std::sin(radians(55)),0,std::cos(radians(55))},e,1.7);
    const auto tir=crystal::scatter_boundary(wave,n,glass,air);
    verify(tir,wave,n,glass,air);
    require(tir.evanescent_modes==2&&tir.count==1,"TIR did not retain evanescent fields and one reflected beam");
    near(tir.transmitted_power,0,1e-14,"TIR leaked transmitted power");
    require(tir.branches[0].wave.mode==crystal::Mode::Isotropic,"Isotropic reflection lost coherent polarization");
    std::cout<<"PASS isotropic Fresnel/Snell limit and coherent TIR with evanescent boundary fields\n";
}
void walkoff_checks() {
    const double no=1.6584,ne=1.4864;
    const crystal::Medium calcite{no,ne,normalize(Vec3{1,0,1})},air;
    const Vec3 n{0,0,1};
    const auto incident=crystal::isotropic_wave(n,crystal::field(Vec3{1,1,0}));
    const auto boundary=crystal::scatter_boundary(incident,n,air,calcite);
    verify(boundary,incident,n,air,calcite);
    bool ordinary=false,extraordinary=false;
    const double aa=1/(ne*ne),bb=1/(no*no)-aa;
    const Vec3 expected=normalize(Vec3{bb*.5,0,aa+bb*.5});
    for(int j=0;j<boundary.count;++j) {
        const auto& branch=boundary.branches[j];if(!branch.transmission)continue;
        if(branch.wave.mode==crystal::Mode::Ordinary) {
            ordinary=true;require(length(branch.wave.direction-n)<1e-12,"Ordinary ray walks off at normal incidence");
        } else {
            extraordinary=true;
            require(length(branch.wave.direction-expected)<1e-12,"Extraordinary Poynting walk-off is wrong");
            require(length(normalize(branch.wave.wavevector)-n)<1e-12,"Normal-incidence extraordinary wave normal moved");
            require(length(branch.wave.direction-n)>.05,"Calcite walk-off is absent");
            const double thickness=2;
            const double displacement=thickness*branch.wave.direction.x/branch.wave.direction.z;
            near(displacement,thickness*expected.x/expected.z,2e-12,"Slab displacement is inconsistent with Poynting direction");
            const auto exit=crystal::scatter_boundary(branch.wave,n,calcite,air);
            verify(exit,branch.wave,n,calcite,air);
            for(int k=0;k<exit.count;++k)if(exit.branches[k].transmission)
                require(length(exit.branches[k].wave.direction-n)<1e-12,"Parallel slab did not return parallel exterior rays");
        }
    }
    require(ordinary&&extraordinary,"Normal-incidence beam failed to split into both crystal eigenmodes");
    const auto only_o=crystal::scatter_boundary(crystal::isotropic_wave(n,crystal::field(Vec3{0,1,0})),n,air,calcite);
    const auto only_e=crystal::scatter_boundary(crystal::isotropic_wave(n,crystal::field(Vec3{1,0,0})),n,air,calcite);
    near(transmitted(only_o,crystal::Mode::Extraordinary),0,1e-14,"Ordinary input leaked into decoupled extraordinary mode");
    near(transmitted(only_e,crystal::Mode::Ordinary),0,1e-14,"Extraordinary input leaked into decoupled ordinary mode");
    const crystal::Medium axial{no,ne,n};
    const auto degeneracy=crystal::scatter_boundary(incident,n,air,axial);
    verify(degeneracy,incident,n,air,axial);
    require(degeneracy.count==2,"Axial degeneracy failed to preserve coherent common ray");
    near(degeneracy.transmitted_power,4*no/((1+no)*(1+no)),2e-12,"Axial effective index must equal ordinary index");
    std::cout<<"PASS analytic calcite walk-off, real slab ray separation and exact optic-axis degeneracy\n";
}
void general_checks() {
    Rng rng(71311);
    const Vec3 n{0,0,1};const crystal::Medium air;
    for(int sample=0;sample<1500;++sample) {
        Vec3 axis=normalize(Vec3{2*rng.uniform()-1,2*rng.uniform()-1,2*rng.uniform()-1});
        const double no=1.2+1.5*rng.uniform(),ne=no+(.4*rng.uniform()-.2);
        const crystal::Medium medium{no,ne,axis};
        const double az=2*pi*rng.uniform(),z=.02+.98*rng.uniform();
        const Vec3 d{std::sqrt(1-z*z)*std::cos(az),std::sqrt(1-z*z)*std::sin(az),z};
        const Vec3 basis=normalize(cross(d,std::abs(d.x)<.8 ? Vec3{1,0,0}:Vec3{0,1,0}));
        const Vec3 basis2=cross(d,basis);const double angle=2*pi*rng.uniform();
        const auto input=crystal::isotropic_wave(d,crystal::field(basis*std::cos(angle)+basis2*std::sin(angle)));
        const auto forward=crystal::scatter_boundary(input,n,air,medium);
        verify(forward,input,n,air,medium);
        for(int i=0;i<forward.count;++i) if(forward.branches[i].transmission) {
            const auto& b=forward.branches[i];
            const auto reverse_input=crystal::reversed(b.wave);
            const auto backwards=crystal::scatter_boundary(reverse_input,-n,medium,air);
            verify(backwards,reverse_input,-n,medium,air);
            double reciprocal=0;
            for(int j=0;j<backwards.count;++j) if(backwards.branches[j].transmission) {
                const auto& q=backwards.branches[j];
                reciprocal+=q.power*std::norm(crystal::dot(q.wave.electric,input.electric));
            }
            worst_reciprocity=std::max(worst_reciprocity,std::abs(reciprocal-b.power));
            near(reciprocal,b.power,2e-10,"Reciprocal modal transmission power failed");
            // A different facet normal exercises o/e reflection conversion and
            // mode-dependent critical angles, including evanescent modes.
            const Vec3 face=normalize(b.wave.direction+Vec3{.8*(2*rng.uniform()-1),.8*(2*rng.uniform()-1),.8*(2*rng.uniform()-1)});
            if(dot(face,b.wave.direction)>.01) verify(crystal::scatter_boundary(b.wave,face,medium,air),b.wave,face,medium,air);
        }
    }
    std::cout<<"PASS random positive/negative crystals, mode conversion, Maxwell residuals, phase matching and reciprocal flux\n";
}
// Zircon-like positive uniaxial medium. The old formula loses significant
// digits in both the extraordinary eigenvector and reflected modal roots.
void axial_grazing_checks() {
    const crystal::Medium medium{1.93,1.99,{0,1,0}},air;
    for(int exponent=2;exponent<=12;++exponent) {
        const double t=std::pow(10.,-exponent);
        for(auto mode:{crystal::Mode::Ordinary,crystal::Mode::Extraordinary}) {
            const auto input=crystal::eigenwave(medium,{t,1,.7*t},mode);
            for(auto n:{normalize(Vec3{1,1,1}),Vec3{0,1,0},normalize(Vec3{1,t,0})})
                verify(crystal::scatter_boundary(input,n,medium,air),input,n,medium,air);
        }
    }
    std::cout<<"PASS near-axis and grazing zircon-like modal interfaces\n";
}
Mesh cube(double scale=1) {
    Mesh m;m.name="Uniaxial transport cube";
    m.vertices={{-1,-1,-1},{1,-1,-1},{1,1,-1},{-1,1,-1},{-1,-1,1},{1,-1,1},{1,1,1},{-1,1,1}};
    for(auto& v:m.vertices)v*=scale;
    m.triangles={{0,2,1},{0,3,2},{4,5,6},{4,6,7},{0,1,5},{0,5,4},{3,7,6},{3,6,2},{0,4,7},{0,7,3},{1,2,6},{1,6,5}};
    for(std::uint32_t i=0;i<m.triangles.size();++i)m.facet_ids.push_back(i/2);
    return m;
}
double luminance(Vec3 rgb) {return dot(rgb,Vec3{.2126729,.7151522,.0721750});}
double mean_y(const RenderResult& image) {
    double sum=0;for(auto pixel:image.linear_rgb){require(finite(pixel),"Nonfinite crystal image");sum+=luminance(pixel);}
    return sum/image.linear_rgb.size();
}
void accounting(const RenderResult& image,const RenderConfig& c) {
    const auto& s=image.stats;
    require(image.backend=="cpu"&&image.precision=="double","Wrong crystal backend/precision");
    require(s.paths==static_cast<std::uint64_t>(c.width)*c.height*c.spp,"Crystal sample count changed");
    require(s.escaped+s.roulette_terminated+s.depth_terminated+s.absorbed+s.medium_errors==s.paths,"Incomplete crystal path accounting");
    require(s.medium_errors==0,"Crystal geometry/medium error");
    require(s.depth_terminated==0,"Crystal fixture reached its depth cap");
}
void render_checks() {
    RenderConfig c;c.birefringence="uniaxial";c.light="uniform";c.illuminant="e";
    c.width=c.height=12;c.spp=1024;c.max_depth=192;c.threads=1;
    c.optic_axis_yaw_deg=31;c.optic_axis_elevation_deg=42;
    const auto mesh=cube();auto calcite=make_material("calcite");
    const auto furnace=render_crystal_cpu(mesh,calcite,c);accounting(furnace,c);
    const double y=mean_y(furnace);
    require(std::abs(y-1)<.008,"Uniaxial white furnace disagrees with unit radiance");
    require(furnace.stats.crystal_ordinary_segments>1000&&furnace.stats.crystal_extraordinary_segments>1000,
            "Furnace did not exercise both ordinary and extraordinary transport");
    require(furnace.stats.crystal_mode_conversions>0,"Furnace did not exercise reflected mode conversion");
    c.threads=3;const auto threaded=render(mesh,calcite,c);accounting(threaded,c);
    require(furnace.linear_rgb.size()==threaded.linear_rgb.size(),"Threaded image size changed");
    for(std::size_t i=0;i<furnace.linear_rgb.size();++i)
        require(length(furnace.linear_rgb[i]-threaded.linear_rgb[i])==0,"Crystal output changed with worker count");
    require(furnace.stats.crystal_ordinary_segments==threaded.stats.crystal_ordinary_segments&&
            furnace.stats.crystal_extraordinary_segments==threaded.stats.crystal_extraordinary_segments&&
            furnace.stats.crystal_mode_conversions==threaded.stats.crystal_mode_conversions&&
            furnace.stats.surface_hits==threaded.stats.surface_hits,"Crystal counters changed with worker count");
    calcite.absorption_base_per_mm=.35;
    const auto absorbed=render_crystal_cpu(mesh,calcite,c);accounting(absorbed,c);
    require(mean_y(absorbed)<y-.1,"Passive crystal absorption failed to reduce radiance");
    c.absorption_scale=.5;const auto larger=render_crystal_cpu(cube(2),calcite,c);accounting(larger,c);
    double scale_error=0;
    for(std::size_t i=0;i<larger.linear_rgb.size();++i)scale_error=std::max(scale_error,length(larger.linear_rgb[i]-absorbed.linear_rgb[i]));
    require(scale_error<1e-10,"Crystal scale/absorption covariance failed");
    std::cout<<"PASS uniaxial furnace Y="<<y<<", both eigenmodes and reflected conversion, deterministic workers, absorption and scale covariance\n";

    Material matched;matched.index_model=IndexModel::IllustrativeCauchy;matched.uniaxial_model=UniaxialModel::IllustrativeCauchy;
    matched.cauchy_a=matched.extraordinary_cauchy_a=1;matched.cauchy_b_um2=matched.extraordinary_cauchy_b_um2=0;
    c.width=c.height=3;c.spp=2048;c.absorption_scale=1;c.yaw_deg=0;c.elevation_deg=0;c.fov_deg=5;
    const auto unit=render_crystal_cpu(mesh,matched,c);accounting(unit,c);
    matched.absorption_base_per_mm=.4;
    const auto slab=render_crystal_cpu(mesh,matched,c);accounting(slab,c);
    const double transmission=luminance(slab.linear_rgb[4])/luminance(unit.linear_rgb[4]);
    near(transmission,std::exp(-.8),.0002,"Index-matched crystal slab violates Beer attenuation");
    matched.absorption_base_per_mm=0;
    c.source_polarizer_enabled=true;c.source_polarizer_angle_deg=0;c.analyzer_enabled=true;c.analyzer_angle_deg=0;
    const auto parallel=render_crystal_cpu(mesh,matched,c);accounting(parallel,c);
    c.analyzer_angle_deg=90;
    const auto crossed=render_crystal_cpu(mesh,matched,c);accounting(crossed,c);
    const double p=luminance(parallel.linear_rgb[4])/luminance(unit.linear_rgb[4]);
    const double x=luminance(crossed.linear_rgb[4])/luminance(unit.linear_rgb[4]);
    near(p,.5,1e-8,"Crystal source/camera parallel filters lost 50% normalization");
    require(x<1e-7,"Crystal crossed source/camera filters failed extinction");
    std::cout<<"PASS index-matched slab T="<<transmission<<", parallel filters="<<p<<", crossed filters="<<x<<'\n';

    c.source_polarizer_enabled=false;c.analyzer_enabled=false;c.width=c.height=10;c.spp=128;
    c.yaw_deg=25;c.elevation_deg=40;c.fov_deg=30;c.light="soft-window";c.illuminant="d65";
    const auto round=make_cut("round");const auto clear=make_material("calcite");
    c.optic_axis_elevation_deg=80;const auto axis_a=render_crystal_cpu(round,clear,c);accounting(axis_a,c);
    c.optic_axis_elevation_deg=10;c.optic_axis_yaw_deg=70;const auto axis_b=render_crystal_cpu(round,clear,c);accounting(axis_b,c);
    double difference=0;for(std::size_t i=0;i<axis_a.linear_rgb.size();++i)difference+=length(axis_a.linear_rgb[i]-axis_b.linear_rgb[i]);
    require(difference>.05,"Optic-axis orientation did not affect the faceted crystal image");
    require(axis_a.stats.primary_hits>axis_a.stats.paths/4,"Full crystal scene coverage insufficient");
    for(const char* name:{"quartz","sapphire","ruby","amethyst","citrine","smoky-quartz","moissanite","emerald","aquamarine","zircon"}) {
        const auto image=render_crystal_cpu(round,make_material(name),c);accounting(image,c);require(mean_y(image)>0,"Empty crystal image");
    }
    std::cout<<"PASS faceted calcite axis dependence and all paired-index material accounting\n";
}
} // namespace
int main() {
    try {
        isotropic_checks();walkoff_checks();general_checks();axial_grazing_checks();render_checks();
        std::cout<<"Crystal core checks passed: "<<checks<<"; max power error="<<worst_energy
                 <<", boundary residual="<<worst_residual<<", reciprocity error="<<worst_reciprocity<<'\n';
    } catch(const std::exception& e) {std::cerr<<"Birefringence test failed: "<<e.what()<<'\n';return 1;}
}
