# Polarized spectral transport

Since v0.2, GemTrace transports a full Stokes vector at each sampled wavelength through
smooth, isotropic dielectric interfaces. It includes polarization-selective
Fresnel reflection and transmission, reference-frame changes, and the relative
phase shifts of total internal reflection. The implementation is in
`include/gemtrace/polarization.hpp` and `src/polarization.cpp`.

This document describes the default isotropic intensity transport model.
Independent light paths are added incoherently. Enabling polarization alone
does not enable crystal birefringence. The separate v0.5 CPU uniaxial mode,
documented in [birefringence.md](birefringence.md), adds ordinary/extraordinary
geometric paths. Neither mode simulates intermode bulk waveplate retardance,
dichroism, thin-film interference or diffraction. Spectral Beer absorption is
scalar. In the optional [diamond fluorescence model](fluorescence.md), the UV
lamp operates independently of the visible source polarizer. Volume emission
starts unpolarized. The interfaces and analyzer act on its Stokes vector.

## The convention is part of the API

Every Stokes vector is expressed in a right-handed transverse frame
`(e1,e2,k)`, where `k` points in the **physical direction of light propagation**
and `e2 = cross(k,e1)`. For camera-traced rays, physical propagation is opposite
the ray direction. With an electric-field phasor using `exp(-i omega t)`, the
components are defined by

\[
I=\langle |E_1|^2+|E_2|^2\rangle,\quad
Q=\langle |E_1|^2-|E_2|^2\rangle,\quad
U=2\operatorname{Re}\langle E_1 E_2^*\rangle,\quad
V=2\operatorname{Im}\langle E_1 E_2^*\rangle.
\]

The sign of `V` should be interpreted through this equation. Labels such as
“right circular” depend on the viewing and phasor convention used by an external
application. A physical input satisfies `I >= sqrt(Q*Q + U*U + V*V)`.

`stokes_basis(k)` returns the normalized projection of world X onto the
transverse plane, switching to world Y when `abs(normalize(k).x) >= 0.9`.
The first axis is identical for `k` and `-k`; the second axis changes sign.
This basis is deterministic and has a deliberate chart boundary. Correct
reference rotations remove any dependence of measured intensity on that
arbitrary boundary.

`frame_rotation(k,from,to)` re-expresses existing light in a new transverse
first axis. Its positive angle runs from `from` toward `to` around `k`:

\[
\begin{bmatrix}Q'\\U'\end{bmatrix}
=\begin{bmatrix}\cos 2\theta&\sin 2\theta\\
-\sin 2\theta&\cos 2\theta\end{bmatrix}
\begin{bmatrix}Q\\U\end{bmatrix}.
\]

This operation rotates the coordinates, rather than physically rotating the
light. A camera analyzer uses a sensor-aligned frame: rotate the accumulated
camera-side Stokes vector from `stokes_basis(-camera_ray.direction)` to the
camera's projected horizontal axis before interpreting its angle. Equivalently,
initialize the camera throughput matrix with that frame rotation.

## Interface amplitudes and power

The local first axis is `s`, perpendicular to the incidence plane. Its second
axis is `p = cross(k,s)` on each side of the interaction. With real positive
indices `n_i,n_t` and incident cosine `c_i`, the amplitudes are

\[
r_s=\frac{n_i c_i-n_t c_t}{n_i c_i+n_t c_t},\qquad
r_p=\frac{n_t c_i-n_i c_t}{n_t c_i+n_i c_t},\qquad
c_t=\sqrt{1-(n_i/n_t)^2(1-c_i^2)}.
\]

When the square-root argument is negative, the implementation takes the root
with positive imaginary part. This represents the decaying evanescent field
under the chosen phasor convention. It preserves the relative complex phase
of `r_s` and `r_p`, so TIR can convert an existing linear polarization into an
elliptical one. TIR by itself does not polarize an unpolarized input.

The local reflection matrix follows directly from the diagonal Jones map.
For amplitudes `a,b`, define `A=(|a|^2+|b|^2)/2`,
`B=(|a|^2-|b|^2)/2`, and `C=a*conj(b)`:

\[
M(a,b)=\begin{bmatrix}
A&B&0&0\\B&A&0&0\\
0&0&\operatorname{Re}C&-\operatorname{Im}C\\
0&0&\operatorname{Im}C&\operatorname{Re}C
\end{bmatrix}.
\]

Transmission uses **flux-normalized** amplitudes
`t_s=sqrt(1-|r_s|^2)` and `t_p=sqrt(1-|r_p|^2)`. These are not raw electric-field
transmission amplitudes. They include the power-flux normalization that a raw
field coefficient would require. At TIR they are both zero. Thus, for every
valid incident Stokes state, reflected intensity plus transmitted intensity
equals incident intensity. The complete reflected and transmitted Stokes
vectors live in different propagation frames and must not be added as if those
frames were the same.

Normal reflection has `r_p=-r_s` in these right-handed local frames; its Mueller
matrix is `R * diag(1,1,-1,-1)`. This already accounts for the changed transverse
handedness of a mirrored ray. **Do not append another mirror-reversal matrix.**

