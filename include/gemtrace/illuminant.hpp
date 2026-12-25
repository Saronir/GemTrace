#pragma once

#include "gemtrace/math.hpp"
#include <string>
#include <vector>

namespace gemtrace {
struct IlluminantSample {
    double wavelength_nm;
    double relative_power;
};
enum class IlluminantModel { Tabulated, EqualEnergy, Blackbody, SyntheticOffice };

struct Illuminant {
    std::string name;
    std::string description;
    IlluminantModel model=IlluminantModel::EqualEnergy;
    double temperature_kelvin=6500;
    std::vector<IlluminantSample> samples;
    // Dimensionless relative spectral power; no photopic normalization here.
    // Requests must be within the renderer's declared 380--780 nm interval.
    double relative_power(double wavelength_nm) const;
};

// Names: d65, d50, a, e, blackbody, office. Temperature affects blackbody only
// and must be 500--100000 K. Official source tables are scaled to 1 at 560 nm.
Illuminant make_illuminant(const std::string& name,double temperature_kelvin=6500);
// Exact header wavelength_nm,relative_power. Strictly increasing positive
// wavelengths must cover 380--780 nm; finite nonnegative powers must have a
// positive integral in that band. Empty lines and # comments are accepted.
Illuminant load_illuminant_csv(const std::string& path);
std::vector<std::string> illuminant_names();

// Integral of source(lambda)*the tabulated observer over 380--780 nm.
// Piecewise-linear source tables are integrated exactly against the linearly
// interpolated observer, splitting at every knot from both functions.
Vec3 illuminant_xyz_integral(const Illuminant& illuminant);
double photopic_integral(const Illuminant& illuminant);
Vec3 source_white_xyz(const Illuminant& illuminant); // Y normalized to one.
} // namespace gemtrace
