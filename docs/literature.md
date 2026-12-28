# Diamond optics in the literature

The [experimental study](validation-v0.13.0.md) adds a separate face-up camera method. Run `build/gemtrace literature --profile gia --method camera --width 96 --camera-grid 3 --camera-nm 550 --hood 15 --output results/view.json` for the angular basis. The default `--method all` still runs the three original protocols.

The **Literature** workspace runs three experiments with a clear, polished diamond in air. Use **GIA reference** or **Sasián · Tolkowsky** to populate the published proportions. **Refined OEC** and **Refined brilliant** use the two finalists from the [repeated search](validation-v0.12.0.md). Click **Run benchmarks**. The top row is independent of tilt. Play or scrub the views to change the angular maps and the dispersion table. Download the complete JSON, the per-view CSV or individual PNG maps.

## Reproduce a single test

Build with `make -j"$(nproc)"` from the repository root. The same commands work with the HIP executable. The reference calculations always use CPU double precision. GemTrace uses its built-in, wavelength-dependent diamond index. Illumination, polarizers, exposure, fluorescence and the scene observer cone are excluded from the controls for these protocols.

```bash
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset paper-oec

./build/gemtrace literature --profile gia --method wlr \
    --samples 524288 --output results/reference.json
./build/gemtrace literature --profile gia --method dclr \
    --lower-half .85 --width 512 --output results/streaks.json
./build/gemtrace literature --profile sasian --method sasian \
    --frames 7 --tilt 15 --width 384 --output results/tolkowsky.json
./build/gemtrace literature --profile native --cut old-european \
    --table .475 --crown 41.75 --pavilion 40.5 --culet .02 --lower-half .60 \
    --frames 7 --axes 2 --yaw 25 --tilt 8 --samples 524288 --width 256 \
    --output results/refined.json
```

`--method all` is the default. For numerical tables, `--images off` suppresses PNG files. Use `--threads` for CPU workers. `--seed` and `--samples` affect only weighted light return. `--width` controls the square angular maps and the streak visualization, from 12 to 1024. The streak score is independent of map resolution. For face-up maps use one frame and one axis. For tilt, choose 3–21 odd frames per axis, one or two axes and a half-range of 0.1–30°. The second axis is 90° from the first. The central view is counted once per axis.

### Geometry

| CLI profile | Table | Crown | Pavilion | Culet | Lower halves | Star | Girdle faces |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gia` | 56% | 34° | 40.5° | 0.5% | 75% | 50% | 64 |
| `sasian` | 53% | 34.5° | 40.7° | Point | 80% | 50% | 64 |
| `native` | Current round or OEC | Current | Current | Current | Current | Derived | 16 |

The default diameter is 6.5 mm with 3% girdle thickness at the mains. Ratios are fractions on the CLI. The two paper profiles use the same construction, with different starting proportions. Changing the viewer’s geometry selector keeps the editable sidebar proportions. Use the named buttons to reset them. The native profile preserves the original renderer and optimizer mesh. For fixed dimensions, the OEC and round labels share the same brilliant facet topology.

The paper mesh intersects the brilliant planes with a regular 64-sided vertical girdle. This produces scalloped crown and pavilion edges. The star tip is measured radially from the midpoint of the table edge to the girdle. Lower-half length is the projected fraction of a radius measured inward from the girdle. CLI paper stars span 20–90% and lower halves extend to 95%, subject to a realizable convex cut with no overlap at the culet. Native lower halves stop at 90%. The JSON stores actual geometry, including derived stars. Dimensions and girdle details for Sasián are reconstruction choices where no complete mesh was supplied.

### Culet measurement sensitivity

Hemphill et al. (1998, Box A) measure lower halves from girdle to culet centre in projection. GemTrace keeps this definition by default and in the native optimizer. The optional `literature --lower-reference vertex` works with the `gia` and `sasian` paper geometries. This experiment holds the fraction of the shorter distance to the culet vertex fixed, moving the lower tips as the culet opens.

```bash
for ref in center vertex; do
  ./build/gemtrace literature --profile gia --method dclr --lower-half .75 \
    --culet .20 --lower-reference "$ref" --output "results/culet-$ref.json"
