# GemTrace

**A C++20 spectral path tracer for gemstone materials and faceted geometry.**

**Performance experiment on `perf/hiprt-film`** · [Benchmark rocking GIFs on the RX 9070](docs/hiprt-film.md)
using software HIP and hardware-assisted HIP RT in one executable. Both paths
reuse the scene across exposures. The experiment is opt-in and awaits hardware
timings and optical validation.

Version **0.30.0** traces visible wavelengths through a polished gemstone,
including dispersion, full Stokes polarization, Fresnel reflection, total
internal reflection with phase shifts, and distance-dependent absorption.
Official CIE observer and D65/D50/A source tables support controlled colour
comparisons. It includes eleven procedural cut families, twenty-three material presets,
convex OBJ import, a command-line renderer, a local browser viewer, and an
optional AMD HIP compute backend targeting the RX 9070's `gfx1201` architecture.
Lighting includes a soft window, a catalogue-style light tent, stripboxes and
an annular dark-field environment. Independent source and camera polarizers
support parallel/crossed-filter experiments. The CPU and HIP backends evaluate
the same lighting and source-polarizer model. An **experimental CPU
uniaxial mode** adds ordinary/extraordinary ray paths, energy walk-off and
interface mode conversion. It sums separated modes incoherently and supports
polarization-dependent absorption in pink sapphire and tourmaline.

The CPU build has **no third-party runtime dependencies**. The optional GPU
build requires AMD's HIP development SDK and a compatible runtime/driver. The
viewer uses Python's standard library and a browser. Optical constants, illustrative colour
models, construction details, and validation results are documented separately.

![Retained v0.2 CPU polarization comparison renders](renders/GemTrace-v0.2-physics.png)

The figure is the retained **v0.2 CPU reference**; its provenance and source
images are unchanged.

## New in v0.30.0 · Rocking diamond films

[Render and play the comparisons](docs/films.md) at 60 or 30 fps. Original N2 and Steep follow the same eight-second camera loop under studio and stripbox lighting. The default 60 fps job creates four 512 × 512 clips, two side-by-side pairs and a 1024 × 1024 grid. N2 is on the left and studio lighting is on top. Playback is offline. Each exposure integrates spectral ray paths before tone mapping.

On Linux, install FFmpeg with libx264 and ffprobe. For a quick four-second preview, run the following from the checkout.

```bash
make -j"$(nproc)"
python3 tools/film.py run --side 128 --seconds 4 --spp 32 --strata 4 --out results/film60-preview
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset films --film-results results/film60-preview
```

For the full set, use `python3 tools/film.py pilot --threads 12` to time and cache 12 frames, then `python3 tools/film.py launch --threads 12`. The detached job keeps running when the viewer closes. Follow it with `python3 tools/film.py status`. The [guide](docs/films.md) covers 30 fps, pausing, verification, HIP and reversible archiving of old release folders. See the [test record](docs/validation-v0.30.0.md) for validation scope.

## Frozen N2 comparison in v0.29.0

The [overnight study](docs/paired29.md) freezes the geometry search at original N2 and Steep. Compare [fire pooling and ray transport](docs/fire29.md), [flash activity](docs/movie29.md) and [decision errors](docs/decision29.md). The [validation record](docs/validation-v0.29.0.md) distinguishes release checks from the planned overnight run.

```bash
# In this release directory, with Python 3.10+ and NumPy
bash examples/paired-overnight.sh plan
GEMTRACE_JOBS=8 bash examples/paired-overnight.sh launch
bash examples/paired-overnight.sh status
bash examples/paired-overnight.sh view
```

Launch builds the CPU executable, then starts or resumes a detached worker. Allow about 25 GiB of free space. Closing the viewer leaves the job running. A verified run automatically writes `results/paired-overnight-review.zip`. For a short check, prefix each invocation with `GEMTRACE_PROFILE=smoke`.

The viewer provides the Paired studies tab and `--preset paired`. The v0.28 evidence is displayed separately. With Matplotlib installed, run `python3 tools/plot_evidence29.py` to reproduce the earlier findings and open questions. Keep earlier raw runs in their original release directory for replay.

## Optical precision and cut selection in v0.28.0

Start with the [research path](docs/focus28.md) and [validation record](docs/validation-v0.28.0.md). Short N2 with a 0.2° steeper pavilion passed all 95 simulated viewing positions. Its minimum return was 69.4573%. The question now is how well it handles cutting errors.

```bash
make -j"$(nproc)"
# Render this exact Old European cut at 512 × 512 and 2,048 samples per pixel.
bash examples/render-oec-steep.sh
# Open the research path and the saved audit.
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset focus
```

Use `--preset oec-steep` for the interactive geometry. For P093, the previous utility leader, use `GEMTRACE_OEC=p093 bash examples/render-oec-steep.sh` for the same lighting and sampling settings. The Focus dashboard links the full directional audit and a **reduced** example of four studies. They measure the variance and cost of continuing through total internal reflection, identify influential wavelength samples, compare equal-budget detector arrays and test all 16 pavilion and lower-half combinations under common cutting errors.

```bash
# Linux, C++20 and Python 3.10+ with NumPy. Run from this directory.
GEMTRACE_JOBS=12 bash examples/workday.sh focus
bash examples/focus-work.sh status
bash examples/focus-work.sh view
# After verification
bash examples/focus-work.sh pack
```

The full ceiling is 12.03 billion spectral paths plus probes. The worker runs independently of the viewer. Use `GEMTRACE_PROFILE=smoke` with each command for a much smaller test. Rebuild after changing versions and use a fresh results folder for a new study.

## Optical validation in v0.27.0

Inspect the **P008 · 95-view audit** and the four new studies in the Validation viewer. P008 is the highest-scoring eligible Old European cut from the previous limited screen. Its lower halves measure 50.6528%. The viewer also has a **P008** renderer preset for a close look at the narrow return margin near 2° tilt.

```bash
# Build, plan and detach one full CPU worker on Linux
GEMTRACE_JOBS=12 bash examples/workday.sh validation
bash examples/validation-work.sh status
bash examples/validation-work.sh view

# After status reports verified
bash examples/validation-work.sh pack
```

Use Python 3.10+ with NumPy. The full run includes a repeat of the P008 audit, paired adaptive and equal-budget finalist selection, optimization under cutting tolerances, temporal sampling through 0.03125° and matched exposure comparisons. The camera panel uses simulation repeats until you supply calibrated recordings. The default plan has a ceiling of 21.70 billion spectral paths plus probes. Use `GEMTRACE_PROFILE=smoke` for a small trial. See [methods, launch and recovery](docs/validation27.md), [camera preparation](docs/calibrate27.md) and the [release checks](docs/validation-v0.27.0.md).

