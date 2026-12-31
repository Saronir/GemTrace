# Release validation · 0.23.0

The three completed numerical exercises cover **797,045,760 camera paths**. The night plan is larger. Its launch, soft pause and resume were separately tested at production settings. No claim is made here that the full 24² study ran or that an optimal diamond has been identified. These are CPU double simulations of the procedural cuts.

| Completed exercise | Unique three-view arcs | Camera paths | Largest absolute discrepancy in pane fire |
|---|---:|---:|---:|
| End-to-end smoke, both cuts and three lights | 1,701 | 103,707,648 | 4.86 × 10⁻¹⁷ |
| Lower-half pilot, both cuts and three lights | 1,146 | 70,483,968 | 4.16 × 10⁻¹⁷ |
| High-sample OEC, studio, 12 × 12 | 131 | 622,854,144 | 1.39 × 10⁻¹⁷ |

The discrepancy compares native pane fire with a separate NumPy reduction of saved linear XYZ. Each capture passed geometry, path budget, medium consistency, depth termination, detector and energy checks. These tests check implementation consistency. They cannot establish physical accuracy.

Open **Fire lab → Release results** for the three exercises. The [protocol](fire-lab.md) gives the equations, sampling design and commands. The default master seed was 2301. The high-sample single renders instead used path seed 23000 + N, wavelength seed 93000 + N and six CPU threads. The normal night launcher uses keyed stream seeds and one CPU thread per subprocess.

## Lower halves

The original domains impose a minimum 15-percentage-point separation. The 60% and 75% controls were inputs. No fitting was involved in choosing them for this study. The pilot sampled 11 lengths at fixed companion dimensions, with two independent 128 spp repeats under each of three lights at 16 × 16. It used 2,048 WLR samples and 24-wide dispersion maps on confirmation.

| Control | Selected inside original range | Selected on shared interval | Utility at original best | Utility at shared best |
|---|---:|---:|---:|---:|
| OEC | 40% | 40% | 0.61718 | 0.61718 |
| Modern round | 80% | 50% | 0.55280 | 0.57094 |

The modern round's selected difference was +0.01813 with within-sweep paired SE 0.00794. The same points were used to select both maxima. No confidence claim follows from this SE. On the OEC, 45% trailed 40% by just 0.00083 with paired SE 0.00408. The 40% endpoint remains unresolved. The OEC 85% point failed constraints in all six cases. The modern anchor lies outside the original modern search bounds in table and crown.

The pilot also ran 24 small searches, with three paired starts, two methods, two domains and two families. Each arm used 15 proposals, five per generation, with a 16², 16 spp training budget for each light. All selected candidates were feasible on fresh confirmation rays. The comparison below uses paired **search blocks** as the replication unit.

| Family | Method | Shared-domain lower halves by start | Mean shared minus original utility | SE across starts | Shared wins |
|---|---|---|---:|---:|---:|
| OEC | Random | 68.96%, 70.88%, 42.51% | +0.00538 | 0.00409 | 2/3 |
| OEC | NSGA-II | 68.96%, 70.88%, 61.19% | −0.01295 | 0.00587 | 0/3 |
| Round | Random | 57.66%, 71.18%, 44.28% | +0.02225 | 0.00679 | 3/3 |
| Round | NSGA-II | 57.66%, 51.30%, 44.28% | +0.02870 | 0.00764 | 3/3 |

For the modern round, both methods benefit from relaxing the interval. In two of the three shared-domain starts the same initial candidate won under both methods. For OEC the wider search hurt NSGA-II in all three starts even though the narrower design space remains attainable. Each method had only 15 tries. Expanding the domain redistributes those tries, and the two searches need not contain the same physical candidates. No evidence here establishes a local trap. Check independent runs, proposal histories, constraints, estimator sensitivity and the weight on motion before changing design defaults.

## High-sample OEC check

