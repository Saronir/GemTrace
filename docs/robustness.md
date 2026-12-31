# Optical robustness in GemTrace 0.25.0

This suite tests four predictions about the Old European cut (OEC) and modern round brilliant. It fixes an angular detector first. Spectral sampling, image formation, geometric probing and design selection then have distinct controls. All results are simulations of idealized stones.

| Question | Deliberate change | What would count against the hypothesis? |
| --- | --- | --- |
| Could a viewing direction overturn a pass? | Interleave new azimuths, translate the grid and refine the apparent worst view | Both sets clear every gate with a margin that survives refinement |
| Can we forecast fire at a finite higher budget? | Lock a power of ½ before observing independent targets | Paired squared error stays above pooling or changes sign across scenes |
| How much motion is sampling noise? | Repeat the same view and then move by a known step | The independent zero-step floor is negligible and ordering is stable at low budgets |
| Are short lower halves a consequence of the search? | Hold the rest fixed and then reoptimize at each length | A short-length preference persists under both methods and independent audit |

## Run and recover

The suite uses a CPU build, double precision and one thread per capture process. Linux, Python 3.10 or newer, NumPy, GNU Make and a C++20 compiler are sufficient. The viewer alone uses the standard library. A Python environment from an earlier deep study can be reused.

```bash
make -j"$(nproc)"
build/gemtrace --version
python3 -c 'import numpy as np; print(np.__version__)'
export GEMTRACE_JOBS=8
bash examples/robustness-night.sh plan
bash examples/robustness-night.sh bench
bash examples/robustness-night.sh start
bash examples/robustness-night.sh status
bash examples/robustness-night.sh view
```

- **plan** prints upper bounds before repeated geometries are reused. **bench** times two waves of camera paths with no persistent study captures. Its forecast excludes extra optics, process scheduling losses, directional scans, disk and final replay.
- **start** detaches the worker, redirects all streams and appends to `results/robustness-night.log`. Closing the browser, interrupting the viewer or closing its terminal leaves that worker running. System sleep can still suspend computation. Set `GEMTRACE_INHIBIT=1` on a system with a working `systemd-inhibit` if desired. **run** stays in the foreground.
- **start --hours 8** requests a pause after approximately eight hours. An in-flight wave finishes. Final replay has no time limit. Use the same `start` command again without the limit to finish. Time limits and job counts may change between invocations.
- **status** checks the writer lock and latest checkpoint. Look for **verified** and no active worker. Counts can finish below the plan because common captures are reused. A saved report marked complete can still be awaiting replay. **verify** recomputes all tables and the offline report from the saved captures.
- **view** follows the specified run, even before the first capture. For the bundled example use `python3 tools/viewer.py --binary build/gemtrace --port 0 --preset robustness` without a results override. A live geometry link transfers dimensions, field, blur and requested view to Measure. Its interactive quality preset has its own resolution and sample count.
- The default directory is `results/robustness-night`. For a compact test use `GEMTRACE_PROFILE=smoke bash examples/robustness-night.sh run`. The intermediate `pilot` profile includes all four scene cases. Set the same profile and output variables for subsequent status and view commands. Set `GEMTRACE_PYTHON`, `GEMTRACE_BINARY` or `GEMTRACE_OUT` to override paths. The launcher resolves relative paths from the checkout.

Keep the binary, source, NumPy environment, master seed, detector and profile fixed while a study is in progress. Captures are keyed by binary digest and full flags. The manifest pins the plan and binary. The worker refuses a second writer or incompatible manifest. If interrupted, run `start` in the same checkout. It walks prior captures in order, so reported progress can temporarily decrease while it rechecks them. Preserve a failed directory for diagnosis. A corrupt capture or edited output fails verification. Use a separate directory for a changed protocol.

```bash
# Optional independent run at another detector setting
GEMTRACE_PROFILE=pilot GEMTRACE_OUT=results/blur30 \
  bash examples/robustness-night.sh start --seed 2502 --field 30 --blur 30
GEMTRACE_OUT=results/blur30 bash examples/robustness-night.sh view
```

