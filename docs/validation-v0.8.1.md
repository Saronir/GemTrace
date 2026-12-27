# GemTrace v0.8.1 validation and Old European cut study

The refined grid selected a **47.5% table, 38.75° crown, 42° pavilion, 2% culet and 40% lower halves**. At 256 × 256 and 512 samples per pixel, it returned 76.32% of the probe energy, with 0.66% extinction and 0.44% worst direct window. It scored 2.13 times the reference brilliant's fire under studio lighting. The 0.12 percentage point return advantage is small. The two cuts have similar directional return in this view.

For a brighter alternative, keep the same dimensions and reduce the crown angle to **38°**. That design gave up 2.4% of the selected cut's fire while gaining 7.4% in mean luminance. For a larger opening, try the 6% culet below.

## Search design

Maximize [fire](performance.md#spectral-metrics) subject to at least **75% internal return**, at most **2% extinction** and at most **1% whole-stone direct window** in the current view and in every view of the tilt sweep. Return is a scalar 550 nm probe fraction with surface reflection excluded. Extinction measures the share of interior pixels at or below one tenth of mean Y. Fire measures a luminance-weighted chromaticity difference between dispersive and frozen-index renders.

Both [grids](optimization.md#old-european-fire-experiment) used clear diamond, 6.5 mm width, a 3% girdle, studio lighting with D65, a dark background, 25° yaw and 89.9° elevation. Dispersion and polarization were on, fluorescence and polarizers off. Tilt was 8° and light rotation was 10°. The measurements used CPU double precision. Each grid midpoint was its own baseline. Both reference designs were measured separately.

| Stage | First grid | Refined grid |
|---|---:|---:|
| Distinct designs | 243 | 243 |
| Grid seed at 40 × 40, 32 spp, 2 × 2 probe | 42 | 104 |
| Met all three limits on initial grid | 6 | 46 |
| Recheck seed at 40 × 40, 128 spp, 4 × 4 probe | 43 | 105 |
| Total rechecks including midpoint | 7 | 15 |
| Passed recheck and original grid | 6 | 10 |
| Selected candidate ID | 48 | 184 |
| Selected fire on recheck | 0.016190 | 0.017649 |

The first grid's remaining 237 designs failed first on return (234), extinction (1) or windowing (2). On the refined grid the first three by initial fire rank all missed the return floor on recheck. Four challengers and the midpoint failed remeasurement. The optimizer tested additional challengers until ten qualified. Candidate 184 started at grid rank 12. Another 31 designs passed the initial screen but were outside the rechecked group. All 486 sets of five input coordinates were distinct.

## High-sampling comparison

Each row used seed 42, 256 × 256 pixels, 512 spp, 16 directional rays per pixel and three spectral passes totalling 100,663,296 paths. The model uses the same width for every stone. Its depth and nominal mass vary. The reference rows repeat the v0.8.0 OEC and round brilliant inputs on the same v0.8.1 CPU build as the contenders.

| Stone | Table | Crown | Pavilion | Culet | Lower half | Depth / width | Est. ct |
|---|---:|---:|---:|---:|---:|---:|---:|
| Reference OEC | 46% | 40° | 40.5° | 6% | 54% | 65.80% | 1.142 |
| Round brilliant | 56% | 34.5° | 40.8° | 0% | 70% | 61.28% | 1.019 |
| First 48 | 46.5% | 38° | 42° | 2% | 50% | 68.02% | 1.138 |
| First 49 | 46.5% | 38° | 42° | 2% | 40% | 68.02% | 1.142 |
| First 207 · open | 53% | 38° | 42° | 6% | 50% | 63.68% | 1.114 |
| Refined 208 | 47.5% | 38° | 42° | 3% | 40% | 67.18% | 1.139 |
| Refined 211 | 47.5% | 38° | 42° | 2% | 40% | 67.63% | 1.139 |
| Refined 184 | 47.5% | 38.75° | 42° | 2% | 40% | 68.19% | 1.151 |

| Stone | Return | Extinction | Worst window | Fire | Mean Y | Scintillation |
|---|---:|---:|---:|---:|---:|---:|
| Reference OEC | 72.75% | 3.62% | 2.66% | 0.014450 | 1.0405 | 0.1715 |
| Round brilliant | 76.20% | 0.84% | 0.00% | 0.007639 | 1.2235 | 0.2290 |
| First 48 | 75.63% | 0.44% | 0.42% | 0.015636 | 1.1740 | 0.2469 |
| First 49 | 76.26% | 0.95% | 0.42% | 0.015645 | 1.2014 | 0.2171 |
| First 207 · open | 76.29% | 0.81% | 0.63% | 0.013422 | 1.2771 | 0.2175 |
| Refined 208 | 76.30% | 1.29% | 0.64% | 0.015820 | 1.2179 | 0.2163 |
| Refined 211 | 76.49% | 1.02% | 0.35% | 0.015849 | 1.2215 | 0.2157 |
| **Refined 184** | **76.32%** | **0.66%** | **0.44%** | **0.016243** | **1.1372** | **0.2735** |

Relative to the reference OEC, the refined winner gained 3.57 percentage points in return, 12.4% in fire and 9.3% in brightness. Its mean Y was 7.1% below the brilliant. The 6% opening retained the original culet size and gave 4.4% more mean Y than the brilliant. First 48 and 49 changed order at higher sampling, with a difference below 0.000010 in fire.

The design at 42° pavilion, 2% culet and 40% lower halves touches three bounds of the original search. It is the best fire result measured among these finalists for the specified view. The small opening and short halves give a different look from the reference OEC. This experiment establishes neither a unique optimum nor a grading rule. The fire ratio describes a simulated colour difference. It cannot count visible flashes.

## Seed and lighting sensitivity

At 96 × 96, 128 spp and a 2 × 2 probe, all three additional studio seeds preserved the ordering between refined 184, first 49 and the brilliant. Each of these nine runs met the limits. Return uses the deterministic probe and does not change with the spectral seed.

| Seed | Refined 184 fire | First 49 fire | Brilliant fire |
|---|---:|---:|---:|
| 271 | 0.017516 | 0.016417 | 0.007658 |
| 503 | 0.017070 | 0.016200 | 0.007338 |
| 827 | 0.016247 | 0.016082 | 0.008101 |

A separate matched test held seed 42 at the same lower sampling level and changed only the light rig. Fire scores below are specific to each light. The conventional OEC still missed the geometric limits under every rig.

| Light | Refined 184 | First 207 · open | Reference OEC | Brilliant | Refined / brilliant |
|---|---:|---:|---:|---:|---:|
| Studio | 0.017248 | 0.013654 | 0.015011 | 0.007574 | 2.28× |
| Soft window | 0.009197 | 0.008543 | 0.008770 | 0.005008 | 1.84× |
| Stripboxes | 0.008230 | 0.010818 | 0.011423 | 0.007594 | 1.08× |

## Reproduce the comparison

From the project root, choose one viewer preset per session. Select **Optimize cut** for a search, or **Measure cut** for a finalist. Use CPU double to match these results. For refined 211, load `oec-finalist` and change only the crown to 38°.

```bash
python3 tools/viewer.py --port 0 --preset oec-fire
python3 tools/viewer.py --port 0 --preset oec-refine
python3 tools/viewer.py --port 0 --preset oec-finalist
python3 tools/viewer.py --port 0 --preset oec-open
```

Measure the fire winner directly in the terminal.

```bash
./build/gemtrace analyze --cut old-european --material diamond --diameter 6.5 --girdle .03 \
  --table .475 --crown 38.75 --pavilion 42 --culet .02 --lower-half .40 \
  --light studio --background dark --yaw 25 --elevation 89.9 --probe-nm 550 \
  --width 256 --spp 512 --probe-grid 4 --seed 42 --output renders/local/oec/refined.json
```

## Release checks

- All 16 Make host suites and 16 CMake Release tests passed, including 45,469 geometry checks and 1,903 optimizer checks. The new coverage includes facet geometry, unchanged defaults, invalid combinations, locked axes, exact limits, off-axis windows, recheck failures, replacements and empty searches.
- All 55 CLI, API and viewer integration tests and two Chromium workflows passed. All four launcher presets were checked on desktop and narrow layouts. The viewer exports both axes, both caps and the recheck measurements. Applying and undoing a cut restores the associated facet geometry.
- The CPU geometry and optimizer tests and a CLI constraint search passed AddressSanitizer and UndefinedBehaviorSanitizer. Leak checking was disabled because LeakSanitizer could not run under the host tracer.
- All 37 legacy render pairs matched v0.8.0 byte for byte in PNG and PFM. Passive analysis and the existing 27-cut constrained search matched after excluding timing and new fields. The 33 paired N3 cases across eleven cuts and three diamond materials passed pump and probe balance checks.
- Independent checks recomputed feasibility, confirmed winners, five-view maxima, probe energy closure and CSV selections. The two searches, eight full-size analyses and 21 sensitivity runs totalled 967,790,592 spectral paths with zero spectral depth stops. The reference probe fractions agreed with the earlier HIP-based reports to within 10⁻¹². Those probes always use the CPU.
- The HIP build for `gfx1201` compiled, passed the host suites and exercised automatic CPU fallback. No HIP device was exposed here. The native fixture returned skip status 77. A new adjusted OEC case is included for device testing.

Run the native test on the RX 9070 in a configured HIP environment.

```bash
make -j"$(nproc)" hip GPU_ARCH=gfx1201 &&
make gpu-check GPU_ARCH=gfx1201
```
