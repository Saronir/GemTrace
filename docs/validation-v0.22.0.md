# GemTrace v0.22.0 validation

Tested on Linux with GCC 14.2.0, CMake 4.5.2 and Python 3.12.16. All crystal renders used CPU double. The new profiles use [two digitized spectra per material](../data/pleochroism/README.md). Three checks answer different questions.

## 1. Can the sapphire pair recover the unpolarized wafer curve?

Shen et al. (2021), [figures 3 and 4](https://www.gia.edu/gems-gemology/spring-2021-how-to-calculate-color-from-spectra-of-uniaxial-gemstones), describe a 2.754 mm synthetic Cr-bearing wafer. The green curve is excluded from the renderer tables. For the orientation with the c-axis in the plane of the wafer, the prediction for unpolarized bulk transmission at each wavelength is

$$
\widehat{T}=\tfrac12\left(e^{-2.754\alpha_\perp}+e^{-2.754\alpha_\parallel}\right),
\qquad T_{\rm ref}=e^{-0.2754\alpha_{\rm green}}.
$$

The two exported coefficients are in mm⁻¹ and the green readings are in cm⁻¹. Neither side includes explicit reflection. The Python test uses the compiled renderer's `spectrum` export.

| Comparison | Result |
| --- | ---: |
| Samples, 380–630 nm inclusive at 10 nm | 26 |
| Mean absolute difference | 0.006065 in transmission, or 0.607 percentage points |
| Largest absolute difference | 0.025057 at 390 nm, or 2.506 percentage points |
| Regression limits on mean and maximum | 0.010 and 0.030 |

The ordinate readings share a figure, calibration and specimen. This is a consistency test. It cannot demonstrate the accuracy of the oblique projection, the red tail, a second specimen or a photograph of a faceted stone. For tourmaline the 0.437 mm Beer-law round trip was checked against the plotted decadic absorbance. There is no independent unpolarized tourmaline comparison in this release.

## 2. Does the renderer deliver the predicted intensity for each polarization?

The test traces the centre pixel of a 3 × 3 camera looking nearly normally through a 2 mm square-faced slab in an equal-energy uniform environment. Air surrounds both faces. An ideal linear camera analyzer selects one of the principal directions, with 16,384 samples per pixel and a 256-interaction cap. The normal-incidence reference includes the front reflection and the sum of all internally reflected paths reaching the camera from either side. For one polarization,

$$
R=\left(\frac{n-1}{n+1}\right)^2,\qquad
T=e^{-2\alpha},\qquad
L=\frac12\left[R+\frac{(1-R)^2T}{1-RT}\right].
$$

The factor 1/2 accounts for the analyzer. A separate 0.1 nm midpoint quadrature of $L$ weighted by the normalized CIE photopic function gives relative luminance $Y$. The reference shares the principal optical tables with the tracer and tests the transport independently of path sampling.

| Profile | Analyzer field | Predicted Y | Traced Y | Absolute difference |
| --- | --- | ---: | ---: | ---: |
| Pink sapphire | ⊥ c | 0.390203 | 0.390368 | 0.000165 |
| Pink sapphire | ∥ c | 0.458785 | 0.458855 | 0.000070 |
| Tourmaline | ⊥ c | 0.0412728 | 0.0412741 | 0.0000013 |
| Tourmaline | ∥ c | 0.182296 | 0.182519 | 0.000223 |

All differences were under the 0.003 absolute regression tolerance. These are single-seed checks, without a measured uncertainty interval. Additional tests cover axial degeneracy, oblique extraordinary fields using the displacement constraint, complex phase and amplitude invariance, path reversal, axis reversal, interpolation, passivity and scalar compatibility for all 23 presets.

## 3. Does orientation work in a cut with internal reflections?

Both viewer presets used a round brilliant, camera yaw 0° and elevation 89°, D65 light tent, analyzer 0°, no source polarizer, exposure +0.2, seed 42, axis yaw 90° and maximum depth 256. The cut widths were 6.5 mm and 1.0 mm respectively. Each frame used 256 × 256 pixels at 384 samples per pixel, or 25,165,824 camera paths.

| Profile | Axis elevation | Ordinary segments | Extraordinary segments | Mode conversions |
| --- | ---: | ---: | ---: | ---: |
| Pink sapphire | 0° | 12,148,786 | 36,579,564 | 12,580,246 |
| Pink sapphire | 45° | 14,365,437 | 33,800,078 | 11,771,660 |
| Pink sapphire | 90° | 24,647,928 | 23,526,155 | 7,182,200 |
| Tourmaline | 0° | 10,349,381 | 32,790,837 | 11,644,243 |
| Tourmaline | 45° | 13,065,866 | 30,901,125 | 10,538,735 |
| Tourmaline | 90° | 23,510,954 | 21,573,952 | 5,592,824 |

All **150,994,944** paths reached an accounted terminal state. There were **zero medium errors and zero depth stops**. Conversion counts describe events and can include several per path. The faceted tests also compare automatic and explicit activation across thread counts, a fixed-orientation scalar control, axis rotation and exact agreement between control and paired models at zero absorption.

In a separate 24 × 24, 24 spp `analyze` check on pink sapphire with axis yaw 48° and elevation 37°, toggling from perpendicular-only to paired loss changed camera brightness from 0.36550 to 0.42335. Directional return stayed at 0.13609 because its probe uses the scalar approximation. A 16 × 16, 16 spp tourmaline colour search and a scalar map run also completed. These small cases check routing only.

## Build and interface checks

- Make and CMake Release each passed all **19** host suites. Host float and double GPU-core tests ran. Native HIP was unavailable. Uniaxial transport requires CPU double even in a HIP-enabled executable.
- The pleochroism suite passed AddressSanitizer and UndefinedBehaviorSanitizer with leak checking disabled. LeakSanitizer could not run in the traced test environment.
- **130 Python tests** passed across viewer (70), experimental optics (7), research (12), convergence (9), refinement (12) and decisions (20). The experimental optics reference was regenerated. Only its version field changed.
- Seven Chromium workflows passed for the main viewer, experiments, research, convergence, refinement, decisions and crystal controls. The new browser test checks real preview renders, analyzer and orientation state, wavelength inspection, switching presets, the scalar fallback and mobile layout.
- The versioned patch was checked against the v0.21.0 release. The applied sources were compared with a fresh extraction of the new ZIP. The patch leaves `.gitignore` untouched.

## Replay

Run from the project root. The [orientation guide](pleochroism.md) documents the matched renders. The browser scripts additionally require Playwright and a Chromium executable.

```bash
make -j"$(nproc)"
make test
cmake -S . -B build-cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build-cmake -j"$(nproc)"
ctest --test-dir build-cmake --output-on-failure
python3 tools/pleochroism.py --check
python3 tests/test_viewer.py --binary build/gemtrace
python3 tests/test_experiments.py --binary build/gemtrace
for suite in research convergence refinement decisions; do
    python3 -m unittest discover -s tests -p "test_$suite.py" || exit 1
done
python3 tools/compare_axes.py --binary build/gemtrace --threads 6
```

With Chromium available on the system path, use

```bash
for suite in viewer experiments research convergence refinement decisions pleochroism; do
    python3 "tests/test_${suite}_browser.py" --binary build/gemtrace \
        --chromium "$(command -v chromium)" || exit 1
done
```
