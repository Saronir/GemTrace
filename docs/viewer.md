# Interactive local viewer — v0.22.0

## Crystal orientation and absorption

Run `python3 tools/viewer.py --binary build/gemtrace --port 0 --preset pink-sapphire`
or replace the preset with `tourmaline`. Both start with a D65 light tent and
a 0° analyzer. The first sets the width to 6.5 mm and the second to 1.0 mm.
The latter helps light penetrate this particularly dark sample.

Under **The stone → Crystal orientation**, use **Across**, **Table normal**
and **To lens**, or adjust the yaw and elevation sliders and numeric fields.
The angle to view refers to the central camera ray. Compare **Pleochroism**
set to **Auto** and **Off** at fixed orientation. The latter uses the
perpendicular loss for both crystal modes. Set the analyzer to **None** for
an unfiltered view.

The graph gives both principal intensity transmissions through 1 mm with
the current absorption scale. It excludes interface reflection. Moving its
probe reads the spectra without sending another render. See the
[controlled experiment](pleochroism.md) and [data sources](../data/pleochroism/README.md).

## Sampling and design decisions

Open **Decisions ↗** or run `python3 tools/viewer.py --binary build/gemtrace --port 0 --preset decisions`. Select an experiment and change the cut, metric or lighting where available. The active protocol lists the seed and the number of distinct native simulations. Export selection saves full-precision summary rows for the comparison, including the master seed. Changing a block changes the geometry inspector while the summary still covers all blocks.

**Inspect geometry in Measure** transfers all six nominal dimensions to a new tab. It leaves the scene and ray settings at the Measure preset. Press Measure for a fresh calculation. The [study command](decisions.md) reproduces the original randomized conditions. The standalone report keeps the interactive charts, dimensions and CSV download and omits links to the local renderer.

## Resolution study

Open **Resolution ↗** or launch the [v0.16 numerical study](refinement.md) directly.

```bash
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset refinement
```

1. In **Angular**, choose **Facet motion · 8°**. The solid curves compare facets over the same nominal 8° change at every refinement. The dashed curves track the changing step between consecutive views. Choose 3 through 33 views below the chart and play or scrub the sampled poses. The vertical line follows the start of a pair for motion.
2. In **Spatial**, try native pixels and then the common aperture. Both methods use the same saved rays. The latter averages fine pixels into the 24 × 24 detector before calculating a score. The displayed samples show the original face-up pixels.
3. In **Spectral**, choose 24 pixels per side. Compare the response at five budgets with the variation from redrawing wavelengths alone. Studio and stripbox data also include a separate 8,192-path check from v0.15, rescored using the v0.16 estimator. Expand the averaging-order table to see the gap between averaging scores and scoring averaged images.
4. **Equal ray cost** fixes the total camera paths on three poses and compares allocations on one detector. A change of the mean here describes sensitivity to allocation. This panel has no pass criterion.
5. Choose a light, response and absolute tolerance. The shaded band applies to the paired difference of means. The reported starting level must pass along with each finer tested level below the reference. **Export both cuts** includes the current interval decisions. Changing the cut switches the table, face-up series and local test.
6. In the live viewer select a native comparison and **Trace pair**. Set the master seed to 16012026 to reconstruct the first draw. The base spectral comparison also offers **Only redraw wavelengths**. **Save results** exports both scores, input seeds and path counts as JSON. The pair uses one seed block and does not change the saved study. Large pairs can take time. Each server runs a single comparison at once.

