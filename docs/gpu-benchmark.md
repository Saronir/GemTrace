# Benchmarking the actual AMD GPU

`tools/benchmark_gpu.py` runs the same GemTrace scene on **CPU double**, **HIP
double**, and **HIP float**, saves every render, and reports measured timings
and linear-image differences. It uses only Python's standard library. It
requires a HIP-enabled executable and a visible GPU; it stops if either is
missing. Portable host execution of the GPU transport code is never used as a
substitute for GPU timing.

## Run it on the GPU machine

Complete the [GPU setup](gpu-setup.md) first. Run the correctness gate before
benchmarking; the benchmark does not automatically repeat it:

```bash
cd ~/projects/dev/GemTrace
make hip HIPCC="$ROCM_PATH/bin/hipcc" GPU_ARCH=gfx1201 -j"$(nproc)"
./build-hip/gemtrace devices
make gpu-check HIPCC="$ROCM_PATH/bin/hipcc" GPU_ARCH=gfx1201
python3 tools/benchmark_gpu.py --device auto
```

`make gpu-check` and this benchmark answer different questions. The validation
gate checks the transport implementation, including the full seed-42 float
benchmark scene added in v0.3.1. The benchmark measures the actual
available HIP device and checks its recorded outputs. A successful host test
does not establish GPU performance or successful device execution.

The benchmark's default binary is `build-hip/gemtrace` in the project containing
the script. For another build or a specific device:

```bash
python3 tools/benchmark_gpu.py \
  --binary build-hip-cmake/gemtrace --device 0 \
  --size 256 --spp 256 --repeats 3 --threads 0 --seed 42 \
  --output renders/my-rx9070-benchmark
```

Replace device `0` with the index from the real `devices` report. With `auto`,
the script selects a discrete GPU before an integrated GPU, prefers `gfx1201`
within that category, then prefers larger reported memory. It records and pins
that selected device ID for every HIP invocation. On the machine described in
the setup guide, verify the selected device's PCI address is `03:00.0`.

The default run consists of:

| Setting | Value |
| --- | --- |
| Measured cases | CPU double, HIP double, HIP float |
| Measured image | 256 × 256 pixels |
| Samples | 256 wavelength paths per pixel |
| Repeats | 3; paired seeds 42, 43, 44 |
| CPU workers | `--threads 0`, renderer automatic selection |
| Maximum path depth | 192 |
| HIP sample batch | 64; adjustable with `--gpu-batch-spp` |
| Warmups | One 32 × 32, 16-spp invocation per case |
| Scene | 6.5 mm round clear diamond, studio D65, full polarization, no analyzer |
| Camera | Yaw 25°, elevation 65°, field of view 30° |

All cases in a repeat receive identical scene settings and the same seed. The
next repeat increments the seed. Execution order rotates across repeats so
that one backend is not always measured first. Warmup renders are validated
and retained, but excluded from timing summaries. Each render is a fresh
process: the warmup does not make subsequent HIP processes reuse one live GPU
context.

The output directory defaults to
`renders/gpu-benchmark-<UTC timestamp>`. An explicit directory must be new or
empty; the script refuses to replace existing results. Each render has a
matching `.png`, `.pfm`, `.json` sidecar and `.log`. The log records its exact
argument list and executable output.

For a quicker initial run, reduce the workload explicitly:

```bash
python3 tools/benchmark_gpu.py --size 128 --spp 64 --repeats 3
```

Small workloads can be dominated by process startup and GPU setup. Compare
several representative workloads before drawing conclusions about everyday
rendering. Record the CPU worker count when comparing results from different
machines. Background GPU activity, thermal conditions and clock changes can
affect repeated timings.

## What the runner verifies

Before rendering, the runner invokes `devices --output` into a temporary JSON
file. It requires a compiled HIP backend, a successful runtime report, a real
listed device and an available CPU reference. A CPU-only executable, a failed
runtime query, an unavailable device index or an empty device list stops the
benchmark before its results directory is created.

For every successful subprocess, the runner reads the renderer's own sidecar.
It verifies the actual backend, precision, selected GPU identity, requested
dimensions, sample count, seed and scene settings. HIP measurements must
report `hip`; a CPU fallback or `portable-host` result is rejected. The sidecar
format and timing fields are implemented in [the command-line renderer](../src/main.cpp).

The remaining output checks are:

- The reported path count equals `width × height × spp`.
- Escaped, roulette-terminated, depth-terminated, absorbed-underflow and
  medium-error counts add up to that path count.
- The medium-error count is zero.
- The renderer time is finite and positive.
- The PNG exists and has the expected file signature.
- The PFM dimensions and byte count are correct, and all raw channel values are
  finite after applying its scale.
- Matched CPU and HIP renders have identical geometry, source-spectrum and
  observer metadata.

Depth-limit terminations are reported in the CSV and summary. They are not
silently treated as medium errors or removed from the image. A significant
count deserves further investigation even when accounting is consistent.

