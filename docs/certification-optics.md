# Optical validation in GemTrace 0.26.0

The work campaign tests two questions. Does a fire prediction chosen on one set of optical systems help with other geometries and lights? How finely must we sample a blurred image internally to obtain a stable score at a fixed output pitch?

These experiments use CPU double precision and three camera views per capture. Each view has a dispersive film and a corresponding film with the dispersion scale set to zero. They share random streams. A square film of width $W$ with $N$ samples per pixel (spp) costs $6W^2N$ spectral paths. Deterministic direction probes are additional work. Every quantity below comes from simulation.

## Hold out both a geometry and a light

The work and pilot profiles use the full cross below. N2 denotes the prior Old European cut with 56.94522299% lower halves. Its 53.75% variant changes only that coordinate. N4 is a modern round brilliant control. All three geometries use 6.5 mm diamond, 25° yaw and an 8° rocking step. The default field is 30° with a 60 arcminute blur. The manifest contains exact coordinates, lights, field and blur.

| Geometry | Studio | Stripboxes | Soft window |
| --- | --- | --- | --- |
| N2 | Calibration | Calibration | Held-out light |
| N4 | Calibration | Calibration | Held-out light |
| N2 at 53.75% | Held-out cut | Held-out cut | Both held out |

This split keeps the entire 53.75% geometry and the entire soft-window rig outside rule selection. Previously studied systems remain useful controls. These are new Monte Carlo streams on a deliberately small set of known optics. A new light and a related lower-half variant provide limited evidence for transfer to other materials or unrelated scenes.

### Forecast a finite target

At each budget $N$ the four independent input captures contain $N/4$ spp apiece. Pool the linear XYZ fields before evaluating fire. Let $P$ denote their pooled fire score and $H$ the mean score over the six possible two-capture pools. The score uses the 75% mean and 25% minimum across views. The six pools overlap, so their variation cannot supply the statistical uncertainty of a trial.

Suppose the expected score is $F_\infty+aN^{-p}$. Eliminating $a$ using the two observed scales gives the multiplier

$$
M_p(r)=\frac{1-r^{-p}}{2^p-1}.
$$

At the doubling horizon $M_{1/2}(2)=1/\sqrt{2}$. The finite correction can overshoot when the mean drops have a different dependence on sample count.

The separate cancellation term $C$ measures the contribution from vector norm contraction. Each pixel supplies a vector $h$ equal to the dispersive minus frozen CIE 1976 chromaticity vector multiplied by the lesser nonnegative luminance. For each balanced split of the four input films into halves $A,B$, sum

$$
\left\|(h_A+h_B)/2\right\|-
\frac{\left\|h_A\right\|+\left\|h_B\right\|}{2}
$$

over the detector and divide by the total overlap weight of the pooled film. Combine views with the same mean and pooled worst-view weights and average the three splits. The triangle inequality gives $C\leq 0$. This term isolates contraction. Changes in weights, chromaticity denominators and the limiting view can also affect $P-H$.

| Method in the CSV | Prediction |
| --- | --- |
| **pool** | $P$ |
| **finite_half** | $P+M_{1/2}(r)(P-H)$ |
| **finite_one** | $P+M_1(r)(P-H)$ |
| **cancel_half** | $P+C/(\sqrt{2}-1)$, the earlier limiting correction |
| **finite_cancel** | $P+M_{1/2}(r)C$ |
| **locked** | Lowest mean squared error among the five rules on calibration trials at the same $N,r$ |

The choice for each budget and horizon freezes **before the holdout cells run**. Each calibration cell contributes the same number of trials. Exact ties follow the order above. Calibration results for the selected rule carry selection bias. Use the holdout rows to assess transfer and inspect the fixed methods independently.

Within each trial and scene all methods reuse the same input and target. The two horizons share input captures and have distinct target streams. Each target has exactly $rN$ spp. Targets over 8,192 spp use equal-sized disjoint chunks combined in linear XYZ. Inputs, target chunks, geometries, lights, budgets and trials receive separate path and wavelength seeds. The work profile includes an 8,192 spp input anchor with up to 65,536 spp in the target.

