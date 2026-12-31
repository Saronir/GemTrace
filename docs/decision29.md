# Does the estimator change which cut we would choose?

The fourth v0.29 study compares **Steep** with **original N2**, the two designs chosen before the previous audit. It never proposes, tunes or queues a third design. Changes to the six dimensions represent cutting error. The primary comparison asks how often changing the order of pooling and the treatment of total internal reflection changes a decision relative to a common, independent, finite spectral reference.

## Selection and measurements

The overnight profile uses these settings. Smoke and pilot use smaller values registered in the manifest for pipeline testing.

- Each of 64 fresh independent draws perturbs all six dimensions using the same offsets for both cuts. Independently uniform half-widths are 0.2° for crown and pavilion, and 0.5 percentage points for table, culet, lower halves and girdle. These assumptions provide a controlled test and need factory data for yield claims.
- A separate set of 16 new draws tests the two signs of each absolute pavilion error. Both signs share the other five errors and both random seeds for corresponding films. The paired change measures the effect of a steeper versus shallower error at the same magnitude. The 32 resulting perturbations stay outside the primary analysis.
- The v0.28 scoring arc uses a yaw of 25° and tilts of −8°, approximately 0° and +8°. The negative tilt maps to yaw −155° at positive tilt. Face-up uses 0.1°. Additional guard poses at yaw/tilt 10°/2°, 12.5°/0.1° and 22.5°/8° contribute only their positive pane to the constraints. Each uses studio, soft-window and stripboxes lighting.
- At each pose both designs receive the same 96 × 96 coarse grid and a new 192 × 192 centered geometric check at 550 nm. A view needs at least 68% directional return, at most 2% windowing and at most 35% extinction under every rig. If the fine-grid result is within the absolute coarse-to-fine change of the geometric gate, or within 0.05 percentage points for return or 0.01 for windowing, the corresponding gate stays unresolved. Any resolved failure rejects the cut. Otherwise any unresolved geometric gate prevents acceptance. Extinction uses a spectral point estimate and can change with the estimator.
- There are 23,040 three-view captures tracing 8,663,334,912 spectral paths and 1,152 separate fine grids at 42,467,328 positions in total. This sparse test does not certify all tilts or a continuous field of view.

## Five readings from shared films

For each lighting rig and design, the trial uses four 48 samples-per-pixel (spp) scoring films and four 16 spp films per guard, separately for standard roulette and continued total internal reflection (TIR). The policies share path and wavelength seeds. The same underlying trial captures produce both reductions below.

1. **Pool**. Average each pixel's linear dispersive and frozen-index XYZ channels, then evaluate scene fire, facet motion and extinction. Apply utility once to the resulting objectives for that light.
2. **Score**. Evaluate the complete utility on each film, then average the four utilities. For the gate, average each pane's four extinction fractions before taking the worst across lights.

The common **reference** pools two new independent films with 1,024 spp each for the scoring arc and 256 spp each per guard. One film uses each policy. The two halves are also scored separately. Their disagreement indicates finite target instability, including possible policy effects. All trials use 24 × 24 films, a 30° field, and a Gaussian response with 60 arcminutes full width at half maximum.

Within a draw and light, one shared literature-optics calculation supplies weighted light return (WLR, 8,192 samples) and forward dispersion (48 across). It runs with the first reference capture, and those objectives remain fixed across reductions. Independent reference streams apply to the scene films. This comparison is conditional on the common optics estimates and geometric grids. Policies use equal path budgets and may differ in surface interactions.

For each light the objective vector consists of WLR, forward dispersion, scene fire and three-view facet motion. For each objective value x with its scale k, the contribution is x / (x + k). Utility averages these contributions with scales 0.25, 0.15, 0.010 and 0.10, then averages over rigs. Facet motion keeps its v0.28 definition. The separate movie study tests a candidate alternative measurement.

## Reading the tables

- **decision.csv** summarizes only independent draws. Positive utility and return gaps favour Steep. The utility gap includes failed draws. `return_gap` uses each design's worst fine-grid return, while `face_gap` restricts the minimum to the two near-face-up poses. Multiply by 100 for percentage points. Return values should agree across methods.
- A pair containing an unresolved cut is labelled unresolved. Two failed cuts yield neither. A sole passing cut wins. If both pass, an absolute utility gap of at most 0.001 is a practical tie. This preselected engineering band has no perceptual calibration. Outside the band, the higher utility wins.
- `disagreements` counts every difference from the pooled reference label. `reversals` counts only direct winner swaps. `gate_flips` counts draws where either cut's status changes, even if the pair label stays fixed. `rmse` measures root mean square error of the utility gap. `half_changes` counts disagreements between the two individual reference halves. The reference's comparison with itself has zero error by construction.
- `disagreement_delta` is a fraction relative to standard roulette with separate scoring. Negative values mean fewer disagreements. Its `delta_lo` and `delta_hi` interval uses the paired differences in disagreement indicators. For inference compare trial rows only. Bootstrap intervals use the 2.5 and 97.5 percentiles of 10,000 resamples of whole draws, retaining all lighting, cuts and paired policies. Degenerate intervals, especially for rare events, provide no guarantee of zero risk. These intervals describe variability across the assumed joint distribution of cutting error and random streams.
- **pavilion.csv** uses only the sign diagnostic, resampling entire mirror pairs. `return_delta` is the mean worst-return change from negative to positive error. Pass counts use the pooled reference.
- **decision_pairs.csv** and **decision_draws.csv** include all paired outcomes and the single reference halves. **decision_records.csv** links each capture to the raw inventory via `key`, with native values for every piece and a pooled summary on piece zero. **probes.csv** stores fine-grid results. Verification regenerates all summaries from the cached linear films and checks the measurement inventory.

A useful estimator should reduce decision error against a target whose own selection is sufficiently repeatable. If the reference halves often disagree, increase the independent reference budget before changing the geometry search.
