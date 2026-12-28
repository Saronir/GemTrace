# Changelog

## 0.16.0 — 2026-12-28 · Spatial, angular and spectral convergence

- Added the [resolution study](docs/refinement.md) with native and common detectors, nested angle grids, independently jittered wavelengths, linear-field pooling, equal camera path allocations and paired bootstrap intervals. Reproduce it with `python3 -m tools.research.refinement --profile study --output results/refinement` and `python3 -m tools.research.refine_analysis --data results/refinement`.
- Added **Resolution** to the viewer. Use `--preset refinement` for two-cut overlays, threshold checks, face-up sampling previews, rocking playback, CSV exports and fresh CPU pairs. The self-contained HTML supports disconnected analysis. The older **Convergence** and **Research** studies remain available.
- Extended native rocking analysis, optimization and their viewer controls through 33 odd views. The study compares both consecutive views and a fixed nominal 8° separation. Existing objective functions and literature limits are unchanged.
- Ran 540 fresh arcs for an old European cut and a modern brilliant under three lights, totalling 1,530,814,464 camera paths. At 24 × 24 and 128 paths per pixel, 17 versus 33 views passed 24 of 24 pointwise checks. At 32 paths per pixel, native 96 versus 192 pixels passed 15 of 24. At 24 × 24, 512 versus 2,048 paths passed every luminance check and no fire check.
- Rescored 16 archived 8,192-path runs with the new angle weights. Mean fire fell by another 8.4–11.9% from the 2,048-path comparison. The [results and limitations](docs/validation-v0.16.0.md) distinguish finite references from empirical measurements.
- Passed 18 native suites under Make and CTest, 107 Python tests and five browser workflows. Reconstructed native scores from XYZ, audited 1,044 curve rows, replayed the archived v0.15 analysis and checked the CPU release patch. Native HIP execution was unavailable.

## 0.15.0 — 2026-12-27 · Spectral sampling uncertainty and nonlinear optical performance estimators

- Added an optional independent wavelength seed for CPU double analysis and per-pixel linear XYZ export with facet labels. Existing stream selection remains the default.
- Added a [fixed-scene convergence study](docs/convergence.md) with 8–512 paths per pixel, paired wavelength draws, separate pools at 2,048 and 8,192 paths per pixel, stationary motion and null fire controls, and comparisons of averaging before and after scoring.
- Added paired, independently restarted grid, random and constrained NSGA-II comparisons with a locked design per method, fresh scenes and two spectral budgets at the same spatial resolution.
- Added **Convergence** to the viewer with interactive error margins, fitted rates, reference sensitivity, live three-exposure CPU tests, raw Y downloads, CSV export and an offline report.
- Completed the [numerical study and CPU validation](docs/validation-v0.15.0.md). The study evaluates numerical error at fixed resolution. No new physical measurements or native HIP tests were performed. Retained independent replay of the v0.14.0 study.

## 0.14.0 — 2026-12-27 · Robust multi-objective optical design

- Added a [fixed-budget research workflow](docs/research.md) for grid, random and constrained NSGA-II searches, tolerance and lighting draws, independent selection, lock and joint reliability testing.
- Added per-scene and per-view exports, raw report verification, paired inference, fixed-scene repeats, lighting stress, threshold sensitivity and an independent four-level decision comparison.
- Added the research viewer and offline reader with adjustable weights, joint limits, failure counts, paired contrasts and CSV export. Launch with `--preset research`.
- Added linear camera registration and comparison from arrays or GemTrace PFM predictions, including a synthetic dark and flat recovery case.
- Completed the [two-family numerical study](docs/validation-v0.14.0.md) and reran the published optical benchmarks. The working study covers 15,164 distinct renderer inputs, without new physical measurements or native HIP validation.
- Added an [annotated reading list](docs/reading.md) and [BibTeX](docs/references.bib).

## 0.13.0 — 2026-12-27 · Experimental optical validation

