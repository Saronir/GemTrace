# Portable GPU numerical core

`include/gemtrace/gpu_core.hpp` contains the value types and calculations shared
by the optional HIP backend and ordinary C++ host tests. Every device-facing
function is annotated with `GPU_HD`, which expands to `__host__ __device__`
under `__HIPCC__` and otherwise expands to nothing. The header is independently
usable from a C++20 translation unit.

The supported scalar types are `float` and `double`. Geometry, rays, Stokes
vectors, Mueller matrices, and complex amplitudes are trivially copyable value
types. A Mueller matrix contains a row-major `Real m[16]`; complex amplitudes
use the two-real `Complex<Real>` structure. The device path contains no dynamic
allocation, standard containers, exceptions, or `std::complex`.

## Optical conventions and parity

The portable implementation follows `polarization.hpp` and `polarization.cpp`:

* The propagation direction `k` is the physical light direction, opposite the
  direction followed by a camera ray. Its transverse frame satisfies
  `e2 = cross(k, e1)`.
* The phasor convention is `exp(-i omega t)`, with
  `V = 2 Im(E1 conj(E2))`. A positive basis rotation sends positive Q toward
  negative U. The imaginary cross term in the Jones-to-Mueller conversion keeps
  this sign through total internal reflection.
* `stokes_basis(k)` chooses the same deterministic world first axis as the CPU.
  Directions `k` and `-k` have the same first axis and opposite second axes.
* `interface_mueller(backward_incident, backward_outgoing, normal, ni, nt,
  reflection)` maps from the physical input frame along `-backward_outgoing`
  to the physical output frame along `-backward_incident`.
* Transmission amplitudes are positive, flux-normalized `sqrt(Ts)` and
  `sqrt(Tp)`. The interface matrix contains power coefficients. The transport
  code applies the backward radiance factor `ni² / nt²` and the sampling PDF
  separately.
* Camera-path throughput matrices multiply on the right. This preserves the
  physical order of noncommuting elements when a path is followed backward.

Fresnel calculations divide both indices by their maximum before computing
field-amplitude quotients. This reduces overflow risk without changing their
ratios. The complex division scales its denominator before forming its squared
norm. Equal-index, normal-incidence, and grazing-incidence limits are explicit.
TIR uses the positive imaginary transmitted normal wavevector, appropriate to a
decaying evanescent field under the stated phasor convention.

`normalize()` first divides components by their largest magnitude. It therefore
accepts finite subnormal or very large directions without first forming an
overflowing reciprocal or squared length. This is also the CPU polarization
code's normalization strategy. It can differ by a few rounding units from the
shorter normalization in `math.hpp`. Tests compare numerical results with
specified tolerances; they do not promise CPU/GPU bitwise equality.

## Precision-dependent thresholds

The intersection and frame thresholds are dimensionless. They must not be
confused with an offset measured in scene units.

| Operation | `double` | `float` | Meaning |
| --- | ---: | ---: | --- |
| Triangle parallel policy | Cutoff `1e-12` | Zero resolved denominator | The double cutoff scales with ray-direction length. Float calculates every accepted canonical face plane in double and retains resolved nonzero angles. |
| Triangle edge policy | Barycentric slack `1e-11` | Relative refinement band `64 × epsilon`, about `7.63e-6` | Double retains the CPU policy; float refines uncertain edge signs without expanding the triangle. |
| Transverse-axis degeneracy | `32 × epsilon` | `32 × epsilon` | Detects a reference axis with no numerically resolved transverse component. |
| Interface orientation and near-normal fallback | `1e-12` | `32 × epsilon` | Retains the CPU double convention and a representable float threshold. |
| Refraction normal orientation | `1e-10` | `32 × epsilon` | Accepts small normalization roundoff around a grazing direction. |
| Default `physical_stokes` slack | `1e-10` | `64 × epsilon` | Multiplied by `max(1, abs(I))`; the double default matches the CPU helper. |

Here `epsilon` is the distance from one to the next representable value of the
selected scalar type. The double geometric constants retain the existing CPU
intersection policy. Copying those constants into float would put them far
below float's resolution and would fail to handle the roundoff they are meant
to cover.

`IntersectionTolerance<Real>{parallel, barycentric}` is an optional final
argument to `intersect()`. In double, `barycentric` remains the CPU-style
acceptance slack. In float, it specifies an additional relative band in which
edge signs are reevaluated in double; it never widens the triangle. A rounding
uncertainty estimate can still trigger refinement when that optional band is
zero. The `parallel` field is retained for source compatibility; float does not
use an angular cutoff because every accepted face plane is evaluated in double.
Double retains its CPU parallel cutoff. These policies do not establish a formal
error bound for arbitrary degenerate triangles or
extremely ill-conditioned scenes.

