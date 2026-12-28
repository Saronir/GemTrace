# GemTrace v0.5.0 validation

[v0.10.0 validation](validation-v0.10.0.md) covers paper comparisons, the repeated matched search, model limitations and build checks.

[v0.9.0 validation](validation-v0.9.0.md) covers the matched angular searches, sensitivity experiments, ASET comparison, regression tests and hardware status.

See [v0.8.1 validation](validation-v0.8.1.md) for the OEC experiment and constraint tests, and [v0.8.0 validation](validation-v0.8.0.md) for fluorescence optimization, maps and the HIP build. [v0.7.0 validation](validation-v0.7.0.md) covers the N3 model. For maximum fire with a return constraint, see [v0.6.2 validation](validation-v0.6.2.md). The earlier [v0.6.1 results](validation-v0.6.1.md) cover the original optical metrics and optimizer.

**All 12 optimized host suites and all 12 CMake CPU tests pass.** New geometry,
source-polarizer and crystal-transport tests also pass host AddressSanitizer and
UndefinedBehaviorSanitizer. The viewer passes 30 request, HTTP, JavaScript and
actual CLI integration tests. Native GPU execution is **not validated in this
release environment**, which has no GPU.

The user's successful v0.3.1 RX 9070 results remain historical evidence. They
do not validate rebuilt v0.5 kernels or experimental crystal transport. The
previous report is preserved without edits in
[validation-v0.4.md](validation-v0.4.md), alongside all earlier reports.

## Implemented scope

The release adds an annular dark-field environment, an independent source
linear polarizer, six procedural cut families and eleven material presets.
These are available through the isotropic CPU and HIP paths. An additional
**opt-in, experimental CPU-double uniaxial renderer** solves ordinary and
extraordinary boundary modes and follows their energy directions. It includes
walk-off and reflected mode conversion; separated modes are summed incoherently.

The crystal mode requires a supported paired-index material, polarized beauty
rendering, CPU/automatic backend, double/automatic precision and automatic
device selection. Explicit HIP, float, a specific GPU, unsupported materials
and diagnostic modes are rejected. Automatic routing reports CPU double in
console and JSON. This is not GPU crystal transport, a biaxial solver, a
coherent waveplate/interference renderer, optical activity or pleochroism.

## Build and interface gates

| Gate | Result and scope |
| --- | --- |
| GCC 14.2 optimized Make build | Pass; executable reports 0.5.0 |
| Make host suites | Pass, all 12 |
| CMake 4.5.1 Release CPU build and CTest | Pass, 12/12 |
| Geometry ASan/UBSan | Pass, all 34,550 checks |
| Source polarizer ASan/UBSan | Pass, direct field plus CPU/portable float/double endpoints |
| Crystal core and transport ASan/UBSan | Pass, all 95,290 checks |
| Viewer request/HTTP/JavaScript/actual CLI | Pass, 30 tests |
| Python compilation | Pass for viewer, viewer tests and new example script |
| Browser layout and displayed-image interaction | Not executed; no working browser executable |
| Paired-index diagnostic CSV exports | Pass for all 11 supported materials |
| Official HIP float/double compilation and linking for gfx1201 | Pass; renderer and expanded native gate |
| Optional native gate with no device | Explicit skip, exit 77 |
| Required native gate with no device | Explicit failure, exit 1 |
| Explicit HIP filter render with no device | Exit 1, no image and no CPU fallback |
| Explicit HIP uniaxial request | Exit 1, CPU-only incompatibility, no image |
| Native GPU execution | Not executed; no HIP device in this environment |

Records: [Make tests](v0.5-cpu-test-results.txt),
[CMake build/tests](v0.5-cmake-test-results.txt),
[viewer integration](v0.5-viewer-results.txt),
[CSV integration](v0.5-cli-material-results.txt),
[geometry](v0.5-cut-results.txt),
[source-polarizer sanitizer](v0.5-source-polarizer-sanitizer-results.txt), and
[crystal sanitizer](v0.5-birefringence-sanitizer-results.txt).
All sanitizer gates explicitly disable LeakSanitizer; they are CPU
instrumentation, not GPU memory checks. Visual Studio and macOS were not run.

The viewer tests execute the actual embedded JavaScript against controls parsed
from the HTML under Node. They exercise crystal activation, unsupported
materials, compute constraints, source/camera filters, cut resets and dark-field
controls. This checks control logic, not browser layout. Actual C++ integration
includes a 128×128 quartz/trillion render with tilted axis and crossed filters,
CPU-double automatic dispatch, both transported eigenmodes and no medium errors.
All eleven cut defaults and twenty material support flags are checked against
the executable.

## Preserving v0.4 behavior

A preserved v0.4 executable and the new executable rendered 25 configurations:
all eight existing rigs with both backgrounds on round diamond, plus the nine
existing materials distributed across all five original cuts. Each used
32×32 pixels, 65 spp, seed 43, camera yaw/elevation 25°/35°, and depth 192.
The new source filter and birefringence stayed at their disabled defaults.