- Added **Experiments** to the viewer. Start with `--preset experiments` for measured and simulated radial brightness, registered dome spots, prism measurements and aperture photographs. The local version traces custom proportions. Both the live and offline versions support private in-browser photo alignment, recombining four light bands and CSV export.
- Added `literature --method camera`, with polarized face-up transport, a four-zone angular basis, a per-pixel energy check, explicit residuals, a preview and a CSV. The default literature study and all optimizer objectives retain their prior definitions.
- Added the opt-in `moissanite-6h` material, exact decimal wavelengths for `spectrum`, and `--preset tungsten-6h`. The 6H fit reduces mean absolute phase-index error from 0.003802 to 0.000707 on 20 comparison measurements. The original moissanite model remains available. The equations extrapolate beyond 435.8–650.9 nm.
- Compared 28 GIA Fig. 17 diamonds, fitting common illumination on ten. Mean profile error fell 6.4% against a pooled profile on the other 18. Whole-disk rank correlation remained weak at 0.218. The dome test matched 24 of 68 outer photo peaks within eight pixels. At f/20 and f/30 the scaled aperture model missed mean saturation by 6.05 percentage points, versus 1.47 for linear interpolation.
- Regenerated the GIA and Sasián comparisons and added six experimental and control pages. The [validation report](docs/validation-v0.13.0.md) distinguishes optical constants, printed photographs and numerical targets. Added reproducible extraction, registration, controls, baseline comparisons and sensitivity checks.
- The viewer now skips stale auto-detected binaries, preserving preference for a compatible HIP build and explicit `--binary` choices. Added a maximum bounce control.
- Verified 18 C++ tests in both build systems, 67 CLI/viewer checks, seven experimental tests, four existing browser scenarios, new desktop and mobile browser workflows, sanitizer runs, fixed-seed regressions and gfx1201 HIP compilation and host tests. Native GPU execution skipped with code 77 because the validation host had no HIP device.

## 0.12.0 — 2026-12-27 · Dispersion, streak visibility and real photographs

- Reworked forward and reverse dispersion using 519/521 nm rays through the same finite facets, with displacement at the eye plane and on the source sphere. The optimizer uses the Fig. 19 scale of 113. Added an independent diamond-index scale and retained the v0.11 endpoint method for comparison. Unpaired paths remain visible in the accounting.
- Replaced unit-width streaks with flux-dependent width and a common reference exposure for the DCLR proxy. Kept the legacy value and integral alongside it. Added optional 2920 K flare positions on a 203 mm dome and an f/10–40 spectral pinhole series.
- Added all 28 GIA Table 2 geometries, ten photo measurements, dispersion and lower-half conventions, aperture controls and downloads to **Literature**. Start with `paper-rd01` or `paper-aperture`. Expanded the viewer crown range down to 10° to accommodate RD27. Updated grid and refined cut presets. The offline report rescales stored candidates and compares rankings with photographed stones.
- Reran seven GIA traces, angular maps, the two 390-cell fire grids and the 28-stone calculation. Forward class agreement on Fig. 19 rises from 58.1% to 85.4% after calibration. Independent index scaling gives 63.7%. Wider-grid area errors and the reverse upper-bin error remain. Mean absolute Table 2 DCLR error falls from 0.478 to 0.118 on one reference scale.
- Investigated the large-culet discrepancy. The published centre definition still gives 8.07 percentage points of mean error. Measuring to the culet vertex changes the effective lower halves as the culet opens and reduces that figure to 0.60 points. This exploratory convention is opt-in. The native mesh and default definition are unchanged.
- Compared actual photos from GIA Fig. 1 and Sasián Figs. 48 and 50. The aperture simulation captures the direction of the effect and overpredicts saturation. Revised DCLR follows GIA’s calculated values better than v0.11 but ranks these ten spot photographs less closely. See [methods and residuals](docs/figures.md).
- Repeated the [OEC and brilliant study](docs/validation-v0.12.0.md) across 540 grid evaluations and 462 high-sample panes. The OEC leads under equal weights at both yaws, including when forward spread is removed. The brilliant leads on WLR. Negative culet perturbations are flagged separately from optical failures.
- Passed 18 C++ host tests with Make, CTest and a gfx1201 HIP build, 67 CLI and viewer tests, four Chromium flows, offline report checks and sanitizer smoke tests. The HIP runtime test skipped on a host without a GPU.

## 0.11.0 — 2026-12-27 · Four-objective cut search

