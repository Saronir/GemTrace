# GemTrace v0.3 release validation

**The CPU and portable transport checks pass, and the production HIP kernel
compiles and links for `gfx1201`. Actual GPU execution and performance have
not been validated in this environment, which has no GPU device nodes.**

This distinction applies to every result below. No host execution was labelled
as a GPU render, and no GPU speedup was estimated or inserted into a benchmark.
The included v0.1 and v0.2 gallery images retain their original CPU provenance.
Their detailed reports are preserved in [validation-v0.1.md](validation-v0.1.md)
and [validation-v0.2.md](validation-v0.2.md).

## Build and execution evidence

| Gate | Observed result |
| --- | --- |
| Default Make CPU build, GCC 14.2 / C++20 | All eight host suites pass |
| CPU CMake Release build, CMake 4.5.1 | Configure/build succeeds; CTest 8/8 pass |
| Actual HIP source compilation for `gfx1201` | Succeeds with the official ROCm 10.1 core compiler, AMD Clang 24 / HIP component 7.16.26385 |
| HIP executable and host-suite linking | Succeeds against the real AMD HIP runtime; all eight linked host suites pass |
| HIP device discovery | Reports HIP compiled, with no devices available |
| Optional actual-device test without hardware | Returns 77 and explicitly reports SKIP |
| Required-device gate without hardware | Returns 1 and explicitly reports failure |
| Explicit HIP render without hardware | Returns 1 for no available device; creates no image and does not fall back |
| HIP CMake configuration with the isolated core-only wheel | Blocked by the missing official `hip-lang-config.cmake`; not claimed as validated |

The compiler package was installed in an isolated development environment.
Its versioned `libamdhip64.so.7` needed the ordinary developer linker symlink
`libamdhip64.so`; the executable used an environment-local runtime search path.
No substitute runtime or device was supplied. The full Ubuntu developer package
in [gpu-setup.md](gpu-setup.md) is the documented user installation route.
The actual command log, including the CMake packaging limitation, is
[v0.3-hip-build-results.txt](v0.3-hip-build-results.txt).

## Reproduce host and hardware checks

```bash
make -j"$(nproc)"
make test

# After installing the matching HIP developer SDK:
make hip HIPCC="$ROCM_PATH/bin/hipcc" GPU_ARCH=gfx1201 -j"$(nproc)"
make test-hip HIPCC="$ROCM_PATH/bin/hipcc" GPU_ARCH=gfx1201
make gpu-check HIPCC="$ROCM_PATH/bin/hipcc" GPU_ARCH=gfx1201
```

`make test-hip` runs host tests linked with HIP. The separate `make gpu-check`
must execute real kernels in both precisions and fails if no device is present.
CMake's optional GPU runtime test uses skip code 77; a skipped runtime test is
not evidence that hardware transport passed.

## Host suite results

The optimized Make output is in
[v0.3-cpu-test-results.txt](v0.3-cpu-test-results.txt). Checks throw on failure
and remain active in release builds.

| Suite | Coverage and result |
| --- | --- |
| Physics | 8,226 checks; scalar Fresnel/Snell, material models, absorption and spectral helpers |
| Geometry | 5,302 checks; five closed convex cuts, OBJ round trips and independent BVH queries |
| Polarization | 189,138 checks; arbitrary-Stokes energy, Jones-field comparisons, TIR phase, reciprocity and frame covariance |
| Colorimetry | 116 checks; official CIE sources/observer, normalization, exact integrals and narrow source knots |
| CPU renderer | Analytic slab, uniform field, scale covariance, deterministic threading, analyzers, Brewster reflection and TIR ellipticity pass |
| Portable GPU numerical core | 179,321 host checks, covering float/double optics, RNG, geometry and the new boundary regressions |
| Shared GPU transport on host | Six modes, all 15 cut/material combinations, stronger uniform-field fixture, batch/partial-packet accounting, custom spectra and scalar/Stokes checks pass |
| Backend dispatch | Precision/device/batch validation, CPU reference consistency and honest unavailable-HIP behavior pass |

