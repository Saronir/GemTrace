# Does hardware ray traversal speed up a rocking diamond?

This branch compares two GPU kernels in the same executable on a Radeon RX 9070
(`gfx1201`). The first uses GemTrace's software bounding volume hierarchy (BVH).
The second uses [AMD HIP RT](https://gpuopen.com/hiprt/) for the nearest triangle
at every bounce. Spectral sampling, material lookup, Fresnel and polarization
math, random seeds, camera motion, shutter integration and PNG output are shared.

**Status** · Experimental timing only. The experiment leaves the viewer, ordinary
HIP builds and [MP4 renderer](films.md) on their existing traversal paths. Keep
the research pipeline on its established backend until optical validation.

## Build and run on Linux

Use a working ROCm development environment with `hipcc`, matching HIPRTC runtime
compiler and driver (ROCm 7+ for this build), Git, CMake 3.21+, GNU Make, a C++20
compiler, Python 3.10+ and FFmpeg with `palettegen` and `paletteuse`. See
[GPU setup](gpu-setup.md) for device access and paths. The Python runner uses
the standard library. Run these commands in the repository on `perf/hiprt-film`.

```bash
bash tools/build_hiprt.sh &&
python3 tools/benchmark_hiprt.py run --profile quick
```

The helper builds the [pinned HIP RT 3.2 source](https://github.com/GPUOpen-LibrariesAndSDKs/HIPRT/tree/0629d08568fff39f9a36bf9ee800fc7bac5bb096)
in `build-hiprt/deps/HIPRT`, bakes the builder sources and links a separate
`build-hiprt/gemtrace`. Leave the SDK in that location. The script needs network
access for the first checkout and installs nothing globally. Set `JOBS` to
override the default four build workers. `HIPRT_ROOT` can point at an existing
clean checkout of that commit. The traversal kernel uses internal device headers
and a geometry header check specific to the pinned SDK.

If the compiler lives outside the default paths, set `ROCM_PATH` to the active
SDK root. Keep `HIP_PATH` on the same version. For a non-system installation,
add its `lib` directory to `LD_LIBRARY_PATH` in the shell running the benchmark.
Use `build-hiprt/gemtrace devices` to inspect device indices. The runner selects
the single `gfx1201` device automatically, even on a machine with integrated
graphics. Use `--device ID` if several match. It stops if the device, benchmark
binary or RT IP 3.1 geometry is unavailable. There is no CPU fallback.

The quick run writes both loops. To run the full comparison with the GPU otherwise
idle, use a fresh output directory and leave the desktop awake.

```bash
xdg-open results/hiprt-quick/n2-studio-hiprt.gif
python3 tools/benchmark_hiprt.py plan --profile work
python3 tools/benchmark_hiprt.py run --profile work
python3 tools/benchmark_hiprt.py report --profile work
```

For a detached run, use the following in place of the foreground `run` command.

```bash
mkdir -p results
nohup python3 -u tools/benchmark_hiprt.py run --profile work \
    >results/hiprt-work.log 2>&1 </dev/null &
echo "Worker PID $!"
tail -f results/hiprt-work.log
```

Ctrl+C stops `tail`. The detached worker continues. A completed run prints
`Timing package`. Send `results/hiprt-work/timings.zip` for analysis. It contains
the manifest, exact camera schedule, per-frame and per-trial CSVs and summary.
The GIFs and compiler cache stay local. The last loop from each method and
scene remains in the output directory. The runner removes its temporary PNGs
after encoding each trial. It refuses to reuse an existing directory. For a
repeat or an interrupted job, pass a new `--out results/hiprt-work-2` to `run`
and `report`. There is no automatic resume.

## Workloads

| Profile | Cuts and lighting | Side | Total spp | Shutter samples | Loop | Unique exposures | Pairs per scene |
| --- | --- | ---: | ---: | ---: | --- | ---: | ---: |
| `quick` | N2, studio | 128 | 32 | 2 | 2 s at 25 fps | 26 | 2 |
| `work` | N2 and Steep, studio and stripboxes | 256 | 128 | 4 | 4 s at 25 fps | 51 | 4 |
| `film` | Steep, studio | 512 | 256 | 8 | 8 s at 50 fps | 201 | 4 |

Each pair renders an entire clip once per method. The `work` profile traces
13,690,208,256 scheduled spectral paths across 32 trials, plus warmups and any
numerical recovery. The `film` profile is a much larger single-scene stress test.
Use `plan` to count work before launching, for example

```bash
python3 tools/benchmark_hiprt.py plan --profile film --cut n2 --spp 512
```

The benchmark uses the frozen 6.5 mm old European cuts in `tools/film.py`,
D65, 25° yaw, a 14.75 mm orbit and a cosine rock from 0.25° to 7.75° tilt.
Samples per pixel (spp) cover the entire exposure. Every time sample gets
a whole number of eight-wavelength packets. The symmetric return reuses the
exposures in reverse without duplicating the two turning points. GIF delays
are exactly four or two centiseconds. Playback fps describes the file. Measure
render throughput from unique exposures and timed paths only.

## How to read the timing table

Both routes use one process and resident GPU buffers per clip. Each HIP RT
trial builds one triangle acceleration structure. The first build may compile
kernels. Both methods warm up on the midpoint exposure before tracing the
sweep. Each uses float transport with the same software HIP double replay
for pixels that hit a medium-consistency error. Look at `float_errors`,
`replayed_pixels` and `replay_ms` if a kernel improvement disappears.

| Column | What the clock covers |
| --- | --- |
| Device | HIP events around primary transport kernels only |
| Trace | Timed exposures including device work, readback, recovery and linear accumulation |
| With GIF | Trace plus PNG writes, palette generation and GIF assembly |
| All-in | Wall time for the renderer process and GIF assembly, including startup, scene setup and warmups |

Each displayed value is the median of **software HIP time divided by HIP RT time**
for paired clips. More than 1 means HIP RT is faster. Scene order rotates and
the first method alternates for each scene. Compare the pair ratios in
`summary.json` as well as their median. Frames share random samples and are
correlated. The statistical unit here is the paired clip. The baseline shares
the same scene reuse, so these ratios isolate the change in traversal within
the batch renderer. They do not estimate speedup over the original MP4 workflow.

The provisional screen requires at least four balanced pairs per scene, a median
Trace speedup of **1.25×** (20% less time), a median With GIF speedup above 1,
Trace wins in at least 75% of pairs and a Trace median above 1 in each run
order. Adjust the target with `--minimum` at launch. Two pairs are preliminary.
All-in helps judge shorter jobs where setup costs can dominate. A passing
scene is a candidate for later validation. No score triggers validation or
changes a rendering default.

## Build evidence and next decision

The Make and CMake variants cross-compiled with ROCm 7.1. The generated
`gfx1201` binary had four `image_bvh8_intersect_ray` instruction sites in the
float HIP RT kernel and zero in the software kernel. Compiler metadata reported
816 bytes of private segment per work-item for HIP RT versus 352 for software.
These are static observations. The GPU may spend substantial time in shading,
memory traffic or recovery. No RX 9070 was available on the build host. The
compiler also warned that `hipCtxGetCurrent`, used to supply the active HIP
context to the pinned SDK, is deprecated.

The CPU GIF smoke run exercised the encoder at 25 fps. The benchmark plumbing
checks use fixture timers (`python3 -S tests/test_hiprt_benchmark.py`).
No GPU timing result or optical agreement follows from those checks.

If several scenes clear the screen, reproduce the result in a second idle
session before spending time on optical validation. Use linear image data,
critical-angle paths and facet-edge/medium diagnostics in that later study.
The GIF palette cannot establish optical agreement. If the improvement is
small, first inspect the Device-to-Trace gap, replay costs and per-trial setup.

For a separate CMake build after the helper has built HIP RT, set `ROCM_PATH`
to the chosen SDK and run

```bash
cmake -S . -B build-hiprt-cmake -DCMAKE_BUILD_TYPE=Release \
    -DGEMTRACE_ENABLE_HIPRT_BENCH=ON -DGEMTRACE_BUILD_TESTS=OFF \
    -DCMAKE_PREFIX_PATH="$ROCM_PATH" -DCMAKE_HIP_ARCHITECTURES=gfx1201
cmake --build build-hiprt-cmake --parallel 4
python3 tools/benchmark_hiprt.py run --profile quick \
    --binary build-hiprt-cmake/gemtrace --out results/hiprt-cmake-quick
```
