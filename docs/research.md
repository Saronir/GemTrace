# Robust faceted optical design

Open the saved study with `python3 tools/viewer.py --binary build/gemtrace --port 0 --preset research`. No new render is needed. The view shows one locked selection per family and method plus the two v0.12 controls. Adjust the four priorities or explore joint limits. A changed slider uses the individual held-out records. It never rewrites a locked selection or grants a fresh statistical guarantee.

Read the [numerical results](validation-v0.14.0.md), [reading guide](reading.md), [BibTeX](references.bib), [scene definitions](performance.md), [motion method](rocking.md) and [literature reconstruction](literature.md).

## Reproduce the full study

Work from the repository root with Python 3.10+ on Linux. The runner and viewer use the standard library. Install the scientific packages for inference and camera processing. The new scripts do not change the machine's Python environment.

```bash
make -j4
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install numpy scipy pillow
python3 -m unittest discover -s tests -p test_research.py

python3 -m tools.research.run --profile smoke --output results/smoke --jobs 4
python3 -m tools.research.analyze --data results/smoke

out=results/robust-20261227
python3 -m tools.research.run --binary build/gemtrace --profile study \
  --jobs 8 --seed 20261227 --output "$out"
python3 -m tools.research.confirm --data "$out" --jobs 8 --n 24
python3 -m tools.research.analyze --data "$out"
python3 -m tools.research.raw --data "$out" --pack
python3 -m tools.research.raw --data "$out"
python3 tools/experiment.py --binary build/gemtrace --output results/photo --threads 2
```

Open the generated `study.html` locally. Each offline report is self-contained. The viewer route serves the bundled summary from `tools/reference/research.json`. A new analysis writes its own summary beside the data. The v0.14 CPU study uses one renderer thread per call. Choose an appropriate job count for your workstation. Render and analysis can take much longer than a smoke test. Every run keeps its raw cache until you remove it. Use a different output directory when changing the binary, Python version, profile, seed, constraints or protocol. Repeating an identical command after interruption reuses verified results. Avoid two simultaneous writers to the same stage.

### Reanalyse the data release without tracing

After extracting the companion data ZIP, let `data` point to the folder containing `manifest.json`. Use a working copy if preserving the original checksums. No binary or device is required.

```bash
data=GemTrace-study/data
python3 -m tools.research.raw --data "$data"
python3 -m tools.research.confirm --read-only --n 24 --data "$data"
python3 -m tools.research.analyze --data "$data"
```

`raw` checks every record against the executable digest and flags, verifies the record checksum, recomputes scalar metrics from renderer reports and checks the join to each evaluation. It does not run the binary. The analysis regenerates scenario inputs, checks per-view reductions, call counts, constraints, archive ranks, winners and lock, and writes the summaries. A local cache contains one JSON per key. The portable archive contains one JSON object per line with the same flags and record.

## Experimental protocol

|Profile|Population × generations|Blocks|Screen per design|Selection|Audit|Stress and repeats per setting|
|---|---:|---:|---:|---:|---:|---:|
|smoke|4 × 2|1|1|2|3|2|
|pilot|16 × 2|2|3|8|24|6|
|study|27 × 9|3|3|16|128|12|
|extended|27 × 9|10|6|64|512|32|

The full grid uses three levels in each of five dimensions. Smaller profiles use a fixed shuffled subset. The evolutionary search uses NSGA-II ranking, crowding and elitist survival with arithmetic crossover and Gaussian mutation. Random search and NSGA-II share their first population. Each family, method and block has an independent archive. All methods within a block share screen draws. No design repeats within one archive. Budgets count requested evaluations even when the renderer can reuse identical inputs. Wall time is not matched.

The scenario generator in [design.py](../tools/research/design.py) uses keyed Python pseudorandom streams. Every draw has independent bounded perturbations for table, crown, pavilion, culet, lower half and girdle. A culet below zero is projected to zero. Other perturbed proportions may cross the nominal box. The search covers a fixed 6.5 mm diameter and separate five-dimensional family boxes. Screen lights alternate studio, soft window and stripboxes. The independent selection and audit use uniform draws from the same three. Light tent, office and warm are a separate stress set. Each camera arc uses one axis, three views at −8, 0, 8 degrees and a five-view direct-window sweep. Observer opacity is 0.75. Half-angle varies from 10 to 20 degrees. Yaw covers one symmetry period and light rotation covers a full turn.

The raw objective vector uses diffuse WLR and the within-scene combination of 75% mean plus 25% minimum for forward spread, scene fire and facet motion. The latter has two transitions. Forward spread counts paired displacements over 6.4 mm using scale 113, calibrated against Sasián Fig. 19. The index-law comparison is an alternative diagnostic. Common utility is the average of v/(v+k) across objectives with k = 0.25, 0.15, 0.010, 0.10 respectively. Average scenario utilities after transforming each response. Raw mean objectives determine Pareto rank.

