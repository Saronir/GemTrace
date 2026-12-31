# Joint pavilion and lower-half experiment

**Question.** At a fixed Old European cut (OEC) crown, can a slightly steeper pavilion preserve the utility of short lower halves while increasing the chance of passing the optical gates after cutting errors? Compare the locked robust pick with the locked nominal pick and report short N2, original N2 and the steeper short N2 as reference points. A combination that looks favourable only after reading the audit is a hypothesis for a new run.

## Fixed design space

All nominal stones are symmetric 6.5 mm diamonds. Table ratio 0.4801612494, crown angle 40.2167372818°, culet ratio 0.0398499953 and girdle ratio 0.03 are held at their N2 values. The work profile evaluates every combination of four lower-half lengths (52.5%, 53.75%, 55%, 56.94522299%) and four pavilion angles (39.373725662°, 39.473725662°, 39.573725662°, 39.673725662°). Crossing the two axes lets a pavilion effect depend on lower-half length. Exhaustive evaluation at these 16 points eliminates search-start dependence **within this discrete grid**. No inference follows about other crown angles, materials or untested points between grid nodes.

| Identifier | Lower halves | Pavilion | Role |
| --- | ---: | ---: | --- |
| oec-5375 | 53.75% | 39.373725662° | Short N2 |
| oec-steep | 53.75% | 39.573725662° | Prior exploratory challenger |
| oec-n2 | 56.94522299% | 39.373725662° | Original N2 |

Other names abbreviate the lower-half percentage and pavilion increment. Use the six-coordinate geometry vector in the tables for exact replay. In the smoke profile, only these two lengths and two angles are crossed. Pilot adds the 55% length and the +0.1° pavilion increment. P093 is outside this fixed N2 family. Its separate directional audit does not enter this search.

## Paired simulation

The optical detector spans 30° and has a Gaussian blur with 60 arcminutes full width at half maximum. The cuts use the standard transport policy. This keeps the choice of transport policy in the separate variance experiment from changing the optimization question.

| Profile | Designs | Training + audit offsets | Lights | Side | Score / guard samples per pixel | Captures | Spectral paths |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Smoke | 4 | 2 + 3 | 1 | 12 | 32 / 16 | 56 | 1,161,216 |
| Pilot | 9 | 4 + 8 | 2 | 16 | 32 / 16 | 1,008 | 30,965,760 |
| Work | 16 | 12 + 32 | 3 | 24 | 192 / 64 | 8,832 | 2,930,245,632 |

Each stage includes a separate nominal control, draw zero, excluded from the perturbed sample. Lighting is the indicated prefix of studio, soft-window and stripboxes. Every design receives the same six-coordinate offset vector within each stage and draw. The two angles vary independently and uniformly by up to ±0.2°. Table, culet, girdle and lower halves each vary independently and uniformly by up to ±0.5 percentage points. Errors are rounded to ten decimals in renderer coordinates. All six coordinates may vary in an individual perturbed stone even though just two vary across nominal designs. These are research assumptions about errors, with no empirical factory calibration.

For a given stage, draw, pose and light, all candidates use the same random-number and wavelength seeds. Training and audit use different seeds and offsets. No audit observations enter the choices. Geometric queries at identical control poses are deterministic and are reused across lights and stages.

Each scoring arc covers 25° yaw with −8°, central face-up and +8° views. The negative pose uses the equivalent −155° yaw, +8° tilt. Face-up is represented by a 0.1° tilt. Additional guard poses at yaw and tilt (10°, 2°), (12.5°, 0.1°) and (22.5°, 8°) contribute only their positive panes to the constraints. Smoke uses only the first guard. The path count includes both dispersive and frozen-index films for all three panes of a capture. Directional probes and literature optics add work.

For each light, utility is the arithmetic mean of four values $x/(x+s)$ for weighted light return, forward dispersion, scene fire and facet motion. Their respective scales are 0.25, 0.15, 0.010 and 0.10. Average across lights before comparing draws. Weighted light return is separate from the eligibility test of directional return. The score includes failed and unresolved draws.

## Geometric refinement and decision

Each pose must meet directional return ≥68%, direct windowing ≤2% and extinction ≤35% under every tested light. The starting centered probe density per axis is 24, 64 or 96 for smoke, pilot or work. Probe positions are deterministic, so adding spectral paths cannot move a geometric classification.

1. If the initial return lies within 0.75 percentage points of the floor **on either side**, or windowing lies within 0.25 percentage points of the ceiling, rerun both geometric measures at twice the density per axis using a 550 nm directional trace.
2. At the doubled grid, compare each distance to the relevant gate with the greater of the last absolute change and a guard band of 0.05 percentage points for return or 0.01 for windowing. If either distance is at or below its bound, measure both again at four times the initial density.
3. Apply the same last-step rule to the final pair of grids. A resolved violation anywhere fails the draw. With no resolved violation, any remaining geometric ambiguity yields an unresolved draw. Only fully passing draws contribute to the pass count. Extinction uses the measured spectral value directly. No adaptive spectral recheck occurs in this experiment.

Only triggered poses are refined. A large coarse error outside the trigger zone can still cause a misclassification. The work profile stops at 384 probes per axis. Its deterministic guard band is a numerical sensitivity check and has no probability coverage interpretation. Full nominal confirmation over 95 orientations with shifted grids and extinction checks is a separate experiment. A pass on these sparse cutting trials cannot certify every viewing direction of every perturbed stone.

## Reading the results

Both rules require a passing nominal training control. The nominal rule maximizes nominal utility. The robust rule maximizes the lower 95% Wilson bound on the fraction passing after perturbation, with ties resolved by mean utility in the worst fifth of draws (round upward), then by mean utility overall. Final ties use the design name. If the eligible set is empty both choices stay blank. Equal sample counts make the Wilson ordering equivalent to ordering by pass count. Even 32 passes out of 32 give a lower bound of approximately 89.3%.

- **cuts.csv** has one record per design and stage. The nominal and robust pick flags carry the training identities through the audit. Compare the audit rows first. The yield and score deltas are paired differences against the locked nominal pick, with standard errors across matched offsets. A zero estimated error from all ties does not exclude rare differences. Intervals are pointwise and conditional on the detector, quadrature, spectral budget, selected shapes and error model.
- **cut_draws.csv** records the realized offsets, geometry, score, final gate extrema and status. Unresolved observations are distinguished from definite failures. A flip is a change in the Boolean pass indicator. A nominal coarse pass that becomes unresolved counts as a flip.
- **cut_records.csv** stores the exact capture key, seeds and light. Samples contain directional return, windowing and extinction for each included pane in order. Scoring records carry the original four objectives and guard records have no utility.
- **probes.csv** records the conditional geometric rechecks and unique probe keys. The nominal geometric queries are stored once under training. Their values are reused for the audit control.

The strongest follow-up would lock a practical minimum pass rate and a tolerable utility loss, then repeat on fresh offsets and held-out light geometries. Substituting a new design after seeing the audit would use up that holdout.
