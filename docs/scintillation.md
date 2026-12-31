# Spatial and temporal convergence of scintillation

Use this companion to the [certification studies](certification.md) to test how the apparent activity of each cut changes with detector size, frame interval and scoring choices. The time series and the resolution ladder are separate experiments. The work profile does not render 129 frames at every spatial size.

## Choosing a run

From the source root with Python 3.10+, NumPy and a C++20 compiler available, choose **one** of the following. Each launch builds the CPU binary, prints the plan, and uses a detached process per study.

```bash
# Share 12 worker slots between certification (8) and scintillation (4).
GEMTRACE_JOBS=12 bash examples/workday.sh both

# Or run the companion separately, e.g. with four unused threads.
GEMTRACE_JOBS=4 bash examples/workday.sh scintillation
```

With both workers, set the combined budget to at least two jobs. The default is eight split five and three. A worker slot runs one single-threaded renderer at a time. The Python coordinators, build, analysis and I/O have additional costs. Select `GEMTRACE_BUILD_JOBS` to limit compiler concurrency separately. To request a soft eight-hour stop, append `--hours 8`. Leave the computer awake. On systems with a functioning systemd session, the optional prefix `GEMTRACE_INHIBIT=1` asks to block idle sleep.

```bash
# Check status. A viewer can be stopped with Ctrl+C independently.
bash examples/certification-work.sh status
bash examples/scintillation-work.sh status
bash examples/scintillation-work.sh view
tail -f results/scintillation-work.log

# Once the corresponding phase reads verified
bash examples/scintillation-work.sh pack
bash examples/certification-work.sh pack
```

The second viewer preset is `scintillation`. It includes a small example plus live data, plots, geometry links and CSV export. Open the generated `results/scintillation-work/report.html` offline for a snapshot. The default review ZIP is `results/scintillation-work-review.zip`. Retain the full output including the raw files and films for replay or measurement comparisons.

Resume paused workers individually using the same command with `certification` or `scintillation`. To resume two paused workers use `both` again. Keep the same binary, profile, seed and results directory. The directory lock prevents duplicate writers. To try a smaller run, export `GEMTRACE_PROFILE=smoke` or `GEMTRACE_PROFILE=pilot` in the shell before launch and retain it for subsequent inspection. Unset it to return to the work profile. See [certification](certification.md) for Python environment setup. To repeat verification or compare a camera recording, use the same environment with NumPy.

## Work design

Compare N2 at 53.75%, original N2 and the round 40 control under studio, stripboxes and soft-window illumination. Each of these nine scenes has two independent random streams. Hold the field at 30° and the Gaussian blur at 60 arcminutes full width at half maximum. Each optical capture includes three panes and paired dispersive and nondispersive paths. The work budget is 2,412 captures and 3,328,376,832 spectral paths plus geometric and literature probes. The smoke profile exercises the pipeline cheaply. Its coarse images do not resolve the convergence questions.

### Spatial resolution at fixed work

| Pixels per side | Spectral samples per pixel | Paths per pane and spectral model |
|---:|---:|---:|
| 24 | 4,096 | 2,359,296 |
| 48 | 1,024 | 2,359,296 |
| 96 | 256 | 2,359,296 |
| 192 | 64 | 2,359,296 |
| 384 | 16 | 2,359,296 |

Measure brightness, fire, motion and extinction both on the native detector and after integrating linear colour signals back to the 24-pixel footprint. Native pixels get noisier as they get smaller at fixed total work. A change in native fire can therefore mix spatial detail and nonlinear sampling bias. Use the fixed detector to limit this confounding and cross-check with the separate certification detector study. The finest observation remains a finite reference.

### Temporal resolution at fixed speed

The work sweep samples 129 poses from 0.125° to 16.125° in the same direction at 25° yaw, using 48 × 48 pixels and 64 samples per pixel. The tilt stays positive so crossing the pole cannot flip the image orientation. Only the registered positive-tilt pane supplies a time sample. At the assumed constant 8°/s this is a two-second sweep. Each coarser sequence takes a stride through exactly the same fine frames, including both endpoints.

| Step in degrees | Frames | Equivalent frames per second |
|---:|---:|---:|
| 0.125 | 129 | 64 |
| 0.25 | 65 | 32 |
| 0.5 | 33 | 16 |
| 1 | 17 | 8 |
| 2 | 9 | 4 |
| 4 | 5 | 2 |
| 8 | 3 | 1 |

Within each repeat, use common random numbers along the trajectory. Compare successive facet signals with a stationary control using independent repeats at each matched angle. The two stationary estimates share the same comparisons. Mean adjacent motion depends on the step itself. Check accumulated variation over the full sweep too. A small step can increase accumulated variation through sampling noise. Compare the stationary scale before interpreting a rise as extra scintillation. A single sweep phase can miss short events. Its nested sequences are correlated.

**A known example of temporal aliasing.** The regression test inserts two 0.5° pulses on the 129-frame timeline. Each lasts 62.5 ms at 8°/s. With a brightness threshold twice the mean, both pulses are detected at 0.125°, 0.25° and 0.5°. The 1° samples entirely miss the brighter pulse. The other pulse happens to align with the middle of the 8° sequence. Its three-frame duration estimate is 1 second, a factor of 16 too long. This example tests the measurement method on constructed signals. It says nothing about the typical flash duration of a diamond.

### Flash and utility diagnostics

[Flash definitions and camera matching](flashes.md) document onset rate, area, relative intensity, duration, contrast and boundary censoring. The three brightness thresholds are illustrative sensitivity settings. [Utility sensitivity](scintillation-utility.md) compares 165 objective-weight combinations with motion or a flash activity index as the fourth input. The scores quantify dependence on the chosen definition. They cannot establish human preferences.

For a physical comparison, supply a registered, calibrated sequence with matching cut coordinates, light, angle, exposure metadata and detector response as described in the camera guide. The comparison command rejects incompatible inputs. No physical measurements are bundled.
