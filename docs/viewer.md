# Interactive local viewer — v0.9.0

Start with [rocking studies](rocking.md) to play a cut through changing viewing angles. `--preset rock-oec` and `--preset rock-round` load matched five-axis searches. The `-local` variants load the two smaller refinement grids. Use **Inspect in Measure** to view the chosen cut with a finer angular step. Open **Manufacturing sensitivity** for signed deviations. In **Maps**, select **ASET** to compare a local photograph with the simulated map.

The optional viewer is a small Python standard-library server and a browser interface. Every image comes from the compiled C++ renderer. It does not require a JavaScript package manager, graphics library, Python package, or internet connection.

From the project directory, after building the renderer:

```bash
cd ~/projects/dev/GemTrace
python3 tools/viewer.py --binary build/gemtrace
```

The release installer uses this development directory by default. See
[installation.md](installation.md) for installation and backup behaviour.

On Windows, `python tools/viewer.py` uses the same interface. The launcher prefers
`build-hip/gemtrace` when present, then looks for `build/gemtrace`,
`build/gemtrace.exe`, and `build/Release/gemtrace.exe`. To select a build explicitly:

```bash
python3 tools/viewer.py --binary build/gemtrace --port 8765
```

The launcher prints a local address and opens it in the default browser. Add `--no-browser` to open the address yourself. `--port 0` selects an available port. Press **Ctrl+C** in the terminal to close the server and stop any render in progress.

After updating to v0.9.0, stop the old viewer with **Ctrl+C**, rebuild the
executable you intend to use, and start the viewer again. Refreshing the browser
does not reload the Python server's defaults or rebuild the renderer. If a HIP
build already exists, the automatic launcher prefers it, so rebuild that
executable too or explicitly choose the CPU executable above. For the existing
AMD setup, use the rebuild and native validation sequence in
[installation.md](installation.md), then launch:

```bash
./build-hip/gemtrace --version
python3 tools/viewer.py --binary build-hip/gemtrace
```

The executable and viewer header should both identify **0.5.0**.

`Ctrl+Z` suspends the server while leaving its port occupied. In the same shell,
use `jobs -l`, then `fg %N` for the stopped viewer's job number and press
`Ctrl+C` to exit it. An alternate `--port` starts another viewer but does not
stop the suspended one.

## Terminal presets

From your GemTrace checkout, start one of these commands. Port zero selects a free local port. The viewer prefers the HIP executable if present. To use the CPU build explicitly, add `--binary build/gemtrace`.

```bash
python3 tools/viewer.py --port 0 --preset pride-side
python3 tools/viewer.py --port 0 --preset pride
python3 tools/viewer.py --port 0 --preset glow
python3 tools/viewer.py --port 0 --preset lift
python3 tools/viewer.py --port 0 --preset eclipse --compare
```

**Pride-side** and **pride** open Maps with a 512 × 512 preview, four rays per pixel and a 12% open culet. The first is a 0° profile. The second uses 33° yaw and −22° elevation. **Glow** and **lift** prepare a quick search under mixed N3 lighting, a 65% return floor and a ten-point contrast-loss limit. Click **Optimize cut** when ready.

The six earlier glow experiments are built in. Use `--preset eclipse`, `sparks`, `blacklight`, `honey`, `steps` or `halo`. Add `--compare` to open **Measure** at that camera with UV-off, combined and emission-only views. The old standalone launcher checks for v0.7.0, so use the new viewer commands on this release.

## Maps

