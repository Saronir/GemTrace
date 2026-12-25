#include "gemtrace/illuminant.hpp"
#include "gemtrace/cie_tables.hpp"
#include "gemtrace/spectrum.hpp"

#include <algorithm>
#include <array>
#include <cctype>
#include <filesystem>
#include <fstream>
#include <stdexcept>

namespace gemtrace {
namespace {
std::string trim(const std::string& value) {
    const auto first=value.find_first_not_of(" \t\r\n");
    if (first==std::string::npos) return {};
    return value.substr(first,value.find_last_not_of(" \t\r\n")-first+1);
}
std::string lowercase(std::string value) {
    for (auto& character:value)
        character=static_cast<char>(std::tolower(static_cast<unsigned char>(character)));
    return value;
}
double parse_number(const std::string& text,std::size_t line) {
    const auto value=trim(text);
    std::size_t parsed=0;
    double result=0;
    try { result=std::stod(value,&parsed); }
    catch (const std::exception&) {
        throw std::invalid_argument("Invalid illuminant number on CSV line "+std::to_string(line));
    }
    if (parsed!=value.size() || !std::isfinite(result))
        throw std::invalid_argument("Illuminant values must be finite numbers on CSV line "+std::to_string(line));
    return result;
}
void validate_table(const std::vector<IlluminantSample>& samples) {
    if (samples.size()<2)
        throw std::invalid_argument("Illuminant CSV needs at least two samples");
    for (std::size_t i=0;i<samples.size();++i) {
        const auto& sample=samples[i];
        if (!(sample.wavelength_nm>0) || !std::isfinite(sample.wavelength_nm) ||
            !std::isfinite(sample.relative_power) || sample.relative_power<0)
            throw std::invalid_argument("Illuminant wavelengths must be positive; spectral power must be finite and nonnegative");
        if (i && !(sample.wavelength_nm>samples[i-1].wavelength_nm))
            throw std::invalid_argument("Illuminant wavelengths must be strictly increasing");
    }
    if (samples.front().wavelength_nm>wavelength_min_nm || samples.back().wavelength_nm<wavelength_max_nm)
        throw std::invalid_argument("Illuminant samples must cover the complete 380--780 nm interval");
}
Illuminant tabulated(const std::string& name,const std::string& description,
                    const std::array<double,401>& values) {
    Illuminant source;
    source.name=name;
    source.description=description;
    source.model=IlluminantModel::Tabulated;
    source.samples.reserve(values.size());
    for (std::size_t i=0;i<values.size();++i)
        source.samples.push_back({wavelength_min_nm+static_cast<double>(i),values[i]/100.0});
    return source;
}
double gaussian(double wavelength,double center,double width) {
    const double position=(wavelength-center)/width;
    return std::exp(-0.5*position*position);
}
} // namespace

double Illuminant::relative_power(double wavelength_nm) const {
    if (!std::isfinite(wavelength_nm) || wavelength_nm<wavelength_min_nm || wavelength_nm>wavelength_max_nm)
        throw std::invalid_argument("Illuminant wavelength must be within 380--780 nm");
    double power=0;
    switch (model) {
    case IlluminantModel::EqualEnergy:
        return 1.0;
    case IlluminantModel::Blackbody:
        power=blackbody_relative(wavelength_nm,temperature_kelvin);
        break;
    case IlluminantModel::SyntheticOffice:
        // Legacy illustrative blue-pump plus broad phosphor source. This is
        // neither measured office lighting nor a standard CIE illuminant.
        power=0.08+0.9*gaussian(wavelength_nm,447,12)
            +1.15*gaussian(wavelength_nm,555,61)+0.4*gaussian(wavelength_nm,610,46);
        break;
    case IlluminantModel::Tabulated: {
        if (samples.size()<2 || wavelength_nm<samples.front().wavelength_nm ||
            wavelength_nm>samples.back().wavelength_nm)
            throw std::invalid_argument("Illuminant table does not cover the requested wavelength");
        const auto upper=std::lower_bound(samples.begin(),samples.end(),wavelength_nm,
            [](const IlluminantSample& sample,double wavelength) { return sample.wavelength_nm<wavelength; });
        if (upper==samples.end())
            throw std::invalid_argument("Illuminant table does not cover the requested wavelength");
        if (upper==samples.begin() || upper->wavelength_nm==wavelength_nm) {
            power=upper->relative_power;
        } else {
            const auto& a=*(upper-1);
            const double t=(wavelength_nm-a.wavelength_nm)/(upper->wavelength_nm-a.wavelength_nm);
            power=(1.0-t)*a.relative_power+t*upper->relative_power;
        }
        break;
    }
    default:
        throw std::invalid_argument("Unknown illuminant model");
    }
    if (!std::isfinite(power) || power<0)
        throw std::invalid_argument("Illuminant produced invalid spectral power");
    return power;
}

std::vector<std::string> illuminant_names() { return {"d65","d50","a","e","blackbody","office"}; }

Illuminant make_illuminant(const std::string& requested_name,double temperature_kelvin) {
    const auto name=lowercase(requested_name);
    if (name=="d65")
        return tabulated(name,"CIE standard illuminant D65, official 1 nm spectral table",cie_tables::illuminant_d65);
    if (name=="d50")
        return tabulated(name,"CIE standard illuminant D50, official 1 nm spectral table",cie_tables::illuminant_d50);
    if (name=="a")
        return tabulated(name,"CIE standard illuminant A, official 1 nm spectral table",cie_tables::illuminant_a);
    Illuminant source;
    source.name=name;
    if (name=="e") {
        source.description="Equal-energy illuminant E over 380--780 nm";
    } else if (name=="blackbody") {
        // Outside this range the visible-band Planck ratio is needlessly
        // ill-conditioned, and these temperatures are not useful source presets.
        if (!std::isfinite(temperature_kelvin) || temperature_kelvin<500 || temperature_kelvin>100000)
            throw std::invalid_argument("Blackbody temperature must be within 500--100000 K");
        source.model=IlluminantModel::Blackbody;
        source.temperature_kelvin=temperature_kelvin;
        source.description="Planck blackbody, relative power normalized at 560 nm";
    } else if (name=="office") {
        source.model=IlluminantModel::SyntheticOffice;
        source.description="Synthetic illustrative blue-pump and phosphor source; not measured office lighting";
    } else {
        throw std::invalid_argument("Unknown illuminant: "+requested_name);
    }
    return source;
}

Illuminant load_illuminant_csv(const std::string& path) {
    std::ifstream input(path);
    if (!input) throw std::runtime_error("Cannot open illuminant CSV: "+path);
    Illuminant source;
    source.name="custom:"+std::filesystem::path(path).filename().string();
    source.description="User-supplied piecewise-linear relative spectral power";
    source.model=IlluminantModel::Tabulated;
    std::string line;
    std::size_t line_number=0;
    bool have_header=false;
    while (std::getline(input,line)) {
        ++line_number;
        if (line_number==1 && line.rfind("\xEF\xBB\xBF",0)==0) line.erase(0,3);
        line=trim(line);
        if (line.empty() || line.front()=='#') continue;
        if (!have_header) {
            if (line!="wavelength_nm,relative_power")
                throw std::invalid_argument("Illuminant CSV header must be wavelength_nm,relative_power");
            have_header=true;
            continue;
        }
        const auto comma=line.find(',');
        if (comma==std::string::npos || line.find(',',comma+1)!=std::string::npos)
            throw std::invalid_argument("Illuminant CSV requires two columns on line "+std::to_string(line_number));
        source.samples.push_back({parse_number(line.substr(0,comma),line_number),
                                  parse_number(line.substr(comma+1),line_number)});
    }
    if (!input.eof()) throw std::runtime_error("Cannot read illuminant CSV: "+path);
    if (!have_header) throw std::invalid_argument("Illuminant CSV is empty");
    validate_table(source.samples);
    if (!(photopic_integral(source)>0))
        throw std::invalid_argument("Illuminant CSV must contain nonzero power in 380--780 nm");
    return source;
}

Vec3 illuminant_xyz_integral(const Illuminant& illuminant) {
    if (illuminant.model==IlluminantModel::Tabulated) validate_table(illuminant.samples);
    std::vector<double> knots;
    knots.reserve(401+illuminant.samples.size());
    for (int wavelength=380;wavelength<=780;++wavelength)
        knots.push_back(static_cast<double>(wavelength));
    if (illuminant.model==IlluminantModel::Tabulated) {
        for (const auto& sample:illuminant.samples)
            if (sample.wavelength_nm>wavelength_min_nm && sample.wavelength_nm<wavelength_max_nm)
                knots.push_back(sample.wavelength_nm);
    }
    std::sort(knots.begin(),knots.end());
    knots.erase(std::unique(knots.begin(),knots.end()),knots.end());
    Vec3 result;
    const auto evaluate=[&](double wavelength) {
        return cie_xyz(wavelength)*illuminant.relative_power(wavelength);
    };
    const bool piecewise_linear=illuminant.model==IlluminantModel::Tabulated ||
                                illuminant.model==IlluminantModel::EqualEnergy;
    for (std::size_t i=1;i<knots.size();++i) {
        const double a=knots[i-1], b=knots[i];
        if (piecewise_linear) {
            // Integrate the product of two linear functions analytically.
            // Endpoint form remains accurate even when an interval is too
            // narrow to have a representable floating-point midpoint.
            const double p0=illuminant.relative_power(a)*((b-a)/6.0);
            const double p1=illuminant.relative_power(b)*((b-a)/6.0);
            result+=cie_xyz(a)*(2*p0+p1)+cie_xyz(b)*(p0+2*p1);
        } else {
            // Smooth analytic Planck/office sources: four-point Gauss-Legendre
            // quadrature on each <=1 nm observer interval.
            constexpr std::array<double,2> positions={0.3399810435848563,0.8611363115940526};
            constexpr std::array<double,2> weights={0.6521451548625461,0.3478548451374538};
            const double half=0.5*(b-a), midpoint=a+half;
            for (std::size_t k=0;k<positions.size();++k)
                result+=(evaluate(midpoint-half*positions[k])+evaluate(midpoint+half*positions[k]))*(half*weights[k]);
        }
    }
    if (!finite(result)) throw std::invalid_argument("Illuminant integral is not finite");
    return result;
}

double photopic_integral(const Illuminant& illuminant) { return illuminant_xyz_integral(illuminant).y; }

Vec3 source_white_xyz(const Illuminant& illuminant) {
    const Vec3 integral=illuminant_xyz_integral(illuminant);
    if (!(integral.y>0)) throw std::invalid_argument("Illuminant must have positive photopic power");
    const Vec3 white=integral/integral.y;
    if (!finite(white)) throw std::invalid_argument("Illuminant white point is not finite");
    return white;
}
} // namespace gemtrace
