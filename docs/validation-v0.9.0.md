# GemTrace 0.9.0 · Old European and modern brilliant

The refined Old European design had **32.2% more mean fire** and **24.9% more facet motion** than the independently optimized modern brilliant. It led on fire in 40 of 42 panes and on motion in 28 of 36 transitions. The modern brilliant returned **3.32 percentage points more light**, led on return in all 42 panes and had a smaller direct window. These are conditional results for this model, at equal width and different masses. The experiment does not establish a universally best diamond.

## Reproduce the study

Run from the project directory with Python 3.10 or later. The script uses the Python standard library. Use an empty output directory for a fresh study. `--resume` is for completed reports from the same run. The first command is compute intensive.

```bash
make -j"$(nproc)"
python3 tools/compare_cuts.py --refine --repeat --jobs 2 --threads 4 --output results/rocking
python3 tools/rocking_report.py results/rocking --output results/rocking.html
```

For a short look in the viewer, start either preset below and click **Measure cut**. Choose Stripboxes and Play to see the strongest difference in motion. Select Quick to reduce sampling. The [rocking guide](rocking.md) covers the score, other presets, exports and measurement limits.

```bash
python3 tools/viewer.py --port 0 --preset rock-oec-view
python3 tools/viewer.py --port 0 --preset rock-round-view
```

## Design and controls

The two families shared a 6.5 mm width, 3% girdle, clear diamond, polarization and dispersion on, no fluorescence, dark background, 30° camera field and maximum path depth 192. CPU double precision was used throughout. The observer shaded a 15° half-angle cone at 75% opacity. Each design was rocked ±8° along azimuths 25° and 115° under studio, soft-window and stripbox lighting with the same D65 spectrum. The separate light-rotation measurement was disabled. Each pane had equal weight. The two face-up samples are retained, one in each sequence.

No initial candidate in either family simultaneously met the earlier [single-view experiment](validation-v0.8.1.md) thresholds of 75% mean internal return, 2% mean extinction and 1% worst window on the new schedule. We screened the same data at those thresholds and used a common **70% mean return, 8% mean extinction and 1% maximum direct window** for selection. The new limits were a study choice. No recheck can rescue a cut that failed the grid screen. The score ranks `0.75 × mean fire + 0.25 × weakest fire` through the increasing utility `x / (0.01 + x)`. Motion was measured independently. No motion bonus was added to the fire objective.

| First grid | Table | Crown | Pavilion | Culet | Lower half |
| --- | --- | --- | --- | --- | --- |
| Old European | 40, 46.5, 53% | 38, 41, 44° | 39, 40.5, 42° | 2, 6, 10% | 40, 50, 60% |
| Brilliant | 54, 56, 58% | 33, 34.5, 36° | 40.2, 40.8, 41.4° | 0, 0.5, 1% | 75, 80, 85% |

Each local refinement held the selected culet and lower halves fixed and tested all 27 combinations of table ±1 percentage point, crown ±0.75° and pavilion ±0.25°, including the unmodified centre. This lets a refinement step move beyond a first-grid boundary. The modern brilliant's final pavilion is slightly shallower than the first grid. Its cut family is defined here by the model, table and facet proportions. No official cut grade was assigned.

| Search | Grid passes | Rechecks | Selected ID | Initial rank | Rechecked fire |
| --- | ---: | ---: | ---: | ---: | ---: |
| OEC | 26 / 243 | 6 | 4 | 2 | 0.014695 |
| Brilliant | 243 / 243 | 6 | 16 | 4 | 0.012342 |
| OEC local | 12 / 27 | 6 | 19 | 1 | 0.015381 |
| Brilliant local | 27 / 27 | 6 | 25 | 4 | 0.011825 |