The default timeout is 3,600 seconds **per render**; change it with
`--timeout SECONDS` if needed. Render errors, timeouts, mismatched metadata and
invalid output stop the run with a nonzero exit status. A failed or timed-out
renderer also prints a bounded tail of its log immediately (at most 20 lines
from the final 8 KiB), alongside the full log path. Completed outputs and
complete logs remain available. The summary is marked `failed` or `interrupted`, and no
completed aggregate benchmark is produced. Invalid command-line arguments
return status 2; an interrupted run returns 130.

## The v0.3 RX 9070 report

The user's first measured seed-42 pair took 4.467766 s on CPU double and
6.235606 s on HIP double. HIP float then reported 16 medium-consistency errors
and saved no image, so the run was incomplete and supplies no valid float
timing or aggregate comparison. The smaller v0.3 native optical gate had passed
in both precisions. These are user-reported device results, preserved in
[v0.3-rx9070-user-results.txt](v0.3-rx9070-user-results.txt).

Version 0.3.1 corrects the reproduced float geometry defect and declares the
actual kernel launch bound. Rebuild, run the expanded `make gpu-check`, and
start a new benchmark directory to evaluate the change. Retain the earlier
partial run as evidence; do not merge its measurements with a new binary's run.
The 16 failed float paths do not account for the clean double render taking
longer than the CPU. Whether corrected float transport is faster remains an
empirical question for the RX 9070.

## Timing reports

`runs.csv` has one row for each validated render, including warmups distinguished
by its `phase` column. It records the actual backend, precision and device,
worker count, seed, statistics, linear-image measures and file names.
`summary.json` additionally records the device preflight, system information,
binary SHA-256, exact commands, comparison definitions and run status. A final
`status` of `complete` means all requested cases and comparisons completed.

Two timers are retained:

| Timer | Meaning |
| --- | --- |
| `render_seconds` | The renderer's `statistics.seconds` value |
| `subprocess_wall_seconds` | Elapsed wall time around the executable, including process startup and writing its output files |

The renderer's timer covers the work inside its render implementation, including
HIP preparation and execution that implementation times. It is not presented
as an isolated kernel time. The Python script's PFM validation and image
comparison happen after the subprocess timer stops. See the timer boundaries
in the [CPU renderer](../src/renderer.cpp) and [HIP renderer](../src/renderer_hip.hip.cpp).

For each case, the summary reports the median, minimum, maximum and range of
both timers. Measured speedup is the CPU-double median divided by the relevant
HIP median. A ratio above 1 means HIP took less time for that measured workload;
a ratio below 1 means it took more. The JSON also retains the distribution of
paired CPU/HIP ratios for matching seeds. It never inserts an expected or
theoretical speedup.

The reported minimum–maximum range describes the observations. It is not a
confidence interval, and three repeats are not a comprehensive characterization
of the hardware.

## Linear-image comparison metrics

Comparisons use the saved linear RGB PFM values before display tone mapping,
clipping or the sRGB transfer function. Both internally double-precision and
float-precision renders serialize PFM samples as **float32**; the comparison
therefore includes that output quantization. The PFM writer is in
[image.cpp](../src/image.cpp). No denoising or image enhancement is applied.

For a matched repeat, let \(c_i\) be a CPU-double channel value and \(g_i\) the
corresponding HIP channel value across all \(N=3WH\) channels. The summary
records:

\[
\operatorname{relativeRMS} =
\frac{\sqrt{\frac{1}{N}\sum_i (g_i-c_i)^2}}
     {\sqrt{\frac{1}{N}\sum_i c_i^2}},
\qquad
\operatorname{maxAbs} = \max_i |g_i-c_i|.
\]

For mean luminance, the runner uses the same linear RGB weights as the project's
existing comparison tools:

\[
Y = 0.2126729R + 0.7151522G + 0.0721750B,
\qquad
\Delta\bar Y = \bar Y_{\rm HIP}-\bar Y_{\rm CPU}.
\]

The JSON retains both mean values, their signed difference and the signed
difference divided by the absolute CPU mean when that denominator is nonzero.
Relative RMS uses the CPU image as its normalization reference. If a reference
normalization is zero and the difference is nonzero, the relative metric is
JSON `null` and the absolute difference remains available. Two entirely zero
images have zero difference.

These values are **descriptive differences between sampled images**, not a
proof that either backend is physically accurate. Floating-point changes can
alter a path's discrete branch decisions; identical seeds do not guarantee
identical trajectories after that happens. Monte Carlo variation, accumulated
rounding and path discontinuities can all contribute. No universal pass/fail
threshold is imposed on these differences. Evaluate the measures together with
the saved images, sample counts, termination counts and independent transport
tests. A small difference does not prove all scenes are correct; a large one
identifies a case worth investigating.

## What is established without GPU access

The command-line validation, PFM parser, comparison arithmetic and rejection of
unavailable GPU configurations can be checked on a CPU-only machine. Such
checks do not produce GPU performance results. Actual speedup and device-side
image comparisons require running this script successfully on the target GPU.
