# GemTrace v0.12.0 — matched OEC and modern brilliant study

The Old European cut (OEC) led at both yaws under equal weighting. The brilliant returned more diffuse light, with higher average luminance and less extinction. We repeated the search after replacing the original dispersion estimator. Both families were optimized with the same [four-objective score](optimization.md#four-optical-objectives), budget, limits, lighting and viewing angles. The cuts have equal diameters. Their mass differs. These are bounded searches on ideal facet geometry.

## Reproduce the experiment

Run from the repository root. The scripts use CPU double precision by default. The full study traces more than a billion spectral paths. Choose a new output directory for each protocol. Pass `--resume` to reuse completed, matching jobs after an interruption.

```bash
make -j"$(nproc)"
python3 tools/compare_cuts.py --objective multi --refine --repeat \
    --jobs 2 --threads 4 --output results/rocking
python3 tools/verify_multi.py results/rocking
python3 tools/reproduce.py --study results/rocking --threads 2 --output results/papers
python3 tools/verify_papers.py results/papers --study results/rocking
python3 tools/compare_figures.py --output results/figures --threads 2
python3 tools/validate_stones.py --output results/stones --threads 2
python3 tools/rocking_report.py results/rocking --papers results/papers \
    --output results/experiment.html
```

To include photographic measurements in the offline report, run the optional [raster comparisons](figures.md#optional-raster-audit), then add `--photos results/photo` alongside `--papers`. DCLR and photographic statistics do not change the optimization. The offline scale switch and weight sliders rescore saved candidates. They cannot reproduce a search with a different shortlist or constraints.

The equivalent viewer presets are `multi-oec`, `multi-round`, `multi-oec-local`, `multi-round-local`, `multi-oec-view` and `multi-round-view`. For the earlier ranking protocol use `--objective fire` in a separate directory or the corresponding `rock-` presets. The [figure comparison](figures.md) explains where the reference methods agree and where the physical interpretation is uncertain.

### Search design

Each grid spans table, crown, pavilion, culet and lower halves. Sample the centre and both endpoints independently. The initial OEC spans 40–53%, 38–44°, 39–42°, 2–10% and 40–60%. The brilliant spans 54–58%, 33–36°, 40.2–41.4°, 0–1% and 75–85%. The local search centres on each first-pass winner, moving table by ±1 percentage point, crown by ±0.75° and pavilion by ±0.25°. Local endpoints can go outside the first grid. Both cuts have a 6.5 mm diameter, 3% girdle, 16 native girdle faces and a derived star length.

| Pass | Scene pixels | Spp | Panes | WLR paths | Spread side | Seed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Grid | 20² | 16 | 18 | 16,384 | 64 | 42 |
| Grid recheck | 20² | 64 | 18 | 65,536 | 128 | 43 |
| Refinement | 40² | 32 | 18 | 65,536 | 96 | 104 |
| Refinement recheck | 40² | 128 | 18 | 262,144 | 192 | 105 |
| Independent test | 80² | 192 | 42 | 524,288 | 256 | 271 |
| Second yaw | 80² | 192 | 42 | 524,288 | 256 | 991 |

Use yaw 25° for the search and independent test, and 36.25° for the second yaw. Each includes another arc 90° away, ±8° tilt, studio, soft-window and stripboxes. The 15° observer has 75% opacity. The three-frame search has 12 within-light transitions. The seven-frame retest has 36. The smaller angular increment changes the scale of motion. The second yaw also changes the seed, so it checks sensitivity to both together.

The score gives 25% to each scaled metric and mixes in the weakest view or transition at 25% before scaling. Constraints require mean directional 550 nm internal return ≥70%, mean extinction ≤8% and a worst direct window ≤1%, including the separate directional sweep. The optional WLR and forward floors were left off. The mean constraints can admit darker individual panes. The older 75% / 2% / 1% limits admitted no designs on these first grids.

| Grid | Eligible | Grid frontier | Eligible rechecks | Recheck frontier | Winner ID | Initial rank |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| OEC | 26 / 243 | 16 | 5 | 5 | 5 | 3 |
| Brilliant | 243 / 243 | 77 | 6 | 5 | 157 | 4 |
| Local OEC | 14 / 27 | 14 | 6 | 6 | 24 | 1 |
| Local brilliant | 27 / 27 | 20 | 6 | 6 | 15 | 1 |

Each pass rechecks the baseline and five highest-ranked feasible challengers. The starting OEC was already excluded. Each winner survived its confirmation frontier. These 540 grid evaluations include the four starting points.

## Finalists

| Dimension | Old European | Modern brilliant |
| --- | ---: | ---: |
| Table | 47.5% | 53.0% |
| Crown | 41.75° | 36.75° |
| Pavilion | 40.50° | 41.40° |
| Culet | 2.0% | Point |
| Lower halves | 60% | 75% |
| Girdle | 3% | 3% |
| Height at 6.5 mm | 4.438 mm | 4.201 mm |
| Estimated mass | 1.165 ct | 1.073 ct |

The OEC shape is unchanged from v0.11. The refined brilliant changed from a 41.15° pavilion and 0.5% culet to 41.40° and a point. Both crowns are at the upper boundary of refinement. The comparison is equal diameter, so the OEC uses about 8.6% more diamond by volume. These are idealized shapes within a finite search.

### Fresh angular measurements

| Metric | OEC 25° | Brilliant 25° | OEC 36.25° | Brilliant 36.25° |
| --- | ---: | ---: | ---: | ---: |
| WLR ± sampling SE | 0.22299 ± 0.00020 | 0.26621 ± 0.00018 | 0.22353 ± 0.00019 | 0.26645 ± 0.00018 |
| Forward >6.4 mm | 42.34% | 23.42% | 42.20% | 23.36% |
| Lowest forward | 40.93% | 22.34% | 41.77% | 22.35% |
| Index-only forward | 38.67% | 21.70% | 38.31% | 21.71% |
| Scene fire | 0.013313 | 0.010124 | 0.013308 | 0.010302 |
| Motion | 8.75% | 8.34% | 8.67% | 8.09% |
| Internal return | 71.06% | 72.62% | 71.04% | 72.59% |
| Extinction | 4.37% | 3.51% | 4.40% | 3.44% |
| Worst direct window | 0.882% | 0.000% | 0.892% | 0.007% |
| Equal-weight score | 0.54692 | 0.50309 | 0.54652 | 0.50202 |
| Score at index ratio | 0.54251 | 0.49739 | 0.54172 | 0.49644 |
| Score omitting spread | 0.48363 | 0.46851 | 0.48294 | 0.46723 |

The OEC gives 31.5% more scene fire at the first yaw and 29.2% more at the second. Its motion score is 4.8% and 7.1% higher, respectively. At 25° it has 16.2% less WLR. The brilliant gives higher mean scene luminance at both yaws (0.850 vs 0.772 and 0.849 vs 0.762). Single-light results vary. The brilliant slightly leads in studio motion at 25°, 9.40% vs 9.26%. The OEC leads in scene fire under all three lights at that yaw. The constraints allow individual panes with over 8% extinction. At 25° this occurred in 14 of 42 OEC panes and 13 of 42 brilliant panes.

The fitted dispersion scale of 113 was selected using Sasián Fig. 19. The alternative index ratio uses 108.856624. Both areas count the full projected gem, with missed pairs retained in the denominator. The paper comparison masks other elevations. Even assigning zero weight to spread preserves the order of this pair. A user valuing WLR alone would pick the brilliant. Neither the equal weights nor the scales come from perception studies.

The separate `literature` replay uses seed 42 and gives WLR 0.22345 and 0.26595. Matching seeds reproduces both WLR estimates and their standard errors to within 10⁻¹². All 14 spread measurements per finalist match the standalone calculations in both scale conventions. On the new unnormalized streak scale the OEC scores 57.44 and the brilliant 42.50. Only the [Table 2 comparison](figures.md) puts the proxy on a GIA reference scale.

### Control experiments

The first-search OEC and brilliant score 0.53886 and 0.49526. The earlier OEC (47.5% table, 38.75° crown, 42° pavilion, 2% culet, 40% lower halves) scores 0.53980. The classic OEC with a 6% culet scores 0.53158 but fails the 1% window limit at 2.708%. The reference brilliant with 56% table scores 0.49477. Its WLR of 0.27832 exceeds either optimized finalist.

Varying crown and pavilion by ±0.2° and table, girdle, culet and lower halves by ±0.5 pp gives 48 proposed perturbations. Two requests for a negative culet on a pointed brilliant are invalid. The audit excludes these from the pass rate. Of the 46 valid cases, 45 pass the 24² probe. The refined OEC at 41.95° crown reaches a 1.103% worst window. At 80² with 64 probe rays per pixel and seven frames per arc, the worst windows at 41.55°, 41.75° and 41.95° are 0.833%, 0.871% and 0.943%. The ±0.2° range remains close to the limit. The higher density resolves this coarse discrepancy for the sampled directions only.

Holding the remaining dimensions fixed, the OEC leads on both the new DCLR proxy and scene fire at every tested lower-half length (40, 50, 60, 75 and 85%). These controls use 48² pixels, 64 spp and 42 panes per design. Some of the extra lengths fall outside the cut-family search bounds.

## Verification

The main study traced **1,479,628,800 spectral paths**. That total includes the four searches, confirmations, tolerance series, controls and two angular tests of each winner. WLR paths, directional probes, the standalone lower-half sweep and paper tests are separate.

- Verified all 462 angular panes from 11 high-sample tests. The automated audit recomputes scores, eligibility, Pareto flags, frame ordering, means, extreme values, directional energy closure, timing-independent geometry exports and matching image dimensions. It checks for depth truncation. A resume pass checked saved settings and reused the completed runs.
- The paper audit checked 960 primary views, 4,774 map images, ten WLR reference numbers, angular closure, convergence and both finalists. The figure checks add 106 sampled graph points, three dispersion treatments, two 390-cell fire grids and 28 GIA rows under each lower-half convention. See [the numerical and photographic audit](figures.md) for residuals.
- All 18 C++ test programs passed with Make and CTest. The CLI and interface suite passed 67 tests. Four Chromium flows covered the live viewer. The portable report passed offline playback, ranking, measured-photo controls, both scale choices and the map grids at viewport widths from 320 to 1,320 pixels.
- Legacy search checks matched v0.11. The legacy primary-ray mode and unit-width proxy reproduced the old numerical channels. PNG and linear PFM files matched byte-for-byte on diamond, moissanite and fluorescent diamond regression cases. The sanitizer smoke tests used AddressSanitizer and UndefinedBehaviorSanitizer with leak detection disabled.
- The HIP build targeted gfx1201. Its 18 host test programs and CPU auto-fallback passed. No HIP device was visible. The runtime test skipped with code 77. No native GPU execution, performance or numerical parity is inferred.

A simulated objective score cannot establish a laboratory grade or a visually preferred stone.