For trial $i$, let $e_i$ be the predicted score minus the fresh target. The bias is the sample mean of $e_i$. Root mean squared error (RMSE) is $\sqrt{\mathrm{mean}(e_i^2)}$. The paired loss difference is $e_i^2-e_{i,\mathrm{pool}}^2$. Negative means favor the alternative. Standard errors use the sample standard deviation across independent trials divided by the square root of the trial count. They condition on the locked rule and the scene. The targets have finite sampling uncertainty. Small cell counts and shared inputs across horizons preclude treating every plotted point as an independent replication.

## Keep the output detector fixed

The point spread function (PSF) is an achromatic Gaussian on the tangent plane. With angular full width at half maximum $B$ and vertical field $\Phi$ expressed in the same angular units, the Gaussian standard deviation in internal pixels is

$$
\sigma_W=\frac{W\,\tan(B/2)}{\tan(\Phi/2)\sqrt{8\log 2}}.
$$

For a final detector of side $D$ and internal factor $k$, the renderer traces a fresh $W=kD$ image, applies the PSF to the entire linear image including background, then exports its masked linear XYZ samples. The native kernel integrates a Gaussian over each input pixel and truncates at four standard deviations with renormalization. The outer film boundary uses edge replication. The fine mask must cover every child of each retained coarse cell. The fixed detector averages the $k^2$ child tristimuli for each of the two films and uses the original coarse mask and facet labels. Only then are fire, brightness, extinction and motion evaluated. The native comparison keeps all fine cells and their own facet labels. At $k=1$ the two reductions must agree.

| Work factor | Internal width | Input spp | Output width, fixed | Central input pitch at 30° |
| --- | --- | --- | --- | --- |
| 1 | 24 | 1,024 | 24 | 76.76′ |
| 2 | 48 | 256 | 24 | 38.38′ |
| 4 | 96 | 64 | 24 | 19.19′ |
| 8 | 192 | 16 | 24 | 9.60′ |

Every factor has the same camera cost. For each repeat the blurred and clear calculations use identical paths. Different factors use separate streams, so ordinary cross-resolution differences include sampling effects. Each factor's signed error is measured against the finest **fixed** result at the same blur and repeat. The finest fixed row has zero error by construction. The paired blur change is $Q_k(B)-Q_k(0)$. Its residual subtracts the same difference at the finest fixed setting. A large residual on the fixed detector indicates sensitivity to the internal treatment of blur. All reference values are finite. The optical model assumes an angular PSF and does not establish a calibrated eye or camera response.

## Outputs and cost

| Profile | Fire inputs, spp | Trials | Detector factors | Detector repeats | Total optical paths |
| --- | --- | --- | --- | --- | --- |
| Smoke | 32, 64 | 2 | 1, 2 | 2 | 8,183,808 |
| Pilot | 64, 256, 1,024 | 2 | 1, 2, 4 | 2 | 429,981,696 |
| Work | 64, 128, 256, 512, 1,024, 8,192 | 4 | 1, 2, 4, 8 | 3 | 14,691,041,280 |

Smoke uses the two cuts N4 and N2 at 53.75% under studio and soft-window lighting. Its sole calibration cell is N4 under studio lighting. It checks execution and recovery. Pilot uses 16 output pixels per axis and work uses 24. Both use all nine combinations. These costs exclude directional certification and the optimizer study.

- **fire.csv** contains the per-cell predictions, bias, RMSE, paired differences, trial standard errors and locked rule names. **forecasts.csv** gives trial data and capture keys for the inputs and targets.
- **detector.csv** contains per-cell means, standard errors, signed differences, RMSE and blur changes. **fields.csv** supplies repeats, same-repeat references, blur residuals and capture keys. The pitch column refers to the internal film in arcminutes.
- The Fire prediction and Detector sampling tabs use the summary tables. Use the raw CSVs for repeat-level contrasts. Replay checks both the pairing and the rule choices.
