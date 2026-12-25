#pragma once

#include "gemtrace/math.hpp"
#include <array>
#include <complex>

namespace gemtrace {

// The reference frame (e1,e2,k) is right-handed, e2 = cross(k,e1), and k is
// the PHYSICAL light-propagation direction (opposite a camera-traced ray).
// I=<|E1|^2+|E2|^2>, Q=<|E1|^2-|E2|^2>, U=2 Re<E1 conj(E2)>,
// V=2 Im<E1 conj(E2)>, with the exp(-i omega t) phasor convention.
struct Stokes {
    double i=0, q=0, u=0, v=0;
    double& operator[](int index) { return index==0 ? i : (index==1 ? q : (index==2 ? u : v)); }
    double operator[](int index) const { return index==0 ? i : (index==1 ? q : (index==2 ? u : v)); }
    Stokes& operator+=(const Stokes& other);
    Stokes& operator*=(double value);
};
Stokes operator+(Stokes a,const Stokes& b);
Stokes operator-(Stokes a,const Stokes& b);
Stokes operator*(Stokes value,double scale);
Stokes operator*(double scale,Stokes value);
Stokes operator/(Stokes value,double scale);
bool finite(const Stokes& value);

struct Mueller {
    std::array<double,16> m{};
    static Mueller identity();
    double& operator()(int row,int column) { return m[static_cast<std::size_t>(4*row+column)]; }
    double operator()(int row,int column) const { return m[static_cast<std::size_t>(4*row+column)]; }
};
Mueller operator+(const Mueller& a,const Mueller& b);
Mueller operator*(const Mueller& a,const Mueller& b);
Stokes operator*(const Mueller& matrix,const Stokes& vector);
Mueller operator*(Mueller matrix,double scale);
Mueller operator*(double scale,Mueller matrix);
Mueller operator/(Mueller matrix,double scale);
bool finite(const Mueller& value);
Stokes unpolarized_column(const Mueller& matrix); // matrix * [1,0,0,0]^T

// Any finite nonzero propagation direction is accepted; it is normalized.
Vec3 stokes_basis(Vec3 physical_direction);
// Re-express a Stokes vector from one transverse first axis to another.
Mueller frame_rotation(Vec3 physical_direction,Vec3 from_axis,Vec3 to_axis);
Mueller stokes_rotation(double angle_radians);

struct DielectricAmplitudes {
    std::complex<double> rs{}, rp{};
    // Flux-normalized amplitudes, sqrt(T_s) and sqrt(T_p), not raw E-field t.
    double ts=1, tp=1;
    bool total_internal_reflection=false;
};
DielectricAmplitudes dielectric_amplitudes(double cos_incident,double eta_i,double eta_t);
// Jones-diagonal conversion in consistent right-handed local transverse bases.
Mueller mueller_from_amplitudes(std::complex<double> first,std::complex<double> second);
Mueller reflection_mueller(double cos_incident,double eta_i,double eta_t);
Mueller transmission_mueller(double cos_incident,double eta_i,double eta_t);

// Camera-path convention: the physical input travels along -backward_outgoing,
// and physical output along -backward_incident. The returned matrix maps their
// deterministic world stokes_basis() frames. The two directions must be the
// corresponding specular reflection/refraction pair. This contains power
// Fresnel coefficients ONLY: the integrator applies its backward eta_i^2 / eta_t^2
// radiance factor separately for transmission, and sampling-PDF division.
Mueller interface_mueller(Vec3 backward_incident,Vec3 backward_outgoing,
                         Vec3 normal_facing_backward_incident,
                         double eta_i_backward,double eta_t_backward,bool reflection);

Mueller linear_polarizer(double angle_deg);
double analyzer_intensity(const Stokes& light,double angle_deg);
double degree_of_linear_polarization(const Stokes& light);
double degree_of_circular_polarization(const Stokes& light); // signed V/I
bool physical_stokes(const Stokes& light,double tolerance=1e-10);

} // namespace gemtrace
