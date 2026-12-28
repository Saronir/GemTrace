# Spectral Monte Carlo sampling uncertainty and nonlinear optical performance estimators

[Results](validation-v0.15.0.md) · [Viewer](viewer.md) · [Prior design protocol](research.md) · [Reading guide](reading.md)

## Run or replay

The local viewer needs the standard library and the v0.15.0 executable. The numerical analysis also needs Python 3.10+, NumPy and SciPy. The commands below run from the source root. A smoke test substitutes `smoke` for both `study` profiles, uses a fresh output directory and skips the separate reference command. For a longer campaign use `extended` for both profiles and omit the extra reference. Every profile stores raw results. Plan substantially more time and disk space for the extended profile.

```bash
make -j4
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset convergence
```

To regenerate all release data, stop the viewer or open a second terminal.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install numpy scipy
out=results/v015
python3 -m tools.research.convergence --profile study --jobs 6 --output "$out/spectral"
python3 -m tools.research.restarts --profile study --jobs 6 --output "$out/restarts"
python3 -m tools.research.convergence --profile reference --jobs 6 --output "$out/deep"
python3 -m tools.research.precision --data "$out" --jobs 6
```

Open `results/v015/convergence.html` in a browser. The local viewer always reads its bundled release summary. To verify the downloaded data without rendering, unpack the data archive and run only the last command with `--data /path/to/GemTrace-convergence/data`. This rewrites derived tables, JSON and HTML. The verifier compares raw flags, recorded hashes, expected seeds, geometry, native scores, path budgets and optimizer locks. It replays every proposal from the cache before comparing the original CSV tables. Independent copies protect the distributed results during experimentation.

Rerunning a generator with the same executable and configuration resumes from checked records. Use a fresh directory if the executable changes. The generator records a binary SHA-256 and master seed (default 15012026) in each protocol. The reference command uses a separate random stream and is specific to the study profile. The renderer can also export a single case.

```bash
./build/gemtrace analyze --cut old-european --material diamond \
  --width 24 --spp 128 --seed 91 --wavelength-seed 92 \
  --backend cpu --precision double --frames 3 --axes 1 --tilt 8 --turn 0 \
  --elevation 89.9 --light studio --max-depth 1024 --signals on \
  --output results/arc.json
