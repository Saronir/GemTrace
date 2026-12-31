# Validation record for GemTrace 0.25.0

Tests ran on Linux using CPU binaries. The [protocol](robustness.md) describes the estimates, sampling units, stopping rule and limitations. This release contains the complete pilot summary for the Robustness viewer. The night profile remains a separate research run.

## Numerical checks

| Check | Outcome |
| --- | --- |
| Smoke run, seed 2501 | 242 unique captures, 16,409,088 camera paths, 300 direct-window grids. Completed and replayed. |
| Pilot run, seed 2501 | 1,204 unique captures, 152,961,024 camera paths, 624 direct-window grids. Completed and replayed. |
| Detector | Uniform fields, symmetric impulse, unit impulse integral away from film edges, zero-blur identity, angular pitch inversion and invalid inputs checked. The independent reconstruction of pilot fire differed by at most 4.17 × 10⁻¹⁷. |
| Production dimensions | Exercised the 24, 48 and 96 pixel detector layouts for all four night cases at reduced spp. Coarse cells had complete fine support. Matched the full angular exposure settings against a separate 96-grid probe at three poses. |
| Geometry | Generated all 64 combinations of family-specific endpoint values for table, crown, pavilion, culet and the 30–85% length extension. Three independent high-resolution window rechecks matched the v0.24 counts below. |
| Fire | Analytic synthetic power-law tests at three exponents verified the finite-target formula, including the next-doubling identity. Trial summaries checked against hand-computable signed errors, paired losses and root mean squared errors. |
| Motion | Identical stationary samples gave zero. Synthetic unequal luminances recovered the expected ratio of 1/3. The order test handled tied estimates, reversed pairs and noise-floor crossings. |
| Search | Paired first populations, fixed lower-half coordinates, distinct selection and audit roles, candidate counts and complete capture inventories checked. A separate three-candidate native optimization changed fire with blur while keeping window scores fixed. |
| Recovery | Interrupted a partial cache, detached the worker, stopped its viewer with Ctrl+C, rejected a concurrent writer, paused at a time limit and resumed to verified completion. Restored estimates matched the uninterrupted smoke run. Changed directional counts and an edited fire CSV were each rejected. A restored copy verified successfully. |
| Earlier release | Re-ran Stability smoke with the updated shared worker. 978 unique captures and 28,753,920 paths passed replay. |

The pilot covers four cases, both cut families, all five viewer tabs and all 12 joint direction checks. It has two trials per case, a 16-pixel primary detector and a 512 spp moving reference. For example, on stationary R5 under studio lighting the independent-stream mean apparent motion was 0.26765 at 32 spp and 0.13549 at 128 spp. Identical-stream values were zero at both budgets. These describe a reduced test of the control. They do not establish an asymptotic rate or an optimal cut.

### Window regression at 8° tilt

The v0.24 direct counts were recomputed with the new `direction` command, density 1,536 per axis, centered phase, 30° field and 550 nm. Test each orientation separately against the 2% decision limit.

| Design | Azimuth | Direct | Hits | Window | Window gate |
| --- | ---: | ---: | ---: | ---: | --- |
| OEC R5 | 25° | 27,480 | 1,375,545 | 1.997754% | Pass |
| OEC R5 | 22.5° | 27,892 | 1,376,812 | 2.025839% | Fail |
| OEC N2 | 15° | 9,529 | 1,388,675 | 0.686194% | Pass |

The R5 comparison checks directional sensitivity at fixed density. A window pass alone does not imply a joint pass. The pilot scans fewer directions and smaller grids than these separate checks.

## Software coverage

- The 20 C++ test executables passed with Make and CTest. The extended performance binary reported 1,275 checks.
- Python tests covered Research, Convergence, Refinement, Decisions, Fire lab, Stability, Robustness, experiments and the viewer CLI and API. All 72 viewer tests passed on rerun after two native commands exceeded their 20-second timeout during concurrent testing. Polarized absorption reference tables also passed their consistency check.
- Chromium exercised the main viewer and Stability pages. The Robustness test loaded all five live and offline tabs, changed filters, checked small screens, followed a saved cut into Measure, changed detector settings and observed the waiting monitor update from disk.
- Checks include manifest disagreement, rejected partial review archives, output checksums, worker locks and end-of-run reconstruction from compressed records. Replay recomputes the reductions from saved rays and probe counts. It cannot independently certify the underlying optical transport.

```bash
make -j"$(nproc)"
make -j"$(nproc)" test
python3 -m unittest discover -s tests -p 'test_robustness.py'
python3 -m unittest discover -s tests -p 'test_stability.py'
python3 tests/test_viewer.py --binary build/gemtrace
GEMTRACE_PROFILE=smoke bash examples/robustness-night.sh run
GEMTRACE_PROFILE=smoke bash examples/robustness-night.sh verify
GEMTRACE_PROFILE=smoke bash examples/robustness-night.sh pack
# Optional browser regression with Playwright and Chromium installed
python3 tests/test_robustness_browser.py --binary build/gemtrace
```

## Remaining validation

The 29.06-billion-path upper budget is a plan. The full night run, hardware-specific overnight throughput, empirical calibration of a real detector and AMD HIP runtime operation remain open. The new suite uses CPU double precision even on machines with a GPU. The portable GPU transport tests ran on CPU. No inference about a human observer or a manufactured stone follows from these checks alone.
