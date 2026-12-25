# Release validation

Version **0.2.0** was built with GCC 14.2.0, C++20 and Make on Linux. The command
line, local viewer, test executables and example renders use the same C++ core.
The gemstone images are numerical renderer output, without generated imagery,
denoising or retouching.

## Reproduce the core checks

```bash
make -j"$(nproc)"
make test
```

Five suites run: physics, geometry, renderer, polarization and colorimetry.
Checks throw on failure and remain active in optimized release builds. The
captured output is in `docs/test-results.txt`.

| Suite | Coverage | Result |
| --- | --- | --- |
| Physics | Scalar Fresnel/Snell limits and reciprocity, published index values, absorption, observer/display helpers, material CSV rejection | 8,226 checks passed |
| Geometry | Five closed oriented convex cuts, dimensions and volume, OBJ round trips, 5,000 BVH queries against an independent triangle reference | 5,302 checks passed |
| Polarization | Arbitrary-Stokes power conservation, Brewster extinction, Malus law, TIR phase, reciprocal flux transmission, frame covariance, independent complex electric-field reference | 189,138 checks passed |
| Colorimetry | Official observer/source samples, source whites, exact piecewise-linear integrals, narrow and adjacent source knots, CSV rejection | 116 checks passed |
| Renderer | End-to-end transport, scale and thread consistency, analyzer conservation, Brewster reflection and TIR ellipticity | All cases passed |

Counts include repeated angular, spectral and randomized checks. They are not
counts of independent experimental measurements.

## End-to-end transport

The default polarized renderer produced the following results:

| Test | Expected | Observed |
| --- | --- | --- |
| Clear dielectric in a uniform equal-energy environment | Mean linear Y = 1 | **0.999088**, within 0.005 tolerance |
| Same seed with 1 versus 3 workers | Same pixels and path statistics | **Bitwise identical** |
| Add passive bulk absorption to the furnace scene | Mean Y decreases | **0.999088 → 0.801520** |
| Double all dimensions and halve absorption per mm | Same image and optical depth | **Maximum RGB error 0** |
| Index-matched 2 mm slab, absorption 0.4 mm⁻¹ | exp(-0.8) = 0.449329 at exact normal incidence | **0.449304** |
| Index-matched medium, scalar versus Stokes transport | Same image | **Maximum RGB error 0** |
| Analyzer 17° plus analyzer 107° | Unfiltered linear image | **Maximum RGB error < 2.2 × 10⁻¹⁴** |
| Strongly absorbing glass plate near Brewster incidence | Reflected DoLP near 1 | **0.999604** |
| Multi-facet diamond with internal reflections | Nonzero circular polarization can arise after polarization-selective interfaces and TIR | **Peak circular-polarization magnitude 0.193295** |

The slab pixel contains slightly oblique rays, explaining its slightly smaller
transmission than the exactly normal analytical value. These values are test
fixtures rather than material measurements. The furnace did not reach the path
depth cap; all tested transport runs had zero medium-state errors and consistent
terminal accounting.

The polarization unit suite conserves reflected plus transmitted intensity to
8.89 × 10⁻¹⁶ across its valid Stokes inputs. Randomly oriented Mueller interfaces
agree with an independently implemented physical complex electric-vector
calculation to 6.1 × 10⁻¹⁴. A rigid rotation of the whole optical setup changes
frame-corrected results by at most 1.5 × 10⁻¹⁵. The published two-reflection
Fresnel-rhomb fixture produces V/I approximately 1.

## Source normalization and custom spectra

A uniform environment with a transparent, index-matched material isolates
spectral integration. The independent CLI checks use a 1 × 1 pixel image with
65,536 wavelength paths, linear PFM output, and the JSON source white.

| Source | Rendered Y; expected 1 | Maximum XYZ difference from reported white |
| --- | ---: | ---: |
| Equal energy E | 1.00000007936 | 2.25 × 10⁻⁷ |
| D65 | 0.999999945665 | 8.09 × 10⁻⁸ |
| D50 | 1.00000000716 | 1.17 × 10⁻⁷ |
| A | 1.00000009370 | 9.37 × 10⁻⁸ |
| Synthetic office | 1.00000009523 | 2.49 × 10⁻⁷ |
| Blackbody 6500 K | 1.00000006206 | 2.54 × 10⁻⁷ |
| Blackbody 500 K | 1.00000031689 | 3.17 × 10⁻⁷ |
| Blackbody 100000 K | 1.00000006586 | 7.92 × 10⁻⁷ |

The comparison includes Monte Carlo sampling, float32 PFM storage and a rounded
RGB/XYZ conversion matrix. These residuals are not error bounds for arbitrary
rendering scenes. Custom-source export/reload preserves the exact floating-point
knots for narrow sub-nanometre lines, adjacent representable wavelengths, and
source coverage extending beyond the simulation band. Re-export is byte-stable.
See `docs/colorimetry-integration-results.txt` for the complete record.

