# GemTrace 0.10.0 · optical benchmarks and the repeated cut search

**The OEC shows more colour change in the three rendered scenes. The brilliant returns more light.** In a separate overhead point-source experiment, the brilliant has the larger streak score at the two optimized geometries. Matching lower halves changes that ordering. These conclusions apply to the simulated cuts, lights and measures below. Neither design is a universal optimum.

## Reproduce the experiment

Run from the project root with Python 3.10 or later. Use new output directories for an independent run. Computation is substantial. For just the paper tests, omit the first Python command and the `--study` argument on the next two. The final command combines both studies for offline use.

```bash
make -j"$(nproc)"
python3 tools/compare_cuts.py --refine --repeat --jobs 2 --threads 4 --output results/rocking
python3 tools/reproduce.py --threads 4 --study results/rocking --output results/papers
python3 tools/verify_papers.py results/papers --study results/rocking
python3 tools/rocking_report.py results/rocking --papers results/papers --output results/study.html
```

`reproduce.py --section` accepts `gia`, `curves`, `sasian`, `convergence`, `finalists`, `ablation` or `all`. The last two individual studies need the refined search JSON. The verifier checks a complete set of reference measurements and writes `by-cut.csv`. `--study` also checks the winners against the native geometries and controlled comparisons. The verifier separates numerical consistency from scientific agreement. The [methods and paper links](literature.md) specify the choices that limit the comparison.

## GIA · diffuse light

The following are weighted light returns for the 64-facet girdle. Each row uses 524,288 accepted samples with seed 42. Values in the published column come from Hemphill et al. (1998), Figs. 4, 5 and 7, accompanying text and Table 1. The named designs inherit the reference values for the remaining dimensions.

| Geometry | Published | Simulated | Difference | Sampling SE |
| --- | ---: | ---: | ---: | ---: |
| Reference | 0.283 | 0.28279 | −0.00021 | 0.00021 |
| Crown 25° | 0.299 | 0.29855 | −0.00045 | 0.00027 |
| Crown 35° | 0.282 | 0.28113 | −0.00087 | 0.00022 |
| Crown 45° | 0.220 | 0.22006 | +0.00006 | 0.00018 |
| Pavilion 38° | 0.272 | 0.27269 | +0.00069 | 0.00014 |
| Pavilion 43° | 0.270 | 0.27173 | +0.00173 | 0.00015 |
| Crown 23°, table 65% | 0.288 | 0.28385 | −0.00415 | 0.00025 |
| Australian Ideal | 0.281 | 0.27925 | −0.00175 | 0.00019 |
| Watermeyer | 0.279 | 0.27815 | −0.00085 | 0.00021 |
| Suzuki Brilliance | 0.252 | 0.25184 | −0.00016 | 0.00023 |

The mean absolute error is **0.001091**. The paper also gives 0.282 in Fig. 5 for the reference and 0.285 in the Fig. 7 caption for the shallow crown. The comparison consistently uses the Fig. 7 text and labels. With a second seed (3701) and 2,097,152 paths, the reference gives 0.282924 ± 0.000076 and the shallow crown gives 0.284092 ± 0.000111 (one sampling SE). More sampling does not explain the shallow-crown difference. Differences in geometry, spectral range, index and numerical treatment remain possible contributors. See `wlr.csv` and `sampling.csv`.

## GIA · point-source fire

Reinitz et al. (2001) give the structure of the dispersed coloured light return integral. The visibility curve and exact area construction are underdetermined. **The GemTrace proxy has its own scale.** We compared trends across 47 sampled proportions in the seven one-variable slices of Fig. 10. Several include the same reference point. The calculations hold other variables fixed and use no fit to the paper.

| Variable | Reconstruction against the published trend |
| --- | --- |
| Crown | Fairly level at 24°, 34° and 38°, then a marked rise at 46°. The coarse sample cannot resolve the two local maxima. |
| Pavilion | Overall decline and a rise near 40.5°. The largest sampled value occurs at 36°, missing the reported 38.5° peak. |
| Table | 54% leads and 58–64% forms a plateau. The simulated score rises at 66–68%, where the paper reports a further fall. |
| Star | Only the 34° crown was sampled. The 56%, 64% and 70% scores lie within 1% of one another. The calculation does not isolate the reported optimum near 64–65%. |
| Lower halves | The proxy rises from 391.55 at 45% to 984.52 at 85%, then reaches 986.83 at 95%. This misses the reported final decline. The alternative arc integral changes from 29.292 at 85% to 29.260 at 95%. |
| Girdle | A weak, uneven variation of about 3% from minimum to maximum over 1.8–4.4%. |
| Culet | The score falls overall from 770.10 at a point to 751.61 at 20%, with an upward step at 15%. |

