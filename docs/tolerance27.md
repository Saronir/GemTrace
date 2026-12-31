# Manufacturing tolerance and local cut selection

A nominal optimum may lie so close to the minimum return limit that small cutting deviations change the decision. The tolerance study asks how often a manufactured variant would satisfy all three constraints **under a specified simulation model**. It compares a design chosen for its nominal utility with one chosen for its ability to retain utility and pass the constraints after perturbation.

## What moves

The study uses three 6.5 mm Old European cut (OEC) diamonds. P008 has 50.65280776% lower halves. The other two are N2 at 53.75% and its original 56.94522299% setting. The work profile also tests six neighbours of each. Each neighbour moves one coordinate from its parent, giving 21 nominal designs in total. These are discrete local choices. Independently of those design moves, every simulated cutting draw can change **all six** coordinates.

| Coordinate | Nominal design move | Maximum absolute cutting error |
| --- | ---: | ---: |
| Table ratio | Fixed | 0.5 percentage points |
| Crown angle | ±0.2° | 0.2° |
| Pavilion angle | ±0.2° | 0.2° |
| Culet ratio | Fixed | 0.5 percentage points |
| Lower-half length | ±1 percentage point | 0.5 percentage points |
| Girdle thickness | Fixed | 0.5 percentage points |

The error bounds adopt the existing GemTrace design tolerances. For example, a lower-half target of 53.75% spans 53.25% to 54.25% in the perturbation model. An individual cutting draw adds one independent uniform offset per coordinate, rounded to ten decimals in ratio or degree units. Every candidate receives the same offset vector for that draw. The three lights and all viewing directions see the same perturbed stone.

These bounds are research assumptions. No factory distribution was measured. The model preserves facet symmetry and diameter. It excludes individual facet misalignment, correlated shop errors, diameter error and polishing losses. A measured production yield would require a calibrated error model and physical observations.

## Acquisition

| Profile | Designs | Random draws, train + audit | Lights | Detector | Score / guard spp | Probes per axis | Captures | Spectral paths |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Smoke | 9 | 2 + 3 | 1 | 12 | 8 / 8 | 24 | 189 | 1,306,368 |
| Pilot | 15 | 4 + 8 | 2 | 16 | 32 / 16 | 64 | 1,680 | 51,609,600 |
| Work | 21 | 12 + 32 | 3 | 24 | 192 / 64 | 96 | 11,592 | 3,845,947,392 |

Each stage includes one exact nominal control per design in addition to the random draws. The pilot adds pavilion edits to the smoke profile's lower-half edits. Work also adds crown edits. The ordered lighting list is studio, soft-window and stripboxes. The optical field is 30° with a Gaussian blur of 60 arcminutes full width at half maximum. The counts include both dispersive and frozen-dispersion paths in three panes per capture. Direction probes and literature calculations cost extra.

For each lighting rig the study scores the full 25° yaw, ±8° rocking arc. The work profile uses 8,192 weighted light return samples and a 48-pixel forward dispersion grid. Constraints apply to all three scoring panes, plus the positive-tilt panes of these targeted guard views.

| Yaw | Tilt | Reason |
| ---: | ---: | --- |
| 10° | 2° | P008 marginal return |
| 12.5° | 0.1° | Short N2 marginal return |
| 22.5° | 8° | Oblique windowing check, pilot and work only |

An observation passes when every tested pane under every light has return ≥68%, extinction ≤35% and direct windowing ≤2%. These gates use finite grid and spectral observations. At 96 probes per axis this is a screening estimate. Even the work profile can misclassify a near-limit stone. Use the separate adaptive 95-view experiment to confirm a candidate before interpreting its margins.

## Decision and independent check

The four score components are weighted light return (WLR), forward dispersion, scene fire and facet motion. For each light the score is the arithmetic mean of the four transformed values $x_j/(x_j+s_j)$ with scales $s=(0.25,0.15,0.010,0.10)$. The draw score is the mean over lights. Guard views affect eligibility only.

1. Compute each exact nominal score. Exclude any candidate failing its nominal gates from both training choices. If none pass, both choices are left empty.
2. The nominal rule chooses the highest nominal utility.
3. The robust rule chooses the highest lower Wilson bound on the perturbed pass fraction. Break ties by the mean score among the worst $\lceil 0.2n\rceil$ draws, then by mean score across all draws. Both rules break any remaining ties by design name. The nominal control is excluded from those draw statistics. Failed draws retain their scores.
4. Lock both identities, then measure all candidates on new offsets and new path and wavelength seeds. Report whether the locked choices remain feasible and how their pass fractions and utilities change. A failed choice stays visible. No audit row is used to replace it.

All designs in a given stage, draw, pose and lighting rig share path and wavelength streams. The training and audit stages have disjoint stream keys. This allows paired differences against the nominal pick within each stage. For draw-level differences $d_i$, the reported standard error of their average is the sample standard deviation divided by $\sqrt n$. A zero observed difference on every draw gives zero sample standard error but cannot rule out rare failures.

For $k$ passes in $n$ random draws let $p=k/n$ and $z=1.95996$. The approximate 95% Wilson interval is

$$
\frac{p+z^2/(2n)\ \pm\ z\sqrt{p(1-p)/n+z^2/(4n^2)}}{1+z^2/n}.
$$

Equal draw counts make the lower bound monotone in the number of passes. It expresses limited precision rather than changing the order between unequal counts. Even 32/32 gives a lower bound near 89.3%. The interval is pointwise and conditional on these optics, error bounds and numerical settings. Ranking on training data introduces selection bias. The fresh audit is the appropriate place to assess the two locked choices. Differences across perturbations mix sensitivity to cutting errors with spectral sampling noise.

## Output tables

- **tolerance.csv** has one row for every design and stage. Geometry is the nominal six-vector in the order shown above, using fractions and degrees. The score, tail, extreme values, failure counts and Wilson bounds describe perturbed stones. A draw can fail several metrics. The two pick flags identify the original training choices even in the audit. A single design can carry both flags. Yield and score deltas use that stage's perturbed nominal-pick observations as the reference. Empty deltas indicate that no training design passed its nominal gates.
- **tolerance_draws.csv** contains every offset, actual geometry, utility and failure reason. Draw 0 is the nominal control. To compare designs, pair on stage and draw.
- **tolerance_records.csv** contains the capture key, illumination, view, role, samples per pixel (spp), seed pair and gate values for every arc. The objective vector and score are present only for scoring arcs. The retained gate values take the least favourable pane for each metric independently.
