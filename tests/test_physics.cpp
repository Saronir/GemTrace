#include "gemtrace/material.hpp"
#include "gemtrace/spectrum.hpp"

#include <chrono>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iostream>
#include <stdexcept>
#include <string>

using namespace gemtrace;
namespace {
int checks=0;
void require(bool condition,const std::string& message) {
    ++checks;
    if (!condition) throw std::runtime_error(message);
}
void near(double actual,double expected,double tolerance,const std::string& message) {
    require(std::isfinite(actual) && std::abs(actual-expected)<=tolerance,message);
}
void throws(const std::function<void()>& f,const std::string& message) {
    bool rejected=false;
    try { f(); } catch (const std::exception&) { rejected=true; }
    require(rejected,message);
}
struct TemporaryFiles {
    std::filesystem::path directory;
    TemporaryFiles() {
        directory=std::filesystem::temp_directory_path()/
            ("gemtrace-physics-"+std::to_string(std::chrono::high_resolution_clock::now().time_since_epoch().count()));
        std::filesystem::create_directory(directory);
    }
    ~TemporaryFiles() { std::error_code error; std::filesystem::remove_all(directory,error); }
    std::string write(const std::string& data) const {
        const auto p=directory/"material.csv";
        std::ofstream file(p); file<<data; file.close();
        return p.string();
    }
};
} // namespace

