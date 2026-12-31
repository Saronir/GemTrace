# How much does the choice of objective affect a cut's rank?

The optional scintillation sweep compares the same fixed geometries under two definitions of the fourth objective. It keeps all designs in the comparison. Use the directional audit separately to check physical constraints.

## Two scores for the same cuts

The first three inputs are weighted light return (WLR), forward dispersion and scene fire. Their scales are 0.25, 0.15 and 0.010. The fourth input is either the conventional motion score or the activity index below. Both fourth inputs use the 0.10 scale. The additive utility for nonnegative weights summing to one is

$$
U_w(x)=\sum_{j=1}^{4}w_j\frac{x_j}{x_j+s_j}.
$$

A quarter of the weight on each input reproduces the standard utility of the supplied four-vector in motion mode. Each single-objective priority places all weight on one input. In the full grid each weight is a multiple of one eighth. There are $\binom{8+3}{3}=165$ distinct combinations, including the four vertices, the equal-weight point and intermediate trade-offs. Every point counts once.

## A flash sensitivity test

Use the finest common angular spacing in the profile. For each cut, flash threshold, light and repeat, compute

$$
A=(1^\circ\, f)\,\bar a\,\bar I\,\bar C.
$$

- $f$ counts new flash onsets per degree and excludes events already active at the first sample.
- $\bar a$ is the mean peak fraction of the visible gem covered by a tracked event.
- $\bar I$ is mean peak component luminance relative to the sequence's mean visible luminance.
- $\bar C$ is the mean temporal Michelson contrast.

The one-degree factor gives a dimensionless index. No new onsets gives zero activity. Angular duration remains a separate diagnostic because a sequence can have onsets without any completely observed durations. The product combines marginal averages, so correlations between the size, brightness and contrast of individual events are lost.

Average the index across repeats within each light, then average the lights equally to get $A_\mathrm{cut}$. Flash mode replaces only the fourth input by $A_\mathrm{cut}$. The exported flash score is the transformed fourth component $A_\mathrm{cut}/(A_\mathrm{cut}+0.10)$. Motion mode repeats the same baseline at each threshold for a paired comparison.

The activity formula, saturation scale and thresholds are explicit modeling choices. Their sensitivity is part of the experiment. No psychophysical calibration or preference measurements enter these rankings.

## How to read the results

- **Rank** counts one plus the number of strictly higher scores. Ranking uses utility rounded to twelve decimal places for reproducible numerical ties. Exported scores retain full precision. A tie for first between two designs gives ranks 1, 1 and 3 in a three-design comparison.
- **Winner share** averages first-place credit across the grid. A tie between $k$ leaders gives each $1/k$ credit, including ties at zero. Shares sum to one per threshold and mode. They describe this discrete weight grid, independently of the distribution of preferences in any population.
- **Wins** counts sole victories. **Ties** counts shared victories. The raw tie flag includes any tied position.
- **Rank changes** counts grid points where a cut moved relative to the equal-weight order for the same threshold and mode. A positive raw rank change means a worse numerical place.
- **Flips** counts strict pairwise reversals against that equal-weight ordering, separately for each design. Pairs tied at either endpoint contribute zero flips. The comparison count includes all rivals at every grid point. A reversal involving two cuts contributes once to each cut's total.
- **Priority ranks and scores** follow WLR, forward dispersion, scene fire and motion or flash, in that order.

Nested angular subsamples reuse frames and all 165 weightings reuse each cut's objective estimates. A winner share measures sensitivity to priorities on this panel. It does not quantify sampling uncertainty.