The profile definitions and exact cut coordinates live in [protocol.py](../tools/research/robustness/protocol.py). The default master seed is 2501. A sample per pixel (spp) counts one spectral path. A capture contains three camera poses, each with and without material dispersion. Each pose pair shares random streams. For a square film of side $W$ and $N$ spp this costs $6W^2N$ paths. The conventional centre pose is at 89.9° elevation. Tilts are nominal offsets from the face-up axis. Zero displacement uses the *same* centre pose twice.

| Night stage | Maximum captures | Maximum camera paths |
| --- | ---: | ---: |
| Matched detector comparison | 72 | 509,607,936 |
| Finite fire forecasts | 1,008 | 22,217,490,432 |
| Motion controls | 792 | 2,261,385,216 |
| Paired lower-half searches | 7,776 | 382,205,952 |
| Selection and independent audit | 3,744 | 3,312,451,584 |
| Angular exposures | 1,710 | 378,224,640 |
| **Total** | **15,102** | **29,061,365,760** |

A further 3,504 direct-window grids cost 91,514,880 probe locations. These totals exclude the internal directional rays, weighted return samples and forward-dispersion calculations made by analysis. Allow several GB of free disk for the night run. The most expensive fire trials run last. The progress bar for captures alone is a poor time estimate.

## Detector and physical scale

The camera integrates an angular pixel footprint. For vertical field $\Phi$ and film height $H$, the central pitch in radians is

$$
\alpha = 2\arctan\!\left(\frac{\tan(\Phi/2)}{H}\right).
$$

A physical pixel of width $a$ at focal length $f$ gives $\alpha=2\arctan(a/(2f))$ in this ideal perspective model. A blur diameter $b$ on the same plane maps to $B=2\arctan(b/(2f))$. Convert radians to arcminutes by multiplying by $10800/\pi$. Use the full width at half maximum (FWHM) for $b$. The detector applies an achromatic Gaussian point spread function (PSF) on the tangent plane. In film pixels,

$$
\sigma_{\rm px}=\frac{\tan(B/2)}{\tan(\alpha/2)\sqrt{8\log 2}}.
$$

GemTrace starts with box-integrated linear light, treats each pixel as piecewise constant and integrates the Gaussian over each contributing cell with error-function differences. It normalizes separable kernels through $\lceil4\sigma\rceil$, includes background pixels and extends the outer film by replication. It applies this operator to both films before masking, chromaticity, absolute values, thresholding or facet aggregation. The same linear filter commutes with the RGB-to-XYZ colour transform. Zero blur is identity. The implementation limits $\sigma$ to 64 pixels. Very narrow blur on a coarse grid is under-resolved.

```bash
build/gemtrace analyze --cut old-european --width 96 --spp 64 \
  --frames 3 --tilt 8 --turn 0 --fov 30 --detector-fwhm 60 \
  --signals on --output results/blurred.json
build/gemtrace analyze --cut round --width 96 --spp 64 \
  --detector-pitch 12 --detector-fwhm 18 --output results/pitch.json
```

For `analyze`, choose either `--detector-pitch` in arcminutes or `--fov` in degrees. `optimize` uses field and blur so that a finer confirmation grid retains the field. Measure and Optimize expose these controls. The geometric window probe, directional return, literature metrics and ordinary Render view retain their own definitions.

The study fixes a 30° field with an assumed 60′ blur for a magnified image. This is an explicit sensitivity setting. GemTrace automatically frames the cut, so changing field also changes viewing distance. It does not calibrate a particular camera, human eye, viewing distance, diffraction limit, visual threshold or sensor noise distribution. A physically measured pixel scale and PSF can replace the assumptions. Revalidate if you change them.

The four scene pairs are R5 under studio panels, N4 in an office, a new OEC in a light tent and a new round under stripboxes. Geometry and illumination both change between cases. Within a case, compare 24, 48 and 96 pixels across at 2,048, 512 and 128 spp respectively. Two repeats use paired blur settings of 0, 60 and 120 arcmin. The native detector changes footprint. The common detector averages linear subpixels within the 24-pixel footprint before scoring, using its mask and facets. At 30° the central pitches are about 76.8′, 38.4′ and 19.2′. Blur precedes rebinning, so the common comparison can still show PSF discretization. A custom `--blur B` sweeps 0, B and 2B. For `--blur 0` the primary analysis uses zero and the sensitivity sweep retains 0, 60 and 120.

## 1. Directional feasibility

