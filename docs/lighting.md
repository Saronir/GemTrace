# Studio lighting in GemTrace

The original v0.4 rigs and controls remain unchanged. Version 0.5 adds a
camera-opposite annular **dark-field** environment and an ideal source
polarizer, described in [darkfield-polarizers.md](darkfield-polarizers.md).
Those features use the same CPU/HIP implementation. The studio examples below
retain their original isotropic/default-filter assumptions.

The three new environments control illumination seen through and reflected by
the gemstone. They retain wavelength-dependent index, absorption and
polarization. The CPU and HIP renderers use the same source construction and
directional radiance evaluator. These are analytic designs, not measured
studio HDRIs or calibrated reproductions of a particular photographic setup.

## Choose a starting point

| Viewer / CLI | Intended appearance | Construction |
| --- | --- | --- |
| Soft window / `soft-window` | Broad, gentler highlights with enough contrast to read facets | A broad key, weaker strip and rim sources, ambient fill |
| Light tent / `light-tent` | Low-contrast catalogue illumination; can look deliberately flat | Broad ambient field, three weak broad panels, a camera-facing dark opening |
| Stripboxes / `stripboxes` | Defined elongated highlights and stronger facet contrast | Two long narrow panels with a quieter ambient field |
| Classic studio / `studio` | Original bright, sharply bounded highlights | The unchanged four-panel v0.3.1 arrangement |

All three new rigs use D65 when the illumination spectrum is Auto. The viewer
starts with Soft window, Auto spectrum, Light surround and neutral controls.
The CLI retains `studio` / dark-surround defaults, so old commands and the GPU
benchmark still request the same scene.

### Suggested experiments

These are artistic starting points, not calibrated exposure recommendations:

| Goal | Rig | Source size | Ambient fill | Edge softness | Rotation |
| --- | --- | ---: | ---: | --- | --- |
| Balanced studio diamond | `soft-window` | 1.3 | 1.2 | Auto | 20° |
| Quieter catalogue appearance | `light-tent` | 1.0 | 1.0 | Auto | 0° |
| Stronger shape and graphic highlights | `stripboxes` | 1.0 | 0.6 | Auto | 25° |
| Gentler version of an old studio render | `studio` | 1.3 | 1.4 | 0.5 | Try 15–45° |

Use D65 and Light surround for neutral comparisons, leave dispersion and
polarization on, and change one control at a time. Camera elevation around
25–40° exposes the crown and pavilion; a face-up view shows a different set of
virtual facets. Rotation moves highlights without moving the stone or camera.
D50 or a chosen blackbody provides a warmer spectrum independently of the rig.

Increase sample count before interpreting small coloured speckles. Try a
64-spp preview, a 256-spp preview for inspecting detail, and 1024–2048 spp for
a final render. More samples reduce Monte Carlo noise; stable coloured
features from dispersion can remain. `spp` counts wavelength paths: groups of
up to eight wavelengths share camera and branch randomness, so this is not
the number of independent camera samples.

## Controls and reproducibility

| CLI control | Accepted values | Default | Meaning |
| --- | --- | --- | --- |
| `--light-size` | 0.25–4 | 1 | Multiplies tangent-plane source half widths/heights |
| `--light-fill` | 0–4 | 1 | Multiplies ambient/base illumination, including daylight sky |
| `--light-rotation` | −3600–3600° | 0 | Rotates full source frames about world +Y, modulo 360° |
| `--light-softness` | `auto` or 0–1 | `auto` | Fraction of each source half extent used for inward edge feathering |

Positive rotation moves +Z toward +X. Size 2 doubles tangent-plane extent,
not angular width: a panel half angle is `atan(size × half_extent)`.

Auto softness resolves to 0.45 for Soft window, 0.55 for Light tent, 0.30 for
Stripboxes and 0 for legacy presets. Softness 0 has a hard edge; softness 1
feathers across the whole half extent. Feathering never enlarges the outer
support. Peak source radiance stays fixed.

Ambient fill does not multiply panel or daylight-disc peaks. Lower fill creates
darker directions between sources. It also changes the visible background,
because the surround belongs to the light field. Uniform radiance is exactly
`light_fill` in every direction, hence exactly 1 by default; size, rotation and
softness do not affect it.

Larger sources cover more solid angle. Increasing softness reduces integrated
light at fixed peak. There is no automatic power or exposure compensation.
Exposure is a separate display control; keep it fixed for raw comparisons.

Sidecars record `render.light_rotation_deg`, `light_size`, `light_fill` and
`light_softness`. Softness is the requested number or the literal `"auto"`;
the recorded version determines its preset mapping. Source spectrum, camera,
material, seed, actual backend/precision and path counters retain their fields.

## Directional model

Unpolarized environment radiance at infinity has a nonnegative spatial weight
times the existing normalized illuminant spectrum:

`L(direction, wavelength) = environment(direction) × source(wavelength)`.

All sources use the same selected spectrum. There are no independently
coloured lamps. Optical paths and RNG streams do not depend on the rig;
lighting is evaluated when a branch reaches the environment.

### Rectangular sources

A panel has a unit axis and orthogonal right/up directions. With
`p = dot(direction, axis)`, it contributes only for `p > 0` and

