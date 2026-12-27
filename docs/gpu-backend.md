# Optional HIP spectral transport

GemTrace v0.3 introduced an AMD HIP compute backend while retaining the original CPU
double reference. The implemented transport covers the same single, convex,
homogeneous, polished gemstone in air. It includes visible dispersion, absorption,
full Stokes/Mueller polarization, source/camera linear filters and all existing
diagnostic modes. The v0.5 experimental uniaxial renderer is CPU-only.

The kernel targets Navi 48 (`gfx1201`) and is built with the official HIP SDK.
**The release environment has no GPU.** The user's RX 9070 has now passed all
v0.3.1 native optical fixtures and its full 16,777,216-path float scene with zero
medium errors. The completed three-seed v0.3.1 benchmark reported median CPU
double 4.114139 s, HIP double 6.171702 s and HIP float 2.240045 s. These are
user-reported results for that version and scene. Version 0.5.0 adds dark-field
lighting, source filters and new cut/material fixtures; their actual GPU execution and performance
remain to be checked on the target computer. See [validation.md](validation.md)
for host checks, compilation and hardware results.

## Selecting a backend

```bash
./build-hip/gemtrace devices
./build-hip/gemtrace render --backend hip --device auto --precision float \
  --cut radiant --material yellow-diamond --spp 512 --linear \
  --output renders/local/radiant-hip.png
```

| Option | Behavior |
| --- | --- |
| `--backend cpu` | Original CPU double renderer; default for the CLI. |
| `--backend hip` | Requires the real HIP backend and an accessible GPU; errors if unavailable. |
| `--backend auto` | Uses an available GPU; otherwise uses the CPU and records the discovery reason. |
| `--device auto` | Prefers a discrete GPU, then `gfx1201`, then larger reported memory. |
| `--device N` | Chooses the actual device index reported by `devices`. |
| `--precision auto` | Double on CPU. HIP starts in float and replays pixels with medium errors in double on the same GPU. |
| `--precision double` | Double geometry, ray and optical arithmetic. |
| `--precision float` | Float geometry, ray and optical arithmetic; CPU rejects this request. |
| `--gpu-batch-spp 64` | At most 64 wavelength paths per pixel per launch; valid multiples of 8 from 8 to 4096. |

A user-requested float precision is not changed to double during automatic
fallback: it fails if only the CPU is available. Likewise, a specific GPU
index cannot be satisfied by a CPU fallback. A failing allocation or launched
kernel is always an error, including in automatic mode.

With `--birefringence uniaxial`, `auto` intentionally selects CPU double and
records the reason. An explicit HIP backend, float precision or a specific
GPU device is rejected rather than ignored. A supported paired-index material,
polarization on and beauty mode are required. This exception is visible in the
viewer, console and JSON metadata.

The viewer defaults to automatic selection. Its controls and completed-render
caption expose the actual device and precision. The CLI prints them and saves
them in each JSON sidecar's `compute` object. CPU worker counts are meaningful
only on the CPU; HIP reports zero CPU render workers rather than presenting a
GPU thread count as CPU parallelism.

## What executes on the GPU

The CPU validates the mesh and material, constructs the scene tables, and
flattens the BVH into contiguous buffers. GPU allocations hold the geometry,
optical tables, source spectrum and per-pixel accumulation state. These buffers
upload once for a render.

Lighting is constructed once on the host by `src/lighting.cpp`, then converted
to flat float/double data. `include/gemtrace/lighting.hpp` supplies the common
directional evaluator for the CPU reference and HIP transport. Soft window,
Light tent, Stripboxes, Dark field and their controls therefore use the same model in both
backends. No strings, allocation or host-only math enter that evaluator.
See [lighting.md](lighting.md) for its conventions and limits.

The source polarizer is also a flat device-safe object. Its full incident
Stokes vector is evaluated at the environment and at deterministic first
reflection. With it disabled, the old unpolarized-column path is retained.
Details and physical filter conventions are in
[darkfield-polarizers.md](darkfield-polarizers.md).

One GPU thread owns one pixel for a batch. It follows spectral paths and
accumulates their Stokes radiance without shared image atomics. Each following
batch resumes the same pixel's ordered sample stream. Progress is reported
between launches. After the final batch, one film download supplies the CPU
output conversion and PNG/PFM/JSON writers. The normal Python viewer continues
to invoke the C++ program; Python does not perform the transport.

### Diagnosing a geometry/medium consistency failure

The progress bar tracks batches. GemTrace checks medium consistency after
downloading the film. A failure reported at 100% can come from any batch.
The failed pixel and sample coordinates in the error message start at zero.

Use **Compute → Precision → Automatic** for the recovery path. If the float
pass reports a medium error, the renderer uploads the original mesh in double
precision and retraces only the affected pixels. Each pixel starts again at
sample zero with the same seed, image coordinates, packet order, camera,
illumination and optical settings. The compact replay runs on the same HIP
device. The renderer replaces whole pixel accumulators only after every
replacement is finite and accounts for every requested path. If that check
fails, the job fails. Kernel errors, allocation failures and invalid spectral
samples are ineligible for recovery.

The viewer and CLI report successful replays in the compute message. When a
replay occurs, the JSON statistics include `replayed_pixels` and
`float_medium_errors`. The final path totals count each requested sample once.
Measurement and search metrics sum the two replay counters over spectral passes.
Use explicit **Float** or **Double** to diagnose a single precision without
automatic replay. Keep the full error line, preset, camera angles, resolution
and sample count for a reproducible report.

### Mesh traversal

