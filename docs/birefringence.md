# Experimental uniaxial transport

GemTrace v0.5 adds an explicitly selected **CPU-double, incoherent uniaxial
beauty renderer**. It traces separate ordinary and extraordinary geometric
paths, including extraordinary walk-off and reflected conversion between
crystal eigenmodes. It does not treat a crystal as an isotropic stone with a
randomly chosen index.

This is an experimental transport path. All pre-v0.22 presets preserve their
isotropic default. The CLI and viewer enable uniaxial transport for
`pink-sapphire` and `tourmaline` unless explicitly switched off.
GPU transport supports isotropic materials. Uniaxial mode rejects explicit
HIP, float precision or a specific GPU selection. Automatic backend selection reports that this mode is
using CPU double.

## Use it

```bash
./build/gemtrace render \
  --backend cpu --precision double --birefringence uniaxial \
  --material calcite --cut round \
  --optic-axis-yaw 45 --optic-axis-elevation 25 \
  --light dark-field --background dark --illuminant d65 \
  --width 256 --height 256 --spp 512 --max-depth 192 \
  --output renders/local/calcite-dark-field.png --linear
```

The optic axis is fixed in the stone's world frame. Yaw/elevation use the same
convention as the camera: `(cos(elev) sin(yaw), sin(elev), cos(elev) cos(yaw))`.
The default axis points along +Y. Rotating the camera changes the viewing
direction relative to the axis; changing the axis changes the crystal
orientation without changing the mesh.

Try calcite first because its principal indices differ substantially. Quartz
has a much smaller difference. Sapphire and ruby use a matched ordinary and
extraordinary coefficient set when crystal transport is enabled; their legacy
isotropic index remains unchanged when it is off. The material documentation
distinguishes published coefficient models from illustrative paired models.

`--source-polarizer 0 --analyzer 90` selects crossed source/camera linear
filters. The source filter loses half the initially unpolarized light; the
camera analyzer contributes its own transmission. Their directions are
projected for each ray. Their apparent effects can change as facets redirect
light, so crossed global settings do not imply that every gemstone pixel is
black.

The mode requires `--polarization on` and `--mode beauty`. Existing diagnostic
images are not currently defined for the mixture of separated crystal modes.
Custom single-index CSV materials cannot supply the necessary paired indices
and are rejected for uniaxial transport. `--dispersion-scale 0` freezes both
principal indices at their respective 550 nm values; it does not erase their
difference or disable birefringence.

## Interface physics

The implementation uses a real, symmetric, lossless relative permittivity
tensor:

`epsilon = no^2 I + (ne^2 - no^2) a a^T`,

where `a` is the unit optic axis. The dimensionless wavevector is `q = k/k0`.
Its ordinary surface is `q·q = no^2`; its extraordinary surface is

`(q·a)^2/no^2 + (q·q - (q·a)^2)/ne^2 = 1`.

At a boundary, tangential `q` is conserved. Intersecting these surfaces with
the conserved tangential wavevector gives the outgoing normal components.
The ordinary energy direction follows `q`. The extraordinary energy direction
is the normalized Poynting vector and can leave the incidence plane. Geometry
follows that energy direction, while the next boundary retains the actual
wavevector for phase matching.

The electric eigenvectors satisfy the vector Maxwell equation, and the
dimensionless magnetic field is `Z0 H = q × E`. A complex 4×4 linear solve
matches the two tangential electric and two tangential magnetic components.
Outgoing power is obtained from the normal component of `Re(E × conj(H))`.
Complex decaying modes remain in this boundary solve under total reflection;
they carry no traced outgoing normal power. Thus they can affect reflected
amplitude/phase without becoming fictitious propagating rays.

In an isotropic medium, two polarization components with the same wavevector
are combined coherently into one ray. Exactly axial crystal degeneracy is
handled in the same way. Distinct ordinary/extraordinary eigenmodes become
separate incoherent geometric branches. An internal reflection can preserve
the eigenmode or convert it to the other mode.

