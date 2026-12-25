# Changelog

## 0.5.1 — Crystal boundary robustness

- Reformulated extraordinary electric eigenvectors to avoid near-axis cancellation.
- Evaluated reflected-mode roots relative to the incident modal dispersion surface, avoiding cancellation at grazing incidence.
- Preserved strict Maxwell flux and field continuity checks; added detailed failure diagnostics and near-axis/grazing tests.
- Expanded faceted crystal regression renders to all eleven paired-index materials.

## 0.5.0 — 2026-12-24

- Added a camera-opposite annular dark-field environment, with a fixed dark
  opening, adjustable outer angular size, inward feathering and explicit
  background/fill conventions. CPU and HIP share the evaluator.
- Added an ideal source linear polarizer independent of the camera analyzer.
  The full incident Stokes vector contributes at environment escape and direct
  first reflection. The source loses half its unpolarized power; disabling the
  new filter preserves the established unpolarized path.
- Added experimental CPU-double uniaxial geometric transport: ordinary and
  extraordinary wavevectors, Poynting walk-off, a complex Maxwell boundary
  solve, reflected mode conversion and source/camera filter response. Separated
  eigenmodes are incoherent; no bulk interference, optical activity, biaxial
  crystal model or pleochroism is claimed. The mode is opt-in and incompatible
  HIP/float/diagnostic requests fail explicitly.
- Added oval, pear, marquise, Asscher, baguette and trillion constructions.
  Existing cut builders are preserved. All cuts remain idealized closed convex
  solids with planar optical facets and validated parameter combinations.
- Added quartz, amethyst, citrine, smoky quartz, calcite, moissanite, emerald,
  aquamarine, peridot, garnet and zircon presets. Quartz/calcite use published
  Ghosh principal-index equations; sapphire/ruby use a consistent published
  pair only in crystal mode while retaining their legacy scalar fit. Other new
  curves and all coloured absorption are explicitly illustrative.
- Added viewer controls, paired-index diagnostic export, crystal metadata and
  actual ordinary/extraordinary segment counters. A new reproducible C++ render
  gallery covers lighting, filters, axis orientation, cuts and materials.
- Added material, source-polarizer and birefringence host suites, expanded
  geometry/portable/native checks and retained the full float medium regression.
  Validation distinguishes CPU/portable checks, actual HIP compilation and
  unexecuted native GPU checks. Historical reports and galleries are retained.

## 0.4.0 — 2026-12-24

- Added Soft window, Light tent and two-source Stripboxes environments with
  feathered panels, adjustable fill and defined highlight shapes. The tent
  includes a small camera-facing dark opening. Material, polarization,
  geometry and path sampling are unchanged.
- Added source size, ambient fill, Y-axis rotation and automatic/custom inward
  edge softness. Source peak radiance stays fixed as angular size changes;
  there is no hidden power normalization. Sidecars record all controls.
- Unified CPU/HIP lighting with host-built flat data and a shared device-safe
  evaluator. Legacy default radiance and recorded CPU PNG/PFM regressions are
  bit-identical. CLI and benchmark defaults remain unchanged.
- Updated viewer defaults to Soft window, Auto/D65 and Light surround. Added
  24/64/128/256-spp preview selection (default 64), separate final quality,
  explicit preview/final labels and a sampling-noise explanation.
- Added a matched actual-render comparison script producing PNG, PFM, JSON,
  logs and self-contained HTML. It checks requested backend/precision, finite
  linear output and path accounting, and retains failed partial runs.
- Added a ninth host suite for lighting and extended portable/native transport
  fixtures for new rigs and controls. Retained all earlier optical/geometry
  gates, including the 16,777,216-path float scene.
- Preserved the v0.3.1 validation report and recorded the user's subsequently
  completed RX 9070 native gate and benchmark: 1.837× CPU/HIP-float median render
  ratio on the old default workload. Those are v0.3.1 measurements; v0.4.0
  device execution still requires the user's GPU.

## 0.3.1 — 2026-12-24

- Corrected rare float entry/exit ordering reversals near the round cut's
  girdle. Triangle membership, plane distance and front/back classification now
  use the same canonical rounded vertices. Plane distances and nearest-hit
  ordering retain double precision until a hit is selected; float BVH pruning
  keeps a conservative upper limit. The CPU and ordinary double intersection
  arithmetic are unchanged. No paths are discarded and no acceptance threshold
  is loosened to hide medium errors.
- Added exact failing-ray and packet regressions and expanded `make gpu-check`
  with the user's full 256 × 256, 256-spp, seed-42 float scene. The original
  16,777,216-path host reproduction had 16 medium errors; corrected ordinary and
  fused-arithmetic host runs have zero, finite film and complete path accounting.
  The other default benchmark seeds, 43 and 44, also pass full-size host checks.
  These host runs are not GPU performance measurements.
- Declared the HIP kernel's existing 64-thread launch bound through one constant
  shared by the declaration and launch. Controlled `gfx1201` compilation shows
  less spill storage, with a register/occupancy tradeoff. The launch size and
  arithmetic flags are unchanged. Native speedup remains unmeasured.
- Made benchmark failures and timeouts display a bounded renderer-log tail
  immediately, preserving full logs, strict checks and partial-run status.
