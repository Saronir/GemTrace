# Optical stability studies · GemTrace 0.24.0

The work profile asks whether detector averaging, finite reference error, feasibility checks or the choice of optical utility can change a design decision. These are simulations of 6.5 mm clear diamonds. All four studies share the CPU double renderer, three light rigs (studio, soft window, stripboxes), fixed viewing angles −8°, 0° and +8°, 25° yaw, a 15° observer cone at opacity 0.75, and eight wavelengths per camera position. The arc fire score and motion interval follow [Fire lab](fire-lab.md). No production cut bounds, material tables, score or selection defaults change.

## Start a workday run

Use Linux with a C++20 compiler, Make, Python 3.10+ and NumPy. Start in the project root. Reuse the deep-suite virtual environment if it is already installed. The local viewer uses only the Python standard library.

```bash
if [ -f .venv-deep/bin/activate ]; then source .venv-deep/bin/activate; fi
make -j"$(nproc)" &&
build/gemtrace --version &&
python3 -c 'import numpy; print(numpy.__version__)' &&
bash examples/stability-work.sh plan &&
bash examples/stability-work.sh bench &&
bash examples/stability-work.sh start
```

The launcher defaults to eight workers and one renderer thread per worker. It limits BLAS thread pools. **Start** detaches a new process session, redirects all terminal streams, appends to `results/stability-work.log` and automatically replays the entire study when rendering finishes. **Run** runs in the foreground. Only launch one worker group per output directory. Keep your machine awake and signed in. With systemd, `GEMTRACE_INHIBIT=1 bash examples/stability-work.sh start` requests a sleep/idle inhibitor for the lifetime of the job. Some sessions do not allow it. Check the launch log.

```bash
bash examples/stability-work.sh status
tail -f results/stability-work.log
# Ctrl+C ends tail. The viewer is also independent.
bash examples/stability-work.sh view
```

The viewer can open before data is available. Results appear when individual batches complete. It polls every 12 seconds until verification succeeds. For the embedded reduced example in a checkout without the default work run, open `python3 tools/viewer.py --binary build/gemtrace --port 0 --preset stability`. Use `--stability-results DIR` to select another folder. Click a design to open its exact dimensions in Measure. The interactive renderer uses preview settings. Use the saved protocol to reproduce research exposures.

**Resume** by repeating the start command. Leave the checkout, Python environment, compiled binary, seed, profile and stack count unchanged. To set a soft limit of eight rendering hours per launch, append `--hours 8`. The current wave can overrun that time and final verification is separate. To restart with different settings, choose a fresh output directory. A completed run in the same folder triggers verification only.

```bash
bash examples/stability-work.sh verify
# Independent smaller test, with its own directory
GEMTRACE_PROFILE=smoke GEMTRACE_OUT=results/check24 bash examples/stability-work.sh run
```

For a new study you can export `GEMTRACE_PROFILE` and `GEMTRACE_OUT` before planning and launching. By default each profile has its own output folder. Other options are `GEMTRACE_BINARY`, `GEMTRACE_PYTHON`, `GEMTRACE_JOBS`, `--seed` (default 2401) and `--stacks` (2–16 independent stacks per scene). The Python interface is `python3 -m tools.research.stability --help`. Both interfaces derive the default output `results/stability-PROFILE` from the selected profile. Use the same environment settings for monitoring and resuming.

| Profile | Detector sides | Repeats | Spp per reference stack | Stacks | Search starts per method and cut | Upper camera paths |
|---|---|---:|---:|---:|---:|---:|
| smoke | 12, 24 | 2 | 512 | 2 | 1 | 28,975,104 |
| pilot | 16, 32, 64 | 3 | 4,096 | 2 | 2 | 363,184,128 |
| work | 16, 32, 64, 128 | 4 | 262,144 | 3 | 6 | 23,793,795,072 |

One paired arc costs six times side squared times spp. Here spp counts spectral paths per pixel **per view and index model**. The work profile has at most 9,072 arcs before shared proposals and cached jobs. Probes, WLR, forward maps, capture compression and replay add time beyond camera tracing. The benchmark measures short camera renders only. Allow several GB of free space. A workday completion time depends on hardware and CPU load.

## 1 · Detector-controlled convergence

The panel consists of historical control dimensions with OEC lower halves 40%, 60%, 65% and modern round 50%, 75%, 80%, plus two fixed OEC designs from the v0.23.0 night experiment. The latter were the shared-range NSGA-II winners from blocks 0 and 2 at seed 2301. The exact six-component vectors are in `tools/research/stability/protocol.py` and the run manifest. Lower half is the projected girdle-to-centre fraction. These hypotheses were chosen after examining the previous results.

Each exposure yields a native score and a common-detector score. A coarse pixel of side ratio r covers r² fine pixels. For each pane and each of the dispersive and frozen-index images, the common field is

```math
\bar X_c = r^{-2}\sum_{j\in c}X_j.
```

Here X is the linear XYZ vector. All children must exist. The coarsest interior mask and its centre facet labels define the common detector. Pooling precedes chromaticity conversion, norms, thresholds and motion estimation. At the base side the two scores must coincide.

- **Matched spp** holds 128 spp fixed across 16, 32, 64 and 128 pixels per side. Total spectral paths grow with area.
- **Matched paths** uses 2,048, 512, 128 and 32 spp respectively. Each common cell receives 2,048 spectral paths. Coincident acquisitions are reused.