Each grid used three angles, two arcs and three lights, giving 18 panes. Initial grids used 20 × 20 at 16 samples per pixel (spp) and seed 42. Refinements used 40 × 40 at 32 spp and seed 104. The 550 nm probe used 2 × 2 rays per pixel. The starting stone and five leading feasible challengers in each search were remeasured with seed + 1, four times the spp and a 4 × 4 probe. The four grids represent 540 candidate evaluations, including repeated centres. Rechecks add 24 evaluations.

## Independent comparison

The final measurement changed to seven angles per arc, 80 × 80, 192 spp, probe grid 2 and seed 271. Each design used 103,219,200 spectral paths. The 36 differences are between consecutive angles 2⅔° apart within one lighting setup and arc. Sampling a different angular step can change motion scores substantially.

| Refined stone | Table | Crown | Pavilion | Culet | Lower halves | Depth | Nominal mass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| OEC | 47.5% | 41° | 40.25° | 2% | 40% | 4.375 mm | 1.155 ct |
| Brilliant | 57% | 35.25° | 39.95° | 1% | 75% | 3.878 mm | 1.007 ct |

| Stone | Mean fire | Return | Mean Y | Extinction | Worst window | Motion | Flash area |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Refined OEC** | **0.014561** | **71.31%** | **0.6703** | **3.82%** | **0.715%** | **10.43%** | **3.94%** |
| **Refined brilliant** | **0.011015** | **74.63%** | **0.6800** | **4.02%** | **0.020%** | **8.36%** | **2.42%** |
| First OEC | 0.013051 | 71.05% | 0.6992 | 4.00% | 0.887% | 10.49% | 3.64% |
| First brilliant | 0.010400 | 74.81% | 0.6878 | 3.99% | 0.020% | 8.60% | 2.90% |
| v0.8.1 OEC winner | 0.010691 | 74.15% | 0.8265 | 2.31% | 0.405% | 10.34% | 5.38% |
| Reference OEC | 0.013060 | 71.79% | 0.7111 | 4.49% | 2.708% | 9.61% | 3.04% |
| Reference brilliant | 0.009248 | 74.92% | 0.7555 | 4.79% | 0.000% | 8.74% | 3.68% |

The v0.8.1 winner retained higher brightness and larger flash area than the refined OEC. The original reference OEC failed the window cap. Comparing the refined stone against an optimized brilliant and measuring a rocking sequence gives a different answer from the earlier face-up comparison against a fixed reference.

| Rig | OEC fire | Brilliant fire | OEC motion | Brilliant motion |
| --- | ---: | ---: | ---: | ---: |
| Studio | 0.017529 | 0.014011 | 11.54% | 10.53% |
| Soft window | 0.010813 | 0.007883 | 6.15% | 4.22% |
| Stripboxes | 0.015339 | 0.011151 | 13.62% | 10.32% |

The weakest returns were 70.26% and 73.76%. The peaks in extinction reached 15.77% and 16.62%. **Neither refined design passes an 8% limit in every pane.** Studio lighting accounts for the excursions. The mean facet chromaticity changes were 0.006596 and 0.004847 Δu′v′. These are model signals. Neighbouring frames share random numbers and are correlated observations.

### Second yaw and seed

A second 42-pane check used seed 991 and azimuths 36.25° and 126.25°. It changed both seed and orientation, so it measures sensitivity to that combination. It does not isolate Monte Carlo uncertainty.

| Stone | Mean fire | Return | Extinction | Worst window | Motion |
| --- | ---: | ---: | ---: | ---: | ---: |
| Refined OEC | 0.014409 | 71.19% | 3.79% | 0.667% | 10.68% |
| Refined brilliant | 0.010912 | 74.60% | 4.22% | 0.013% | 8.86% |
| First OEC | 0.013427 | 70.97% | 4.06% | 0.825% | 10.48% |
| First brilliant | 0.010169 | 74.75% | 4.24% | 0.013% | 8.63% |

At the second yaw the refined OEC led on mean fire by 32.1% and on motion by 20.4%. The refined brilliant led on return by 3.41 percentage points.