- Preserved the v0.3 validation report and recorded the user's actual RX 9070
  optical-check passes, incomplete benchmark and float failure separately.
  The v0.3.1 release environment still has no GPU; run the expanded native gate
  and a fresh benchmark after rebuilding on the target machine.

## 0.3.0 — 2026-12-24

- Added an optional HIP compute backend, with explicit CPU/HIP/automatic
  selection, float/double transport and automatic preference for discrete
  `gfx1201` GPUs. The CPU reference remains double precision and the default CLI
  backend. Explicit HIP requests and GPU execution failures remain visible
  errors; automatic discovery fallback is recorded in the output metadata.
- Ported all existing spectral, scalar/Stokes, analyzer and diagnostic modes to
  flat GPU scene buffers. Preserved double wavelength sampling, custom spectral
  knots and film accumulation; ray/optical math uses the selected precision.
- Added a stackless BVH, device-compatible complex Fresnel and Mueller math,
  counter-addressable SplitMix64 streams, and bounded sample batches. Geometry
  and source data upload once per render, with a single final film download.
  This backend uses compute traversal; it does not yet use HIPRT or RT units.
- Made camera jitter evaluation order explicit, preserving the established
  GCC CPU stream. Added per-pixel/batch determinism and partial-packet checks.
- Fixed float near-normal refraction and a thin radiant-facet hit-distance
  instability; added the exact geometry/inside-spawn regression. Float
  intersections use a face-plane distance after triangle membership acceptance.
  Added canonical shared endpoints and consistent sheared edge tests with
  higher-precision boundary evaluation; removed the default outward float
  barycentric halo that caused silhouette and post-exit phantom hits.
  Shallow-angle float intersections refine the canonical plane instead of
  dropping valid entries; tangent ray offsets use the known medium state.
- Added `devices` reporting, actual backend/device metadata, viewer compute
  controls, a read-only GPU diagnostic, and versioned ROCm 10.1 setup guidance
  for Ubuntu 26.04.1 / kernel 7.0 / Navi 48.
- Added Make/CMake HIP build options, three host suites and a separate real-GPU
  correctness gate. Added a matched CPU-double/HIP-double/HIP-float benchmark
  that records real timing and linear image comparisons and rejects fallback.
- Compiled and linked the production kernel for `gfx1201` with the official
  ROCm 10.1 compiler. Host validation passes; GPU execution and performance
  remain unverified because the release environment has no GPU. No speedup is
  claimed. Earlier gallery files retain their v0.1/v0.2 provenance.

## 0.2.0 — 2026-12-24

- Added full Stokes/Mueller transport for smooth isotropic dielectric facets,
  including separate s/p Fresnel amplitudes, reference-frame rotations,
  flux-normalized transmission and total-internal-reflection phase shifts.
  Polarization is enabled by default; scalar transport remains available.
- Added an ideal camera linear analyzer and 550 nm linear/circular polarization
  degree diagnostics. Degree maps use summed Stokes radiances; circular output
  is a magnitude. Internal Stokes V remains signed.
- Replaced the rendering observer approximation with the official CIE 1931
  2° observer table. Added standard D65, D50 and A illuminants, equal-energy E,
  a configurable blackbody and strict custom-source CSV input. Spatial lighting
  and spectral power are independent. Studio/daylight now default to D65;
  warm now defaults to A. Office remains synthetic.
- Added exact integration of piecewise-linear source/observer products, source
  white points in JSON, equal photopic normalization, and knot-preserving custom
  source export. Analytic sources use the same function for rendering and
  normalization. Bundled original CIE data, metadata, regeneration script and
  CC BY-SA 4.0 attribution; CMake installation retains that attribution.
- Added a staged source installer defaulting to `~/projects/dev/GemTrace`.
  Existing projects are preserved as dated sibling backups before replacement.
- Added viewer controls and validation for illuminants, temperature,
  polarization, analyzer angles and the two new diagnostic modes.
- Added independent electric-field/Mueller comparison, polarized power balance,
  Brewster extinction, TIR retardance, frame covariance, analyzer conservation,
  source-white and sub-nanometre CSV checks. Existing geometry/transport checks
  remain active.
- Added reproducible v0.2 comparison renders, raw linear outputs and figures.
  Existing v0.1 gallery files retain their original provenance and defaults.
- Sapphire/ruby remain isotropic ordinary-index approximations; crystal-axis
  birefringence, pleochroism and measured colour absorption are future work.

## 0.1.0 — 2026-12-24

- Added a portable C++20 visible spectral path tracer with exact dielectric
  Fresnel probabilities, Snell refraction, total internal reflection and bulk
  Beer–Lambert absorption in mm.
- Added published diamond/sapphire/fused-silica index models, approximate spinel,
  clearly labelled illustrative colour presets, and custom spectral CSV input.
- Added five planar-faceted convex cut families, mesh validation, OBJ import and
  export, and a triangle BVH.
- Added deterministic threaded rendering, correlated wavelength groups,
  direct evaluation of first-surface reflection, and eta-aware roulette.
- Added studio/daylight/warm/office environments, orbit camera, diagnostic
  modes, PNG/PFM output and settings/statistics JSON sidecars.
- Added a Python-standard-library local browser viewer and reproducible example
  and material-plot scripts.
- Added analytic physics checks, geometry/BVH checks and transport validation.
- Documented the scope of idealized cuts, illustrative spectra, isotropic
  approximations, visible-band integration, display processing and finite depth.