The BVH stores a subtree escape index in each node, enabling traversal without
a per-ray stack or a fixed stack-depth cap. Intersection work currently runs as
ordinary HIP compute instructions. **HIPRT and the card's hardware ray-tracing
units are not used in v0.5.0.** Those are possible later optimizations once real
profiling shows where time is spent.

## Precision and physical model

The float mode changes numerical precision, not the selected physical model.
It still evaluates dielectric s/p amplitudes, frame rotations, total-internal-
reflection phase, backward radiance factors, absorption and Russian roulette.
No denoising, RGB substitute, reduced-bounce approximation or discarded-error
path is used to make the float comparison look better.

Film and Stokes sums remain double in both modes. The wavelength sample stream
and original custom material/source abscissae also remain double, so switching
to float does not collapse adjacent or sub-nanometre CSV knots. The path's
sampled optical coefficients and geometry use the selected type. Both modes
write float32 PFM files; file comparisons include that output quantization.

Float geometry needs representable tolerances and offsets. The scene builder
checks conversions and rejects coordinates/extents it cannot resolve, suggesting
recentering the mesh or double precision. Float triangles retain canonical
shared endpoints and use consistent ray-axis shear edge signs with higher
precision at uncertain boundaries. This avoids widening silhouette edges to
cover rounding, which had admitted rays outside a closed solid. The accepted
hit distance comes from the plane of the same canonical float vertices used for
membership. That plane and the nearest-hit comparison are evaluated in double,
so closely separated entry and exit distances are ordered before the result is
rounded to float. BVH pruning retains a conservative float distance limit.
This also resolves thin-facet and shallow-entry cases without enlarging all ray
offsets or removing valid entries through an angular cutoff.
The origin of a continued ray is offset into the known post-interface medium,
so a grazing direction cannot reverse that choice through a rounded dot product.
[gpu-numerics.md](gpu-numerics.md) documents the exact policies and regressions.

The first reflected branch is evaluated directly for a convex solid, as in the
CPU renderer. Subsequent paths preserve the same terminal accounting: escape,
roulette, depth cap, absorption underflow or medium error. A finite depth cap
can bias a render and remains visible in the metadata. Zero medium errors is a
required validation condition, not a bound on total rendering error.

## Reproducibility and comparisons

Each pixel has a deterministic SplitMix64 sample stream. Packet addressing is
independent of GPU batch boundaries; incomplete final groups preserve the exact
requested wavelength-path count. Camera jitter order is explicit (Y, then X),
retaining the established GCC CPU sequence.

The same binary, device and precision should preserve sample ordering when
batch size changes. Cross-compiler, cross-device or float-versus-double bitwise
identity is not promised. Rounding near a facet edge, critical angle or random
branch boundary can change a later path. Compare statistical observables and
linear images, and investigate discrepancies rather than interpreting every
pixel difference as a physical-model change.

`make test` checks host numerical and transport behavior. `make test-hip` runs
those host checks linked to HIP. **`make gpu-check` runs actual kernels**, testing
uniform-field energy, absorbing slabs, analyzer conservation, Brewster extinction,
batch consistency, and the exact 256 × 256, 256-spp, seed-42 round-diamond float
scene that failed in v0.3. That full-scene check requires all 16,777,216 paths,
zero medium errors, zero depth-cap terminations and finite film. Its
required-device form fails if hardware is absent.
The retained v0.4.0 gate compares its three new rigs and adjusted controls
with the CPU reference in each precision. These scenes require nontrivial
gemstone interactions, finite output, exact accounting and no medium errors.
The old gates and full-size float regression remain active.
Version 0.5 adds dark-field and source-filter checks, including matched-index
darkness, half-power/Malus response, orthogonal analyzer conservation and
bounded new-cut/material scenes in both arithmetic precisions.
CMake's optional runtime test uses skip status 77 when there is no device, so a
green host test report must not be mistaken for completed hardware validation.

After the hardware gate succeeds, use [benchmark_gpu.py](../tools/benchmark_gpu.py)
to compare CPU double, HIP double and HIP float on paired seeds. It records
both application render time and full subprocess wall time, checks backend and
device identity, and retains the linear images. The runtime allocation/setup
cost can matter for small previews. No fixed acceleration factor is assumed.

The kernel has always launched 64 threads per block. Version 0.3.1 also declares
that limit with `__launch_bounds__`, allowing the compiler to allocate resources
for the launch shape actually used. A controlled compilation reduced spill
storage, while increasing register allocation; this is a resource tradeoff,
not a measured speedup. The exact compiler evidence and final kernel metadata
are in [v0.3.1-hip-resource-results.txt](v0.3.1-hip-resource-results.txt).

## Build and scope

The default `make` build does not require HIP. `make hip` builds a separate
`build-hip/gemtrace` executable, targeting `gfx1201` by default. The CMake option
is `-DGEMTRACE_ENABLE_HIP=ON`; a full HIP developer SDK must supply the compiler,
headers, device libraries and official CMake configuration. The new source does
not vendor or replace AMD's runtime.

Installation, driver/device checks and precise Ubuntu 26.04.1 instructions are
in [gpu-setup.md](gpu-setup.md). GPU transport still uses scalar index curves
for anisotropic materials. Coloured absorption is illustrative. Experimental
uniaxial transport is available on CPU double; neither path includes roughness,
inclusions, metal settings or a receiving surface for external
caustics. The [diamond fluorescence model](fluorescence.md) computes the UV
power budget in CPU double, then integrates emission on the selected device
using the same spectral table as the CPU renderer. See [birefringence.md](birefringence.md) for its additional limits.