```

This example uses the built-in old European proportions. The study uses the explicit historical controls below. The output `arc-signals.csv` has one row per interior pixel and pane. Zero-based pixel IDs use the native row-major camera order before any display rotation. The facet label comes from the central ray. X,Y,Z and X0,Y0,Z0 are linear tristimuli reconstructed from linear RGB for dispersed and frozen-index images. With zero dispersion the two fields coincide. Export requires an arc of at least three frames without a tolerance sweep. An independent wavelength seed is opt-in for CPU double scalar-index beauty analysis in whole packets of eight. Omitting it preserves the original random sequence.

## What is held fixed

The convergence cases are the v0.12 controls, separate from the designs selected by the new repetitions. Proportions are fractions, angles are degrees and the diameter is 6.5 mm.

| Family | Table | Crown | Pavilion | Culet | Lower half | Girdle |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Old European | .475 | 41.75 | 40.50 | .020 | .600 | .030 |
| Modern brilliant | .530 | 36.75 | 41.40 | 0 | .750 | .030 |

Each control uses studio and stripbox lighting, rotation 0°, yaw 25°, a 15° observer with opacity .75, polarized transport, a dark background and one arc at −8°, near face-up (89.9° elevation) and +8°. Two images per pose use the same random numbers. One traces diamond dispersion and the other freezes the refractive index at its 550 nm value. No fluorescence is active. Probe grid 4, WLR 4,096 and a 48-pixel spread map stay fixed. Four-corner masks exclude the silhouette. Each call spends six times the pixel count times the spectral budget on camera paths. WLR draws and geometric probes are separate.

| Profile | Side | Paths per pixel N | Primary seeds | Reference images | Lights per cut |
| --- | ---: | --- | ---: | --- | ---: |
| smoke | 12 | 8, 16, 32 | 4 | 2 × 64 | 1 |
| study | 24 | 8, 32, 128, 512 | 12 | 4 × 2,048 | 2 |
| reference | 24 | Supplement only | — | 4 × 8,192 | 2 |
| extended | 32 | 8 to 2,048 by powers of two | 32 | 8 × 8,192 | 3 |

## Sampling and statistical units

For N = 8K and packet j in 0,…,K−1, lane ℓ in 0,…,7 traces wavelength

    λ(j,ℓ) = 380 + 50 [ℓ + (j + Uj)/K] nm,    Uj ∼ Uniform[0,1).

Packet lanes share a camera jitter and initial random state. Each lane traces its own wavelength-dependent path. Increasing N refines wavelength strata and adds spatial and transport draws. The study isolates the **conditional effect of wavelength jitter** by changing only U at fixed transport stream T. It does not measure an error from discretizing the optical constants or the entire effect of dispersion. Dispersion can change later ray paths even when the random inputs match.

For one metric write Aᵢ = g(F(Tᵢ,Uᵢ)) and Bᵢ = g(F(Tᵢ,Vᵢ)). U and V are independently seeded given T. Each T is reused across the ladder to pair differences. The wavelength strata change with N, so the samples are correlated across levels without being strictly nested. Replicates within one level are independent across i. A alone supplies the primary mean and sample variance s². B is a conditional replicate.

    Var(A) = E[Var(A | T)] + Var(E[A | T])
    W = mean((Aᵢ − Bᵢ)²)/2
    H = sample_var((Aᵢ+Bᵢ)/2) − W/2

The conditional expectation of the squared difference is twice the conditional variance. Thus W estimates the first component and H the second. The displayed SDs are s and √W. Finite-sample H can be negative and W/s² can exceed one. A zero total sample variance makes the ratio undefined. No truncation hides these cases. The variance of A and W+H estimate the same population quantity by different sample formulas.

## Nonlinear scores and controls

All image operations precede display transforms. For a pane let y = max(Y,0) and μ = mean(y) over the interior. Brightness is μ. Extinction is the fraction y ≤ 0.1μ. Both scores average over panes. For positive luminances, brightness is linear. The threshold in extinction moves with each noisy image.

Use u′ = 4X/(X+15Y+3Z) and v′ = 9Y/(X+15Y+3Z), setting both to zero when the denominator is at most 10⁻¹². Pane fire is the weighted mean Euclidean u′v′ separation of the two paired images with pixel weight max(0,min(Y,Y0)). Zero total weight gives zero. For adjacent views define L and L′ as nonnegative facet means of Y and w as the smaller observed pixel count on each shared facet.

    M = Σ w |L − L′| / Σ w (L + L′)
    R(z) = .75 mean(z) + .25 min(z)

A zero light denominator gives zero motion. Missing overlap fails validation. Scene fire is R of the three pane fires. Rocked motion is R of the two transitions. This is a finite angular proxy, with no time model or perceptual calibration.

The stationary controls compare each fixed pose with itself, the same pose with a fresh wavelength draw, or the same pose with independent transport and wavelength seeds. They average the three same-pose values of M. Independent controls use six disjoint A pairs. The alternative rocked control uses the other exposure for the second pane of each transition. Null fire compares two dispersed images of the same scene. These controls have different dependence and aggregation from the physical comparisons. Subtracting them from the physical scores would need a separate derivation.

For independent fields F₁ and F₂, including both dispersion channels, compare

    D = [g(F₁)+g(F₂)]/2 − g((F₁+F₂)/2).

The first term averages scores. The second scores an averaged field at identical total cost. D is exactly zero for affine g and can have either sign in this study. Its expectation compares two finite-budget procedures. It is not an unbiased estimate of the full limiting bias. The pooled gap uses all A fields. Averaging two independent N-sample fields differs from one stratified 2N-sample render.

## Uncertainty and reference sensitivity

For each case, score the mean XYZ field of four independent 2,048-sample images to obtain r. Report signed error mean(A)−r, MAE, RMSE and single-render SD. The identity RMSE² = (mean(A)−r)² + (n−1)s²/n holds for the realized reference. Fit p by ordinary least squares on log SD or log RMSE against log N, with slope −p. A zero response makes the log fit undefined. A bootstrap interval is omitted when fewer than 95% of draws admit a fit.

Use 10,000 percentile resamples with NumPy seed 151507. Resample the full transport index with its wavelength twin and every N together. Independently resample whole reference images and score their new XYZ average. Resample disjoint pairs for D and independent stationary comparisons. Bounds are pointwise 2.5% and 97.5% quantiles. Four reference images have only 35 distinct resampled count vectors. Nonlinear bias, rare dark pixels and few resampling units can all affect coverage. A collapsed interval at zero says only that the observed sample is constant.

The viewer tests whether the entire mean-error interval fits inside ±0.010 for Y, ±0.0005 for fire, ±0.005 for motion and ±0.005 for extinction. The first suggested N also requires every larger tested N to pass. These are editable engineering choices, with no multiplicity correction or single-render guarantee. The additional independent 8,192-sample pool checks sensitivity to the choice of r. It was added after the primary sweep. It does not replace r in the primary comparisons. Tables of all one-, two- and four-image pools give descriptive ranges of overlapping subsets.

## Independent optimization blocks

Use the [v0.14 design variables and perturbations](research.md). Each of 12 blocks independently draws training and test panels plus new stochastic search streams. A fixed shuffled subset of 32 points from the 243-point grid, 32 random points and an 8-member, 4-generation constrained NSGA-II each receive the same three training scenes per family. The two stochastic methods share their initial eight points. A repeated grid has identical proposals and fresh evaluation scenarios. Training uses a balanced light panel, a 12-pixel side, 8 spp, 1,024 WLR draws, a 32-pixel spread map and probe grid 2. This is a smaller search budget than the prior full-grid study.

Each candidate gets the mean of the per-scene utility, the mean of z/(z+k) across WLR, forward spread, scene fire and motion with k = (.25,.15,.01,.10). Select by fewest failed scenes, lowest mean normalized violation, highest mean utility and earliest index. Freeze all six representatives before revealing six new scenes in a block. Limits for return, extinction and worst window are ≥.68, ≤.35 and ≤.02. A stricter diagnostic uses .70, .08 and .01. The screen volume is the union of origin-anchored boxes for feasible nondominated transformed mean objectives.

Test each representative at both 8 and 128 spp at fixed 16-pixel side, WLR 4,096, map 48 and probe grid 4. Scenes, fabricated proportions, yaw, lighting, observer and random seed match within each comparison. Unlike the split-stream experiment, these calls keep the production wavelength sequence. The score leader comparison ignores feasibility and breaks exact ties in method order. The paired bootstrap resamples 12 complete blocks (seed 151508), retaining all methods and their test scenes. The estimand includes variation in training, search and test panels. No test data feed back into the search. Smoke uses 2 blocks of 4 × 2 proposals with 1 train and 2 test scenes. Extended uses 32 blocks of 27 × 9 proposals with 6 train and 32 test scenes.

## Files in the data archive

| Location | Contents |
| --- | --- |
| spectral/ and deep/ | Protocol, ordered calls and compressed signals with flags, report, CSV and checksum |
| spectral/curves.csv, rates.csv, increments.csv | Finite-reference errors, SD components, apparent rates and paired differences |
| spectral/reference.csv, pool_sizes.csv, linear.csv | Primary and deeper anchors, subset sensitivity and linear Y pixel errors |
| spectral/panes.csv, pool_pairs.csv | Per-pane measurements and paired order-of-operations comparisons |
| spectral/controls.csv, null_pairs.csv | Bootstrap summaries and individual stationary, null fire and rocked comparisons |
| restarts/cache, locks | Unique raw reports and representative identities fixed before each test |
| restarts/proposals.csv, finals.csv, calls.csv | Full search histories, selected cuts and matched per-scene observations |
| restarts/blocks.csv, methods.csv, paired.csv, decisions.csv | Independent block results, aggregate statistics, contrasts and utility leaders |
| precision.json, convergence.html | Compact verified results and self-contained interactive report |