- Added `--objective multi` for diffuse WLR, forward dispersion above 6.4 mm, scene fire and facet motion. Added individual `wlr` and `dispersion` presets, 15-component weights, independent WLR and spread floors, and separate Pareto flags for surviving grid cuts and confirmed cuts. The earlier weight formats remain available.
- Added `analyze --optics on`, per-angle spread measurements and WLR sampling errors. Search confirmations quadruple WLR paths and double map width. Reference optics run on the CPU in double precision for both CPU and HIP scenes.
- Added six viewer shortcuts for matched searches, refinements and final measurements. The viewer plots either WLR or internal return against a selected metric, exposes the new limits and both frontiers, and exports the measurements with both sampling passes. The offline study can re-rank saved candidates and omit the forward objective.
- Repeated [the OEC and brilliant comparison](docs/validation-v0.11.0.md) with 540 grid evaluations, 24 higher-sample checks, two starting yaws, three lights, two rocking axes and 48 one-variable perturbations. The OEC gains scene fire and forward spread at a cost in WLR.
- Added [seven GIA curve comparisons and Sasián map checks](docs/figures.md), including the 315-view Fig. 37 matrix. The literature workflow supports up to 21 frames per axis. WLR agrees more closely at the reference proportions than at very shallow crowns. The point-source fire proxy and forward spread both show material discrepancies.
- Extended C++ tests, command-line and viewer tests, browser automation and independent audits. Built the HIP executable for gfx1201 and tested the CPU fallback. No HIP device was available for native execution.

## 0.10.0 — 2026-12-27 · Diamond optics benchmarks

- Added `gemtrace literature` with GIA diffuse weighted light return, polarized Fresnel transport, eight independently shifted sample groups, sampling error and an energy budget.
- Added an overhead D65 beam simulation, wavelength-resolved virtual-facet streaks, a view at infinity and a DCLR proxy. The [methods](docs/literature.md) document the estimated streak area and visibility curve. Results use a GemTrace-specific scale.
- Added Sasián primary ASET, forward and reverse dispersion, radial and azimuthal scans, and one- or two-axis tilt series. Unpaired colour endpoints, unresolved primary paths and leakage are counted separately.
- Added 64-facet reference girdles, explicit star length and paper lower halves up to 95%. The native profile uses the same mesh as the renderer and optimizer.
- Added a **Literature** viewer tab with four presets, synchronized map playback, published reference values, CSV, JSON and PNG downloads. Both CPU and HIP builds run these studies on the CPU.
- Repeated the two matched searches and compared their winners under the three protocols. Added ten controlled lower-half trials, convergence checks, 390 face-up maps per layer and 210 cutter-line views per layer. The [results](docs/validation-v0.10.0.md) include numerical discrepancies and hardware limits.
- Added `tools/reproduce.py`, `tools/verify_papers.py` and optional `--papers` support in the offline study report. Updated Make and CMake tests, viewer integration tests and browser coverage.

## 0.9.0 — 2026-12-27 · Multi-angle optimization and motion

- Measure or optimize a common set of lighting rigs across one or two rocking arcs. Weight the weakest pane with `--risk`, enforce mean or per-pane limits with `--limit-scope` and track the worst window over the sweep and all panes. Fixed-view settings remain the default.
- Match visible physical facets between adjacent angles. Report relative luminance change, chromaticity shift and flash area. Added `motion` and `robust` objectives, an optional thirteenth weight, pane PNGs, signed change maps, CSV export and synchronized playback controls in Measure.
- Added a camera-following observer cone to visible lighting on CPU and HIP, adjustable by half-angle and opacity. The passive directional probe remains independent.
- Run one-dimension manufacturing sensitivity tests with `--tolerance-angle` and `--tolerance-ratio`. Measure and `export --output stone.svg` produce orthographic diagrams, plane and vertex CSVs and procedural OBJ meshes.
- Added ASET source-elevation maps, angular energy accounting and local photograph comparison with alignment controls. Maps now supports a selectable camera field of view.
- Added six presets for matched Old European and modern brilliant searches and playback, plus a reproducible [experiment](docs/validation-v0.9.0.md) and [rocking guide](docs/rocking.md). See `tools/compare_cuts.py` and `tools/rocking_report.py`.
- Expanded C++, CLI, viewer and browser tests. The gfx1201 build and host checks passed. Native GPU execution remains unverified on this host.

## 0.8.1 — 2026-12-27 · Old European cut optimization