The numerical construction solves the boundary equations directly rather
than copying a large expanded Fresnel formula. Its physical framework is
consistent with Weidlich and Wilkie's treatment of ray rendering through
uniaxial materials: [Realistic Rendering of Birefringency in Uniaxial Crystals,
ACM TOG 27(1), 2008](https://www.cg.tuwien.ac.at/research/publications/2008/weidlich_2007_rrbuc/).
The implementation and validation described here are specific to GemTrace.

## Transport and polarization

The camera traces reciprocal polarized probes through those boundary
solutions. Without an analyzer, it samples either of two orthogonal camera
detection channels with equal probability and the corresponding sampling
weight. An analyzer instead selects one detection channel. At the environment,
the reverse electric field is contracted with the physical source coherency
matrix, including its Q/U polarization direction; using only source intensity
would discard the filter's effect on crystal coupling.

Each complete path begins and ends in air. Reciprocal normal-flux branch
weights therefore give the exterior-to-exterior transport response; the
intermediate phase-space density factors cancel across a complete path.
The first reflected branch is evaluated directly because the solid is convex.
Subsequent propagating branches are sampled in proportion to their computed
power, with explicit sampling compensation and Russian roulette. Every launched
wavelength path retains exactly one terminal outcome.

Bulk attenuation follows the Beer law over the distance travelled along
the energy ray. Existing profiles use a shared spectrum. The [two pleochroic
profiles](pleochroism.md) project the local electric field onto the axis and
use both principal absorption coefficients. `--pleochroism off` gives both
modes the perpendicular loss. Boundaries still use the real indices.

The JSON counters provide evidence of actual crystal execution:

| Counter | Definition |
| --- | --- |
| `crystal_ordinary_segments` | Actually traversed interior ordinary-mode segments |
| `crystal_extraordinary_segments` | Actually traversed interior extraordinary-mode segments |
| `crystal_mode_conversions` | Sampled internal reflections switching ordinary ↔ extraordinary |

An absorbed segment is included in its mode count. Exactly axial coherent
degenerate segments are not assigned arbitrarily to either mode. Entry/exit
transmission is not counted as a mode conversion. These fields remain zero in
the isotropic renderer.

## What this does not simulate

The renderer sums separated geometric channels incoherently. It does not track
relative optical phase between spatially separated ordinary/extraordinary rays
and later recombine them. **Thin-plate interference colours, waveplate
retardance between those modes and coherent fringe patterns are not provided
by this mode.** A small difference in indices is still treated as separated
incoherent channels except at exact degeneracy, so this is not a continuous
coherence model near that limit.

There is also no biaxial solver, quartz optical activity, stress-induced
birefringence, spatially varying crystal axis, scattering, inclusions or
complex absorbing-interface solve. This mode supports one homogeneous uniaxial convex
solid in air. An infinite uniform environment cannot reveal the lateral
double image of a plane-parallel plate on a finite printed target, because
GemTrace has no such receiving target; the core separately verifies the
ordinary/extraordinary lateral separation through a slab.

## Independent checks

`test_birefringence` covers:

- Isotropic Fresnel power and Snell direction at normal through grazing
  incidence, plus coherent total reflection with evanescent boundary fields.
- Analytical normal-incidence calcite walk-off and slab displacement, with
  parallel exterior rays after a parallel plate.
- Ordinary/extraordinary input extinction in decoupled configurations and exact
  optic-axis degeneracy.
- Random positive and negative crystals: Maxwell residuals, tangential phase
  matching, nonnegative flux, energy conservation, mode conversion and reciprocal
  transmission.
- A full uniaxial white furnace, both transported eigenmodes, reflected
  conversions, exact worker determinism, passive absorption and scale covariance.
- Index-matched Beer attenuation, source/analyzer normalization and crossed
  extinction, faceted calcite axis dependence and quartz/sapphire/ruby accounting.

The observed optimized furnace luminance is 0.999373. The 2 mm index-matched
absorbing slab gives transmission 0.449303 versus `exp(-0.8)=0.449329`.
Parallel source/camera filters give 0.5 of the unfiltered result and crossed
filters give approximately 2.84e-33 in the central matched fixture.
Random-boundary maximum observed energy error is 5.25e-13 and modal reciprocity
error is 1.95e-15. These are fixture observations, not bounds for every possible
material, incidence angle, geometry or compiler.
