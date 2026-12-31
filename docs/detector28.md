# Fixed-exposure scintillation and detector arrays

## The question to settle

At a fixed ray budget, does a different use of the detector lower repeat-to-repeat variation while preserving the flash statistic? The earlier study found 44% more onsets after the last cadence doubling and just 3.5% more simultaneous complete tracks. That motivates following both quantities on the *same* movie. This study also measures how much variation originates in the linear image before any flash threshold is applied.

Two symmetric 6.5 mm Old European cuts share the same table, crown, culet and girdle. Original N2 has 56.94522299% lower halves and a 39.373725662° pavilion. The challenger has 53.75% lower halves and a 39.573725662° pavilion. The detector study holds these designs fixed. It does not pick a new geometry based on the observed flashes.

## Acquisition and budget

| Profile | Output side | Internally doubled side | Finest step | Knots | Blocks | Lights | Captures | Spectral paths |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| smoke | 12 | 24 | 2° | 5 | 2 | 1 | 80 | 1,658,880 |
| pilot | 24 | 48 | 0.25° | 33 | 3 | 1 | 792 | 65,691,648 |
| work | 40 | 80 | 0.015625° | 513 | 4 | 2 | 32,832 | 7,564,492,800 |

All designs use studio illumination. Work adds stripboxes. Every movie traverses positive tilt 8.125° through 16.125° at 25° yaw over one second. This one-sided interval includes the two previously observed frame spikes. The cuts and seeds differ from those original frames. The endpoint restriction buys an additional cadence doubling while retaining a 40-pixel output. The shorter window also changes the flash baseline and censoring. Make convergence comparisons within this run. Smoke and pilot check the acquisition and scoring machinery. Neither resolves short flashes.

Each block is independent across repeats. One stream of camera and wavelength seeds is held fixed over angles and shared between the two designs, separately for each light and acquisition channel. The standard continuation policy is fixed throughout this experiment. One GemTrace capture costs six films, covering dispersive and frozen-index transport at three panes. Measurements use positive-tilt dispersive linear luminance, denoted $Y$. A path count includes all six films, even when only one enters the statistic.

## Three equal-cost allocations

For output side $n$, each allocation spends $32n^2$ spectral paths per film at each knot. The field is 30° and the on-axis Gaussian point spread function has 60 arcminutes full width at half maximum. The renderer blurs the complete linear film, including its background, before applying the geometric mask.

| Method | Input | Operation |
|---|---|---|
| native | One $n^2$ detector at 32 samples per pixel | Track flashes on the exposed detector. |
| array | Two registered $n^2$ detectors at 16 samples per pixel each | Independently sample the same view, average linear luminance, then track. |
| score | Reuse both array channels | Track each independently and average their two scores. |
| binned | One $(2n)^2$ detector at 8 samples per pixel | Average each group of four subpixels onto the original footprint. |
| saturated | Reuse native | Limit the exposed readout to linear $Y=4$ before flash detection. |
| fine_saturated | Reuse fine | Limit each exposed site to the same $Y=4$ before averaging four neighbours. |

The array is a colocated Monte Carlo model. It has neither parallax nor a physical beamsplitter. No extra photons or wider aperture are assumed. If each independent estimate at $N$ paths has variance $v/N$, an equal-weight pair at $N/2$ paths each has variance $v/N$ as well. Any real advantage at fixed paths needs a measurement. Array versus score isolates the nonlinear consequence of pooling, using identical rays on both sides. The two brightness calculations must agree to numerical precision. Two 16-sample sets can stratify wavelengths differently from one 32-sample set. The native versus twin comparison therefore tests an allocation, with no isolated hardware effect. Native versus binned also changes the spatial quadrature and discretization of the optical blur.

The saturation setting is a deliberately hypothetical dynamic-range stress test in renderer units. An actual full-well model would need measured gain, exposure calibration and electron capacity. The same cap in area-normalized luminance assumes capacity proportional to sensitive area. One bright fine site can exceed its capacity even when the mean of all four sites is safely below the cap. A cap can reduce variance simply by discarding light. Compare the clipped fraction and the brightness shift before interpreting any change in apparent stability. No clipping enters the search, the linear comparison arms or the transport analysis.

## Fixed temporal integration

Let $h$ be the finest angular spacing and $w=(8°/\mathrm{s})(1/256\,\mathrm{s})=1/32°$ the exposure width. A centered box applied to the piecewise-linear movie gives

$$
\bar Y_j=Y_j+\frac{w}{8h}(Y_{j-1}-2Y_j+Y_{j+1}),\qquad 0<w\leq2h.
$$

The two sweep endpoints are extended with constant luminance. At work resolution the three weights are $1/4,1/2,1/4$. Centres are spaced as tightly as 1/512 s, so adjacent finest exposures overlap. This is a sliding box calculation on a simulated trajectory. Each coarser step through 4° decimates the same exposed sequence by a power of two, keeping both endpoints. All readouts use the intersection of visible support at each sample. A missing neighbour or fine subpixel removes the corresponding cell for all methods. Missing cells never contribute an artificial zero.

The [tracking definition](flashes.md) uses $Y>2\mu$ and pixel-level Michelson contrast at least 0.20 relative to that pixel's lower 20th percentile. The angular mean $\mu$ and lower percentile are recomputed on each decimated film. Detection uses 26-neighbour connectivity in space and time and discards isolated single samples. This leaves thresholds, connectivity and boundary effects as possible sources of changes in count.

## Read the evidence

- **detector.csv** gives one row per cut, light, method and angular step. The rate counts observed beginnings per second. Load is the sum of uncensored track durations divided by the sweep duration. It estimates the mean number of simultaneous complete tracks and can exceed one. It is zero if no tracks are complete. The mean duration in milliseconds is missing in that case. In the score arm both component durations must exist for a block's duration to count. The duration_blocks column reports coverage. Compute load in each movie before aggregation.
- **detector_pairs.csv** gives differences of block means. Every method is compared with native. Array is also compared with score using exactly the same detector pair. The fine saturation arm has an additional paired comparison with binned. Read the reference column before selecting rows. Common blocks do not imply all methods shared the same individual rays.
- **detector_samples.csv** retains individual block results, including the two separate component summaries on each score row. Support is the fraction of all output space-time cells visible. Clipped is the fraction of visible output cells whose signal was reduced by the cap. For the fine layout, any affected child can reduce the output cell.
- **detector_frames.csv** maps raw input frames to their stored capture keys, channel, seeds, geometry name, angle, width and actual samples per pixel. The full local cache allows replay. The compact review archive contains tables only.

The suffix _sd denotes sample standard deviation across independent movie blocks. Pixel SD is the square root of the mean across-block sample variance of linear $Y$ over common visible space-time samples. It is undefined for the score arm because that arm has no single image. The saturation arm instead measures the readout after clipping. Each refinement column uses this level's statistic minus the statistic at twice its step, paired within a block. The coarsest level has no such comparator. The standard error of a paired mean difference is the sample standard deviation of those differences divided by the square root of the number of blocks. Frames and tracks are correlated. Four work blocks give only a preliminary estimate of uncertainty.

Start with the two finest unsaturated levels, separately for each light. Compare the paired change in onset rate with the change in load. Check whether reducing pixel variation also reduces the variation of those scores. A low standard deviation combined with a persistent mean shift is a reason to investigate the estimator. Before promoting a metric into cut selection, replicate the observed ordering on independent seeds and angular intervals with a declared decision tolerance. Predictions of visual salience require matched measurements.
