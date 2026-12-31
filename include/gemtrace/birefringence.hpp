#pragma once

#include "gemtrace/math.hpp"
#include <array>
#include <complex>

namespace gemtrace::crystal {

using Complex = std::complex<double>;
using Field = std::array<Complex,3>;
enum class Mode { Isotropic, Ordinary, Extraordinary, Degenerate };

// Relative permittivity is no^2 I + (ne^2-no^2) axis axis^T.
// Only lossless real interface indices are supported. Bulk attenuation belongs
// to the transport layer and is separate from this interface problem.
struct Medium {
    double ordinary=1, extraordinary=1;
    Vec3 axis{0,1,0};
};

struct Wave {
    // Dimensionless wavevector k/k0; phase matching uses this vector.
    Vec3 wavevector;
    // Unit Poynting/energy direction; geometry follows this vector.
    Vec3 direction;
    // E and Z0 H phasors with exp(i k.r - i omega t). |E| is normalized to 1.
    Field electric{}, magnetic{};
    Mode mode=Mode::Isotropic;
};
struct Branch {
    Wave wave;
    double power=0;  // outgoing normal Poynting flux / incoming normal flux
    bool transmission=false;
};
struct BoundaryResult {
    std::array<Branch,4> branches{};
    int count=0, evanescent_modes=0;
    double power_sum=0, transmitted_power=0, max_boundary_residual=0;
};

// Intensity loss along the current energy segment. Axis and Wave follow the
// same normalization contract as scatter_boundary. Evaluated after each split.
double segment_absorption(const Wave&,Vec3 axis,double perpendicular,double parallel);
Field field(Vec3 vector);
Complex dot(const Field&,const Field&); // bilinear, not Hermitian
Complex dot(const Field&,Vec3);
Field cross(const Field&,const Field&);
Field conjugate(const Field&);
double norm2(const Field&);
Vec3 poynting(const Field& electric,const Field& magnetic);
Vec3 dielectric_displacement(const Medium&,Vec3 electric);
double dispersion_residual(const Medium&,const Wave&);

Wave isotropic_wave(Vec3 direction,Field electric,double index=1);
Wave eigenwave(const Medium&,Vec3 wave_normal,Mode);
Wave reversed(const Wave&);

// The unit normal points from the incident medium into the transmitted one.
// A 4x4 complex solve enforces both tangential E and tangential H continuity.
// Evanescent modes participate in that solve but carry no traced normal power.
// Isotropic polarization components sharing one wavevector remain coherent;
// distinct crystal eigenmodes become separate incoherent geometric branches.
BoundaryResult scatter_boundary(const Wave&,Vec3 normal_into_transmitted,
                                const Medium& incident,const Medium& transmitted);

} // namespace gemtrace::crystal