Check counts include repeated angular, spectral and randomized cases; they are
not counts of independent experimental measurements.

The portable optical core's largest CPU reflection-matrix difference was
`4.996e-16` in the default double host build and `1.70849e-6` for float. Maximum
Stokes energy residuals were `8.88178e-16` and `2.38419e-7`, respectively. The
independent geometry comparison observed maximum distance differences of
`6.03961e-14 mm` for double and `5.43361e-5 mm` for float in its tested scenes.
These are observed fixture results, not universal accuracy bounds.

Across beauty, normals, path length, leakage, DoLP and circular-polarization
magnitude, shared double transport agrees with the CPU reference to a maximum
absolute linear-channel difference below `1.8e-14`. Float relative RMS
image differences in those six fixtures remain below `1.5e-5`. Float branch
choices and trajectories can differ from double near discontinuities, so these
numbers must not be applied as guaranteed tolerances to other images.

## Boundary failures found and corrected

The larger checks exposed real numerical defects rather than merely requiring
looser thresholds:

- A thin radiant triangle amplified float determinant-based distance error.
  The accepted hit now uses a face-plane distance; the exact prior hit and
  following interior reflection are regression cases.
- An outward barycentric allowance could accept a cube face just beyond the
  silhouette or after exit. Float triangles now retain canonical shared
  endpoints and use consistent sheared edge signs, with double reevaluation
  when rounding makes a sign uncertain. The sign test does not expand a facet.
- A shallow valid entry could be removed by an angular parallel cutoff while
  a later exit remained. The float policy now refines the canonical plane in
  double; it only treats a resolved zero denominator as parallel.
- A tangent outgoing direction could round its normal dot product to zero and
  select an offset into the wrong medium. Spawn offsets now use the known
  post-interface medium state. The exact tangent case is checked in both types.

No failing path was discarded to make medium-error counts pass. The ordinary
float offset scale was not enlarged to hide the failures. The larger furnace
is now a regular portable transport regression. Full numerical conventions,
geometry policies and limits are in [gpu-numerics.md](gpu-numerics.md).

## Host evaluation of the actual-device test fixtures

The actual-device test additionally checks nonzero primary/surface interactions,
TIR, sample counts, dimensions, finite radiance, medium consistency and full
terminal accounting. These checks prevent an all-background image or ignored
analyzer from passing an otherwise weak energy test.

Its fixture definitions were evaluated through explicitly labelled portable
**host** transport to verify the tests before hardware access:

| Fixture | Double host result | Float host result |
| --- | ---: | ---: |
| Diamond cube, uniform field, 16 × 16, 2,048 paths/pixel | Mean Y `0.999672` | Mean Y `0.999672` |
| Primary hits in that field | 208,496 | 208,496 |
| Surface hits / TIR events | 586,303 / 99,953 | 586,303 / 99,953 |
| Index-matched absorbing 2 mm slab | Transmission `0.449304` | Transmission `0.449305` |
| Orthogonal analyzer relative sum error | `1.754e-15` | `5.179e-15` |
| Strongly absorbing plate near Brewster incidence | DoLP `0.999604` | DoLP `0.999604` |
| Batch sizes 8 versus 64, with a partial packet | Pixels and trajectory counters identical | Pixels and trajectory counters identical |

The slab's normal-incidence reference is `exp(-0.8) = 0.449329`; slightly oblique
rays explain the lower measured value. The furnace's expected Y is 1, with
unchanged tolerance 0.006. Both precisions had zero medium errors and the
furnace had zero depth-cap terminations. These are **not device results**.
See [v0.3-runtime-fixture-host-results.txt](v0.3-runtime-fixture-host-results.txt).

## CPU compatibility

Four CLI scenes were compared against the retained v0.2 executable: round clear
diamond, emerald sapphire under office light, yellow radiant diamond with a
45° analyzer, and a round DoLP image. Each used 32 × 32 pixels, 65 wavelength
paths per pixel and the same seed and two workers.

