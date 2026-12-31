# GemTrace 0.28.0 | Validation record

## Completed directional audit

The fixed Old European diamond `oec-steep` has a 48.01612494% table, 40.2167372818° crown, 39.573725662° pavilion, 3.98499953% culet, 53.75% lower halves, 3% girdle and 6.5 mm diameter. It was chosen after the previous exploratory screen. The [research plan](focus28.md) separates this nominal check from tests of cutting errors.

| Quantity | Observed extreme | Yaw | Tilt | Required | Margin in percentage points |
|---|---:|---:|---:|---:|---:|
| Minimum directional return | 69.4573% | 27.5° | 8° | ≥68% | 1.4573 |
| Maximum direct windowing | 1.1249% | 12.5° | 0.1° | ≤2% | 0.8751 |
| Maximum extinction | 16.8831% | 32.5° | 2° | ≤35% | 18.1169 |

All 50 original and 45 interleaved poses passed. No decisions flipped, no cases remained unresolved and six positions received extra geometric refinement. The maximum extinction occurred under studio lighting. The three lights were studio, soft-window and stripboxes. Per light and pose the run used one 24 × 24, 64 spp rocking capture with three panes and two spectral films per pane. Only the requested pane enters the directional test. None triggered the 31% extinction recheck. The full audit used seed 2801, 285 captures, 63,037,440 spectral paths, 582 directional grids and 17,611,776 grid positions including misses. Four phase shifts of a 96 × 96 grid give the centered 192 × 192 return. See the [refinement criteria](certification.md).

### Cross-check against earlier stones

| Nominal design | Worst 192-grid return | Worst retained return | Refined poses | Classification flips |
|---|---:|---:|---:|---:|
| Short N2, 39.373725662° | 68.1567% | 68.1231% | 77 | 0 |
| P008 | 67.9603% | 68.0648% | 95 | 6 |
| Short N2, 39.573725662° | 69.4088% | 69.4573% | 6 | 0 |

Earlier results come from `tools/reference/n2-5375.json` and `p008.json`. The new `steep.json` holds the full audit summary. Geometry is deterministic. The old and new spectral samples use different seeds. At the common 192 grid the steeper design reproduced the earlier 69.4088% minimum at 22.5° yaw and 8° tilt. That position rose to 69.5166% at 384. The minimum then moved to 27.5° yaw, 8° tilt, which remained at 192. An adaptive minimum is a finite-grid estimate. The weakest tested tilt for the steeper stone sits at the boundary of the range. A useful next check would extend tilt beyond 8° with fresh yaw positions while keeping this original result locked.

## Numerical checks

- The full smoke profile was acquired, paused after 129 captures and resumed for 25 more. A fresh uninterrupted run also passed. Replay verified 154 captures, 3,469,824 paths, 17 extra grids and 59,904 probe positions. Maximum absolute fire reconstruction residual was $3.13\times10^{-17}$ or less. The directional run's residual was below $3.48\times10^{-17}$. These check agreement between two reductions of the same samples.
- A pilot of **only transport and influence** produced 78 captures and 8,318,976 spectral paths, including 12 matched-cost records. A CSV header discrepancy between fresh native JSON and cached JSON was corrected by ordering the diagnostic fields. Replays then agreed byte for byte. A modified smoke stress table was rejected.
- The selected stripbox guard case gave one path with 89.92188% of interior luminance. Omitting it in the diagnostic changed the dark count from 242 of 308 to zero. With continuation through total internal reflection the largest share was 0.62653% and the extinction was zero. Diagnostic recording preserved the linear signal CSV exactly. This selected case cannot measure frequency.
- The render script was exercised at 512 × 512 and 128 spp with 33,554,432 spectral paths. The CPU reported zero depth terminations and zero medium errors. The default 2,048 spp arguments were separately checked.

### Pilot precision versus reference agreement

At 16 × 16 pixels under stripboxes, the standard reference arm used 64 spp and the work-matched comparison used 56 spp. Each ratio below divides the continuation result by standard. The finite reference was pooled from two independent 256 spp exposures. Six pairs per row are a software and protocol check. The work study uses a larger reference, more independent repeats, more geometries and a second light.

| Geometry | Surface hits | Fire SD | Fire RMSE |
|---|---:|---:|---:|
| Steeper short N2 | 1.026 | 0.636 | 1.186 |
| Original N2 | 1.023 | 0.831 | 1.078 |

Lower spread coexisted with larger error against the finite reference. For the steeper stone, mean signed fire error went from +0.000864 to +0.001885. This pilot cannot establish the sign of the true bias. Keep the default policy unchanged pending the work run.

### Detector control in the reduced example

For the steeper stone, the smoke run used two studio movie blocks with five poses at 2° spacing. At 24 × 24 binned to 12 × 12, the same frames gave a pixel SD of 1.1533 before saturation and 0.6838 with a site limit of 4. That is a 64.8% reduction in mean pixel variance. Mean brightness fell from 1.2980 to 0.9746, a 24.9% loss. The limit affected 32.71% of visible output cells. This is an example of clipping changing the quantity being measured. Two blocks do not establish a variance reduction method.

The two registered 12 × 12 exposures gave the same mean brightness of 1.3101 whether pooled before or after scoring. Pooling first gave 1.50 detected onsets per second, while averaging separate scores gave 2.75. These counts illustrate nonlinear processing at a very coarse cadence. The work study tests finer sampling on new settings.

## Reproduction

The CPU build and 20 Make test executables passed. The CMake Release build and installation also passed. Python discovery ran 204 tests with five skips for separately invoked CLI and browser checks. The Focus, Certification and Validation browser checks passed using headless Chromium. Focus included live updates, the saved 95-view link, mobile width, offline use, CSV, cut transfer and both path controls. All four main viewer browser tests passed. The standalone viewer and renderer suite passed all 72 tests. Two CPU-intensive rocking tests initially exceeded 20 seconds each during concurrent browser rendering. The complete rerun passed without changing those time limits. A further preset test verified the unrounded proportions and default render arguments for all four OECs. Each also passed a native 32 × 32, 16 spp render.

```bash
make -j"$(nproc)"
make test
python3 -m unittest discover -s tests -p 'test_*.py'
python3 tests/test_viewer.py --binary build/gemtrace
python3 tools/verify_transport28.py --binary build/gemtrace

# These require Playwright and a Chromium installation.
python3 tests/test_focus_browser.py
python3 tests/test_certification_browser.py
python3 tests/test_validation_browser.py
python3 tests/test_viewer_browser.py --binary build/gemtrace

# Replay the separate evidence archive after unpacking it into results/
GEMTRACE_PROFILE=steep bash examples/certification-work.sh verify
GEMTRACE_PROFILE=smoke bash examples/focus-work.sh verify
python3 tools/verify_channels28.py verify

# Reacquire the two-stage pilot in an empty directory
python3 tools/verify_channels28.py run --out results/new-channels
python3 tools/verify_channels28.py verify --out results/new-channels
```

The work profile, full fabrication comparison, complete 1/64° movie study, physical detector calibration and hardware HIP tests were not performed for these results. The new transport policy and diagnostics are CPU double experiments. No physical gemstone or manufacturing yield was measured.
