# Decision studies and release checks for v0.17.0 through v0.21.0

The [decision study guide](decisions.md) gives the equations, settings, assumptions, results and rerun commands. The experiment viewer is available under **Decisions**. All results below are numerical.

## Evidence inventory

| Stage | Seed | Distinct arcs | Distinct camera paths |
| --- | ---: | ---: | ---: |
| v0.17 estimates | 21012026 | 384 | 329,121,792 |
| v0.18 thresholds | 21012026 | 936 | 64,585,728 |
| v0.19 search | 21012026 | 3,840 | 119,439,360 |
| v0.20 audit | 21012026 | 1,932 | 213,663,744 |
| v0.21 allocation | 21012026 | 2,724 | 44,789,760 |
| v0.21 independent repeat | 21012027 | 2,706 | 40,476,672 |
| **Total** | | **12,522** | **812,077,056** |

Each release contributed its own data, preserved with renderer version, binary fingerprint and settings. A geometry shared across methods receives an identical trace on the same scenario within a stage. The primary campaign alone used 771,600,384 paths across 9,816 arcs. The combined report includes the separate repeat. Timings, smoke tests, older archives and the empirical benchmark are excluded from the path total.

The largest v0.17 discrepancy between saved native pane scores and the independent XYZ reduction was below 1.6 × 10⁻¹⁵. Native geometric energy budgets closed within 3 × 10⁻¹⁵ across these studies. Native and pooled metrics, wavelength packets, frame angles, scene identity, optical settings and paired directional constraints have explicit consistency checks. Locks precede confirmation, reference selection and test evaluation. The v0.20 dependency includes the complete v0.19 training summary hash.

## Validation environment and checks

Linux CPU double, GCC 14.2, Python 3.12.16, NumPy 2.3.5 and SciPy 1.17.0. A GPU was unavailable. The host transport tests exercise shared HIP logic, while native HIP execution remains unverified. These releases leave the renderer physics and the default objective function unchanged.

- 18 native test executables passed with Make and again with CTest.
- 127 Python tests passed across viewer (67), experiments (7), research (12), convergence (9), refinement (12) and decision studies (20).
- Six Chromium workflows passed, including the standard-library viewer, offline charts, CSV value comparisons, linked nominal geometry and responsive layout.
- The full smoke campaign ran and replayed without a renderer. The study records and the independent allocation run also replayed. The v0.15 and v0.16 archives reproduced the bundled numerical summaries exactly. The CPU bench regenerated tools/reference/bench.json byte for byte.

```bash
make -j6 && make test
cmake -S . -B build-cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build-cmake -j6
ctest --test-dir build-cmake --output-on-failure
python3 tests/test_viewer.py --binary build/gemtrace
python3 tests/test_experiments.py --binary build/gemtrace
for suite in research convergence refinement decisions
do
    python3 -m unittest discover -s tests -p "test_${suite}.py" || break
done
python3 tools/experiment.py --binary build/gemtrace --threads 1 --output results/bench
cmp tools/reference/bench.json results/bench/bench.json
# Requires Playwright with Chromium
python3 tests/test_decisions_browser.py --binary build/gemtrace
```

For an archived dataset, use the exact commands in its README. An independent replay checks the stored values. A fresh study may have different native timings, random streams across library versions and floating-point reductions.

## Interpretation

The paired contrasts describe sensitivity at low training budgets on the specified detectors. They do not resolve spectral, spatial or angular bias in the highest-budget reference. The adaptive rule was observed again after the initial result was known. The repeat includes zero in its utility interval. Both runs agree on every OEC selection between adaptive and uniform. No claim of a globally optimal cut, face-up grading accuracy or real-world manufacturing yield follows from these experiments.
