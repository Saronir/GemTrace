# How camera sampling changes optical decisions

The experiments compare two diamond families under a fixed numerical model. They measure uncertainty from ray sampling, scenarios and candidate generation. They cannot establish optical accuracy against a real stone. The detector and angular grids here target decision sensitivity. See the [resolution study](refinement.md) for the separate limits of those discretizations.

## Run and verify

From the source directory, use Python 3.10 or later with NumPy and SciPy. The viewer and standalone HTML need no scientific packages. The CLI uses a CPU double executable with one thread per worker. Keep large results in the ignored results directory.

```bash
make -j"$(nproc)"
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset decisions
# In a second terminal in the source directory
export OPENBLAS_NUM_THREADS=1
python3 -m tools.research.decisions --output results/quick --profile smoke --jobs 6
python3 -m tools.research.decisions --output results/main --profile study --jobs 6
python3 -m tools.research.decisions --output results/main --profile study --replay
```

Use a different folder for a different seed, profile or executable. Repeating a command with identical inputs resumes cached work. Each stage writes protocol.json before tracing. Locks preserve decisions that must precede a later measurement. A replay reads the raw records, recomputes all CSV files, locks and stage summaries in memory, and requires byte equality. It fails on missing data and never launches the renderer. The HTML and top-level JSON are derived views. Verify distributed files against the archive checksums as well. Use the same Python and numerical package versions for strict replay. Timings and executable hashes can differ on a new machine.

The default profile is a functional check. The **study** profile produced the shipped results. The much larger **extended** profile is a proposed follow-up, with its exact sizes in each module's SETTINGS. Only the first two profiles have been executed here. See `python3 -m tools.research.decisions --help` for stage names. `--stage` runs one experiment in a directory that may contain the other stages. The default seed is 21012026.

## Common definitions

A nominal 6.5 mm diamond rocks through −8°, 0° and +8° around one axis at a nominal elevation of 89.9°. Every pose uses paired dispersive and frozen-index camera passes. A square detector with width W at n samples per pixel (spp) costs 6 W² n camera paths per arc. WLR, directional probes, secondary bounces and map samples have their own costs. A shared trace contributes once to distinct path totals and once per use to the logical cost of each method. Seconds sum the component render times, which can overlap across workers.

Luminance and extinction average the three panes. Extinction is the fraction of pixels below 10% of that pane's mean luminance. Scene fire uses a luminance-weighted chromaticity distance between the two passes. Motion compares mean luminance on matched facets in adjacent views. Fire and motion use 0.75 × mean + 0.25 × minimum over the corresponding observations. See [the observable definitions](convergence.md).

Intervals are pointwise 2.5th and 97.5th percentiles of 10,000 bootstrap means, with a fixed resampling seed of 21012026. The unit is a complete block. Within a block, designs, paired seeds, lights, methods and repeated observations can be correlated. Contrasts are differenced before resampling. Small samples produce discrete intervals that may collapse to a point. There is no multiplicity adjustment, perceptual threshold, laboratory calibration or guarantee of population coverage.

## v0.17.0 · Averaging and nonlinear estimators

The estimators stage uses the v0.16 controls under studio, soft window and stripboxes. Each 24 × 24 scene has six independent blocks at total budgets of 128 and 512 spp per pass. Let g be a metric and X₁ through X₄ independent linear XYZ fields at a quarter of that budget. These fields preserve the pixel, facet, pose and dispersion channel. Compare a fresh single full-budget render, the mean of four g(Xᵢ), and g of the four-field mean. With P the latter score and H₁, H₂ the scores of the two disjoint half pools, the experimental correction is

**C = 2P − (H₁ + H₂)/2.**

This cancels a leading inverse-sample bias term if that expansion holds. Thresholds and absolute differences can violate that assumption. Values remain unclipped. The corrected score never drives feasibility. A four-field pool at 2,048 spp per field supplies a separate finite reference. Two disjoint reference halves expose sensitivity to that choice. Errors and intervals condition on this reference. Controls compare independent fields of a stationary stone and count pixels within 0.02 pane means of the extinction threshold.

The average of the 12 within-setting fire RMSEs was 0.003769 for one long trace, 0.005130 for averaged scores, 0.003865 for pooled XYZ and 0.003076 after correction. The correction reduced RMSE relative to a long trace in 10 settings. Seven of 72 corrected extinction values left [0, 1]. Inspect trials.csv, controls.csv and errors.csv, including paired squared-error changes and the two reference scores.

## v0.18.0 · Threshold sensitivity

For these randomized designs, the table, crown, pavilion, culet and lower half follow the [design domains](research.md) in design.py, with a nominal 3% girdle. Uniform independent fabrication offsets have half-widths 0.005, 0.2°, 0.2°, 0.005, 0.005 and 0.005 respectively. Culets are bounded below by zero. Each panel balances the three lights, with uniform yaw 0–45°, light rotation −180–180° and observer size 10–20°. These are assumed distributions.

The thresholds stage uses 12 blocks per family at 16 × 16. Each scene receives one random design and one chosen from five other pilots for proximity to 35% extinction at 8 spp. Two new seeds measure each design at both 8 and 128 spp. Pair by seed between budgets, then compare repeats within each budget. A pass requires return ≥68%, extinction ≤35% and worst window ≤2%. Sensitivity limits of 70%, 8% and 1% reuse the original screen. Probe grid 4, WLR 2,048 and map width 32 stay fixed.

