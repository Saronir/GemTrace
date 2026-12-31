# Can we select a cut that survives both sampling noise and cutting errors?

GemTrace v0.28.0 | Research plan for a 6.5 mm diamond

**Primary question.** If we keep the crown design of Old European cut (OEC) N2 fixed, can a small change to the pavilion protect short lower halves against cutting errors without giving up optical performance? To answer it, first check how we measure the light, then how we use it to select a geometry.

**Current candidate.** The earlier exploratory screen suggested shortening N2 to 53.75% and adding 0.2° to the pavilion. Its renderer name is `oec-steep`. It is a fixed challenger. Its nominal 95-view [audit](validation-v0.28.0.md) is separate from estimating robustness under fabrication error. The same angular grid was used in earlier work. A fresh seed does not make those angles unseen.

## What stays fixed

We study one ideal symmetric diamond family. Diameter is 6.5 mm, table 48.01612494%, crown 40.2167372818°, culet 3.98499953% and girdle 3%. The full sweep crosses four pavilion angles from 39.373725662° through 39.673725662° in 0.1° steps with 52.5%, 53.75%, 55% and 56.94522299% lower halves. All 16 combinations are evaluated. This removes optimizer starting position as an explanation for a missed point *on this grid*. It leaves continuous and global optima open.

Keep the same 30° field, 60 arcminute Gaussian full width at half maximum, CPU double precision, existing score weights and hard limits. Directional return must be at least 68%, direct windowing at most 2% and extinction at most 35%. A direction grid measures geometry. More wavelength samples at those same positions cannot resolve geometric aliasing.

## Four tests and decisions

### 1. Test the transport estimator

At an interface, Russian roulette continues a ray of contribution $c$ with probability $p$ and weight $1/p$. Conditional on that path, $E[I c/p]=c$ and $\mathrm{Var}(I c/p)=c^2(1/p-1)$. Repeated survival can produce a very large contribution. At total internal reflection (TIR) we test setting $p=1$. This preserves the expected contribution at the decision, subject to the common depth limit. It also changes how much work the renderer does.

Use **fire error at approximately matched surface work** as the primary comparison. Inspect brightness, extinction and motion as checks. For each of three cuts and two lights, the work profile takes four paired calibrations at 128 samples per pixel (spp). From the mean hit ratio $r$ of keep-TIR to standard, choose the nearest multiple of eight to $N/r$, bounded by 8 and $N$. When this equals $N$, use the equal-ray row once. Compare the realized hit ratio and variance times render seconds as well. Hits approximate cost. Timing is affected by concurrent jobs.

The 32 paired trials per budget share seeds within a pair. For a difference $D_i$ use $\bar D$ and its standard error $s_D/\sqrt{32}$. Per cell, average four fresh 2,048 spp films, two under each policy, in linear XYZ tristimulus coordinates before applying the nonlinear score. Root mean square error (RMSE) against that 8,192 spp reference includes finite reference noise. A change in signed error is relative to that reference. Removing one pair at a time gives a sensitivity range for the ratio of standard deviations (SD). It does not give confidence coverage.

**Decision.** Keep standard as the default. Advance the alternative only if the high-budget result survives matching cost, inspection across lights and cuts, and removal of individual trials. If only one outlier drives the gain, add independent seed blocks there. If the mean light level shifts, check depth losses and reference precision first. See [native implementation](transport28.md) and `transport.csv`, `calibration.csv` and `reference.csv`.

### 2. Explain extreme observations

After the point spread function and mask, let $a_i$ be the fraction of interior luminance due to one sampled wavelength path. Report $\max_i a_i$ and $1/\sum_i a_i^2$. The latter measures concentration and cannot count independent observations. A single path can raise the image mean, raise the dark threshold, and make distant pixels cross it.

Use the fresh transport trials for frequencies. One arc counts once even when several panes are extreme. Inspect the fraction reaching 10% share and the changes in extinction classification when the largest contribution is omitted. The three specially selected v0.27 outliers are mechanism checks only. Retain every path for the actual optical scores. `path_records.csv` holds individual panes, `influence.csv` summarizes trials and `stress.csv` keeps the selected cases separate.

**Decision.** If fresh gate changes persist, replicate the affected view before using a cutoff to reject a cut. Check its directional return separately. An extinction artifact cannot rescue a genuine geometric failure.

### 3. Fix the measurement before ranking flashes

Test a single 40 × 40 image at 32 spp, a registered pair at 16 spp each and an 80 × 80 image at 8 spp binned back to 40 × 40. Each spends 51,200 paths per film. The twin pair is also scored separately on the exact same two exposures. Only that last contrast isolates pooling before versus after nonlinear scoring. Two half-budget independent estimates need not outperform a single full-budget estimate.