The standalone HTML opens without a server. It hides links to other local pages and the CPU experiment. The main **Measure** and **Optimize** controls also accept odd rocking lengths through 33. Literature keeps its own limits. See [how the scores differ from optimization](refinement.md#angular-integration).

## Optical experiments

```bash
python3 tools/viewer.py --port 0 --preset experiments
```

**Convergence ↗** opens the [numerical study](convergence.md) in its own tab. Launch it directly with `python3 tools/viewer.py --binary build/gemtrace --port 0 --preset convergence`. Choose a case and response to plot errors, standard deviations and fitted exponents. Change the absolute tolerance and export the curve with that tolerance. Open the two expandable tables to inspect averaging order and reference pool size.

**Run stationary test** uses the case above and a separate 24 × 24 CPU configuration. Set the master seed and paths per pixel. A and B share camera and transport draws. C is independent. The two difference maps share the baseline luminance scale. **Save raw Y** downloads all three centre-pose arrays and their seed pairs. The stationary scores average all three poses. The offline HTML contains all precomputed results and omits the local render controls.

**Optimizer repeats** switches between cut families. Each point represents a separate search and six fresh test scenes in the bundled study. The paired table and per-block pass counts distinguish a difference in utility from a change in feasibility. The historical study below uses different budgets.

**Research ↗** opens the [locked-design study](research.md). Start there with `python3 tools/viewer.py --port 0 --preset research`. Change utility weights, inspect paired differences or count failures as you tighten the three limits. Reweighting does not rerun the search.

**Experiments ↗** opens a second tab. Switching between the two tabs leaves the active render intact. The four panels use the [published measurements and methods](validation-v0.13.0.md).

- **Face-up light** starts at RD22. Compare measured and simulated brightness in nine rings. Choose a calibrated dome, a dark lens with fitted sky intensity or a uniform field. Move the sliders to recombine the saved transport. The plot uses full precision and the preview uses quantized weights.
- **Trace a new view** runs a local CPU trace. Change the lens half-angle, wavelength, subpixel grid or any of seven proportions. Enter angles in degrees, the other five inputs in percent. The plotted measurement stays fixed. Restore the published stone to return to the original trace.
- **Compare a local photograph** reads a PNG, JPEG or WebP up to 32 MiB in the browser. Use an evenly exposed face-up sRGB image. Align the girdle, including on elliptical-looking photos only if the stone is nearly circular. Opaque samples must cover the inner 90% of the radius. The browser downsizes the long edge to at most 1536 px. Export the profile for either the local image or the paper. No photograph is transmitted or saved.
- **Dome flares** tests one-to-one peak matching as tolerance changes. **Refractive index** separates the fitted 6H dataset, other studies and extrapolation. **Aperture** compares a fitted colour gain against a line between the endpoints.

The offline HTML can change illumination, load a local photograph and export CSV. It contains saved traces and hides the controls that require a running binary.

For the tungsten comparison run `python3 tools/viewer.py --port 0 --preset tungsten-6h`. This selects **Moissanite 6H**, CIE A, the soft window, a dark surround and CPU double uniaxial transport. Switch **Crystal birefringence** off to keep the ordinary index only. Change to diamond with the same exposure for a second control. **More controls → Maximum bounces** sets the beauty render limit from 8 to 256. The published comparison uses a longer limit via CLI.

## Optimization and literature

To start with four objectives, run `python3 tools/viewer.py --binary build/gemtrace --port 0 --preset multi-oec`. The same controls work with `build-hip/gemtrace`. Choose **Search brilliant** for the matched round grid. **Refine OEC** and **Refine brilliant** load the published release grid winners as centres for smaller searches. These presets do not depend on the last run in your tab.

1. Start with **WLR + spread + fire + motion**. Set a WLR minimum as a fraction such as 0.22 and the forward-spread minimum as a percent such as 15. Both default to zero. **Customize the four weights** switches to a 15-component custom vector with the four objectives prefilled.
2. Run the search. Choose WLR or internal return on the horizontal axis and forward spread, WLR, fire or motion on the vertical axis. Gold points mark the Pareto frontier in the active objectives. A two-dimensional projection can hide trade-offs in other dimensions.
3. Filter **Grid frontier** or **Recheck frontier** to compare designs measured at the same stage. The table shows the latest available values. The paired comparison uses the same pass for both cuts. Download the CSV for both passes or JSON for the per-view measurements.
4. **Inspect in Measure** transfers the selected proportions and turns on both optical measurements for an optical search. Step through the panes to read the forward spread for that angle. WLR stays fixed as the observer moves. The optical measurements apply to the nominal cut, while manufacturing perturbations use scene and directional metrics.

See the [four-objective protocol](optimization.md#four-optical-objectives) for physical restrictions, sampling and limits.

For optical benchmarks, start with `python3 tools/viewer.py --binary build/gemtrace --port 0 --preset paper-gia`. **Literature** includes GIA and Sasián reference presets and both refined native cuts. Select **Run benchmarks**. Play or step through the tilt frames, switch axes, then export the values or maps. Choose 524,288 WLR paths and 384 pixels for the paper checks, or 256 pixels for the two refined cuts. Changing paths affects only WLR. The point-source score is independent of map resolution. See [optical methods](literature.md) and [measured differences](validation-v0.13.0.md).

### Comparing with real stones

- Start with `--preset paper-rd01`. The Table 2 selector loads any of 28 measured proportion sets. Rows marked **Fig. 1** have diffuse brightness and spot saturation measured from the two published photographs. Compare the calculated WLR and DCLR to the matching GIA calculation. Image statistics have separate units. Editing the reported proportions removes the matched reference from the next result.
- Try `--preset paper-aperture` for the 96 px pinhole series. Use 16 pupil points for a preview, 64 for the study, or 128 for a convergence check. Select 35, 50 or 85 mm for the assumed lens. Click any f-stop image to save it. The series is face up, regardless of the angular study.
- **Lower half measured to** defaults to the culet centre. Choose **GIA reference**, set the culet to 0.20 and compare the centre and vertex settings. With a 75% input, the vertex option moves the lower tips to an effective 58.76%. The native viewer cut, optimizer and published-definition comparison always use the centre.
- **Spread model** changes the Literature study. The default uses Fig. 19 calibration. **Index ratio** uses the diamond index law and **v0.11** replays the original endpoint model. Rerun to regenerate the maps and CSV. The main optimizer uses the calibrated version and reports the index-only area alongside it. In the portable report the scale selector reweights stored candidates while keeping their original eligibility.
- **Save flare positions CSV** downloads the peak point of each surviving spectral path on a 203 mm dome under a 2920 K lamp. The D65 diagnostic uses a different source. The old and revised proxies have different units.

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
`build-hip/gemtrace` when its version matches, then looks for `build/gemtrace`,
`build/gemtrace.exe`, and `build/Release/gemtrace.exe`. To select a build explicitly:

```bash
python3 tools/viewer.py --binary build/gemtrace --port 8765
```

The launcher prints a local address and opens it in the default browser. Add `--no-browser` to open the address yourself. `--port 0` selects an available port. Press **Ctrl+C** in the terminal to close the server and stop any render in progress.

After updating to v0.22.0, stop the old viewer with **Ctrl+C**, rebuild the
executable you intend to use, and start the viewer again. Refreshing the browser
does not reload the Python server's defaults or rebuild the renderer. Automatic selection skips a stale HIP executable if a compatible CPU build exists. An explicit `--binary` path always takes precedence and must match the viewer version. For the existing
AMD setup, use the rebuild and native validation sequence in
[installation.md](installation.md), then launch:

```bash
./build-hip/gemtrace --version
python3 tools/viewer.py --binary build-hip/gemtrace
```

The executable and viewer header should both identify **0.22.0**.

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
for comparison while spectral absorption remains active. Both published profiles
enable the experimental uniaxial model when selected. Other coloured presets
use illustrative absorption. **Crystal birefringence** switches to the
uniaxial model for any supported crystal. **Polarized transport** alone
retains the selected interface model. Details and limits are in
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
It omits bulk interference colours, optical activity and strain patterns.
Two profiles support polarization-dependent loss. The other coloured
presets retain illustrative scalar absorption.

| Material presets | Uniaxial transport |
| --- | --- |
| Pink sapphire, tourmaline | Uniaxial by default, paired digitized absorption and an optional scalar control |
| Sapphire, ruby | Supported using a matched ordinary/extraordinary coefficient set; the legacy isotropic default is preserved when Off |
| Quartz, amethyst, citrine, smoky quartz | Supported; quartz optical activity is omitted |
| Calcite | Supported; useful for inspecting a larger difference between the two principal indices |
| Moissanite 6H | Supported using the Powell pair |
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

The viewer includes all 23 material presets and all 11 cut styles. The additional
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
The v0.22.0 native HIP gate must run on the user's machine with its actual GPU
and SDK. CPU interface tests and host-side checks do not establish that this
release's GPU kernels pass, or that its benchmark performance has changed.

Each request launches the renderer with a validated argument list. Output is isolated in a temporary directory. The server listens only on the local loopback interface and serves its own interface and render files; it is not a general file browser.
