# GemTrace v0.16.0 numerical results

28 December 2026 · [Methods and data guide](refinement.md) · [Viewer](viewer.md) · [Changelog](../CHANGELOG.md)

**At 24 × 24 pixels and 128 paths per pixel, 17 views met all 24 angular comparison tolerances against 33 views. Fire remained sensitive to the ray budget.** In the 24-pixel, three-view sweep, 512 and 2,048 paths agreed for mean luminance in all six scenes and for fire in none. The 96- and 192-pixel native detectors agreed on 15 of 24 checks at 32 paths per pixel.

These results apply to two fixed designs under studio, soft-window and stripbox lighting. The sweeps overlap. There is no combined 192 × 192, 33-view, 2,048-path run. No designs were reoptimized. The results quantify numerical sensitivity for these inputs. They provide no new physical measurements.

## Which levels agreed?

Each response column counts passing combinations of two cuts and three lights. A pass requires the entire paired 95% percentile interval for the mean difference to lie within the absolute margin. The margins are 0.01 for luminance, 0.0005 for scene fire and 0.005 each for motion and extinction. Each comparison uses six paired seed blocks with 10,000 resamples. All intervals are pointwise. A failure can reflect either a large shift or a wide interval.

| Compared settings | Luminance | Fire | 8° motion | Extinction | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3 vs 33 views, 128 spp | 2 | 2 | 0 | 4 | 8/24 |
| 5 vs 33 views, 128 spp | 4 | 2 | 0 | 6 | 12/24 |
| 9 vs 33 views, 128 spp | 6 | 5 | 3 | 6 | 20/24 |
| 17 vs 33 views, 128 spp | 6 | 6 | 6 | 6 | 24/24 |
| 17 vs 33 views, 32 spp | 6 | 6 | 5 | 6 | 23/24 |
| 96 vs 192 native pixels per side, 32 spp | 4 | 4 | 3 | 4 | 15/24 |
| 96 vs 192 on the common detector, 32 spp | 4 | 0 | 2 | 4 | 10/24 |
| 48 vs 96 native pixels per side, 128 spp | 4 | 1 | 1 | 4 | 10/24 |
| 48 vs 96 on the common detector, 128 spp | 4 | 0 | 1 | 4 | 9/24 |
| 512 vs 2,048 spp, 24 × 24 | 6 | 0 | 2 | 4 | 12/24 |

Here spp means spectral paths per pixel per dispersion pass. Neither a self-comparison nor a control arm counts as a pass. The selected reference in each slice is finite. The many checks share images, and an empirical interval from six replicates can miss rare events. In particular, some high-budget extinction fractions were identically zero.

## Angular integration

At 128 spp in studio lighting, the OEC's average adjacent-view motion decreased from 0.19234 at 3 views to 0.04438 at 33. The modern brilliant changed from 0.18163 to 0.03905. That comparison changes the nominal motion baseline from 8° to 0.5°. Holding the lag at 8° gives 33-view estimates of **0.16774** and **0.17005** respectively. This is why the convergence viewer plots both definitions.

At 17 versus 33 views the largest absolute mean difference across the six 128-spp cases was 0.00130 in brightness, 0.000060 in fire, 0.00214 in motion and 0.00043 in extinction. At 32 spp the only failed 17-view comparison was OEC motion under stripboxes, with an interval of [−0.00615, 0.00094]. The 17-view setting is a reasonable starting point for this arc at 128 spp. The native optimizer still scores adjacent transitions. These findings do not prescribe an optimizer frame count.

## Pixel resolution and ray allocation

At 32 spp the native OEC studio fire scores at 96 and 192 pixels per side were 0.017716 and 0.017249. The mean difference of 0.000467 looks small, but its paired interval [0.000201, 0.000735] extends beyond the +0.0005 tolerance. Averaging the same two sets of linear fields into the common 24 × 24 detector gave 0.016183 and 0.013504. More raw pixels change the native response scale and add additional samples per common pixel.

For a separate comparison, each row below spends **7,077,888 camera paths** on a three-pose studio arc and scores the result on the same 24 × 24 detector.

| Pixel grid | spp | OEC fire | Modern fire | OEC 8° motion | Modern 8° motion |
| --- | ---: | ---: | ---: | ---: | ---: |
| 24 × 24 | 2,048 | 0.013332 | 0.009190 | 0.17028 | 0.17522 |
| 96 × 96 | 128 | 0.013422 | 0.009111 | 0.16684 | 0.17854 |
| 192 × 192 | 32 | 0.013504 | 0.009137 | 0.17053 | 0.17854 |

In the comparison of the finest and coarsest allocations the OEC fire difference was +0.000173 [−0.000183, +0.000555]. The brilliant difference was −0.000053 [−0.000183, +0.000093]. All six absolute differences of fire means were below 0.000254 for this allocation contrast. This comparison has no equivalence criterion. Timing and the distribution of secondary paths can differ at equal primary path counts.

## Spectral sampling and averaging order

All entries below use the native 24 × 24 studio images and the same three poses. Wavelength SD estimates sensitivity to independently redrawing the wavelength jitter with the camera and transport streams fixed. The ordinary seed SD includes those other sources of variation. Sampling across budgets changes both spectral and non-spectral draws.

