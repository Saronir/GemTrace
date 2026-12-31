# Fire lab · GemTrace 0.23.0

The lab measures how the scene, sampling pattern and optical score interact. It separates four numerical questions from a cut-design question about lower halves. All results here are simulations of idealized diamonds. No reference in this experiment measures human preferences or the performance of a physical stone.

## Run on Linux

Use the root of this release and a Python 3.10+ environment with NumPy. The viewer only needs the Python standard library. The suite uses the CPU double renderer even on a machine with HIP. The old `gemtrace_deep` package is independent and can stay with your previous build.

```bash
make -j"$(nproc)"
build/gemtrace --version
python3 -c 'import numpy as np; print(np.__version__)'
bash examples/fire-night.sh plan
bash examples/fire-night.sh bench
mkdir -p results
nohup bash examples/fire-night.sh run >> results/fire-night.log 2>&1 </dev/null &
echo $!
```

If NumPy is missing, activate your existing deep-suite virtual environment or run `python3 -m venv .venv`, `source .venv/bin/activate`, then `python3 -m pip install numpy`. On Ubuntu the venv module may require the matching python3-venv package. The wrapper uses the active Python, limits external BLAS thread pools and runs eight renderer workers by default. Set `GEMTRACE_JOBS=6` to leave more room for an interactive viewer. Other environment options are `GEMTRACE_OUT`, `GEMTRACE_BINARY` and `GEMTRACE_PYTHON`.

```bash
tail -n 12 results/fire-night.log
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset fire-lab \
    --fire-results results/fire-night
```

The viewer reads partial summaries and progress, then refreshes while running. A section can stay empty until its first complete batch. Refresh after a paused job resumes. With no run present, omit `--fire-results` to switch between the bundled workflow example, the independent lower-half pilot and the deep OEC check in **Release results**. Change the camera sampler, wavelength sampler, packet size, illumination and lower-half fraction in the live comparison. The two thumbnails show the centre pane and the scores include all three panes. The comparison does not launch the full suite. Click a lower-half value in the results to load that geometry in the main renderer.

For a short end-to-end run use

```bash
python3 -m tools.research.firelab run --profile smoke --jobs 8 --out results/fire-smoke
python3 -m tools.research.firelab verify --out results/fire-smoke
```

For an intermediate run replace `smoke` with `pilot` in both commands. These two profiles shrink every study. Their numerical errors can easily dominate differences between cuts.

### Optional fixed finalists

The old results folder remains read-only. Supply the two six-component geometry vectors from **one** previously locked block. The new experiment holds those winners fixed, even if the same old block was used to suggest a hypothesis. It does not rerun the previous optimizer. Every specimen set includes both families.

```bash
lock="$HOME/projects/dev/GemTrace/results/deep-night/finalists/b000/lock-specimens.json"
test -s "$lock" || echo "Check the previous run folder"
GEMTRACE_OUT=results/fire-with-finalists bash examples/fire-night.sh bench --finalists "$lock"
GEMTRACE_OUT=results/fire-with-finalists nohup bash examples/fire-night.sh run \
    --finalists "$lock" >> results/fire-with-finalists.log 2>&1 </dev/null &
```

Choose one run for a given night. The versioned directory protects the previous build. Avoid rebuilding or changing versions mid-run. `nohup` tolerates terminal closure. System sleep suspends work. A desktop logout may also stop processes under some session policies.

### Budget and recovery

| Profile | Pixel grid | Direct test spp | Independent repeats | Reference per stack | Focused direct renders |
|---|---|---|---|---|---|
| smoke | 12² | 8, 32, 128 | 4 | 16 × 128 | 256, 512, 1,024 |
| pilot | 16² | 8, 32, 128, 512 | 6 | 16 × 512 | 2,048, 4,096, 8,192 |
| night | 24² | 8, 32, 128, 512, 2,048 | 8 | 128 × 2,048 | 65,536, 131,072, 262,144 |

The standard night plan covers 14,814 three-view arcs and up to 25,011,044,352 camera paths before reuse. With fixed finalists it covers up to 22,140 arcs and 48,663,134,208 camera paths. Auxiliary directional probes, weighted light return (WLR) and dispersion maps add work. The benchmark times a short render batch on your own system. Long single-thread jobs at the end can keep running after other workers finish. Expect variable throughput and allow several GB for captures. Run time is machine-dependent.

