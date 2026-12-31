# GemTrace 0.26.0 · Optical certification

## What does a pass mean?

A pass describes a simulated ideal diamond at the sampled angles, lights, grids and detector settings. It says nothing about untested orientations, manufacturing error, a particular physical stone or an observer's preferences. The reserved word `unresolved` records last-step sensitivity at a threshold. The program never treats it as a pass.

The v0.25 run exposed two hazards. An apparent maximum window could move when a grid was refined, and changing only the spectral sample count left directional errors unchanged. The new release revisits every angle at twice the base density before deciding which cells to examine further. It also separates prediction, detector sensitivity and search decisions into controlled studies.

| Study | Question | Main evidence |
|---|---|---|
| Directional audit | Does each view meet all three optical limits after refinement? | Per-pose results, split extrema, shifted counts, return and extinction checks |
| [Fire prediction](certification-optics.md) | Does a rule chosen on calibration geometry and lighting predict fresh finite targets elsewhere? | Paired trial losses, bias, root mean squared error and held-out errors |
| [Detector sampling](certification-optics.md) | Does a fixed detector change as the internal optical grid is refined? | Native and fixed footprints, blur changes and differences from the finest sampled grid |
| [Search budgets](certification-search.md) | Do explicit guard views change feasibility, rankings and regret? | Common candidates, locked decisions, fresh audit streams and matched prefixes |

## Running the suite on Linux

The viewer uses standard-library Python. Simulation studies need Python 3.10 or later with NumPy, a C++20 compiler and GNU Make. The workday script looks for a usable Python in the active environment, `.venv-deep` and the sibling `../GemTrace/.venv-deep`. To select another environment, export `GEMTRACE_PYTHON=/absolute/path/to/python3`. The script leaves that environment unchanged. On a fresh system with Python's venv module installed you can create one with the following commands.

```bash
python3 -m venv .venv-deep
.venv-deep/bin/python3 -m pip install numpy
```

From the root of the v0.26.0 source release, use the following command to build the CPU executable, print the plan and launch a detached worker.

```bash
bash examples/workday.sh
```

The worker uses eight single-threaded CPU subprocesses by default. The script does not require a GPU. To select a smaller number of workers, prefix the command with `GEMTRACE_JOBS=4`. Select a different profile with `export GEMTRACE_PROFILE=audit` before running the launcher and keep that variable set for follow-up commands. The default profile is `work`.

| Profile | Panel | Use |
|---|---|---|
| smoke | 6 poses on N2 at 53.75% | Check all four pipelines and replay |
| pilot | 15 poses each on two stones | Reduced crossed trial and nested search |
| audit | 95 poses on N2 at 53.75% | Repeat the bundled angular experiment alone |
| work | 95 poses each on five stones | All four studies, including the identical N2 experiment |

The full profile adds the original N2, the v0.25 Round 40 winner, R5 and OEC 55 as directional controls. The work plan caps spectral work at 21,840,814,080 paths across 21,930 captures before reuse. This includes a conservative allowance for rechecking every extinction observation. Directional grids and literature probes cost extra. Runtime depends on the machine. The benchmark extrapolates the camera portion only.

```bash
bash examples/certification-work.sh plan
bash examples/certification-work.sh bench
bash examples/certification-work.sh status
bash examples/certification-work.sh view
tail -f results/certification-work.log
```

The viewer and `tail` can each be closed with Ctrl+C while the detached worker continues. Keep the machine awake. If available, `GEMTRACE_INHIBIT=1 bash examples/workday.sh` requests a systemd sleep inhibitor. Use `bash examples/workday.sh --hours 8` in place of the unlimited launch for a soft time limit. The current batch finishes before pausing. Verification can extend beyond the compute limit. Use the same launch again without the limit to resume. The worker checks the saved plan and executable fingerprint and rejects two concurrent writers. A different seed, executable, field, blur or profile needs a different output directory. Use `export GEMTRACE_OUT=results/my-second-run` for that directory.

The launcher also accepts `--seed`, `--field` in degrees and `--blur` in arcminutes. The nominal blur must be positive. The detector study always includes an additional zero-blur control. The native executable rejects excessively broad kernels. The dashboard defaults to `results/certification-work` or a directory supplied through the wrapper.

### Completion and recovery

The worker saves checksummed linear films in `raw/` and direction counts in `directions/`. A verified run has a complete summary, a file inventory in `complete.json` and phase `verified` in `progress.json`. Replay reconstructs all output tables and checksums from retained measurements. It does not fire new rays. Keep this version of the code and its HTML template with the results. The review archive omits the measurement cache, so keep the full directory for future verification.

```bash
bash examples/certification-work.sh status
# Replay is automatic. Use this to explicitly verify an existing completed run.
bash examples/certification-work.sh verify
bash examples/certification-work.sh pack
```

The default review archive is `results/certification-work-review.zip`. Export requires successful replay and no active writer. A changed CSV, missing capture or different manifest is an error. Progress is measured against an upper bound. It can finish below 100%. If the log shows an exception, fix its cause and repeat the same launch. Preserve the original output for diagnosis.

## Inspecting the results

```bash
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset certification
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset n2-5375
```