**Every PNG and PFM was byte-identical, and every existing non-timing path
counter matched.** All new crystal counters were zero. Ten independent old-cut
OBJ fixtures also matched byte for byte against the immutable v0.4 source
archive, including varied size/aspect/girdle/zero-culet cases. These are
same-host/compiler/configuration regressions, not cross-platform guarantees.
See [legacy render hashes](v0.5-legacy-regression-results.txt) and
[mesh hashes](v0.5-cut-results.txt). Earlier lighting bit-comparison and optical
regression gates were retained, not relaxed.

## Dark field and illumination filters

The dark-field source is an analytic camera-opposite annulus. At default size it
spans 35°–65° from camera forward, with inward feathering and peak radiance 8.
The inner radius stays fixed as size changes. A dark background or zero fill
removes the ambient pedestal; a light background adds 0.002 times fill. The
azimuthally symmetric ring ignores rotation. No condenser, scattering or
inclusions are added. See [darkfield-polarizers.md](darkfield-polarizers.md).

The independent source polarizer emits a complete linear Stokes state with
I=0.5. Its camera-relative pass axis is projected transverse to each physical
incoming direction, with a documented pole convention. Full source Stokes
contributes at both environment escape and deterministic first reflection.
There is no hidden source-power compensation.

| Observable | Observed fixture result |
| --- | ---: |
| Independent electric-vector source oracle, maximum error | 4.16e-15 |
| Float/double source-field difference, maximum | 5.16e-6 |
| Source-field rigid-rotation covariance error | 1.09e-14 |
| Matched-index half-power/Malus, CPU and portable double error | 4.44e-16 |
| Matched-index half-power/Malus, portable float error | 3.93e-8 |
| Opaque Brewster source-s / unfiltered intensity | 0.999810 |
| Opaque Brewster source-p / unfiltered intensity | 0.00036291 |
| Matched-index dark-field image | Exactly black |
| Refracting diamond dark-field peak | 3.64603 |
| Orthogonal analyzer sum error with filtered illumination | Approximately 5–6e-15 |

The opaque Brewster fixture ensures the source filter reaches the first
reflected branch. The matched-index fixture distinguishes a blocked central
field from merely rendering a black background behind a lit object. Every
transport fixture checks finite film, exact sample count, complete terminal
accounting and zero medium/depth errors. See
[v0.5-darkfield-polarizer-results.txt](v0.5-darkfield-polarizer-results.txt).

## Uniaxial core and complete paths

The core solves a complex 4×4 system enforcing tangential electric and magnetic
continuity. Tangential wavevector is conserved. Geometry follows the Poynting
vector rather than the extraordinary wave normal. Evanescent modes contribute
to the boundary solution but are not traced as propagating power. Exactly
axial and isotropic polarization degeneracies remain coherent within one ray.
The solver checks field residuals and power balance and throws on failures;
it does not hide a bad solve by renormalizing outgoing energy.

The 95,290-check suite covers isotropic Fresnel/Snell/TIR limits, independent
calcite slab walk-off and displacement, eigenmode extinction, exact axial
degeneracy, random positive/negative crystals, Maxwell residuals, phase
matching, reciprocal flux and mode conversion. Complete paths exercise
uniform-field energy, absorption, geometry scaling, deterministic worker
scheduling, filter normalization and faceted axis dependence.

| Observable | Observed fixture result |
| --- | ---: |
| Maximum boundary power error | 5.24136e-13 |
| Maximum tangential-field residual | 1.40433e-15 |
| Maximum reciprocal modal flux error | 1.94289e-15 |
| Clear-crystal white-furnace mean Y | 0.999373, reference 1 |
| Matched 2 mm absorbing slab transmission | 0.449303, reference exp(-0.8)=0.449329 |
| Parallel source/camera filters, central matched fixture | 0.5 |
| Crossed filters, central matched fixture | 2.84204e-33 |

These are measured numerical fixtures, not accuracy bounds for every crystal,
geometry or compiler. Recorded segment counters demonstrate actual ordinary
and extraordinary propagation, including reflected mode conversions. CPU
worker counts 1 and 3 give identical pixels and counters. Supported-mode and
backend restrictions are also exercised through the public dispatcher and
direct crystal entry. See [birefringence.md](birefringence.md) and
[v0.5-birefringence-results.txt](v0.5-birefringence-results.txt).

## Geometry and materials

All eleven cut families pass 34,550 geometry checks: closed, oriented,
connected convex topology; planar optical facets; dimensions and positive
volume; independent BVH comparisons; OBJ roundtrips and scaling. Thirty varied
new-cut configurations cover small/large sizes, extreme ratios, zero culets
and varied table/girdle/clipping values. Invalid combinations fail explicitly.
Trillion's table and corner clipping are coupled; the generator does not
silently reshape an impossible requested configuration.