- To limit a session, append `--hours 8` to **run**. It finishes the current wave, saves a partial report, then stops. A long native capture can overrun the soft limit. Repeat the same command to resume. The time limit starts again each invocation.
- To assess uncertainty at 262,144 spp, use `--stacks 4` or more at planning and launch time. Each additional stack adds one independent pool per scene. Single native runs remain one per focus case and budget. A separate seed and new directory repeat everything.
- Interrupted writes use temporary files and atomic replacement. The manifest fixes the binary digest, design, master seed, specimen dimensions and stack count. Preserve your Python and NumPy versions for byte-for-byte verification. Worker count and time limit may change. A second writer to the same folder is refused.
- Completion creates `complete.json`. The wrapper replays validation from all saved fields. Run `bash examples/fire-night.sh verify` at any time after completion. The reader checks capture digests, sampling flags, geometry, closure, detector masks, depth and boundary errors. It reproduces every summary, CSV and report. A failed check stops the run. Keep the original files for diagnosis.
- `progress.json` tracks current work and `report.html` is self-contained. `summary.json` can be opened in the viewer. `captures.csv` links each flag set and observed path count to `raw/<first two hex digits>/<key>.json.gz`, containing the complete report and linear XYZ. `proposals.csv` contains every trained candidate, including rejected candidates. The other CSV names match the studies below.

## What is measured

Controls are the historical OEC and modern round. Geometry vectors are table fraction, crown angle, pavilion angle, culet fraction, projected lower-half fraction and girdle fraction. Both are 6.5 mm in diameter. Three rigs are used for each specimen, with fixed yaw 25°, elevation 89.9°, observer half-angle 15°, opacity 0.75 and a dark background. The three camera tilts are −8°, 0° and +8°. Width and view spacing are fixed within each profile. Seed streams for path and spectrum are separate. Shared random numbers pair alternatives within a scene. Different exposure roles use distinct stream keys.

Let A and B be the linear XYZ values at each interior pixel, with dispersion enabled and index frozen at 550 nm respectively. Define

```math
c(X,Y,Z) = (4X,9Y)/(X+15Y+3Z),\quad
w_i = \max(0,\min(Y_{A,i},Y_{B,i})),\qquad
F = \frac{\sum_i w_i\|c(A_i)-c(B_i)\|_2}{\sum_i w_i}.
```

Zero colour denominators under the numerical guard contribute zero chromaticity. Zero total weight gives score zero. The arc score is 0.75 times the mean pane score plus 0.25 times the minimum. The chromaticity ratio, minimum, norm and worst-view operation are nonlinear. Pool matching **linear fields** before forming a high-budget estimate. The norm can turn zero-mean noise into positive apparent fire near zero true chromatic difference. Weighting and changing which pane is worst can oppose that effect.

### A · Illumination

`illumination.csv` includes the base scene and one change at a time. Night and pilot vary panel width, height and first-panel relative radiance by factors 0.5 and 2. They test softness 0.15 and 0.65, fill 0.25 and 2, and observer radii 0° and 25°. Smoke uses the first value of each pair. Panel factors multiply tangent-plane half extents. Angular width is twice the arctangent of the half extent. Height is analogous.

For a rectangular panel with tangent half extents a,b, the hard-edge solid angle is

```math
\Omega(a,b)=4\arctan\frac{ab}{\sqrt{1+a^2+b^2}}.
```

For soft edges integrate this formula at dimensions a(1−su), b(1−sv) with independent densities 6u(1−u), 6v(1−v) on [0,1]. This reproduces the cubic inward feather by integrating hard-edge rectangles. The host uses a 16 × 16 Gauss–Legendre rule. `--box-power fixed` scales all panels together to preserve the original sum of radiance times effective solid angle for each rig. This is a source-side normalization before background fill and observer obstruction. It leaves irradiance on a particular facet free to change. `--box-power native` preserves the old unnormalized behaviour. The first-panel dimensions are in the CSV and all panel parameters are in each raw report.

Every variant has an independent four-chunk reference at its own lighting setting. Its error describes both test noise and finite-reference error. Paired Δ compares scores with the unmodified rig at equal cost, so it can include a real change in fire. Local orders use all subsets of size 1, 2, 4 and, when available, 8 from the largest direct test budget. These overlap. The same order summary appears alongside every budget for a given variant.

### B · Allocation

`allocation.csv` factors a total N into M independent positions and K wavelengths per position, N = MK, with K = 1, 2, 4, 8, 16, 32. Each packet shares camera jitter and a transport seed. Each lane still traces its own wavelength-dependent trajectory. This changes spatial coverage and between-wavelength covariance together. Total primary paths per arc are 6 × width² × N.

### C · Sampling designs

`variance.csv` crosses three position designs with three spectral designs at K = 8. The last arm is fully independent positions and wavelengths at K = 1. Both B and C start at 32 spp. Use `--backend cpu --precision double` for these settings.

