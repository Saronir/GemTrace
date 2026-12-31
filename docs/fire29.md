# Fire and transport with the geometry fixed

The first two paired studies share their native renders. The only nominal designs are original N2 and Steep N2. Each render contains three nominal views at −8°, 0° and +8° with 25° yaw (the central camera uses 0.1° tilt), a 30° field and 60 arcminutes of detector blur. Each view has a dispersive and a fixed-index signal. Samples per pixel (spp) refer to one of those signals, so one $w$ by $w$ arc costs $6w^2N$ spectral paths at $N$ spp.

| Profile | Width | Total trial spp per signal | Blocks per budget | Reference per policy | Lights |
|---|---:|---|---:|---:|---|
| smoke | 12 | 32, 128 | 3 | 256 | stripboxes |
| pilot | 16 | 32, 128, 512 | 6 | 2,048 | stripboxes, studio |
| overnight | 24 | every doubling from 32 to 4,096 | 16 | 65,536 | stripboxes, studio |

The smoke and pilot profiles check the pipeline. The overnight ceiling for these two studies combined is 7,254,835,200 paths, including pilots and references. The plan counts standard trials once in pooling. All other captures appear under transport.

## 1. Does the order of scoring matter as sampling increases?

For each block, split the budget into four equal films with independent seeds. Each film $L_i$ holds linear XYZ sensor channels for both optical conditions. Average these channels before applying the nonlinear score $F$ to a group. For each number of partitions $p \in \{1,2,4\}$, evaluate

$$
S_p = \frac{1}{\binom{4}{4/p}}
\sum_{A\subseteq\{1,2,3,4\},\ |A|=4/p}
F\left(\frac{1}{|A|}\sum_{i\in A} L_i\right),
\qquad G_p = S_p - S_1.
$$

One partition pools all light. Four partitions average four separate fire scores. For two partitions we average over all three possible splits into halves, equivalently the six unordered pairs of films. They share rays, so the six scores contribute **one** observation per block. All three estimators use exactly the same rays. A positive gap means that scoring smaller groups first increased apparent fire. The sign can change with budget. The reduction checks identical masks, equal sample counts and agreement of mean brightness across all partitions.

Each pane measures a luminance-weighted distance in CIE 1976 $u'v'$ chromaticity between the dispersive and fixed-index signals. The arc combines 75% of the mean pane fire and 25% of the minimum. These terms give the two additive contributions to $G_p$. Chromaticity, Euclidean distance and signal-dependent weights act before the minimum is taken. Cancellation of noisy colour differences can reduce the pooled distance even with identical mean luminance.

A local exponent is reported only where consecutive sample means of the signed gap are positive. At actual budgets $a < b$ it is

$$
\widehat{\alpha} = \frac{\log(\bar G_p(a)/\bar G_p(b))}{\log(b/a)} .
$$

The exponent describes the order gap. It is unstable near zero. Extrapolation to infinite spp would require an additional model and independent confirmation. Separate trial streams are used for each budget.

## 2. Does continuing through total internal reflection improve accuracy at similar cost?

The standard policy uses the original probabilistic path-termination rule. The keep-tir policy continues through total internal reflection. The equal-ray comparison assigns both policies the same spp. An extra matched comparison uses the ratio of mean surface hits from independent calibration runs in each cut and light. For a measured ratio $q$ of continued to standard hits, divide the standard per-film budget by $q$, round to the nearest eight-ray packet and clamp between eight and the standard per-film budget. If the result equals the equal-ray budget, the matched row is omitted. The actual hit and recorded time ratios show how close the match was. The calculation uses the sum of render times of the four films, which may run concurrently.

The reference uses eight disjoint films of 8,192 spp **per policy** overnight. The two policies have independent reference streams. All references are separate from the calibration and trial streams. The primary target $T$ pools both policies in linear XYZ for a total of 131,072 spp overnight. A sensitivity check compares both trial arms to the same standard-only target and then to the same continued-only target. All targets are finite. A change of ranking between the two sensitivity checks calls for a larger independent reference.

For each policy comparison, use only $S_1$ and compute the root mean square error (RMSE) ratio

$$
R=\sqrt{\frac{\sum_j(S_{1,j}^{\mathrm{test}}-T)^2}
{\sum_j(S_{1,j}^{\mathrm{standard}}-T)^2}}.
$$

A ratio below one favours continuation conditional on that target. Inspect the signed offset and standard deviation separately. Reduced scatter can coexist with a substantial offset. An apparent improvement at unequal work does not establish greater efficiency.

## Uncertainty and output files

Each trial block shares path and wavelength seeds across both geometries and the transport arms for that light and budget. This pairing does not guarantee identical path histories. The 95% percentile intervals resample whole blocks within a cut, light and budget with paired arms. The overnight profile uses 4,000 bootstrap resamples of 16 blocks. The intervals describe repeated trial sampling conditional on the fitted calibration, geometry, scene and finite target. They exclude reference and calibration uncertainty. Treat comparisons across many cells as exploratory. The designs share random streams, so pooling all cells as independent replicates would overstate precision.

| File | Key quantities |
|---|---|
| pooling.csv | Mean score by partition, average signed gap, its standard error and interval, relative gap as a ratio of means, additive pane contributions, local exponent, maximum absolute brightness discrepancy |
| roulette.csv | Actual total spp, signed offset, scatter, RMSE and its ratio to standard with paired interval, sensitivity to each separate target, hit and time ratios |
| fire_targets.csv | Three endpoint targets per cut and light |
| fire_ladder.csv | Disjoint groups within a level, nested across levels. Combined levels always mix the policies equally. The separate and combined ladders reuse films. |
| fire_calibration.csv | Surface-hit counts averaged over the independent pilots and their ratio |
| fire_trials.csv | Scores for each repeated block and partition count. Hits and time repeat across partitions and should be counted only once. |
| fire_captures.csv | One row per native film, including its capture key, transport costs and scores |

Undefined ratios and powers are blank in CSV and null in JSON. A bootstrap ratio interval is withheld if a resampled denominator vanishes. The compact review archive supports checking derived summaries. Recomputing scores from XYZ requires the retained local raw captures.
