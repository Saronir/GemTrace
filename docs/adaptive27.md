# Adaptive finalist resampling

The v0.26.0 work results raised a practical question. Given a fixed optical simulation budget and eight already proposed Old European cuts (OECs), does concentrating additional rays on a few plausible winners yield a higher score on fresh random streams?

The validation suite races two selection policies on the same frozen pool. **Equal** divides the selection budget evenly. **Adaptive** successively halves the pool and spends the next increment only on survivors. This study measures the quality of a final decision conditional on a pool of designs. It does not search for new cuts.

## Which eight cuts?

Two anchors are original N2 at 56.94522299% lower halves and short N2 at 53.75%. The remaining six are the highest scoring candidates passing the limited v0.26.0 search audit within each start, combining both methods after deduplicating shared proposals. The source is the work run with seed 2601. Only the coordinates carry forward.

| Previous start | Previous candidate | Lower halves | Current name |
|---:|---|---:|---|
| 0 | oec-b0-p008 | 50.6528% | oec-p008 |
| 1 | oec-b1-p093 | 51.6829% | oec-b1-p093 |
| 2 | oec-b2-p002 | 52.1817% | oec-b2-p002 |
| 3 | oec-b3-p074 | 53.9221% | oec-b3-p074 |
| 4 | oec-b4-p096 | 54.8543% | oec-b4-p096 |
| 5 | oec-b5-p083 | 56.8228% | oec-b5-p083 |

The manifest stores the exact six-coordinate geometries in `anchors` and `adaptive.challengers`. The work run repeats the comparison in eight independent simulation blocks. A block changes the random streams, keeping the same pool. The earlier six starts determined the pool and cannot count as additional validation blocks.

## What counts as one repeat?

One repeat of a cut in the work profile uses studio, soft-window and stripbox lighting. Each light gives a three-pane rocking arc at 25° yaw and −8°, 0° and +8° tilt. A pane uses paired dispersive and nondispersive images at 24 × 24 pixels with 256 samples per pixel (spp). The field of view is 30° and the Gaussian full width at half maximum is 60 arcminutes. An arc also measures weighted light return (WLR) with 8,192 probes and forward dispersion on a 48-pixel side.

For one arc the objective vector is WLR, forward dispersion, scene fire and facet motion. The four scales are 0.25, 0.15, 0.010 and 0.10. Each repeat averages the arc scores equally over lights after the following transformation.

$$
u(x)=\tfrac14\sum_{j=1}^4\frac{x_j}{x_j+s_j}
$$

Every cut shares the path and wavelength seeds of the corresponding repeat, light, role and block. This common random number design makes score differences paired. New repeats use fresh path and wavelength seeds. Training and holdout use the same optics and sample count. Averaging scores estimates expected utility at this specific finite fidelity, including any nonlinear estimator bias. Pooling linear films before scoring would answer a different question.

## Selection policies

At each stage let the current leader be the active cut with the largest mean training score. For each challenger, subtract the leader's score within each common repeat. Let the sample mean and sample standard deviation of these paired differences be $\bar d$ and $s_d$ over $r$ repeats. Retain the leader and fill half of the active pool, including that leader, by descending priority

$$
A=\bar d+1.5\,s_d/\sqrt{r}.
$$

A positive priority gives an uncertain challenger another chance if room remains. Ties use larger mean utility, then ascending cut identifier. The multiplier 1.5 is a fixed exploration setting. This rule is a heuristic, with no asserted confidence coverage or guaranteed probability of selecting the best cut. In particular, the leader was itself selected from the same data. At every checkpoint the pick is the best observed mean among the active cuts. The final two-way decision uses the mean directly.

| Work checkpoint | Equal allocation | Adaptive allocation this stage | Repeats per surviving cut so far | Cumulative arcs per policy |
|---:|---|---|---:|---:|
| 1 | 4 repeats × 8 cuts | 4 repeats × 8 cuts | 4 | 96 |
| 2 | 4 more × 8 | 8 more × 4 | 12 | 192 |
| 3 | 4 more × 8 | 16 more × 2 | 28 | 288 |

At checkpoint 1 the picks must coincide. All later decisions use only the prefixes allowed by the respective policy. Neither policy uses the other policy's extra observations. Non-survivors stay out of the adaptive comparison. The experiment renders the union of both policies' selection captures once. It shares 192 of the 288 arcs per policy, so each work block needs 384 selection arcs.

## Holdout and uncertainty

Lock the six choices in a block before opening that block's independent holdout. Render every design with 12 fresh repeats under the same three lights. This takes another 288 arcs per work block.

- **Gain** is the held-out utility of the adaptive pick minus that of the equal pick. Positive values favour the adaptive policy. Identical picks give an exact zero paired difference.
- **Delta** is the held-out score minus short N2's score on the same repeats. This is the comparison to use when deciding whether to replace the incumbent.
- **Regret** is the best of the eight observed holdout means minus the chosen cut's holdout mean. Taking a maximum makes this finite reference optimistic. The ranking includes all eight candidates.
- **Audit pass** checks each held-out arc against the 68% return floor, 35% extinction ceiling and 2% windowing ceiling. Return and extinction use the arc means, and windowing uses the native worst sample. This diagnostic never changes a selected identity. A failed proxy remains in the tables. Use the separate angular audit before claiming directional feasibility.

The per-pick standard errors (SEs) use the paired standard deviation divided by the square root of the number of held-out repeats. The summary SE of gain uses the standard deviation of the eight block gains divided by √8. This second measure captures both the randomness of selection and the finite scoring bank. It is undefined with one smoke block. Checkpoints share histories. The two policy rows in each block and stage repeat the same gain and count only once. The principal comparison is the stage 3 summary. Earlier checkpoints diagnose the trajectory.

## Profiles and saved tables

| Profile | Blocks | Lights | Width | spp | Initial / held repeats | Unique arcs | Spectral paths |
|---|---:|---:|---:|---:|---:|---:|---:|
| smoke | 1 | 1 | 12 | 8 | 2 / 2 | 80 | 552,960 |
| pilot | 3 | 2 | 16 | 64 | 3 / 4 | 768 | 75,497,472 |
| work | 8 | 3 | 24 | 256 | 4 / 12 | 5,376 | 4,756,340,736 |

The camera budget excludes deterministic probes. The smoke profile checks end-to-end operation. The pilot and smoke profiles change optical resolution, sample count and lighting coverage.

| CSV | Contents |
|---|---|
| adaptive_summary | One row per checkpoint with block-level paired gain and SE, wins, ties, losses, mean regrets and proxy pass counts |
| adaptive | Both locked picks for each block and budget, selected utility, held-out score, rank, regret, paired comparisons and geometry |
| finalists | Independent held-out estimates and comparisons to short N2 for all eight geometries in each block |
| adaptive_trace | Every adaptive elimination decision, paired gaps, their SEs, priorities, leader and retained set |
| adaptive_records | One row per unique optical capture with acquisition role, light, repeat, seeds, cache key, four objectives, utility and gate measurements |