At 8°/s a 1/256 s shutter integrates 1/32°. Decimate one exposed movie over steps from 1/64° to 4°. Compare the change between the two finest steps in **mean simultaneous complete flashes**, the sum of fully observed durations divided by the sweep time. Also report onsets per second, duration, linear pixel SD, brightness and the support fraction. Use four independent movies as the units of replication. Adjacent frames share samples and exposures overlap.

**Decision.** If counts keep moving and simultaneous flashes stabilize, use the latter for the next study and keep counts descriptive. If both move, refine time or the tracking definition before adding them to utility. Treat either result as provisional with four blocks. Check for changes in the mean before claiming lower variance. The two clipped readouts at linear luminance $Y=4$ test dynamic range only. Saturation discards signal and can make almost anything look stable. See [detector and shutter](detector28.md), `detector.csv` and `detector_pairs.csv`.

### 4. Test the locked geometry decision

Evaluate the 16 designs with identical perturbations of all six coordinates across designs. Vary both angles independently within ±0.2° and each ratio by ±0.5 percentage points, uniformly. These bounds describe a model for sensitivity. No factory data were fitted.

From 12 training draws, lock a nominal utility choice and a robust choice. The latter prioritizes a lower Wilson bound for passing, then mean utility in the worst fifth, then overall mean utility. Standard transport and unclipped readouts stay fixed regardless of the first three results. On **32 new shared errors** compare pass fractions, count discordant outcomes, and check the utility tradeoff. Exclude draw zero from empirical yields. Report unresolved draws separately and count only passes as successes. If the two rules select the same design there is no selection advantage to estimate.

**Decision.** Examine the locked pair first in `cuts.csv` and `cut_draws.csv`. A different standout found by reading the audit needs new errors. With 32/32 passes the pointwise 95% Wilson lower bound is only about 89.3%. If a choice depends on a few near-limit views, refine those and replicate the errors before widening the grid. Require a [full nominal directional audit](certification.md) before promoting a design. A sparse perturbed screen cannot establish full-angle yield. See [cut methods and utility scales](cuts28.md).

## Reproduce and run

From a clean source directory on Linux, use C++20, Make and Python 3.10+ with NumPy for tracing or replay. The planner and viewer use the standard library. The launcher also looks for a neighbouring GemTrace virtual environment. Set `GEMTRACE_PYTHON` to an absolute Python executable if needed.

```bash
make -j"$(nproc)"
bash examples/render-oec-steep.sh
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset oec-steep
```

The render script defaults to 512 × 512, 2,048 spp, D65 studio lighting, 22.5° yaw, 82° elevation and polarization. It writes PNG, linear PFM and metadata under `renders/local`. This pictorial view uses a different sampling regime from the research measurements. For the earlier nominal utility leader use `GEMTRACE_OEC=p093 bash examples/render-oec-steep.sh`. Use `n2` for original N2 or `5375` for short N2 at the original pavilion. Each preset has a distinct output filename.

```bash
bash examples/focus-work.sh plan
GEMTRACE_JOBS=12 bash examples/workday.sh focus
bash examples/focus-work.sh status
bash examples/focus-work.sh view
# After the status says verified
bash examples/focus-work.sh pack
```

The work ceiling is 43,470 captures and 12,025,540,608 spectral paths plus geometric and literature probes. It is a compute budget, with no promised wall time. Allow roughly 15 GB of free disk space for retained films as a planning estimate. Compression and filesystem overhead vary. Add `--hours 8` to the launch to request a pause after about eight hours. Already launched work can finish first. Repeat the launch with the same binary, seed and output directory to resume. Closing a viewer leaves a detached worker running. Sleep suspends local computation. See `results/focus-work.log` for progress and keep `results/focus-work` for replay. The compact review ZIP omits the raw cache.

For small trials prefix commands with `GEMTRACE_PROFILE=smoke` or `GEMTRACE_PROFILE=pilot`. These settings change the experiment. The bundled smoke dataset demonstrates the viewer. In Focus choose Research path for links to the steep audit and exact preset. In Measure use a rocking analysis with the path diagnostics selector to inspect individual panes.

```bash
# Standalone 95-view runs have separate destinations. Choose one per launch.
GEMTRACE_PROFILE=steep GEMTRACE_JOBS=12 bash examples/workday.sh certification
GEMTRACE_PROFILE=steep bash examples/certification-work.sh status
GEMTRACE_PROFILE=steep bash examples/certification-work.sh view
```

The same commands accept `n2` for original N2, `audit` for short N2 or `p093` for P093. To trace independently of unpacked evidence set `GEMTRACE_OUT` to a new directory on every command for that run.

## Where this stops

Freeze these four comparisons before adding more objectives. If they hold up, repeat the locked comparison on new seeds, new orientations and a second light distribution. Then compare measured geometry and registered linear camera movies under calibrated illumination using the [camera protocol](calibrate27.md). Numerical precision, robustness to assumed fabrication errors and physical validation are three different claims.