Use the dataset menu to switch between live data, the shipped 95-view audit and a four-study smoke example. Select an angle in the matrix to inspect its retained and initial measurements, shifts and grid convergence. Geometry links load the interactive Measure view. That view renders a single rocking arc. Its quick settings differ from the full audit. The offline HTML works without a local server and supports filtering and CSV extraction.

To plot the full audit with Matplotlib, run `python3 tools/plot_certification.py tools/reference/n2-5375.json n2.png`. The viewer and study runner do not require Matplotlib.

## Locked geometry and directions

The 6.5 mm Old European cut (OEC) changes one input from N2. Its lower-half length changes from 56.94522299% to 53.75%. All other coordinates stay fixed.

| Table | Crown | Pavilion | Culet | Lower halves | Girdle |
|---:|---:|---:|---:|---:|---:|
| 48.01612494% | 40.2167372818° | 39.3737256620° | 3.98499953% | 53.75% | 3% |

The 50 selection views use yaw 0° through 45° at 5° intervals. The other 45 use 2.5° through 42.5° at the same spacing. Each bank crosses its yaws with 0.1°, 2°, 4°, 6° and 8° tilt from the table normal. Each pose includes studio, soft-window and stripbox lighting. The seed is 2601. The geometry was picked after exploratory checks on three of these directions. The full-panel check is a numerical follow-up. It is not a blind test of a previously unseen design.

Each capture uses a three-pane rocking arc with a matched dispersive and nondispersive film at each pane. The positive-tilt pane supplies the named pose. Each base exposure uses 24 × 24 pixels, 64 spectral samples per pixel, a 30° field and a 60 arcminute Gaussian full width at half maximum (FWHM). The detector comparison varies the internal grid separately. The three lights share the same geometry. For each pose take the minimum directional return and maximum extinction over lights.

### Geometric accounting

The native directional transport follows polarized-renderer geometry with the scalar, 550 nm directional probe. It traces Fresnel energy until termination or 1,024 interactions. The code checks the sum of return, leakage, external glare, absorption and residual against unity. The angular return gate uses upper-hemisphere energy per hit. The weighted light return objective uses a separate illumination model. The window fraction is direct exits divided by gem hits. Extinction is the fraction of interior pixels with luminance at or below one tenth of the mean.

For four translated grids with offsets in {0.25, 0.75}², each of side $n$, let $h_j$ be gem hits, $d_j$ direct paths and $R_j$ mean returned energy among hits. Their cells partition the centered grid with side $2n$. GemTrace independently counts centered hits and direct paths and requires exact equality. It evaluates

$$
W_{2n}=\frac{\sum_j d_j}{\sum_j h_j},\qquad
R_{2n}=\frac{\sum_j h_j R_j}{\sum_j h_j}.
$$

An unweighted average of the four fractions could change the answer. These shifts describe deterministic sampling sensitivity. They are not independent trials.

### Refinement and decision rule

1. Every view gets a centered $n=96$ check, the four shifts above, and a centered $2n$ window count. The 96-grid return comes from the spectral analysis's built-in geometric pass. The 192-grid return comes from the four shifted full-transport grids.
2. Refine return at $4n$ when either centered value is within one percentage point above the 68% floor or lower, a phase misses the floor, or the view ties for the lowest $2n$ return in its bank. If the last change still spans the limit or the gap is at most 0.05 percentage points, refine to $8n$.
3. Refine each positive tied $2n$ window maximum and all views with any centered or shifted window fraction at least 1.8%. Use $4n$, $8n$ and $16n$ window tests. Full return grids also supply window counts, and any newly exposed near-limit window continues to the cap.
4. If the base worst extinction reaches 31%, render all three lights again at 256 spp with fresh seeds. Keep the new observation and record the original as well.
5. Compare the last two available values for each metric. Mark a limit unresolved when the final distance to it is no bigger than the last absolute change or the minimum guard band, whichever is larger. The bands are 0.05, 0.01 and 0.5 percentage points for return, window and extinction respectively. Resolve a violation of a separate metric as a failure even if another limit remains uncertain. A split passes only when every view resolves as passing.

The limits are inclusive at 68% return, 2% windowing and 35% extinction. Near equality can still be unresolved. These empirical guard bands are sensitivity checks, with no stated confidence level. In particular, extinction is stochastic and its final change can include Monte Carlo noise. A full numerical pass cannot prove continuous-angle feasibility.

The new command below reports the energy components and window counts on any requested phase. Omitting `--transport full` retains the cheaper first-exit behavior.

```bash
build/gemtrace direction --cut old-european --material diamond \
  --diameter 6.5 --table .4801612494 --crown 40.2167372818 \
  --pavilion 39.373725662 --culet .0398499953 --lower-half .5375 \
  --girdle .03 --fov 30 --yaw 22.5 --elevation 89.9 \
  --density 384 --transport full
```

The machine-readable files are `checks.csv` for the two decisions per design, `angles.csv` for retained and base values, `probes.csv` for raw grid counts with linked return values, and `angular_exposures.csv` for each spectral rig. See [the validation record](validation-v0.26.0.md) for the shipped results.