done
```

Given culet width ratio `q` measured flat-to-flat, the radial line through a lower tip intersects the octagon at radius `q / cos(π/8)` in units of girdle radius. The effective centre-referenced length is `lower_input × (1 − q / cos(π/8))`. For vertex studies the literature record stores `lower_input` and `lower_reference`. The geometry record always uses the effective centre length. At a pointed culet both conventions coincide. See [the comparison](figures.md) for the exploratory result.

## Weighted light return (WLR)

[Hemphill et al., Gems & Gemology 34 (1998), Box A and Table 4](https://www.gia.edu/dam/jcr%3Abfcbe501-8614-43ad-9e2c-27d50d638499/Modeling-the-Appearance-of-the-Round-Brilliant-Cut-Diamond-An-Analysis-of-Brilliance.pdf) model a diffuse white hemisphere. The quantity of interest is upward crown flux after internal transport, weighted by the squared cosine of exit angle to the table normal, divided by incident crown flux.

1. Sample crown triangles proportional to surface area and the local hemisphere by the cosine law. Reject sources below the global horizon. Sample points uniformly on the accepted triangle.
2. Draw wavelengths proportional to D65 power times the CIE photopic response, at 1 nm spacing over GemTrace’s 380–780 nm range. The original paper covers 360–830 nm.
3. Start unpolarized. Rotate the Stokes basis at each hit, propagate polarized Fresnel reflection, including phase in total internal reflection, and tally each transmitted branch. Keep first-surface reflection in a separate glare budget.
4. Accumulate `sum(exit_energy × cos² θ) / samples`. Stop a path when its remaining intensity reaches 0.0005 or after 256 internal hits. The report includes the unresolved residual. Glare, unweighted upward crown escape, other escape and residual sum to one.

Eight independently shifted six-dimensional Halton sequences give eight estimates. The standard error is their sample standard deviation divided by √8. The sample count must be a multiple of eight between 256 and 16,777,216. This uncertainty excludes index, geometry, spectral truncation and model error. **Measure → Return** uses a separate 550 nm probe from the viewer. Its value cannot be substituted for WLR.

## Point-source fire and the DCLR proxy

[Reinitz et al., Gems & Gemology 37 (2001), pp. 182–186 and Fig. 10](https://www.gia.edu/dam/migrated-assets/docs/doc1/modeling-the-appearance-of-the-round-brilliant-cut-diamond.pdf) use a distant overhead point source, producing rays parallel to the table normal. GemTrace follows 41 wavelengths from 380 to 780 nm. It clips each parallel beam’s footprint against the next facet boundaries and splits flux by intercepted area. The dihedral symmetries of the cut restore all sixteen half-sectors. Grouping by the complete ordered sequence of physical faces associates colours on the same virtual facet. Spectral gaps break a streak.

For spot flux `I` under photopic D65 weighting, let `v = 3000 I / Iref` and `s = v² / (1 + v²)`. The fixed exposure `Iref = 0.00958788813359828` is the peak for the GIA reference geometry. A C++ test checks it against a fresh calculation. For a connected streak:

1. Sum each angular segment in radians times `sqrt((Ia + Ib)/(2 Iref))`. This assumes equivalent circular spot diameters at constant irradiance. It approximates width without tracing the footprint of the source.
2. Multiply that area estimate by the sum of `s cos² θ` over the streak. Sum over streaks to obtain `dclr_proxy`. The reported value has a GemTrace-specific scale.
3. For comparison, `legacy_proxy` keeps the v0.11 unit width and each stone’s own peak. The independent `arc_integral` trapezoid diagnostic is unchanged. The model choices used Fig. 10 during development. The [28-stone check](figures.md) scales each proxy once by 3.58 divided by its own reference value.

The paper leaves the exact visibility and area calculations ambiguous. The beam budget includes first reflections, escape and residual. Truncation limits are 256 faces, intensity below 0.0005 or beam flux below 10⁻⁸. `-vfi.png` uses a maximum-channel projection for display. None of the scores rely on its pixels. **Measure** uses a different scene-fire test based on paired renders.

### A finite screen and camera

```bash
./build/gemtrace literature --profile gia --method dclr --spots on --output results/lamp.json
./build/gemtrace literature --profile sasian --method sasian --width 96 --lens-mm 50 \
    --pupil-samples 64 --output results/lens.json
