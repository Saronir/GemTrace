# Continuation and path influence in 0.28.0

## Why change roulette?

The passive CPU tracer starts Russian roulette at zero-based depth eight. Under the standard rule, the continuation probability depends on throughput, the refractive radiance correction and the polarization response, clipped to [0.05, 0.95]. A surviving ray receives reciprocal probability weight. At a total internal reflection (TIR) the light cannot transmit through the interface, yet the standard rule can still kill the path.

For fixed optical history and contribution $c$ before roulette, write $p$ for the product of continuation probabilities along the hypothetical surviving path and $I$ for its survival indicator. Then

$$
X = Ic/p, \qquad E[X]=c, \qquad \mathrm{Var}(X)=c^2(1/p-1).
$$

This describes the continued contribution, conditional on the underlying history. The analytic first-surface reflection is already in the sample and receives no future roulette weight. With 200 consecutive 0.95 continuation decisions a surviving term is multiplied by about 28,529. A nonlinear score computed from a noisy film can therefore behave very differently from that score computed on the mean film.

The experimental `--roulette keep-tir` rule sets continuation probability to one at TIR encounters. It consumes the same uniform random draw as the standard rule, keeps the weight unchanged, and uses the standard rule at all other encounters. Downstream continuation probabilities can differ because the weights differ. Both rules preserve the same maximum depth. A depth termination may discard energy, so inspect termination counts. The alternate policy can require more surface encounters per path. Compare variance at matched computational cost as well as matched path counts. No estimator is winsorized, capped or normalized by an observed maximum.

Use either policy with `render` or `analyze`. The default is `standard`. The new policy and influence diagnostics require passive scalar-index beauty with `--backend cpu` and double precision. For the influence experiment use a dispersive rocking arc with at least three frames and `--turn 0`. The analysis records the policy and influence flag under `render`. The `performance` fields `surface_hits`, `tir_events`, `roulette_terminated` and `render_seconds` are sums over all spectral films in the arc. The last quantity measures the renderer including any in-render instrumentation. It excludes directional probes and subsequent image processing. The `statistics` object describes the single retained central beauty image.

## Which sample dominates the measured luminance?

With `--influence on`, each dispersive pane gets a separate diagnostic. The detector applies a separable Gaussian filter $K$ to the full film before selecting the interior mask $m$. Let $y_{ij}$ be the linear luminance contribution of wavelength sample $j$ at input pixel $i$, including the usual division by samples per pixel. The contribution of this sample to the interior luminance sum is

$$
q_{ij}=y_{ij}(K^\mathsf{T} m)_i, \qquad S=\sum_{ij}q_{ij}.
$$

This uses the transpose of the implemented point spread function, including replicated edges. It assigns appropriate weight to a sample outside the stone if the blur brings some light into the measured silhouette. The factor multiplying all wavelengths in one pixel is the same and is nonnegative. Retaining each pixel's maximum and sum of squares therefore suffices to find the global maximum and concentration. Memory scales with pixel count.

Read `performance.rocking.panes[i].influence` in the JSON.

| Field | Definition |
| --- | --- |
| x, y, sample | Zero-based source pixel and wavelength index within the pixel. Ties retain the first in raster and then sample order. |
| wavelength_nm, path_mm | Wavelength and accumulated in-medium distance of that spectral sample. |
| hits, tir, inverse_survival | Surface intersections, total internal reflections and the product of reciprocal probabilities at successful roulette checks on this history. This multiplier alone does not give the final sample energy. |
| share | Largest $q_{ij}/S$. The selected sample need not have the largest influence on colour or on a particular threshold. |
| squared_share_sum | $\sum_{ij}(q_{ij}/S)^2$. |
| effective_paths | Reciprocal of the squared share sum. This measures concentration. Spectral packets share rays, so this count cannot establish statistical independence. An unlit film reports zero for all three concentration measures. |
| omitted_brightness, omitted_fire, omitted_extinction | Scores recomputed after dropping the selected sample from the dispersive pane alone. The original sample count, frozen-index reference, optical filter and silhouette are held fixed. |
| omitted_motion | Matched-facet change from the unmodified preceding pane to the altered current pane. Zero in the first frame of an arc. |
| interior_pixels, changed_pixels, dark_flips | Mask size, number of changed luminances and number of changed dark classifications. The threshold is 10% of the relevant image's mean. |

For numerical stability, a second accumulator at each source pixel contains its original ordered sum with the current largest sample skipped. Replacing a maximum simply takes the prefix sum through the preceding sample. This avoids subtracting two nearly equal large signals. The chosen pixel is replaced only in a copy of the film, then the original detector model is applied. The diagnostic checks that the change in the sum agrees with the transpose calculation. No diagnostic image enters the saved signals, normal scores, optimizer or constraints.

## Replay the extreme case from the 0.27 tolerance audit

The following uses the full precision perturbed geometry of draw 22, short N2 with a shallower pavilion. This observation was selected after examining the previous run. Exclude it from any independently sampled variance estimate.

```bash
mkdir -p results/guard28
for policy in standard keep-tir; do
    build/gemtrace analyze --cut old-european --material diamond --diameter 6.5 \
        --table .4826435225 --crown 40.0186142221 --pavilion 39.0190889881 \
        --culet .0406213651 --lower-half .5349781077 --girdle .0286900234 \
        --backend cpu --precision double --threads 1 --max-depth 1024 \
        --width 24 --spp 64 --frames 3 --tilt 2 --yaw 10 --turn 0 \
        --light stripboxes --box-power fixed --observer 15 --observer-opacity .75 \
        --seed 84022674292071 --wavelength-seed 3083313542640930 \
        --detector-fwhm 60 --probe-grid 4 --signals on --influence on \
        --roulette "$policy" --output "results/guard28/$policy.json"
done
python3 - <<'PY'
import json
from pathlib import Path
for p in Path("results/guard28").glob("*.json"):
    r = json.loads(p.read_text())
    pane = r["performance"]["rocking"]["panes"][2]
    print(p.stem, pane["brightness"], pane["extinction"], pane["influence"])
PY
```

The original CPU replay identified wavelength sample 49 at pixel (15, 11) in pane 2. It encountered 197 surfaces and 193 total internal reflections. Its contribution accounted for 89.92% of the interior luminance. Suppression moved the dark-pixel count from 242/308 to zero. The geometric return still failed independently. Floating-point differences near boundaries can change a ray history between compilers. Report the actual history when comparing builds.

For an automated numerical check from the project root, run the following after the CPU build.

```bash
python3 tools/verify_transport28.py --binary build/gemtrace
```

This strict replay compares the native CLI against two independent diagnostic builds from the earlier review. It checks the guard under both policies, byte-identical linear signal exports with and without influence tracking, and selected spikes in N2 and P008. None enters the fresh-sample variance estimates.