- `--pixel-sampler iid` uses ordinary subpixel jitter. `stratified` jitters one point in each dyadic rectangular cell with a randomized index permutation. `sobol` digitally shifts a two-dimensional Sobol net independently per pixel. The net covers camera positions only. Scattering and reflection draws retain their usual random streams.
- `--wave-sampler packet` uses one uniform offset per packet. For packet j and lane k the normalized wavelength is (k + (j + U_j)/M)/K. The existing eight-lane packet is the default. `jittered` replaces U_j by an independent U_jk. Both cover every global wavelength bin once. `iid` draws from the full band with replacement. The simulated band is 380–780 nm.
- Across replicates, the variance ratio is baseline sample variance divided by method sample variance. Time efficiency multiplies this ratio by baseline time divided by method time. Timings include subprocess startup and native output. Inspect RMSE and mean error too. Low variance can coexist with a large systematic shift.

### D · Deep convergence and predictions

`depth.csv` pools independent chunks into disjoint groups at each level. Smaller groups are nested in larger groups, so adjacent levels are correlated. At the largest single-stack budget, there is one estimate and no estimated SE. `native.csv` includes independent full-length single renders for OEC studio and round stripboxes. A single long sequence partitions the wavelength band differently from many short ones. Both sampling design and random error can explain their difference.

For mean scores A, B, C at budgets n, 2n and 4n, the descriptive order is

```math
p=\log_2((A-B)/(B-C)).
```

The lab leaves p blank unless both drops are positive. When the leading bias is proportional to the inverse square root of the budget, the next drop is the last drop divided by √2. The resulting prediction targets a finite doubling. A limit extrapolation would multiply by 1/(√2−1) instead.

`forecast.csv` uses independent sets of twelve chunks. In each of three rotations four chunks form the test and the other eight form the target. In the night profile this tests 8,192 → 16,384 spp. The remainder stays in the depth study. P denotes the four-chunk pool and H is the average of its six two-chunk scores. The lab compares P, the mean of four separate scores, 2P−H, P+(P−H)/(√2−1), two norm-contraction adjustments and the prediction P+(P−H)/√2. The contraction term compares the norm of an averaged weighted colour vector with the mean norm of the two half vectors. It uses the pooled denominator and the pooled worst pane and is averaged over all three balanced splits. It is nonpositive. The two adjustments add this term to P with multipliers 1 and 1/(√2−1). These diagnostics are left unclipped. They never replace the production score.

Only independent twelve-chunk **blocks** support independent replication. Fold errors within a block share observations. The finite reference has noise and may itself be biased. No test establishes a universal convergence power.

## Does the optimizer prefer short lower halves?

The old search imposed 40–60% for OEC and 75–85% for round. Even an exact optimizer would leave a 15-point gap. The controls are at 60% and 75% by construction. The modern control has a 53% table and 36.75° crown, outside the original modern search ranges, so a control sweep and a full search answer different questions. The [geometry definition](geometry.md) uses a projected girdle-to-centre fraction. Check conventions before comparing with grading reports.

1. `lower.csv` sweeps 40–85% in 2.5-point steps at night, changing only lower halves. Three lights use four matched confirmation replicates. Inspect failures and compare the selected in-range and unrestricted points. The same sweep selects and scores its best point. Its paired SE is descriptive and omits selection uncertainty.
2. `restarts.csv` compares the two original domains and a shared 40–85% interval. All other family bounds and the 3% girdle stay fixed. The two methods begin with the same candidates in a block. When ranges change the normalized coordinates stay paired. A wider search does not automatically inherit the narrower search's best candidate.
3. Each of six independent starts trains four arms per cut with 12 candidates × 4 generations per arm. Each proposal gets all three lights at 16² and 32 spp. NSGA-II uses constrained Pareto ranking and crowding. Random search draws fresh candidates after the common initial population. Both select across the full proposal history. Each winner gets four fresh 24², 512 spp arcs per light. No change of lighting distribution or manufacturing tolerance is included in this particular check.
4. `contrasts.csv` matches shared minus original by method and NSGA-II minus random by domain within a block. Positive utility differences favour the first term among feasible designs. Verdict +1, 0 or −1 compares failure count, average normalized violation, then utility. Assess search variability across independent blocks. Within-block paired SE measures variation across confirmation replicates.

The constraints are light return ≥ 0.68, extinction ≤ 0.35 and windowing ≤ 0.02. Utility is the mean of x/(x+k) across WLR, forward spread, scene fire and motion with k = 0.25, 0.15, 0.010 and 0.10 respectively. Results are conditional on these choices. Changing resolution, the motion estimator or the target utility can move the optimum.

If both methods gain on fresh rays after widening the interval, the bounds likely mattered. If one consistently loses at fixed bounds or stagnates while independent starts find better feasible cuts, inspect `proposals.csv` for early collapse. If confirmation reverses training ranks, investigate sampling and fidelity. A best point at a range endpoint warrants a wider follow-up. No finite search proves global optimality.

See the [release validation](validation-v0.23.0.md) for completed work and limitations.
