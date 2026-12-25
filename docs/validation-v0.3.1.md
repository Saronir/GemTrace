# GemTrace v0.3.1 validation

**The exact v0.3 float failure was reproduced on the host and corrected. All
eight optimized host suites pass, and the final float/double HIP kernels and
expanded native test compile and link for `gfx1201`. Corrected execution and
performance on the RX 9070 still require a native run.**

The release environment has no GPU device. Host transport, compiler metadata
and user-reported hardware output are identified separately below. The earlier
release report remains intact in [validation-v0.3.md](validation-v0.3.md), along
with the v0.1/v0.2 reports and the original CPU gallery provenance.

## What happened on the actual RX 9070

The user reported Ubuntu 26.04.1, kernel 7.0.0-48-generic, and a verified discrete
AMD Radeon RX 9070 (`gfx1201`, PCI `0000:03:00.0`). The smaller v0.3 native gate
passed its furnace, absorbing slab, analyzer, Brewster and batch checks in both
precisions. The subsequent default benchmark produced:

| First measured repeat: 256 × 256, 256 wavelength paths/pixel, seed 42 | Render time | Process time | Outcome |
| --- | ---: | ---: | --- |
| CPU double | 4.467766 s | 4.521035 s | Completed, zero depth terminations |
| HIP double | 6.235606 s | 6.323183 s | Completed, zero depth terminations |
| HIP float | No valid saved timing | No completed result | 16 medium errors; no image saved |

The HIP-double render took about 39.6% longer than CPU double in this one pair.
This is an incomplete benchmark, not a three-repeat aggregate. It provides no
valid float timing or evidence that the float error caused the clean double
render's timing difference. The pasted hardware results are preserved as
[v0.3-rx9070-user-results.txt](v0.3-rx9070-user-results.txt).

## Reproduction and correction

The same scene and sample stream reproduced exactly 16 medium errors on the
host: all eight wavelengths in each of two primary camera packets. The rays
grazed the round cut's crown/girdle, with genuine entry and exit distances about
`1.06e-6 mm` and `1.08e-6 mm` apart. The old float distance calculation could
reverse their order and select an exit while the ray was still in air.

Triangle membership used canonical shared float vertices, but the ordinary
float plane distance used a separately rounded optical normal. That plane did
not exactly contain the same vertices. Rounding the nearest distance to float
also lost distinctions between closely separated candidates.

The correction calculates the accepted plane from those canonical vertices in
double, retains an unrounded double nearest distance, and rounds the float BVH
upper limit upward when needed. The final hit and ordinary ray/optical state
remain float. The CPU renderer and double intersection arithmetic are unchanged.
No path is discarded, no invalid path is counted as an escape, no triangle is
widened, and no global ray offset is increased to make the counters pass.

### Full seed-42 host workload

Every row below traces 16,777,216 wavelength paths through the same default
benchmark scene. The FMA build exercises a different host arithmetic contraction
pattern; it is not a GPU simulator or a native GPU measurement.

| Host implementation | Medium errors | Escaped | Roulette terminated | Depth / absorbed | Invalid or nonfinite film |
| --- | ---: | ---: | ---: | ---: | ---: |
| v0.3, ordinary build | 16 | 16,160,696 | 616,504 | 0 / 0 | 0 |
| v0.3.1, ordinary build | 0 | 16,160,714 | 616,502 | 0 / 0 | 0 |
| v0.3.1, FMA build | 0 | 16,160,702 | 616,514 | 0 / 0 | 0 |

All terminal counts sum to the requested path count, including errors in the
baseline. Different arithmetic can change path branches near geometric or
optical discontinuities; identical cross-compiler trajectories are not promised.
Exact rays, independent distances, commands, hashes and the additional baseline
FMA result are in
[v0.3.1-geometry-regression-results.txt](v0.3.1-geometry-regression-results.txt).

The other default benchmark seeds, 43 and 44, also pass ordinary host execution
at the full 16,777,216-path size. Each has zero medium errors, zero depth-cap
terminations, finite nonzero film and complete accounting. Together with seed
42, these checks cover all three default workloads, totaling 50,331,648 paths.
The separate FMA seed-42 run is additional coverage. Commands, source hashes and
the two remaining seed results are in
[v0.3.1-benchmark-seed-results.txt](v0.3.1-benchmark-seed-results.txt). None of
these host results is a GPU timing measurement.

### Regression coverage

The ordinary numerical suite now covers both failing rays, entry/exit distances
that round to the same float in either traversal order, exact caller `tmin` and
`tmax` limits, and a BVH slab-pruning rounding conflict. The portable transport
suite replays all 16 affected paths and checks finite film, zero errors and
complete accounting.

The actual-device test now includes the full default seed-42 float scene, in
addition to the existing optical fixtures. It requires all 16,777,216 paths,
nonzero gemstone interactions and TIR, finite film, zero medium errors, zero
depth-cap terminations, and complete terminal accounting. This is the fixture
missing from the smaller v0.3 native gate.

## Build and host validation

