# Changelog

## Unreleased · HIP RT performance experiment

- Added an isolated [RX 9070 GIF benchmark](docs/hiprt-film.md) with a pinned HIP RT build, a persistent scene and selectable software or hardware-assisted closest-hit traversal. The default CPU, HIP and viewer workflows keep their existing backends.
- Added paired trials for the frozen N2 and Steep cuts, exact 25 and 50 fps GIF schedules, GPU and wall clocks, double-replay accounting and a portable timing archive. The provisional speed target selects cases for a later optical study. No hardware speedup or optical equivalence has been established.

## 0.30.0 — 2026-12-30 · Rocking films

- Added [offline video rendering](docs/films.md) for the frozen N2 and Steep old European cuts under studio and stripbox illumination. The default eight-second, 60 fps loop uses 241 traced exposures per clip and a time-reversed return sweep. 30 and 24 fps are also supported.
- Added fixed-radius orbits and native shutter integration with `--camera-distance` and `--shutter-elevations`. Each time sample receives whole wavelength packets. Linear RGB is averaged before tone mapping.
- Added `tools/film.py` for estimating work, timing a cached pilot, running in the background, pausing, resuming and checking frame hashes and MP4 timing. Each comparison uses the source PNGs directly.
- Added the Films viewer, local playback with range requests, a progress display and a terminal command builder. The viewer can close without stopping a detached worker.
- Added `tools/archive_versions.py` for previewing, moving and restoring eligible old release folders. Kept historical study outputs and the original roadmap.
- Recorded the [release checks and limitations](docs/validation-v0.30.0.md). The movie is a display output. Quantitative flash measurements continue to use the linear detector workflow.

## 0.29.0 — 2026-12-30 · Frozen N2 comparison

- Added a [four-study protocol](docs/paired29.md) for original N2 and Steep. The paired suite freezes nominal dimensions and keeps the earlier optimizer available separately.
- Added [same-ray fire convergence and transport controls](docs/fire29.md) with one, two and four groups, independent reference ladders, matched surface work, local powers and paired uncertainty estimates.
- Added [fixed-calibration movies](docs/movie29.md) on two separate arcs. Compare simultaneous complete flashes, onset counts, duration and luminance across angular steps, three thresholds and three readouts. Existing movie analyses retain their default calibration.
- Added [decision replay](docs/decision29.md) with 64 shared cutting perturbations, a separate mirrored pavilion diagnostic, paired bootstrap comparisons and explicit ties, unresolved gates and winner reversals.
- Added `--preset paired`, `--paired-results`, offline reports, CSV export, direct cut transfer to Measure and an earlier-evidence panel. The overnight launcher builds, detaches, resumes, verifies and packages the compact archive. Added a standalone plot script and [release checks](docs/validation-v0.29.0.md).

## 0.28.0 — 2026-12-30 · Optical precision and cut selection

- Added a [research path](docs/focus28.md) and Focus dashboard with live monitoring, offline tables, plots, CSV export and links into Measure. The workday launcher accepts `focus` with resumable smoke, pilot and work budgets.
- Added opt-in [continuation through total internal reflection](docs/transport28.md) on CPU double, paired independent seed blocks, a separate cost calibration, approximate surface-hit matching and a finite pooled reference. Standard roulette remains the default.
- Added single-path influence diagnostics after optical blur. Expose luminance share, concentration, path history and the effects of omitting a contribution on extinction, brightness, fire and motion. Keep historical outliers separate from fresh trials.
- Added [fixed-exposure movies](docs/detector28.md) through 1/64° with native, paired and spatially binned detectors at equal ray budgets. Include score-first and clipped-readout controls, pixel variability and simultaneous complete flashes. No clipped score enters optimization.
- Added the [joint 4 × 4 cut study](docs/cuts28.md). Lock nominal and robust choices after training, use shared six-coordinate errors on a new audit and refine marginal directional probes.
- Added `oec-steep` and a [verified 95-view audit](docs/validation-v0.28.0.md) with 69.4573% minimum return, 1.1249% maximum windowing and 16.8831% maximum extinction. Added standalone profiles for P093, original N2 and the steeper cut, plus `examples/render-oec-steep.sh`. The bundled four-study example is a smoke run.

