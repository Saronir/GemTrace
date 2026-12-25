# Release validation

Version 0.1.0 was built and exercised with **GCC 14.2.0**, C++20, and the supplied
Makefile on Linux. The release uses the same source for the command line,
interactive viewer, tests and example renders. No third-party rendering engine
or generated illustration is used for the example gemstone images.

## Reproduce the core checks

```bash
make -j"$(nproc)"
make test
```

Checks throw on failure and remain enabled in release builds; they do not rely
on `assert` being enabled. A nonzero executable exit code fails the Make/CTest
gate.

## Physics and geometry

| Area | Coverage | Result |
| --- | --- | --- |
| Optical helpers | Normal-incidence Fresnel, angular reciprocity, grazing/equal-index limits, TIR, Snell law and reversed rays | Pass |
| Materials | Published index values, dispersion direction, absorption positivity, Beer–Lambert composition | Pass |
| Spectral display | Observer integral, D65-white conversion, blackbody normalization | Pass |
| Material tables | Valid interpolation, malformed/duplicate/unsorted/nonfinite/incomplete CSV rejection | Pass |
| Procedural meshes | All five cuts: closed oriented topology, dimensions, physical volume, planar table, pointed culet | Pass |
| Intersection | 5,000 randomized BVH queries compared against an independent plane-and-edge triangle implementation | Pass |
| Mesh I/O | OBJ round trip, facet IDs, negative indices and invalid geometry rejection | Pass |

The physics executable evaluated **8,226 checks** and the geometry executable
**5,302 checks**. These counts include checks repeated over wavelengths or rays;
they are not thousands of independent experimental validations.

## End-to-end transport

| Test | Expected | Observed |
| --- | --- | --- |
| Clear dielectric in a uniform equal-energy environment | Mean linear Y = 1 | **0.999906** |
| Same seed, 1 versus 3 worker threads | Same image and path counts | **Bitwise identical** |
| Add passive bulk absorption to the furnace scene | Mean Y decreases | **0.999906 → 0.800503** |
| Double every dimension and halve absorption per mm | Same optical depth and image | **Maximum linear RGB difference = 0** |
| Index-matched 2 mm slab, absorption 0.4 mm⁻¹ | `exp(-0.8) = 0.449329` at normal incidence | **0.449304** |

The slab's central pixel has a small angular spread, making some paths slightly
longer than 2 mm; this explains its small difference from the exactly normal
analytical value. The furnace exercised internal transport and did not hit the
finite-depth cap. All tested transport paths had consistent terminal accounting
and **zero medium-state errors**.

These tests validate the implementation of the stated model. They do not show
that the illustrative coloured-material curves predict a particular real stone.

## Native memory and arithmetic checks

All three existing test executables also passed after compiling the same final
core code with GCC **AddressSanitizer and UndefinedBehaviorSanitizer**. No
sanitizer findings or compiler warnings were reported in this gate.

LeakSanitizer could not run under this environment's ptrace restriction. The
successful sanitizer run used `ASAN_OPTIONS=detect_leaks=0:halt_on_error=1`,
retaining memory-access and undefined-behaviour checks. This is not a completed
memory-leak audit.

## Viewer and output integration

The local viewer was exercised with an actual compiled renderer through its
HTTP controller, producing a 320 × 320 / 24-path preview. Parameter validation,
starting/cancelling/superseding jobs, image delivery and metadata delivery were
checked. Python compilation and JavaScript syntax checks passed. A DOM harness
also executed the actual viewer JavaScript against the real server and renderer
for six successful previews: initial load, fractional drag angles, the 89° face-up
preset, emerald cut defaults, a sapphire material change, and a -35.2° pavilion
view. Input validity and the settings-download link passed. The installed
Chromium launcher lacked its executable, so a full browser visual/layout check
could not be performed; the DOM harness is not a substitute for that check.

PNG checks covered signature, dimensions, chunk checksums, DEFLATE decoding,
scanline filters and the sRGB chunk. PFM checks covered header, little-endian
encoding, expected pixel count and finite values. Gallery image bytes are
produced by the C++ renderer; the contact sheet only arranges and labels them.

## Limits of verification

- Linux GCC and the Make route were executed. CMake, Visual Studio/MSVC and
  macOS build instructions are provided but were not executed here.
- Thread-count determinism is established on the same build/platform; different
  compilers or math libraries may differ in floating-point rounding.
- The examples use a finite path cap of 160. Counts are recorded in each JSON
  sidecar; a tiny count alone does not bound the omitted radiance of those paths.
- Monte Carlo renders still contain sampling noise, especially around narrow
  spectral flashes. No denoising or generative enhancement is applied.
- Validation does not cover measured appearance, anisotropic crystals, mounted
  stones, overlapping media, nonconvex meshes, roughness, fluorescence or caustics
  on a receiving surface; those features are outside this release.

Individual example sidecars contain full camera/material parameters, dimensions,
nominal density-based carat estimates, runtimes and transport counters.

## Included comparison renders

Each included image is 384 × 384 with 1,024 wavelength paths per pixel, seed 42,
six worker threads, studio illumination, and a maximum depth of 160. Runtimes
below are observations in the release environment, not predictions for another
computer. The C++ PNG, linear PFM and JSON sidecar accompany every image.

| Cut / material | Render time | Paths reaching the depth cap | Medium errors |
| --- | ---: | ---: | ---: |
| Round / diamond | 66.11 s | 7 | 0 |
| Old European / diamond | 64.50 s | 8 | 0 |
| Emerald / sapphire | 55.09 s | 0 | 0 |
| Radiant / yellow diamond | 59.96 s | 0 | 0 |
| Cushion / pink spinel | 40.06 s | 0 | 0 |
| Emerald / grey spinel | 50.80 s | 0 | 0 |

Together the images launched **905,969,664 wavelength paths**, including rays
that see the environment directly. All six output sets passed PNG decoding,
PFM length/finite-value checks and path-termination accounting. The same values
are available in `renders/gallery-summary.csv`. The figures retain sampling
noise; they have not been denoised or retouched.