Six of 288 primary cross-budget pairs went from fail to pass, all under studio lighting. Both samples gained 3/48 studio decisions. The 95% intervals on those changes were 0–16.7 and 0–12.5 percentage points for random and screened designs. At 8 spp, studio repeats disagreed in 1/24 and 3/24 pairs respectively. No studio repeat disagreed at 128 spp. Under strict limits 47/288 decisions changed. Keep the screened sample separate for prevalence estimates. See pairs.csv and rates.csv.

## v0.19.0 · Matched optimizer repetitions

The search stage runs eight independent blocks per family and method, 16 proposals per arm, three training scenes and 8 versus 64 spp at 12 × 12. WLR uses 1,024 samples, map width 24 and probe grid 2. The grid uses the same fixed subset of 16 of 243 points. Random search draws 16 designs. NSGA-II shares the initial eight random designs, then breeds eight children. Within a method the training scenes and initial random streams match across budgets. Downstream NSGA-II proposals may diverge.

Objectives are weighted light return (WLR), forward spread, scene fire and motion. Spread uses the same mean/minimum weighting as fire. The scalar utility in one scene is the mean of x/(x+s) for the four objectives, with scales 0.25, 0.15, 0.01 and 0.10. A representative minimizes the number of failed scenes, then mean normalized constraint excess, then maximizes mean utility, breaking ties by proposal ID. Each excess is the positive violation divided by its limit. Feasible fronts require all scenes to pass. Dominance uses the vector of scene means and includes every evaluated proposal. Hypervolume uses transformed means x/(x+s) with origin as reference. Empty fronts have volume zero. Geometry overlap is the intersection divided by the union of exact nominal designs. Two empty fronts have undefined overlap.

Switching budgets changed the winner in 2, 2 and 4 of 8 OEC blocks for grid, random and NSGA-II, and in 6 of 8 blocks per method for modern brilliants. The 26 changes across 48 paired comparisons share blocks and cannot be treated as 48 independent trials. Check proposals.csv, changes.csv and the locked geometries. Proposal IDs alone do not identify a geometry across budgets.

## v0.20.0 · Independent Pareto audit

Run search first in the same output directory. Running `--stage audit` replays the search and verifies the dependency. Each family and block contributes the deduplicated union of representatives and feasible training fronts across methods and budgets. Two independent three-light panels use 128 spp and otherwise match the training resolution. Panel A locks the preferred comparator. Only then does B score the full union. The signed gap is the comparator's B utility minus the original representative's B utility. It can be negative. It estimates no global optimum.

Retention is the fraction of original front members feasible and nondominated in the entire B union. Empty fronts contribute zero hypervolume and no retention denominator. The reported volume uses all original front members feasible on B. The representative pass rate is the fraction of B scenes passed. The viewer's two-axis projection preserves the full four-objective classification.

The audit evaluated 322 distinct designs counted within family and block. Sixteen of 96 training fronts were empty, all OEC. At 64 training spp the mean fractions retained for grid, random and NSGA-II were 30.6%, 80.6% and 66.7% for OEC and 56.8%, 45.9% and 53.2% for modern. OEC denominators ranged from five to six nonempty blocks here. Utility on B decreased for four of six family–method comparisons as training spp rose. Inspect designs.csv, portfolios.csv and paired high-minus-low contrasts.csv.

## v0.21.0 · Equal-cost adaptive confirmation

The allocation stage compares three policies on 12 new candidate designs per family and block. It uses the search detector, scene count and directional settings. After two independent 8 spp pilots per candidate and scene, uniform confirmation adds 16 spp everywhere. Random and adaptive confirmation add 24 spp to six designs and 8 spp to the rest. All three spend 995,328 camera paths per block and family, pilots included. Pool XYZ by path count before scoring. WLR gets equal weight per run because its own sample count is fixed. Shared measurements retain their full cost in each policy.

Adaptive priority counts scenes passing the deterministic return and window tests whose two-pilot mean extinction lies within 0.02 plus half the pilot difference in absolute value of the 0.35 cutoff. Add u/(u + best − score), where score is mean pilot utility, best is the largest such score and u is 0.002 plus half the absolute pilot utility difference. Higher priorities come first with ties resolved by design ID. Rerank the entire slate after confirmation, freeze each winner, then evaluate it on six fresh scenarios at 128 spp. Each policy's change is measured against uniform in the same block. See allocations.csv for all priorities and top-ups, calls.csv for logical charges, results.csv for winners and held.csv for test scenarios.

A follow-up run changed only the master seed after inspecting the first run. Each used eight blocks per family. Adaptive and uniform picked the same OEC in all 16. For the modern brilliant the initial gain was +0.00368 [0.00178, 0.00557] with six changed picks. The repeat yielded +0.00133 [0, 0.00324] with two changes. These utility differences concern this fixed-slate rule on a coarse detector. They do not justify a universal adaptive default.

```bash
python3 -m tools.research.decisions --stage allocation --profile study --seed 21012027 --output results/repeat --jobs 6
python3 -m tools.research.compare_allocation --primary results/main --repeat results/repeat --output results/combined
```

The comparison command replays both allocation datasets, checks that only the seed changed in their protocols and produces decisions.html and decisions.json in a separate folder. The [validation record](validation-v0.21.0.md) covers the full release series.
