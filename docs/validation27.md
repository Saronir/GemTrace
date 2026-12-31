# P008 and the four validation studies

The previous sweep selected P008 by a small set of views and a noisy utility estimate. Three questions remain separate. Does this exact shape clear the directional gates? Does it still look strong on fresh rays? Would a small cutting error change our choice? A fourth concern is the detector itself. Its exposure and frame spacing can change the apparent rate of flashes.

## Run after lunch

From the source folder on Linux, use Python 3.10 or newer with NumPy and a C++20 compiler. The launcher checks the active Python, a local `.venv-deep` and the environments in sibling `GemTrace` and `GemTrace-v0.26.0` folders. You can set `GEMTRACE_PYTHON` to an interpreter path. The CPU binary is built automatically.

```bash
GEMTRACE_JOBS=12 bash examples/workday.sh validation
bash examples/validation-work.sh status
bash examples/validation-work.sh view
```

The first command prints the plan and detaches **one** worker. Leave the machine awake and signed in. Closing the viewer or stopping it with Ctrl+C leaves the worker alone. Set `GEMTRACE_INHIBIT=1` at launch to request a systemd sleep inhibitor on desktops that support it. The default worker count is eight. Twelve is an example for a 16-thread host. It is a concurrency limit. Some stages use fewer jobs. BLAS and OpenMP thread counts are limited to one inside the launcher.

The work plan uses seed 2701. The default destination is `results/validation-work`. Follow the log with `tail -f results/validation-work.log`. It is safe to interrupt the log reader. Check `status` before restarting a worker. Only **verified** means the capture, table reconstruction and checksum checks finished. The final verification rereads the full cache and takes time. The viewer reads checkpoints as the run proceeds. The offline `report.html` is updated after groups of results.

```bash
# When the status is verified
bash examples/validation-work.sh pack
# Optional second, independent replay of the saved data
bash examples/validation-work.sh verify
```

Send `results/validation-work-review.zip` for analysis. It includes the manifest, tables, progress, summary, checksums and offline report. Preserve the local `raw`, `films` and `directions` directories for replay. The review archive omits these caches and any source recordings. It still contains geometry, acquisition settings, fingerprints and derived camera statistics.

### Short runs and recovery

```bash
# Print the full cost without tracing
bash examples/validation-work.sh plan
# Smaller end-to-end trials, in their own directories
GEMTRACE_PROFILE=smoke bash examples/workday.sh validation
GEMTRACE_PROFILE=smoke bash examples/validation-work.sh status
# Run a pilot in the foreground once the executable exists
GEMTRACE_PROFILE=pilot bash examples/validation-work.sh run
```

For a soft capture limit, append `--hours 5` to the launch command. The clock is checked between batches. A batch, reduction or final replay may extend beyond the limit. To resume after a pause or interrupted acquisition, run the original launch command again without the limit. Completed measurements are read from disk. Very short time limits can expire before cache traversal finishes. The worker rejects a different experiment, seed, set of recordings or executable fingerprint in the same folder. Set `GEMTRACE_OUT` to a new location consistently across commands if you change one of these. A second writer is blocked by a file lock.

## What each panel tests

| Panel | Work protocol | Primary interpretation |
|---|---|---|
| [Directional audit](certification.md) | P008, 19 yaws × 5 tilts under three lights | Joint gate decision at each sampled pose. A single unresolved pose blocks a pass. |
| [Finalist selection](adaptive27.md) | Eight fixed OEC designs, eight paired starts, three equal-cost checkpoints and 12 fresh repeats per candidate per block | Does the adaptive choice improve mean utility on independent rays? Check paired gain, standard error, rank and regret. |
| [Cutting tolerances](tolerance27.md) | 21 targets, paired errors on six dimensions, 12 training and 32 fresh draws plus nominal controls | Does choosing a larger lower bound on yield improve the observed pass rate under the stated error law? Compare the two locked choices on their paired audit draws. |
| [Rocking convergence](temporal27.md) | Four cuts, two lights, 40 × 40 pixels, two phases, two repeats, 16 and 64 spectral samples per pixel, steps from 0.03125° to 8° | Compare the two smallest steps at both exposures alongside phase spread and stationary noise. The finest step is still a finite reference. |
| [Camera comparison](calibrate27.md) | Matched simulation repeats plus optional calibrated recordings with two predictions per clip | How much do spatial brightness, frame means and flash statistics differ after one overall gain adjustment? Real data are required for a physical test. |

The work ceiling without recordings is **50,818 captures and 21,696,995,328 spectral paths**. This includes an upper allowance for extinction rechecks. Directional grids and literature calculations are additional. Costs are dominated by 33,280 temporal captures. Reserve roughly 10 GB of working space for the default run. This planning allowance uses sampled 40 × 40 compressed capture sizes of 158–167 kB. Additional camera data and unusual compression ratios can increase it. Neither the work count nor a path throughput alone is a runtime guarantee.

All designs for the first two studies were specified before this run. The finalist and tolerance screens use fewer orientations than the 95-view audit. Utility combines weighted light return, forward dispersion, scene fire and facet motion. Feasibility is reported separately. A winner of a ranking or perturbation study still needs a dedicated angular audit. This release keeps the production optimizer unchanged.

## Reproduce P008 alone

```bash
GEMTRACE_PROFILE=p008 bash examples/workday.sh certification --seed 2701
GEMTRACE_PROFILE=p008 bash examples/certification-work.sh status
GEMTRACE_PROFILE=p008 bash examples/certification-work.sh view
```

The work validation profile repeats the P008 audit by design. There is no need to start this command in parallel. Select **P008 · 95-view audit** on the Validation page to see the bundled result immediately. The renderer preset `p008` opens a 2° tilt and 10° yaw. Its interactive arc has its own detector settings. Use the saved audit data for gate decisions.

## When real recordings are available

Follow the [camera acquisition and conversion guide](calibrate27.md). Keep raw sensor files outside the folder of calibrated NPZ recordings. Add `GEMTRACE_MEASUREMENTS` at the start of a fresh suite or run only the camera comparison in a different folder.

```bash
export GEMTRACE_PROFILE=camera
export GEMTRACE_MEASUREMENTS="$HOME/gemtrace-camera/session-01/measurements"
bash examples/workday.sh validation
bash examples/validation-work.sh status
# Use the same settings to verify or export
unset GEMTRACE_PROFILE GEMTRACE_MEASUREMENTS
```

Each recorded exposure is integrated at three Gauss–Legendre nodes over the angular shutter interval. Two independent random streams give two predictions. Their masks must overlap the measured silhouette by an intersection over union of at least 90% **in every frame**. On the common support, pixel residuals are predicted luminance divided by its clip mean minus measured luminance divided by its clip mean. The root mean square of all residuals and that of the per-frame mean residuals answer different questions. Brightness structure can be wrong even if the mean curve agrees. Flash comparisons use 1.5, 2 and 3 times mean luminance. See `camera_frames.csv`, `camera_probes.csv` and `comparisons.csv`.

A single gain cannot test absolute photometric efficiency. Three-node quadrature approximates an exposure and may miss a narrow flash. The simulations assume a symmetric cut, a matched model light and a Gaussian optical blur. The operator must establish calibration and registration. A metadata declaration by itself does not demonstrate either. Without measurements, the dashboard compares independent simulations with matching shutter settings. Those comparisons quantify numerical repeatability only.
