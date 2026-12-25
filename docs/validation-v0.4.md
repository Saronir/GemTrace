# GemTrace v0.4.0 validation

**All nine optimized host suites and the nine CMake CPU tests pass. The new
lighting model passes focused regression and sanitizer checks. Both real HIP
precision kernels and the expanded native gate compile and link for gfx1201.
This release environment has no GPU, so v0.4.0 native execution remains to be
checked on the user's RX 9070.**

The user's later v0.3.1 native results are recorded separately below. They
confirm the previous geometry correction on that card, but do not validate
the rebuilt v0.4.0 kernels. Historical reports remain intact in
[validation-v0.3.1.md](validation-v0.3.1.md),
[validation-v0.3.md](validation-v0.3.md), and earlier versioned reports.

## Scope of the change

The update adds shared CPU/HIP directional lighting, three presets, four
controls, CLI metadata and viewer controls. It does not change material spectra,
optical path equations, polarization, the geometry correction, RNG streams,
film precision or the 64-thread HIP launch contract. The old geometry and
optical gates remain active.

New environment parameters are built on the host and copied as flat,
standard-layout, trivially copyable float/double data. Source shape, inward
feathering, fill, rotation and the tent opening are documented in
[lighting.md](lighting.md).

## Executed build and interface checks

| Gate | Result and scope |
| --- | --- |
| GCC 14.2 Make CPU build | Pass; version 0.4.0 |
| Nine optimized Make host suites | Pass |
| CMake 4.5.1 Release CPU build and CTest | Pass, 9/9 |
| Shared lighting under ASan/UBSan | Pass; host HIP stub, leak checking disabled |
| Python viewer/API/command/actual CLI integration | Pass, 17 tests |
| Python and viewer JavaScript syntax | Pass |
| Actual browser layout and displayed-image interaction | Not executed; browser executable unavailable |
| Official HIP float/double compilation and linking for gfx1201 | Pass |
| Expanded native GPU test compilation/linking | Pass |
| Optional native gate without a GPU | Explicit SKIP, exit 77 |
| Required native gate without a GPU | Explicit failure, exit 1 |
| Explicit HIP render with new controls but no GPU | Exit 1, no image or CPU fallback |

Records: [Make host tests](v0.4-cpu-test-results.txt),
[CMake CPU build/tests](v0.4-cmake-test-results.txt),
[viewer integration](v0.4-viewer-results.txt),
[browser limitation](v0.4-browser-results.txt), and
[actual HIP build](v0.4-hip-build-results.txt).

An initial CMake test used an executable built before the new image fixture's
tolerances were finalized. The final build refreshed it from frozen sources
and all nine tests passed; the log records the cause and final gate.
HIP CMake remains unvalidated because the isolated core-only SDK lacks the
official hip-lang development configuration. No replacement CMake configuration
or runtime was fabricated. Visual Studio and macOS were not run here.

## Exact legacy lighting regressions

The direct lighting suite compares 200,000 directional values against an
independent copy of the old formula across all five legacy rigs and both
backgrounds. Every default value matches at the bit level. Original automatic
spectrum mappings and the exact unit uniform field also pass.

Separate end-to-end CPU comparisons used the preserved v0.3.1 executable:

- Every legacy rig (`studio`, `daylight`, `warm`, `office`, `uniform`) with both
  backgrounds, 40×40 pixels, 65 spp, seed 43, yaw/elevation 25°/25°, depth 192.
- A larger studio/light case at 128×128 pixels, 128 spp and seed 42.

PNG bytes, PFM bytes and all non-timing statistics match exactly. These are
tested configurations, not cross-compiler guarantees. Executable and output
hashes are in [v0.4-legacy-regression-results.txt](v0.4-legacy-regression-results.txt).

## New lighting checks

The dedicated suite covers rectangular/circular support, edge continuity,
corner shape, monotonic feathering, rotation covariance, source-size support,
ambient-only fill and distinct rigs. It verifies the tent opening's angular
radii, camera following and independence from source controls. It also tests
nonnegative finite output at control extremes, float/double conversion, valid
endpoints and rejection of nonfinite/out-of-range inputs.

Direct float/double directional comparisons satisfy the fixture bound
`1e-4 × max(1, peak radiance)`. Full image differences also include geometric
and optical path sensitivity. In the 12×12, 256-spp round-diamond host fixture:

| Rig | CPU / portable double maximum channel error | Float relative RMS | Float maximum channel error / CPU image peak |
| --- | ---: | ---: | ---: |
| Soft window | 1.36557e-14 | 0.00118590 | 0.00829073 |
| Light tent | 1.17684e-14 | 0.00278825 | 0.03232530 |
| Two Stripboxes | 7.84928e-14 | 0.00149390 | 0.00554131 |
| Adjusted Soft window | 3.33067e-14 | 0.000326256 | 0.00261545 |

Adjusted settings: rotation 37°, size 1.35, fill 0.4, softness 0.2. Each case
has 36,864 paths and substantial gemstone hits/TIR. All have zero medium errors,
zero depth terminations and complete terminal accounting. Lighting changes
leave all trajectory counters identical within a backend/precision. RMS covers
the whole frame; these small-fixture observations are not universal error bounds.

### Float outlier investigation

The tent's largest difference comes from a long path in pixel 44, packet 12,
wavelength lane 5. Double follows 53 hits / 52 TIR events before roulette
termination; float follows 40 hits / 38 TIR events before escape. That complete
eight-lane packet was replayed using original v0.3.1 source from the immutable
ZIP and current source under the same legacy lighting. **The reports are
byte-identical**, including radiances, lengths, counts, exit directions and
termination reasons. The optical trace source is unchanged. This precision
sensitivity predates the update.