The main test uses minimum mean directional return 0.68, maximum mean extinction 0.35 and maximum any-view window 0.02. A strict retrospective test uses 0.70, 0.08 and 0.01. For a separate run change the main thresholds with `--limits 0.70 0.08 0.01`. Comparator priority is lower failure count, lower mean sum of fractional exceedances, then Pareto dominance for fronts or higher mean utility for selecting a single representative. The final tiebreaker for selection is the earliest ID. Empty feasible fronts have zero hypervolume. A search still sends its least-violating representative to selection. It can fail the audit.

The six method representatives are locked with two controls before the audit. For s successes in n independent scenes, use the 0.05/8 lower quantile of Beta(s,n−s+1), zero for s = 0. Require the simultaneous bound to reach 0.95. This statement covers the original joint event and numerical settings under the stipulated simulation law. Only the main test has this guarantee. Paired intervals resample complete scene indices, with 10,000 percentile bootstrap resamples and a second t interval. Fixed-scene replicates vary only seed. All cross-method claims are conditional on this panel.

## Data dictionary

|File|Unit of observation and interpretation|
|---|---|
|manifest.json, locked.json|Protocol, seeds, executable digest, tolerances, search boxes and frozen geometry|
|candidates.csv|One budgeted proposal. Rank zero is the first constrained front. Winner indicates advancement to selection|
|shortlist.csv, search.csv|Selection results and per-block screen counts, dominated volume and screen choice|
|runs.csv|One logical renderer evaluation. Join views by run, raw JSON by key, design metadata by design and pairs by stage, level, block and i|
|panes.csv|Three rows per run. Motion and matched-facet fields are empty on the first frame. The opt columns are from the angular map|
|sweeps.csv|Five direct-window probe rows per run|
|finalists.csv, by-light.csv|Locked-design estimates, sampling SEs, quantiles, reliability, failure counts and lighting subsets. The main lower bound is family_lower|
|paired.csv|All unordered design pairs, signed a − b. Low and high are paired bootstrap endpoints. Independent SE sets covariance to zero|
|repeats.csv|Seed repeats on the two historical controls at fixed geometry, lighting, yaw, pose and observer|
|sensitivity.csv|Retrospective joint pass counts for 576 distinct threshold triples per design. Changing a threshold after seeing results is exploratory|
|fidelity.csv|Replays, rank agreement and descriptive preference regret. The new-scenes row uses the remaining audit draws|
|confirm/|Separate scenario bank and levels. Effects are later minus earlier, averaged across all eight designs within scene. Regret includes 1,000 overlapping random half splits. The split quantiles do not give confidence limits|
|records.jsonl.gz|One complete native report per unique key across the main and confirmation stages|
|summary.json, study.html|Compact summary and standalone interactive reader|

All lengths in the design tables are fractions except diameter in mm. Angles are degrees. Scores, probabilities and area fractions are dimensionless. The nominal carat estimate is informational. Repeated rows across methods, nested views and spectral lanes do not increase the number of independent scenes.

## Linear camera comparison

Generate a worked acquisition template and execute a synthetic recovery check.

```bash
python3 -m tools.research.capture --fixture results/synthetic-input --output results/synthetic-recovery
python3 -m tools.research.capture --input results/synthetic-input/capture.json --output results/replay
```

For measurements use a new folder and set kind to `measurement`. Keep the original captures outside the analysis folder. Document camera, independently measured stone, band, fixed exposure, gain, light, registration method and a prediction ID. Verify sensor linearity and convert the dark, uniform flat and camera images to finite uncompressed two-dimensional NumPy arrays in the same sensor units. Calibration arrays must match shape and operating conditions. Supply the saturation value and flat radiance expressed in the same scale as the predictions. Avoid automatic gain, white balance, tone curves and display JPEGs.

A sequence lists at least two distinct ordered angles. Record at least two independent reacquisitions with the same angle list. Each frame has paths relative to the JSON directory. Registration entries are [centre column, centre row, radius, clockwise roll in degrees] in zero-based pixel-centre coordinates. Determine them from independent landmarks. The transform maps a canonical unit disk to a similarity transform in each image. Strong foreshortening or lens distortion needs independent rectification first. The tool interpolates at a common disk sampling grid. It rejects frames with over 1% missing or near-clipped support and does not infer a missing dark signal.

For matched monochrome simulations use a nonnegative prediction array in the same units. Alternatively render each pose using `gemtrace render --linear --width 512 --height 512 --output pose.png` and supply the sibling linear RGB PFM as a prediction with band `linear RGB Y`. This assumes an independently calibrated Y-equivalent response. The PFM reader uses the little-endian format written by GemTrace, flips the row order and projects linear RGB with weights 0.2126, 0.7152, 0.0722. Do not compare an arbitrary sensor channel to photopic Y without spectral calibration.

The correction is (raw − dark) × flat radiance / (flat − dark). Retain negative fluctuations. The output contains measured and predicted disk means, nine equal-width annuli out to the unit edge, signed prediction minus measurement, pixel MAE and a consecutive-frame change ratio on shared valid support. The latter uses the sum of absolute pixel differences over the sum of absolute pixel values in both frames. It differs from the simulator's physical-facet motion score. Repeatability SD and SE are per angle. Repeated copies of one acquisition are not independent. This workflow is a bridge to a future experiment. It supplies neither measured response curves nor physical specimens.