`fire.csv` and `additional.csv` report both calculations and maximum per-wavelength residual. The 56% table reference yields 769.418 and arc integral 22.0853. An independent full-crown beam run yielded about 22.086 for the integral. Changing image resolution and thread count leaves the numerical proxy unchanged. The curves establish partial agreement with the published trends.

## Sasián et al. · projected area

The 53% table, 34.5° crown, 40.7° pavilion reference uses 80% lower halves and 50% stars. The face-up comparison is against Fig. 9 at a 250 mm eye distance. At 384 × 384 there are 106,940 projected hits.

| Region | Published | GemTrace | Difference in percentage points |
| --- | ---: | ---: | ---: |
| Middle (red) | 67.0% | 68.87% | +1.87 |
| High (blue) | 20.5% | 20.24% | −0.26 |
| Low (green) | 7.2% | 5.61% | −1.59 |
| Leakage | 5.3% | 5.28% | −0.02 |

At 1024 × 1024, red is 68.82% and leakage is 5.33%. The discrepancy in the red and green areas survives refinement. The 64-pixel overview is best used to locate patterns. See `resolution.csv` for six widths.

The 390 face-up cells span 24.5–38.5° crowns at 1° intervals and 38.5–43.5° pavilions at 0.2°. Both cutter lines pass through the reference, with pavilion slopes −0.2 and +0.2 per degree of crown. Each of the 30 line entries was traced at seven tilts from −15° to +15° in 5° steps at 144 × 144. The 210 views include the centre design on both lines. Five map layers are stored for every view. The three lower-half/star examples in Figs. 42–44 were run at 320 × 320. No primary ray remained unresolved in this study.

| Four designs selected by the authors | Mean red | Mean leakage | Mean forward area above 6.4 mm | Leakage rank of 15 |
| --- | ---: | ---: | ---: | ---: |
| C33.5° / P40.9° | 64.10% | 3.09% | 15.02% | 5 |
| C34.5° / P40.7° | 63.04% | 2.73% | 16.27% | 2 |
| C35.5° / P40.5° | 61.83% | 2.69% | 18.61% | 1 |
| C36.5° / P40.3° | 60.59% | 2.75% | 20.06% | 3 |

These ranks use ascending mean primary leakage along the main line. All four published choices fall in the lowest five. The authors also considered the distribution of contrast, fire and scintillation events. This check neither reproduces a human judgment nor selects an identical top four by the paper’s method.

## Repeated OEC and brilliant searches

