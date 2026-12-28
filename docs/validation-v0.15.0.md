# GemTrace v0.15.0 numerical results

27 December 2026 · [Methods and reproduction commands](convergence.md) · [Viewer](viewer.md) · [Changelog](../CHANGELOG.md)

The default settings of the **Convergence** viewer show these saved results. Each numerical reference uses the score of an average of four independent linear fields. The main reference uses 2,048 spectral paths per pixel per image and the follow-up reference uses 8,192. The uncertainty comparison uses the first pool throughout.

## Old European control under studio lighting

| Paths per pixel | Mean fire | SD of fire | Wavelength SD | Still, wavelength only | Still, independent | Rocked motion | Extinction |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | .015027 | .002783 | .001205 | .01886 | .28937 | .31319 | .27644 |
| 32 | .018418 | .001555 | .000499 | .00969 | .14587 | .20774 | .13454 |
| 128 | .018321 | .001024 | .000181 | .00355 | .07718 | .17536 | .05798 |
| 512 | .015047 | .000465 | .000082 | .00075 | .04022 | .16345 | .02597 |

Each mean uses 12 primary seeds except the independent still statistic, which uses six disjoint pairs. All identical-image motion and null fire controls were zero. Independent stationary motion at 8 paths had a 95% paired bootstrap interval of [.251, .329]. At 512 it was [.0376, .0432]. These controls quantify sampling effects. They are unsuitable as direct offsets for rocked scores.

Mean fire remained 38.8% above the primary reference at 512. The apparent power-law exponent for SD was 0.417 [0.240, 0.645]. For RMSE against that reference it was 0.036 [−0.041, 0.107]. The four points have a nonmonotone mean. The fitted exponents cannot support extrapolation to arbitrary budgets.

The fire gap between scoring before and after averaging paired linear images changed from −.001867 at 8 to +.001489 at 512. Mean brightness had absolute pair gaps below 1.2 × 10⁻¹⁶ across all four cases. This is a direct test of nonlinearity at fixed total sampling cost. Neither procedure provides a known unbiased limiting fire score.

## Reference sensitivity

| Cut and light | 512 mean fire | Primary fire | Deeper fire | Primary motion | Deeper motion |
| --- | ---: | ---: | ---: | ---: | ---: |
| OEC studio | .015047 | .010838 | .010310 | .16561 | .16265 |
| OEC stripboxes | .011953 | .009223 | .008462 | .24397 | .24665 |
| Modern studio | .010137 | .007409 | .006760 | .17962 | .17423 |
| Modern stripboxes | .008291 | .006038 | .005659 | .23268 | .22923 |

Fire fell by 4.9% to 8.8% between the two reference pools. The new images used independent random numbers, so this comparison includes random variation. Neither pool is a measured ground truth. At 512 paths, 4 of 16 case–metric intervals fit the default mean-error margins. These were brightness and extinction in the two stripbox scenes. In both cases extinction was identically zero in the observed high-budget samples. A degenerate empirical interval cannot rule out rare events.

## Independent search repetitions

Locked representatives were tested at 8 and 128 paths per pixel at the same 16 × 16 resolution. Each row represents 12 blocks and reports utility averaged over six held-out scenarios per block. Counts are descriptive. The scenarios in a block share a selected design.

| Family | Search | Mean at 8 | Mean at 128 | Block SD at 128 | Passes at 128 | Strict passes |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| OEC | Grid subset | .60646 | .59353 | .01842 | 72/72 | 42/72 |
| OEC | Random | .62239 | .60207 | .01834 | 68/72 | 25/72 |
| OEC | NSGA-II | .62197 | .60471 | .01342 | 72/72 | 36/72 |
| Modern | Grid subset | .56368 | .53710 | .02189 | 72/72 | 71/72 |
| Modern | Random | .56035 | .53454 | .02373 | 72/72 | 70/72 |
| Modern | NSGA-II | .55622 | .53221 | .02525 | 72/72 | 71/72 |

The utility leader changed between budgets in 6/12 OEC and 8/12 modern blocks. NSGA-II minus random mean utility was +.00264 [−.00173, .00747] for OEC and −.00233 [−.01088, .00437] for modern. Both intervals include zero. OEC NSGA-II minus the grid subset was +.01118 [.00571, .01653]. This comparison is specific to the 32-point subset and the stated utility. None of these contrasts compares full-resolution trained optimizers. Ranking uses utility alone after constraint-aware selection.

## Verification

The study used Linux x86-64, GCC 14.2, CPU double, Python 3.12.16, NumPy 2.3.5 and SciPy 1.17.0. Each render command used a single worker. The generators ran independent commands concurrently. The study archive includes hashed inputs, raw reports, CSV tables, protocol files, replay checks and plot sources.

| Workload | Distinct renderer calls | Camera paths |
| --- | ---: | ---: |
| Sweep plus primary reference | 400 | 338,853,888 |
| Independent deeper reference | 16 | 452,984,832 |
| Repeated searches and held-out tests | 7,188 | 132,784,128 |
| Total | 7,604 | 924,622,848 |

- Search generated 2,304 proposals and 7,776 logical evaluations. Identical inputs shared cached results. Every block was reconstructed from the raw reports, including candidate ranks and locks.
- All study reports passed the path budget and energy checks, with zero reported geometry/medium or depth termination errors. The largest probe closure residual was 2.23 × 10⁻¹⁵ or smaller. Independent XYZ replay matched all four aggregate metrics within 1.12 × 10⁻¹⁵. All 64 RMSE decompositions agreed numerically.
- Fresh live tests matched the archived studio OEC at 8 paths and stripbox modern control at 512. A damaged signal, modified locks and tables, and a missing cache record were rejected. Replay left the modified source tables intact.
- Both Make and CTest passed 18 CPU and host test targets. Python passed 67 viewer, 7 experiment, 12 research and 9 convergence tests. Chromium passed the four existing viewer cases, optical experiments, prior research and new convergence flows. The new checks include a local render, offline charts, CSV and raw Y downloads and widths from 390 to 1,280 pixels.
- A clean source archive rebuilt successfully. The small profiles regenerated the same analysis summary. Four default analyses agreed exactly with v0.14.0 after removing version and timing. The v0.14.0 archive verifier checked 15,164 distinct reports. The earlier published-optics benchmark regenerated the bundled bench.json byte for byte.
- The main analysis fixes a coarse spatial grid, a single rocking axis and three poses. It describes sampling error conditional on the optical model. Physical validation, perceived scintillation, spatial and angular convergence, and native HIP execution remain outside these checks.

## Recheck locally

```bash
make -j4 && make test
python3 tests/test_viewer.py --binary build/gemtrace
python3 tests/test_experiments.py
python3 -m unittest discover -s tests -p test_research.py
python3 -m unittest discover -s tests -p test_convergence.py
python3 tests/test_convergence_browser.py --binary build/gemtrace --offline results/v015/convergence.html
```

The last command needs Playwright and Chromium, plus the completed study output. Supply `--chromium /path/to/chromium` for an existing browser. See [installation](installation.md) for the optional native GPU checks.
