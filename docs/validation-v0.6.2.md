# GemTrace v0.6.2 validation

26 December 2026 · Maximum fire with a minimum internal light return

## Old European diamond

Three searches used the same 6.5 mm Old European cut with a 12% culet, 43% table, 40° crown and 41° pavilion. The grid covered 39%, 43% and 47% tables, 37°, 40° and 43° crowns, and 39°, 41° and 43° pavilions. Every search used the maximum-fire objective.

The viewing elevation was 89.9° with 0° yaw. The scalar return reference used 550 nm. Lighting was Stripboxes with size 0.8, fill 0.25, rotation 20°, a dark surround and +0.7 EV. The exposure setting only affects the displayed images.

### Search results

The initial CPU double pass used 40 × 40 pixels, 32 samples per pixel (spp), seed 42 and a 2 × 2 directional grid. The confirmation pass used 128 spp, seed 43 and a 4 × 4 grid. Each search traced 6,604,800 spectral paths with zero depth stops. Each row below reports the winning finalist's confirmation.

| Minimum | Grid passes | Eligible after recheck | Winner | Table | Crown | Pavilion | Return | Fire Δu′v′ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Off | 27 | 27 | 15 | 39% | 43° | 41° | 55.18% | 0.03911 |
| 65% | 8 | 8 | 18 | 47% | 40° | 41° | 69.89% | 0.01773 |
| 70% | 3 | 2 | 23 | 47% | 37° | 43° | 71.14% | 0.01173 |

At 70%, candidate 18 ranked first on the initial grid. Return fell from 70.156% to 69.886% on recheck. GemTrace retained the measurements, excluded the cut and selected candidate 23. Eligibility counts include grid passes outside the shortlist. Only confirmed finalists can win when rechecking is enabled.

### Independent measurements

Each of the three selected designs and the baseline was measured separately at 96 × 96, 192 spp, seed 44 and a 4 × 4 directional grid per pixel. All four measurements completed without depth stops.

| Design | Internal return | Fire Δu′v′ | Direct window |
| --- | ---: | ---: | ---: |
| Starting geometry | 65.39% | 0.01378 | 12.26% |
| Unconstrained winner | 55.06% | 0.02576 | 20.21% |
| 65% winner | 69.72% | 0.01717 | 6.93% |
| 70% winner | 71.09% | 0.01023 | 4.05% |

The 65% winner gained 4.32 percentage points of return and 24.7% in the fire metric over the starting cut in the independent run. Fire was sensitive to resolution and seed, particularly for the unconstrained winner. This is a comparison of sampled designs under a specified light. These results establish neither a global optimum nor a laboratory grade. The return reference is scalar and directional, excludes surface reflection, and applies to one wavelength and camera orientation.

## Software checks

| Area | Result |
| --- | --- |
| CPU builds | All 14 Make suites and 14 CMake tests passed with GCC 14.2 on Linux x86-64. |
| HIP build | ROCm SDK Core 7.13.0 built and linked the renderer and native test for gfx1201. All 14 HIP-linked host suites passed. With no detected GPU, automatic selection disclosed CPU double fallback and completed a constrained search. The native test skipped with code 77. Device execution remains unverified. |
| Interface | 44 Python, HTTP, CLI and JavaScript tests passed. They cover percentages, ranges, empty feasible sets, exclusion reasons, exact thresholds, combined limits, rank and margin exports, zero dispersion and replacement candidates. |
| Browser | Playwright and Chromium exercised cut comparison, plot selection, switching between passes, changing a limit, stale-result protection, exports, undo, cancellation and no qualifying design. Layout checks covered widths from 320 to 1320 px. |
| Existing objectives | The five previous presets and one custom-weight case reproduced the v0.6.1 numerical search reports with the return limit disabled. Comparison excluded timing and newly added fields. |
| Boundary behaviour | At a 75% minimum, the 16 × 16 five-step pavilion test rejected the grid leader when its return fell from 75.155% to 74.711% and filled its slot with the next challenger. At a 76.3% minimum in a 12 × 12 test, both initially eligible designs failed recheck and the winner was null. |
| Cut and material coverage | 27-candidate searches across all eleven procedural cut families, plus three-candidate searches for 20 scalar presets and all 11 supported uniaxial modes. Every directional balance closed within 1e−10. The five material cases with no eligible design correctly returned no winner. |
| Largest search | A 343-design Old European grid with a 65% return limit had 131 initial passes and 130 remaining after recheck. One challenger failed and was replaced. The search traced 2,402,304 spectral paths with zero depth stops at 16 × 16 and 8 spp, with confirmation at 32 spp. This was a low-resolution coverage test. |
| Sanitizers | AddressSanitizer and UndefinedBehaviorSanitizer passed the optical and optimization suites and a 27-candidate constrained CLI search including preview export. Leak detection was disabled because LeakSanitizer cannot operate under tracing in this environment. |

## Repeat the experiment

From the source root, use these commands for the CPU build, test suites, searches and independent measurement of the 65% winner.

```bash
make -j"$(nproc)" all test
python3 tests/test_viewer.py --binary build/gemtrace

common=(--material diamond --cut old-european --culet 0.12
        --light stripboxes --light-size 0.8 --light-fill 0.25
        --light-rotation 20 --background dark --exposure 0.7
        --yaw 0 --elevation 89.9 --probe-nm 550 --backend cpu)

for minimum in 0 0.65 0.70; do
    ./build/gemtrace optimize "${common[@]}" \
        --table-span 0.04 --crown-span 3 --pavilion-span 2 --steps 3 \
        --objective fire --min-return "$minimum" --confirm 3 \
        --width 40 --spp 32 --seed 42 \
        --output "renders/local/oec-$minimum.json"
done

./build/gemtrace analyze "${common[@]}" \
    --table 0.47 --crown 40 --pavilion 41 \
    --width 96 --spp 192 --seed 44 --probe-grid 4 \
    --output renders/local/oec-confirm-65.json
```

Run the optional browser test with `python3 tests/test_viewer_browser.py --binary build/gemtrace` in an environment with Python Playwright and Chromium. The viewer has no Playwright dependency. For a native RX 9070 test with a compatible HIP SDK and a visible device, use the following commands.

```bash
make -j"$(nproc)" hip GPU_ARCH=gfx1201
./build-hip/gemtrace devices
make gpu-check GPU_ARCH=gfx1201
```