```

`--spots on` adds a separate 2920 K blackbody approximation to GIA’s lamp. For each facet path, select its photopically brightest wavelength and intersect the outgoing ray from the flux-weighted exit centroid with a 203 mm radius dome. The CSV includes peaks within 3000:1 of the brightest lamp spot. This optional calculation has no effect on the D65 score. Parallel incident rays, ideal symmetry and peak positions alone cannot reconstruct an exact photograph.

The optional pinhole experiment approximates Sasián Figs. 49–50. Use 4–256 equal-area sunflower samples in a pupil of radius `lens_mm / (2 f-number)`, at 250 mm above the table. A ray from each pupil point focuses on the chief ray’s crown hit. Follow 17 wavelengths from 400 to 720 nm in 20 nm steps independently, transmitting at the first possible exit, with unpolarized Fresnel factors. A 250 mm source hemisphere supplies D65 through 0.8° holes on rings about 2° apart at elevations 45–75°. Exposure is averaged over the pupil. Add 0.02 neutral linear RGB inside the stone and display in sRGB. The default assumes 50 mm and accepts 20–120 mm. Each of the four images uses the map width capped at 144 pixels. Aperture, pitch, lens, stone geometry, focus and background assumptions are documented in [the figure comparison](figures.md). Lens aberrations, diffraction, sensor processing and printing are unmodelled.

## Primary light paths, dispersion and scans

[Sasián et al., Optical Engineering 46, 093604 (2007)](https://doi.org/10.1117/1.2769018) describe a finite observer, angular spectrum, dispersion maps and localized source scans. See the [paper](https://www.whiteflash.com/articlefiles/AGS-Cut-Grading/Evaluation-of-Brilliance-Fire-and-Scintillation-in-Round-Brilliant-Gemstones.pdf), particularly Figs. 9, 19–23 and 33–44. The Tolkowsky case here uses P40.7° as in the cutter-line intersection and the authors’ final selection. A sentence in the matrix description gives P41.7°.

The eye is 250 mm above the table face-up. It orbits the girdle centre during tilt. The camera basis stays continuous as it crosses zero. For each pixel centre inside the projected stone, trace the first transmitted path at 519 nm (550 nm in legacy mode), reflecting at internal boundaries until escape is possible. Each hit has equal area weight. A ray still trapped at 8,192 hits is marked unresolved and coloured magenta.

| Product | What it records |
| --- | --- |
| Primary ASET | Source elevation above the observer-relative horizon. Green covers 0–45°, red 45–75°, blue 75–90°. Below the horizon is grey leakage. Exact 45° and 75° boundaries enter the higher band. |
| Forward dispersion | Return from the primary source along the reciprocal line. Measure the partner displacement at the eye plane. |
| Reverse dispersion | Start at the eye. Measure chord distance between the two intersections with the 250 mm source sphere. |
| Radial scan | A 60° azimuth sector in the red region, split into six 5° elevation rings. |
| Azimuth scan | The same region divided into six 10° wedges. |

Appendix C motivates a narrow pair. Trace the 519 nm primary ray and a 521 nm partner on the same incident line in both directions. Require agreement of finite face IDs and the reflection or transmission events. A changed path, early exit or failed transmission is unpaired. Displacement includes lateral walk at the exit. Bin boundaries at 2.0, 4.2 and 6.4 mm belong to the lower bin. Each distribution plus unpaired, leakage and unresolved area sums to one.

| `--spread-model` in Literature | Scaling convention |
| --- | --- |
| `figure` (default) | Multiply both separations by 113, calibrated to the printed Tolkowsky maps. The optimizer also uses this value. |
| `index` | Use (n420 − n620) / (n519 − n521) = 108.856624. This choice uses only the index law. Both new modes include `index_forward` and `index_reverse` in the output. |
| `legacy` | Replay 420 and 620 nm on the original sequence of face normals. Use 250 mm times the chord between exit directions. |

The paper does not supply the numerical multiplier. A sweep of candidate factors from 100 to about 116 against both Fig. 19 panels guided the choice of 113 on a broad agreement plateau. The calibrated comparison is an in-sample result. The mask for the printed figure keeps only middle elevation paths. The native optimizer and raw dispersion maps include all upward elevation bands.

Scan fractions use the full projected stone as denominator. The radial and azimuth fractions have identical sums. These maps indicate which virtual facets can respond to a moving source. They do not count perceived flashes. For observed changes between rendered views, see [facet motion](rocking.md). The **Maps** workspace uses split-ray energy weighting with independent camera and probe settings. Neither map is a laboratory grading report.

## Paper figures

The [plot comparison](figures.md) separates printed reference numbers, digitized traces and raster classifications. The native optimizer reuses WLR and the full projected area of the highest forward bin. For a Fig. 37 column, select **21** frames, **30°** half-arc and **one** axis in Literature after loading the Tolkowsky reference.

## Study output

See [the release validation](validation-v0.12.0.md) for full commands. The scripts generate comparison tables and maps for selected published examples. They cover primary refraction and two cutter lines, with numerical checks on the published reference values. Higher-order refraction maps, binocular perception, the authors’ human observations, exhaustive GIA parameter searches and proprietary cut grades are outside this reconstruction.