The caller supplies `tmin`, `tmax`, the offset used to spawn the next ray, and
BVH bounds padding. All coordinates, normals, nodes, and triangles should be
prepared and validated on the host. An offset needs both a scene-scale component
and enough magnitude to change the stored coordinate after rounding. For float,
`scene_size × 16 × epsilon<float>()` is a useful starting scale; translated
geometry may require a coordinate-magnitude term as well. The host builder must
also round/pad bounding boxes conservatively after converting to float. Neither
ray offsets nor world-unit padding are hidden inside the intersection routine.

Close to the critical angle, the Fresnel discriminant is a subtraction of
similar numbers. A float input may round to either side of zero even when a
double input calculated from the same nominal angle resolves the side. The core
does not force an epsilon-wide TIR region. Tests check classification on both
resolved sides, then require finite results, flux conservation, and physical
Stokes output at adjacent representable critical-angle cosines. Very small
transmission, nearly extinguished analyzers, and path changes at triangle edges
require absolute as well as relative error measures.

The transport refines an internal high-to-low index event when the squared
sine of incidence is within 16 machine epsilons of the squared critical
sine. It normalizes the stored ray and normal in double precision and resolves
one set of dielectric amplitudes before sampling. The same solution supplies
the TIR decision, reflected probability, transmitted cosine and polarization
weights. This band admits both reflection and transmission according to the
resolved angle. Ray offsets and triangle intersection tolerances are unchanged.

The regression in `tests/test_gpu_transport.cpp` uses the ninth surface of a
0° elevation Asscher path. The original preview sample selected reflection.
Replaying that camera ray and index with path RNG seed 259 selects the
transmission branch that failed in the original host build with fused
multiply-add. The separate device test exercises ordinary viewer sampling.

## Random numbers and reproducibility

`Rng` uses the same SplitMix64 recurrence and double-uniform conversion as
`gemtrace::Rng`. Its integer arithmetic wraps modulo 2⁶⁴, including jump-ahead.

| API | Semantics |
| --- | --- |
| `next()` | Advances one draw and returns the 64-bit mixed result. |
| `uniform()` | One draw; uses the top 53 bits times `2^-53`, exactly as the CPU. |
| `advance(draws)` | Advances the state by that many draws in constant time. |
| `Rng::at(seed, draw)` | Returns zero-based draw `draw` without mutable state. |
| `Rng::uniform_at(seed, draw)` | Counter-addressed version of the CPU double uniform. |
| `uniform_as<Real>()` | One draw; 53 random bits for double or 24 for float. |
| `Rng::uniform_at_as<Real>(seed, draw)` | Counter-addressed typed uniform. |

The typed float uniform uses the top 24 bits times `2^-24`. Directly casting the
double uniform to float can round values near one to exactly one; the typed
conversion keeps the required half-open interval `[0, 1)`. It intentionally
discards lower bits rather than claiming bitwise identity to a rounded double.
Transport code may retain `uniform()` for CPU-compatible sample and wavelength
addressing while using float for ray calculations.

## Stackless BVH layout

`Triangle<Real>` stores `a`, `e1`, `e2`, outward `normal`, `original_index`, and
canonical endpoint fields `b` and `c`. The uploader converts shared mesh
vertices directly into `a`, `b`, and `c`, so adjacent triangles see identical
rounded endpoints. Reconstructing a shared endpoint from independently rounded
`a + e1` or `a + e2` can produce different coordinates. Five-field aggregate
initializers retain reconstructed defaults for isolated-triangle convenience;
mesh builders must explicitly initialize the canonical endpoint fields.
`Node<Real>` stores the lower and upper bounds directly as `lo` and `hi`, plus
`first`, `count`, and `escape`.

Nodes appear in preorder. An internal node has `count == 0`; if its box is hit,
traversal continues at the next node. A leaf uses `[first, first + count)` in the
triangle buffer. After a leaf or a box miss, traversal jumps to `escape`, the
first node after the entire current subtree. The final subtree escapes to
`node_count`. The traversal needs no per-ray stack and has no fixed depth limit.

The canonical call is:

```cpp
gpu::Hit<double> hit;
const bool found = gpu::intersect(ray, nodes, node_count, triangles,
                                  tmin, tmax, hit);
```

A nodes-first overload and the `BvhNode<Real>` alias are provided for integration
convenience. `Hit` reports the original primitive index, world hit position,
outward normal, and whether the ray is entering that outward-facing surface.
Distance intervals and box boundaries are inclusive, as in the CPU code.
At an exact shared edge, two triangles may describe the same geometric hit;
their traversal order can select different original indices.

