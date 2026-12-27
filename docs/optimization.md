# Cut optimization

The [rocking guide](rocking.md) explains multi-angle and multi-light scoring. The new `motion` preset gives all weight to adjacent facet luminance change. `robust` uses 60% fire, 15% motion, 15% internal return and 10% brightness. Choose views and lights before setting `--risk` or `--limit-scope worst`. Read the [matched OEC and brilliant study](validation-v0.9.0.md) to reproduce both searches.

**Optimize** compares variations of the current procedural cut under the same lighting, material, camera and filters. The score reflects the chosen priorities. It has no gemological grading scale. Read [optical measurements](performance.md) for the definitions of each metric and the limits of the directional model.

[N3 fluorescence](fluorescence.md) follows the active diamond and lighting controls. Each candidate recomputes its own UV absorption. The grid and recheck JSON records include the measured UV-off deltas in their metrics. The top-level pump budget describes the starting geometry. Generated blue light affects spectral appearance metrics. Only passive transport counts toward minimum light return, including any explicit visible extinction. In **Compare**, switch among the combined render, UV-off reference and isolated emission for each evaluated design. Apply a cut and run **Measure** for higher sampling.

## First search

1. Choose a cut and material in the viewer. Start with the default 3 steps on each axis for 27 designs including the starting cut. Set a span to zero to hold its parameter fixed.
2. Choose **Face-up** or **Current view**, then pick an objective. You can set limits for minimum internal light return, minimum carat weight and maximum depth in millimetres. Zero disables each constraint.
3. Choose **Optimize cut**. The viewer runs one job at a time. **Stop** cancels the current job. A previous successful result stays available until its replacement succeeds.
4. Compare the selected cut with the starting cut. Toggle the spectral view, direct window or return maps. The images use the same sampling pass as the comparison table, which shows changes in the original units or percentage points (pp). Select any feasible row to inspect it. Filter by the Pareto frontier, rechecked cuts or exclusions.
5. Use **Apply & render** for a full preview in beauty mode with your current Render camera. This sets the table, crown, pavilion, culet and, where supported, lower half values. **Undo cut** restores the search baseline. **Restore starting cut** also works from the Optimize panel. Changing cut families disables applying the older results. A changed setting marks the existing report as stale.
6. Save **JSON** for complete settings and per-view counts or **CSV** for the candidate table, including both passes. Export before replacing the result or closing the viewer. Use **Measure** at higher quality to check any design you apply.

## Old European fire experiment

Choose **Load OEC fire experiment** under **Optimize**, or start the viewer with `--preset oec-fire`. This is the complete first pass from the project folder.

```bash
./build/gemtrace optimize --cut old-european --material diamond --diameter 6.5 --girdle .03 \
    --table .465 --crown 41 --pavilion 40.5 --culet .06 --lower-half .50 \
    --table-span .065 --crown-span 3 --pavilion-span 1.5 --culet-span .04 --lower-half-span .10 \
    --objective fire --min-return .75 --max-extinction .02 --max-window .01 \
    --steps 3 --confirm 10 --width 40 --spp 32 --probe-grid 2 --seed 42 \
    --light studio --background dark --yaw 25 --elevation 89.9 --output renders/local/oec/grid.json
```

| Axis | First grid | Finer grid |
|---|---|---|
| Table | 40%, 46.5%, 53% | 44.5%, 46%, 47.5% |
| Crown | 38°, 41°, 44° | 38°, 38.75°, 39.5° |
| Pavilion | 39°, 40.5°, 42° | 41.5°, 41.75°, 42° |
| Culet | 2%, 6%, 10% | 2%, 3%, 4% |
| Lower half | 40%, 50%, 60% | 40%, 46%, 52% |

The second grid (`--preset oec-refine`) uses seed 104 and the same limits. The two presets set the starting geometry to the midpoint of their respective grids, so the baseline for each search differs from the original reference OEC. The [experiment report](validation-v0.8.1.md) compares the finalists and references at matched sampling.

