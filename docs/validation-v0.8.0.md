# GemTrace v0.8.0 validation

Tested on Linux with the CPU reference and a HIP build targeting gfx1201. No GPU was exposed here. The HIP runtime fixture reported a skip with exit code 77. The device check below is still required for native results.

## Fluorescence-aware search

The [quick Glow example](optimization.md#fluorescence-objectives) used the Old European cut, 12% culet, N3 fluorescence and mixed soft-window lighting. The viewer searched 27 designs at 32 × 32 with 16 spectral samples per pixel, then checked the starting cut and three challengers at 64 spp with a new seed. Nine cuts met the 65% minimum internal return and ten percentage point maximum loss of contrast. Candidate 22 won the recheck.

To check whether the gain persisted, I measured the two cuts again at 96 × 96, 128 spp, a 4 × 4 directional grid and seeds 104, 105 and 106. Values below are averages across these three seeds. The deterministic probe gives the same return at every seed.

| Quantity | Starting stone | Selected stone |
| --- | ---: | ---: |
| Table ratio | 0.43 | 0.46 |
| Crown angle | 40° | 38° |
| Pavilion angle | 41° | 39.5° |
| Passive return | 65.42% | 66.69% |
| Added Y from UV | 0.04488 | 0.05104 |
| Change in P10 | 0.03076 | 0.03180 |
| Contrast loss | 6.00 pp | 6.77 pp |
| Combined mean Y | 0.28025 | 0.26251 |

The selected geometry gained 13.7% more luminance from UV. Its combined mean Y was 6.3% lower. All three seeds gave the same direction for both differences. Choose the custom brightness weight when the goal is total brightness. The result depends on the cut grid, lighting, camera, sampling and illustrative material parameters. These measurements do not establish a global optimum.

Reproduce the additional measurements from the project root.

```bash
for seed in 104 105 106; do
    for choice in start selected; do
        if [ "$choice" = start ]; then
            table=.43 crown=40 pavilion=41
        else
            table=.46 crown=38 pavilion=39.5
        fi
        ./build/gemtrace analyze --cut old-european --culet .12 --material diamond \
            --table "$table" --crown "$crown" --pavilion "$pavilion" \
            --yaw 25 --elevation 89.9 --light soft-window --light-fill .05 \
            --light-size 1.1 --light-rotation 20 --exposure .7 --background dark \
            --fluorescence n3 --uv-power .30 --visible-scale .45 --quantum-yield .8 \
            --width 96 --spp 128 --probe-grid 4 --seed "$seed" \
            --output "renders/local/validation/$choice-$seed.json"
    done
done
```

The contrast-limit fixture also forces a failed recheck. In a seven-cut round search the initial leader lost about 3.845 points at the higher sample count, exceeding a 3.7 point limit. The replacement lost about 3.535 points and won. At 3.4 points the shortlist was exhausted and no winner was reported.

## Map and compatibility checks

- The [1024 × 1024 example](performance.md#single-view-maps) traced 67,108,864 primary rays and 24,160,308 stone hits. Its return PNG matched the previous standalone high-resolution result byte for byte.
- The new linear return and window buffers matched Measure exactly on non-square fixtures at grids of 2, 4 and 8. Single-thread and multithread runs matched. Tests cover all eleven cuts at 0°, the dense 16 × 16 grid, finite colours and worker error propagation.
- 37 legacy CPU render cases produced identical PNG and PFM files against v0.7.0 with the HIP fix. The passive measurement and constrained fire ranking also matched after excluding timing and new fields. All 33 cut and diamond combinations passed UV energy and passive conservation checks.
- Tests cover both UV objectives, zero-signal rejection, legacy and extended custom weights, inclusive constraints, matching preview stages and CSV exports.

## Build and viewer checks

| Check | Result |
| --- | --- |
| Make and CMake Release | 16 host suites passed in each |
| Viewer, HTTP, CLI and JavaScript | 53 tests passed |
| Chromium with Playwright | Both end-to-end workflows passed |
| AddressSanitizer and UndefinedBehaviorSanitizer | Maps, optimizer, performance and fluorescence passed. Leak detection was disabled because the runner could not start LeakSanitizer. |
| HIP gfx1201 | Compiled and linked. Host suites passed. No device available for native execution. |

The browser workflows cover preview switching, stale results, apply and undo, comparison maps, cancellation, downloads and narrow displays. The HIP runtime suite includes a constrained Glow search and passive return comparison in addition to the boundary, precision and transport fixtures.

```bash
make -j"$(nproc)" all test
python3 tests/test_viewer.py --binary build/gemtrace
python3 tests/test_viewer_browser.py --chromium /path/to/chromium
cmake -S . -B build-cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build-cmake -j"$(nproc)"
ctest --test-dir build-cmake --output-on-failure
```

On a machine with the RX 9070 and HIP SDK installed, use the [GPU setup](gpu-setup.md) and run the native gate.

```bash
make hip GPU_ARCH=gfx1201 -j"$(nproc)"
./build-hip/gemtrace devices
make gpu-check GPU_ARCH=gfx1201
```