We retained the [v0.9.0 parameter grids](validation-v0.9.0.md#design-and-controls), seeds and objective to compare the same question under new tests. The search maximizes a monotone transform of 75% mean scene fire plus 25% weakest-pane fire. A candidate must reach 70% mean return, stay below or at 8% mean extinction and stay at or below 1% worst direct window. Individual panes can exceed the extinction limit. Motion and literature metrics are independent measurements after selection. Each family has its own proportion ranges.

Two 243-cell grids and two 27-cell refinements made 540 candidate evaluations plus 24 rechecks. Respectively 26 and 243 initial candidates and 12 and 27 refined candidates passed screening. Each search used 18 panes. Final measurements used 80 × 80, 192 samples per pixel, seed 271, two seven-angle ±8° arcs at 25° and 115°, and studio, soft-window and stripbox lights. Clear diamonds had equal 6.5 mm width, 3% girdles, different masses, no fluorescence and a 15° observer cone with 75% opacity. The 42 views per stone yield 36 adjacent transitions. The two near-face-up centre frames use the renderer’s 89.9° elevation. Primary literature maps use exact zero tilt.

| Refined geometry | Old European | Brilliant |
| --- | ---: | ---: |
| Table | 47.5% | 57% |
| Crown | 41° | 35.25° |
| Pavilion | 40.25° | 39.95° |
| Culet | 2% | 1% |
| Lower halves | 40% | 75% |
| Nominal mass | 1.155 ct | 1.007 ct |

| Metric | Old European | Brilliant |
| --- | ---: | ---: |
| Mean scene fire (Δu′v′) | 0.014561 | 0.011015 |
| Mean internal return | 71.31% | 74.63% |
| Mean Y | 0.6703 | 0.6800 |
| Mean extinction | 3.82% | 4.02% |
| Worst direct window | 0.715% | 0.020% |
| Facet motion | 10.43% | 8.36% |
| Flash area | 3.94% | 2.42% |
| WLR ± sampling SE | 0.22526 ± 0.00014 | 0.27554 ± 0.00013 |
| DCLR proxy | 528.54 | 613.98 |
| Face-up primary leakage | 2.25% | 0.009% |
| Mean tilted primary red | 66.31% | 57.01% |
| Mean forward area above 6.4 mm | 28.64% | 10.66% |

The OEC led on scene fire in 40/42 panes and motion in 28/36 transitions. Its mean advantages were 32.2% and 24.9%. The brilliant led on internal return in 42/42 panes by 3.32 percentage points on average. Larger dispersion at the eye indicates opportunity for a flash. Visible colour depends on the source and observer. Diffuse weighted return, the near-face-up probe and projected ray areas have different denominators. The new scores use the **same native 16-face girdles** as the search, 524,288 diffuse samples and 256-pixel primary maps at both azimuths.

At yaw 36.25° and seed 991 the refined designs gave scene fire 0.014409 vs 0.010912, motion 10.68% vs 8.86%, and internal return 71.19% vs 74.60%. This changes seed and azimuth together. It is one robustness check. All 48 one-at-a-time manufacturing perturbations passed the study limits at screening resolution. The search, confirmations, controls, sensitivity and second yaw total 1,480,955,904 spectral paths and 462 final panes. Separate probes and reference studies are excluded.

## What the lower halves change

Holding the other dimensions of each winner fixed, we reran both fire tests at five common lengths with no constraints. Scene values here use 48 × 48, 64 spp, 42 panes and seed 271. These ten additional measurements used 123,863,040 spectral paths. Compare within the table because Monte Carlo noise can raise the displacement between two chromaticities.

| Length | OEC scene | Brilliant scene | OEC streaks | Brilliant streaks | OEC motion | Brilliant motion |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 40% | 0.01584 | 0.01397 | 528.54 | 328.64 | 12.08% | 12.33% |
| 50% | 0.01552 | 0.01299 | 533.41 | 341.99 | 10.84% | 11.44% |
| 60% | 0.01527 | 0.01181 | 613.25 | 442.69 | 9.94% | 10.49% |
| 75% | 0.01454 | 0.01180 | 795.12 | 613.98 | 8.85% | 9.11% |
| 85% | 0.01535 | 0.01166 | 1127.62 | 939.55 | 9.06% | 9.18% |

At matched lengths the OEC led both fire tests at all five settings. The brilliant had slightly higher motion at all five. These small motion margins come from one coarser sweep and may be sensitive to sampling. Varying lower halves outside their original search ranges also changes the visual character of both cuts. The original comparison cannot establish a general advantage for either cut family.

## Release checks

- All 18 Make and 18 CTest suites passed, including energy closure, reference geometry, long internal paths, map area, thresholds, symmetry, worker determinism and a resolution-independent streak result. Geometry, literature and a three-frame native OEC run were also exercised under AddressSanitizer and UndefinedBehaviorSanitizer.
- 63 Python request, HTTP, UI and CLI tests and four Chromium browser tests passed. The offline report was exercised separately at desktop and phone widths, including all five atlas layers, all three grids, the final maps, the seven fire variables and the synchronized cut comparisons.
- The paper verifier checked 645 primary views and 3,199 PNGs, including map dimensions and CRCs. It compared outputs to the raw JSON and confirmed the controlled geometry. The matched study was audited for pane order, aggregation, eligibility, selection, mesh planes and image counts.
- The search began with the version-bumped original scene engine while the reference modules were built. The final executable reproduced 37 v0.9.0 PNG/PFM pairs byte for byte and matched passive analysis and a constrained 27-candidate search after excluding timing. N3 energy accounting passed for three diamond materials across eleven cut families.
- The HIP build targeted `gfx1201` and passed host checks and CPU fallback. The native runtime check skipped with status 77 because this environment exposes no HIP device. The [native check](installation.md#update-an-existing-v090-working-tree) still needs a compatible GPU. No native device timing or transport result is claimed.
