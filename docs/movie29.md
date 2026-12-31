# Do simultaneous flashes stabilize as the angular step shrinks?

In the v0.28.0 work archive, halving the native movie's step from 1/32° to 1/64° increased mean detected onsets from 101.125/s to 131.625/s. Mean duration decreased from 42.82 to 32.49 ms, while the mean number of simultaneous complete flashes changed from 3.671 to 3.714. These pooled means suggest a cancellation. They give little evidence about its consistency across individual scenes or about sensitivity to the detector.

The primary v0.29.0 comparison uses the **inside** movie, native sensor, continued total internal reflection, and the 2× threshold. Compare steps 1/64° and 1/32° separately in each of the four cut–light cells. Examine the adjacent coarser levels too. This test asks whether the small change in the mean number of simultaneous complete tracks survives fresh seeds, a different tilt range and a locked calibration. Compare the paired difference in Steep versus N2 at each level to check order reversals. Flash statistics remain separate from the three-pane facet motion term in the optimizer.

## Acquisition

Both frozen cuts rock at 8° per second and 25° yaw. The **inside** path runs from 0.25° through 7.75°, within the earlier audit angles. The **stress** path runs from 8.625° through 16.125°. It covers the scene in which rare path spikes occurred and extends past the earlier light return specification. Each sweep spans 7.5° in 0.9375 seconds. This comparison uses separate seeds in the two domains. The wider arc has no effect on the inside result.

| Profile | Output side | Finest step | Frames | Independent blocks per cell | Lights | Captures | Spectral paths |
|---|---:|---:|---:|---:|---:|---:|---:|
| smoke | 12 | 1.25° | 7 | 2 | 1 | 168 | 4,644,864 |
| pilot | 20 | 1/8° | 61 | 3 | 1 | 2,196 | 168,652,800 |
| overnight | 32 | 1/64° | 481 | 6 | 2 | 69,264 | 13,617,856,512 |

All profiles use studio light. Overnight adds stripboxes. For each frame, GemTrace generates three dispersive and three frozen-index films. Only the positive tilt dispersive pane contributes to this analysis. Each method uses the same number of primary paths. Surface intersections, hence runtime, can differ. The field is 30° and detector blur has a 60 arcminute full width at half maximum. These are numerical detectors with no saturation.

| Method | Sampling per frame and pane | Interpretation |
|---|---|---|
| standard | One $n\times n$ sensor at 32 samples per pixel | Baseline renderer. |
| keep-tir | Same layout, 32 samples per pixel | Continue paths through total internal reflection (TIR). |
| binned | $2n\times2n$ at 8 samples per pixel, averaged to $n\times n$ | Keep TIR continuation and vary the spatial quadrature. |

Both native methods share random seeds across poses and cuts within a block. The binned detector uses independent seeds shared across poses and cuts. Thus the native contrast compares transport policies at the same starting seeds. The binned contrast also changes spatial blur discretization and wavelength sampling. Changing output resolution from v0.28.0's 40 to 32 makes the larger experiment practical and precludes attributing cross-version differences to a single cause.

## What stays fixed when cadence changes?

Each sensor integrates a centered 1/256 s box exposure over the finest piecewise-linear movie, with endpoints held constant. At angular speed $v$, the exposure width is $w=v/256=1/32^\circ$. For finest step $h$, the exposed signal is

$$
\bar Y_i=Y_i+\frac{w}{8h}\left(Y_{i-1}-2Y_i+Y_{i+1}\right).
$$

Overnight, this gives weights $(1/4,1/2,1/4)$. The binned sensor averages the four exposed subpixels for each output site. Each method then uses the intersection of the three valid masks per frame. Missing pixels are excluded. No interpolation across missing sites is used. Each coarser step decimates the same exposed sequence by powers of two, retaining both endpoints, through 1/2° overnight.

The [flash tracker](flashes.md) declares a voxel active when

$$
Y_{ip}>k\mu,\qquad \frac{Y_{ip}-q_p}{Y_{ip}+q_p}\ge 0.20.
$$

Here $\mu$ is the angular mean of per-frame visible means and $q_p$ the lower 20th percentile at site $p$. Zero denominators have zero contrast. Both thresholds are calibrated once **per exposed movie** at its finest cadence, using $k=2$ as primary with 1.5 and 2.5 as sensitivity checks. Every subset then uses the same calibration. A secondary 2× control recalibrates on each subset as in v0.28.0, which separates cadence-dependent threshold drift from changes in temporal connectivity. A fixed calibration still depends on the simulated movie and differs across sensors and geometries.

The tracker joins 26-connected active voxels, drops single voxels and flags tracks censored by missing support or an endpoint. Observed onsets count tracks with an observed start. Complete tracks have both ends observed. For sweep duration $T$,

$$
L=\frac{1}{T}\sum_{j\in\mathrm{complete}}\tau_j,\qquad
R=\frac{N_{\mathrm{onset}}}{T},\qquad
\bar\tau=\frac{1}{N_{\mathrm{complete}}}\sum_{j\in\mathrm{complete}}\tau_j.
$$

$L$ estimates mean simultaneous complete tracks and may exceed one. $L=0$ with no complete tracks and $\bar\tau$ is then missing. Using $R\bar\tau$ can overcount when tracks are right-censored. A track splitting into shorter segments can increase $R$ while preserving $L$. Changes in support and endpoint censoring can change both statistics.

## Reading the output

- **movie.csv** gives means per cut, domain, light, method, threshold and step. The load field is $L$, rate_hz is $R$, and duration_ms is $1000\bar\tau$. Each refinement is the current step minus twice that step within each block. A positive load_refine means more simultaneous complete tracks at the finer step. Coarsest levels have no refinement comparator.
- **movie_pairs.csv** uses Steep minus N2 for each endpoint at matched seeds. Inspect both the sign and the scale of load_delta against load_se.
- **movie_controls.csv** compares the method to the indicated reference in the same block. For reference adaptive, the difference is fixed minus recalibrated detection at the same 2× threshold, exactly zero at the finest cadence.
- **movie_samples.csv** contains single movie block results, including support, baseline, peak area, intensity, contrast, censoring counts and the adaptive endpoints. **movie_frames.csv** links every frame to its seed pair, transport policy, surface hits and stored capture. Its brightness is measured before temporal integration and common masking.

An _se suffix denotes a standard error across independent blocks. For a difference, take the sample standard deviation of within-block differences divided by the square root of the number of valid pairs. The _n fields report that number. A duration requires at least one complete track on each side of a contrast. A single valid pair has no standard error. Each sweep shares seeds and the finest exposures overlap, so frames, flash tracks and decimated subsets are correlated.

Six blocks per cell supply an uncertainty estimate, with limited power to establish equivalence. A small mean change or an interval spanning zero alone cannot establish convergence. Check whether the finer steps preserve both absolute values and cut ordering at a prespecified practical tolerance, including threshold and detector sensitivity. The finest cadence remains a finite numerical approximation. A perceptual interpretation requires separate evidence.