```
abs(dot(direction, right)) < half_width  × p
abs(dot(direction, up))    < half_height × p
```

Hard panels have unit coverage inside that support. Feathered panels multiply
two factors: `smoothstep((1 − abs(x)/bound_x)/softness)` and the corresponding
y factor, where `smoothstep(t) = clamp(t,0,1)^2 × (3 − 2×clamp(t,0,1))`.
This analytic profile does not model diffusion cloth, lamp distance or
inverse-square falloff.

### Preset parameters

Directions below are normalized on the host. Half extents are tangent-plane
values before the size multiplier. Radiance is relative, not measured cd/m².

| Rig / source | Axis (X,Y,Z) | Half width | Half height | Peak radiance |
| --- | --- | ---: | ---: | ---: |
| Soft window key | (−0.55,0.85,0.35) | 0.75 | 0.48 | 3.8 |
| Soft window strip | (0.8,0.45,−0.25) | 0.14 | 0.68 | 1.8 |
| Soft window rim | (−0.3,0.25,−0.9) | 0.36 | 0.14 | 1.2 |
| Tent panel 1 | (−0.6,0.8,0.3) | 0.95 | 0.70 | 0.75 |
| Tent panel 2 | (0.75,0.55,−0.35) | 0.80 | 0.90 | 0.50 |
| Tent panel 3 | (−0.25,0.4,−0.9) | 0.75 | 0.55 | 0.35 |
| Stripbox 1 | (−0.65,0.65,0.4) | 0.055 | 0.70 | 8.0 |
| Stripbox 2 | (0.75,0.4,−0.3) | 0.045 | 0.80 | 7.0 |

New rigs blend lower and upper ambient fields smoothly. Soft window has upper
base `0.30 + 0.22×max(y,0)` and lower Light/Dark values 0.65/0.08. Light tent
has upper `1.15 + 0.25×max(y,0)` and lower 0.85/0.55. Stripboxes has upper
`0.14 + 0.16×max(y,0)` and lower 0.65/0.035. The smoothstep horizon transition
spans y=−0.2 to +0.2, or −0.25 to +0.25 for the tent, on unit directions.

The tent attenuates the environment in a camera-centred cone. Its **outer
angular radius is 12°**, fully attenuated inner radius is 7°, and central
transmission is 0.12. A smooth transition in direction cosine joins them.
This approximates the tent opening and camera visible through it. It follows
camera yaw/elevation independently of source rotation, size and softness.
No camera object is traced.

Legacy rigs preserve their original ambient horizon step, source ordering and
default arithmetic. PNG/PFM outputs remain byte-identical in the recorded CPU
regressions. The new controls also work on studio, warm, office and daylight;
daylight applies size/softness to its circular source.

## Fire, brightness and the uploaded examples

A polished facet can reflect a bright panel over much of its visible area.
Making that panel broader, less intense and feathered changes the reflection.
Rotation can move a bright region off a prominent facet. Exposure alone cannot
reshape the source.

Dispersion sends wavelengths toward different environment directions. Crossing
a strong illumination edge can make their contributions unequal and produce a
coloured flash. Broad illumination can combine more wavelengths, and gradual
boundaries can give less saturated transitions. GIA discusses this dependence
in its articles on [virtual facets and light boundaries](https://www.gia.edu/gia-news-research/virtual-facet-patterns-and-diamond-design)
and [cut evaluation under different lighting](https://www.gia.edu/gems-gemology/fall-2004-grading-cut-quality-brilliant-diamond-moses).
These presets are design choices, not parameters taken from those studies.

The uploaded examples show broad cream-coloured reflections and fine diamond
colour structure but do not supply complete settings. Release comparisons use
a documented neutral D65 setup at a similar low camera elevation. They compare
rigs, rather than reconstructing the uploads. They keep dispersion enabled and
use actual, unedited renderer outputs.

## Reproduce the comparison

CPU:

```bash
python3 tools/render_lighting_examples.py --size 256 --spp 1024 --threads 4
```

RX 9070, after rebuilding and passing `make gpu-check`:

```bash
python3 tools/render_lighting_examples.py \
  --binary build-hip/gemtrace --backend hip --precision float --device auto \
  --size 512 --spp 1024
```

The script renders diamond and ruby with the original studio and all three new
rigs. Fixed settings: yaw/elevation 25°/25°, round cut width 6.5 mm, D65, Light
surround, exposure 0, seed 42, max depth 192, dispersion scale 1 and polarization
on. Material/rig lists and camera angles have CLI overrides.

Each new output directory contains untouched PNG, linear PFM, JSON and logs,
a machine-readable report and a self-contained HTML gallery. The script
requires a new or empty directory, checks actual requested backend/precision,
finite linear output and exact path accounting, and stops on any medium error.
Depth-cap counts remain recorded. Timing captions are provenance, not a speed
benchmark.

## Current limits

The scene is still one convex, polished, homogeneous solid. There is no
receiving floor, contact shadow, separate backdrop, finite-distance light,
individual source editor, HDRI, metal setting or camera mesh. Sapphire/ruby
retain isotropic ordinary-index transport and illustrative absorption. These
are scene/material limits, not properties corrected by lighting presets.

See [validation.md](validation.md) for regression checks, evaluator tests,
transport comparisons and the distinction between host and actual GPU results.