- Added adjustable lower halves to round, Old European, cushion, radiant, oval, pear and marquise cuts. `--lower-half` moves the lower girdle facet junctions on the pavilion. The defaults preserve the previous geometry. Combinations that put the junction at or below the culet are rejected.
- Search the culet and lower halves independently with `--culet-span` and `--lower-half-span`. Both start locked. With all five axes active, three steps per axis cover 243 designs.
- Added `--max-extinction` and `--max-window` for every objective. The latter covers the current view and the five-view tilt sweep. Both limits apply on the grid and on recheck. The optimizer replaces failed challengers and reports no winner when no design qualifies.
- Integrated the new controls into the viewer, cut comparisons, apply and undo, maps, JSON and CSV. **Measure** now offers 256 × 256 at 512 spp. Set the seed in the viewer for repeat measurements.
- Added `oec-fire` and `oec-refine` to reproduce the two searches, plus `oec-finalist` and `oec-open` for the high-sampling comparisons. See the [experiment settings](docs/optimization.md#old-european-fire-experiment) and [results and validation](docs/validation-v0.8.1.md).

## 0.8.0 — 2026-12-27 · Fluorescence optimization and high-resolution maps

- **Maximum glow** ranks cuts by the added mean luminance from N3 emission. **Shadow lift** targets the change at the tenth percentile. Both compare each cut to its own UV-off reference. Use either objective with a minimum passive return and a maximum UV-induced contrast loss. Failed rechecks open a spot for the next challenger.
- **Optimize** compares UV-off, combined and emission-only images, plots glow or lift against return and exports the paired values in CSV and JSON. Custom searches can append two fluorescence weights to the original ten.
- **Maps** and `gemtrace maps` render light return, direct windowing and trans pride lighting in one threaded CPU pass. Choose up to 256 rays per pixel. The artistic lighting stays separate from optical metrics. **Measure** now exposes the directional sampling grid too.
- Launch the viewer with `--preset glow`, `lift`, `pride` or `pride-side`. The six earlier glow experiments are also available through `--preset`.
- Added [examples](docs/viewer.md#terminal-presets), [optimizer definitions](docs/optimization.md#fluorescence-objectives) and [release validation](docs/validation-v0.8.0.md).

### Included HIP boundary fix

- Resolved near-critical internal reflections in double precision before sampling the branch. The transmitted direction and polarization now use the same optical coefficients as the branch decision.
- With **Automatic** precision, HIP retraces a pixel in double precision on the same device if any of its float paths lose the medium. It preserves the original sample sequence and reports the retry. Explicit Float and Double remain strict. Unresolved errors still prevent saving.
- Added a side-on fluorescent Asscher regression, failed replay tests and 0° elevation Old European and Asscher scenes to `make gpu-check`. Use the built-in presets with the updated viewer.

## 0.7.0 — 2026-12-26 · Diamond fluorescence

- Added opt-in N3 blue fluorescence for colourless, yellow and blue diamonds in the CPU and HIP beauty renderers. A diffuse 365 nm lamp drives a volume-averaged source. The model accounts for UV reflection, competing absorption, photon yield, Stokes energy loss and visible reabsorption.
- Added **UV cut**, **Mixed light** and **UV only** in the viewer. Quenching can extinguish emission while the stone keeps absorbing UV. Extra visible extinction attenuates light in the stone independently.
- **Measure** now compares UV-off, combined and emission-only views at matched exposure and reports brightness, contrast, dark-area and colour changes. Render and study JSON record the lamp settings and power budget.
- Integrated the model into cut search and rechecks. The directional light-return constraint excludes fluorescent emission. Existing renders keep fluorescence off by default.
- Added analytic slab, energy balance, quenching, spectral, portable transport, native HIP, CLI and browser checks. See the [model guide](docs/fluorescence.md) and [release validation](docs/validation-v0.7.0.md) for assumptions and device coverage.

## 0.6.2 — 2026-12-26 · Maximum fire with a minimum light return

- Added **Maximum fire** in Optimize and `--objective fire` in the CLI. This preset scores fire alone. The existing Sparkle preset still combines fire, scintillation, contrast, return and brightness.
- Added a minimum internal light return for every preset and custom weights. Enter a percentage in the viewer or a fraction with `--min-return` in the CLI. The default of zero preserves existing searches. Surface glare is excluded.
- Applied the inclusive limit at full precision on the initial grid and the denser recheck. A cut that fails the recheck is excluded. The next eligible challenger takes its place until the shortlist fills or the search runs out of candidates. If no design qualifies, the result has no winner.
- Added an interactive fire versus return plot, a return margin for the selection, per-cut fire and return values, exclusion details and a warning when dispersion is off. Changes to a return-limited search require fresh results before applying a design.
- Added the minimum, grid counts and original ranks to the JSON report. CSV exports also include margins for both passes. See the [optimizer guide](docs/optimization.md) and [release validation](docs/validation-v0.6.2.md).

## 0.6.1 — 2026-12-26 · Cut optimization

- Added `optimize` and the Optimize workspace for all eleven procedural cut families. Search table ratio and crown and pavilion angles, lock individual axes, and constrain nominal carat weight and depth.
- Added balanced, return, windowing, sparkle and body-colour presets, ten custom weights, stable ranking, a Pareto filter and specific exclusion reasons. The original cut stays available for comparison even if it violates a constraint.
- Added an optional confirmation pass for the starting cut and leading challengers. It changes the seed, quadruples spectral samples and quadruples directional rays. The new `--probe-grid` flag also supports independent checks with `analyze`.
- Added matched side-by-side spectral, window and return previews, metric differences, apply and undo, CSV export and complete JSON records. CLI users can request the PNGs with `--previews on`. The viewer checks renderer version at startup.
- Increased study JSON precision for repeatable comparisons. Added grid, constraint, scoring, shortlist, HTTP, CLI, real-browser and HIP runtime checks. See [cut optimization](docs/optimization.md) and [validation](docs/validation-v0.6.1.md) for scope and limitations.

## 0.6.0 — 2026-12-26 · Optical performance

- Added the `analyze` command and Measure workspace with independent sampling, face-up or current camera, a wavelength probe, a five-view windowing sweep, progress, cancellation, stale-result warnings, downloadable maps and JSON.
- Added masked linear-light brightness, percentile contrast, relative extinction, u′v′ colour, matched dispersion fire and light-rotation scintillation measurements. Spectral passes use the requested compute backend.
- Added deterministic scalar Fresnel splitting with separate return, leakage, first reflection, absorption and residual fractions. The window diagnostic tests direct downward refraction through the projected stone and table.
- Shared the CPU perspective camera with the probes and added analytic slab, conservation, control, mask, repeatability and all-cut tests in the Make and CMake builds. See [measurement definitions](docs/performance.md).

## 0.5.1 — Crystal boundary robustness

- Reformulated extraordinary electric eigenvectors to avoid near-axis cancellation.
- Evaluated reflected-mode roots relative to the incident modal dispersion surface, avoiding cancellation at grazing incidence.
- Preserved strict Maxwell flux and field continuity checks; added detailed failure diagnostics and near-axis/grazing tests.
- Expanded faceted crystal regression renders to all eleven paired-index materials.

## 0.5.0 — 2026-12-24

- Added a camera-opposite annular dark-field environment, with a fixed dark
  opening, adjustable outer angular size, inward feathering and explicit
  background/fill conventions. CPU and HIP share the evaluator.
- Added an ideal source linear polarizer independent of the camera analyzer.
  The full incident Stokes vector contributes at environment escape and direct
  first reflection. The source loses half its unpolarized power; disabling the
  new filter preserves the established unpolarized path.
- Added experimental CPU-double uniaxial geometric transport: ordinary and
  extraordinary wavevectors, Poynting walk-off, a complex Maxwell boundary
  solve, reflected mode conversion and source/camera filter response. Separated
  eigenmodes are incoherent; no bulk interference, optical activity, biaxial
  crystal model or pleochroism is claimed. The mode is opt-in and incompatible
  HIP/float/diagnostic requests fail explicitly.
- Added oval, pear, marquise, Asscher, baguette and trillion constructions.
  Existing cut builders are preserved. All cuts remain idealized closed convex
  solids with planar optical facets and validated parameter combinations.
- Added quartz, amethyst, citrine, smoky quartz, calcite, moissanite, emerald,
  aquamarine, peridot, garnet and zircon presets. Quartz/calcite use published
  Ghosh principal-index equations; sapphire/ruby use a consistent published
  pair only in crystal mode while retaining their legacy scalar fit. Other new
  curves and all coloured absorption are explicitly illustrative.
- Added viewer controls, paired-index diagnostic export, crystal metadata and
  actual ordinary/extraordinary segment counters. A new reproducible C++ render
  gallery covers lighting, filters, axis orientation, cuts and materials.
- Added material, source-polarizer and birefringence host suites, expanded
  geometry/portable/native checks and retained the full float medium regression.
  Validation distinguishes CPU/portable checks, actual HIP compilation and
  unexecuted native GPU checks. Historical reports and galleries are retained.

## 0.4.0 — 2026-12-24

- Added Soft window, Light tent and two-source Stripboxes environments with
  feathered panels, adjustable fill and defined highlight shapes. The tent
  includes a small camera-facing dark opening. Material, polarization,
  geometry and path sampling are unchanged.
- Added source size, ambient fill, Y-axis rotation and automatic/custom inward
  edge softness. Source peak radiance stays fixed as angular size changes;
  there is no hidden power normalization. Sidecars record all controls.
- Unified CPU/HIP lighting with host-built flat data and a shared device-safe
  evaluator. Legacy default radiance and recorded CPU PNG/PFM regressions are
  bit-identical. CLI and benchmark defaults remain unchanged.
- Updated viewer defaults to Soft window, Auto/D65 and Light surround. Added
  24/64/128/256-spp preview selection (default 64), separate final quality,
  explicit preview/final labels and a sampling-noise explanation.
- Added a matched actual-render comparison script producing PNG, PFM, JSON,
  logs and self-contained HTML. It checks requested backend/precision, finite
  linear output and path accounting, and retains failed partial runs.
- Added a ninth host suite for lighting and extended portable/native transport
  fixtures for new rigs and controls. Retained all earlier optical/geometry
  gates, including the 16,777,216-path float scene.
- Preserved the v0.3.1 validation report and recorded the user's subsequently
  completed RX 9070 native gate and benchmark: 1.837× CPU/HIP-float median render
  ratio on the old default workload. Those are v0.3.1 measurements; v0.4.0
  device execution still requires the user's GPU.

## 0.3.1 — 2026-12-24

- Corrected rare float entry/exit ordering reversals near the round cut's
  girdle. Triangle membership, plane distance and front/back classification now
  use the same canonical rounded vertices. Plane distances and nearest-hit
  ordering retain double precision until a hit is selected; float BVH pruning
  keeps a conservative upper limit. The CPU and ordinary double intersection
  arithmetic are unchanged. No paths are discarded and no acceptance threshold
  is loosened to hide medium errors.
- Added exact failing-ray and packet regressions and expanded `make gpu-check`
  with the user's full 256 × 256, 256-spp, seed-42 float scene. The original
  16,777,216-path host reproduction had 16 medium errors; corrected ordinary and
  fused-arithmetic host runs have zero, finite film and complete path accounting.
  The other default benchmark seeds, 43 and 44, also pass full-size host checks.
  These host runs are not GPU performance measurements.
- Declared the HIP kernel's existing 64-thread launch bound through one constant
  shared by the declaration and launch. Controlled `gfx1201` compilation shows
  less spill storage, with a register/occupancy tradeoff. The launch size and
  arithmetic flags are unchanged. Native speedup remains unmeasured.
- Made benchmark failures and timeouts display a bounded renderer-log tail
  immediately, preserving full logs, strict checks and partial-run status.
- Preserved the v0.3 validation report and recorded the user's actual RX 9070
  optical-check passes, incomplete benchmark and float failure separately.
  The v0.3.1 release environment still has no GPU; run the expanded native gate
  and a fresh benchmark after rebuilding on the target machine.

## 0.3.0 — 2026-12-24

- Added an optional HIP compute backend, with explicit CPU/HIP/automatic
  selection, float/double transport and automatic preference for discrete
  `gfx1201` GPUs. The CPU reference remains double precision and the default CLI
  backend. Explicit HIP requests and GPU execution failures remain visible
  errors; automatic discovery fallback is recorded in the output metadata.
- Ported all existing spectral, scalar/Stokes, analyzer and diagnostic modes to
  flat GPU scene buffers. Preserved double wavelength sampling, custom spectral
  knots and film accumulation; ray/optical math uses the selected precision.
- Added a stackless BVH, device-compatible complex Fresnel and Mueller math,
  counter-addressable SplitMix64 streams, and bounded sample batches. Geometry
  and source data upload once per render, with a single final film download.
  This backend uses compute traversal; it does not yet use HIPRT or RT units.
- Made camera jitter evaluation order explicit, preserving the established
  GCC CPU stream. Added per-pixel/batch determinism and partial-packet checks.
- Fixed float near-normal refraction and a thin radiant-facet hit-distance
  instability; added the exact geometry/inside-spawn regression. Float
  intersections use a face-plane distance after triangle membership acceptance.
  Added canonical shared endpoints and consistent sheared edge tests with
  higher-precision boundary evaluation; removed the default outward float
  barycentric halo that caused silhouette and post-exit phantom hits.
  Shallow-angle float intersections refine the canonical plane instead of
  dropping valid entries; tangent ray offsets use the known medium state.
- Added `devices` reporting, actual backend/device metadata, viewer compute
  controls, a read-only GPU diagnostic, and versioned ROCm 10.1 setup guidance
  for Ubuntu 26.04.1 / kernel 7.0 / Navi 48.
- Added Make/CMake HIP build options, three host suites and a separate real-GPU
  correctness gate. Added a matched CPU-double/HIP-double/HIP-float benchmark
  that records real timing and linear image comparisons and rejects fallback.
- Compiled and linked the production kernel for `gfx1201` with the official
  ROCm 10.1 compiler. Host validation passes; GPU execution and performance
  remain unverified because the release environment has no GPU. No speedup is
  claimed. Earlier gallery files retain their v0.1/v0.2 provenance.

## 0.2.0 — 2026-12-24

- Added full Stokes/Mueller transport for smooth isotropic dielectric facets,
  including separate s/p Fresnel amplitudes, reference-frame rotations,
  flux-normalized transmission and total-internal-reflection phase shifts.
  Polarization is enabled by default; scalar transport remains available.
- Added an ideal camera linear analyzer and 550 nm linear/circular polarization
  degree diagnostics. Degree maps use summed Stokes radiances; circular output
  is a magnitude. Internal Stokes V remains signed.
- Replaced the rendering observer approximation with the official CIE 1931
  2° observer table. Added standard D65, D50 and A illuminants, equal-energy E,
  a configurable blackbody and strict custom-source CSV input. Spatial lighting
  and spectral power are independent. Studio/daylight now default to D65;
  warm now defaults to A. Office remains synthetic.
- Added exact integration of piecewise-linear source/observer products, source
  white points in JSON, equal photopic normalization, and knot-preserving custom
  source export. Analytic sources use the same function for rendering and
  normalization. Bundled original CIE data, metadata, regeneration script and
  CC BY-SA 4.0 attribution; CMake installation retains that attribution.
- Added a staged source installer defaulting to `~/projects/dev/GemTrace`.
  Existing projects are preserved as dated sibling backups before replacement.
- Added viewer controls and validation for illuminants, temperature,
  polarization, analyzer angles and the two new diagnostic modes.
- Added independent electric-field/Mueller comparison, polarized power balance,
  Brewster extinction, TIR retardance, frame covariance, analyzer conservation,
  source-white and sub-nanometre CSV checks. Existing geometry/transport checks
  remain active.
- Added reproducible v0.2 comparison renders, raw linear outputs and figures.
  Existing v0.1 gallery files retain their original provenance and defaults.
- Sapphire/ruby remain isotropic ordinary-index approximations; crystal-axis
  birefringence, pleochroism and measured colour absorption are future work.

## 0.1.0 — 2026-12-24

- Added a portable C++20 visible spectral path tracer with exact dielectric
  Fresnel probabilities, Snell refraction, total internal reflection and bulk
  Beer–Lambert absorption in mm.
- Added published diamond/sapphire/fused-silica index models, approximate spinel,
  clearly labelled illustrative colour presets, and custom spectral CSV input.
- Added five planar-faceted convex cut families, mesh validation, OBJ import and
  export, and a triangle BVH.
- Added deterministic threaded rendering, correlated wavelength groups,
  direct evaluation of first-surface reflection, and eta-aware roulette.
- Added studio/daylight/warm/office environments, orbit camera, diagnostic
  modes, PNG/PFM output and settings/statistics JSON sidecars.
- Added a Python-standard-library local browser viewer and reproducible example
  and material-plot scripts.
- Added analytic physics checks, geometry/BVH checks and transport validation.
- Documented the scope of idealized cuts, illustrative spectra, isotropic
  approximations, visible-band integration, display processing and finite depth.