## Camera-backward integration

The public interface is

```cpp
Mueller interface_mueller(Vec3 backward_incident, Vec3 backward_outgoing,
                         Vec3 normal_facing_backward_incident,
                         double eta_i_backward, double eta_t_backward,
                         bool reflection);
```

Supply the corresponding specular incident/outgoing ray pair, with the normal
facing the backward incident ray. The matrix maps physical input traveling along
`-backward_outgoing` to physical output traveling along `-backward_incident`,
using `stokes_basis()` for both external frames. Internally it rotates into the
local incidence-plane frame, applies the Fresnel map, and rotates out.

Physical transmission reverses the backward-ray geometry, so its incident index
is `eta_t_backward`, its transmitted index is `eta_i_backward`, and its facing
normal is reversed. Flux-normalized `t_s,t_p` are reciprocal. The implementation
therefore evaluates their equal values from the backward incident angle. This
avoids accidentally classifying a valid reverse ray as TIR because of rounding
near grazing incidence. The independent electric-field reference in the test
suite evaluates the actual reversed physical angle and swapped indices.

Initialize the matrix throughput to the identity, or to the camera-frame
rotation described above. When walking away from the camera, right-multiply:

```cpp
B = B * interface_matrix / sampled_branch_probability;
```

For an unpolarized environment with spectral radiance `L`, its contribution is
`beta * L * unpolarized_column(B)`. The matrix stores Fresnel **power** only.
The scalar `beta` separately contains Beer attenuation, roulette survival
weights, and the camera-backward transmission radiance factor
`(eta_i_backward / eta_t_backward)^2`. Applying this factor both in `B` and in
`beta` would be an error.

With the v0.5 illumination polarizer enabled, the endpoint contribution becomes
`beta * L * (B * source_stokes(direction))`. The source Stokes vector includes
the actual half-power loss and its transverse Q/U orientation. The same
operation is applied to deterministic first-surface reflection. The disabled
filter preserves the unpolarized-column expression exactly; see
[darkfield-polarizers.md](darkfield-polarizers.md).

Scalar unpolarized `F` and `1-F` remain valid branch sampling probabilities even
after the light is polarized; division by the selected probability is essential.
The probabilities need not equal the current polarized intensity fractions to
give the correct expectation. A path whose first interface is split explicitly
adds `B*M_R` for its reflection and continues with `B*M_T` for transmission,
without dividing either deterministic branch by `F` or `1-F`. Later sampled
branches use those divisions normally.

## Analyzer and diagnostic outputs

An ideal linear analyzer at angle `theta` returns

\[
I_\theta=\tfrac12[I+Q\cos(2\theta)+U\sin(2\theta)].
\]

`analyzer_intensity()` and `linear_polarizer()` take **degrees**;
`stokes_rotation()` takes **radians**. Linear polarization degree is
`hypot(Q,U)/I`; circular polarization degree is the signed quantity `V/I`.
The helpers return zero for a dark state and do not clamp an invalid state into
the physical range. Averaging should accumulate Stokes components first and
form these ratios afterward. Averaging per-sample ratios would answer a
different question.

## Validation

`tests/test_polarization.cpp` checks angular sweeps in both index directions,
polarization-dependent flux conservation, scalar Fresnel agreement, reciprocal
transmission, Brewster extinction, Malus' law, orthogonal analyzer sums, and
preservation of the physical Stokes cone. It checks absolute signs with known
quarter-wave and normal-reflection cases. Randomly oriented interfaces are
compared against an independent complex electric-vector calculation; rigid
rotation of the whole scene must preserve the measured result after reference
frame conversion. A noncommuting polarizer/retarder pair checks the camera
matrix multiplication order.

The TIR test includes the two-reflection Fresnel-rhomb example with refractive
index `1.49661` and incidence `51.782 degrees` from the
[Mitsuba polarization documentation](https://mitsuba.readthedocs.io/en/stable/src/key_topics/polarization.html#dielectric-internal-reflection-and-transmission).
It converts a diagonal linear input into a circular output, within the precision
of the published rounded parameters.

## References

- [Mitsuba 3, Polarization](https://mitsuba.readthedocs.io/en/stable/src/key_topics/polarization.html):
  reference-frame handling, Stokes/Mueller conventions, and a renderer-oriented
  discussion of TIR and matrix path throughput. GemTrace's implementation and
  field-space test are written independently; its explicit convention above is
  the authority when comparing signs with another renderer.
- R. M. A. Azzam, [Phase shifts that accompany total internal reflection at a
  dielectric–dielectric interface](https://opg.optica.org/josaa/abstract.cfm?uri=josaa-21-8-1559),
  *Journal of the Optical Society of America A* **21**, 1559–1563 (2004),
  DOI: `10.1364/JOSAA.21.001559`: differential phase shifts at a lossless
  dielectric interface and their use as retardance.
- [Physically Based Rendering, 4th edition, Dielectric BSDF](https://pbr-book.org/4ed/Reflection_Models/Dielectric_BSDF):
  scalar dielectric branching and the separate radiance conversion under
  transmission. Polarization adds a matrix numerator to that sampling pattern.
