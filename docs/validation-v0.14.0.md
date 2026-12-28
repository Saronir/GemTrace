# GemTrace v0.14.0 validation

This release adds a CPU research workflow, a local and offline research viewer and a linear camera comparison tool. The [protocol and commands](research.md) explain what is measured, the independent draws and the decision rule. The [reading guide](reading.md) identifies the earlier optical and statistical work.

## Locked design experiment

Three equal-budget methods evaluated 243 designs per family per block for three blocks. Of the 4,374 proposals some repeat across methods or blocks. Each saw three paired scenarios. Eighteen winners received a new 16-scene comparison. One from each method and family joined two older controls before 128 independent audit scenarios. The main test required mean directional return at least 0.68, mean extinction at most 0.35 and maximum direct window at most 0.02. Those exploratory limits followed a pilot with high studio extinction. We also evaluated stricter thresholds 0.70, 0.08 and 0.01.

|Design|Mean utility|WLR|Spread|Fire|Motion|Strict passes / 128|
|---|---:|---:|---:|---:|---:|---:|
|OEC grid|0.61037|0.22778|0.37834|0.01460|0.21051|70|
|OEC random|0.61516|0.22086|0.35972|0.01619|0.21585|55|
|OEC NSGA-II|0.61750|0.22337|0.40537|0.01391|0.23690|2|
|OEC control|0.61541|0.22352|0.42164|0.01493|0.20543|63|
|Round grid|0.55060|0.27822|0.18957|0.00946|0.19091|100|
|Round random|0.55109|0.27468|0.19248|0.00946|0.19107|104|
|Round NSGA-II|0.54855|0.27929|0.18979|0.00919|0.18853|104|
|Round control|0.57020|0.26613|0.23587|0.01056|0.19881|100|

All eight passed all 128 main draws. The simultaneous one-sided 95% lower bound is 0.96113 for each under this numerical protocol. All eight passed 12 lighting stress draws each. No strict count exceeded 104. The highest-scoring OEC exceeded the strict 1% window threshold in 125 cases. Its improvement over the earlier OEC was 0.00209 with a paired bootstrap interval of −0.00015 to 0.00435. The earlier modern control is outside the new search box and exceeded all three new modern representatives. These results do not establish a universally optimal geometry.

Mean feasible screen hypervolumes for grid, random and NSGA-II were 0.1909, 0.1988 and 0.2072 for OEC and 0.1506, 0.1554 and 0.1585 for modern. They summarize three blocks. The selected panel does not provide an independent experiment on optimizer superiority.

## Numerical fidelity

The 32 matched replays changed 23 of 256 joint tests from screen failure to audit success. On a separate 24-scene panel of eight designs the screen rejected 15 of 192 design–scene pairs. All passed at each finer setting. Ten screen failures involved windowing and five involved extinction. These are disagreements with finite numerical references.

At 24 pixels per side, 32 to 128 spectral paths per pixel lowered mean motion by 0.02092 and mean fire by 0.001026 across that independent panel. The paired 95% bootstrap intervals were −0.02621 to −0.01446 and −0.001232 to −0.000816, using scenes as the resampling unit. Diffuse WLR, angular spread, directional return and worst window were unchanged. A further increase in image and optical grid resolutions at fixed 128 paths per pixel changed motion by −0.00947. Numerical convergence remains open.

The screen picked the random OEC by utility on this panel. The dense reference picked the NSGA-II OEC. Their difference at the dense setting was 0.003884 with a pointwise paired interval of −0.000889 to 0.008089. This is a shortlist reranking diagnostic. Full dense optimization was not run.

## Integrity and tests

- Rebuilt the C++20 CPU release with GCC 14.2 and checked Make and CMake Release builds. All 18 tests passed in each build.
- Passed 67 viewer/CLI tests, seven experimental tests, four existing browser scenarios, the experimental offline and live browser checks and the new viewer and offline research controls at widths 390, 768 and 1280.
- Passed 12 research tests including constrained ordering, volume, binomial limits, random streams, cache integrity and synthetic camera recovery. The smoke workflow replays 140 evaluations from 132 distinct records. New Python modules passed Ruff checks.
- Verified all 15,650 logical calls against 15,164 distinct raw reports. There were 616,412,160 distinct-run scene paths, excluding optics grids, WLR and auxiliary images. No accepted run had a reported medium inconsistency or scene depth termination. Maximum main-study probe closure error was 3.78 × 10⁻¹⁵. Maximum unresolved probe weight was 5.41 × 10⁻¹⁰.
- Recomputed the [published-photo and optical benchmark](validation-v0.13.0.md). The generated bench.json matched the bundled version byte for byte. Four-zone ring MAE on 18 held-out stones was 0.04836 versus 0.05168 for the pooled profile. Disk rank correlation was only 0.218. No new specimen images were collected.
- The study uses CPU double. No native AMD HIP device or SDK was available for this validation. See [native validation](installation.md) before relying on a GPU build. No optical physics changes were made to the C++ transport in this release.