All four original CIE CSV datasets were checked against both published checksum
entries in their metadata. `python3 data/cie/generate_header.py` verifies the
bundled originals and regenerates the compiled table without a network request.

## Native memory and arithmetic checks

All five suites passed GCC AddressSanitizer and UndefinedBehaviorSanitizer with
no reported findings. The isolated build used `-O1 -g` and
`-fsanitize=address,undefined`; it did not replace the release objects. Its test
log is in `docs/sanitizer-test-results.txt`.

LeakSanitizer cannot run under this environment's ptrace restriction. The
successful gate used `ASAN_OPTIONS=detect_leaks=0:halt_on_error=1` and
`UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1`. Memory-access and undefined
behaviour checks remained active; this is not a completed memory-leak audit.

## Installer and viewer

The installer passed 22 focused checks covering fresh installs, paths with
spaces, retained dated backups, excluded caches/build products, in-place builds,
unsafe path rejection, staged-copy failure, directory-commit rollback and
compiler failure preservation. A real installation into a temporary fake home
resolved its default to `projects/dev/GemTrace`, built from scratch, and passed
all five installed C++ suites. These were isolated test directories; no claim is
made that the release was installed on the user's personal computer.

Viewer verification included 39 API validation checks, 29 DOM/controller checks,
and 91 checks across eight actual HTTP-to-C++ preview renders. These covered
D65, D50, blackbody, synthetic office, scalar mode, a 45° analyzer, DoLP and
circular-polarization magnitude. Another 27 checks exercised the final 500 K and
100000 K temperature endpoints and rejection outside that interval. Each preview
was 320 × 320 with 24 wavelength paths per pixel. PNG downloads, settings JSON,
finite source whites and option dependencies passed.

The controller executed the real JavaScript with a DOM harness and the live
Python server. A native graphical browser was unavailable, so the browser's
visual layout remains unverified. See `docs/viewer-installer-test-results.txt`.

## Practical limits

- Linux GCC and Make were executed. CMake configuration/install rules and
  Visual Studio/macOS instructions are provided but were not run here.
- Worker-count determinism applies to the same build and platform. Floating
  point rounding may differ across compilers or math libraries.
- A finite maximum depth can truncate paths. The corresponding count is
  recorded separately from unbiased Russian roulette; a small count alone
  does not bound omitted radiance.
- Spectral and spatial Monte Carlo noise remain, especially near bright small
  sources and narrow spectral features. Exact source normalization does not
  remove sampling noise.
- Coloured absorption presets remain illustrative; spinel's index is an
  approximate curve. Sapphire/ruby still use an isotropic ordinary index.
- Crystal birefringence, pleochroism, roughness, scattering, fluorescence,
  multiple media, metal mounts and receiving-surface caustics are outside this
  release. These checks do not establish measured appearance of real stones.

## Included v0.2 comparisons

Reproduce the nine images and their figures with:

```bash
python3 tools/render_physics.py --size 256 --spp 512 --threads 6
python3 tools/plot_physics.py
```

Every image uses 256 × 256 pixels, 512 paths per pixel, seed 42, six workers,
maximum depth 192, the same camera and the same analytic studio source directions.
The diamond views use CIE D65; the three sapphire views change only the source
spectrum among D65, D50 and A. Beauty views keep exposure at zero. Polarization
degree figures display the raw linear PFM on a fixed 0–1 grey scale.

PNG, float32 linear PFM and JSON settings/statistics accompany each scene in
`renders/v0.2`. `renders/v0.2-render-summary.csv` and
`renders/v0.2-comparison-validation.json` record the measured run and orthogonal
analyzer check. Runtimes are release-environment observations, not predictions
for another machine. The retained `renders/gallery` files are v0.1 baseline
examples, described separately in `docs/validation-v0.1.md`.

### Measured comparison results

| Scene | Seconds | Depth-cap paths | Medium errors |
| --- | ---: | ---: | ---: |
| 01-diamond-stokes | 26.71 | 0 | 0 |
| 02-diamond-analyzer-0 | 27.51 | 0 | 0 |
| 03-diamond-analyzer-90 | 29.15 | 0 | 0 |
| 04-diamond-scalar | 12.24 | 0 | 0 |
| 05-diamond-dolp | 28.14 | 0 | 0 |
| 06-diamond-docp | 25.65 | 0 | 0 |
| 07-sapphire-d65 | 20.72 | 0 | 0 |
| 08-sapphire-d50 | 22.81 | 0 | 0 |
| 09-sapphire-a | 21.55 | 0 | 0 |

The nine scenes traced **301,989,888 wavelength paths**, with zero medium-state errors and zero depth-cap terminations. All nine PNGs decoded, all PFM dimensions and values were valid, and each scene passed terminal path accounting.

The two perpendicular analyzer PFMs sum to the unfiltered PFM with maximum absolute linear-channel difference **3.81469727e-06** after float32 storage. This storage-level check is separate from the double-precision transport test above; the bright spectral pixels can have linear values far above one.
