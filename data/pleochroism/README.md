# Principal absorption measurements

The CSVs contain approximate values read from published plots. They are traceable to individual samples. They do not describe the average sapphire or tourmaline. No plot images, instrument files or fitted RGB colours are included.

Each row gives vacuum wavelength in nm. The two principal columns refer to the **electric field** perpendicular and parallel to the crystallographic c-axis. For propagation normal to the axis these are the ordinary and extraordinary polarizations respectively. The source figures use different colours for those polarizations.

## Pink sapphire

Che Shen, Aaron Palke, Ziyin Sun and Mark D. Fairchild (2021), [How to Calculate Color from Spectra of Uniaxial Gemstones](https://www.gia.edu/gems-gemology/spring-2021-how-to-calculate-color-from-spectra-of-uniaxial-gemstones), *Gems & Gemology* 57(1), figures 3 and 4. The authors describe the same synthetic Cr-bearing corundum wafer as pink sapphire and ruby. Thickness is 2.754 mm and chromium content is 111 ppma.

- `pink-sapphire.csv` gives the blue ordinary and orange extraordinary curves in figure 4. Interpret the ordinate as a natural-log intensity coefficient in cm⁻¹. Divide by ten to obtain mm⁻¹. The wafer thickness is already factored out.
- `unpolarized.csv` gives the green curve in the same units at 26 wavelengths from 380 to 630 nm. It is used only in a consistency test. The header generator reads neither this curve nor the wafer thickness.
- Approximate calibration on the 468 × 412 pixel figure, with origin at top left, was `x = 69.5 + 0.5 (λ_nm − 300)` and `α_cm = (337.6 − y) / 61.4`. One pixel corresponds to about 2 nm horizontally and 0.016 cm⁻¹ vertically. The principal samples use 5 nm spacing through 635 nm with fewer knots in the weak red tail.
- The curves overlap around 470–475 nm and near the baseline from about 630 nm. Values there are manual estimates based on adjacent columns. The 0.02 cm⁻¹ tail and the small feature near 694 nm are approximate. Do not infer narrow-line strengths or a precision baseline from these points. The model omits Cr fluorescence.

## Elbaitic tourmaline

Alessandra Altieri, Federico Pezzotta, Henrik Skogby, Ulf Hålenius and Ferdinando Bosi (2023), [Dark-coloured Mn-rich overgrowths in an elbaitic tourmaline crystal from the Rosina pegmatite, San Piero in Campo, Elba Island, Italy](https://doi.org/10.1180/mgm.2022.125), *Mineralogical Magazine* 87, 130–142, figure 6d, spot OGR. Adapted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include tracing, conversion of wavenumber to wavelength, resampling and unit conversion.

- `tourmaline.csv` records the red perpendicular and blue parallel curves as dimensionless decadic absorbance `A`. For the 437 µm OGR section, the equivalent coefficient is `α_mm = ln(10) A / 0.437`. The numeric test for the input thickness is `exp(−0.437 α_mm) = 10^(−A)`.
- Approximate calibration on the 768 × 643 pixel figure was `ν_cm = 10⁷ / λ_nm`, `x = 432.5 + 0.01072 (35000 − ν_cm)` and `A = (163.5 − y) / 52.45`. The wavelength samples are 20 nm apart. One vertical pixel corresponds to about 0.019 absorbance, or 0.10 mm⁻¹. Parallel readings at 740, 760 and 780 nm were resolved manually where the traces approach one another.
- This is **apparent bulk attenuation**. The plot alone does not let us separate residual baseline or surface losses. GemTrace still models interfaces, so unresolved reflection in the input could make the stone too dark. No arbitrary offset or brightness normalization was applied. A homogeneous body is an approximation to the measured overgrowth.
- The real indices are separate inputs. [Elbaite, the neotype material from the Rosina pegmatite](https://doi.org/10.5194/ejm-37-505-2025), *European Journal of Mineralogy* 37 (2025), reports white-light immersion values of 1.64(5) and 1.62(5) for **another specimen**. GemTrace holds the central values constant. This proxy supplies birefringence but cannot reproduce tourmaline index dispersion.

## Digitization and replay

For each source column, estimate the centre of the coloured line by weighting pixels near the peak by colour excess. Use the positive part of blue minus red, red minus blue, or green minus the larger of red and blue, each reduced by five 8-bit levels, within seven pixels of the peak. Interpolate the two adjacent column centres at fractional x. The manual readings above address regions where this method cannot identify two separate lines. Source values are rounded to 0.01. Plot thickness, rasterization, calibration and overlap all limit accuracy. The calibrations describe the figure sizes used here and may change if the publishers replace the images.

The two principal CSVs are the common source for the viewer and the generated renderer tables. The extra digits after conversion preserve a repeatable numerical transformation. They do not improve the underlying measurements. The renderer linearly interpolates **coefficients in wavelength** between knots over 380–780 nm. It never downloads data at runtime.

```bash
python3 tools/pleochroism.py --check
# After editing either principal table, regenerate and rebuild.
python3 tools/pleochroism.py
make -j"$(nproc)"
./build/gemtrace spectrum --material tourmaline --wavelengths 380,550,780
```

See [the transport model](../../docs/pleochroism.md) and [the wafer and render checks](../../docs/validation-v0.22.0.md).