For each metric and adjacent pair, the software computes the mean and standard error of repeat-index differences. Distinct grid acquisitions use fresh streams. Native and common results from one acquisition share rays. The pass flag compares the absolute mean difference to an engineering tolerance of 0.0005 for fire, 0.005 for motion and extinction, or 0.01 for brightness. A pass alone does not establish statistical equivalence. This arc definition uses the existing Fire lab angular aggregation. Historical studies with other angular weights should be compared separately.

## 2 · Independent reference uncertainty

For each of the two original controls (OEC 60%, round 75%) and three rigs, the full profile produces three disjoint stacks at 24². Each contains 128 × 2,048 spp. At a given level, linear fields in each disjoint group are averaged before scoring. Scores of groups within a stack are averaged. Independent **stacks** are the units for estimating the mean, SD and SE at every level, including the top. Adjacent levels are nested. The SE of their difference uses paired differences within stacks. An order is reported only for two strictly positive consecutive drops.

Six additional trials per scene each use four new input chunks and eight new target chunks. Let P be the score of the four pooled inputs and H the mean of the six two-chunk scores. With leading bias proportional to the inverse square root of sample count, the finite-doubling prediction is

```math
\widehat F_{2N}=P+(P-H)/\sqrt{2}.
```

The extrapolated limit under the same assumption uses a divisor of √2 − 1 instead. The seven [Fire lab estimators](fire-lab.md) are scored against both the independent doubling and the mean of the deep stack scores. For the common deep target, the estimated variance of the mean signed error is the trial variance divided by trial count **plus** the reference variance divided by stack count. RMSE uses the observed errors without removing reference noise. A noisy finite target cannot prove absence of asymptotic bias. No overlapping test folds are counted as independent trials.

## 3 · Feasibility stability

Each family has six paired random and NSGA-II starts with matched initial populations, a shared 40–85% lower-half range and 12 candidates × 4 generations per method. The other four free dimensions retain the family bounds in `design.py`. Training uses 16², 32 spp and shared random numbers within a block. The constraints are return ≥ 68%, extinction ≤ 35% and worst windowing ≤ 2%. Acceptance requires every test case to pass.

Freeze all winners, including those that failed training, and add the eight fixed designs. Cross 16²/24² and 32/512 spp at a 2 × 2 subpixel probe grid, using four matched repeats under each light at each combination. The four settings use shared seeds. The selection and audit images have disjoint seeds at the same 24² and 512 spp. Each uses 8,192 WLR samples and a 48-pixel forward map. Study noise can still affect extinction and utility.

Independently sweep the deterministic directional grid to 768 samples per axis. Check matched densities at 16 × 4 versus 32 × 2 and 24 × 4 versus 48 × 2. Windowing and directional return must agree at equal density and remain constant with spectral sample count and lighting. Each density is one deterministic evaluation per design. Counting every repeat as fresh evidence for windowing would inflate the evidence.

The native decision uses the current directional values. The dense decision substitutes the finest directional window and return measurements, keeping the spectral extinction check. Guarded selection requires both. `transitions.csv` counts false accepts and false rejects for each gate relative to the dense audit, with one observation per restart. The dense gate and dense audit share deterministic probes. This is a sensitivity check relative to a finite grid, with independent spectral exposures for audit.

## 4 · Objective-weight sensitivity

For weighted light return, forward spread, scene fire and motion, let the scales be (0.25, 0.15, 0.010, 0.10). With nonnegative normalized weights, the decision utility is

```math
U_w(g)=\sum_{j=1}^4 w_j\left[\frac{1}{m}\sum_{i=1}^{m}\frac{x_{ij}(g)}{x_{ij}(g)+s_j}\right].
```

Equal weights reproduce the existing mean utility. Sweep all 165 nonnegative weight vectors on a simplex with step 1/8, including vertices, plus 41 motion weights from zero to one with the other weights equal. The viewer also supports continuous reweighting. Count winners separately within each family for the fixed panel and for the panel augmented with new search winners. Weighting re-ranks a finite pool and does not rerun NSGA-II for each vector. Grid shares are sensitivity measures rather than probabilities of consumer preference.

Choose the highest selection utility among dense-pass candidates, breaking exact ties by design ID. Keep that choice locked on audit failure. For a passing choice, report the maximum eligible audit utility minus its audit utility. Regret is undefined for a failed or absent choice. Selecting the comparison maximum on audit data can itself introduce optimism. Weights reuse outcomes and are dependent.

## Files and validation

- `progress.json`, `summary.json` and `report.html` provide a monitor, numerical snapshot and portable report. The HTML works offline. The final live progress phase is **verified** after a successful replay. A stale status after a power loss records only the last checkpoint.
- `manifest.json`, `captures.csv`, `raw/` and `complete.json` preserve the design, flags, digests, compressed native reports, linear XYZ and output hashes. Resume checks each capture and rejects changed manifests. A single writer owns a directory. Final verification reconstructs all tables and the HTML and compares bytes.
- CSVs include `designs`, `proposals`, `observations`, `feasibility`, `probes`, `transitions`, `weights`, `fields`, `detector`, `stacks`, `depth`, `forecasts` and `prediction`. The last two contain per-trial errors and aggregate statistics respectively.
- To share a completed study for interpretation, send its `report.html`. For an independent replay, retain the complete output folder including captures.

See [release validation](validation-v0.24.0.md) for what was exercised locally.
