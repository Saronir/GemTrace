# GemTrace v0.7.0 validation

26 December 2026 · Diamond fluorescence

## Old European diamond

The following CPU double run uses a 6.5 mm diamond, 43% table, 7% culet, 40° crown, 41° pavilion, yaw 25°, elevation 89.9°, seed 42 and the default 192-interaction analysis limit. The separate UV lamp uses 365 nm, N3 absorption 0.4 mm⁻¹, zero competing UV absorption and a photon yield of 0.5 before quenching.

```bash
./build/gemtrace analyze --cut old-european --material diamond \
    --fluorescence n3 --uv-power .25 --width 160 --spp 192 \
    --light soft-window --background dark --light-size 1.1 \
    --light-rotation 20 --light-fill .25 --exposure .4 \
    --linear --output renders/local/active.json
```

Run the same command with `--quenching .5`, `--quenching 1` or `--visible-extinction .1` for each additional row. Give each run a different output name. Each analysis used 14,827 interior pixels and 19,660,800 spectral paths across four passes, with zero depth stops. The final row uses absorption independently of quenching.

| Quenching | Extra loss (mm⁻¹) | UV-off Y | Combined Y | Added Y | Contrast | Dark area | Return at 550 nm |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0% | 0 | 0.647624 | 0.671895 | 0.024271 | 91.43% | 4.13% | 69.94% |
| 50% | 0 | 0.647624 | 0.659759 | 0.012136 | 92.21% | 4.80% | 69.94% |
| 100% | 0 | 0.647624 | 0.647624 | 0 | 93.08% | 6.10% | 69.94% |
| 0% | 0.10 | 0.255963 | 0.266424 | 0.010461 | 91.07% | 2.18% | 25.82% |

With no quenching or extra loss, UV raised mean linear luminance by 3.75%, lifted P10 by 0.021716 and shifted mean chromaticity by 0.021366 in u′v′. The UV-off and fully quenched PNGs matched byte for byte. At 50% quenching the added luminance halved to within 10⁻¹⁰ relative tolerance. All three quenching settings had identical N3 absorption and passive return. Do not infer a universal contrast decrease. In another run of the same cut under Stripboxes at 0.8× size, 0.10 fill, 20° rotation and 0.15× UV, the dark area fell from 6.28% to 0.18% while percentile contrast rose from 27.86% to 30.84%.

The [model](fluorescence.md) predicted 21.8015% first reflection, 4.4916% subsequent escape and 73.7068% N3 absorption of incident UV. Unresolved power was below 5 × 10⁻¹¹ of incident power. Blue power generated before visible transport was 29.1773% of incident power with zero quenching, including the energy cost of the wavelength shift.

## Sampling check

A second host build of the pump integrator used 131,072 rays and a different random stream (`0x4e335559` in place of `0x4e335556`). With the default cut parameters and N3 coefficients, the largest absolute difference in absorbed UV was 0.1772 percentage points for Pear. The difference on the Old European cut was 0.0096 percentage points. This is a numerical sensitivity check for these scenes. It does not measure uncertainty in the material model.

| Cut | N3 absorption, 4,096 rays | N3 absorption, 131,072 rays |
| --- | ---: | ---: |
| round | 74.1264% | 74.0944% |
| old-european | 73.7068% | 73.6972% |
| emerald | 75.1202% | 75.0716% |
| cushion | 74.9924% | 74.8794% |
| radiant | 74.7054% | 74.5704% |
| oval | 74.8478% | 74.7872% |
| pear | 75.2897% | 75.1125% |
| marquise | 74.8876% | 74.7725% |
| asscher | 75.4830% | 75.4677% |
| baguette | 74.4514% | 74.4439% |
| trillion | 75.6897% | 75.5776% |

## Verification

| Area | Result |
| --- | --- |
| CPU and build systems | All 15 optimized Make suites and all 15 CMake Release tests passed with GCC 14.2. The HIP-linked build passed the same 15 host suites. |
| Volume emission | A normal ray through a 2 mm slab matched the analytic first-segment solution, including Fresnel transmission and the in-medium radiance factor. Scalar and polarized paths covered 0, 10⁻¹², 0.4 and 1,000 mm⁻¹. |
| Excitation and collection | Checked UV power closure, photon normalization, Stokes loss, competing absorption, body colour, zero UV, zero absorption, zero yield, partial and full quenching, analyzer sums, thread determinism, GPU batch partitioning and portable float/double results. |
| Coverage | All 11 cuts × 3 diamond presets produced positive added Y, a balanced pump budget and a closed directional budget under the test lamp. An Old European OBJ export and reimport gave identical N3 PNG and PFM outputs. |
| Compatibility | With fluorescence disabled, 37 PNG and PFM pairs matched v0.6.2 byte for byte across the cut and material catalogs, diagnostics, crossed filters and crystal mode. Passive analysis and a 27-design constrained fire search matched the earlier metrics and rankings excluding timing. |
| Viewer | All 48 Python, HTTP, CLI and JavaScript tests passed. Chromium exercised the viewer with the renderer, checked the three PNG downloads and JSON, full quenching, stale results, material changes, layout down to 320 px, cut comparison, undo and cancellation. |
| Sanitizers | AddressSanitizer and UndefinedBehaviorSanitizer passed the fluorescence, performance and optimizer suites and a 27-design fluorescence search with previews and a return floor. Leak detection was disabled in the traced environment. |
| Hardware | The HIP build for gfx1201 compiled and its automatic fallback ran on CPU. The native runtime test skipped with status 77 because no HIP device was available. No native GPU result or speedup is claimed. |

## Reproduce the checks

```bash
make -j"$(nproc)" all test
python3 tests/test_viewer.py --binary build/gemtrace
cmake -S . -B build-cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build-cmake --parallel
ctest --test-dir build-cmake --output-on-failure
```

The optional `python3 tests/test_viewer_browser.py --binary build/gemtrace` test requires Playwright and Chromium. Pass `--chromium /path/to/chromium` for a local executable. For the RX 9070, follow the [HIP build instructions](installation.md) and run `make gpu-check GPU_ARCH=gfx1201`. The native test now checks fluorescence and quenching in both precisions.

The results validate the implemented equations and integration on the tested configurations. The illustrative N3 spectrum, 380 nm index proxy and volume-averaged excitation have not been calibrated to a measured diamond or lamp. The model omits spatial zoning, afterglow and structural scattering.