All four PNGs and PFMs were byte-identical, and every non-timing path statistic
matched. Making camera jitter order explicit preserves the established GCC
sample sequence. This is a same-host CPU regression result, not a claim of
cross-compiler or CPU/GPU bitwise identity. The record is in
[v0.3-cpu-regression-results.txt](v0.3-cpu-regression-results.txt).

## Memory and undefined-behavior checks

The two new portable GPU suites passed AddressSanitizer and UndefinedBehaviorSanitizer
with `-O1 -g -fno-omit-frame-pointer -fsanitize=address,undefined`. Their scope
includes the final shared-edge, shallow-angle and tangent-spawn code and the
larger transport regression. No diagnostics were reported.

LeakSanitizer was excluded because of the release host's ptrace restriction;
`ASAN_OPTIONS=detect_leaks=0:halt_on_error=1` and
`UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1` kept memory-access and undefined
behavior checks active. This is neither a device-code sanitizer run nor a
completed memory-leak audit. The record is
[v0.3-gpu-sanitizer-results.txt](v0.3-gpu-sanitizer-results.txt). The earlier five
CPU-suite sanitizer results remain separately documented with v0.2.

## Viewer and setup tools

Viewer verification passed 58 Python validation checks, 60 live HTTP checks,
31 checks of the actual JavaScript in a minimal DOM model, and validation of
four request bodies generated by that JavaScript. Four real HTTP-to-C++ CPU
renders each traced 32,768 paths with zero medium errors. Both the CPU-only and
HIP-linked executables reported the correct actual backend/fallback reason;
explicit HIP and pinned-device failures remained errors. PNG/JSON downloads
matched their actual render files.

The checks found and fixed a disabled-control problem: an invalid saved CPU
worker count no longer breaks a HIP request while its worker input is disabled.
The UI preserves that saved value when the user returns to CPU mode. A graphical
browser engine was unavailable, so native layout, accessibility and touch
behavior were not validated. Synthetic GPU inventory was used only to exercise
UI controls. [v0.3-viewer-test-results.txt](v0.3-viewer-test-results.txt) records
these distinctions.

The doctor correctly reported missing device access and found the actual
isolated SDK without installing packages or changing permissions. Benchmark
tool checks covered argument validation, PFM endianness/scale, nonfinite data,
comparison arithmetic, an actual small CPU render, and rejection of the real
CPU-only executable before creating benchmark results. No GPU timing was
produced. See [v0.3-tools-test-results.txt](v0.3-tools-test-results.txt).

The existing staged source installer still defaults to
`~/projects/dev/GemTrace` and preserves an existing destination as a dated
sibling backup. The GPU SDK/driver is a separate user-system installation;
this release was not installed on the user's personal computer from here.

## Remaining practical limits

Actual HIP execution, hardware image agreement and speedup require the target
GPU. Run the device gate, then [benchmark_gpu.py](../tools/benchmark_gpu.py).
The benchmark records measured CPU-double, HIP-double and HIP-float timings,
linear image comparisons and exact backend/device provenance. Its complete
measurement sequence was not executed in the GPU-less release environment.
The first backend uses HIP compute traversal, not hardware RT units.

Linux GCC/Make, CPU CMake, and actual AMD HIP compilation/linking were checked.
A complete-SDK HIP CMake configuration, Windows, macOS and graphical browser
layout were not checked. Float boundary refinement is an engineering numerical
policy, not a proof for all ill-conditioned geometry. GPU kernels, drivers and
math libraries can expose behavior that host tests cannot establish.

The physical scene remains one polished homogeneous convex solid in air.
Sapphire/ruby use an isotropic ordinary index; coloured absorption presets and
spinel dispersion remain illustrative/approximate as previously documented.
Crystal birefringence, pleochroism, roughness, inclusions, fluorescence, metal
settings and receiving-surface caustics remain outside this release. Finite
sampling and maximum-depth termination still limit rendered results.
