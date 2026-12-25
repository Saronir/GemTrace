# Spectral colorimetry and illumination

GemTrace integrates spectral radiance against the **CIE 1931 2° standard colorimetric observer** using the official CIE 1 nm tabulation. The declared simulation band is **380–780 nm**, inclusive. Those bounds are part of the rendering model; they do not claim that the eye or CIE observer has exactly zero response outside that range. The full original observer dataset spans 360–830 nm. [CIE observer source](https://www.cie.co.at/datatable/cie-1931-colour-matching-functions-2-degree-observer).

The matching functions are compiled into the executable and linearly interpolated between integer wavelengths. `cie_xyz(lambda)` returns the interpolated XYZ matching functions within the band and zero outside it. Nonfinite wavelengths are rejected. The old Wyman, Sloan and Shirley approximation remains accessible as `cie_xyz_analytic(lambda)` for comparisons; rendering uses the official table. This change means old images may differ slightly even at unchanged seeds and sampling settings.

## Source spectra

The light arrangement and its source spectrum are independent concepts: a spatial lighting setup controls where illumination arrives from; an illuminant controls how its energy is distributed across wavelengths. These source spectra are implemented:

| API name | Spectral model | Provenance and interpretation |
| --- | --- | --- |
| `d65` | Official CIE D65 table, linear interpolation | Standard daylight illuminant; not a 6500 K blackbody approximation. [CIE D65](https://www.cie.co.at/datatable/cie-standard-illuminant-d65) |
| `d50` | Official CIE D50 table, linear interpolation | Standard D50 daylight illuminant. [CIE D50](https://www.cie.co.at/datatable/cie-standard-illuminant-d50) |
| `a` | Official CIE A table, linear interpolation | Standard tungsten-like illuminant, using the published table rather than reconstructing it from a modern constant and nominal temperature. [CIE A](https://cie.co.at/datatable/cie-standard-illuminant-1-nm) |
| `e` | Constant relative spectral power | Equal energy per unit wavelength over the declared band |
| `blackbody` | Planck spectral radiance, relative to 560 nm | User-selected temperature between 500 and 100000 K; no claim of matching a particular lamp |
| `office` | Sum of a baseline, a blue Gaussian peak and broad Gaussian bands | Illustrative synthetic blue-pump/phosphor source carried forward for visual comparisons; not a measured office lamp or a CIE standard |
| Custom CSV | Piecewise-linear user data at their original wavelengths | User-supplied relative spectral power, with strict range and numeric validation |

The standard D65, D50 and A powers are the official values divided by 100, so each returns one at 560 nm. The blackbody curve also returns one at 560 nm. These relative scale choices do not establish absolute watts, lumens, radiance, or exposure. `relative_power()` supplies **relative energy per unit wavelength**, not photon counts per wavelength interval. Photon-number input would need the appropriate wavelength-dependent photon-energy conversion before use.

## Integration and brightness normalization

For source spectral power `S(lambda)`, GemTrace provides the three integrals

```text
X = integral[380,780] S(lambda) x_bar(lambda) d lambda
Y = integral[380,780] S(lambda) y_bar(lambda) d lambda
Z = integral[380,780] S(lambda) z_bar(lambda) d lambda.
```

`illuminant_xyz_integral()` returns those unnormalized values, with wavelengths integrated in nanometres. `photopic_integral()` returns Y. The matching-function integral `cie_y_integral()` is **106.85639928288 nm** for the compiled table and this band. These definitions let the renderer normalize different source spectra to equal photopic strength using `cie_y_integral()/photopic_integral(source)`. They preserve comparison brightness under equal-energy lighting without silently giving a bluer or broader source more integrated photopic power.

For tabulated or custom sources, the integration domain is divided at **every source knot and every observer knot**. The product of the two linear functions on an interval is a quadratic and is integrated analytically from its endpoints. This preserves very narrow custom lines between integer nanometres and avoids assuming a numerically representable midpoint. It also avoids the approximation of multiplying two curves only after resampling the source onto a 1 nm grid. Planck and synthetic office sources are smooth analytic functions; these use four-point Gauss–Legendre integration on each 1 nm observer interval.

`source_white_xyz()` divides the three integrals by Y, so its result has Y=1. This reports the incident source's neutral-object white point in the declared band. It does not apply a display white-balance adjustment or change a gemstone's absorption curve.

| Source | Integrated X/Y | Integrated Z/Y | Chromaticity x | Chromaticity y |
| --- | ---: | ---: | ---: | ---: |
| D65 | 0.950419673656 | 1.08858334684 | 0.312740615012 | 0.329055283346 |
| D50 | 0.964215128467 | 0.825002956783 | 0.345693703037 | 0.358523417473 |
| A | 1.09848638433 | 0.355816904852 | 0.447575647710 | 0.407447606173 |

These are values calculated by the implementation, **not replacements for standard published full-range white coordinates**. Small differences arise from the explicit 380–780 nm restriction and from continuously integrating linearly interpolated curves instead of using a discrete full-range sum. XYZ-to-linear-sRGB conversion uses D65-based sRGB primaries with no chromatic adaptation. A neutral object under illuminant A will therefore look warm unless a separate adaptation operation is intentionally applied.

## Custom illuminant CSV

Use an exact two-column header:

```csv
wavelength_nm,relative_power
380,0.10
450,0.90
550,1.00
650,0.80
780,0.30
```

At least two rows are required. Wavelengths must be finite, positive, and strictly increasing, with the first at or below 380 nm and the last at or above 780 nm. Powers must be finite and nonnegative. At least some photopic power must lie inside the rendering band; power only outside it does not make a source usable. Extra CSV columns, missing coverage, repeated wavelengths, reversed rows, negative values and nonfinite numbers are rejected. Blank lines, lines beginning with `#`, surrounding whitespace on numeric fields, CRLF line endings and an optional initial UTF-8 byte-order mark are accepted. No extrapolation is performed.

Every source knot is preserved. For example, a triangular emission band with samples at 500.125, 500.1875 and 500.25 nm retains its shape and exact normalization even though it has zero power at every integer nanometre. Its presence in a Monte Carlo render still depends on wavelength sampling: very narrow lines need suitable sampling or sufficient samples. Exact normalization alone cannot eliminate wavelength-sampling noise.

## What these changes establish

The observer and standard illuminants have traceable tables, known interpolation, an explicit band, and tested source normalization. This enables controlled comparisons of how a fixed gemstone appears under different source spectra. It does not establish laboratory accuracy for materials whose absorption spectra remain illustrative. A scientifically grounded gemstone-color prediction still depends on measured wavelength-dependent absorption, consistent length units, the specimen's geometry and orientation, a characterized source, and adequate numerical convergence.

## Data provenance and redistribution

Original CIE CSVs, unchanged metadata, DOI citations, checksums, source URLs and licence information are in `data/cie/README.md`. The source tables and generated subset header are **CC BY-SA 4.0** data. `python3 data/cie/generate_header.py` checks the original tables against their CIE metadata and regenerates the header without a network connection. The built renderer requires no runtime CIE files.

`tests/test_colorimetry.cpp` checks exact reference samples, observer interpolation and integration, D65/D50/A white points with the declared truncation tolerance, source scale invariance, sub-nanometre integration, and invalid CSV rejection.
