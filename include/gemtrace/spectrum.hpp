#pragma once

#include "gemtrace/math.hpp"

namespace gemtrace {
inline constexpr double wavelength_min_nm = 380.0;
inline constexpr double wavelength_max_nm = 780.0;

// Official CIE 1931 2-degree observer, 1 nm table with linear interpolation.
// Zero outside this renderer's declared visible wavelength interval.
Vec3 cie_xyz(double wavelength_nm);
double cie_y_integral(); // Exact integral of the interpolated y-bar table, in nm.
// Legacy Wyman, Sloan & Shirley (2013) approximation retained for comparisons.
Vec3 cie_xyz_analytic(double wavelength_nm);
Vec3 xyz_to_linear_srgb(Vec3 xyz); // D65 RGB primaries; no adaptation/clipping.
double linear_to_srgb(double value); // Standard sRGB encoding; no tone mapping.

// Planck spectral radiance relative to its value at 560 nm, not absolute units.
// This is a blackbody approximation, NOT the CIE D65 daylight spectrum.
double blackbody_relative(double wavelength_nm, double kelvin);

// Unit incident direction points toward interface, unit normal points against it.
// Both eta values must be finite and positive. Fresnel is unpolarized power.
double fresnel_dielectric(double cos_theta_i, double eta_i, double eta_t);
bool refract(Vec3 incident, Vec3 normal_facing_incident,
             double eta_i, double eta_t, Vec3& transmitted);
} // namespace gemtrace