Four fixed 6.5 mm diamond controls reproduce the v0.24 R5 and N2 OEC geometries, N4 round and historical round at 50% lower halves. Two additional candidates are locked by selection scores before the final direction checks. The direction arrays cover a 45° sector of the symmetric round cuts.

- Selection azimuths run from 0° through 45° in 5° steps. Interleaved audit azimuths run from 2.5° through 42.5°. Tilts are 0.1°, 2°, 4°, 6° and 8°. Each design has 50 selection and 45 audit directions. The known v0.24 counterexample is a regression check, so these directions are held out from this search but are not all previously unseen.
- For each pose, windowing is direct transmission count divided by hit count at 550 nm. Test centered grids at 96 and 192 locations per axis. Four 96 grids shifted to all quarter and three-quarter combinations must sum to the 192 counts, separately for hits and direct paths. Fractions from translated grids can differ. They are deterministic quadrature checks.
- In each set, retest its highest 192-grid fraction at 384, 768 and 1,536. Repeat the four shifts at 384. Replace only that peak with its 1,536 result, retaining the other 192 values in the maximum. The refined peak and worst retained value may differ.
- At each positive-tilt pane, match the 96-grid window result against the three-view analysis. Use this pane for directional return on the 96 grid and extinction on the 24-pixel, 64 spp detector under studio, soft window and stripboxes. Extinction is the fraction of valid pixels at or below one tenth of mean luminance.

The scanned gate needs at least 68% return, at most 35% extinction and at most 2% windowing. Shifts diagnose numerical sensitivity. The gate uses centered grids. Only the window peak receives deep refinement. A joint pass concerns the tested directions and finite resolutions. A nearby unsampled peak can still change a decision.

```bash
build/gemtrace direction --cut old-european --diameter 6.5 \
  --table .4636602411 --crown 41.1884938251 --pavilion 39.804906231 \
  --culet .0457036466 --lower-half .5040645434 --girdle .03 \
  --yaw 22.5 --elevation 82 --density 1536 --phase-x .5 --phase-y .5
```

## 2. Prospective fire estimation

Fire is the overlap-luminance-weighted distance between dispersive and frozen-index images in CIE 1976 $u',v'$ chromaticity. The weights are $\max(0,\min(Y,Y_0))$. Chromaticity ratios, magnitude, changing overlap and the worst-view component are nonlinear. Averages of scores and the score of an average generally differ.

For a trial, $P$ scores four pooled fields with total budget $N$. $H$ averages all six two-field scores. If $E[F_N]=F_\infty+A N^{-p}$ over the relevant budgets, elimination of $A$ gives

$$
\widehat F_{rN}=P+\frac{1-r^{-p}}{2^p-1}(P-H).
$$

Freeze $p=1/2$ before seeing the targets. Test $r=2,8,32$ at $N=128,1024,8192$ spp, with four independent trials per case. The factor at doubling is $1/\sqrt 2$. The input fields are reused across ratios within each trial. Each reference uses fresh streams, up to 262,144 spp in equal chunks no larger than 8,192 spp. The six halves overlap. Use the trial as the unit of uncertainty.

The table compares pooling, averaging individual scores, two symmetric extrapolations, two cancellation corrections, the old fixed next-doubling rule and the finite predictions at $p=1/2$ and $p=1$. The fixed doubling rule deliberately coincides with the half-power prediction for $r=2$. Bias is mean prediction minus finite target. Root mean squared error (RMSE) includes reference noise. Paired mean squared error (MSE) change averages $(\widehat F-T)^2-(P-T)^2$ within trials. A negative mean favors the correction. Standard errors (SE) use trial sample standard deviation divided by the square root of the trial count. They cannot quantify transfer beyond this fixed panel or convergence to an infinite-sample limit.

## 3. Stationary and moving signals

For matched facets $j$, luminance means $Y_{j,1},Y_{j,2}$ and weights $w_j$ given by the smaller visible pixel count, motion is

$$
M=\frac{\sum_j w_j |Y_{j,2}-Y_{j,1}|}
        {\sum_j w_j (Y_{j,2}+Y_{j,1})}.
$$

