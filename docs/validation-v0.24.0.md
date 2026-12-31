# Release validation · 0.24.0

## Findings that can be checked now

The two OEC geometries from the v0.23.0 shared-range NSGA-II night search were fixed before this study. The original confirmation grid rejected both against a cap of 2% worst windowing. Replaying the directional probes with v0.24.0 gave the following percentages. Density is image width times probes per pixel axis.

| Density | Width × probe grid | OEC block 0 | OEC block 2 |
|---:|---|---:|---:|
| 32 | 16 × 2 | 1.9737% | 1.3333% |
| 48 | 24 × 2 | 2.3529% | 2.0588% |
| 64 | 16 × 4 and 32 × 2 | 2.5165% | 1.7739% |
| 96 | 24 × 4 and 48 × 2 | 2.3346% | 1.4522% |
| 192 | 24 × 8 | 2.3722% | 1.4206% |
| 384 | 48 × 8 | 2.3620% | 1.4287% |
| 768 | 96 × 8 | 2.3679% | 1.4391% |

Both designs passed at 32. Block 0 failed at every denser grid tested. Block 2 failed only at 48. Its classification on the old confirmation grid was sensitive to resolution. Repeating spectral exposures on that grid would reproduce the same directional result. These two selected cases cannot establish a population rate of false rejection, a universal resolution threshold or an optimal lower-half length.

## Scope of the checks

The bundled smoke example used the actual CPU double renderer. It completed all four studies and replayed **978 unique three-view captures** and **28,753,920 primary paths** at seed 2401. The maximum absolute discrepancy reconstructing pane fire from linear signals was 5.04 × 10⁻¹⁷ or smaller. The replay checked capture inventory and digests, geometry, masks, source power, path counts, medium errors, depth termination, native metrics, directional closure, all CSV tables, JSON and the offline report. The example uses two 512-spp reference stacks per control scene. Use it to check the workflow and interface.

The full work plan allows 9,072 arcs and 23,793,795,072 camera paths before reuse. Its two locked OEC directional sweeps, budget and restart procedure were exercised separately. The full high-sample experiment is a user-run campaign. No hardware HIP or GPU validation was available. The study uses the CPU double backend exclusively.

- GNU C++ 14.2.0. Make and CMake Release builds both passed all 20 host suites, including portable GPU math and host transport checks.
- Python 3.12 and NumPy 2.3.5. The Python suites cover the existing renderer, viewer, experimental optics, research, convergence, refinement, decisions and Fire lab, plus 14 stability checks. One optical parity test timed out under concurrent heavy CPU load and passed separately under its unchanged 20-second timeout.
- Regenerating the experimental optics reference changed only its version. The polarized absorption table check passed.
- Headless Chromium checked the new four-tab report online and offline, mobile and desktop layouts, slider normalization, zero weights, waiting for the first result, automatic refresh and loading the exact OEC dimensions back into Measure.
- The Linux work launcher ran detached and recovered from timed pauses. Tests exercise writer exclusion, manifest mismatch, capture truncation and missing data.

## Reproduce

From the project root with NumPy installed, run the following checks. Chromium tests require Playwright and a local Chromium executable.

```bash
make -j"$(nproc)" all test
cmake -S . -B build-cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build-cmake -j"$(nproc)"
ctest --test-dir build-cmake --output-on-failure
python3 tests/test_viewer.py --binary build/gemtrace
python3 tests/test_experiments.py --binary build/gemtrace
for suite in research convergence refinement decisions firelab stability; do
    python3 -m unittest discover -s tests -p "test_$suite.py" || exit 1
done
python3 tools/pleochroism.py --check
python3 tests/test_stability_browser.py --binary build/gemtrace --chromium "$(command -v chromium)"
GEMTRACE_PROFILE=smoke bash examples/stability-work.sh run
GEMTRACE_PROFILE=smoke bash examples/stability-work.sh verify
```

The [work profile instructions](stability.md) describe how to launch and monitor a larger study.
