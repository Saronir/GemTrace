# Validation record for GemTrace 0.27.0

## Is P008 directionally feasible?

**All 95 sampled orientations passed the three gates.** No poses were unresolved. Minimum return was 68.0648%, only 0.0648 percentage points over the required 68%. This is a finite numerical result for the nominal geometry. A small change to a proportion or an untested angle could matter.

P008 is `oec-b0-p008` from the v0.26.0 work pool. The previous proxy audit used two scoring repeats and assigned utility 0.595840. Its result motivated this follow-up. P008 was already selected from simulated data. The interleaved directions are a check on angular coverage and do not constitute an independent replication with new stones.

| Table | Crown | Pavilion | Culet | Lower halves | Girdle |
|---:|---:|---:|---:|---:|---:|
| 47.10314321% | 39.6593328139° | 39.5466008855° | 4.14110812% | 50.65280776% | 3% |

The frozen CPU protocol uses master seed 2701. It samples a 45° sector at 5° spacing plus interleaved 2.5° offsets for each tilt of 0.1°, 2°, 4°, 6° and 8°. The three illuminants are studio, soft window and stripboxes. At each orientation the analysis uses the positive-tilt pane, a 24 × 24 detector, 30° field, 60 arcminute Gaussian blur and 64 spectral samples per pixel. Extinction close to its limit triggers a 256-sample recheck. Return and windowing use geometric probes at 550 nm. The angular protocol combines geometric quantities with the worst spectral extinction across lights. See [certification](certification.md) for the gates and refinement procedure.

| P008 bank | Passed | Failed | Unresolved | Min return | Max window | Max extinction | Raw decision flips |
|---|---:|---:|---:|---:|---:|---:|---:|
| Selection | 50 | 0 | 0 | 68.0648% | 1.1947% | 17.3333% | 4 |
| Interleaved | 45 | 0 | 0 | 68.0675% | 1.2000% | 20.1299% | 2 |
| Limits | | | | ≥68% | ≤2% | ≤35% | |

The lowest return occurred at 2° tilt and 10° or 35° yaw. In the interleaved bank the lowest values were at 2° tilt and 12.5° or 32.5° yaw. The largest window occurred at 0.1° tilt and 2.5° or 42.5° yaw. The largest extinction occurred under studio illumination at 0.1° tilt and 12.5° yaw.

The audit traced 285 lighting captures, 63,037,440 spectral paths and 34,864,128 additional probe positions on 675 directional grids. The protocol refined all 95 poses. Six direct screen failures became passes. Four were at 2° tilt with 7.5°, 15°, 30° or 37.5° yaw. The remaining two were at 0.1° tilt with 20° or 25° yaw. All six initially fell below the return floor. These are paired grid comparisons at fixed geometry. They are not independent observations or an estimate of a population error probability.

## Why probe spacing changed the answer

The 10° and 35° yaws at 2° tilt agree to the displayed precision. The second row would reject this pose using a direct threshold test. The prescribed rule refines it before deciding.

| Probes per axis | Return | Margin above 68%, percentage points |
|---:|---:|---:|
| 96 | 68.214175% | +0.214175 |
| 192 | 67.960347% | −0.039653 |
| 384 | 68.049559% | +0.049559 |
| 768 | 68.064818% | +0.064818 |

The final change is 0.015260 percentage points. The decision band uses the larger of this change and 0.05 percentage points. At this pose the remaining clearance beyond the band is only 0.014818 percentage points. The band measures grid sensitivity. It provides no statistical confidence interval or bound on untested directions. A raw decision flip in the table counts a change between the 96-grid screen and the final unguarded decision. It excludes intermediate flips like the one above.

For context, the stored v0.26.0 N2 control at 53.75% lower halves passed 95 of 95 with minimum return 68.1231%, largest window 1.1253% and largest extinction 20.0658%. The geometries differ in several coordinates. The runs use different spectral seeds. A difference in these extrema alone cannot establish preference, manufacturing yield or an effect attributable to lower-half length alone.

## Reproduction

```bash
make -j"$(nproc)"
GEMTRACE_PROFILE=p008 bash examples/certification-work.sh run --seed 2701
GEMTRACE_PROFILE=p008 bash examples/certification-work.sh verify
python3 tools/plot_certification.py tools/reference/p008.json p008.png \
    --name oec-p008 --detail 10 2
```

The optional plot requires Matplotlib. The bundled `tools/reference/p008.json` contains the computed rows and grids. The separate P008 audit ZIP contains the raw inputs for replay. The four-study workflow is documented [here](validation27.md).

## Release checks and scope

- Built CPU executables with Make and CMake. Both report GemTrace 0.27.0. All 20 native Make test executables passed, including the portable GPU code on the host.
- Python discovery ran 189 tests with 184 passes and five skips for separate browser and binary integration checks. All 72 tests in the binary-backed viewer run and all four main browser scenarios passed separately. Two command-line rocking tests exceeded the 20-second timeout during concurrent tracing. The complete viewer suite passed at the original timeout when run alone.
- The P008 audit passed its automatic replay and a separate verification from the exported archive in a clean copy. The largest fire reconstruction discrepancy was 6.25 × 10⁻¹⁷. This checks the arithmetic used to reconstruct the reported metric. It does not bound Monte Carlo error.
- The four-study smoke run acquired and verified 440 captures with 3,697,920 spectral paths and 48 directional grids with 639,360 probe positions. A separate launch paused under a time limit, resumed with the retained measurements and exported a verified review ZIP. Tests caught an altered table, an exchanged film and an incompatible seed. The restored cache replayed correctly.
- A synthetic three-frame recording exercised camera-only prediction, two repeats and three integration points per frame. All 18 captures and 995,328 paths were verified. Additional checks exercised the work detector and two spectral budgets on short P008 and Round 40 sequences.
- Browser checks covered both study viewers, the complete P008 reference, N2 selection, mobile widths, live updates, filtered CSV export, offline reports and opening the renderer at the requested geometry. The patch was applied to a clean v0.26.0 release and compared file by file with the complete source ZIP.

The complete 21.70-billion-path work plan remains a user-run experiment. The packaged four-study example is a reduced integration run. No HIP device was exercised. The supplied evidence concerns numerical behavior. No real diamond footage was available. The camera tests use artificial fixtures. Physical agreement, human preferences and manufacturing distributions remain open questions.
