# GemTrace v0.11.0 — matched OEC and modern brilliant study

The question was whether a fire-oriented Old European design would still be competitive after adding diffuse weighted return, forward dispersion and motion. Both families were optimized with the same [four-objective score](optimization.md#four-optical-objectives), budget, limits, lighting and viewing angles. The cuts have equal diameters. Their mass differs. These are bounded searches on ideal facet geometry.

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
python3 tools/rocking_report.py results/rocking --papers results/papers \
    --output results/experiment.html
```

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
| OEC | 26 / 243 | 15 | 5 | 5 | 5 | 2 |
| Brilliant | 243 / 243 | 102 | 6 | 5 | 154 | 3 |
| Local OEC | 14 / 27 | 13 | 6 | 6 | 24 | 1 |
| Local brilliant | 27 / 27 | 18 | 6 | 6 | 16 | 2 |

Each pass rechecks the baseline and five highest-ranked feasible challengers. The starting OEC was already excluded. All four winners were on their respective recheck frontiers. A candidate can have a higher grid rank and lose at confirmation. Re-ranking the shortlist offline cannot recover an unmeasured confirmation.

## Finalists

| Dimension | Old European | Modern brilliant |
| --- | ---: | ---: |
| Table | 47.5% | 53.0% |
| Crown | 41.75° | 36.75° |
| Pavilion | 40.50° | 41.15° |
| Culet | 2.0% | 0.5% |
| Lower halves | 60% | 75% |
| Nominal depth | 4.438 mm | 4.162 mm |
| Estimated mass | 1.165 ct | 1.068 ct |

The OEC landed at the small-culet and long-lower-half edges of its initial grid. Both local winners have a crown at the upper refinement boundary. These outcomes warrant a wider follow-up search before recommending cutting tolerances. The family names describe the search regions. The two families share a facet construction, and only the dimensions change.

### Fresh angular measurements

Each column uses 42 panes. The forward statistic measures projected area over the 14 directions. The WLR uncertainty is the standard error from the eight sampling groups. It excludes model error.

| Quantity | OEC 25° | Brilliant 25° | OEC 36.25° | Brilliant 36.25° |
| --- | ---: | ---: | ---: | ---: |
| WLR | 0.22299 ± 0.00020 | 0.26688 ± 0.00016 | 0.22353 ± 0.00019 | 0.26704 ± 0.00021 |
| Mean forward area above 6.4 mm | 38.38% | 21.51% | 38.28% | 21.77% |
| Lowest forward area | 37.68% | 19.43% | 37.62% | 19.31% |
| Mean scene fire | 0.013313 | 0.010256 | 0.013308 | 0.010153 |
| Mean facet motion | 8.748% | 8.109% | 8.665% | 7.937% |
| Mean linear luminance | 0.7720 | 0.8224 | 0.7622 | 0.8211 |
| Mean internal return | 71.06% | 73.42% | 71.04% | 73.50% |
| Mean extinction | 4.37% | 3.05% | 4.40% | 2.94% |
| Worst direct window | 0.882% | 0.000% | 0.892% | 0.007% |
| Equal-weight score | **0.54224** | 0.49552 | **0.54160** | 0.49396 |
| Equal weights excluding forward | **0.48363** | 0.46628 | **0.48294** | 0.46358 |

The OEC gained 29.8% and 31.1% in mean scene fire, and 7.9% and 9.2% in motion. The brilliant led in WLR, mean light return and mean luminance. At 25° the OEC had higher mean fire under all three lights. Motion was essentially tied in the studio (9.26% and 9.27%). Soft-window lighting showed the largest relative motion difference (5.03% and 3.72%). Neither design stayed within the mean limits at every angle. At 25° the minima for internal return were 69.21% and 72.63%, and the highest extinctions were 17.30% and 11.58%.

**How much does the forward model matter?** The forward map disagrees with [Fig. 19](figures.md). Giving it zero weight shrinks the lead to 0.01736 and 0.01936. This is a rescore of the same two shapes. A fresh three-objective search could select different finalists. To test the preference for WLR, hold the remaining weights equal and solve the linear tie between the two utility vectors. The brilliant takes the lead above 63.25% WLR at 25° and 63.81% at 36.25°. With forward spread excluded the thresholds fall to 51.92% and 53.57%. Try 65 / 12 / 12 / 12 in the report. It normalizes these relative weights by their sum.

WLR integrates diffuse incidence once per cut. Its small change between columns for a given shape comes from the new seed. The other three objectives depend on viewing angle. The repeat is a sensitivity check at one additional azimuth, insufficient for estimating a confidence interval over all viewing conditions.

The separate `literature` replay uses seed 42 for WLR. It returns 0.22345 and 0.26703 respectively. The 14 primary directions match the corresponding independent angular projections. Its normal-incidence DCLR proxy is 736.27 for the OEC and 757.25 for the brilliant. Scene fire and point-source DCLR respond to different illumination and can disagree on the ordering.

### Control experiments

The older OEC (47.5% table, 38.75° crown, 42° pavilion, 2% culet, 40% lower halves) scored 0.52670 and had greater motion (10.34%) with less fire (0.01069). The classic OEC with a 6% culet reached 0.52899 but failed the window limit at 2.708%. The 56% table reference brilliant scored 0.48981 and had the highest WLR of these five cuts (0.27832). The optimized brilliant gave up some WLR to gain fire and spread.

The one-variable tolerance study changed crown and pavilion by ±0.2° and table, girdle, culet and lower halves by ±0.5 percentage points. Of 48 perturbations, 47 passed on the 24² grid. The refined OEC with a 41.95° crown gave a worst window of 1.103%. We repeated the directional probe at 80² pixels with 64 rays per pixel and seven frames per arc, using the same 25° yaw. The worst windows at 41.55°, 41.75° and 41.95° were 0.833%, 0.871% and 0.943%, respectively. The finer probe clears the 1% cap at the higher crown. The coarse failure is sensitive to sampling. The small margin still calls for convergence checks if this tolerance is important. The extra run uses one light because windowing comes from the independent 550 nm directional probe. Only its window measurements enter this comparison.

Holding each finalist’s other dimensions fixed, the OEC leads on both the DCLR proxy and mean scene fire for each of five matched lower-half lengths (40, 50, 60, 75 and 85%). These controls use 48² pixels, 64 spp and 42 panes for scene measurements. The two selected finalists have different lower-half lengths, explaining why the matched-proportion conclusion can differ from the direct comparison.

## Verification

The main study traced **1,480,955,904 spectral paths**, including the searches, rechecks, tolerance series, three controls and two angular tests of the four selected shapes. The four search passes separately used 15,433,728 WLR paths and 18,763,776 forward map pixels. The paper runs and extra crown checks are separate.

- The independent study audit recomputed scores, eligibility, grid and confirmation frontiers, pane means, worst cases and energy accounting. It checked the 462 angular test panes, 48 perturbations, diagrams, meshes and facet planes. It found no depth terminations in the audited results. Reloading all completed jobs with `--resume` passed.
- The stand-alone literature calculation matched both same-seed WLR values, their standard errors, and all 28 corresponding forward fractions to within 10⁻¹². The paper audit checked 960 primary views, 4,774 map files, ten matched lower-half trials and ten printed WLR targets. Recomputing the seven curve comparisons and six raster comparisons from the underlying data reproduced the CSVs byte for byte.
- All 18 C++ test programs passed under Make and CTest, as did 65 command-line and interface tests and four Chromium viewer flows. The offline report passed playback, reweighting, shortlist and map checks with networking disabled at widths from 320 to 1,320 pixels. Legacy searches matched v0.10.0 on the regression cases. The three sample renders (diamond, moissanite, fluorescent diamond) produced byte-identical PNG and linear PFM files.
- AddressSanitizer and UndefinedBehaviorSanitizer passed small optimization, analysis and 21-frame literature runs. LeakSanitizer could not run under the host's tracing environment and was disabled on the rerun.
- The HIP build for gfx1201 passed its host tests and selected CPU fallback when asked to use `auto`. The native runtime check skipped with status 77 because the host has no HIP device. The numerical study used CPU double precision throughout.

These checks establish reproducibility within GemTrace. Interpreting the score as a physical cut grade would require additional validation of the optics and of the relationship between the scene metrics and human observers.