## 0.27.0 — 2026-12-30 · Optical validation

- Added the frozen P008 geometry and [95-view audit](docs/validation-v0.27.0.md) with the same gates as the N2 study. All 95 poses passed, with a minimum return of 68.0648%. Six initial rejections changed after refinement. Exposed the stored P008 panel in both Validation and Certification. Added a P008 renderer preset at 10° yaw and 2° tilt.
- Added [adaptive finalist resampling](docs/adaptive27.md). Compare a paired, uncertainty-aware shortlist with equal allocation at three matched budgets, then measure selection regret and rank on fresh rays.
- Added [local optimization under cutting tolerances](docs/tolerance27.md). Train nominal and yield-based choices over 21 designs and audit their locked choices with 32 new shared perturbations of all six dimensions.
- Extended [rocking convergence](docs/temporal27.md) to 0.0625° and 0.03125° using two sampling phases, two spectral budgets, finite exposure, shared and independent motion estimates, stationary controls and separate flash statistics.
- Added [camera preparation and comparison](docs/calibrate27.md) for registered linear luminance, dark and flat corrections, measured proportions, matched shutter predictions, silhouette checks and relative residuals. Simulated repeat comparisons remain separate. No physical recordings are included.
- Added a five-tab local viewer with live progress, geometry links, filtered table downloads, a saved example and offline reports. Shared the direction panel, cache inventory checks and replay logic between suites. Added a [detached Linux launcher](docs/validation27.md), resume and verified review ZIP export.

## 0.26.0 — 2026-12-30 · Optical certification and scintillation

- Added a [95-view joint audit](docs/certification.md) for N2 at 53.75% lower halves. Bundled the simulated panel and a four-study smoke example. The work profile repeats this panel and audits four controls.
- Extended `direction` with `--transport full` for independent upper return, leakage, glare, absorption and residual measurements. The default first-exit command is unchanged. Combined shifted grids by hit counts, refined tied extrema and near-limit views, and separated unresolved decisions from passes and failures.
- Crossed three diamond geometries with three lights for [fire prediction and detector sensitivity](docs/certification-optics.md). Locked forecast choices on calibration cells before evaluating a held-out cut and light. Compared Gaussian filtering on internal grids up to 192 pixels per axis before integration onto a fixed 24-pixel detector.
- Added [paired constrained searches](docs/certification-search.md) near N2. Random and NSGA-II searches share starts and compare ordinary and guarded selection at four nested budgets. Saved proposal histories, independent audit observations, feasibility reversals, ranks and conditional regret.
- Added the four-tab Certification viewer, clickable angle matrix, convergence plots, CSV export, offline reports and the `n2-5375` renderer preset. Kept the previous numerical reference files at their original versions.
- Added an optional [scintillation study](docs/scintillation.md) and viewer. Compare 24–384 pixels at equal path budgets, seven nested angular steps from 0.125° to 8°, independent stationary controls, flash frequency, area, intensity, duration and contrast. Re-rank three geometries across 165 objective weights and three brightness thresholds.
- Added [matched camera comparison](docs/flashes.md) with finite exposure handling, metadata checks and separate output. The supplied data are simulations. Laboratory validation requires calibrated measurements.
- Added `examples/scintillation-work.sh` and a shared job budget for `examples/workday.sh both`. Each sweep has its own cache, log, report and verified export.
- Added `examples/workday.sh` and `examples/certification-work.sh` for detached launch, status, pause and resume, replay and verified review export. See [validation](docs/validation-v0.26.0.md) for completed checks and limits.

## 0.25.0 — 2026-12-29 · Optical robustness