Choose the stone and view in the sidebar or select an Old European preset. Set resolution and rays per pixel independently. **Render maps** traces four layers together. Select **Trans pride**, **ASET**, **Light return** or **Direct window** and save a PNG for each layer you want. **Save JSON** records geometry, camera, sample counts and passive optics. **Stop** retains the previous successful result. More rays refine small edges and internal reflections. The [map guide](performance.md#single-view-maps) explains the CPU model and CLI flags.

## Measure and Optimize

Use **Render** for interactive previews and final output. Switching to **Measure** or **Optimize** exposes a separate sampling selector. Both studies use beauty transport for their spectral passes. Their directional reference uses unpolarized CPU rays at one wavelength.

- **Probe rays per pixel** in Measure sets the directional grid independently of spectral sampling. Choose 4, 16 or 64 rays per pixel.
- **Measure cut** generates a spectral view, return and direct-window maps, linear-light metrics and five views for checking tilt sensitivity. Click a map to download it. See [metric definitions](performance.md).
- **Optimize cut** searches around the current geometry and presents an initial ranking and optional recheck. Select a candidate and switch between spectral, window and directional maps. **Apply & render** transfers the three geometry values to Render. **Undo cut** restores the baseline. See the [optimizer guide](optimization.md).
- Both tabs support **Stop** and **Save JSON**. Optimize also has **Save CSV**. Changing controls flags results from previous settings. The viewer keeps only the most recent successful report of each kind in its temporary directory. Save results before closing the viewer or running another study of the same kind.

### Fluorescence-aware optimization

Choose **Maximum glow** to maximize the UV contribution to mean Y or **Shadow lift** to raise the tenth percentile. Set the passive return minimum and allowable loss of contrast in percentage points. Choose **Use mixed N3 light** if there is no active emission. Preview the isolated emission and UV-off reference by changing **Compare**. The [optimizer guide](optimization.md#fluorescence-objectives) covers the paired metric definitions and custom weights.

### Old European experiment

In **Shape & view**, set **Culet / width** and **Lower half ratio**. A ratio of 0.50 means half the projected distance from girdle to centre. The lower half field and span are disabled on step cuts and trillion. **More controls** includes the sample seed.

In **Optimize**, click **Load OEC fire experiment** or start with `python3 tools/viewer.py --port 0 --preset oec-fire`. The 243-cut grid uses 75% minimum return, 2% maximum extinction and a 1% direct window cap across the selected view and the tilt sweep. Click **Optimize cut**. Inspect excluded cuts for the first failed limit. Use **Apply & render** and **Undo cut** to compare pavilion shapes. Changing the limits marks the study stale.

**Load finer OEC grid** (`--preset oec-refine`) focuses the search near a steeper pavilion. **Inspect OEC finalist** (`--preset oec-finalist`) opens the refined winner in **Measure**. **Inspect 6% culet** (`--preset oec-open`) loads a brighter open-culet design from the first grid. Click **Measure cut** for a fresh 256 px, 512 spp run with 16 directional subrays per pixel. Presets keep your compute selection. See the [grids and controls](optimization.md#old-european-fire-experiment).

### Maximum fire with a return constraint

In **Optimize**, choose **Maximum fire** and set **Min. light return · %**. For example, enter `65` to require at least 65% internal return in the selected camera view. The limit excludes first surface reflections and uses the selected probe wavelength. A zero minimum disables it. Maximum fire needs spectral dispersion to differentiate the cuts.

The fire plot appears for Maximum fire or a positive return limit. Fluorescence objectives replace the vertical axis with their own signal. Switch between Grid and Recheck to compare points measured at the same sampling quality. Green dots are eligible designs. Select a dot with the pointer or keyboard to compare its maps with the starting cut. Crosses indicate exclusions, and the dashed vertical line marks the minimum. The selection readout uses the latest pass for the selected cut. Its margin is in percentage points.

Changing a control in a return-limited search marks results as stale. Restore the original controls or rerun the search to apply a result. The baseline can be restored even if it failed the limit. If every cut fails, inspect **Excluded**, try a wider search or lower the minimum. The [optimizer guide](optimization.md) includes an open-culet example.

## Diamond fluorescence

1. In **The stone**, choose a colourless, yellow or blue diamond in Beauty view. Select **Diamond fluorescence → N3 · blue emission**. Switching to another material or a diagnostic turns fluorescence off.
2. **Mixed light** sets UV power to 0.15 and visible light to 1. **UV cut** sets them to 0 and 1. **UV only** sets them to 1 and 0. These buttons keep the stone parameters and exposure fixed. The separate 365 nm lamp stays independent of the visible lighting rig and source polarizer.
3. Adjust **Quantum yield** and **Quenching**. At 100% quenching the glow disappears, even under UV. With visible light off this gives a black frame. **N3 uptake** controls absorption that can feed fluorescence, **UV loss** diverts excitation into non-emitting absorption, and **Extra visible extinction** absorbs light travelling inside the stone.
4. Open **Measure** and choose **Measure cut**. The comparison holds camera, seed, exposure, filters and visible extinction fixed. The UV-off and combined images show how the facets change. The third image isolates the emitted light. Select any image to save it. The panel reports brightness, contrast, relative dark area, dark-end luminance and colour shift. A dash indicates an undefined comparison against black.
5. For a useful example try an Old European cut with Soft window, Dark surround, 1.1× size, 20° rotation, 0.25 fill, +0.4 EV and 0.25× UV. Use face-up Fine sampling. Repeat with 50% and 100% quenching. For a yellow diamond try reducing **Colour concentration** to 0.15× to see the effect of a lighter body colour.

The [model guide](fluorescence.md) covers assumptions, CLI equivalents and the energy budget. These are illustrative controls with no mapping to a grading scale. The [N3 release checks](validation-v0.7.0.md) include the example above.

## Render controls

- Change material, cut, dimensions, facet proportions, lighting, polarization, concentration, or exposure to request a **320-pixel preview**, using the selected **Preview samples / pixel** value. The default is **64**.
- Drag the image to orbit. When the image area has keyboard focus, use the arrow keys to adjust the view. **Face up**, **Three quarter**, and **Side** give repeatable camera positions.
- Use **Render final** for the selected square resolution and samples per pixel. **Stop** cancels the running render. Starting another preview or final render also cancels the previous one.
- **Save PNG** downloads the most recently completed image; **Save settings** downloads its JSON parameters and transport statistics. Temporary working images are removed when the viewer closes, so save any results you want to keep. The CLI remains the route for durable images, mesh exports, custom material or illuminant CSV files, and automation.
- Under **More controls**, select facet normals, internal path length, leakage, degree of linear polarization (DoLP), or circular-polarization magnitude (|DoCP|).

The initial scene is a round colourless diamond under **Soft window**, with
**Match light setup** as the illumination spectrum and **Light** surround.
For this setup, the automatic spectrum is CIE D65. These viewer defaults are
separate from the CLI's retained `studio` and `dark` defaults. Both filters
start at **None** and crystal birefringence starts **Off**, preserving the
previous viewer's initial scene. The initial preview and final quality settings
are unchanged.

The colour-concentration slider multiplies the preset absorption coefficient;
it is not a calibrated chemical concentration. Dispersion can be switched off
for comparison while spectral absorption remains active. Preset absorption is
illustrative. The default transport includes polarization at isotropic
dielectric interfaces. **Crystal birefringence** explicitly selects the new
experimental uniaxial model; the ordinary **Polarized transport** checkbox alone
does not enable it. Pleochroism remains unimplemented. Details and limits are in
[physics.md](physics.md) and [birefringence.md](birefringence.md).

## Preview and final quality

The **Preview & final** section keeps preview and final choices independent:

| Control | Available choices | Default |
| --- | --- | --- |
| Preview samples / pixel | 24, 64, 128, 256 | 64 |
| Final resolution | 512, 768, 1024, 1536 pixels square | 768 × 768 |
| Final samples / pixel | 128, 256, 512, 1024, 2048 | 512 |

**Preview** and control changes render at 320 × 320 pixels in the browser
interface. **Render final** uses the selected final resolution and sample
count. Changing preview quality does not overwrite either final setting.
The image is labelled **PREVIEW** or **FINAL RENDER**, and its caption gives
the dimensions and samples per pixel of that completed image.

Each sample is a wavelength path. A low sample count can produce coloured
Monte Carlo speckle, especially around small bright sources and complex
internal paths. Increasing samples improves convergence, but physical
dispersion can also produce stable coloured flashes, often called fire.
Do not assume that every coloured detail is sampling noise. Compare the same
view at higher sample counts before interpreting fine features. Source size,
source placement and edge softness change the illumination itself; they are
not substitutes for sampling the same scene more accurately.

The downloaded settings record the resolution and sample count actually
rendered. For CLI rendering, select the count with `--spp`; `preview-spp`
belongs to the viewer and is not a renderer option.

## Lighting environments

**Light setup** selects a complete directional environment, including its
sources and surrounding illumination. The new environments are available in
the menu without typing a CLI name:

| Menu label | CLI name | Arrangement |
| --- | --- | --- |
| Soft window | `soft-window` | A broad window-style source, two smaller supporting sources and ambient fill, with softened source edges |
| Light tent | `light-tent` | Bright surroundings and broad sources, with a small darker camera opening that follows the view |
| Stripboxes | `stripboxes` | Two long, narrow sources and ambient fill for directional facet reflections |
| Dark-field annulus | `dark-field` | An off-axis ring behind the stone, centred on the viewing axis, with a dark central field |
| Classic studio | `studio` | The original four-source studio arrangement |
| Daylight field | `daylight` | A sky-like field and a small directional source |
| Warm studio | `warm` | The original studio arrangement with a warm automatic spectrum |
| Office studio | `office` | The original studio arrangement with a synthetic office automatic spectrum |
| Uniform field | `uniform` | An even directional field for comparison |

The controls below the menu apply independently of the spectrum:

| Control | Range and default | Effect |
| --- | --- | --- |
| Source size | 0.25–4×; default 1× | Scales the source half extents in the directional environment. Larger sources cover more directions; source radiance is held fixed, so total illumination can change. |
| Ambient fill | 0–4×; default 1× | Multiplies the ambient/base environment without scaling the bright source radiance. |
| Light rotation | −3600° to 3600°; default 0° | Rotates the sources around the world vertical axis. It does not orbit the camera. |
| Edge softness | **Auto · preset**, or **Custom** from 0–100% (`0`–`1` in the CLI); default Auto | Tapers source edges. Zero gives a sharp boundary; increasing the value widens the tapered region. This does not blur the image or change facet roughness. |

Automatic edge softness resolves to **45%** for Soft window, **55%** for
Light tent, **30%** for Stripboxes and **25%** for Dark-field annulus. The original
studio, daylight, warm, office and uniform environments retain **0%** as their
automatic setting. Selecting **Custom** reveals the **Soft edge
width** slider. While Auto is selected, the hidden custom control is not sent
as a numeric override. The CLI equivalent is `--light-softness auto`, or an
explicit value between `0` and `1`.

The light tent's camera opening follows camera yaw and elevation; rotating or
resizing its sources leaves that opening tied to the view. Its own edge is
smooth independently of source softness. Uniform field has no individual
sources to resize or rotate, so source size, rotation and softness do not
change it; ambient fill still applies.

**Surround** selects the brightness of the lower environment. It affects light
seen through and reflected by the stone as well as the visible surroundings.
Uniform field ignores Surround and remains direction-independent. In Dark-field
annulus, Surround instead chooses the very faint ambient pedestal described
below. The viewer starts with Light. Exposure remains a separate display control.

**Save settings** records the requested light name and controls as
`render.light_rotation_deg`, `render.light_size`, `render.light_fill`, and
`render.light_softness`. The softness field preserves `"auto"` when selected,
or the explicit numeric value. Preset definitions are in
[`src/lighting.cpp`](../src/lighting.cpp); request validation and viewer defaults
are in [`tools/viewer.py`](../tools/viewer.py).

### Trying dark-field illumination

Select **Dark-field annulus**, then **Dark** surround. The analytic ring is
centred on the camera's forward direction, on the far side of the stone. It
follows the view when you orbit. With the default source size, its angular
support lies between **35° and 65°** from that axis. An empty central view receives
no direct ring light; refraction and reflection by the facets can redirect the
ring into the camera.

**Source size** expands or contracts the ring's outer boundary while keeping its
35° inner boundary fixed. The ring's peak radiance stays fixed. **Edge softness**
tapers both boundaries inward; Auto uses 25%. **Light rotation** has no effect
on this symmetric ring and is disabled in the interface. **Ambient fill** scales
a pedestal separately from the ring: Dark surround uses zero, while Light uses
0.002 before the fill multiplier. Either Dark surround or fill zero gives an
exactly dark central environment. The existing Light default therefore remains
usable but is not an exact zero background with nonzero fill.

This is an analytic lighting environment. It does not simulate a microscope
condenser, objective aperture, inclusions or volume scattering. The full model
and source-filter conventions are in
[darkfield-polarizers.md](darkfield-polarizers.md).

## Spectrum and polarization

**Illumination spectrum** selects the source spectrum independently of the
directional arrangement. **Match light setup** chooses D65 for Soft window,
Light tent, Stripboxes, Dark-field annulus, Classic studio and Daylight field; standard A for
Warm studio; the synthetic office spectrum for Office studio; and equal energy
for Uniform field. Standard D65, D50 and A can also be selected directly. Choosing
**Blackbody** exposes its temperature control, from 500 to 100000 K. The office
spectrum remains a synthetic model, not a measured fixture spectrum.

**Polarized transport** is enabled by default. Turning it off provides the
unpolarized interface approximation for comparison. Two independent ideal
linear filters are available:

| Control | Applies to | Available values |
| --- | --- | --- |
| Illumination polarizer | The incoming environment light before it reaches the stone | None, 0°, 45°, 90°, 135° |
| Camera analyzer | The light arriving at the camera in a beauty render | None, 0°, 45°, 90°, 135° |

Angles use the camera's horizontal direction as 0°. The source filter's global
pass axis is projected into the plane transverse to each incoming ray. The
camera analyzer is also evaluated in each camera ray's transverse plane. The
source filter transmits **half of initially unpolarized light**, and the camera
analyzer applies its own transmission. There is no automatic exposure
compensation or hidden normalization for either loss. **None** removes that
filter.

**Parallel filters** keeps the selected illumination angle and sets the camera
analyzer to the same angle. **Crossed filters** adds 90°, modulo 180°. If no
illumination filter is selected, either button starts it at 0°. The buttons
enable polarized transport and switch to the beauty view. Parallel and crossed
angles are useful controlled comparisons; oblique projection, facet reflection
and refraction can prevent crossed settings from making a gemstone black.

Selecting a camera analyzer switches to beauty and enables polarized transport.
Selecting a diagnostic removes only the camera analyzer, so the diagnostic
shows the transported light before that final filter. The illumination
polarizer remains active and can be studied with DoLP and |DoCP|. Selecting a
source filter, DoLP or |DoCP| enables polarized transport. Turning polarized
transport off removes **both filters**, turns crystal birefringence off and
returns a polarization diagnostic to beauty. The server rejects contradictory
requests with a visible error.

## Crystal birefringence

Choose a supported material, then select **Uniaxial · experimental CPU** under
**Crystal birefringence**. Enabling it selects **CPU**, **Double**, automatic
device selection, the **Spectral beauty** view and polarized transport. HIP and
float selections are disabled while it is active, as are diagnostic views.
Changing the renderer or precision to Automatic still resolves to CPU double
for this mode, and the completed image reports that actual selection.

This is an **incoherent geometric model**: it traces ordinary and extraordinary
rays, including extraordinary walk-off and reflection between crystal modes.
It does not model bulk interference colours, optical activity, pleochroism or
strain patterns. Colored presets retain illustrative absorption. It is not a
complete crossed-polarizer petrographic or gemological microscope simulation.

| Material presets | Uniaxial transport |
| --- | --- |
| Sapphire, ruby | Supported using a matched ordinary/extraordinary coefficient set; the legacy isotropic default is preserved when Off |
| Quartz, amethyst, citrine, smoky quartz | Supported; quartz optical activity is omitted |
| Calcite | Supported; useful for inspecting a larger difference between the two principal indices |
| Moissanite, emerald, aquamarine, zircon | Supported with illustrative paired index models, not specimen measurements |
| Diamond variants, spinel variants, fused silica, garnet | Uniaxial selection unavailable |
| Peridot | Isotropic approximation only; biaxial transport is not implemented |

Choosing an unsupported material turns the crystal mode off and explains its
availability beside the selector. It does not silently run an unsupported
crystal model. Fused silica is distinct from crystalline quartz.

The optic-axis controls appear when uniaxial transport is enabled:

| Control | Range | Default |
| --- | --- | --- |
| Optic axis yaw | −3600° to 3600° | 0° |
| Axis elevation | −90° to 90° | 90° |

The axis is fixed in the stone's world frame. Elevation 90° points along +Y;
yaw 0° and elevation 0° point along +Z. Orbiting the camera changes the view
relative to the fixed axis. Changing the axis rotates the crystal orientation
without rotating its cut geometry. Turning **Spectral dispersion** off freezes
both principal indices at their respective 550 nm values; it does not erase the
difference between them or switch crystal birefringence off.

For a first comparison, use **Clear calcite**, **Dark-field annulus**, **Dark**
surround, axis yaw 45° and elevation 25°, then compare no filters, parallel and
crossed filters. Keep exposure and sampling fixed while comparing. See
[birefringence.md](birefringence.md) for the underlying model and its limits.

## Cut styles and material presets

The viewer includes all 20 material presets and all 11 cut styles. The additional
styles are **Oval brilliant**, **Pear**, **Marquise**, **Asscher-style step cut**,
**Baguette step cut** and **Trillion**. These are parameterized idealized models,
not manufacturing diagrams or cut grades. Pear and trillion tips point along
+Z in the stone's frame.

Selecting a cut resets table, crown, pavilion, girdle, culet, lower half, corner proportion
and length/width to that cut's CLI defaults. Stone width and the camera view are
retained. Round and old-European models stay circular, and Asscher-style stays
square, so their length/width control is disabled. **Corner proportion**, under
More controls, is available for emerald, radiant, Asscher-style and trillion
cuts; other styles ignore it. Invalid geometry combinations appear as a render
error rather than being silently adjusted.

| Added cut | Length / width | Table | Crown / pavilion | Corner proportion |
| --- | --- | --- | --- | --- |
| Oval | 1.45 | 0.58 | 34.5° / 40.75° | Unused |
| Pear | 1.50 | 0.58 | 34.5° / 40.75° | Unused |
| Marquise | 1.80 | 0.58 | 34.5° / 40.75° | Unused |
| Asscher-style | 1.00, fixed square | 0.64 | 32° / 43° | 0.30 |
| Baguette | 2.00 | 0.64 | 32° / 43° | Unused |
| Trillion | 0.90 | 0.58 | 34.5° / 40.75° | 0.10 |

These added styles use girdle 0.03 and culet 0.015 by default. The Trillion's
corner and table proportions interact; extreme combinations can fail geometry
validation. Detailed construction notes are in [cuts-v0.5.md](cuts-v0.5.md).

## Diagnostic views

The leakage view is a directional proxy at 550 nm: red paths escape downward,
green paths upward, and blue paths reflect without entering. It does not
classify the exit facet or grade a cut. Path length is an absorption-weighted
mean for paths that enter and escape, rather than the length of every launched
ray.

DoLP and |DoCP| are sampled at **550 nm**. The renderer first averages the Stokes
components across paths and then computes `sqrt(Q² + U²) / I` or `abs(V) / I`.
It does not average the degree of polarization of individual paths. Black
represents zero and white represents one. |DoCP| shows the magnitude only, not
circular handedness. These diagnostics can remain noisy where received
intensity is very small; increase samples before interpreting fine structure.

## Responsiveness

Previews are Monte Carlo renders and may show visible noise. Use 24 or 64
preview samples for quicker adjustments, or 128 or 256 to inspect the same
view with more samples before committing to a final render. Dragging changes
the camera controls immediately; the image updates after release. GPU
rendering uses the same preview/final workflow; continuous real-time path
tracing is not implemented.

## CPU and AMD GPU controls

The **Compute** section exposes renderer, device, precision and CPU worker
settings. At startup the server asks the selected executable for its actual
`devices` report. A CPU-only binary or an unavailable GPU keeps the HIP choice
disabled and explains the observed reason. After installing/building HIP,
restart the viewer with `--binary build-hip/gemtrace` to refresh that report.

**Automatic** selects a discrete GPU before an integrated one and prefers
`gfx1201` among discrete devices. A device can also be selected explicitly from
the names and PCI addresses reported by HIP. The CPU choice resets the device
to automatic and removes an incompatible float precision selection.

With crystal birefringence Off, automatic precision uses float transport on HIP
and double on CPU. Select double to compare the GPU's precision with the CPU
reference. Uniaxial crystal transport always uses CPU double; an explicit HIP,
float or numbered device request is rejected by the server and renderer. CPU workers only
apply to CPU renders. The caption under the image identifies the actual backend,
precision and GPU name after completion; a CPU fallback is disclosed there and
in the downloaded JSON. An explicit HIP execution error appears as a failed
render and is never presented as a GPU-rendered CPU image.

Setup and hardware validation are described in [gpu-setup.md](gpu-setup.md).
The v0.9.0 native HIP gate must run on the user's machine with its actual GPU
and SDK. CPU interface tests and host-side checks do not establish that this
release's GPU kernels pass, or that its benchmark performance has changed.

Each request launches the renderer with a validated argument list. Output is isolated in a temporary directory. The server listens only on the local loopback interface and serves its own interface and render files; it is not a general file browser.
