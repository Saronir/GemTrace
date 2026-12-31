# GemTrace 0.29.0 verification record

## Scope

The four studies are implemented and the small end-to-end workflow has run. **The full overnight profile is pending.** The numerical plots in the release use v0.28 data identified in [the study guide](paired29.md). The packaged v0.29 dataset is a smoke test. Neither the smoke outcomes nor the construction checks support choosing a winner.

| Test | Result |
|---|---|
| CPU double, full smoke profile | 444 distinct native captures, 9,787,392 spectral paths, 48 additional grids, 110,592 positions |
| Maximum absolute native versus reconstructed pane fire | 4.52 × 10⁻¹⁷ or less |
| Table replay | 19 CSVs, summary and offline report matched their stamps on replay |
| Independent acquisitions | Same numerical results from the uninterrupted and resumed cache with the final reduction code. Only measured durations and ratios of durations differed. |
| Pause and concurrency | A timed pause retained its cache. The detached worker resumed through verification. A second writer was rejected. |
| Overnight inputs | All 192 perturbed input geometries constructed successfully at 24 × 24 directional resolution. Eight additional native calls exercised 24, 32 and 64 pixel captures with the overnight settings, including the 15.671875° stress pose. |
| Sample archive | Compact ZIP contained 24 files with valid CRCs, including the manifest, progress and completion records. |

The path ceiling exceeds the smoke result because equal rounded budgets reuse the same continuation captures. Resuming preserves a binary fingerprint and the exact manifest. C++ and Python fire agreement checks two reductions of the same linear signal. The validation uses CPU execution. GPU tests are portable host-side checks only. This release has no new physical measurements.

## Build and regression checks

- Release builds succeeded under Make and CMake. All 20 native test executables passed. The CMake installation was checked separately.
- Python discovery ran 226 tests with five skips for checks exercised separately. A final six-test release module also checks backward compatibility with v0.28 bench data. The standalone viewer and command-line suite passed 72 tests.
- All four main viewer browser tests passed. The Paired and Focus dashboards also passed headless Chromium tests. Paired covered live polling, all six tabs, both unrounded Measure transfers, offline operation, mobile layout and CSV downloads.
- CPU replays of selected historical high-influence paths passed. The startup check rejected a changed seed on resume. Separate negative tests rejected a modified CSV during packing and a missing capture on verification. Applying the binary Git patch to a fresh copy of the v0.28.0 source archive produced the same files as the full v0.29.0 source ZIP.
- In the overnight spot checks the compressed native captures used about 60 kB at width 24, 103 kB at width 32 and 419 kB at width 64. Scaling to the planned maximum counts gives about 16.2 GB before filesystem overhead, summaries and headroom. The 25 GiB recommendation is an estimate.

## Reproduce the checks

Use the release directory. Python with NumPy is necessary for the runner. The browser checks additionally require Playwright and Chromium. The optional --chromium argument selects an installed browser.

```bash
make -j"$(nproc)"
make test
python3 -m unittest discover -s tests -p 'test_*.py'
python3 tests/test_viewer.py --binary build/gemtrace
python3 tests/test_paired_browser.py
python3 tests/test_viewer_browser.py --binary build/gemtrace
python3 tests/test_focus_browser.py
python3 tools/verify_transport28.py --binary build/gemtrace
```

Run the pipeline in a fresh smoke directory, using the same shell for each command.

```bash
export GEMTRACE_PROFILE=smoke GEMTRACE_OUT=results/check-029
bash examples/paired-overnight.sh run --hours 0.0001
bash examples/paired-overnight.sh run
GEMTRACE_JOBS=3 bash examples/paired-overnight.sh verify
bash examples/paired-overnight.sh pack
unset GEMTRACE_PROFILE GEMTRACE_OUT
```

Inspect the two movie arcs separately. The small geometry grid can leave multiple decision rows unresolved. Missing durations indicate insufficient complete tracks. Per-policy references use independent streams, but the combined reference reuses both, so the three columns should not be interpreted as three independent replications.

## Validation limits

The overnight profile has a ceiling of 29,536,026,624 spectral paths and 42,467,328 extra directional positions. Its independent cutting cohort uses 64 draws. This is a finite uncertainty study on two prespecified optical systems. It cannot determine the global optimum, calibrate a psychophysical preference, certify manufacturing yield, or establish bias against infinite sampling. A larger independent confirmation would be needed for a policy chosen from exploratory settings.