- Added an angular detector model to Measure and Optimize. The box-integrated linear film passes through an adjustable Gaussian point spread function before scoring. Added central pitch readout, an inverse pitch option for analysis and detector metadata. The default blur stays at zero.
- Added the `direction` command with controllable subpixel phase and raw hit counts. The [new studies](docs/robustness.md) split a 45° sector into selection and interleaved audit views. They test grid shifts, refine each apparent peak and check windowing, return and extinction jointly.
- Added a prospective fire prediction with fixed half-power scaling at 2×, 8× and 32× the input budget. Saved disjoint finite targets, individual forecasts, signed errors and paired loss differences.
- Added shared and independent stationary controls alongside measured rocking steps. Recorded apparent motion, noise-floor crossings and scene ordering errors for pooled, extrapolated and clipped estimates.
- Profiled lower halves with four fixed controls, a denser shared interval and an exploratory short interval. Reoptimized four remaining coordinates with paired random and NSGA-II starts, independent selection and audit scores, ranks, regret and a final direction check. Existing production cut bounds and objectives are unchanged.
- Added a five-tab **Robustness** viewer with an example, live progress, an offline report, CSV export and geometry links. The Linux launcher `examples/robustness-night.sh` supports a local benchmark, detached runs, soft time limits, resume, verified review archives and replay using the same worker controls as Stability. See [validation](docs/validation-v0.25.0.md) for completed checks and outstanding tests.

## 0.24.0 — 2026-12-29 · Optical stability

- Added [four numerical studies](docs/stability.md) with smoke, pilot and work profiles. The fixed panel includes both historical controls, the lower-half comparisons and both failed OEC confirmations from the v0.23.0 night report.
- Compared native and common detectors at matched samples per pixel and matched total paths. Rebinning integrates linear XYZ before evaluating fire, motion, brightness and extinction.
- Added independent reference stacks with paired changes and uncertainty through 262,144 spp. Seven estimators predict fresh finite targets and are also evaluated against a separate deep mean.
- Added paired random and NSGA-II restarts, independent audit spectra and deterministic window and return probes through 768 samples per axis. Equal-density tests separate grid effects from spectral sampling. Saved all proposals, rejections and per-constraint failures.
- Added fixed-pool re-ranking over 165 four-objective weight vectors and 41 motion priorities. The selected geometry stays locked through audit. Production scoring and the optimizer defaults are unchanged.
- Added the **Stability** viewer, interactive weights, saved geometry links, partial progress and offline HTML. The Linux launcher `examples/stability-work.sh` supports detached runs, time budgets, resume and automatic replay. The [validation record](docs/validation-v0.24.0.md) includes the two OEC grid checks.

## 0.23.0 — 2026-12-28 · Fire lab and lower-half diagnostics

- Added four [convergence studies](docs/fire-lab.md) on the historical OEC and modern round, with optional locked finalists. The night profile includes 65,536, 131,072 and 262,144 spp single-render checks and a separate ladder of pooled linear XYZ estimates.
- Added independent panel width, height and first-panel balance, with optional integrated-radiance normalization. Added CPU double sampling controls for 1–32 wavelengths per position, jittered cells, digitally shifted 2D Sobol positions and independent spectral jitter.
- Added disjoint test and target captures within a fold, finite-doubling predictions, local orders, variance ratios, paired errors, and uncertainty fields that remain blank when there is only one group.
- Added fixed-geometry sweeps, paired NSGA-II and random-search restarts, original versus shared lower-half ranges, fresh confirmation rays and matched contrasts. The production cut ranges and fire score retain their previous defaults.
- Added the `fire-lab` viewer preset with live paired previews, saved-study filters, geometry links and a portable HTML report. Added `examples/fire-night.sh` for planning, benchmarking, resumption and replay verification.
- [Validation](docs/validation-v0.23.0.md) covers the full smoke workflow, a separate lower-half pilot, a 12 × 12 high-depth OEC check, and a timed night-profile restart. The full 24 × 24 campaign remains a separate run. HIP execution was unavailable.

### Trans pride sapphire carried forward from the v0.22.0 add-on