New portable integration coverage consists of 48 renders across six new cuts,
quartz/moissanite, float/double and unfiltered/filtered dark-field lighting:
**631,296 paths**, plus **78,912 independent CPU reference paths**. All have
finite nonzero film, meaningful gemstone coverage/TIR, complete accounting and
zero medium/depth errors. Filters preserve the sampled trajectories and satisfy
passivity. Maximum CPU/portable-double channel difference is 1.62093e-14.
These are host executions of device-compatible code, not GPU timing or execution.

The material suite checks all twenty presets at every nanometre from 380 to
780: finite/passive spectra, supported crystal classification, principal-index
signs, clear references and wavelength rejection. Independent high-precision
550 nm references check both modes of quartz, calcite and sapphire. The old
sapphire scalar index is explicitly distinguished from its consistent crystal
pair. Colour bands and several new Cauchy curves remain illustrative; see
[materials-v0.5.md](materials-v0.5.md).

The actual CLI exports 401 paired-index rows for all eleven supported
materials. Unsupported paired exports fail before writing. Four-column paired
exports are explicitly diagnostic and rejected by the existing strict
three-column isotropic importer; the ordinary export/import/render roundtrip
still passes.

## GPU build and device validation

The actual compiler/native-gate record is
[v0.5-hip-build-results.txt](v0.5-hip-build-results.txt). Hardware execution is
separate from both compilation and portable-host validation. The required
gate retains the exact 16,777,216-path float scene that exposed the old geometry
error, plus the original furnace/slab/analyzer/Brewster/batch fixtures.
It adds dark-field, source-polarizer and new-cut/material cases in both
precisions. A no-device optional gate must skip, and a required gate must fail;
neither outcome counts as a GPU pass.

The official isolated HIP 7.16.26385 / AMD Clang 24 compiler built and linked
both precision kernels for gfx1201. Extracted code-object metadata confirms
wave32, the retained 64-thread maximum workgroup contract and no dynamic stack.
Compiler scratch allocation is 264 bytes/lane for double and 336 for float;
both use 256 VGPRs and report five waves/SIMD. These are compiler allocations,
not measured occupancy, execution times or a speedup claim.

A new test-coverage assertion initially reused a 25% round-gem occupancy
floor. The slender marquise occupies 20.48% of its side-view fixture. Measured
coverage across the six new cases is 20.48–44.85%; their final required floor
is greater than one sixth of requested paths. Only this new fixture's coverage
assertion changed. Its exact count/finite/zero-medium/zero-depth gates, all old
gates and every production source remain unchanged. The calibration is recorded
in the HIP log.

The final new native fixtures also pass ordinary and fused-arithmetic
portable-host wrappers in both precisions. They execute the same new fixture
helpers without claiming HIP identity or device execution. The bounded cut
cases include partial 137-spp packets, nonzero transported illumination,
source/analyzer passivity and trajectory invariance. This supplies useful
compiler/fixture evidence while preserving the separate native gate.

HIP CMake remains outside the validated scope because the isolated core SDK
lacks the official hip-lang developer configuration. No substitute SDK
configuration or runtime was fabricated. The actual Make HIP build is the
compiler route used for this release.

## Reproduce the release checks on the RX 9070

After applying the v0.5 patch to the original v0.4 source in
`~/projects/dev/GemTrace`, keep the working HIP SDK and PATH configuration:

```bash
make -j"$(nproc)" &&
make test &&
python3 tests/test_viewer.py --binary build/gemtrace &&
make WITH_HIP=1 BUILD_DIR=build-hip GPU_ARCH=gfx1201 -j"$(nproc)" &&
./build-hip/gemtrace --version &&
make gpu-check GPU_ARCH=gfx1201
```

If the existing SDK setup needs an explicit `HIPCC=/path/to/hipcc`, provide
that same value to both HIP Make invocations. Expected version: **0.5.0**.
A successful gate validates actual kernels on that computer. It does not add
GPU support to crystal mode, which intentionally remains CPU double.

After the gate passes, `python3 tools/benchmark_gpu.py --device auto` measures
the unchanged standard benchmark scene. Its new results, not the old v0.3.1
1.837× ratio, establish current performance. Start the viewer with
`python3 tools/viewer.py --binary build-hip/gemtrace`; its status shows the
actual backend for each image. Stop it with Ctrl+C before updating; Ctrl+Z
suspends it and can retain its listening port.

The reproducible example script is `tools/render_v05_examples.py`. It writes
actual CPU PNG/PFM/JSON/logs and a self-contained comparison gallery, retaining
failed partial runs. Its fixed exposure makes filter attenuation visible;
render timings are provenance, not performance comparisons. Final example
counts and output checks are recorded in
[v0.5-render-results.txt](v0.5-render-results.txt).

The release gallery contains **21 actual 256×256, 512-spp CPU-double renders**,
totalling **704,643,072 spectral paths**. All have finite linear output, complete
accounting and zero medium/depth errors. The three uniaxial calcite examples
record both crystal modes and millions of internal reflected mode conversions.
Images retain residual sampling speckle at this sample count. PNG, PFM and
settings hashes were checked, and the examples archive was CRC- and
byte-verified against the original outputs.