- **Culet and lower half** use fractions in the CLI and the viewer's shape controls. Enter 0.06 for a 6% culet and 0.50 for 50% lower halves. Both spans start at zero. See [facet construction](geometry.md#lower-halves-and-culet) for supported families and bounds.
- **Maximum extinction** limits the fraction of interior pixels with luminance at or below 10% of the mean. This is a spectral image statistic under the chosen light. It differs from the material absorption control.
- **Maximum window** limits the whole-stone direct window in the current view **and** each of the five views in the tilt sweep. The optimizer checks the larger of `window` and `worst_window`. It uses the same probe and wavelength as the return floor.
- The CLI takes fractions for both caps. The viewer takes percentages. Zero allows no dark pixels or direct window respectively. One (100% in the viewer) disables the corresponding cap. Each active limit is inclusive and checked on unrounded measurements on both passes. A cut that fails its recheck loses eligibility and frees that slot for the next candidate. An empty feasible set has no winner.
- Candidate JSON and CSV rows contain `culet` and, for supported cuts, `lower_half`. The starting geometry is in `cut_parameters.culet_ratio` and `cut_parameters.lower_half_ratio`. The search records both spans and both limits. CSV includes both sets of optical measurements for rechecked cuts.

## Fluorescence objectives

Start the viewer with `python3 tools/viewer.py --port 0 --preset glow` or choose **Maximum glow** in **Optimize**. If prompted, choose **Use mixed N3 light** on a diamond. This sets UV power to 0.30, visible light to 0.45, N3 uptake to 0.4 mm⁻¹, photon yield to 80% and quenching to 0%. The **Shadow lift** preset uses the same paired measurements.

| Objective | CLI | Signal |
| --- | --- | --- |
| Maximum glow | `--objective glow` | Mean interior Y with UV minus mean Y without UV |
| Shadow lift | `--objective lift` | Tenth percentile of interior Y with UV minus the UV-off tenth percentile |

Both signals use absolute linear-light differences. This lets you optimize a UV-only scene with a black reference. The brightest stone in mixed light can be a different cut. To prioritize total brightness, use the **Brightness** custom weight. Shadow lift compares percentiles across the stone. The pixels at the tenth percentile can change between views.

To reproduce the quick Glow preset on CPU, use the following command.

```bash
./build/gemtrace optimize --cut old-european --culet .12 --material diamond \
    --objective glow --min-return .65 --max-contrast-loss .10 \
    --fluorescence n3 --uv-power .30 --visible-scale .45 --quantum-yield .8 \
    --light soft-window --light-size 1.1 --light-fill .05 --light-rotation 20 \
    --yaw 25 --elevation 89.9 --background dark --exposure .7 \
    --width 32 --spp 16 --steps 3 --confirm 3 --previews on \
    --output renders/local/glow/search.json
```

**Max. contrast loss** limits UV-off percentile contrast minus combined contrast. The viewer accepts percentage points. Enter 10 for a loss of at most 10 points, or specify `--max-contrast-loss .10` in the CLI. A limit of zero permits unchanged or higher contrast. The default of 100 points (CLI 1) disables this constraint. Any active limit and any nonzero fluorescence weight require N3, positive UV power, uptake and quantum yield, and quenching below 100%.

A design must pass both limits on the initial grid and any recheck. An exact tie with a limit passes. A failed recheck frees its challenger slot. The optimizer reports no winner if there is no qualifying design. The return calculation excludes emitted light. Contrast describes the combined image relative to each cut’s own UV-off reference. A black UV-off view has zero contrast in this model, so the contrast limit is most useful with visible light.

In a fluorescence search the plot shows added Y or P10 lift against passive return. When both weights are positive it shows the one with the larger weight, using lift for a tie. CSV includes the paired UV-off measurements and signed changes for both passes. A positive `delta_contrast` means contrast increased. The corresponding JSON fields are under each candidate’s `metrics.fluorescence` or `confirmation.fluorescence`. Review the [higher-sampling example](validation-v0.8.0.md) before interpreting small differences.

## Maximum fire at a specified light return