- Added a [tricolour emerald cut](README.md#trans-pride-sapphire) with built-in colour zoning, adjustable rutile silk and a backlit studio surround. Open the `trans-sapphire` viewer preset or run `bash examples/trans-sapphire.sh`.
- Added render-only `--zoning trans` and `--silk` controls for uniaxial pink sapphire. The pink absorption uses the existing polarized spectra. Blue absorption and the silk scattering model are illustrative.
- Added checks for path subdivision, replay across thread counts, uniform-field scattering, CLI and viewer controls, and material changes. The preset uses CPU double precision.

## 0.22.0 — 2026-12-28 · Uniaxial pleochroism

- Added `pink-sapphire` and `tourmaline` with [digitized polarized spectra](data/pleochroism/README.md) from a synthetic Cr-bearing wafer and the Rosina OGR overgrowth. The tourmaline uses constant index proxies from another specimen. Blue `sapphire` and `ruby` keep their previous models.
- Applied polarization-dependent Beer attenuation along each energy-ray segment, including after mode conversion. The two profiles automatically select CPU double uniaxial transport in the CLI and viewer. `--pleochroism off` keeps both ray modes and applies the perpendicular loss to both.
- Added [viewer presets and controls](docs/pleochroism.md) for crystal yaw, elevation, alignment to the table or camera, angle to view and wavelength-resolved transmission through 1 mm. Added five-column spectrum export, source and model details in render reports, an offline table generator and reproducible rotation comparisons.
- [Validated](docs/validation-v0.22.0.md) the sapphire wafer combination against 26 readings of the same figure's unpolarized curve. Mean absolute transmission error was 0.607 percentage points. Six matched renders traced 150,994,944 paths with zero medium errors or depth stops. All 19 host suites, 130 Python tests and seven browser workflows passed. Native HIP was unavailable. The crystal model remains CPU-only.

## 0.21.0 — 2026-12-28 · Equal-cost adaptive sampling

- Added uniform, randomized and adaptive confirmation of the same design slate. Two pilot measurements, precommitted path allocations, pooled linear camera signals and fresh evaluation scenes keep the cost and decision sequence inspectable.
- Added **Allocation** with linked geometries and an independent repeat switch. Each policy consumed 995,328 training paths per family and block. Adaptive and uniform chose identical OECs in all 16 blocks. The modern brilliant's mean utility gain fell from 0.00368 to 0.00133 in the repeat, whose interval reached zero.
- Completed 12,522 distinct arcs and 812,077,056 camera paths across the [five studies](docs/decisions.md) and extra repeat. Passed the [CPU, viewer and archive checks](docs/validation-v0.21.0.md). Native HIP execution remains unverified.

## 0.20.0 — 2026-12-28 · Independent Pareto audit

- Added separate comparator selection and evaluation panels at 128 spp for all 322 designs locked within a family and block. Stored signed utility contrasts, scene pass rates, feasible hypervolume, front retention and paired training-budget effects.
- Added **Audit** with selectable objective axes, full four-objective classifications, linked geometry and a table of high-minus-low differences. Of 96 training fronts, 16 were empty. They contribute zero volume and are excluded from the retention denominator.

## 0.19.0 — 2026-12-28 · Paired optimizer repetitions

- Added matched camera budgets for grid, random search and NSGA-II with common training scenarios, eight independent blocks per cut and method, and 16 proposals per arm. Saved every proposal, the representative and the complete feasible nondominated set.
- Added **Searches** with proposal and front overlaps by physical geometry. Raising camera samples from 8 to 64 changed the selected geometry in 8 of 24 OEC comparisons and 18 of 24 modern-brilliant comparisons.

## 0.18.0 — 2026-12-28 · Feasibility near a threshold

- Added a random design cohort and an independently screened cohort. Fresh paired seeds separate between-budget changes from repeat disagreement. The **Feasibility** viewer includes primary and strict joint limits.
- Measured 936 arcs under three lights. Six of 288 primary paired comparisons went from fail to pass, all in the studio. Studio repeat disagreement at 8 spp accounted for four changes in 48 comparisons.

## 0.17.0 — 2026-12-28 · Nonlinear estimator error

- Added [decision experiments](docs/decisions.md), restartable records, strict replay, complete-block intervals, CSV output and a portable viewer. Open **Decisions** with `--preset decisions`. Retained compatibility with earlier convergence archives.
- Compared one long render, averaged scores, pooled XYZ and a split-pool correction in 384 fresh arcs. The correction improved fire RMSE in 10 of 12 settings relative to one long render. Seven corrected extinction estimates left the physical range. The estimator remains diagnostic.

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
