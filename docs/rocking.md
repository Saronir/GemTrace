# Rocking a stone

For the two selected designs use `--preset rock-oec-view` or `--preset rock-round-view`. Click **Measure cut** to reproduce the 42 panes, or change sampling to Quick for a lighter first look. The two **Load refined** buttons are also available in Measure.

Open a matched grid from the project directory.

```bash
python3 tools/viewer.py --port 0 --preset rock-oec
python3 tools/viewer.py --port 0 --preset rock-round
```

Each command starts its own viewer. **Optimize cut** starts the search. The two **Refine** buttons load smaller local searches centred on the recorded first-stage winners. You can also pass `rock-oec-local` or `rock-round-local`. These presets use the same screen, scoring rule and recheck procedure within each stage. **Inspect in Measure** copies a feasible design, increases a three-frame arc to seven frames and selects a quick measurement. Press **Measure cut**, choose a light and direction, then press **Play**. Use the four jump buttons to find the weakest return, strongest fire, largest flash and highest extinction.

## A short terminal run

```bash
./build/gemtrace analyze --cut old-european --material diamond \
  --table .465 --crown 41 --pavilion 40.5 --culet .02 --lower-half .4 \
  --frames 7 --axes 2 --tilt 8 --turn 0 --yaw 25 \
  --lights studio,soft-window,stripboxes --observer 15 --observer-opacity .75 \
  --background dark --width 48 --spp 32 --output renders/local/rock.json
```

A positive tilt looks from the selected yaw. A negative tilt looks from the opposite azimuth. Elevation is 90° minus absolute tilt, except that the centre uses 89.9° to keep a stable camera basis. The saved negative-tilt films are rotated 180° to keep their orientation continuous through face-up. `--axes 2` adds an arc at yaw + 90°. The two arcs each have a central pane. There is no transition between arcs. Measurements require an odd number of views from 3 to 25, a face-up camera and steps of at least 0.1°. A fixed view with multiple lights also works. Omit `--frames` for that case. The single-view measurement remains the default.

`--lights` accepts a comma-separated series of distinct built-in rigs. It overrides `--light`. Automatic illuminants follow each rig. Use `--illuminant d65` to fix the spectrum. Every pane uses the same seed and optical settings. The light rotation control `--turn` measures the older same-view scintillation signal. Zero skips its extra render and leaves that metric at zero. The passive directional probe is shared across lights at a given angle. It remains a scalar, unpolarized measurement. The observer half-angle is 0–60° and the opacity is 0–1. Within the central 90% of the cone, incident visible environment radiance is multiplied by one minus opacity. The outer 10% has a smooth edge. The cone follows the camera on CPU and HIP. It stacks with a light tent's own dark port. It does not alter the diffuse UV pump, the passive return probe or ASET bands.

### What counts as movement

Each camera ray through the centre of an interior pixel identifies the first visible physical facet. Triangles with the same facet ID share a signal. GemTrace averages linear XYZ within each visible facet, then compares successive frames with the same light and axis. A facet missing from either frame is excluded. If a pair has no shared facets, increase resolution or reduce the angular step.

For a shared facet let `w` be the smaller of its two interior pixel counts. Let `Y₀` and `Y₁` be its nonnegative mean luminances.

| Quantity | Calculation |
| --- | --- |
| Facet motion | `sum(w × abs(Y₁ − Y₀)) / sum(w × (Y₀ + Y₁))`. Zero represents no change. |
| Colour change | Mean distance between facet CIE u′v′ coordinates weighted by `w × min(Y₀, Y₁)`. |
| Flash area | Fraction of shared area with a change of at least 0.10 linear Y and at least a twofold ratio. |
| Change image | Gold for increased Y and blue for decreased Y, relative to the lower angle even during reverse playback. |

Zero signal gives zero motion or colour change. The first pane of a sequence has no transition and its change image is neutral. Motion aggregates are equal-weight means over valid transitions. Compare like angular steps, sampling rates, camera fields, lighting and materials. Large facets with moving internal patterns can have an unchanged mean. Small facets are more sensitive to noise. These are estimates of facet variation, with no model of eye motion, perception, speed or persistence.

### Reading output

Most optical metrics under `performance` are means across lights, frames and axes. `rocking.panes` lists the individual views in axis, frame, light order. Its array index matches `rock-pane-0.png` and `rock-pane-0-change.png`. `rocking` also records the lowest return, fire, motion and luminance, plus peak extinction and, where applicable, contrast loss. `window`, `view`, the interior pixel count, the standard PNGs, render statistics and illumination metadata refer to the first rig's centre. `tilt_sweep` retains the five additional probe views. `worst_window` covers every pane and the sweep. The viewer exports the pane data as CSV. Paths and depth stops in `performance` cover all spectral passes in the nominal study.

## Searching for a lively cut