| spp | OEC fire | Seed SD | Wavelength SD | Modern fire | Seed SD | Wavelength SD |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 0.014755 | 0.002915 | 0.000605 | 0.010346 | 0.002534 | 0.000732 |
| 32 | 0.019029 | 0.001640 | 0.000327 | 0.013438 | 0.001425 | 0.000207 |
| 128 | 0.019134 | 0.000882 | 0.000203 | 0.012646 | 0.000273 | 0.000056 |
| 512 | 0.016218 | 0.000438 | 0.000033 | 0.010945 | 0.000330 | 0.000097 |
| 2,048 | 0.013332 | 0.000158 | 0.000021 | 0.009190 | 0.000170 | 0.000017 |

Between 512 and 2,048 spp, the studio OEC fire difference was +0.002886 [0.002536, 0.003209] and the brilliant difference was +0.001754 [0.001479, 0.002015]. The OEC luminance changed from 1.16948 to 1.16951. Small seed scatter does not guarantee an accurate nonlinear mean.

At 2,048 spp the OEC studio mean fire was 0.013332. Pooling all six linear fields before scoring yielded 0.011401. The corresponding modern values were 0.009190 and 0.007934. Across all curve rows the largest absolute effect of pooling on mean brightness was 3.33 × 10⁻¹⁶. The raw fire means were nonmonotonic over the full range. Fitting a single convergence exponent would hide this pattern.

## Independent check at 8,192 paths per pixel

We reprocessed 16 archived v0.15.0 runs at four seeds per case. The masks and facet labels matched. Both columns below use the v0.16.0 trapezoidal angle weights on the same nominal three poses. Percentage change is relative to the 2,048-path mean. The last column is a separately resampled 95% interval for the 2,048 mean minus the 8,192 mean.

| Cut and light | Fire at 2,048 | Fire at 8,192 | Change | Interval for difference |
| --- | ---: | ---: | ---: | ---: |
| Old European, studio | 0.013332 | 0.011743 | −11.9% | [0.001449, 0.001719] |
| Modern, studio | 0.009190 | 0.008138 | −11.4% | [0.000896, 0.001200] |
| Old European, stripboxes | 0.010388 | 0.009270 | −10.8% | [0.000873, 0.001374] |
| Modern, stripboxes | 0.007039 | 0.006446 | −8.4% | [0.000447, 0.000755] |

The OEC still led on studio fire and the modern brilliant led on studio luminance. The archived check uses different seeds and a prior executable. It estimates sensitivity to a deeper finite comparator. No soft-window trace was available at 8,192. The archived data contributed 452,984,832 additional historical paths, excluded from the fresh budget.

## Verification

* The main 360 arcs traced 1,191,407,616 camera paths. The 180 wavelength controls traced 339,406,848. The total was 1,530,814,464 camera paths and 3,780 native poses. Every acquisition had a watertight, convex geometry, the expected parameters, angles and ray counts, zero reported medium errors and zero depth terminations.
* Maximum probe closure error was 2.89 × 10⁻¹⁵ including residual energy. Maximum residual was 4.96 × 10⁻¹⁰. Independent reconstruction of the native pane metrics and adjacent motion from saved XYZ values differed by at most 8.66 × 10⁻¹⁵. Fixed-lag comparisons were also tested against analytic trajectories.
* The independent standard-library table audit reconciled 1,044 curve rows against 1,176 primary and 210 control score rows. The latter include pooled fields. The 3,780 entries in `panes.csv` include pooled primary data, while raw control panes are in the compressed records.
* All 18 native suites passed under both Make and CTest, including 1,320 rocking checks and shared poses at 5 and 33 views. Python passed 67 viewer, 7 experimental, 12 research, 9 earlier convergence and 12 refinement tests. The refinement suite includes a fresh acquisition, replay, resumption without rendering, rejected corruption and incomplete control panels.
* Chromium passed the renderer, experiments, research, convergence and resolution workflows. The new live and disconnected versions were exercised at widths of 390, 768 and 1,280 pixels. The live server ran without site packages. Both an independent wavelength redraw and a budget change matched saved first-replicate scores. The suite checks downloads, playback, tolerances and controls.
* The experimental bench was regenerated against the versioned reference. The archived v0.15 uncertainty and optimizer analysis replayed to an identical JSON summary. A clean Make rebuild reproduced the executable hash and smoke summary. The upgrade patch and full source archive were compared after extraction.
* Validation ran on x86-64 Linux, GCC 14.2, Python 3.12.16, NumPy 2.3.5 and SciPy 1.17.0. Portable GPU transport tests ran on the host. No HIP compiler or native GPU execution was used for this release. See [installation](installation.md) for the RX 9070 commands.

### Run the tests

From the project root with NumPy and SciPy installed, run the following. The browser check uses Playwright with Chromium. Pass `--chromium /path/to/chromium` to use an installed browser. The offline path points to the extracted full data archive.

```bash
make -j4 test
cmake -S . -B build-cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build-cmake -j4
ctest --test-dir build-cmake --output-on-failure
python3 tests/test_viewer.py --binary build/gemtrace
python3 tests/test_experiments.py --binary build/gemtrace
for suite in research convergence refinement; do
  OPENBLAS_NUM_THREADS=1 python3 -m unittest discover -s tests -p "test_${suite}.py" || break
done
python3 tests/test_refinement_browser.py --binary build/gemtrace \
  --offline ../GemTrace-refinement/data/refinement.html
```