## Manufacturing sensitivity

For each of the four selected geometries, 12 one-at-a-time perturbations shifted crown or pavilion by ±0.2° and table, girdle, culet or lower halves by ±0.005 of width or normalized length. These tests used the original 18-pane schedule at 24 × 24, 32 spp and seed 307. All 48 perturbed geometries passed the shared average limits at this screening resolution.

| Refined stone | Minimum mean return | Largest window | Fire interval among perturbations |
| --- | ---: | ---: | ---: |
| OEC | 70.88% | 0.735% | 0.014462–0.016550 |
| Brilliant | 74.26% | 0.000% | 0.009960–0.013619 |

The +0.2° pavilion change gave the lowest fire for both refined stones at this resolution. Small windows can fall between probe rays, as the refined brilliant comparison shows. These checks exclude joint errors, individual facet indexing errors and material variation. Use the exported diagram and CSV for discussion with a cutter.

## External ASET photograph

A separate comparison used the [Vanora 6677 listing](https://www.vanoradiamond.com/lab-grown-diamonds/old-european/1-18-carat-d-vvs2-6677/) and its [scope photograph](https://video360view.com/imaged/101350D/ASET.jpg). That stone is distinct from the optimized designs. We used mean diameter 6.585 mm, table 53%, crown 38.8°, pavilion 40.3° and girdle 4.1%. The 7% culet and 54% lower halves were assumptions. The model has no measured 3D scan of this stone.

At 256 × 256 with a 4 × 4 probe, comparing the simulated map against itself gave 100% agreement among classified pixels. The [local colour comparison](rocking.md#angular-light-maps-and-a-real-photograph) with the external photo used automatic rotation, no further shifts and 100% scale.

| Field of view | Fitted rotation | Pixel agreement | Classified area | Expected from colour shares |
| --- | ---: | ---: | ---: | ---: |
| 30° | 350° | 46.88% | 96.96% | 37.62% |
| 5° | 36° | 62.75% | 96.99% | 48.13% |

At 5° the model classified 16.88% of pixels as blue versus 5.56% in the photo. The narrow field improved agreement, but the physical camera geometry, band calibration and full cut are unknown. The same image was used to fit rotation and evaluate agreement. This is exploratory and cannot validate a commercial grade. Only the model maps and aggregate comparison numbers are included with the results.

## Validation record

- The Make build and all 17 CMake/CTest targets passed. The new C++ test checks known facet signals, occlusion, observer direction and opacity, float conversion, angular boundaries and energy, aggregation against independent renders, frame counts, worker determinism and hard limits.
- All 59 CLI, HTTP, viewer and Node tests and three Chromium workflows passed. Tests cover both grids, measurement, playback, data downloads, cancellation, local ASET matching, motion with N3, invalid options, perturbations, OBJ safety and CSV plane reconstruction.
- The v0.8.1 CPU executable and this build produced identical PNGs and linear PFMs in 37 scenes. A passive analysis and constrained 27-design search agreed on all prior non-timing performance fields. The N3 pump and passive energy checks covered 11 cuts and three diamond materials.
- AddressSanitizer and UndefinedBehaviorSanitizer passed the new C++ fixture and a 12-pane CLI analysis with all tolerance groups. Leak detection was disabled.
- The HIP SDK compiled the gfx1201 target, including the device runtime fixture, and the host suite passed. The runtime fixture skipped with code 77 because this machine has no HIP device. [Native instructions](installation.md) cover the RX 9070 gate.
- The experiment audit checked per-pane means, extremes, transitions, energy budgets, score ordering, design parameters, generated PNG dimensions, SVG structure and exported facet planes. It counted 1,480,955,904 spectral paths including the grids, confirmations, 11 comparison measurements and sensitivity studies. No spectral path reached the configured depth limit. This total excludes the directional probe and ASET maps.