To use the bundled results without starting a sweep, run `make -j"$(nproc)"` and `python3 tools/viewer.py --binary build/gemtrace --port 0 --preset validation`. Choose the P008 audit from the dataset menu. The four-study example is a reduced integration run.

## Optical certification in v0.26.0

Use **Certification** to inspect the 95-view N2 audit and compare fire estimators, detector sampling and nested search budgets. Choose **N2 · 95-view audit** from the dataset menu. Each cell links to a geometric recheck. The **N2 · 53.75% lower halves** renderer preset opens a single arc for interactive inspection.

```bash
make -j"$(nproc)"
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset certification
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset n2-5375
```

Run all four CPU studies on Linux with Python 3.10+ and NumPy. The first command builds, prints the plan and starts a detached, resumable worker. The other commands inspect it and package the verified tables.

```bash
bash examples/workday.sh
bash examples/certification-work.sh status
bash examples/certification-work.sh view
# After the status reads verified
bash examples/certification-work.sh pack
```

Use `GEMTRACE_PROFILE=audit bash examples/workday.sh` for the N2 panel alone. The default work profile has an upper bound of 21,840,814,080 spectral paths plus geometric and literature probes. The 95-view audit is a simulation under a finite set of directions. An unresolved angular limit blocks acceptance. See the [protocol and recovery guide](docs/certification.md), [estimator and detector methods](docs/certification-optics.md), [optimization design](docs/certification-search.md) and [validation results](docs/validation-v0.26.0.md).

### Scintillation and spare CPU time

Use the [scintillation sweep](docs/scintillation.md) to compare 24–384 pixel detectors at equal work and nested rocking steps of 0.125°–8°. The viewer shows spatial and temporal convergence, flash measurements and sensitivity to 165 sets of objective weights. [Camera comparison](docs/flashes.md) requires a matched measurement file.

```bash
# Launch both studies together with a total of 12 job slots.
GEMTRACE_JOBS=12 bash examples/workday.sh both
# Alternatively, if certification is already running, launch only the companion.
GEMTRACE_JOBS=4 bash examples/workday.sh scintillation

bash examples/scintillation-work.sh status
bash examples/scintillation-work.sh view
# After verification
bash examples/scintillation-work.sh pack
```

Both launch modes use separate results directories. Closing a viewer leaves detached workers running. Append `--hours 8` to the launch command for a soft time budget. See the [run guide](docs/scintillation.md) for pause, resume and export.

## Optical robustness in v0.25.0

The **Robustness** viewer asks whether an optical conclusion survives a change in detector, viewing direction, ray budget or search seed. Explore five tabs covering a physical detector and four experiments. **Measure** and **Optimize** accept the same field of view and angular blur controls. Ordinary analysis starts with zero added blur.

```bash
make -j"$(nproc)"
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset robustness
```

A reduced example is bundled. For the full CPU suite on Linux, use Python 3.10+ with NumPy and run the following from this checkout.

```bash
bash examples/robustness-night.sh plan
bash examples/robustness-night.sh bench
GEMTRACE_JOBS=8 bash examples/robustness-night.sh start
bash examples/robustness-night.sh status
bash examples/robustness-night.sh view
```

The detached worker runs through automatic replay. Closing the viewer leaves it running. Use `start --hours 8` for a soft time limit, then repeat `start` to resume. The night plan has an upper bound of 29,061,365,760 camera paths plus separate directional and literature probes. The time depends on your machine. See the [protocol, equations and recovery guide](docs/robustness.md) and [validation record](docs/validation-v0.25.0.md).

## Optical stability in v0.24.0

Open **Stability** to compare common and native detectors, see uncertainty across independent high-sample references, check whether a design clears all three feasibility limits and change the weights on WLR, forward spread, fire and motion. Select a design to load its geometry into the renderer.

```bash
make -j"$(nproc)"
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset stability
```

For an unattended run on Linux use Python 3.10+ with NumPy. The full profile covers up to 23.79 billion camera paths. Start it from the project root.

```bash
bash examples/stability-work.sh plan
bash examples/stability-work.sh bench
bash examples/stability-work.sh start
bash examples/stability-work.sh status
bash examples/stability-work.sh view
```

The viewer monitors a separately launched worker. Closing it leaves that worker running. The launcher rechecks completed captures on resume and automatically verifies final results. The [protocol and recovery guide](docs/stability.md) covers the smaller profiles, time limits, assumptions, equations and data files. The [validation record](docs/validation-v0.24.0.md) distinguishes completed tests from the full campaign.

## Fire lab in v0.23.0

Explore how **lighting**, **spatial versus spectral allocation**, **sampling designs** and **deep convergence** affect scene fire. The Fire lab also tests whether lower-half preferences survive a shared 40–85% interval, independent restarts and confirmation with fresh rays.

```bash
make -j"$(nproc)"
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset fire-lab
```

Use **Release results** to switch between the workflow check, a lower-half pilot and the high-sample OEC check. The live comparison changes one specimen under matched lighting and path budgets. The full night profile uses CPU double, Python 3.10+ and NumPy.

```bash
bash examples/fire-night.sh bench
bash examples/fire-night.sh run
```

See the [protocol, equations and overnight commands](docs/fire-lab.md) and [what was actually validated](docs/validation-v0.23.0.md). Use `--fire-results results/fire-night` with the viewer to follow your own run.

## Trans pride sapphire

An emerald cut with sky-blue ends, two pink bands and a pale core. The colour
zones sit inside the stone. Refraction and internal reflection carry pieces of
each band across the step facets. Start the viewer or render the matching
600 × 810 portrait from the project root.

```bash
make -j"$(nproc)"
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset trans-sapphire
```

```bash
bash examples/trans-sapphire.sh
SILK=0 SPP=128 bash examples/trans-sapphire.sh renders/local/clear.png
```

The [portrait recipe](examples/trans-sapphire.sh) defaults to 512 samples per
pixel. The viewer uses a square frame and faster previews. In **The stone**,
set **Rutile silk** to 0 for a clear centre, 0.24 for fine needles or 0.80 for a
stronger sheen. Try **Colour zoning** off to see the same inclusions in uniform
pink sapphire. Orbit to catch the light. **Axis elevation** tilts the crystal
and its silk together. The bands stay aligned with the long axis of the cut.

This is a creative CPU double render. `--zoning trans` integrates the fraction
of each internal segment in the five softened bands. Only the pink regions use
the [digitized chromium absorption](data/pleochroism/README.md). An illustrative
long-wavelength absorber creates the blue, and the centre is clear sapphire
with extra haze when silk is enabled. The transmission chart covers pink only.
`--background backlit` gives uniaxial scenes bright surroundings behind the
gem and a charcoal camera matte outside its silhouette.