Use two copies of the centre pane at zero displacement, first with identical streams and then with independent streams. Shared paths must give zero. Independent differences can remain positive because of the absolute value. Compare the floor to the two transitions of each ±1°, ±4° and ±8° arc. Aggregate transitions as 75% mean plus 25% minimum. Shared streams reuse a random sequence across poses while the geometry can change the traced path.

Test 32, 128, 512 and 2,048 spp per pane in four trials. Two 16,384 spp reference arcs per case and step supply moving targets for the two couplings. Within a case and coupling the realized reference is shared, so reported SE conditions on it. The stationary target is exactly zero. Retain the pooled value, a signed half-power extrapolation $P+(1+\sqrt2)(P-H)$ based on two halves, and that same estimate clipped to $[0,1]$. Overshoot is informative. Production motion scoring is unchanged.

The order table counts moving estimates strictly above the same-trial stationary estimate and counts reversals against the finite reference ordering of the four scene cases. Estimated ties are separate and pairs tied at reference are excluded. These comparisons mix designs and lights. Pairs within each trial are dependent.

## 4. Lower-half profiles and optimization

Hold the remaining dimensions fixed for each control. Sweep 40–85% every 1.25 percentage points, plus the original length. Probe 30–37.5% every 2.5 points as a separate extension. Then at every 5 points from 30% through 85% reoptimize table, crown, pavilion and culet with girdle fixed at 3%.

| Family | Table | Crown angle | Pavilion angle | Culet |
| --- | --- | --- | --- | --- |
| OEC | 40–53% | 38–44° | 39–42° | 2–10% |
| Modern round | 54–58% | 33–36° | 40.2–41.4° | 0–1% |

Each family and length has three paired restarts. Random search and Non-dominated Sorting Genetic Algorithm II (NSGA-II) share an initial population of six. Each gets three generations including that population. These are deliberately small repeated searches. Each method sees the same three lights and random streams within a block. The resulting 2,592 proposal rows include duplicates between methods. Common initial designs also match across lengths. The search screens at 16 pixels and 32 spp. Selection and audit use disjoint seed banks with two repeats per light at 24 pixels and 256 spp.

Weighted light return (WLR), forward spread, fire and motion use equal weights after $x/(x+s)$ with scales 0.25, 0.15, 0.010 and 0.10 respectively. Each design is ordered by fewer failed cases, smaller mean normalized violation, higher utility, then identifier. The screen uses the established three-view return and extinction aggregates and worst window. Directional confirmation is a separate per-view test. Scores can be displayed for infeasible designs.

Lock the selection pick per length and for each of three pools, the shared 40–85% interval, the short extension and the combined range. Report the locked pick's new rank and identity of the best audit candidate. Regret is the audited best feasible score minus the selected candidate's audit score, defined only for a pick feasible in both screens. The paired method gap uses mutually feasible pairs. Only the combined-range nominee per family goes to the expanded angular gate. It must pass both ordinary screens and both angular sets to be eligible. A failure remains visible and does not trigger selection of a replacement using audit data.

## Output map

| Output | Use |
| --- | --- |
| `manifest.json`, `progress.json`, `complete.json` | Frozen configuration, worker state, checksums for replay |
| `summary.json`, `report.html` | Compact analysis and portable interactive report |
| `raw/`, `directions/`, `captures.csv` | Compressed native reports and linear signals, direct-window counts, capture index |
| `fields.csv`, `detector.csv` | Per-repeat and mean native and common detector measurements |
| `angles.csv`, `probes.csv`, `angular_exposures.csv`, `checks.csv` | Per-pose tests, translated counts, per-light exposures and joint direction checks |
| `forecasts.csv`, `fire.csv` | Trial-level predictions, targets and error summaries |
| `motion_trials.csv`, `motion.csv`, `motion_order.csv` | Motion samples, conditional errors and panel ordering |
| `proposals.csv`, `observations.csv`, `designs.csv`, `pairs.csv`, `decisions.csv` | Search history, individual scores, candidate summaries, paired gaps and audited decisions |

After verification, run `bash examples/robustness-night.sh pack`. It checks the manifest and all published file checksums and saves `results/robustness-night-review.zip` beside the study. This contains the manifest, progress, completion file, summary, report and all CSVs. Keep raw captures and direction files locally for exact replay. The viewer's filtered export rounds values for display. Use the saved CSV files for analysis.
