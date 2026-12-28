# How close are the diamond simulations?

The 23-page v0.13.0 comparison places figure excerpts beside fresh GemTrace runs. Pages 18–23 add 28 face-up profiles, dome registration, prism measurements, a tungsten control and the aperture transfer test. See [experimental optics](validation-v0.13.0.md) for the new data, scripts and assumptions. The v0.12 numerical protocols below are retained and were rerun for this release. The source distributions include measured graph coordinates in [gia-traces.csv](../tools/reference/gia-traces.csv). They contain no copies of the papers. See the [physics protocols](literature.md) for the geometric and optical conventions.

## Numerical and photographic evidence

1. A number printed by the authors is a direct reference, subject to its rounding. Use the ten WLR comparisons and four angular light fractions for these checks.
2. A digitized ordinate is an estimate from the drawn line. It includes plotting, line width and registration errors. It can differ from a printed value at the same setting.
3. A colour class inferred from a compressed journal image has additional uncertainty from outlines, antialiasing and colour reproduction. Pixel agreement is a pattern check. It is not a probability of getting a physical diamond right.
4. The GIA and Sasián papers include actual photographs. Display luminance, saturation and classified source regions are image measurements. Their relationship to predicted energy, dispersion and perception depends on the experimental setup. See the [photographic checks](#photographic-checks).

### GIA weighted light return

[Hemphill et al., Gems & Gemology 34 (1998), Table 1 and Figs. 4–6](https://www.gia.edu/dam/jcr%3Abfcbe501-8614-43ad-9e2c-27d50d638499/Modeling-the-Appearance-of-the-Round-Brilliant-Cut-Diamond-An-Analysis-of-Brilliance.pdf)

Against ten printed values the unweighted mean absolute difference is **0.0010914 WLR**, maximum **0.0041465**. The 34° / 40.5° / 56% reference gives 0.282785 ± 0.000211 sampling SE at 524,288 paths. The text gives 0.283 and Fig. 5 labels it 0.282. In the separate convergence study, the 23° / 40.5° / 65% case reaches 0.284092 ± 0.000111 at 2,097,152 paths against 0.288. The gap is larger than sampling error. Material, geometry, spectral range, estimator and source rounding all warrant investigation.

| Fig. | Sweep | Samples along curve | MAE | RMSE | Largest absolute difference |
| --- | --- | ---: | ---: | ---: | ---: |
| 4 | Crown, 6–43° | 23 | 0.00396 | 0.00540 | 0.01550 |
| 5 | Pavilion, 38–43° | 15 | 0.00087 | 0.00098 | 0.00184 |
| 6 | Table, 50–74% | 15 | 0.00036 | 0.00043 | 0.00072 |

The trace at 25° in Fig. 4 reads about 0.296 while the example is labelled 0.299. GemTrace gives 0.29855. In Fig. 5 the sampled peak is 40.7° on the trace and 40.8° in the model. In Fig. 6 the maximum is broad around 55–56%. These are sampled positions. The evidence is weaker at very low crown angles.

### GIA dispersed coloured light return

[Reinitz et al., Gems & Gemology 37 (2001), Fig. 10](https://www.gia.edu/dam/migrated-assets/docs/doc1/modeling-the-appearance-of-the-round-brilliant-cut-diamond.pdf)

The angular streak estimator in [the methods](literature.md) uses a common visibility scale and a flux-dependent spot width. The four panels below were development targets. Divide each curve by its own value at the listed anchor. Errors exclude that point and use percentage points of the anchor. Raw values, indexed curves and signed residuals are in `curves.csv`.

| GIA panel | Anchor | Non-anchor points | v0.11 MAE | v0.12 MAE |
| --- | ---: | ---: | ---: | ---: |
| 10A crown | 34° | 18 | 10.29 | 4.43 |
| 10B pavilion | 40.5° | 16 | 6.51 | 5.54 |
| 10E lower halves | 75% | 10 | 18.37 | 1.87 |
| 10G culet | 0% | 5 | 8.27 | 8.07 |

Both the paper and the revised calculation peak at 85% sampled lower-half length. The predicted peak is shallow. From 85 to 95% the simulated drop is 5.68% against 6.40% read from the paper. The local rise near 38.5° pavilion is still missing. At a 20% culet, GIA loses 20.7% relative to a point, GemTrace only 4.7%. At a 2% culet the discrepancy is 1.13 pp.

The separate [Table 2 check](../tools/reference/gia-stones.csv) uses all 28 published proportion sets. Measured dimensions describe real stones. The reference WLR and DCLR columns are calculated. Use `3.58 × score / score(reference)` for each DCLR estimator, with no per-stone adjustment. WLR uses 131,072 paths. RD01’s 5.4868 mm diameter is inferred from 0.61 ct, the ideal mesh volume and 3.515 g/cm³. The other shapes use a comparison diameter of 6.5 mm. Neither scalar GIA test depends on uniform size in this lossless model.

| Table 2 target | Bias | MAE | RMSE | Pearson r |
| --- | ---: | ---: | ---: | ---: |
| WLR | −0.000160 | 0.000668 | 0.000791 | 0.9989 |
| DCLR v0.11 | +0.458 | 0.478 | 0.656 | 0.7960 |
| DCLR v0.12 | −0.072 | 0.118 | 0.133 | 0.9838 |

### A separate geometry test for Fig. 10G

After inspecting the culet discrepancy, we tested a second convention. Hold lower halves at 75% of the projected distance to the culet **vertex**. The effective length relative to the **centre** drops from 75% to 58.76% as the culet opens from 0% to 20%. The resulting mean error across five nonzero culets is **0.60 pp**, down from 8.07 pp with the published definition. At 20% culet the simulated decrease becomes 19.42%, versus 20.68% digitized. This joint variation accounts for much of the shape. It cannot identify GIA’s implementation. The original centre convention remains the reference.

Repeating all 28 Table 2 shapes and re-evaluating the reference with the alternative definition gives MAE 0.10856 for DCLR and 0.000639 for WLR. These small-culet cases do little to distinguish the conventions. The viewer labels the alternative as a sensitivity test. The centre and vertex controls coincide at zero culet and are checked against hand-converted geometries.

### Sasián angular spectrum and fire

[Sasián et al., Optical Engineering 46, 093604 (2007), Figs. 9, 19, 23, 27, 28, 37, 42–44, 48 and 50](https://www.whiteflash.com/articlefiles/AGS-Cut-Grading/Evaluation-of-Brilliance-Fire-and-Scintillation-in-Round-Brilliant-Gemstones.pdf) · [DOI](https://doi.org/10.1117/1.2769018)

The Fig. 9 middle, high, low and leakage fractions at 384 px are 68.72%, 20.22%, 5.77% and 5.30%. The paper gives 67%, 20.5%, 7.2% and 5.3%. Fig. 9 has 88.3% agreement inside 98% radius. Figs. 42–44 score 89.1%, 86.6% and 75.6%. The source colour is the nearest printed class by RGB distance. Excluding uncertain pixels at a distance over 60 raises scores and reduces coverage. Use the unfiltered numbers first.

For Fig. 19 use the full registered disk inside 98% radius and mask paths outside middle elevation. The nearest of four spread colours or grey supplies the source class. The gamut and line width of a printed diagram limit accuracy.

| Treatment | Forward agreement | Reverse agreement | Forward >6.4 mm | Reverse >6.4 mm |
| --- | ---: | ---: | ---: | ---: |
| Print | — | — | 17.27% | 9.52% |
| v0.11 endpoints | 58.08% | 83.08% | 7.99% | 10.84% |
| 519/521 nm, index ratio | 63.67% | 83.30% | 7.93% | 10.77% |
| 519/521 nm, Fig. 19 calibration | 85.44% | 84.11% | 18.57% | 13.33% |

A one-pixel horizontal or vertical shift including diagonals gives 77.92–85.44% forward agreement for the calibrated result. On pixels coloured in both maps the nominal result is 90.94%. The multiplier of 113 was selected using these maps. Small changes can move large virtual facets across the 6.4 mm boundary. Reverse top-bin area is less accurate than in v0.11.

Figs. 27 and 28 test transfer across 390 grid positions, including the reference geometry. Each printed disk is about 24 pixels across. Compare the fraction classified above 4.2 mm inside 90% radius. Pearson correlation rises from 0.780 to 0.820 forward and 0.872 to 0.884 reverse, but area MAE rises from 7.66 to 9.57 pp forward and 6.41 to 7.38 pp reverse. At 6.4 mm the forward correlation falls from 0.564 to 0.547. Antialiasing, coloured borders and print blur suppress narrow bright areas. This is an approximate transfer test. The full results include 80% and 95% masks.

## Photographic checks

- **GIA Fig. 1.** Match the ten diamond IDs to Table 2. Compare predicted WLR with mean Y after inverse sRGB transfer under diffuse illumination, then compare the DCLR proxy with brightness-weighted saturation under spot lighting. Inside 90% radius Spearman rank correlations are 0.685 and 0.612. The old DCLR proxy scores 0.697. Across masks spanning 80–95%, the WLR correlation ranges from 0.236 to 0.806 and revised DCLR ranges from 0.612 to 0.697. The authors selected stones to span a range of calculated scores. Lighting and photography are uncontrolled here. The ten pairs give exploratory evidence, with no absolute calibration. The [viewer data](../tools/reference/gia-photos.csv) are reproducible from the code and page raster.
- **Sasián Fig. 48.** Choose a surrogate by matching only the authors’ computed image (48b) across 390 ideal geometries at rotations 0° and 22.5°. The best approximate pattern is 30.5° crown, 41.7° pavilion, 0° rotation. Predict the photograph (48a) without refitting. Fixed four-colour palettes inside 95% radius yield 66.9% agreement, versus 61.7% always predicting middle and 79.8% comparing 48b to 48a. Macro recall is only 42.1%. The surrogate misses most low-angle regions. Its proportions do not identify the actual diamond.
- **Sasián Fig. 50.** Assume the reference brilliant and 50 mm lens. Measure brightness-weighted saturation as the sum of RGB channel ranges divided by the sum of RGB maxima, within 90% radius. At f/10, f/20, f/30 and f/40 the photographs give 6.0, 11.6, 19.6 and 28.1%. The 96 px, 64-point pupil calculation gives 39.2, 57.0, 62.0 and 63.2%. The trend agrees and the absolute predictions overshoot. Doubling pupil points changes each statistic by less than 0.2 pp. The alternate 35 and 85 mm assumptions still overshoot. The reported apertures do not specify the lens, exact hole pattern, stone cut, response curve or print transfer.

For a stronger test, measure a stone’s facet normals and proportions, the source spectrum and angular extent, magnification and actual entrance pupil. Keep camera position fixed. Save dark, flat and raw exposures with a neutral reference and use separate stones or angles for calibration and prediction. Compare linear brightness and chromaticity before tone mapping. A motion study also needs known rotation increments and temporal exposure.

## Replaying the comparisons

Run from the project root with the CPU binary built. These commands require only standard-library Python 3.10 or newer. The first supplies the seven plotted curves. The second includes all printed targets and the full 15 × 26 and 15 × 21 ASET matrices. The [matched study](validation-v0.12.0.md) adds the two optimized cuts and controls.

```bash
python3 tools/compare_figures.py --output results/figures --threads 4
python3 tools/reproduce.py --output results/papers --threads 4
python3 tools/verify_papers.py results/papers
python3 tools/validate_stones.py --output results/stones --threads 4
python3 tools/validate_stones.py --lower-reference vertex --output results/vertex --threads 4
python3 tools/check_culet.py --output results/figures --threads 4
python3 tools/compare_figures.py --output results/figures --read-only
```

### Optional raster audit

Use your own 144 dpi full-page rasters of the linked PDF editions. All page numbers here count from one, including the first page. The extraction code expects the original 1224 × 1584 pixel page layout. Independent JPEG encoders and page rasterizers can change colours and line centres.

- `GIA-1998-p14.jpg`, `GIA-1998-p15.jpg`, `GIA-1998-p16.jpg` and `GIA-2001-p14.jpg` provide the seven curves.
- `Sasian-p4.jpg`, `Sasian-p7.jpg`, `Sasian-p16.jpg` and `Sasian-p17.jpg` provide the six classified maps. The comparison document additionally uses pages 9 and 14 for the two full matrices, which are compared visually.

- Add `Sasian-p11.jpg` for the small fire matrices, `Sasian-p19.jpg` and `Sasian-p20.jpg` for the ASET and aperture photographs, plus `GIA-2001-p2.jpg` for the two ten-stone arrays.

The optional image checks require NumPy and Pillow. The last two commands also run new ray traces. Add `--read-only` to either to reuse saved models while repeating the image analysis.

```bash
python3 tools/digitize_figures.py reference-pages results/digitized.csv
python3 tools/figure_maps.py --pages reference-pages --papers results/papers --output results/figures
python3 tools/validate_maps.py --pages reference-pages --papers results/papers --output results/maps
python3 tools/compare_photos.py --pages reference-pages --papers results/papers --stones results/stones --output results/photo
```