```bash
./build/gemtrace optimize --cut old-european --objective robust \
  --table-span .01 --crown-span .75 --pavilion-span .25 \
  --frames 5 --axes 2 --lights studio,soft-window,stripboxes \
  --observer 15 --observer-opacity .75 --turn 0 --tilt 8 --risk .25 \
  --min-return .68 --max-window .04 --max-extinction .12 --limit-scope mean \
  --width 24 --spp 16 --confirm 3 --output renders/local/search.json
```

- `--objective motion` maximizes mean relative luminance changes. `robust` weights the normalized utilities for fire, motion, return and brightness at 60, 15, 15 and 10. Both need rocking frames. The thirteenth custom weight is motion. Ten and twelve weights remain valid.
- `--risk 0.25` blends 75% of each mean with 25% of its least favourable pane for return, fire, brightness and extinction. Motion uses the least active transition. This blend precedes the nonlinear [utility scaling](optimization.md). Risk is independent of hard limits. A zero value retains means.
- `--limit-scope mean` applies the return floor, extinction cap and maximum UV contrast loss to averages. `worst` enforces each in every pane. Windowing always takes the maximum. Mass and depth apply to the stone itself. Rechecks repeat the entire sequence at higher sampling and a new seed.
- The optimizer stores a central preview for each evaluated design. Its top-level `performance` and `cut_parameters` describe the starting geometry. Use `optimization.winner_id` to select the winning candidate and read its `confirmation` if present. A null winner means no eligible stone survived. The grid and check columns in CSV use separate prefixes.

The number of spectral passes grows with active search dimensions, lights, frames and axes. The viewer's Quick rocking search uses 20 × 20 at 16 spp. Small images can miss narrow windows and bias fire estimates. Recheck selected designs at larger sizes before comparing them.

## Manufacturing checks and cutter exports

Add `--tolerance-angle .2 --tolerance-ratio .005` to `analyze`. The first shifts the crown and pavilion by ±0.2° separately. The second shifts the table, girdle, culet and adjustable lower halves by ±0.5 percentage points separately. Both signs use the same seed and full ensemble. A zero value skips a group. The JSON lists invalid geometries and the independent work under `tolerance`. A transport failure still fails the job. This is local one-at-a-time sensitivity. It models neither joint errors nor polishing yield.

```bash
./build/gemtrace export --cut old-european --table .465 --crown 41 \
  --pavilion 40.5 --culet .02 --lower-half .4 --output renders/local/stone.svg
```

Measure also writes the diagram, facet-plane CSV and, for procedural designs, an OBJ beside the report. The SVG shows crown, pavilion, profile and a numbered facet schedule. CSV stores the actual model boundary vertices, outward unit normals, facet areas and plane offsets in millimetres. The girdle plane is XZ. Slope is measured from it. Azimuth increases from +X toward +Z. Index equals azimuth times 96/360 and can be fractional. Table and culet azimuth are undefined. Check transfer orientation, actual index wheel, meet points and polishing allowances with the cutter. Imported meshes retain their original OBJ and may use individual triangles as facets.

## Angular light maps and a real photograph

```bash
./build/gemtrace maps --cut old-european --elevation 89.9 --fov 5 \
  --width 512 --probe-grid 4 --output renders/local/scope.json
```

In **Maps**, choose Face-up, a field of view and **Render maps**. Select **ASET**. The simulated Angular Spectrum Evaluation Tool map follows the camera axis. The [GIA overview](https://www.gia.edu/FAQ/gia-faq-other-services-what-is-the-aset-map) describes the method. The [angular bands](https://www.whiteflash.com/diamond-education/aset-diamond-tool/) use elevation from the plane perpendicular to the view. Green spans 0° to below 45°, red 45° to below 75° and blue 75° through 90°. Rays from below the horizon contribute black. Surface reflection and all split exits are included. The linear band energy plus below-horizon and absorbed or residual energy sums to one. Blue represents a high-angle source sector independently of the head shadow slider.

Select a PNG, JPEG or WebP image in the browser. It stays local. Both colour outlines are centred and scaled to the same diameter. Adjust scale, offset and rotation manually, or choose **Find rotation** to maximize matched pixels at 96 × 96 in 2° steps. The comparison uses a 320 × 320 grid inside 95% of the fitted radius, suitable for round stones on black. It classifies by unique dominant sRGB channel. Peak below 20 counts as black. Non-black pixels with channel spread below 10 or a tied maximum are excluded. Agreement is the fraction of jointly classified pixels with the same label. Coverage reports the usable fraction. The colour-share reference is the sum of products of the two sets of class frequencies. Varying crop or rotation to maximize agreement can inflate it. A field match needs calibrated camera geometry, illumination, a registered photograph and the actual facet planes.

See [the measured comparison and limits](validation-v0.9.0.md) for the two cuts and a separate photographed stone.
