# Changelog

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
