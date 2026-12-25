# Dark-field illumination and source polarizers

## Dark-field environment

`--light dark-field` adds an annular light field on the far side of the stone,
centred on the camera's forward direction. The central cone is dark, while
oblique directions around it are bright. Refraction and reflection can therefore
send light from the ring toward the camera even when a direct background ray
sees no source.

This follows the geometric idea of transmitted dark-field illumination: a
central stop excludes direct light while an oblique hollow cone illuminates
the specimen. Nikon describes that arrangement in its
[dark-field illumination reference](https://www.microscopyu.com/techniques/stereomicroscopy/darkfield-illumination).
GemTrace uses an analytic environment, not a physical microscope condenser,
objective or finite light ring. It does not add diffraction, inclusions,
surface roughness or volume scattering; only supported geometry and optical
interactions can redirect the light.

### Default geometry

| Quantity | Value |
| --- | --- |
| Axis | Camera forward, pointing through the stone toward the background |
| Inner angular radius | 35° |
| Outer angular radius at source size 1 | 65° |
| Ring peak radiance | 8, in the existing relative environment units |
| Automatic source softness | 0.25 |
| Dark surround pedestal | 0 |
| Light surround pedestal | 0.002 |
| Automatic source spectrum | D65 |

The ring follows camera yaw and elevation. Its azimuthal symmetry means that
**Light rotation has no visible effect** on this preset.

**Source size** changes the outer edge while preserving the 35° central opening.
If `s` is the size multiplier, the outer tangent radius is

`tan(35°) + s × (tan(65°) − tan(35°))`.

The outer angular radius is the arctangent of that value. The accepted size
range 0.25–4 therefore changes ring width without filling the central hole.
Peak source radiance is fixed, so a larger ring increases total illumination.

**Edge softness** feathers inward at both radial edges. The profile is a
product of two cubic smoothsteps in direction cosine. Each edge uses
`softness / 2` of the cosine support width; softness 1 makes the two feathers
meet at the midpoint. The outer support and central opening remain fixed.

**Ambient fill** scales only the uniform pedestal, not the annular source.
Dark surround has exactly zero pedestal. Light surround has a small value of
0.002 at fill 1. Use Dark surround or fill 0 for a completely dark central
field. The Light option is a deliberate small amount of stray/background
illumination, not a separate photographic backdrop.

At sufficiently wide camera field of view, direct background directions can
reach the annulus. That is the actual environment entering the field, not a
masking error. The default 30° vertical field of view fits inside the dark hole
for a square image.

### Example

```bash
./build-hip/gemtrace render --backend hip --precision float --device auto \
  --material diamond --cut round --light dark-field --background dark \
  --light-size 1 --light-softness auto --light-fill 0 \
  --width 512 --height 512 --spp 1024 --max-depth 192 \
  --output renders/local/diamond-dark-field.png --linear
```

The preset is available to both CPU and HIP through the shared lighting data
and evaluator. Existing rigs retain their default directional values.

## Illumination polarizer

`--source-polarizer none` retains the existing unpolarized illumination.
`--source-polarizer ANGLE` passes it through an **ideal linear polarizer before
it interacts with the stone**. The existing `--analyzer ANGLE` remains the
camera-side filter.

For an unpolarized source, an ideal linear polarizer transmits half its power.
An aligned analyzer transmits the filtered light; an analyzer at relative angle
θ transmits a factor `cos²(θ)` for a single unchanged propagation direction.
These ideal limits and the distinction from finite real extinction ratios are
described by [Edmund Optics](https://www.edmundoptics.com/knowledge-center/application-notes/optics/introduction-to-polarization/).
GemTrace retains this 50% loss and does not brighten the source automatically.

Source polarization requires polarized transport. The CLI accepts finite angles
between −3600° and 3600° and records the requested setting; the optical axis is
periodic after 180°. Source filtering can also illuminate the existing
polarization diagnostics, which describe the light before any camera analyzer.

### Coordinate convention

The requested source angle chooses a global pass axis in the camera's right/up
plane:

`axis = camera_right × cos(angle) + camera_up × sin(angle)`.

For each actual environment ray, this axis is projected onto the plane
perpendicular to the **physical incoming light direction**. That direction is
the negative of the backward-traced environment ray. The resulting linear
Stokes vector is expressed in the same deterministic world frame used by the
interface Mueller matrices.

If `a` is the normalized projected axis, and `e1,e2` are the right-handed
transverse basis for physical propagation, the normalized filtered source is

```
I = 1/2
Q = (1/2) × ((a·e1)² − (a·e2)²)
U = (a·e1) × (a·e2)
V = 0
```

Spatial radiance and the illuminant spectrum multiply that vector. The path's
full Mueller response acts on it at every environment contribution, including
the directly evaluated first reflection. A source filter is not implemented
by reducing final RGB values or changing the camera analyzer alone.

The projection is undefined exactly along the global pass axis. At that pole,
the implementation projects the camera-out direction instead. The two global
axes are perpendicular, so this supplies a finite, camera-relative orientation.
The half-power linear state is retained. Float and double use a small
precision-dependent projection threshold of 64 machine epsilons. This is an
explicit convention for the analytic source field, not a prediction for a real
polarizing sheet viewed edge-on.

The source is an ideal polarized environment; it does not model a particular
polarizing film's wavelength response, oblique-incidence transmission or finite
extinction ratio. At oblique directions, projecting a fixed global axis is
different from keeping a fixed angle in every local transverse frame.

### Parallel and crossed comparisons

For a useful initial comparison, use source angle 0° and camera analyzer 0°,
then change the analyzer to 90°. Keep exposure fixed when comparing transmitted
power. A source angle of 0° aligns with the projected camera horizontal axis for
an unobstructed ray, so its crossed analyzer extinguishes that direct component.

```bash
./build-hip/gemtrace render --backend hip --precision float --device auto \
  --light soft-window --source-polarizer 0 --analyzer 90 --polarization on \
  --material diamond --cut round --spp 1024 --linear \
  --output renders/local/diamond-crossed.png
```

Reflected/refracted paths need not remain extinguished. Their propagation
directions and transverse frames change; s/p Fresnel effects and TIR phase
shifts can alter the received polarization. Crossed filters therefore do not
guarantee a completely black faceted gemstone, even for an isotropic material.
Birefringence is a separate material/transport capability, documented in its
own model description.

## Focused verification

The illumination-polarizer suite checks an independent electric-vector oracle,
exact half-power transmission, physical Stokes bounds, Malus' law, orthogonal
analyzer conservation, camera angle convention, three-dimensional rotation
covariance, projection poles, invalid inputs and float/double agreement.
The dark-field tests check angular support, a dark centre, camera following,
azimuthal symmetry, smooth edges, size and pedestal controls, source-spectrum
mapping, precision conversion and legacy regression values.

These direct tests validate the source/evaluator model. Full render and native
GPU validation have separate records in the release validation report.
