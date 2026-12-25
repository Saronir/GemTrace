#include "gemtrace/spectrum.hpp"
#include "gemtrace/cie_tables.hpp"

#include <stdexcept>

namespace gemtrace {
namespace {
double lobe(double wavelength, double center, double left, double right) {
    const double t = (wavelength-center)*(wavelength<center ? left : right);
    return std::exp(-0.5*t*t);
}
void check_indices(double eta_i, double eta_t) {
    if (!(eta_i>0) || !(eta_t>0) || !std::isfinite(eta_i) || !std::isfinite(eta_t))
        throw std::invalid_argument("Refractive indices must be finite and positive");
}
double log_expm1(double value) {
    return value>50.0 ? value : std::log(std::expm1(value));
}
} // namespace

Vec3 cie_xyz(double wavelength_nm) {
    if (!std::isfinite(wavelength_nm))
        throw std::invalid_argument("Wavelength must be finite");
    if (wavelength_nm<wavelength_min_nm || wavelength_nm>wavelength_max_nm)
        return {};
    const double position=wavelength_nm-wavelength_min_nm;
    const auto lower=std::min(static_cast<std::size_t>(position),cie_tables::observer.size()-2);
    const double fraction=position-static_cast<double>(lower);
    return cie_tables::observer[lower]*(1.0-fraction)+cie_tables::observer[lower+1]*fraction;
}

Vec3 cie_xyz_analytic(double wavelength_nm) {
    if (!std::isfinite(wavelength_nm))
        throw std::invalid_argument("Wavelength must be finite");
    if (wavelength_nm<wavelength_min_nm || wavelength_nm>wavelength_max_nm)
        return {};
    // Equation (4), Table 1 of Wyman et al. (2013). Values are the coefficients
    // of the published fit; this is not a downloaded CIE lookup table.
    return {
        0.362*lobe(wavelength_nm,442.0,0.0624,0.0374)
      + 1.056*lobe(wavelength_nm,599.8,0.0264,0.0323)
      - 0.065*lobe(wavelength_nm,501.1,0.0490,0.0382),
        0.821*lobe(wavelength_nm,568.8,0.0213,0.0247)
      + 0.286*lobe(wavelength_nm,530.9,0.0613,0.0322),
        1.217*lobe(wavelength_nm,437.0,0.0845,0.0278)
      + 0.681*lobe(wavelength_nm,459.0,0.0385,0.0725)
    };
}

double cie_y_integral() {
    // The integral of a linearly interpolated table is exactly the trapezoidal
    // sum. Its 1 nm spacing supplies the wavelength unit in this result.
    static const double integral = [] {
        double sum=0.5*(cie_tables::observer.front().y+cie_tables::observer.back().y);
        for (std::size_t i=1;i+1<cie_tables::observer.size();++i)
            sum+=cie_tables::observer[i].y;
        return sum;
    }();
    return integral;
}

Vec3 xyz_to_linear_srgb(Vec3 xyz) {
    return {
         3.2404542*xyz.x-1.5371385*xyz.y-0.4985314*xyz.z,
        -0.9692660*xyz.x+1.8760108*xyz.y+0.0415560*xyz.z,
         0.0556434*xyz.x-0.2040259*xyz.y+1.0572252*xyz.z
    };
}

double linear_to_srgb(double value) {
    return value<=0.0031308 ? 12.92*value : 1.055*std::pow(value,1.0/2.4)-0.055;
}

double blackbody_relative(double wavelength_nm, double kelvin) {
    if (!(wavelength_nm>0) || !std::isfinite(wavelength_nm) ||
        !(kelvin>0) || !std::isfinite(kelvin))
        throw std::invalid_argument("Blackbody wavelength and temperature must be finite and positive");
    constexpr double second_radiation_constant_nm_kelvin=1.4387768775039338e7;
    const double exponent=5.0*std::log(560.0/wavelength_nm)
        +log_expm1(second_radiation_constant_nm_kelvin/(560.0*kelvin))
        -log_expm1(second_radiation_constant_nm_kelvin/(wavelength_nm*kelvin));
    return std::exp(exponent);
}

double fresnel_dielectric(double cos_theta_i, double eta_i, double eta_t) {
    check_indices(eta_i,eta_t);
    if (!std::isfinite(cos_theta_i))
        throw std::invalid_argument("Incidence cosine must be finite");
    if (eta_i==eta_t) return 0.0;
    const double ci=std::clamp(std::abs(cos_theta_i),0.0,1.0);
    const double eta=eta_i/eta_t;
    const double sin2_t=eta*eta*std::max(0.0,1.0-ci*ci);
    if (sin2_t>=1.0) return 1.0;
    const double ct=std::sqrt(1.0-sin2_t);
    const double rs=(eta_i*ci-eta_t*ct)/(eta_i*ci+eta_t*ct);
    const double rp=(eta_t*ci-eta_i*ct)/(eta_t*ci+eta_i*ct);
    return std::clamp(0.5*(rs*rs+rp*rp),0.0,1.0);
}

bool refract(Vec3 incident, Vec3 normal_facing_incident,
             double eta_i, double eta_t, Vec3& transmitted) {
    check_indices(eta_i,eta_t);
    if (!finite(incident) || !finite(normal_facing_incident) ||
        dot(incident,incident)<1e-30 || dot(normal_facing_incident,normal_facing_incident)<1e-30)
        throw std::invalid_argument("Refraction directions must be finite and nonzero");
    const Vec3 wi=normalize(incident), n=normalize(normal_facing_incident);
    const double raw_ci=-dot(wi,n);
    if (raw_ci < -1e-10)
        throw std::invalid_argument("Refraction normal must face the incident ray");
    if (eta_i==eta_t) { transmitted=wi; return true; }
    const double ci=std::clamp(raw_ci,0.0,1.0);
    const double eta=eta_i/eta_t;
    const double sin2_t=eta*eta*std::max(0.0,1.0-ci*ci);
    if (sin2_t>=1.0) return false;
    transmitted=normalize(eta*wi+(eta*ci-std::sqrt(1.0-sin2_t))*n);
    return true;
}
} // namespace gemtrace
