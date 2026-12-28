# Experimental optics · GemTrace 0.13.0

**What can we check physically?** Published measurements support the refractive indices of the new 6H preset. Photographs let us test relative brightness, spot positions and the direction of colour change. The missing source maps, facet scans, raw files and camera response limit conclusions about absolute radiance and individual stones. This release uses published observations. No new physical specimens were measured.

## Getting started

```bash
make -j"$(nproc)"
python3 tools/viewer.py --port 0 --preset experiments
```

The local viewer uses the standard library. [Viewer controls](viewer.md#optical-experiments) include photo registration, new camera traces and CSV export. The first panel starts on a conspicuous mismatch, RD22. The interactive comparisons draw on [bench.json](../tools/reference/bench.json), which includes preview images, numerical predictions and measurement summaries. The rise or fall of the live profile has no effect on the saved validation statistics.

To trace the whole experiment from the supplied measurement tables, install NumPy, SciPy and Pillow in a Python 3.10+ environment. This step also regenerates the standalone HTML.

```bash
python3 tools/experiment.py --binary build/gemtrace --threads 2 \
  --output results/experiment --html results/experiments.html
python3 tools/experiment.py --read-only --output results/experiment
```

The second command recalculates the summaries in the output directory from the stored rays and images. It skips transport. Keep an untouched copy of an archive if you want to check its original checksums later. The study reads the same executable used by the viewer. The source tree includes the summary for instant use, so the viewer needs no research packages.

## Face-up brightness

[Reinitz et al., Gems & Gemology 37 (2001), Table 2 and Figs. 1, 9 and 17](https://www.gia.edu/dam/migrated-assets/docs/doc1/modeling-the-appearance-of-the-round-brilliant-cut-diamond.pdf) provide measured proportions, calculated WLR and DCLR, and photographs. We use the measured proportions as inputs, with idealized symmetric facets. The 28 observations here are [Fig. 17 profiles](../tools/reference/gia-plate.csv), independent of the published numerical scores. RD28 is absent and RD29 is present.

We estimated each girdle by eye on the 144 dpi page. We assume sRGB, invert its transfer curve and compute relative Y using 0.2126, 0.7152 and 0.0722 for red, green and blue. Each stone contributes nine mean values from non-overlapping annuli of width 10% of its radius. The outermost 10% is excluded to reduce background contamination. Profiles weight the nine rings equally. Disk Y weights them by their areas, proportional to 1, 3, …, 17. The experiment uses image values on a 0–1 scale.

### Camera basis

```bash
build/gemtrace literature --profile gia --method camera --width 96 --threads 2 \
  --table .54 --crown 34.3 --pavilion 40.6 --star .538 --girdle .029 --culet .0091 \
  --lower-half .81 --camera-nm 550 --camera-grid 3 --hood 15 --output results/rd01.json
```

Rays start on axis 250 mm above the table. A 96 × 96 image spans 1.04 girdle diameters at the girdle plane. A regular 3 × 3 subpixel grid gives 82,944 camera samples per view. We set diameter to 6.5 mm for all 28 and use a single 550 nm proxy. The CLI supports 12–512 pixels, 1–8 samples per axis, 380–780 nm and lens half-angles from 0–45°. The interactive trace fixes 96 pixels and allows 1–4 samples per axis.

Reciprocity lets us compute the four angular contributions in one pass. They include the first surface reflection and the polarized transmitted branches from the clear diamond. A continuing ray stops at a remaining weight of 0.000001 or 256 internal interactions. The unresolved weight is reported separately. The highest mean residual among the 28 cameras is 0.000122 after rounding up.

| Camera column | Incoming illumination by polar angle from the upward axis |
| --- | --- |
| hood | 0° to the lens half-angle, nominally 15° |
| sky | Lens edge to 60° |
| horizon | 60° to 90° |
| ground | Lower hemisphere |

The JSON contains mean fractions and total pixel coverage. The row-major `-basis.csv` includes coverage, four unit-radiance responses and residual at each pixel. Their sum including the residual must agree with coverage to within 1e−9. The `-camera.png` preview uses white sky and horizon with a dark lens and ground. The research fit uses the CSV at full precision.

### Calibration and prediction

The ten IDs in [Fig. 1](../tools/reference/gia-photos.csv) define the calibration set. We use only Fig. 17 luminance for this fit. Nonnegative least squares fits four common levels to 90 calibration rings, yielding 0.28566, 0.37014, 0.43423 and 0.20909. The other 18 identities supply 162 test rings in the same photograph. This is a retrospective split by stone within one scene. The coefficients incorporate the exposure and possible stray light. They are effective parameters, with no direct physical measurement of source radiance.

| Frozen prediction | Mean absolute ring error | Mean absolute disk error | Mean disk bias | Spearman rank |
| --- | ---: | ---: | ---: | ---: |
| Average calibration profile | 0.05168 | 0.02528 | −0.01338 | Undefined |
| Open sky with one fitted scale of 0.51465 | 0.06272 | 0.02633 | −0.00593 | 0.356 |
| Four lighting levels | 0.04836 | 0.02481 | −0.01056 | 0.218 |

The profile error falls by 6.42% against the mean profile. The difference is small for whole disks. The open-sky prediction ranks stones better than the four-level fit. The four-level model compresses the brightness range and misses the dark centre of RD22. None of these results justifies selecting a diamond by simulated brightness alone.

Paired resampling of the 18 stones, 10,000 times with seed 271, gives a 95% percentile interval of 0.00033–0.00655 on the ring error improvement of 0.00332. This conditions on calibration and masks. Shifting all photo centres horizontally or vertically, or changing all radii by two pixels, gives ranks of 0.141–0.267 with frozen weights. A 5 × 5 grid on RD01, RD22 and RD27 changes their mean absolute profile by at most 0.000235. Changing wavelength to 450 or 650 nm changes it by up to 0.00622. See `annuli.csv`, `plate.csv`, `sensitivity.csv` and `controls.csv`.

## Dome flares

The top of GIA Fig. 9 photographs a 0.61 ct stone in a 40.6 cm diameter dome. The lower drawing is the authors’ numerical result. We infer RD01 from its mass and assume a 5.4868 mm diameter. Neither the ID nor this exact diameter is established by the caption. The model uses the recorded RD01 proportions and the existing 2920 K flare calculation.

A Gaussian blur of 1.1 pixels precedes a 7 × 7 local maximum filter. Thresholds on 8-bit means are 7 in the photograph and 22 in the inverted drawing. We mask the central source and page edges. There are 113 photo peaks. We select up to 100 bright, visible predictions with a shared crop. The printed diagram supplies a scale of 438 pixels per radian by comparing two phases over 250–650 in steps of 2 at a 6 pixel tolerance. Its best F1 is 0.298. We transfer this scale to the projected coordinates of the finite dome and estimate roll (−6.75°) using only the inner 100 pixels of the photo. That transfer is approximate.

Assignment maximizes unique pairs then minimizes distance, independently at each tolerance. At 8 pixels the outer region has **24 pairs from 68 observations and 82 predictions**, with 29.3% precision, 35.3% recall and 0.320 F1. The mean matched gap is 5.05 pixels. Only eight pairs survive a four-pixel tolerance. At 12 pixels there are 37. Across 90 rotations at 8 pixels, mean F1 is 0.202 and maximum F1 is 0.329. The rotation sweep includes nearby poses and the fitted roll. Treat it as a sensitivity check. Retrospective choices of masks, peak count and tolerance prevent a claim of independent validation. See [extracted peaks](../tools/reference/gia-flares.csv), `registration.csv`, `matches.csv` and `rotations.csv`.

## Prism measurements

[Powell, NASA TN D-6635 (1972)](https://ntrs.nasa.gov/citations/19720008039) concerns 2H SiC and also reports 6H measurements and fits. The new **moissanite-6h** material uses only the 6H equations. With wavelength in nanometres and u = 1/λ², it uses

```text
n_o = 2.5617 + 27210 u +  923500000 u²
n_e = 2.6001 + 26940 u + 1477300000 u²
```

```bash
build/gemtrace spectrum --material moissanite-6h --birefringence uniaxial \
  --wavelengths 435.8,546.1,589,650.9 --output results/6h.csv
python3 tools/viewer.py --port 0 --preset tungsten-6h
```

The [reference table](../tools/reference/prism.csv) separates measurement sources. Powell’s seven measured pairs in Table III evaluate the fit itself. The other ten in-range pairs are four attributed to Thibault and six to [Shaffer (1971), Table I](https://doi.org/10.1364/AO.10.001034), tabulated alongside Powell’s results. The two studies each have a 589 nm row. The comparison includes both and weights every principal value equally. Shaffer’s 691 nm pair is reported as extrapolation. The equations extend beyond their measured interval of 435.8–650.9 nm for rendering, with zero absorption assumed. They apply to the 6H polytype.

| Mean absolute error | Original moissanite | 6H preset |
| --- | ---: | ---: |
| Powell, 14 fitted index values | 0.004155 | 0.000148 |
| Other studies, 20 in-range values | 0.003802 | 0.000707 |
| Other studies, ten differences between the indices | 0.002118 | 0.000510 |
| 691 nm, two extrapolated values | 0.003626 | 0.001231 |

The phase-index error decreases by 81.4% on the other studies. Birefringence is a derived difference and is excluded from the principal-index average. Six visible lines from [Edwards and Ochoa (1981), Table 1, reference 2](https://doi.org/10.1364/JOSA.71.000607) give a mean signed error of −0.002024 for the existing diamond curve. These visible numbers were compiled from earlier work. Their new infrared measurements do not overlap the renderer’s range. See `dispersion.csv` and `index-errors.csv`.

The tungsten control uses four **simulations**. Compare diamond, 6H with its ordinary index alone, 6H uniaxial and the original uniaxial preset under CIE A. The two 6H renders isolate ray splitting. They test an appearance mechanism, with no empirical claim about scattering or metal content. The viewer defaults to 512 × 512, 512 samples per pixel and −3.2 EV for this preset. The results archive includes `lamp/render.sh` for the exact 320 × 256, 768 samples per pixel and −3.25 EV comparison. Each of the four controlled runs recorded 62,914,560 paths with zero depth terminations and zero medium errors.

## Aperture photographs

[Sasián et al. (2007), Fig. 50](https://doi.org/10.1117/1.2769018) shows real photographs. We use the inner 90% of the radius and value-weighted HSV saturation in displayed RGB. The model uses a 50 mm lens surrogate with 64 pupil samples, a perforated dome and 96 × 96 pixels. Measured values are [stored separately](../tools/reference/sasian-aperture.csv).

| f-number | Photograph | Raw model | Fitted gain | Linear baseline |
| ---: | ---: | ---: | ---: | ---: |
| 10 | 6.0% | 39.2% | 14.2% | 6.0% |
| 20 | 11.6% | 57.0% | 20.7% | 13.4% |
| 30 | 19.6% | 62.0% | 22.5% | 20.7% |
| 40 | 28.1% | 63.2% | 23.0% | 28.1% |

A single least-squares gain of 0.36353 fit at f/10 and f/40 leaves 6.05 percentage points mean absolute error at f/20 and f/30. A straight line through the two observed endpoints misses by 1.47 points. The model captures the direction but saturates too early. This is a retrospective test since the full sequence was visible in v0.12. See `apertures.csv` and the earlier [camera sensitivity analysis](figures.md#photographic-checks).

## Reproduction and release checks

The source package contains extracted values and computed models. To redigitize, supply the full original 144 dpi pages (1224 × 1584), counted from one. Use `GIA-2001-p12.jpg`, `GIA-2001-p21.jpg` and `Sasian-p20.jpg` in `reference-pages`. Different rasterizers and JPEG settings can change marginal peaks.

```bash
python3 tools/digitize_experiments.py reference-pages results/measurements
make test
python3 tests/test_viewer.py --binary build/gemtrace
python3 tests/test_experiments.py --binary build/gemtrace
# With Playwright and Chromium installed
python3 tests/test_viewer_browser.py --binary build/gemtrace
python3 tests/test_experiments_browser.py --binary build/gemtrace
```

- The [numerical comparisons](figures.md) were regenerated, including 106 GIA curve samples, the Table 2 and vertex-convention checks, 932 primary views and 4,632 maps audited by the paper verifier. Printed WLR mean absolute error was 0.0010914. The [previous OEC comparison](validation-v0.12.0.md) remains the latest optimization run. Research profile scores do not enter the optimizer.
- All 18 CPU tests passed with Make and CMake/CTest. The 67 viewer and CLI tests, seven experimental checks, four existing Playwright scenarios and the new offline, live, local-photo and tungsten checks passed. The new page was checked at widths 320, 390, 560 and 1320. Reloading the saved experiment reproduced the same JSON.
- AddressSanitizer and UndefinedBehaviorSanitizer exercised seven CPU paths including the camera, aperture series and uniaxial 6H render. Five legacy studies matched v0.12 after removing version and timing fields. Three fixed-seed PNG and PFM pairs matched byte for byte.
- The HIP build targets gfx1201 and passed host tests and automatic CPU fallback. Native HIP execution skipped with exit 77 because no GPU was exposed. See [installation](installation.md) for the native gate.
