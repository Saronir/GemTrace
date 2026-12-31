# GemTrace 0.26.0 validation

All new optical measurements in this release use the CPU renderer in double precision on Linux. The completed [angular experiment](certification.md) uses the full N2 panel. The remaining studies have reduced end-to-end tests and selected checks at work resolution.

## N2 at 53.75% lower halves

The shortened Old European cut passed the three joint criteria at every sampled orientation. No retained decision changed relative to the initial classification, and no orientation remained unresolved.

| Directions | Views | Refined | Minimum return | Maximum windowing | Maximum extinction |
|---|---:|---:|---:|---:|---:|
| Selection | 50 | 38 | 68.1641% | 1.1188% | 18.1818% |
| Interleaved audit | 45 | 39 | 68.1231% | 1.1253% | 20.0658% |
| Acceptance limits | | | ≥68% | ≤2% | ≤35% |

The **return margin of 0.1231 percentage points** is the tightest. At 0.1° tilt, yaws 12.5° and 32.5° attain the minimum to the reported precision. At the same tilt, 2.5° and 42.5° give the worst windowing and 37.5° the highest extinction. These measurements describe different poses. The return gate is the directional energy fraction at 550 nm. Weighted light return (WLR) is a different measure.

The run contains 285 camera captures with 63,037,440 spectral paths, and 653 additional grids with 28,081,152 directional probes. All 95 views have three lighting checks at 64 samples per pixel. No extinction value triggered the more expensive recheck. Return reached 384 samples per axis in 77 views. Three window checks reached 1,536 per axis. Replaying the cached raw results reproduced all tables, the report and checksums. The maximum absolute discrepancy reconstructing the native fire score from linear films was below 3.5 × 10⁻¹⁷.

The finite, symmetry-related poses are correlated. The numerical decision rule gives no probability of a violation between poses. It also gives no guarantee under manufacturing perturbations or actual camera conditions. The audit supports keeping the shorter N2 in the comparison with original N2. It cannot establish which geometry is preferable or identify a global optimum.

## Software checks

- Built the CPU executable with GNU Make and CMake. All 20 native CTest tests passed.
- Python discovery ran 162 tests with five skips for separately invoked viewer checks. The other tests passed. A subsequent synthetic regression on the 129-frame work timeline also passed, including the [known aliasing case](scintillation.md).
- The 72 command-line and viewer checks also passed across runs. Two renderer cases exceeded their original 20-second timeout under concurrent load and passed separately with that same timeout.
- Tested the two new viewer dashboards in Chromium with the saved 95-view and small scintillation datasets. Covered dataset switching, live and offline rendering, geometry links, CSV and narrow-screen layouts.
- Checked the upgrade patch against the archived 0.25.0 source. Compared the resulting 420 files with the source ZIP, and replayed the separate N2 archive after fresh extraction.
- Ran the complete four-study smoke workflow using 201 captures, 8,771,328 spectral paths and 48 supplementary grids. Replayed the output and checked the review export.
- Ran the [scintillation smoke workflow](scintillation.md) using 44 captures and 470,016 spectral paths. Verified the stored films on replay. Tested a joint detached launch with a short time budget, pause, cache reuse, resume and separate verified exports.
- Checked full spatial sizes independently. A 192 × 192 detector capture used 3,538,944 spectral paths and a 384 × 384 capture used 14,155,776. Both used 16 samples per pixel and produced finite matched 24 × 24 detector signals. The maximum absolute native fire reconstruction difference for these cases was below 1.5 × 10⁻¹⁶.
- Tested flash tracking against synthetic moving, stationary, boundary and exposure cases. The comparison command recovered one pulse from a synthetic test recording. No real camera measurements were supplied.

## Scope

The full work campaigns require up to 25,169,190,912 spectral paths combined, plus direction and literature probes. They are provided for a separate run. These checks do not establish convergence at all work budgets, out-of-sample optimizer performance, perceptual validity or agreement with a real stone. No HIP device was tested in this release.