On the historical OEC under studio lighting, the pooled estimate decreased at every doubling from 0.01090758 at 2,048 spp to 0.00755888 at 262,144 spp. This is a single fixed spatial grid. The direct render has its own random stream and different spectral stratification.

| Spectral paths per pixel | Disjoint pools | Mean pooled fire | SE of pooled mean | Single render | Single minus pooled |
|---:|---:|---:|---:|---:|---:|
| 65,536 | 4 | 0.00785926 | 0.00007916 | 0.00764943 | −0.00020983 |
| 131,072 | 2 | 0.00770082 | 0.00002673 | 0.00796411 | +0.00026329 |
| 262,144 | 1 | 0.00755888 | unavailable | 0.00764328 | +0.00008439 |

The local orders ending at 8,192, 16,384 and 32,768 spp were 0.494, 0.547 and 0.571. The last three were 0.434, 0.752 and 0.159. The highest-order calculation has just one group at its endpoint. Adjacent levels share rays.

Ten twelve-capture blocks gave 30 overlapping fold comparisons at 8,192 → 16,384 spp. The ordinary pool had RMSE 0.00082208, the symmetric order-one extrapolation 0.00075837 and the square-root next-doubling prediction 0.00069036. The predictor's signed error was −0.00001949. Its RMSE was about 16% lower than the pool on this case. The effect needs independent confirmation across other grids, cuts and lights. It is a finite-target result. The production estimator has not been changed.

## Reproducibility checks

- Both Make and CMake Release builds passed all 20 host test suites, including the portable GPU transport checks. The sampling tests check dyadic cell coverage, Sobol marginal occupancy, a known solid angle, an independent numerical integration of feathered coverage and normalization for the three rigs.
- 143 Python tests passed across the CLI and viewer, experimental optics, research, convergence, refinement, decisions and Fire lab. New tests exercise all sampling combinations across thread counts, invalid options, stream separation, nonlinear reductions, balanced starts, missing and altered captures, and resume guards.
- Eight browser workflows passed in headless Chromium, including mobile and desktop checks, live paired rendering, linked geometries, disconnected reports and the bundled results selector.
- A v0.22.0 trans-sapphire build and the new build produced byte-identical XYZ CSVs for 12 default comparisons. These covered both cuts, all three rigs, standard and split wavelength seeds at 12² and 32 spp. The experimental optics reference was regenerated. Its numerical values matched. Six crystal regression renders traced another 150,994,944 paths with zero medium errors or depth stops.
- A time-limited night launch wrote eight 24² confirmation arcs. A second invocation reused all eight and saved eight more. A deliberately changed manifest was refused. The smoke profile was replayed from every capture, including a byte-for-byte check of the final tables and HTML.
- Host environment included GCC 14.2, Python 3.12.16 and NumPy 2.3.5. Native AMD HIP compilation and device execution were unavailable. The new research samplers deliberately require the CPU backend.

### Repeat the checks

```bash
make -j"$(nproc)"
make -j"$(nproc)" test
cmake -S . -B build-cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build-cmake -j"$(nproc)"
ctest --test-dir build-cmake --output-on-failure
python3 tests/test_viewer.py --binary build/gemtrace
python3 tests/test_experiments.py --binary build/gemtrace
for suite in research convergence refinement decisions firelab; do
    python3 -m unittest discover -s tests -p "test_$suite.py" || exit 1
done
python3 tools/pleochroism.py --check
python3 tools/compare_axes.py --binary build/gemtrace --threads 4
python3 -m tools.research.firelab run --profile smoke --out results/fire-smoke
python3 -m tools.research.firelab verify --out results/fire-smoke
```

With Playwright and Chromium installed, run

```bash
for suite in viewer experiments research convergence refinement decisions pleochroism firelab; do
    python3 "tests/test_${suite}_browser.py" --binary build/gemtrace \
        --chromium "$(command -v chromium)" || exit 1
done
```
