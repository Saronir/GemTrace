#include "gemtrace/illuminant.hpp"
#include "gemtrace/spectrum.hpp"

#include <chrono>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iomanip>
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
void near_xyz(Vec3 actual,Vec3 expected,double tolerance,const std::string& message) {
    near(actual.x,expected.x,tolerance,message+" X");
    near(actual.y,expected.y,tolerance,message+" Y");
    near(actual.z,expected.z,tolerance,message+" Z");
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
            ("gemtrace-colorimetry-"+std::to_string(std::chrono::high_resolution_clock::now().time_since_epoch().count()));
        std::filesystem::create_directory(directory);
    }
    ~TemporaryFiles() { std::error_code error; std::filesystem::remove_all(directory,error); }
    std::string write(const std::string& data) const {
        const auto path=directory/"source.csv";
        std::ofstream file(path); file<<data; file.close();
        return path.string();
    }
};
void white_point(const std::string& name,double x,double y,double tolerance) {
    const auto source=make_illuminant(name);
    const Vec3 white=source_white_xyz(source);
    const double sum=white.x+white.y+white.z;
    near(white.y,1,1e-15,name+" white Y normalization");
    near(white.x/sum,x,tolerance,name+" reference white chromaticity x");
    near(white.y/sum,y,tolerance,name+" reference white chromaticity y");
    std::cout<<std::setprecision(12)<<name<<" white XYZ="<<white.x<<",1,"<<white.z
             <<" xy="<<white.x/sum<<","<<white.y/sum<<"\n";
}
} // namespace