Only new image tests use new tolerances. Portable-host gates require double
maximum error below 1e-9, float relative RMS below 0.005 and float maximum error
/ CPU peak below 0.05. New native comparisons allow double RMS/normalized
maximum below 1e-8/1e-7 and float below 0.01/0.075. Ordinary and FMA host runs
informed these limits; actual GPU values remain unknown. Existing optical,
geometry and image gates were not relaxed.

Full logs, hashes, probe source and both packet reports are in
[v0.4-lighting-results.txt](v0.4-lighting-results.txt). Independent FMA results
and native-gate rationale are in the HIP build record.

## Sanitizer scope

Final `test_lighting` was built with `-O1 -g -fno-omit-frame-pointer
-fsanitize=address,undefined` and the host HIP stub. Compile/run exited 0
without diagnostics. Settings: `ASAN_OPTIONS=detect_leaks=0:halt_on_error=1`
and `UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1`.

This instruments the new evaluator/configuration checks on the host. It is not
leak checking or GPU-memory instrumentation. The broader v0.3.1 geometry and
transport sanitizer evidence remains in its historical report. New commands
and hashes: [v0.4-lighting-sanitizer-results.txt](v0.4-lighting-sanitizer-results.txt).

## Actual HIP compilation and native coverage

The official isolated ROCm 10.1 core compiler (HIP 7.16.26385, AMD Clang 24)
compiled and linked the renderer and native test. The extracted gfx1201 code
object contains both kernels, wave32, maximum workgroup size 64 and no dynamic
stack. Compiler resource allocations:

| Resource | Double | Float |
| --- | ---: | ---: |
| VGPRs | 256 | 256 |
| Private scratch bytes/lane | 576 | 272 |
| Fixed LDS bytes/block | 0 | 3,840 |
| Kernel argument bytes | 1,120 | 784 |
| Compiler-reported waves/SIMD | 5 | 5 |

These are compiler values, not measured occupancy or a speedup claim. The
native test retains furnace, slab, analyzers, Brewster, batching and the exact
16,777,216-path seed-42 float regression. It adds all new rigs and adjusted
controls in both precisions, with CPU comparisons, finite output, gemstone
coverage, distinct images and complete accounting.

## User-confirmed v0.3.1 RX 9070 results

The user supplied a successful `make gpu-check` report on the RX 9070
(`gfx1201`, PCI 0000:03:00.0), including all double/float optical gates and the
16,777,216-path float scene with zero medium errors. Their completed three-seed
benchmark at 256×256, 256 spp reported:

| Backend | Median render time | CPU / backend ratio |
| --- | ---: | ---: |
| CPU double | 4.114139 s | 1.000× |
| HIP double | 6.171702 s | 0.667× |
| HIP float | 2.240045 s | 1.837× |

All measured runs reported zero depth terminations. The summary.json/runs.csv
contents were not supplied, so no linear-image error metrics are inferred.
Evidence is preserved in [v0.3.1-rx9070-user-results.txt](v0.3.1-rx9070-user-results.txt).
This supports float for that tested workload; it does not establish v0.4.0
performance or universal float/double accuracy.

## Run the new native gate

After updating in `~/projects/dev/GemTrace`, retain the working HIP SDK setup:

```bash
make -j"$(nproc)" && make test &&
make hip GPU_ARCH=gfx1201 -j"$(nproc)" &&
make gpu-check GPU_ARCH=gfx1201 &&
python3 tools/viewer.py --binary build-hip/gemtrace
```

The chain stops on build or gate failure. Stop an existing viewer with Ctrl+C
first and refresh after starting the new process. A fresh benchmark is optional
for current performance; the lighting script can render comparisons on the GPU.

## Released lighting comparisons

Eight actual CPU-double renders use 256×256 pixels and 1024 wavelength paths
per pixel, with D65, Light surround, exposure 0, yaw/elevation 25°/25°, seed 42
and depth 192. Dispersion, absorption and polarization are unchanged across rigs.
All images were inspected directly; PNG pixels were not edited.

| Material | Rig | Paths | Medium errors | Depth-cap terminations |
| --- | --- | ---: | ---: | ---: |
| diamond | studio | 67,108,864 | 0 | 1 |
| diamond | soft-window | 67,108,864 | 0 | 1 |
| diamond | light-tent | 67,108,864 | 0 | 1 |
| diamond | stripboxes | 67,108,864 | 0 | 1 |
| ruby | studio | 67,108,864 | 0 | 0 |
| ruby | soft-window | 67,108,864 | 0 | 0 |
| ruby | light-tent | 67,108,864 | 0 | 0 |
| ruby | stripboxes | 67,108,864 | 0 | 0 |

All terminal counts sum exactly, linear films are finite, and every path counter
is identical across rigs within a material. Each diamond render has one depth
termination out of 67,108,864 paths. This is disclosed truncation, not a bound
on its possible radiance bias; the ruby renders have none. The raw sidecars
retain the counts. Concurrent validation work makes the timings unsuitable as
a performance comparison.

The separate examples ZIP contains PNG/PFM/JSON/logs and a self-contained HTML
gallery, reproduced by `tools/render_lighting_examples.py`. Image hashes and
verification results are in [v0.4-render-results.txt](v0.4-render-results.txt).
The original v0.1/v0.2 source galleries retain their old bytes and provenance.
