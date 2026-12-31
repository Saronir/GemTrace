# Nested search around N2

This experiment asks how much utility a search rule leaves on the table as its proposal budget grows. It separates the effect of the optimizer from the effect of checking extra views before selecting a design. The model is a 6.5 mm Old European cut (OEC) diamond. Every proposal is simulated again with fresh audit streams, including proposals that failed selection.

## Scope of the comparison

The work profile pairs six independent starts. Each start includes the 53.75% N2 candidate, the original 56.94522299% N2 control and six independently sampled neighbours. Random search and the Non-dominated Sorting Genetic Algorithm II (NSGA-II) share this first population. Random search continues to sample uniformly. NSGA-II uses constrained Pareto rank and crowding distance to choose parents for arithmetic crossover and Gaussian mutation. Both retain their full histories. Budgets 8, 16, 32 and 64 are nested prefixes in the same start.

| Parameter | Minimum | Maximum |
|---|---:|---:|
| Table fraction | 0.4601612494 | 0.5001612494 |
| Crown angle | 39.4167372818° | 41.0167372818° |
| Pavilion angle | 39.073725662° | 39.673725662° |
| Culet fraction | 0.0298499953 | 0.0498499953 |
| Lower-half length | 50% | 57.5% |
| Girdle thickness | 3% | 3% |

Only the ordinary training estimates drive reproduction. Both policies rank exactly the same proposals, so a paired contrast isolates how the final screening rule changes a decision. The comparison fixes the proposal budget. Extra views have additional cost, reported separately by the plan.

## Measurements and locked choices

Each row of the following table uses three lights in the work profile. These are studio, soft-window and stripboxes. The view coordinates are yaw and tilt in degrees. One capture renders a paired three-pane rocking arc. For each additional directional constraint only the positive-tilt pane supplies the observation.

| Role | Film side | Samples per pixel | Probes per axis | Views | Repeats |
|---|---:|---:|---:|---|---:|
| Ordinary training | 16 | 32 | 32 | Full arc at (25, 8) | 1 |
| Additional guard | 16 | 32 | 64 | (15, 0.1), (20, 8) | 1 |
| Independent scoring | 24 | 256 | 96 | Full arc at (25, 8) | 2 |
| Independent view tests | 24 | 64 | 96 | (7.5, 0.1), (17.5, 4), (22.5, 8) | 1 |

Each full arc measures weighted light return, forward dispersion, scene fire and motion. For objectives $x_j$, scales $s=(0.25,0.15,0.010,0.10)$ and $K$ scoring arcs, utility is

$$
U = \frac{1}{4K}\sum_{i=1}^{K}\sum_{j=1}^4
\frac{x_{ij}}{x_{ij}+s_j}.
$$

Both policies use the same training utility. The ordinary screen tests arc-mean return and extinction plus worst windowing. The guarded screen adds the two directional checks. The audit uses the independent scoring arcs and three held-out directions. The camera field and Gaussian blur are fixed by the run manifest. The independent stream keys include study, start, role, repetition, yaw, tilt and light. All designs in a given measurement share the same random numbers. Design identities are locked before the first audit capture in each start.

The minimum return is 68%. Maximum extinction is 35% and maximum windowing is 2%. An observation violates a gate when

$$
v = [1-R/0.68]_+ + [E/0.35-1]_+ + [W/0.02-1]_+ > 0,
\qquad [z]_+=\max(z,0).
$$

Each policy prioritizes fewer failed observations, lower mean violation, higher utility, then earlier proposal order. An all-failing prefix still has a diagnostic winner. It cannot qualify for regret analysis.

## Reading the outputs

- **search.csv** contains locked choices, ranks, feasibility and regrets by start, method, policy and proposal budget. **search_pool.csv** holds every proposal including both screening outcomes, the independent audit and six physical dimensions. Shared controls have a single name within a start.
- **search_records.csv** stores per-light measurements, directional checks, seeds and capture keys. Missing objective fields are intentional for the added directional checks. Exposure reuse reduces the work count to at most 720 distinct candidates across starts, 17,280 captures and 5,573,836,800 camera paths. Auxiliary directional probes and optical maps are separate computational costs.
- **false_accepts** counts candidates passing selection that failed audit. **false_rejects** counts candidates failing selection that passed audit. These are disagreements with a finite reference. **feasible** is the number passing that audit within the prefix.
- **audit_rank** is one-based and includes infeasible designs after feasible ones. For a choice passing both screens, **regret** equals the highest feasible audit utility in the method's prefix minus the chosen design's audit utility. **global_regret** uses the union of the two longest histories in that start as its reference. Both regrets remain blank for an ineligible choice.
- The larger pool is a finite empirical reference. Its best measured score can itself be optimistically biased. Report eligibility together with conditional regret. Treat starts as the replication unit. The methods and policies are paired within a start and the prefixes overlap.

A candidate passing these three held-out directions still requires the full angular audit. The smaller smoke and pilot profiles check the pipeline and give runtime indications. Their coarser measurements can leave an entire prefix without a feasible design.
