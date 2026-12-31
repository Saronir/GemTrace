#include "gemtrace/material.hpp"
#include "gemtrace/pleochroism_tables.hpp"
#include "gemtrace/spectrum.hpp"

#include <algorithm>
#include <iterator>
#include <array>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <stdexcept>

namespace gemtrace {
namespace {
void check_wavelength(double wavelength_nm) {
    if (!std::isfinite(wavelength_nm) || wavelength_nm<wavelength_min_nm ||
        wavelength_nm>wavelength_max_nm)
        throw std::out_of_range("Material wavelength must be in [380,780] nm");
}
double sellmeier(double wavelength_nm, const std::array<double,3>& strengths,
                 const std::array<double,3>& poles_um) {
    const double l=wavelength_nm*1e-3, l2=l*l;
    double n2=1.0;
    for (std::size_t i=0;i<3;++i) n2+=strengths[i]*l2/(l2-poles_um[i]*poles_um[i]);
    return std::sqrt(n2);
}
double ghosh(double wavelength_nm,double a,double b,double c,double d,double e) {
    // Ghosh 1999: n^2=A+B*lambda^2/(lambda^2-C)+D*lambda^2/(lambda^2-E),
    // wavelength in micrometres, C and E in micrometres squared.
    const double l=wavelength_nm*1e-3,l2=l*l;
    return std::sqrt(a+b*l2/(l2-c)+d*l2/(l2-e));
}
MaterialSample interpolate(const std::vector<MaterialSample>& samples, double wavelength_nm) {
    if (samples.size()<2 || wavelength_nm<samples.front().wavelength_nm ||
        wavelength_nm>samples.back().wavelength_nm)
        throw std::out_of_range("Custom material does not cover the requested wavelength");
    const auto hi=std::lower_bound(samples.begin(),samples.end(),wavelength_nm,
        [](const MaterialSample& sample,double wavelength) { return sample.wavelength_nm<wavelength; });
    if (hi==samples.begin() || (hi!=samples.end() && hi->wavelength_nm==wavelength_nm)) return *hi;
    if (hi==samples.end()) return samples.back();
    const auto& a=*(hi-1); const auto& b=*hi;
    const double t=(wavelength_nm-a.wavelength_nm)/(b.wavelength_nm-a.wavelength_nm);
    return {wavelength_nm,a.n+t*(b.n-a.n),
            a.absorption_per_mm+t*(b.absorption_per_mm-a.absorption_per_mm)};
}
std::string trim(std::string s) {
    const auto first=s.find_first_not_of(" \t\r\n");
    if (first==std::string::npos) return {};
    return s.substr(first,s.find_last_not_of(" \t\r\n")-first+1);
}
double parse_number(const std::string& token,std::size_t line) {
    std::size_t used=0;
    double value=0;
    try { value=std::stod(token,&used); }
    catch (...) { throw std::runtime_error("Invalid material CSV number at line "+std::to_string(line)); }
    if (used!=token.size() || !std::isfinite(value))
        throw std::runtime_error("Nonfinite or malformed material CSV number at line "+std::to_string(line));
    return value;
}
std::array<std::string,3> split_row(const std::string& line,std::size_t line_number) {
    std::array<std::string,3> fields;
    std::size_t start=0;
    for (std::size_t i=0;i<3;++i) {
        const auto comma=line.find(',',start);
        if ((i<2 && comma==std::string::npos) || (i==2 && comma!=std::string::npos))
            throw std::runtime_error("Material CSV requires exactly three columns at line "+std::to_string(line_number));
        fields[i]=trim(line.substr(start,comma==std::string::npos ? comma : comma-start));
        if (fields[i].empty()) throw std::runtime_error("Empty material CSV field at line "+std::to_string(line_number));
        start=comma==std::string::npos ? line.size() : comma+1;
    }
    return fields;
}
} // namespace

double Material::ior(double wavelength_nm) const {
    check_wavelength(wavelength_nm);
    switch (index_model) {
    case IndexModel::DiamondSellmeier: {
        const double l2=wavelength_nm*wavelength_nm;
        return std::sqrt(1.0+4.658*l2/(l2-112.5*112.5));
    }
    case IndexModel::SapphireSellmeier:
        // Malitson 1962 ordinary ray, Table I (24 C), lambda in micrometres.
        return sellmeier(wavelength_nm,{1.023798,1.058264,5.280792},
                         {0.06144821,0.1106997,17.92656});
    case IndexModel::SiC6H: {
        // Powell, NASA TN D-6635, 6H polytype. Lambda in nm.
        const double u=1/(wavelength_nm*wavelength_nm);
        return 2.5617+u*(27210+923500000*u);
    }
    case IndexModel::SpinelCauchy: {
        // Deliberately approximate educational model, NOT a measured fit.
        const double um=wavelength_nm*1e-3;
        return 1.7000+0.0068/(um*um);
    }
    case IndexModel::SilicaSellmeier:
        return sellmeier(wavelength_nm,{0.6961663,0.4079426,0.8974794},
                         {0.0684043,0.1162414,9.896161});
    case IndexModel::QuartzGhosh:
        return ghosh(wavelength_nm,1.28604141,1.07044083,.0100585997,1.10202242,100);
    case IndexModel::CalciteGhosh:
        return ghosh(wavelength_nm,1.73358749,.96464345,.0194325203,1.82831454,120);
    case IndexModel::IllustrativeCauchy: {
        const double um=wavelength_nm*1e-3;
        return cauchy_a+cauchy_b_um2/(um*um);
    }
    case IndexModel::Tabulated: return interpolate(samples,wavelength_nm).n;
    }
    throw std::logic_error("Unknown index model");
}

double Material::ior_ordinary(double wavelength_nm) const {
    check_wavelength(wavelength_nm);
    if(uniaxial_model==UniaxialModel::Sapphire1972)
        return sellmeier(wavelength_nm,{1.4313493,.65054713,5.3414021},
                         {.0726631,.1193242,18.028251});
    return ior(wavelength_nm);
}

double Material::ior_extraordinary(double wavelength_nm) const {
    check_wavelength(wavelength_nm);
    switch(uniaxial_model) {
    case UniaxialModel::None: return ior(wavelength_nm);
    case UniaxialModel::Sapphire1972:
        return sellmeier(wavelength_nm,{1.5039759,.55069141,6.5927379},
                         {.0740288,.1216529,20.072248});
    case UniaxialModel::QuartzGhosh:
        return ghosh(wavelength_nm,1.28851804,1.09509924,.0102101864,1.15662475,100);
    case UniaxialModel::CalciteGhosh:
        return ghosh(wavelength_nm,1.35859695,.82427830,.0106689543,.14429128,120);
    case UniaxialModel::SiC6H: {
        const double u=1/(wavelength_nm*wavelength_nm);
        return 2.6001+u*(26940+1477300000*u);
    }
    case UniaxialModel::IllustrativeCauchy: {
        const double um=wavelength_nm*1e-3;
        return extraordinary_cauchy_a+extraordinary_cauchy_b_um2/(um*um);
    }
    }
    throw std::logic_error("Unknown uniaxial index model");
}

namespace {
template<std::size_t N>
PrincipalAbsorption interpolate_pair(const spectra::Knot (&table)[N],double nm) {
    // Both tables have endpoints at 380 and 780. Interpolate alpha, not transmission.
    const auto* hi=std::lower_bound(std::begin(table)+1,std::end(table),nm,
        [](const spectra::Knot& k,double w){return k.nm<w;});
    const auto& lo=hi[-1];
    const double t=(nm-lo.nm)/(hi->nm-lo.nm);
    return {std::lerp(lo.perpendicular,hi->perpendicular,t),
            std::lerp(lo.parallel,hi->parallel,t)};
}
} // namespace

const char* Material::absorption_source() const {
    switch(polarized_profile) {
    case PolarizedProfile::PinkSapphire: return "Shen et al. (2021), Fig. 4, synthetic Cr sapphire";
    case PolarizedProfile::RosinaOGR: return "10.1180/mgm.2022.125, Fig. 6d, Rosina OGR, 437 um";
    case PolarizedProfile::None: return "";
    }
    throw std::logic_error("Unknown polarized profile");
}

PrincipalAbsorption Material::principal_absorption(double wavelength_nm) const {
    check_wavelength(wavelength_nm);
    switch(polarized_profile) {
    case PolarizedProfile::PinkSapphire: return interpolate_pair(spectra::pink_sapphire,wavelength_nm);
    case PolarizedProfile::RosinaOGR: return interpolate_pair(spectra::tourmaline,wavelength_nm);
    case PolarizedProfile::None: {
        const double scalar=absorption(wavelength_nm);
        return {scalar,scalar};
    }
    }
    throw std::logic_error("Unknown polarized profile");
}

double Material::absorption(double wavelength_nm) const {
    check_wavelength(wavelength_nm);
    if (is_pleochroic()) return principal_absorption(wavelength_nm).perpendicular;
    if (index_model==IndexModel::Tabulated) return interpolate(samples,wavelength_nm).absorption_per_mm;
    double value=absorption_base_per_mm;
    for (const auto& band : absorption_bands) {
        const double x=(wavelength_nm-band.center_nm)/band.sigma_nm;
        value+=band.amplitude_per_mm*std::exp(-0.5*x*x);
    }
    return value;
}

std::vector<std::string> material_names() {
    return {"diamond","yellow-diamond","blue-diamond","sapphire","ruby","pink-sapphire","tourmaline",
            "pink-spinel","grey-spinel","clear-spinel","fused-silica",
            "quartz","amethyst","citrine","smoky-quartz","calcite",
            "moissanite","moissanite-6h","emerald","aquamarine","peridot","garnet","zircon"};
}

Material make_material(const std::string& name) {
    Material m;
    m.name=name;
    if (name=="diamond") return m;
    if (name=="yellow-diamond") {
        m.description="Diamond Sellmeier index; illustrative yellow absorption (not measured)";
        m.absorption_base_per_mm=0.002;
        m.absorption_bands={{415,50,0.70},{465,42,0.18}};
    } else if (name=="blue-diamond") {
        m.description="Diamond Sellmeier index; illustrative blue absorption (not measured)";
        m.absorption_base_per_mm=0.006;
        m.absorption_bands={{670,95,0.22},{555,60,0.045}};
    } else if (name=="pink-sapphire") {
        m.index_model=IndexModel::SapphireSellmeier;
        m.uniaxial_model=UniaxialModel::Sapphire1972;
        m.polarized_profile=PolarizedProfile::PinkSapphire;
        m.density_g_cm3=4.00;
        m.description="Synthetic pink sapphire, digitized Cr absorption and paired 1972 corundum indices";
    } else if (name=="tourmaline") {
        // Rosina elbaite proxy (10.5194/ejm-37-505-2025). No measured dispersion
        // for this overgrowth. A constant Cauchy pair preserves the index split.
        m.index_model=IndexModel::IllustrativeCauchy;
        m.uniaxial_model=UniaxialModel::IllustrativeCauchy;
        m.cauchy_a=1.64; m.extraordinary_cauchy_a=1.62;
        m.cauchy_b_um2=m.extraordinary_cauchy_b_um2=0;
        m.polarized_profile=PolarizedProfile::RosinaOGR;
        m.density_g_cm3=3.05;
        m.description="Elbaitic tourmaline, digitized Rosina OGR absorption, constant proxy indices 1.64/1.62";
    } else if (name=="sapphire" || name=="ruby") {
        m.index_model=IndexModel::SapphireSellmeier;
        m.uniaxial_model=UniaxialModel::Sapphire1972;
        m.density_g_cm3=4.00;
        m.description="Sapphire: legacy ordinary index by default; paired 1972 o/e indices in uniaxial mode; illustrative absorption";
        if (name=="sapphire") {
            m.absorption_base_per_mm=0.012;
            m.absorption_bands={{575,55,0.35},{650,85,0.55},{420,30,0.22}};
        } else {
            m.absorption_base_per_mm=0.008;
            m.absorption_bands={{540,65,0.65},{410,48,0.45}};
        }
    } else if (name=="pink-spinel" || name=="grey-spinel" || name=="clear-spinel") {
        m.index_model=IndexModel::SpinelCauchy;
        m.density_g_cm3=3.60;
        m.description="Approximate spinel Cauchy index; illustrative absorption (not measured)";
        if (name=="pink-spinel") {
            m.absorption_base_per_mm=0.008;
            m.absorption_bands={{535,45,0.32},{465,35,0.08}};
        } else if (name=="grey-spinel") {
            m.absorption_base_per_mm=0.12;
            m.absorption_bands={{550,100,0.018}};
        }
    } else if (name=="fused-silica") {
        m.index_model=IndexModel::SilicaSellmeier;
        m.density_g_cm3=2.20;
        m.description="Fused silica: Malitson 1965 Sellmeier index; not crystalline quartz";
    } else if (name=="quartz" || name=="amethyst" || name=="citrine" || name=="smoky-quartz") {
        m.index_model=IndexModel::QuartzGhosh;
        m.uniaxial_model=UniaxialModel::QuartzGhosh;
        m.density_g_cm3=2.65;
        m.description="Alpha quartz: Ghosh 1999 ordinary/extraordinary indices; optical activity omitted";
        if(name=="amethyst") {
            m.description+="; illustrative amethyst absorption (not measured)";
            m.absorption_base_per_mm=.006;
            m.absorption_bands={{550,46,.27},{640,95,.035}};
        } else if(name=="citrine") {
            m.description+="; illustrative citrine absorption (not measured)";
            m.absorption_base_per_mm=.004;
            m.absorption_bands={{420,50,.38},{460,40,.12}};
        } else if(name=="smoky-quartz") {
            m.description+="; illustrative smoky absorption (not measured)";
            m.absorption_base_per_mm=.10;
            m.absorption_bands={{430,110,.08}};
        }
    } else if(name=="calcite") {
        m.index_model=IndexModel::CalciteGhosh;
        m.uniaxial_model=UniaxialModel::CalciteGhosh;
        m.density_g_cm3=2.71;
        m.description="Clear calcite: Ghosh 1999 ordinary/extraordinary index pair; absorption set to zero";
    } else if(name=="moissanite-6h") {
        m.index_model=IndexModel::SiC6H;
        m.uniaxial_model=UniaxialModel::SiC6H;
        m.density_g_cm3=3.21;
        m.description="6H SiC, Powell 1972 prism fit (435.8-650.9 nm, extrapolated outside), zero absorption assumed";
    } else if(name=="moissanite" || name=="zircon") {
        m.index_model=IndexModel::IllustrativeCauchy;
        m.uniaxial_model=UniaxialModel::IllustrativeCauchy;
        if(name=="moissanite") {
            m.cauchy_a=2.55;m.cauchy_b_um2=.0333;
            m.extraordinary_cauchy_a=2.59;m.extraordinary_cauchy_b_um2=.034;
            m.density_g_cm3=3.21;
            m.description="Illustrative positive-uniaxial moissanite Cauchy pair; not measured or polytype-specific; zero absorption";
        } else {
            m.cauchy_a=1.88;m.cauchy_b_um2=.015;
            m.extraordinary_cauchy_a=1.93;m.extraordinary_cauchy_b_um2=.017;
            m.density_g_cm3=4.65;
            m.description="Illustrative positive-uniaxial zircon Cauchy pair; not measured; zero absorption";
        }
    } else if(name=="emerald" || name=="aquamarine") {
        m.index_model=IndexModel::IllustrativeCauchy;
        m.uniaxial_model=UniaxialModel::IllustrativeCauchy;
        m.density_g_cm3=2.72;
        m.cauchy_a=1.566;m.cauchy_b_um2=.0044;
        m.extraordinary_cauchy_a=1.560;m.extraordinary_cauchy_b_um2=.0043;
        m.description="Illustrative negative-uniaxial beryl Cauchy pair and absorption; neither is a measured stone spectrum";
        if(name=="emerald") {
            m.absorption_base_per_mm=.01;
            m.absorption_bands={{430,40,.55},{640,55,.50},{710,30,.06}};
        } else {
            m.absorption_base_per_mm=.007;
            m.absorption_bands={{640,80,.16},{420,40,.06}};
        }
    } else if(name=="peridot" || name=="garnet") {
        m.index_model=IndexModel::IllustrativeCauchy;
        if(name=="peridot") {
            m.cauchy_a=1.635;m.cauchy_b_um2=.0085;m.density_g_cm3=3.32;
            m.description="Illustrative isotropic peridot proxy; real biaxial transport omitted; Cauchy index and absorption not measured";
            m.absorption_base_per_mm=.007;
            m.absorption_bands={{435,50,.45},{650,70,.18}};
        } else {
            m.cauchy_a=1.755;m.cauchy_b_um2=.009;m.density_g_cm3=3.90;
            m.description="Illustrative isotropic red garnet Cauchy index and absorption; not a measured composition";
            m.absorption_base_per_mm=.015;
            m.absorption_bands={{450,50,.85},{535,50,.50}};
        }
    } else {
        throw std::invalid_argument("Unknown material '"+name+"'; use 'gemtrace materials'");
    }
    return m;
}

Material load_material_csv(const std::string& path) {
    std::ifstream input(path);
    if (!input) throw std::runtime_error("Cannot open material CSV: "+path);
    Material result;
    result.name=std::filesystem::path(path).stem().string();
    result.description="User-supplied spectral table; linearly interpolated, provenance supplied by user";
    result.index_model=IndexModel::Tabulated;
    result.density_g_cm3=0.0;
    bool header=false;
    std::string line;
    std::size_t line_number=0;
    while (std::getline(input,line)) {
        ++line_number;
        if (line_number==1 && line.size()>=3 && static_cast<unsigned char>(line[0])==0xef &&
            static_cast<unsigned char>(line[1])==0xbb && static_cast<unsigned char>(line[2])==0xbf)
            line.erase(0,3);
        line=trim(line);
        if (line.empty() || line[0]=='#') continue;
        const auto fields=split_row(line,line_number);
        if (!header) {
            if (fields!=std::array<std::string,3>{"wavelength_nm","n","absorption_per_mm"})
                throw std::runtime_error("Material CSV header must be wavelength_nm,n,absorption_per_mm");
            header=true;
            continue;
        }
        const MaterialSample sample={parse_number(fields[0],line_number),parse_number(fields[1],line_number),
                                     parse_number(fields[2],line_number)};
        if (!(sample.wavelength_nm>0) || sample.n<1.0 || sample.absorption_per_mm<0)
            throw std::runtime_error("Material CSV requires wavelength>0, n>=1, and absorption>=0 at line "+std::to_string(line_number));
        if (!result.samples.empty() && sample.wavelength_nm<=result.samples.back().wavelength_nm)
            throw std::runtime_error("Material CSV wavelengths must be strictly increasing at line "+std::to_string(line_number));
        result.samples.push_back(sample);
    }
    if (!input.eof()) throw std::runtime_error("Failed while reading material CSV: "+path);
    if (!header || result.samples.size()<2)
        throw std::runtime_error("Material CSV requires a header and at least two spectral rows");
    if (result.samples.front().wavelength_nm>wavelength_min_nm ||
        result.samples.back().wavelength_nm<wavelength_max_nm)
        throw std::runtime_error("Material CSV must cover the full 380-780 nm interval; extrapolation is disabled");
    return result;
}
} // namespace gemtrace