int main() {
    try {
        near(fresnel_dielectric(1.0,1.0,1.5),0.04,1e-14,"Fresnel at normal incidence");
        near(fresnel_dielectric(1.0,1.5,1.0),0.04,1e-14,"Fresnel normal-incidence reciprocity");
        near(fresnel_dielectric(0.0,1.0,1.0),0.0,0,"No reflection between identical media at grazing incidence");
        near(fresnel_dielectric(0.0,1.0,1.5),1.0,0,"Grazing-incidence limit");
        near(fresnel_dielectric(std::cos(radians(50)),1.5,1.0),1.0,0,"Total internal reflection");
        for (int degrees=0;degrees<90;++degrees) {
            Vec3 transmitted;
            const double angle=radians(degrees);
            const Vec3 incident{std::sin(angle),-std::cos(angle),0};
            require(refract(incident,{0,1,0},1,1.5,transmitted),"Air-to-glass must refract");
            near(length(transmitted),1.0,1e-14,"Refraction preserves unit direction");
            near(1.5*transmitted.x,std::sin(angle),1e-13,"Snell's law");
            Vec3 reverse;
            require(refract(-transmitted,{0,-1,0},1.5,1,reverse),"Reverse ray must refract");
            near(length(reverse+incident),0.0,1e-12,"Refraction is reversible");
            near(fresnel_dielectric(std::cos(angle),1,1.5),
                 fresnel_dielectric(-transmitted.y,1.5,1),1e-12,"Fresnel angular reciprocity");
        }
        Vec3 transmitted;
        require(!refract({std::sin(radians(50)),-std::cos(radians(50)),0},{0,1,0},1.5,1,transmitted),
                "TIR must not return a transmitted direction");
        require(refract({1,0,0},{0,1,0},1,1,transmitted),"Equal-index grazing ray transmits");
        near(transmitted.x,1,0,"Equal-index grazing direction");
        throws([]{ (void)fresnel_dielectric(1,0,1.5); },"Reject zero refractive index");
        throws([&]{ (void)refract({0,1,0},{0,1,0},1,1.5,transmitted); },"Reject wrongly oriented normal");

        const Material diamond=make_material("diamond"), sapphire=make_material("sapphire");
        // Independent published tabulations: Element Six diamond handbook and
        // Malitson 1962 Table II. Tolerances reflect the printed precision.
        near(diamond.ior(400),2.461,0.0005,"Diamond index at 400 nm");
        near(diamond.ior(600),2.414,0.0005,"Diamond index at 600 nm");
        near(sapphire.ior(546.071),1.77077,0.000005,"Sapphire ordinary index at Hg green line");
        near(make_material("fused-silica").ior(589.3),1.4584,0.0001,"Fused-silica sodium-D index");
        for (const auto& name:material_names()) {
            const auto material=make_material(name);
            if(name=="tourmaline") {
                for(double nm:{380.,550.,780.}) {
                    near(material.ior_ordinary(nm),1.64,1e-14,"Rosina proxy n_o");
                    near(material.ior_extraordinary(nm),1.62,1e-14,"Rosina proxy n_e");
                }
            } else require(material.ior(400)>material.ior(700),"Normal visible dispersion for "+name);
            for (int w=380;w<=780;++w) {
                require(material.ior(w)>=1 && std::isfinite(material.ior(w)),"Finite physical index for "+name);
                require(material.absorption(w)>=0 && std::isfinite(material.absorption(w)),"Finite nonnegative absorption for "+name);
            }
            const double sigma=material.absorption(550), distance=3.25;
            const double one=std::exp(-sigma*distance);
            near(std::exp(-sigma*2*distance),one*one,2e-16,"Beer-Lambert composition for "+name);
        }
        require(sapphire.absorption(650)>sapphire.absorption(450),"Blue preset absorbs more red than blue");
        require(make_material("yellow-diamond").absorption(430)>make_material("yellow-diamond").absorption(650),
                "Yellow preset absorbs more blue than red");
        near(diamond.absorption(500),0,0,"Clear diamond is nonabsorbing by default");
        throws([&]{(void)diamond.ior(379.9);},"Reject material extrapolation");
        throws([]{(void)make_material("unsupported");},"Reject unknown material name");

        for (int w=380;w<=780;++w) {
            const auto xyz=cie_xyz(w);
            require(finite(xyz)&&xyz.x>=0&&xyz.y>=0&&xyz.z>=0,"Nonnegative observer response");
        }
        require(cie_y_integral()>106.0 && cie_y_integral()<108.0,"CIE y-bar integral scale");
        near(cie_xyz(379).y,0,0,"Observer outside simulated band is zero");
        near(cie_xyz(781).y,0,0,"Observer outside simulated band is zero");
        const auto white=xyz_to_linear_srgb({0.95047,1.0,1.08883});
        near(white.x,1,2e-6,"D65 white converts to linear sRGB R=1");
        near(white.y,1,2e-6,"D65 white converts to linear sRGB G=1");
        near(white.z,1,2e-6,"D65 white converts to linear sRGB B=1");
        near(linear_to_srgb(0),0,0,"sRGB zero");
        near(linear_to_srgb(1),1,1e-14,"sRGB unit white");
        near(blackbody_relative(560,6500),1,1e-14,"Blackbody reference normalization");
        require(blackbody_relative(700,2856)>blackbody_relative(450,2856),"Warm blackbody has red weighting");
        require(blackbody_relative(450,6500)>blackbody_relative(450,2856),"Hotter blackbody has more relative blue");

        TemporaryFiles files;
        const std::string header="wavelength_nm,n,absorption_per_mm\n";
        auto custom=load_material_csv(files.write("# Synthetic fixture\n"+header+"380,1.8,0.1\n580,1.6,0.3\n780,1.4,0.5\n"));
        near(custom.ior(480),1.7,1e-14,"CSV interpolation of index");
        near(custom.absorption(680),0.4,1e-14,"CSV interpolation of absorption");
        near(custom.ior(780),1.4,1e-14,"CSV final endpoint");
        near(custom.absorption(380),0.1,1e-14,"CSV first endpoint");
        near(custom.density_g_cm3,0,0,"CSV does not invent material density");
        const std::vector<std::string> bad={
            "", "wrong,n,absorption_per_mm\n380,1.5,0\n780,1.5,0\n",
            header+"380,1.5,0\n", header+"381,1.5,0\n780,1.5,0\n",
            header+"380,1.5,0\n779,1.5,0\n", header+"380,1.5,0\n380,1.4,0\n780,1.5,0\n",
            header+"780,1.5,0\n380,1.5,0\n", header+"380,0.8,0\n780,1.5,0\n",
            header+"380,1.5,-0.1\n780,1.5,0\n", header+"380,nan,0\n780,1.5,0\n",
            header+"380,1.5,inf\n780,1.5,0\n", header+"380,1.5oops,0\n780,1.5,0\n",
            header+"380,1.5,0,4\n780,1.5,0\n", header+"380,1.5,\n780,1.5,0\n"
        };
        for (const auto& csv:bad)
            throws([&]{(void)load_material_csv(files.write(csv));},"Reject malformed/incomplete material CSV");
        std::cout<<"Physics checks passed: "<<checks<<"; CIE y integral="<<cie_y_integral()<<" nm\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr<<"Physics test failure after "<<checks<<" checks: "<<e.what()<<'\n';
        return 1;
    }
}