| Gate | v0.3.1 result |
| --- | --- |
| Default Make CPU executable, GCC 14.2 / C++20 | Builds and reports version 0.3.1 |
| Eight optimized host suites | All pass |
| Portable numerical core | 179,346 checks pass |
| Exact 16-path packet regression | Passes |
| Shared transport, all six modes, five cuts, three materials, batch and spectrum checks | Passes |
| FMA portable transport suite | Passes, including the exact packet regression |
| Real HIP float/double compilation and executable linking for `gfx1201` | Passes with the official ROCm 10.1 core compiler |
| Updated native test compilation/linking | Passes |
| Device discovery in the release environment | HIP compiled; no GPU available |
| Optional native gate without hardware | Explicit SKIP, exit 77 |
| Required native gate without hardware | Explicit failure, exit 1 |
| Explicit HIP render without hardware | Exit 1, no output image, no CPU fallback |

The complete optimized output is
[v0.3.1-cpu-test-results.txt](v0.3.1-cpu-test-results.txt). The portable core's
observed maximum independent distance difference in its tested scenes is
`2.83765e-6 mm` for float and `6.03961e-14 mm` for double. Across six image modes,
maximum CPU/portable-double linear-channel difference is below `1.8e-14`; float
relative RMS differences remain below `1.5e-5`. These are fixture observations,
not universal accuracy bounds or native-device measurements.

The actual HIP commands, compiler output, input hashes, code-object metadata and
no-device checks are in
[v0.3.1-hip-build-results.txt](v0.3.1-hip-build-results.txt). The code object
contains both precision kernels with a maximum workgroup size of 64 and wave32.
No replacement runtime or pretend GPU was used.

The build definitions are unchanged except for the CMake project version. The
previous CPU CMake 8/8 pass is retained as v0.3 evidence; that route was not
repeated for this patch. HIP CMake remains unvalidated in this environment
because its isolated core-only SDK lacks the official `hip-lang-config.cmake`.
The complete Ubuntu HIP developer SDK remains the documented user setup.

## Memory and undefined-behavior checks

The final portable core and transport suites also pass AddressSanitizer and
UndefinedBehaviorSanitizer with `-O1 -g -fno-omit-frame-pointer
-fsanitize=address,undefined`. Both compile and run with exit status zero and
no sanitizer diagnostics. Coverage includes the exact failing rays and all
16 affected transport paths, nearest-hit ordering, caller limits and BVH
pruning, as well as the existing optical and transport fixtures. The full
16.8-million-path run was evaluated separately without instrumentation.

LeakSanitizer was explicitly disabled. These are host checks linked to the HIP
stub; device memory and GPU execution were not instrumented. Commands, source
hashes and output are in
[v0.3.1-gpu-sanitizer-results.txt](v0.3.1-gpu-sanitizer-results.txt).

## Compiler launch-bound correction

The production kernel already launched 64 threads per block. Its declaration
now gives the compiler the same bound, using one constant for the declaration,
grid size and launch. The block size and arithmetic flags are unchanged.

A controlled compilation with only that annotation changed showed:

| Compiler resource, float kernel | Original declaration | Bound of 64 |
| --- | ---: | ---: |
| Fixed LDS per block | 61,440 B | 3,840 B |
| Private scratch per lane | 496 B | 272 B |
| Reported VGPR spills | 170 | 81 |
| Allocated VGPRs | 192 | 256 |
| Compiler-reported waves/SIMD | 8 | 5 |

The final geometry-corrected float kernel retains those LDS, scratch and VGPR
figures. These are resource allocations, not a native occupancy profile or a
speedup estimate. More registers can reduce spilling while limiting concurrent
waves. The controlled comparison and separate final float/double metadata are
in [v0.3.1-hip-resource-results.txt](v0.3.1-hip-resource-results.txt). AMD describes
the launch-bound contract and resource tradeoff in its
[HIP language reference](https://rocm.docs.amd.com/projects/HIP/en/docs-6.4.0/how-to/hip_cpp_language_extensions.html#launch-bounds).

## Benchmark error reporting

Renderer failures and timeouts now display the final diagnostic immediately,
using at most 20 lines from the last 8 KiB of the log. The complete log and
partial outputs remain intact. The scene, timing definitions, acceptance checks
and failed-run handling are unchanged. Sixteen focused subprocess/error-display
checks pass; their scope and results are in
[v0.3.1-benchmark-error-results.txt](v0.3.1-benchmark-error-results.txt). These
fixtures are not render or GPU validation.

## Run the corrected version on the target machine

After applying the v0.3.1 update in `~/projects/dev/GemTrace`, use the HIP SDK
configuration that already built v0.3:

```bash
make -j"$(nproc)" && make test &&
make hip GPU_ARCH=gfx1201 -j"$(nproc)" &&
make gpu-check &&
python3 tools/benchmark_gpu.py --device auto
```

The `&&` chain stops if a build or validation gate fails. The benchmark creates
a new result directory; keep the earlier incomplete run separate. The CPU is
the faster working choice in the reported v0.3 pair. A corrected float speed
comparison and any launch-bound benefit remain to be measured on the RX 9070.