int main() {
    try {
        // Direct reference samples from the official CIE dataset and its
        // metadata's validation row at 479 nm, independent of generated arrays.
        near_xyz(cie_xyz(479),{0.1042979,0.1334528,0.8566193},1e-14,"CIE metadata sample at 479 nm");
        near_xyz(cie_xyz(555),{0.5120501,1.0,0.005749999},1e-14,"CIE photopic peak sample");
        near_xyz(cie_xyz(780),{0.00004150994,0.00001499,0},1e-14,"CIE long-wavelength boundary");
        near_xyz(cie_xyz(500.25),{0.00461929325,0.326850525,0.268704275},1e-14,"Linear observer interpolation");
        near_xyz(cie_xyz(379.99),{},0,"Observer vanishes below declared band");
        near_xyz(cie_xyz(780.01),{},0,"Observer vanishes above declared band");
        near(cie_y_integral(),106.85639928288,2e-12,"Integral of 380--780 nm tabulated y-bar");
        throws([]{ (void)cie_xyz(infinity); },"Reject infinite wavelength");
        require(std::abs(cie_xyz_analytic(555).y-cie_xyz(555).y)>1e-4,"Legacy analytic fit remains a distinct optional comparison");

        near(make_illuminant("d65").relative_power(419),0.932372,1e-14,"Official D65 sample");
        near(make_illuminant("d50").relative_power(419),0.596817,1e-14,"Official D50 sample");
        near(make_illuminant("a").relative_power(419),0.20647,1e-14,"Official A sample");
        for (const auto& name:{"d65","d50","a"}) {
            const auto source=make_illuminant(name);
            near(source.relative_power(560),1,0,std::string(name)+" normalization at 560 nm");
            require(source.samples.size()==401,std::string(name)+" uses the complete 1 nm visible table");
        }
        for (const auto& name:illuminant_names()) {
            const auto source=make_illuminant(name);
            require(photopic_integral(source)>0,name+" positive photopic integral");
            for (double wavelength:{380.0,400.5,555.0,779.75,780.0})
                require(std::isfinite(source.relative_power(wavelength)) && source.relative_power(wavelength)>=0,
                        name+" valid spectral sample");
            throws([&]{ (void)source.relative_power(379); },name+" rejects out-of-band queries");
        }
        near(photopic_integral(make_illuminant("e")),cie_y_integral(),2e-12,"Equal-energy normalization uses matching observer");
        near(make_illuminant("blackbody",3200).relative_power(560),1,0,"Blackbody normalization at 560 nm");
        require(std::abs(make_illuminant("blackbody",6500).relative_power(420)
                        -make_illuminant("d65").relative_power(420))>0.01,
                "Daylight D65 is not replaced by a temperature-only Planck curve");
        // Published conventional chromaticities use the full CIE observer.
        // A 3e-5 tolerance accommodates explicit 380--780 nm truncation and
        // continuous linear interpolation rather than a discrete full-band sum.
        white_point("d65",0.31272,0.32903,3e-5);
        white_point("d50",0.34567,0.35850,3e-5);
        white_point("a",0.44758,0.40745,3e-5);
        throws([]{ (void)make_illuminant("unknown"); },"Reject unknown illuminants");
        throws([]{ (void)make_illuminant("blackbody",0); },"Reject zero blackbody temperature");
        throws([]{ (void)make_illuminant("blackbody",infinity); },"Reject infinite blackbody temperature");

        TemporaryFiles temporary;
        const auto ramp=load_illuminant_csv(temporary.write(
            "\xEF\xBB\xBF# simple input with UTF-8 BOM and comments\n\n"
            "wavelength_nm,relative_power\r\n380,0\r\n580,2\r\n780,0\r\n"));
        near(ramp.relative_power(480),1,1e-14,"Custom CSV interpolates original knots");
        near(ramp.relative_power(680),1,1e-14,"Custom CSV interpolates descending segment");
        // A triangle completely between integer nanometres would be entirely
        // lost by 1 nm source resampling. Symmetry gives area times the observer
        // at its centroid, because the observer is linear on this interval.
        const auto narrow=load_illuminant_csv(temporary.write(
            "wavelength_nm,relative_power\n380,0\n500.125,0\n500.1875,4\n500.25,0\n780,0\n"));
        const Vec3 expected={0.0046894699375*0.25,0.32588789375*0.25,0.26952820625*0.25};
        near_xyz(illuminant_xyz_integral(narrow),expected,2e-14,"Exact sub-nanometre triangular source integral");
        near(narrow.relative_power(500),0,0,"Narrow source has no integer-grid power");
        near(narrow.relative_power(500.1875),4,0,"Narrow source peak is preserved");
        Illuminant adjacent=narrow;
        const double line_left=std::nextafter(500.0,501.0);
        const double line_center=std::nextafter(line_left,501.0);
        const double line_right=std::nextafter(line_center,501.0);
        adjacent.samples={{380,0},{line_left,0},{line_center,1e12},{line_right,0},{780,0}};
        const Vec3 tiny_expected=cie_xyz(line_center)*(0.5*(line_right-line_left)*1e12);
        near_xyz(illuminant_xyz_integral(adjacent),tiny_expected,2e-15,
                 "Adjacent floating-point knots integrate without needing representable midpoints");
        Illuminant scaled=narrow;
        for (auto& sample:scaled.samples) sample.relative_power*=17;
        near_xyz(source_white_xyz(scaled),source_white_xyz(narrow),2e-14,"Source white point is invariant to power scale");
        const auto wider=load_illuminant_csv(temporary.write(
            "wavelength_nm,relative_power\n300,1\n830,1\n"));
        near(photopic_integral(wider),cie_y_integral(),2e-12,"Extra source range is truncated to renderer band");

        for (const auto& data:{
            "", "wavelength,power\n380,1\n780,1\n",
            "wavelength_nm,relative_power\n380,1\n",
            "wavelength_nm,relative_power\n380,1\n380,2\n780,1\n",
            "wavelength_nm,relative_power\n780,1\n380,1\n",
            "wavelength_nm,relative_power\n381,1\n780,1\n",
            "wavelength_nm,relative_power\n380,1\n779,1\n",
            "wavelength_nm,relative_power\n380,-1\n780,1\n",
            "wavelength_nm,relative_power\n380,nan\n780,1\n",
            "wavelength_nm,relative_power\n380,1\ninf,1\n",
            "wavelength_nm,relative_power\n380,1,2\n780,1\n",
            "wavelength_nm,relative_power\n380,1foo\n780,1\n",
            "wavelength_nm,relative_power\n380,0\n780,0\n",
            "wavelength_nm,relative_power\n300,1\n380,0\n780,0\n830,1\n"
        }) {
            const auto path=temporary.write(data);
            throws([&]{ (void)load_illuminant_csv(path); },"Reject malformed, invalid, or zero-visible-power CSV");
        }
        throws([&]{ (void)load_illuminant_csv((temporary.directory/"missing.csv").string()); },"Reject missing CSV");
        std::cout<<"Colorimetry checks passed: "<<checks<<"\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr<<"Colorimetry test failed: "<<error.what()<<"\n";
        return 1;
    }
}
