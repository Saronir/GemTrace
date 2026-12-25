# CIE colorimetry datasets

These files were downloaded directly from the International Commission on Illumination (CIE) on **24 December 2026**. The original CSV files and accompanying JSON metadata are retained unchanged. Both checksums supplied in each metadata file (MD5 and SHA-256) were verified before generating the compiled arrays.

## Attribution and licence

The dataset creator and publisher is the **International Commission on Illumination (CIE), Vienna, Austria**. The four metadata files specify the **[Creative Commons Attribution-ShareAlike 4.0 International licence (CC BY-SA 4.0)](https://creativecommons.org/licenses/by-sa/4.0/)**. The original data and the derived table header retain that licence. CIE has not endorsed GemTrace or its calculations.

| Dataset and recommended citation | Primary dataset page | Dataset DOI |
| --- | --- | --- |
| CIE (2019), *Colour-matching functions of CIE 1931 standard colorimetric observer* | [CIE 1931 2° observer](https://www.cie.co.at/datatable/cie-1931-colour-matching-functions-2-degree-observer) | [10.25039/CIE.DS.xvudnb9b](https://doi.org/10.25039/CIE.DS.xvudnb9b) |
| CIE (2019), *CIE standard illuminant D65* | [D65](https://www.cie.co.at/datatable/cie-standard-illuminant-d65) | [10.25039/CIE.DS.hjfjmt59](https://doi.org/10.25039/CIE.DS.hjfjmt59) |
| CIE (2022), *CIE standard illuminant D50* | [D50](https://www.cie.co.at/datatable/cie-standard-illuminant-d50) | [10.25039/CIE.DS.etgmuqt5](https://doi.org/10.25039/CIE.DS.etgmuqt5) |
| CIE (2018), *CIE standard illuminant A - 1 nm* | [A, 1 nm](https://cie.co.at/datatable/cie-standard-illuminant-1-nm) | [10.25039/CIE.DS.8jsxjrsn](https://doi.org/10.25039/CIE.DS.8jsxjrsn) |

## Exact source files

All source URLs start with `https://files.cie.co.at/Publications-datasets/` and end with the exact filenames below. Links point directly to the original CIE files.

| Original CSV | Original metadata | Original wavelength range |
| --- | --- | --- |
| [CIE_xyz_1931_2deg.csv](https://files.cie.co.at/Publications-datasets/CIE_xyz_1931_2deg.csv) | [CIE_xyz_1931_2deg.csv_metadata.json](https://files.cie.co.at/Publications-datasets/CIE_xyz_1931_2deg.csv_metadata.json) | 360–830 nm, 1 nm steps |
| [CIE_std_illum_D65.csv](https://files.cie.co.at/Publications-datasets/CIE_std_illum_D65.csv) | [CIE_std_illum_D65.csv_metadata_v2.json](https://files.cie.co.at/Publications-datasets/CIE_std_illum_D65.csv_metadata_v2.json) | 300–830 nm, 1 nm steps |
| [CIE_std_illum_D50.csv](https://files.cie.co.at/Publications-datasets/CIE_std_illum_D50.csv) | [CIE_std_illum_D50.csv_metadata.json](https://files.cie.co.at/Publications-datasets/CIE_std_illum_D50.csv_metadata.json) | 300–830 nm, 1 nm steps |
| [CIE_std_illum_A_1nm.csv](https://files.cie.co.at/Publications-datasets/CIE_std_illum_A_1nm.csv) | [CIE_std_illum_A_1nm.csv_metadata_v2.json](https://files.cie.co.at/Publications-datasets/CIE_std_illum_A_1nm.csv_metadata_v2.json) | 300–830 nm, 1 nm steps |

The observer metadata identify CIE 018:2019, Table 6, as the original source. The illuminant metadata identify ISO/CIE 11664-2:2022: Table B.1 for D65 and D50, and Table A.1 for A. The current A metadata describe equation 1 of that standard and six-digit rounding. The files retained here, including metadata version suffixes, are the downloaded versions; no values were reconstructed from a formula.

## Derived representation and stated changes

`include/gemtrace/cie_tables.hpp` is a generated **380–780 nm subset**, inclusive, of each source table. Original numeric tokens are preserved at every retained integer wavelength; no fit, rounding, resampling, or smoothing is applied when generating that header. The data header carries `SPDX-License-Identifier: CC-BY-SA-4.0` and links back to this attribution document. The originals retain their full ranges.

At runtime, observer values are linearly interpolated. The illuminant API divides the original D65, D50 and A relative powers by 100, making the value at 560 nm equal to one. That scale change preserves spectral shape. Runtime integration is restricted to the renderer's declared 380–780 nm band. These subset, interpolation and scale choices are GemTrace's changes, not modifications of the source files.

To verify the four local CSVs against their accompanying metadata and regenerate the C++ table header, from the project root run:

```sh
python3 data/cie/generate_header.py
```

The script checks the checksum entries of each retained JSON metadata file against its CSV before producing output. It needs Python's standard library and makes no network requests. The renderer itself does not open these CSVs or metadata at runtime; its observer and standard illuminants are compiled into the executable.

## SHA-256 fingerprints

| CSV | SHA-256 from CIE metadata, verified locally |
| --- | --- |
| `CIE_xyz_1931_2deg.csv` | `fa663e3535a7e0763a745993a1f0a192eb0275ac46ad2d1befd7626841e713c1` |
| `CIE_std_illum_D65.csv` | `e76f210bffff3d552ef7113025da5f325d5dfec200dd4b878b1a2f3a507032cb` |
| `CIE_std_illum_D50.csv` | `b23049c6f7b266c1c1fbe147aa271e8930ca02d6e569c5ae1804c036faea4193` |
| `CIE_std_illum_A_1nm.csv` | `61ef23fe146b8b665c74706717ab28cec7db6c9022993490bdc71991f43cb59b` |