Choose **Maximum fire** in the viewer and enter a percentage in **Min. light return · %**. In the CLI, `--objective fire` scores the [dispersion-induced colour difference](performance.md#spectral-metrics) alone. The score F / (0.01 + F) increases with fire F. Sparkle also considers scintillation, return, contrast and brightness.

The example below searches 27 Old European diamond cuts while retaining a 12% culet. In the viewer, click **Face up** in Render first to set the yaw to 0°, then use **Face-up** in Optimize. Choose the middle sampling level, three steps and three challengers. Use the lighting, spans and minimum shown here.

```bash
./build/gemtrace optimize --cut old-european --material diamond --culet .12 \
    --light stripboxes --light-size .8 --light-fill .25 --light-rotation 20 \
    --background dark --exposure .7 --yaw 0 --probe-nm 550 \
    --table-span .04 --crown-span 3 --pavilion-span 2 --steps 3 --confirm 3 \
    --objective fire --min-return .65 --previews on --output renders/local/fire/search.json
```

Enter **65** in the viewer for this example. The CLI, HTTP API, JSON and CSV use fractions from 0 to 1. A fraction of 0.65 includes an exact 65% result. GemTrace compares the unrounded return with the specified minimum. Zero is the default. A positive limit works with any preset or custom weights, independently of the return weight.

The constraint uses the internal upper exit fraction at the selected probe wavelength for the chosen camera. It excludes surface glare and uses scalar, unpolarized directional rays with the ordinary refractive index. The five-view windowing sweep, mean Y and spectral illumination are separate measurements. A return percentage under one view and probe wavelength cannot guarantee a particular visual brightness in all lighting.

The grid excludes designs below the minimum before ranking. If a challenger drops below it on the denser recheck, the next ranked challenger is tested until the requested number qualify or no more remain. This can require extra evaluations. A grid failure stays excluded even if a subsequent reference measurement of the baseline passes. If all rechecked candidates fail, the winner is null. Use `--confirm 0` for a single-pass comparison.

The interactive plot separates the grid from the recheck. Crosses include exclusions at either stage. The return and fire columns show the latest evaluation of eligible cuts and the failing pass for exclusions. In JSON, `grid_feasible` and `grid_rank` preserve screening results, while `feasible`, `eligible`, `rank` and `pareto` reflect the remaining designs after any failed confirmations. Ranks and Pareto membership use initial grid values for consistency. Among those remaining, designs outside the shortlist have only their initial measurement. Use `winner_id` to find the selected design, then check `confirmation` when present. CSV margins equal measured return minus the minimum in fractional units. Multiply by 100 for percentage points.

Disabling dispersion gives zero fire. The viewer warns when this leaves no fire signal. Seeds, resolution, orientation and light sources can alter the ranking. Remeasure close choices at higher quality.

## Example with an emerald-cut sapphire

Start with a 36° pavilion. Hold the table and crown fixed and sample pavilion angles from 30° to 42° in steps of 2°. This example deliberately starts shallow to make a change in windowing easy to see.

```bash
./build/gemtrace optimize --cut emerald --material sapphire --pavilion 36 \
    --pavilion-span 6 --crown-span 0 --table-span 0 --steps 7 \
    --objective window --light soft-window --background light \
    --width 96 --spp 32 --confirm 1 --previews on \
    --output renders/local/sapphire/search.json
```

The program prints the selected geometry flags or reports that no design satisfies the limits. The JSON records candidate IDs (offsets into the candidates array), eligibility, exclusion reasons, construction parameters, estimates of depth, volume and mass, scores, optical measurements, ranks and Pareto membership. Candidate 0 always represents the starting geometry. The top-level geometry, performance and render statistics describe that starting cut on the initial pass. Look under `optimization` for the selected ID, all candidates, total spectral path count, depth stops and elapsed time. A null `winner_id` indicates that no cut qualified.

The optional `--previews on` writes three PNGs per passive evaluation. With N3 enabled it also saves matched `-uv-off.png` and `-emission.png` files. For example, `search-check-6.png`, `search-check-6-window.png` and `search-check-6-return.png` show the confirmation of candidate 6. The corresponding initial images use `grid` in place of `check`. The viewer requests these automatically. The CLI defaults to JSON alone. Use a separate output directory per search if you want to keep all images.

## Search space and constraints

Each active axis uses an odd count of evenly spaced values centred on the original value. A table span of 0.03 around 0.58 covers 0.55 to 0.61. Angles and angular spans are in degrees. The defaults are ±0.03 for table, ±2° for crown and ±1.5° for pavilion. Choose 3, 5 or 7 steps per active axis, giving up to 16,807 cuts across five axes. Start at 3 steps for 243 cuts with all five axes active. Each increase multiplies render time and preview storage. Keep at least one axis active. The viewer checks the range so the selected result can be applied to its controls.

The search retains the family, width, length ratio, girdle, corner and material settings. Each candidate is constructed and validated by the existing geometry code. Depth is the full Y extent, and mass in carats is volume in mm³ times density in g/cm³ divided by 200. A mass constraint requires known density. Neither rough geometry nor manufacturing yield is modelled. The optimizer accepts procedural cuts only. Use `analyze` for an imported convex OBJ.

Invalid candidate geometries and constraint violations are recorded. The starting cut must be constructible and is always measured for comparison, even when outside the constraints. Transport failures stop the job. A change of backend, device or precision between evaluations also stops it.

## Scoring

Scores are weighted means of up to thirteen quantities, with larger values preferred. Default weights and the soft scales for brightness, fire and colour are design choices. You can change the weights in **Custom weights** or with `--weights`. The table order is the CLI order. Positive weights enable an objective for Pareto comparison. At least one must be positive.

| Component | Quantity scored | Balanced | Return | Fire | Window | Sparkle | Colour |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Return | Upper exit fraction | 30 | 100 | 0 | 0 | 15 | 10 |
| Brightness | Y / (1 + Y) | 15 | 0 | 0 | 0 | 10 | 10 |
| Contrast | Percentile contrast | 10 | 0 | 0 | 0 | 15 | 5 |
| Fire | F / (0.01 + F) | 10 | 0 | 100 | 0 | 30 | 0 |
| Scintillation | Normalized light-turn difference | 10 | 0 | 0 | 0 | 30 | 0 |
| Colour | C / (0.05 + C) | 0 | 0 | 0 | 0 | 0 | 45 |
| Low extinction | 1 − dark area | 5 | 0 | 0 | 0 | 0 | 5 |
| Low windowing | 1 − largest whole-stone window across the sweep and any rocking panes | 15 | 0 | 0 | 100 | 0 | 20 |
| Volume | V / (V + starting V) | 5 | 0 | 0 | 0 | 0 | 5 |
| Shallow depth | Starting depth / (starting depth + depth) | 0 | 0 | 0 | 0 | 0 | 0 |

The original ten-weight format stays valid. To add fluorescence terms, append two weights in order, **glow** and **lift**. Each uses the monotone score `x / (0.01 + abs(x))` for its signed linear-light difference x. The scale 0.01 is a mixing choice. Glow and lift have zero weight in all six presets above. Each new single-objective preset assigns 100 to its own signal and zero to every other term.

Append a thirteenth weight after glow and lift to include **motion** in a custom score. Set both fluorescence weights to zero for passive studies. Motion needs at least three views per arc.

The viewer accepts weights from 0 to 100. The CLI accepts values through 1,000,000. For example, the following search prioritizes return and low windowing with a smaller preference for shallow depth.

```bash
./build/gemtrace optimize --cut round --material diamond --light soft-window \
    --weights 50,0,0,0,0,0,0,35,0,15 --min-carat 0.95 --max-depth-mm 4.1 \
    --output renders/local/round-search.json
```

A feasible design is on the Pareto frontier if no other feasible design equals or exceeds it on every active quantity and exceeds it on at least one. The frontier can be large with many active objectives. The weighted score orders the initial grid. Exact ties retain evaluation order, with the original design first.

## Sampling and confirmation

The CLI defaults to a square 40-pixel view at 32 samples per pixel (spp), a 2 × 2 directional grid per pixel, 89.9° elevation and a depth cap of 192. The viewer uses 32 px at 16 spp, 40 px at 32 spp or 64 px at 96 spp. The CLI retains studio lighting and dark surroundings unless specified. The viewer starts with soft-window lighting and light surroundings.

Every initial evaluation uses the same seed. By default the three highest-scoring eligible challengers and the baseline are measured again with seed + 1, four times the spectral spp and double the directional grid on each axis. Choose `--confirm 0` to skip this pass or 1–10 for a shortlist. Confirmation requires a starting `--probe-grid` of 2 or 4. If there is at least one feasible candidate, the highest confirmed score among eligible finalists wins. With confirmation off, the first eligible design by initial rank wins. The initial grid rank is also saved in the report. The viewer compares each candidate against the baseline from the same pass.

The selected design is the best sampled choice under these settings. The shortlist can miss a strong candidate. Increase resolution, vary the seed, test several lighting setups, and narrow the spans around promising designs before drawing conclusions. Colours depend on the material data. A colour score measures distance from the light's white point and does not constrain hue. A directional return optimum can still look dark under a particular light.
