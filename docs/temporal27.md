# Temporal convergence and sampling phase

The 0.26.0 sweep still found more flashes at its finest angular step. In 0.27.0 the Temporal study asks how much of the count depends on observation cadence, where the first frame lands, spectral noise and exposure. The result is specific to the assumed optics and measurement rule. It does not establish a human perceptual threshold.

## Locked work protocol

P008, N2 at 53.75% lower halves, original N2 and Round 40 each receive the studio and stripbox lighting rigs. The temporal detector has a 30° field and a Gaussian point spread function with 60 arcminutes full width at half maximum. A 40 × 40 detector keeps the two-phase acquisition within the work budget. The 0.26.0 film had 48 × 48 pixels. Use the 0.125° rows of this new run for like-for-like comparisons with its finer steps. Comparing releases directly would change spatial resolution as well as cadence.

| Profile | Cuts | Lights | Side | Samples per pixel | Finest step | Captures | Spectral paths |
|---|---:|---:|---:|---:|---:|---:|---:|
| smoke | 2 | 1 | 12 | 8, 16 | 2° | 160 | 1,658,880 |
| pilot | 3 | 1 | 24 | 16, 32 | 0.25° | 1,656 | 137,355,264 |
| work | 4 | 2 | 40 | 16, 64 | 0.03125° | 33,280 | 12,779,520,000 |

Smoke includes P008 and shortened N2. Pilot adds original N2. Both use the studio rig. Every capture computes a three-pane arc and two optical films per pane. The study retains the instantaneous positive-tilt dispersive luminance and physical facet labels for scoring. Always use the same pane at 25° yaw to avoid a mirror change near the pole.

## Sampling and shutter

A sweep spans 16° at constant 8°/s. It therefore lasts two seconds. For step h, the frame centres in degrees are

$$
a_j = 0.125 + (j + p)h,\qquad j=0,\ldots,16/h,\quad p\in\{0, 1/2\}.
$$

The work steps double from 0.03125° through 8°. Phase zero has 513, 257, 129, 65, 33, 17, 9, 5 and 3 frames in order. The second phase shifts each centre by half a frame and preserves the same number of frames. Its angular endpoints therefore move too. At the coarsest step it covers 4.125° to 20.125°. Differences between phases can reflect changes in angular support or boundary censoring as well as missing a flash. Phase zero gives a nested, fixed-endpoint comparison. The code captures each distinct angle once within each cut, light, spectral budget and random replicate. Extra endpoint and exposure samples bring the work lattice to 1,040 distinct angles.

The instantaneous movie and one with a 1/256 s box exposure share those same rendered samples. The time width stays fixed as the frame spacing changes. Let Δ denote the profile's finest angular step, ω the rotation rate, and T the shutter time. Integrating a piecewise-linear interpolant between neighbouring fine-grid samples yields

$$
\bar Y(a)=Y(a)+\frac{\omega T}{8\Delta}\{Y(a-\Delta)+Y(a+\Delta)-2Y(a)\}.
$$

The shutter width ωT must fit within Δ. The measurement uses linear luminance, holds endpoints constant and masks pixels lacking support during exposure. A coarse series still uses fine neighbours. In particular, a long frame interval does not imply a correspondingly long shutter. The interpolation assumes linear changes within a fine step. Sub-step flashes remain unresolved.

The [flash tracking rules](flashes.md) use twice the mean luminance and at least 0.20 local contrast. Tracking recomputes the baseline and connectivity on each sampled movie. A count difference can arise from changed connectivity, visibility, threshold crossing or angular sampling. No exposure or algorithmic correction establishes the true event count without a separate reference.

## Stationary controls

Two independent Monte Carlo streams provide two replicate trajectories per lighting rig. Each stream uses common random numbers across angles, cuts and spectral budgets. Changing sample count can change the packet pattern, so shared seeds do not imply nested paths. For a common physical facet, compare the linear facet luminances at both views with weights equal to the lesser visible pixel count. The change D is the weighted sum of absolute differences divided by the weighted sum of both luminances. A dark pair has zero change.

| Column | First input | Second input |
|---|---|---|
| motion | Stream A, pose j | A, pose j+1 |
| shared_stationary | A, pose j | A, same pose j |
| independent_motion | A, pose j | B, pose j+1 |
| stationary | A, pose j | B, same pose j |

The second repeat swaps A and B. Average over the same starting poses in each comparison. The shared stationary identity is exactly zero by construction and tests the reduction. The independent stationary value samples finite-ray variation. Compare shared with shared and independent with independent. Subtracting the independent control from the shared motion would mix random-number couplings. Even the matched differences involve a nonlinear statistic. They do not yield an unbiased estimate of latent motion or quantify false flash onsets.

Only the flash metrics use shutter integration. Facet-motion diagnostics are instantaneous because integrating facet labels through a changing silhouette would mix different surfaces. Their identical values in the two exposure rows are intentional.

## Reading and replaying the outputs

- **temporal.csv** averages four sequences per cut, light, sample budget, step and exposure. The two phases and two replicate streams are crossed. The mean rate counts observed onsets per second. The phase span compares the two phase means after averaging replicates. The repeat span compares the replicate means after averaging phases. Neither span is a confidence interval.
- **temporal_samples.csv** retains each sequence separately. The phase field is a fraction of one frame, not degrees. Duration excludes censored tracks. The short fraction is the share of complete tracks spanning at most two frame intervals. If a sequence has no complete track, duration and short fraction are missing. The corresponding summary averages available series equally, records their count in duration_series, and sums the event counts.
- **temporal_frames.csv** links every acquisition to its immutable capture key and both seeds. Adjacent steps reuse data. Different spectral budgets, time steps, phases and cuts share random numbers within one light and replicate.
- **films.csv** indexes the phase-zero instantaneous sequences at the finest step. Each NPZ under **films/** carries the linear luminance, frame-centre angles and a JSON detector description. These are simulations. The full results directory is needed for camera comparison and replay. The small review archive contains the inventory and summary tables.

Use the two finest spacings to assess the residual change in rates, durations and complete-event counts. Inspect the phase span at both budgets and check the fraction of short events before drawing a conclusion about convergence. A single step or a low phase span cannot exclude unresolved structure between frames.