`--silk` ranges from 0 to 3 and scales optical depth. Bundles of short needles
in three layers follow [the three basal directions of rutile in corundum](https://www.ruby-sapphire.com.lotusgemology.com/images/pdf/Chitty-2009-Tunduru%20Thesis.pdf#page=12).
A fixed geometry seed keeps them in place. Their sheen uses a depolarized
single-scattering approximation to the external lighting. It omits diffraction,
multiple scattering and a full rutile interface calculation. The colour and
silk strength are illustrative. Render reports mark these scenes as uncalibrated,
and the viewer excludes them from optical studies.

## Uniaxial pleochroism in v0.22.0

See how the same cut changes colour as the crystal axis rotates. Launch either
of the two presets after building the CPU executable.

```bash
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset pink-sapphire
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset tourmaline
```

Under **The stone**, switch between **Across** and **Table normal**. The
0° analyzer makes the change easier to see. Set **Pleochroism** to **Off**
to compare the same axis using one absorption spectrum for both paths. The
1 mm tourmaline uses a strongly absorbing overgrowth. The 6.5 mm sapphire
uses a synthetic chromium-bearing sample. Existing blue sapphire and ruby
scenes retain their original colour models.

See the [transport and viewer guide](docs/pleochroism.md), [source spectra](data/pleochroism/README.md)
and [validation results](docs/validation-v0.22.0.md). Run `python3 tools/compare_axes.py`
for six matched renders and `python3 tools/plot_axes.py` for the optional figure.

## Sampling and design decisions in v0.17.0 through v0.21.0

The five experiments cover nonlinear estimator error, threshold sensitivity, matched searches, independent Pareto audits and equal-cost adaptive sampling. The combined results include a fresh replication of the sampling comparison. See [validation and limitations](docs/validation-v0.21.0.md).

Open **Decisions** to examine how a finite ray budget changes an optical estimate and the choice of geometry. The [study guide](docs/decisions.md) describes the experiments, raw data and limits of inference. Start the precomputed explorer without installing scientific Python packages.

```bash
make -j"$(nproc)"
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset decisions
```

Export the visible comparison as CSV or send a saved geometry to Measure. To generate your own data, install NumPy and SciPy and run `python3 -m tools.research.decisions --profile smoke --output results/check`. Each run creates a standalone HTML report.

## Spatial, angular and spectral convergence in v0.16.0

Open **Resolution** to see how brightness, fire, extinction and facet motion change with pixel size, view spacing and spectral sampling. Compare both cuts under three lights, try equal ray budgets on a common detector, inspect wavelength-only jitter or replay a 33-view arc. The local viewer can trace a fresh pair on the CPU. The saved charts and previews work without NumPy.

```bash
make -j"$(nproc)"
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset refinement
```

The [study guide](docs/refinement.md) includes equations, data formats and reproduction commands. The [validation results](docs/validation-v0.16.0.md) cover 540 fresh arcs and a separate check against archived fields at 8,192 paths per pixel. See [installation](docs/installation.md) for patching an existing checkout or rebuilding the HIP executable.

## Spectral sampling uncertainty in v0.15.0

Open **Convergence** to compare sampling error, stationary controls, nonlinear estimator gaps, finite reference sensitivity and 12 independent optimization blocks. **Run stationary test** traces three fresh exposures of the selected stone on the CPU. All the other panels use saved data.

```bash
make -j4
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset convergence
```

[Study design, commands and mathematical definitions](docs/convergence.md) · [Results and validation](docs/validation-v0.15.0.md). The archived v0.14.0 design study remains available under **Research**.

## Robust optical design in v0.14.0

The [research tools](docs/research.md) compare a full factorial grid, random search and constrained NSGA-II on paired fabrication and lighting scenarios. [Study results](docs/validation-v0.14.0.md) cover two brilliant families, independent feasibility tests, numerical repeatability and sensitivity to resolution.

```bash
make -j4
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset research
```

The viewer reads the complete eight-design summary without scientific Python packages. Running a new study requires the CPU double renderer. For statistical analysis and linear camera comparisons install NumPy and SciPy. See the [annotated reading order](docs/reading.md).

## Experimental optics in v0.13.0

Start the viewer in **Experiments** or use the **Experiments ↗** link beside the renderer’s study controls.

```bash
make -j"$(nproc)"
python3 tools/viewer.py --port 0 --preset experiments
```

Start with RD22. Its measured centre is much darker than the model predicts. Adjust the four illumination levels, trace a new wavelength or a different cut, and export the radial profile. Load a face-up photo to compare your own stone locally. The other panels compare reflected spot positions, refractive indices and colour at four apertures.

On 18 test diamonds the four-zone model reduces mean profile error by 6.4% compared with the mean calibration profile. The rank correlation for whole-disk brightness is only 0.218. These observations are relative measurements of a printed photograph. Keep using the existing numerical objectives for cut searches.

Try `python3 tools/viewer.py --port 0 --preset tungsten-6h` for a second experiment. Switch **Crystal birefringence** off and on to isolate ordinary and extraordinary transport. The optional 6H model lowers phase-index error by 81% on 20 published comparison values. The original moissanite preset is unchanged.

Read the [experimental methods, data and limitations](docs/validation-v0.13.0.md) and the [paper comparison guide](docs/figures.md).

## Literature and photographs

Open the **Literature** workspace and click **Run benchmarks**.

```bash
make -j"$(nproc)"
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset paper-aperture
```

Compare f/10 through f/40 under a simulated pinhole dome. The predicted colour grows with f-number but exceeds the saturation in Sasián’s photographs. Use `--preset paper-rd01` for the 28 measured GIA proportion sets. Ten include image measurements from GIA Fig. 1. The printed WLR and DCLR targets are numerical calculations.

The revised dispersion model traces a close wavelength pair through finite facets. **Spread model** switches between a scale calibrated on Fig. 19, the index ratio and v0.11. The revised streak estimator uses flux-dependent width. Try measuring lower halves to the culet vertex as a sensitivity check. The native cut and optimizer retain the centre definition. The [numerical and photographic checks](docs/figures.md) explain the improvement, the open-culet residual and the limits of the camera comparison.

## Four objectives

**Optimize** searches for a balance of diffuse weighted light return (WLR), forward dispersion above 6.4 mm, scene fire and facet motion. Use **Customize the four weights** to change priorities. Compare the grid and higher-sample Pareto frontiers, then **Inspect in Measure** to play the selected design through a finer arc.

```bash
make -j"$(nproc)"
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset multi-oec
```

Use `multi-round` for the modern brilliant. Skip the search with `multi-oec-view` or `multi-round-view` to measure a refined winner at 42 panes. The [optimization guide](docs/optimization.md) explains the score, floors and sampling. The [matched study](docs/validation-v0.12.0.md) reports fresh views, tolerance checks and sensitivity to dropping the forward objective.

The [paper comparisons](docs/figures.md) include seven GIA curves and Sasián’s primary maps. The optimizer uses the Fig. 19 calibration. Check the index-only comparison before interpreting a small lead. All four objectives are numerical preferences. None supplies a laboratory cut grade.

## Literature methods introduced in v0.10.0

**Literature** runs three published optical experiments on a clear diamond. Compare GIA weighted light return, an explicitly approximate point-source DCLR calculation, and Sasián primary ASET, forward and reverse dispersion and source scans. Scrub the tilt series or export the JSON, CSV and map PNGs. The calculations use CPU double precision in either executable.

```bash
make -j"$(nproc)"
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset paper-oec
```

Click **Run benchmarks**. Switch between **Refined OEC**, **Refined brilliant**, **GIA reference** and **Sasián · Tolkowsky** in the same tab. The other start presets are `paper-round`, `paper-gia` and `paper-sasian`. For a numerical test without the viewer, run `./build/gemtrace literature --profile gia --samples 524288 --output results/gia.json`.

The [methods](docs/literature.md) explain the different illuminations, geometry and limits. The [v0.10.0 results](docs/validation-v0.10.0.md) compare paper values, record mismatches and repeat the matched searches. Use `tools/reproduce.py` to run the paper tests and `tools/rocking_report.py --papers` to include the optical atlas in a portable report.

## Multi-angle studies in v0.9.0

Rock one stone under several lights or optimize two cut families on the same viewing schedule. **Measure** plays the rendered panes, shows which facets brighten and dim, and exports a numbered diagram with facet planes. **Optimize** can rank changes between adjacent views, give the weakest angle more weight and enforce limits in every pane. **Maps** adds a simulated ASET view and a local comparison with a photographed stone.

```bash
python3 tools/viewer.py --port 0 --preset rock-oec
python3 tools/viewer.py --port 0 --preset rock-round
```

For the final designs directly in **Measure**, pass `--preset rock-oec-view` or `--preset rock-round-view`. Choose **Optimize cut** in each search viewer. Select **Inspect in Measure**, then **Measure cut** to replay the selected design. For a smaller search, try `rock-oec-local` or `rock-round-local`. The [rocking guide](docs/rocking.md) covers motion metrics, observer shadow, tolerance tests and cutter exports. The [matched experiment](docs/validation-v0.9.0.md) records both grids, the reference cuts, a second yaw and validation results.

## Single-view OEC presets

Search five dimensions of a brilliant cut, including culet and lower half length. Limit dark area and direct windowing while maximizing fire. From the project folder, try one of these viewer presets.

```bash
python3 tools/viewer.py --port 0 --preset oec-fire
python3 tools/viewer.py --port 0 --preset oec-refine
python3 tools/viewer.py --port 0 --preset oec-finalist
python3 tools/viewer.py --port 0 --preset oec-open
```

The first two open **Optimize** with 243 cuts each. Click **Optimize cut** to start. The other two open **Measure** with the refined candidate or the brighter 6% culet alternative at 256 × 256 and 512 spp. Click **Measure cut** for an independent measurement. See the [OEC experiment](docs/optimization.md#old-european-fire-experiment) and [validation results](docs/validation-v0.8.1.md).

## Maps and fluorescence searches

The **Maps** tab produces four full-resolution images from one set of CPU rays. Switch between internal return, direct windowing, ASET and artistic trans pride lighting. Try the original open-culet side view with `python3 tools/viewer.py --port 0 --preset pride-side`. Choose 1024 × 1024 and 64 rays per pixel to trace 67,108,864 primary rays. See the [map guide](docs/performance.md#single-view-maps).

For a fluorescence-aware cut search, run `python3 tools/viewer.py --port 0 --preset glow` and choose **Optimize cut**. This preset maximizes added luminance with a minimum 65% passive light return and a maximum 10 percentage point loss of contrast. Try `--preset lift` to favour the darkest facets. See [fluorescence objectives](docs/optimization.md#fluorescence-objectives) and the [release tests](docs/validation-v0.8.0.md).

## Diamond fluorescence

Choose **Diamond fluorescence → N3 · blue emission** under **The stone**.
Try **Mixed light** and **UV only**. Move **Quenching** to 100% to extinguish
emission without removing UV absorption. **Measure cut** compares the same
facets with the UV lamp off and on and isolates the blue light.

```bash
./build/gemtrace analyze --cut old-european --material diamond \
    --fluorescence n3 --uv-power .25 --light soft-window --background dark \
    --light-size 1.1 --light-rotation 20 --light-fill .25 --exposure .4 \
    --width 160 --spp 192 --output renders/local/fluorescence.json
```

The optional [N3 model](docs/fluorescence.md) uses a diffuse 365 nm lamp,
averages excitation over the volume and traces visible emission through
the facets on CPU or HIP. The coefficients are illustrative. Fluorescence
is off by default. The directional return constraint excludes generated light.

## Optical performance and cut optimization

Open **Measure** in the viewer or run `./build/gemtrace analyze --cut round --material diamond --output analysis.json`. Compare matched spectral renders, inspect directional return and window maps, and check five viewing angles. See [measures and limitations](docs/performance.md).

Open **Optimize** to vary table ratio, crown and pavilion angles, culet ratio and lower half length. Compare scores, trade-offs and maps against the starting cut. Apply a design, undo it, or export the candidate table. A CLI search such as `./build/gemtrace optimize --cut emerald --material sapphire --objective window --output search.json` uses the same engine. See the [optimizer guide](docs/optimization.md).

To maximize fire while preserving internal light return, choose **Maximum fire** and enter **65** under **Min. light return · %**. The CLI takes a fraction. For an Old European cut with a large open culet, try this search.

```bash
./build/gemtrace optimize --cut old-european --material diamond --culet .12 \
    --light stripboxes --light-size .8 --light-fill .25 --light-rotation 20 \
    --background dark --yaw 0 --exposure .7 --table-span .04 --crown-span 3 \
    --pavilion-span 2 --objective fire --min-return .65 --output renders/local/fire.json
```

See the [upgrade guide](docs/installation.md#update-an-existing-v0210-working-tree) to upgrade an existing v0.21.0 checkout. The full release includes the earlier HIP boundary fix.

## Build and launch

### Linux: the tested route

Requirements: a C++20 compiler, Make, and Python 3.10 or newer for the installer
and viewer. Install the downloaded archive into **`~/projects/dev/GemTrace`**:

```bash
gemtrace_stage="$(mktemp -d -t gemtrace-release-XXXXXX)"
unzip ~/Downloads/GemTrace-v0.22.0.zip -d "$gemtrace_stage"
python3 "$gemtrace_stage/GemTrace/tools/install.py"

cd ~/projects/dev/GemTrace
make test
python3 tools/viewer.py
```

The installer builds the project and preserves an existing destination as a
dated sibling backup, including its local edits, Git history and renders. It
does not merge the old tree into the new release. It leaves the download and
extracted source intact. See [installation.md](docs/installation.md) for custom
destinations, in-place builds and failure recovery.

When working directly in an existing source checkout, `make -j"$(nproc)"` builds
the executable without installing or relocating anything.

The viewer opens a local page with Soft window, D65 illumination and a light
surround. Change material, cut, lighting, source/camera filters, or dimensions;
drag to orbit; use **Render final** to increase quality. Preview renders remain
separate from final renders and offer 24, 64, 128 or 256 samples/pixel (default
64). Keep the terminal open while using the viewer; `Ctrl+C` stops
the server. Download the image or metadata before closing it, because the viewer
uses temporary working files.

### AMD RX 9070 / Navi 48

Follow [gpu-setup.md](docs/gpu-setup.md) to install the matching HIP SDK on
Ubuntu 26.04.1 and check driver/device access. The diagnostic is read-only:

```bash
python3 tools/gpu_doctor.py
```

Once the matching SDK is available:

```bash
export ROCM_PATH=/opt/rocm/core-10.1
export PATH="$ROCM_PATH/bin:$PATH"
make hip HIPCC="$ROCM_PATH/bin/hipcc" GPU_ARCH=gfx1201 -j"$(nproc)"
./build-hip/gemtrace devices
make gpu-check HIPCC="$ROCM_PATH/bin/hipcc" GPU_ARCH=gfx1201
python3 tools/benchmark_gpu.py --device auto
python3 tools/viewer.py --binary build-hip/gemtrace
```

The viewer's **Automatic** setting prefers a discrete GPU; the CLI defaults
to the CPU unless `--backend hip` or `--backend auto` is supplied. The discrete
Navi 48 and integrated Raphael adapter are separate devices. Check the name,
architecture and PCI address in `devices` rather than assuming device 0 is the
card you want. The completed image's metadata always records the actual backend.

GPU **float** transport is the performance mode; GPU **double** supports
numerical comparison with the CPU double reference. Both retain double film
accumulation and double wavelength/custom-knot addressing. All spectral and
isotropic polarization features remain available. The experimental uniaxial
crystal mode requires **CPU double**; it is available from either executable
through explicit CPU selection or disclosed automatic routing. This is HIP
compute with software BVH traversal; hardware ray-tracing units are not yet used.

The user has confirmed **v0.3.1 native validation on the RX 9070**, including
zero medium errors in the 16,777,216-path float scene. Their completed benchmark
reported median render times of 4.114139 s for CPU double, 6.171702 s for HIP
double and 2.240045 s for HIP float: a measured 1.837× CPU/HIP-float ratio on
that workload. These are user-reported v0.3.1 measurements, not predictions for
other scenes or the new lighting. The v0.22.0 build environment has no GPU.
Run `make gpu-check` on the target machine to validate the device path,
including optical measurements and search. See
[release validation](docs/validation-v0.22.0.md), [gpu-backend.md](docs/gpu-backend.md),
[gpu-numerics.md](docs/gpu-numerics.md), and
[gpu-benchmark.md](docs/gpu-benchmark.md) for architecture and validation scope.

### CMake

```bash
cmake -S . -B build-cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build-cmake --parallel
ctest --test-dir build-cmake --output-on-failure
python3 tools/viewer.py --binary build-cmake/gemtrace
```

For Visual Studio on Windows, open this directory as a CMake project, or use a
Developer PowerShell:

```powershell
cmake -S . -B build-vs
cmake --build build-vs --config Release --parallel
ctest --test-dir build-vs -C Release --output-on-failure
py tools/viewer.py --binary build-vs/Release/gemtrace.exe
```

The Make build does not require CMake. Linux build validation and the scope of
compiler/platform checks are recorded in [validation.md](docs/validation.md).
Visual Studio and macOS were not executed in this release environment.

## First renders

An emerald-cut blue sapphire:

```bash
./build/gemtrace render \
  --cut emerald --material sapphire \
  --width 640 --height 640 --spp 1024 --threads 8 \
  --output renders/local/sapphire.png --linear
```

A yellow radiant-style diamond:

```bash
./build/gemtrace render \
  --cut radiant --material yellow-diamond \
  --diameter 6.5 --ratio 1.35 \
  --width 640 --height 640 --spp 1024 --threads 8 \
  --output renders/local/yellow-radiant.png
```

An old-European-style clear diamond:

```bash
./build/gemtrace render \
  --cut old-european --material diamond \
  --light warm --yaw 15 --elevation 70 \
  --spp 1024 --output renders/local/old-european.png
```

Each render writes a PNG and JSON sidecar containing the geometry, optical
preset, source spectrum and white point, camera, seed, settings, runtime and
path counts. `--linear` also saves unclipped floating-point linear sRGB as PFM
in beauty mode, or raw diagnostic values in other modes. The beauty PNG applies exposure, luminance
Reinhard tone mapping, gamut clipping, and the sRGB transfer curve. Numerical
image comparisons should use the PFM rather than the displayed PNG.

`--spp` counts **wavelength paths per pixel**. Groups of up to eight wavelengths
share camera and branch random numbers, while tracing separate dispersive
trajectories. This reduces chromatic noise but means camera samples are fewer
than wavelength paths. Try 128 for a quick experiment, 512–1024 for comparison
images, and 2048–4096 for cleaner close inspection. These are starting points;
small bright light sources and complex internal paths need more samples.

## Cuts and geometric controls

| CLI name | Construction | Selected defaults |
| --- | --- | --- |
| `round` | Eightfold brilliant, flat stars/mains/girdle facets | table 0.58; crown 34.5°; pavilion 40.75°; lower half 0.70 |
| `old-european` | Brilliant family with shorter lower-girdle facets | table 0.43; crown 40°; pavilion 41°; culet 0.07; lower half 0.54 |
| `emerald` | Clipped rectangle, three crown and pavilion steps | table 0.64; crown reference 32°; pavilion reference 43° |
| `cushion` | Rounded rectangular brilliant-style construction | table 0.55; length/width 1.35 |
| `radiant` | Clipped, squarer brilliant-style construction | table 0.62; length/width 1.35 |
| `oval` | Elongated rounded brilliant | table 0.58; length/width 1.45 |
| `pear` | Asymmetric brilliant, pointed end toward +Z | table 0.58; length/width 1.50 |
| `marquise` | Two-pointed elongated brilliant | table 0.58; length/width 1.80 |
| `asscher` | Square clipped step cut | table 0.64; corner 0.30; ratio fixed at 1 |
| `baguette` | Unclipped rectangular step cut | table 0.64; length/width 2.00 |
| `trillion` | Clipped triangular modified brilliant | table 0.58; length/width 0.90; corner 0.10 |

All cuts are **idealized parameterized models**, with individual planar optical
facets. The round example has 58 crown/pavilion/culet facets plus 16 girdle
facets. The renderer's triangle count is larger because a polygon facet is
triangulated for intersection without changing its surface normal.

Geometry is in **mm**, Y points toward the table, and X is width. `--diameter`
sets X width; `--ratio` controls Z length divided by width for elongated cuts.
Round and old-European cuts remain circular; Asscher remains square. `--table`, `--girdle`, `--culet`, `--lower-half` (brilliant families)
and `--corner` are dimensionless construction ratios. A zero culet produces a
point. For nonround cuts, crown/pavilion controls are reference slopes, not the
angle of every facet. Extreme combinations may remove facets or be rejected.

Inspect or export a cut:

```bash
./build/gemtrace inspect --cut round --diameter 6.5 --material diamond
./build/gemtrace export --cut emerald --output examples/emerald.obj
./build/gemtrace render --mesh examples/emerald.obj --material grey-spinel \
  --output renders/local/imported.png
```

OBJ input must be one closed, convex solid in mm. Polygon faces must be planar
and convex, with consistent winding. A globally inverted solid is repaired;
mixed winding, openings, nonconvexity and degenerate faces are rejected.
Vertex normals are ignored so polished optical facets retain geometric normals.
See [geometry.md](docs/geometry.md) for importer details and
[cuts-v0.5.md](docs/cuts-v0.5.md) for the new constructions and parameter limits.

## Optical materials

| Presets | Refractive index | Absorption |
| --- | --- | --- |
| `diamond`, `yellow-diamond`, `blue-diamond` | Turri 2017 diamond Sellmeier relation | Clear or illustrative coloured bands |
| `sapphire`, `ruby` | Retained Malitson 1962 scalar curve; paired Malitson–Dodge crystal curves | Illustrative coloured bands |
| `pink-sapphire` | Corundum scalar and crystal curves as above | Digitized perpendicular and parallel Cr absorption |
| `tourmaline` | Constant 1.64 / 1.62 elbaite proxy from a different specimen | Digitized Rosina OGR spectra |
| `clear-spinel`, `pink-spinel`, `grey-spinel` | Explicitly approximate Cauchy relation | Clear or illustrative coloured bands |
| `fused-silica` | Malitson 1965 fused-silica Sellmeier relation | Clear reference material |
| `quartz`, `amethyst`, `citrine`, `smoky-quartz` | Ghosh ordinary/extraordinary quartz pair | Clear or illustrative coloured bands |
| `calcite` | Ghosh ordinary/extraordinary calcite pair | Clear birefringence reference |
| `moissanite-6h` | Powell’s 6H prism equations, extrapolated beyond 435.8–650.9 nm | Clear |
| `moissanite`, `zircon` | Illustrative Cauchy pairs | Clear |
| `emerald`, `aquamarine` | Illustrative beryl Cauchy pair | Illustrative coloured bands |
| `peridot`, `garnet` | Illustrative scalar Cauchy curves | Illustrative coloured bands |

Fourteen presets support uniaxial transport. Only `pink-sapphire` and
`tourmaline` enable it by default in the CLI and viewer. Their paired spectra
are digitized estimates for individual samples. Other coloured presets use
illustrative absorption. Peridot uses an isotropic proxy for a biaxial
material. Optical activity is omitted. Exact coefficients, provenance, density choices and new colour
bands are in [materials-v0.5.md](docs/materials-v0.5.md).

The tracer integrates 380–780 nm. Inside the stone, it applies
`T = exp(-absorption_per_mm * distance_mm)` to each ray segment. A larger stone
therefore changes the colour through longer optical paths; it is not merely a
resized image. Index and absorption are separate inputs. Use
`--dispersion-scale 0` to freeze each index at its 550 nm value while preserving
wavelength-dependent absorption; `--absorption-scale 0` removes bulk absorption
while retaining the material's refractive index.

### Custom measured spectra

```csv
wavelength_nm,n,absorption_per_mm
380,1.80,0.10
580,1.76,0.25
780,1.74,0.05
```

This example and the supplied sample table are **synthetic**. Replace the values
with measured data covering the full visible interval:

```bash
./build/gemtrace render \
  --cut emerald --material-csv examples/custom-material.csv \
  --output renders/local/custom.png
./build/gemtrace spectrum --material sapphire --output renders/local/sapphire.csv
./build/gemtrace materials
```

CSV index and absorption are linearly interpolated at the actual sampled
wavelength, with no extrapolation. The parser rejects nonfinite numbers,
duplicate/out-of-order wavelengths, incomplete coverage, index below 1 and
negative absorption. For an absorption coefficient in cm⁻¹, divide by 10 to
obtain mm⁻¹. For base-10 absorbance A over d mm, use `ln(10)*A/d` after accounting
for interface reflection and other losses in the measurement.

See [physics.md](docs/physics.md) for equations, coefficients, provenance and
colour limitations.

## Lighting and diagnostics

| Setting | Meaning |
| --- | --- |
| `soft-window` | Broad feathered key, weaker strip/rim sources and ambient fill; D65 |
| `light-tent` | Broad surround and three low-contrast panels, with a small camera-facing dark opening; D65 |
| `stripboxes` | Two tall, narrow sources for defined facet highlights; D65 |
| `dark-field` | Camera-opposite annular source with a dark central field; D65 |
| `studio` | Original four sharp-edged analytic panels; CIE D65 by default |
| `daylight` | Broad sky-like field and a small bright source; CIE D65 by default |
| `warm` | Studio geometry; CIE A by default |
| `office` | Studio geometry with a synthetic blue-pump/phosphor spectrum |
| `uniform` | Equal-energy, direction-independent field for transport tests |

Start with `soft-window` for a balanced studio appearance. `light-tent` reduces
contrast and can look intentionally flat; `stripboxes` emphasizes facet shape
and can retain stronger coloured flashes. Each setup models illumination at
infinity, not physical lamps or a receiving floor. Existing CLI defaults remain
`studio` and a dark surround; the viewer deliberately starts with the new setup.

| Control | Default | Range and effect |
| --- | --- | --- |
| `--light-size` | `1` | `0.25–4`; scales source tangent-plane half extents |
| `--light-fill` | `1` | `0–4`; multiplies ambient illumination, not source peaks |
| `--light-rotation` | `0` | `−3600–3600` degrees about the gemstone's vertical Y axis |
| `--light-softness` | `auto` | `auto` or `0–1`; inward edge feathering, with fixed outer support |

Auto softness resolves to 0.45 for Soft window, 0.55 for Light tent, 0.30 for
Stripboxes, 0.25 for Dark field and 0 for the original presets. Enlarging a source increases its
angular area at fixed radiance; more feathering reduces integrated light at
fixed peak. Exposure remains a separate display control. All four requested
lighting controls are recorded in JSON sidecars. See [lighting.md](docs/lighting.md)
for exact conventions, preset construction and suggested experiments.

Dark field uses a 35° inner angular radius and a 65° outer radius at size 1.
Changing size adjusts the outer radius while preserving the dark centre. Use
`--background dark` or `--light-fill 0` for zero ambient pedestal. Its symmetric
ring ignores rotation. It is an analytic far-field source, without a microscope
condenser, inclusions or scattering; see
[darkfield-polarizers.md](docs/darkfield-polarizers.md).

```bash
./build-hip/gemtrace render --backend hip --precision float --device auto \
  --cut round --material diamond --light soft-window --illuminant d65 \
  --background light --light-size 1.3 --light-fill 1.2 \
  --light-softness auto --light-rotation 20 --elevation 35 \
  --width 512 --height 512 --spp 1024 --max-depth 192 --linear \
  --output renders/local/diamond-soft-window.png
```

More samples reduce Monte Carlo speckle. Physical dispersion can still produce
stable coloured regions, particularly near source edges and in small virtual
facets; reducing noise does not remove that optical effect.

Spatial light arrangement and spectral power are independent. `--illuminant`
overrides the default with `d65`, `d50`, `a`, `e`, `blackbody` or `office`.
`--illuminant auto` follows the table above. For a blackbody, `--temperature`
accepts 500–100000 K. D65 is the official standard table; the geometric daylight
environment remains an analytic setup. Office remains a synthetic spectrum.

Source spectra are normalized to equal photopic reference brightness over
380–780 nm. White balance remains fixed in the XYZ→sRGB conversion. The
`--background` option changes actual environment illumination (the lower
hemisphere in the original rigs; a small ambient pedestal for dark field),
so it changes both the backdrop and light transmitted through the stone.

```bash
./build/gemtrace render --cut emerald --material sapphire --illuminant d50 \
  --output renders/local/sapphire-d50.png
./build/gemtrace render --illuminant blackbody --temperature 3200 \
  --output renders/local/diamond-3200K.png
./build/gemtrace illuminants
./build/gemtrace illuminant --illuminant d65 --output renders/local/d65.csv
```

Custom sources use `--illuminant-csv source.csv` with the exact header
`wavelength_nm,relative_power`. Values represent relative energy per wavelength
interval, with finite nonnegative powers and strictly increasing wavelengths
covering the full simulation band. Original knots are preserved during rendering
and custom CSV export. See [colorimetry.md](docs/colorimetry.md) for normalization,
white points, narrow-line sampling and CIE data attribution.

![Same sapphire model under three source spectra](renders/GemTrace-v0.2-illuminants.png)

### Source polarizer and camera analyzer

Polarization is **on by default**. Every wavelength follows a full Stokes/Mueller
path, including s/p-selective Fresnel amplitudes, incidence-plane rotations and
complex phase shifts under total internal reflection. `--analyzer 0`, `45`,
`90`, or another finite angle within ±3600° places an ideal linear polarizer in front
of the camera; `--analyzer none` removes it. The reference angle follows the
camera's projected horizontal axis.

`--source-polarizer 0`, `45`, `90` or another angle within ±3600° adds an ideal linear filter
to incident illumination. `none` disables it. It removes half the unpolarized
source power, with no hidden compensation. Its camera-relative pass axis is
projected transverse to every incoming ray. A pair of parallel/crossed global
settings need not act identically on every facet after refraction, reflection
and frame rotation.

```bash
./build/gemtrace render --cut round --material diamond --analyzer 0 \
  --spp 1024 --linear --output renders/local/diamond-analyzer-0.png
./build/gemtrace render --cut round --material diamond --analyzer 90 \
  --spp 1024 --linear --output renders/local/diamond-analyzer-90.png
./build-hip/gemtrace render --backend hip --precision float \
  --cut asscher --material ruby --light soft-window --illuminant d65 \
  --source-polarizer 0 --analyzer 90 --spp 1024 --max-depth 192 \
  --output renders/local/ruby-crossed.png --linear
```

At fixed sampling settings, two perpendicular analyzer images add to the
unfiltered image **in linear radiance**, before tone mapping, for the isotropic
transport path's paired samples. The crystal path has the same expectation but
uses different sampled camera channels, so finite images need not add exactly.
An unpolarized
background loses half its intensity through an ideal analyzer. Polarization
filters can redistribute contrast among facets; they do not uniformly remove
all reflections. Use `--polarization off` for a faster scalar Fresnel
approximation. Analyzer and polarization diagnostic modes require it to be on.
The source polarizer also requires polarization to remain on.
See [polarization.md](docs/polarization.md) for conventions and validation.

### Experimental crystal birefringence

Start with clear calcite to see a strong change in ray paths:

```bash
./build/gemtrace render --backend cpu --precision double \
  --cut asscher --material calcite --birefringence uniaxial \
  --optic-axis-yaw 45 --optic-axis-elevation 25 \
  --light dark-field --background dark --illuminant d65 \
  --width 256 --height 256 --spp 512 --max-depth 192 \
  --output renders/local/calcite-uniaxial.png --linear
```

The ordinary and extraordinary wavevectors obey tangential phase matching.
A complex Maxwell boundary solve matches tangential electric and magnetic
fields; geometric paths follow the Poynting direction, including extraordinary
walk-off. Reflection can convert between modes. The optic axis uses world
yaw/elevation, with +Y vertical and default axis yaw/elevation 0°/90°.

This is **incoherent geometric double refraction**. It does not simulate bulk
waveplate retardance, coherent recombination or thin-plate interference colours.
It also omits biaxial crystals, quartz optical activity and stress.
[Uniaxial pleochroism](docs/pleochroism.md) uses the field of each internal segment.
Only beauty rendering with polarization enabled is supported. Explicit HIP,
float or a specific GPU device is rejected; automatic selection reports CPU
double. JSON records the selected mode, principal indices, axis and executed
ordinary/extraordinary segments. See [birefringence.md](docs/birefringence.md).

Use `--birefringence off` for the existing isotropic approximation. Setting
`--dispersion-scale 0` freezes both principal indices separately and does not
remove their difference. A paired diagnostic spectrum can be exported with
`spectrum --material calcite --birefringence uniaxial`; its four-column output
is not accepted by the existing three-column isotropic material importer.

### Diagnostic modes

| Mode | Interpretation |
| --- | --- |
| `beauty` | Full visible spectral transport |
| `normals` | First-surface outward normals encoded as RGB |
| `leakage` | 550 nm directional proxy: red exits downward, green upward, blue is first-surface reflection |
| `pathlength` | Absorption-weighted mean internal distance among paths that enter and escape, at 550 nm |
| `dolp` | Degree of linear polarization at 550 nm: `hypot(Q,U)/I` |
| `docp` | Magnitude of circular polarization at 550 nm: `abs(V)/I` |

Leakage is an **exit-direction proxy**, not a gemological light-performance
grade or an integrated returned-power measurement. Path-length colour runs from
dark blue through teal to orange, saturating at twice the mesh bounding-box
diagonal. Absorption, finite sampling and path termination influence this
conditional diagnostic. Geometry-normal output bypasses transport. Polarization
degrees are computed after summing Stokes radiances, before any analyzer. The
PFM contains raw 0–1 degrees repeated in RGB; the PNG applies the sRGB transfer
curve, so its displayed grey value is not the numerical degree. Dark pixels
with zero intensity return zero. Non-beauty modes require `--analyzer none`.

```bash
./build/gemtrace render --cut round --mode leakage --spp 512 \
  --output renders/local/exit-directions.png
./build/gemtrace render --cut emerald --mode pathlength --spp 512 \
  --output renders/local/pathlength.png
./build/gemtrace render --cut round --mode dolp --spp 512 --linear \
  --output renders/local/linear-polarization.png
```

## Reproduce the examples and material plot

```bash
python3 tools/render_v05_examples.py --size 256 --spp 512 --threads 4
python3 tools/render_lighting_examples.py --size 256 --spp 1024 --threads 4
python3 tools/render_physics.py --size 256 --spp 512 --threads 8
python3 tools/plot_physics.py
python3 tools/render_examples.py --size 384 --spp 1024 --threads 8
python3 tools/contact_sheet.py
python3 tools/plot_materials.py --output renders/GemTrace-materials.png \
  --csv-output renders/GemTrace-materials.csv
```

Only the optional plot and contact-sheet scripts need Matplotlib (and NumPy for
the physics figure). The renderer, viewer, tests,
and example-render script do not. The plot is generated from material values
exported by the C++ executable, with no duplicate optical model in Python.
The six original `renders/gallery` scenes and `GemTrace-gallery.png` are retained
as labelled **v0.1** examples; running the example script again uses the new
renderer and its new source/polarization defaults. The v0.2 physics figures have
separate filenames, reproducible commands, linear outputs and JSON sidecars.
The new lighting script produces an independent directory containing actual
matched renders, a self-contained HTML comparison, linear PFM files, settings
and logs. It uses D65, a light surround, a 25° camera elevation and unchanged
dispersion/polarization across rigs. Use `--binary build-hip/gemtrace --backend
hip --precision float --device auto` to reproduce it on the GPU. Timing captions
identify the actual backend and are provenance, not a CPU/GPU benchmark.
The v0.5 example script runs CPU double throughout so it can compare scalar and
experimental crystal modes. It includes dark-field pairs, source/camera filter
comparisons, crystal-axis studies and all six new cut families, with raw outputs,
metadata and a self-contained HTML gallery. `--group lighting|filters|crystal|catalogue`
selects a smaller study.

## Structure

| Component | Main source | Responsibility |
| --- | --- | --- |
| Geometry | `src/geometry.cpp` | Cut construction, validation, OBJ, BVH |
| Materials | `src/material.cpp` | Index, absorption, CSV |
| Optical helpers | `src/spectrum.cpp` | Fresnel/Snell, observer, blackbody, display transfer |
| Illuminants | `src/illuminant.cpp` | Official CIE sources, custom spectra, exact tabulated integration |
| Polarization | `src/polarization.cpp` | Stokes/Mueller, complex Fresnel amplitudes, reference frames, analyzers |
| Source filter | `include/gemtrace/source_polarization.hpp` | Shared CPU/HIP ideal illumination polarizer |
| Crystal physics | `src/birefringence.cpp`, `src/renderer_crystal.cpp` | Maxwell boundaries and experimental uniaxial CPU transport |
| Lighting | `src/lighting.cpp`, `include/gemtrace/lighting.hpp` | Host-built source frames and shared CPU/HIP directional radiance |
| Transport | `src/renderer.cpp` | Camera, wavelength paths, workers, diagnostics |
| Optical metrics | `src/performance.cpp`, `src/camera.hpp` | Matched spectral passes, directional maps and tilt sweep |
| Single-view maps | `src/maps.cpp`, `src/probe.hpp` | Shared scalar rays for return, windowing and artistic lighting |
| Diamond fluorescence | `src/fluorescence.cpp` | Diffuse UV absorption, quenching and spectral emission |
| Cut optimization | `src/optimizer.cpp` | Grid construction, constraints, Pareto ranking and confirmation |
| Backend dispatch | `src/backend.cpp` | Explicit CPU/HIP selection and disclosed automatic fallback |
| GPU transport | `include/gemtrace/gpu_transport.hpp`, `src/renderer_hip.hip.cpp` | Flat scene buffers, shared float/double transport, real HIP dispatch |
| GPU numerical core | `include/gemtrace/gpu_core.hpp` | Device-compatible optics, RNG and stackless BVH traversal |
| Output | `src/image.cpp` | Dependency-free PNG and linear PFM |
| CLI | `src/main.cpp` | Settings, inspection, exports, reproducibility report |
| Viewer | `tools/viewer.py`, `tools/viewer.html` | Local controls and C++ render jobs |

Each pixel owns a reproducible random stream, so worker scheduling does not
change the image on the same build/platform. The first reflected branch is
evaluated directly because it immediately escapes a convex gemstone. The
isotropic transmitted path samples subsequent Fresnel events; eta-squared
radiance factors and eta-aware Russian roulette are retained. The experimental
crystal path uses reciprocal Maxwell-mode power weights. A finite depth cap remains a
potential truncation bias, reported separately from roulette in every sidecar.
Use a larger `--max-depth` if the reported truncation count is material to a
comparison. The original gallery script uses 160; lighting and physics
comparison scripts use 192. The interactive default is 96.

## Validation and next development

The nineteen `make test` host suites cover physics, geometry, transport, polarization,
colorimetry, lighting, GPU numerical core, shared GPU transport, backend dispatch, materials, source polarization, birefringence, pleochroism, fluorescence, performance, maps, rocking, literature and optimization.
These include analytic
slab transmission, a uniform-illumination energy check, geometry/BVH consistency,
scale/absorption covariance, deterministic threading, independent complex-field
checks, Brewster extinction, TIR retardance and standard source whites. See
[release validation](docs/validation-v0.22.0.md) for results, sample comparisons and device limitations.
`make test-hip` runs these host suites linked with the HIP backend;
`make gpu-check` separately requires real device execution and fails when a
GPU is unavailable. The latter is not replaced by portable host emulation.

The current scene contains one homogeneous, perfectly polished convex solid in
air. Further stages can add dichroism, surface
roughness, inclusions, multiple materials,
metal settings, and a caustic-capable integrator for a receiving surface. The
renderer currently has no receiving floor, bezel, prongs or
volume scattering. The new HIP compute backend can later be extended with
hardware ray traversal and more specialized scheduling after hardware profiling.

The original CIE tables, metadata and generated table header carry **CC BY-SA
4.0** attribution in [data/cie/README.md](data/cie/README.md). They are bundled
with the release and installed by the source installer; the CMake install route
also includes the CIE data and attribution under `share/gemtrace`.
