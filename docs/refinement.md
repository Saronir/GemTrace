# Spatial, angular and spectral convergence

28 December 2026 · [Numerical findings and validation](validation-v0.16.0.md) · [Viewer guide](viewer.md) · [Earlier uncertainty study](convergence.md)

The experiment asks how a *computed response* changes when one sampling dimension is refined. Brightness, scene fire, extinction and facet motion use the same underlying polarized renders. A separate arm changes only wavelength jitter. Equal-cost comparisons hold the number of camera paths fixed. The designs are historical controls. This study does not search for new optima, establish feasibility under manufacturing variations or validate a perceptual scale.

## Run or replay

The bundled study and live CPU comparisons need the C++20 executable and Python 3.10 or newer. Running the generator uses the standard library. Numerical reduction requires NumPy. The optional archived check uses the v0.15 replay routines and SciPy.

```bash
make -j"$(nproc)"
python3 tools/viewer.py --port 0 --binary build/gemtrace --preset refinement
```

From a second terminal at the project root, choose a new output directory. Start with a quick deterministic check of both geometries.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install numpy scipy
out=results/refinement-smoke
python3 -m tools.research.refinement --profile smoke --output "$out" --jobs 4
OPENBLAS_NUM_THREADS=1 python3 -m tools.research.refine_analysis --data "$out"
```

For a new full run, use the following commands. Choose a worker count appropriate to the CPU. One worker launches one single-threaded trace. Repeating a command verifies and reuses intact records. A changed executable, master seed or profile needs a new directory. Invalid files stop the replay.

```bash
out=results/refinement-study
python3 -m tools.research.refinement --profile study --output "$out" --plan
python3 -m tools.research.refinement --profile study --output "$out" --jobs 8
OPENBLAS_NUM_THREADS=1 python3 -m tools.research.refine_analysis --data "$out"
```

Open the generated `refinement.html` for that run. The local viewer continues to use `tools/reference/refinement.json`. A fresh run has no historical supplement by default. To include one, copy the entire `deep` directory from the release data into the output *after* acquisition, then repeat the reduction.

To verify the distributed data, extract `GemTrace-v0.16.0-data.zip` beside the project and run the commands below from the project root. The reducer rewrites the derived files. Use a working copy if you want to preserve the original bytes. A replay needs no native renderer.

```bash
archive=../GemTrace-refinement
(cd "$archive" && sha256sum --quiet -c SHA256SUMS)
OPENBLAS_NUM_THREADS=1 python3 -m tools.research.refine_analysis --data "$archive/data"
cmp "$archive/data/refinement.json" tools/reference/refinement.json
```

The last command checks byte identity. Different numerical libraries can change the final floating-point digits. The raw verification instead checks the input fingerprint, native report, masks, scores and numerical tolerances. The release used Python 3.12 and NumPy 2.3.5 on a CPU.

| Profile | Design | Fresh arcs | Camera paths |
| --- | --- | ---: | ---: |
| smoke | Two seeds, studio, base 12, through 48 pixels and 9 views | 36 | 1,327,104 |
| study | Six seeds, three lights, overlapping sweeps below | 540 | 1,530,814,464 |
| extended | Twelve seeds, three lights, all four widths × five budgets at 33 views plus 3-view wavelength controls | 1,800 | 635,369,619,456 |

Only smoke and study were run for this release. Use `--plan` before budgeting for extended. Each profile includes both cuts.

## Fixed designs and acquisition

| Parameter | Old European | Modern brilliant |
| --- | ---: | ---: |
| Table / diameter | 47.5% | 53.0% |
| Crown angle | 41.75° | 36.75° |
| Pavilion angle | 40.50° | 41.40° |
| Culet / diameter | 2% | 0% |
| Lower halves | 60% | 75% |
| Girdle / diameter | 3% | 3% |

Both are idealized 6.5 mm diamonds. Use polarized scalar-index CPU double transport, the dark surround, no UV, a 15° observer with opacity 0.75, zero source rotation, yaw 25° and a depth cap of 1,024. The sources are studio, soft window and stripboxes. The separate directional probe grid stays at 2. The experiment addresses the camera estimators. WLR, forward spread, additional rocking axes, lens aperture convergence and fluorescence are outside this sweep.

| Side in pixels | Paths per pixel on a native arc (views) |
| ---: | --- |
| 24 | 8 (3), 32 (33), 128 (33), 512 (3), 2,048 (3) |
| 48 | 32 (3), 128 (3) |
| 96 | 32 (3), 128 (3) |
| 192 | 32 (3) |

Ten native settings × two cuts × three lights × six seed blocks give 360 main arcs. Each 24-pixel setting has an additional three-pose wavelength control for each block, adding 180 arcs. A native call with side $w$, budget $N$ and $V$ views traces $2w^2NV$ primary camera paths. The factor two covers dispersed and frozen-index fields. Counts exclude geometric probes and secondary bounces. Each subgrid reuses its original poses. For instance, the 3-view and 17-view samples within a 33-view arc are correlated observations.

The master seed is 16012026. Family, light, replicate and stream name determine the path and wavelength seeds. A block shares these identifiers across refinements. Pixel IDs and strata change across grid sizes and budgets. The two families have independent seed streams. Within a given light and design, resampling preserves the entire block.

## Spatial refinement

At fixed $N=32$ vary $w$ through 24, 48, 96 and 192. Repeat through 96 at $N=128$. Every spatial or spectral comparison uses the same nominal poses at −8°, 0° and +8°.

* **Native detector** uses the interior mask at each width. All four pixel corners must intersect the gem. Increasing resolution changes area coverage, facet assignment and the scale at which a nonlinear response is calculated.
* **Common detector** fixes the 24 × 24 mask and central-ray facet labels at each pose. For each retained coarse pixel, average its $(w/24)^2$ children separately in each of the two linear XYZ fields, then score the resulting pixels. A missing child is an error. This controls the output footprint while changing the distribution and number of samples.
* **Equal ray cost** additionally fixes $N(w/24)^2$. At effective budgets 128, 512 and 2,048 the available $(w,N)$ pairs are respectively {(24,128), (48,32)}, {(24,512), (48,128), (96,32)} and {(24,2048), (96,128), (192,32)}. Compare with the 24-pixel allocation. Run time and number of secondary interactions can still differ.

The native fire measure uses the distance in CIE 1976 $u',v'$ between dispersed and frozen-index fields. For $d=X+15Y+3Z$, set $c=(4X/d,9Y/d)$ or zero for $d\le 10^{-12}$. Let $a_p=\max(0,\min(Y_p,Y_{0p}))$. Then $F=\sum a_p\|c_p-c_{0p}\|_2/\sum a_p$ with a zero response for a zero denominator. Brightness is the mean of nonnegative $Y$. Extinction is the fraction of pixels at or below one tenth of the per-pose mean. All three use the selected detector. Display mapping and image compression never enter these estimators.

## Angular integration

Angles are uniformly spaced over a signed 16° arc. Keep every 16th, 8th, 4th, 2nd or every pose in a native 33-view arc for $V=3,5,9,17,33$. These are the same ray-traced observations, without interpolation. As in the [native rocking model](rocking.md), negative tilts use the opposite azimuth. The nominal centre uses elevation 89.9° to stabilize the camera basis. Separations involving that centre are nominal.

Let $T(z_0,\ldots,z_m)=(z_0/2+\sum_{j=1}^{m-1}z_j+z_m/2)/m$ for $m\ge1$. Apply $T$ to per-view brightness, fire and extinction. This is a uniform-angle mean. It differs from both the arithmetic mean of native panes and the optimizer's risk-sensitive combination of a mean and a minimum.

For physical face $f$ let $y_{if}$ be the mean facet luminance and $n_{if}$ its pixel count. Define $w_f=\min(n_{if},n_{jf})$. The normalized change is

$$
D(i,j)=\frac{\sum_f w_f|y_{if}-y_{jf}|}{\sum_f w_f(y_{if}+y_{jf})}.
$$

A pair without shared facets is rejected. If all matched luminances vanish, the response is zero. With $h=(V-1)/2$, the **fixed-lag motion** estimate is $T(D(0,h),\ldots,D(h,2h))$. It integrates over starting angles from −8° to 0° with a nominal 8° separation. **Adjacent motion** averages $D(i,i+1)$ over all transitions, with a separation that falls from 8° to 0.5°. The latter is a diagnostic with a changing physical baseline. Neither score measures a human observer's flicker sensitivity. Existing optimization and native motion definitions are unchanged.

## Spectral refinement and nonlinear estimators

The renderer samples 380–780 nm. With $N=8K$ and $k=0,\ldots,K-1$, the wavelength for lane $l=0,\ldots,7$ is

$$
\lambda_{kl}=380+400\,\frac{l+(k+U_k)/K}{8}\ \mathrm{nm}.
$$

The eight lanes share a camera ray, packet seed and offset $U_k$. Each lane follows its wavelength-dependent transport. Increasing $N$ refines spectral strata and adds camera and transport samples. It does not change the material model or CIE table spacing.

For the five base-grid budgets re-render the common poses with independent wavelength jitter and the same camera and transport random numbers. The actual refracted paths can change. Denote the scores $A_i,B_i$ for replicate $i$. The conditional wavelength variance, averaged over the other random numbers, is estimated by

$$
\widehat{\sigma}^2_\lambda=\frac{1}{2R}\sum_{i=1}^R(A_i-B_i)^2.
$$

The viewer plots its square root. Small samples can give estimates exceeding the observed all-seed SD. Neither quantity bounds bias. A separate diagnostic compares the mean score of the $R$ main images with the score of their mean linear field, $R^{-1}\sum g(X_i)-g(R^{-1}\sum X_i)$. This isolates the effect of changing the order of averaging and nonlinear scoring. The pool has finite sampling error.

## Paired inference and scope

The ordinary comparison is level minus the finest **tested** level within that same slice, e.g. 96 against 192 at 32 paths per pixel. At each level, calculate the mean paired difference, standard error, MAE and RMS across the six seed pairs. Also compare each row with the previous level. The interval is the 2.5th to 97.5th percentile of 10,000 resampled paired means with seed 161607. Reuse the indices for the wavelength SD and recompute that statistic in each draw.

The viewer checks whether the entire pointwise interval lies within a chosen absolute margin. Defaults are 0.01 for brightness, 0.0005 for scene fire and 0.005 for motion and extinction. These are engineering choices. A suggested start requires that level and **every subsequent tested level below the reference** to pass. Self-comparisons never count. Neither adjacent motion nor equal-cost comparisons have a pass test. Six blocks provide coarse statistical resolution, especially for zero-event extinction. No simultaneous coverage, asymptotic order, perceptual threshold or global convergence is claimed.

If `deep/` exists, replay its separately checked 8,192-path, four-seed arcs for studio and stripboxes. Verify matching geometry, pixel masks and physical facet labels. Recalculate all scores on the same three poses with the current angle weights. Compare six main 2,048-path scores with four independent archived scores and resample the groups separately using seed 161608. These are an additional finite-reference check, separate from the fresh ray count and the paired sweep. The original v0.15 robust scores are preserved in **Convergence**.

## File guide

| File within data | Contents |
| --- | --- |
| `protocol.json` | Version, binary SHA-256, study plan, geometries and master seed |
| `calls.csv`, `controls.csv` | Native arc index for main and wavelength-only runs, with seeds, budgets, closure and wall times |
| `signals/*.json.gz` | Checked inputs, complete native report, per-pixel facet and both XYZ fields, payload digest |
| `scores.csv`, `wavelength_b.csv` | Per-replicate and pooled three-pose or nested scores for arms A and B |
| `panes.csv` | Per-pose primary results and pooled results. The lag column is populated only at valid starts |
| `curves.csv` | Sweep key, estimates, reference, differences, intervals, previous step, SD, RMS, pooling gap and wavelength controls |
| `deep/`, `sensitivity.csv` | Optional archived raw reference and independently resampled comparison |
| `refinement.json`, `refinement.html` | Compact viewer data with pooled RGB previews and standalone reader |

In `curves.csv`, `fixed` is paths per pixel for spatial and angular comparisons, width for spectral comparisons and paths per base pixel for equal-cost comparisons. The standalone path count in a curve row describes that single sampling choice. Sum over the two call indices for actual campaign costs. Repeated levels, derived subgrids, pooled fields and rebinned scores must not be counted again.
