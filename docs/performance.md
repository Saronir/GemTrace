# Optical measurements

For diffuse weighted return, the point-source fire reconstruction and primary virtual facets, see [literature methods](literature.md). These experiments use different illumination and normalization from the scene metrics below.

With `--frames` or `--lights`, most metrics are equal-weight means across panes. The [rocking guide](rocking.md) defines adjacent-facet motion and explains the central view, extreme values, observer cone and sensitivity output. [Validation results](validation-v0.9.0.md) include a multi-angle OEC and modern brilliant comparison.

Start the viewer, set the stone, light and filters, open **Measure**, then choose **Measure cut**. Measurements have their own quality control. The default camera uses 89.9° elevation and the selected yaw. Current view follows both orbit angles. Choose a map to save its PNG or save the full JSON record. A change to the controls marks existing results as stale.

```bash
./build/gemtrace analyze --cut emerald --material sapphire --light soft-window \
    --background light --width 96 --spp 64 --max-depth 192 --probe-nm 550 \
    --tilt 8 --turn 10 --output renders/local/sapphire.json
```

The CLI also accepts a validated convex OBJ, custom material and source CSVs, and the render backend controls. Use beauty mode and whole packets of eight paths. The CLI defaults to 96 square, 64 spp, a depth cap of 192 and 89.9° elevation, with other renderer defaults unchanged. The viewer raises the depth limit to at least 192. Analysis writes JSON, a beauty PNG, a cyan direct-window PNG and a return PNG. Add `--linear` for the base linear PFM. In JSON, `statistics` describes the base render and `performance` counts all spectral passes. The directional probes are counted separately.

## Matched UV comparison

With [N3 fluorescence](fluorescence.md), an additional pass sets only UV power to zero. Analysis writes `-uv-off.png` and `-emission.png` as well as the combined image, and stores comparisons in `performance.fluorescence`. The difference is taken in linear light before display conversion. Extra visible extinction remains in both images and the directional probe. The probe excludes emitted light. The UV lamp stays fixed when rotating the visible rig or freezing visible dispersion.

## Spectral metrics

The three standard passes use the requested renderer, optical model, source, physical dimensions, filters and same per-pixel seed. The two comparison passes rotate the light about +Y and freeze refractive indices at 550 nm, respectively. Unchanged passes are reused. We invert the renderer's linear sRGB transform before exposure, tone mapping or clipping. We include a pixel only if all four corners hit the convex silhouette. This keeps the background out, with a small resolution-dependent erosion of the edge.

- **Brightness** is the mean relative CIE Y. Unit white uniform illumination gives approximately one on a clear lossless stone. Bright sources can exceed one.
- **Contrast** uses (P90 − P10)/(P90 + P10) of Y with zero-based percentile indices floor(p × (N − 1)). **Extinction** is the fraction with Y at most 10% of the stone mean. A black frame has zero contrast and full extinction.
- **Colour** is the distance in CIE 1976 u′v′ from the illuminant white to the chromaticity of the mean XYZ. This is a colourfulness proxy, sensitive to the illuminant and filters.
- **Fire** uses the mean per-pixel u′v′ distance between dispersive and frozen renders, weighted by the lesser Y of each pair to suppress near-black noise. Zero dispersion gives zero fire. This comparison separates dispersion from ordinary body colour.
- **Scintillation** uses sum(abs(Y₁ − Y₂))/sum(Y₁ + Y₂) under the specified light rotation. It is a two-position light-motion proxy. Uniform and dark-field setups are rotationally invariant. Chromaticity and difference measures with zero signal return zero.

## Directional reference

Each pixel gets four subrays by default. The `--probe-grid` option selects 2, 4 or 8 samples along each pixel axis in the same perspective camera. The [optimizer](optimization.md) doubles the grid on each axis during confirmation. The probe uses CPU double, scalar Fresnel factors, the ordinary-index approximation, current absorption and dispersion scales, and no polarizers. This remains a consistent reference even when the spectral passes use HIP or uniaxial optics.

- First reflection (blue) is measured separately. The transmitted ray loses energy by Beer–Lambert absorption. At each internal boundary the transmitted fraction escapes the convex stone and the reflected fraction continues. Upper escapes (green, Y direction ≥ 0) are reported as internal return. Lower escapes (red) are leakage. The sum of both, first reflection, absorption and unresolved weight is one per hit. Residuals include the depth limit and the 1e−9 weight cutoff. This is a view-conditioned directional balance, independent of actual source intensity.
- A cyan sample refracts out downward on its first internal encounter. The fraction is geometric and unweighted by transmitted power. The denominator is all projected hits or just the flat +Y table hits. A hidden or absent table reports null. Other exits, including those following internal reflections, do not count as direct window.
- The separate sweep uses 89.9° elevation plus four views at 90° minus the chosen tilt, spaced 90° in yaw from the requested azimuth. Worst window is the maximum whole-stone fraction over those five views.

All camera views use auto-framing. Fix resolution, field of view, sampling, light, material and orientation when comparing cuts. Check residuals, depth stops, seed sensitivity and quality convergence. These are comparative model diagnostics. They do not establish a grading scale, actual rough retention, manufacturing tolerances or the appearance of an individual stone.

## Single-view maps

Use **Maps** or the following command for a dense return map without the spectral passes and five-view tilt sweep.

```bash
./build/gemtrace maps --cut old-european --culet .12 --yaw 33 --elevation -22 \
    --width 1024 --probe-grid 8 --probe-nm 550 --output renders/local/oec.json
```

The command produces four PNGs and a JSON report. The colours are encoded in sRGB after linear subpixel averaging.

| Output | Meaning |
| --- | --- |
| `oec-return.png` | Red for leakage, green for upper internal return, blue for first reflection |
| `oec-window.png` | Cyan for direct windowing, grey for table and other facets |
| `oec-aset.png` | Red for mid, green for low and blue for high source elevations, including first reflections |
| `oec-pride.png` | Artistic trans flag lighting on the traced facets |

All four maps share the same rays. A grid of 8 is 8 × 8 subpixels. At 1024 × 1024 this gives 67,108,864 primary rays. The viewer supports square images up to 2048 px. The CLI accepts 12 to 4096 pixels per dimension. Height defaults to width. The grid may be 1, 2, 4, 8 or 16 per axis. Doubling either the grid or both dimensions quadruples the ray count. Defaults are 512 square, a 4 × 4 grid, 550 nm and a depth limit of 192. Use `--threads` to control CPU workers. Maps does not use spectral `--spp` or require HIP.

The return and window outputs use the same scalar path as Measure at equal geometry, probe wavelength, camera, absorption, dispersion, depth and grid. The N3 option contributes only its passive visible extinction. The scalar model uses the ordinary index approximation for crystals. It excludes polarization filters and emission. The pride layer uses a five-band palette based on projected height, with strip reflections and colour shifts from escaping ray directions. It is a design treatment independent of spectral radiance, physical colour predictions and optimizer scores.