Double triangle membership retains the CPU Moller–Trumbore barycentric test.
Float membership projects the canonical vertices into a coordinate system
sheared along the ray's dominant axis and requires consistent edge signs.
Both orientations of a shared edge evaluate the same ordered endpoint pair,
then negate the result as needed. This prevents neighboring triangles from
disagreeing solely because fused multiply-add contraction changes the last bit.
An estimate of translation, shear, and product rounding uncertainty, plus the
optional refinement band, triggers a double calculation from the original float
vertices when a sign is ambiguous. The sign test does not add an outward
barycentric halo. Exact cube silhouette and post-exit rays from a larger furnace
test verify that the former halo cannot admit nonphysical backfaces.

After float membership is accepted, its distance and entering/exiting
orientation are calculated in double from the same canonical rounded vertices.
The nearest distance remains double until the winning triangle is selected;
only the public `Hit<float>` result is rounded to float. This keeps distinct
entry and exit surfaces in geometric order even when their stored float
distances are equal. The caller's `tmin` and `tmax` are compared with the
unrounded candidate. The float BVH pruning limit is the upward-rounded ceiling
of the precise nearest distance, so rounding a stored hit downward cannot
prematurely exclude another node. Caller-provided conservative box padding is
still required. Double retains the CPU determinant-based distance arithmetic.

This policy addresses two observed sources of distance error. A thin radiant
triangle amplified the determinant-based float distance error enough to place
a reflected ray outside its surface despite the inward offset. Separately, host
reproduction of the RX 9070 benchmark failure exposed two crown/girdle rays for
which float plane arithmetic
reversed an entering face and an exiting face about one float distance unit
apart. A plane constructed from the original double mesh normal and a rounded
anchor also need not contain the other canonical rounded vertices. Computing
the plane and ordering from those canonical vertices resolves both cases
without enlarging offsets, expanding triangle edges, or discarding paths.
The exact rays and sample packets are retained as regressions; the full-scene
host evidence is recorded in
[`v0.3.1-geometry-regression-results.txt`](v0.3.1-geometry-regression-results.txt).

Only a zero resolved denominator is treated as parallel in float. A positive
angular rejection threshold could otherwise remove the entering face of a
closed solid while retaining a later exiting face. A shallow cube-entry
regression checks this ordering explicitly.

The host must validate buffer sizes and leaf ranges before upload; the portable
intersection signature does not carry a separate triangle-buffer length. It
rejects invalid rays and tolerances, handles zero direction components in slab
tests explicitly, and stops on a non-forward or out-of-range escape link so a
malformed link cannot create an infinite kernel loop. That guard is not a
replacement for host validation of the entire BVH.

## Error handling and validation scope

The existing public CPU API continues to provide exceptions and input validation.
Device primitives assume host-validated physical scenes and have no exception
mechanism. Invalid refraction inputs return `false`; invalid basis/rotation
inputs return zero value objects; invalid Fresnel indices return detectable NaN
amplitudes. These sentinels keep the device implementation explicit without
claiming that arbitrary malformed scene buffers are safe to traverse.

`tests/test_gpu_core.cpp` runs ordinary C++ host executions of both scalar
instantiations. It covers:

* Exact SplitMix64 golden values, CPU stream parity, jump-ahead, counter
  addressing, unsigned wraparound, and uniform interval endpoints.
* Fresnel/Mueller parity with the existing CPU optics over several index pairs
  and the angular domain; independent scalar Fresnel agreement; s/p and
  arbitrary-Stokes flux conservation; physicality and positive mixtures.
* TIR phase signs, critical-angle neighborhoods, Brewster extinction, Snell
  refraction and reciprocity, orthogonal analyzers, projected world frames, and
  the order of noncommuting optical elements.
* Stackless traversal against an independent plane/edge half-space reference
  and the existing CPU BVH, subtree escapes, a 257-node deep traversal,
  distance cutoffs, parallel slabs, precision policy overrides, and scale and
  translation behavior. A thin radiant-facet regression also verifies that a
  reflected float ray remains inside the closed medium after its normal offset.
  Additional shared-endpoint and seam tests distinguish the actual rounded
  vertex from an independently reconstructed endpoint and check both sides of
  shared triangle edges. The two benchmark camera rays, entry/exit distances
  separated by less than a float rounding unit, exact caller distance limits,
  and conservative BVH pruning have dedicated regressions.

Passing these tests verifies the portable algorithms on the host. HIP compiler
acceptance and execution on a supported GPU are separate validation steps.
Device timings, GPU speedups, and hardware correctness require measured hardware
runs; none can be inferred from host tests.
