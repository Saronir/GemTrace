# GemTrace v0.6.1 validation

26 December 2026 · Includes v0.6.0 optical measurements and v0.6.1 cut optimization.

All 14 CPU suites passed under both Make and CMake. The HIP build passed the same 14 host suites. All 37 viewer and command-line tests passed, as did a separate end-to-end Chromium test using the compiled renderer. This was a Linux x86-64 build with GCC 14.2, Python 3.12, Node 24 and CMake 4.5.1. The starting source was the v0.5.1 release archive.

**GPU scope.** The HIP toolchain from ROCm SDK Core 7.13.0 compiled and linked the renderer and native test for gfx1201. The runtime found no GPU. The optional device test returned skip code 77. Automatic selection reported CPU double and completed a search. Device correctness, timing and CPU/GPU agreement for this release remain unverified. A device is required for the explicit GPU check.

## What was exercised

| Area | Check and outcome |
| --- | --- |
| Optical measurements | Analytic absorbing slab with repeated internal reflection, index-matched and black cases, depth residual, exposure and worker invariance, fixed-seed comparison, inactive light rotation and dispersion, silhouette masking and all eleven cuts passed. |
| Optimization | Passed grid and axis locks, objective weights, ranking, Pareto membership, invalid geometry, depth and mass constraints, ineligible baseline, no feasible design, confirmation seed, denser probe and independent measurement checks. |
| Catalogue | Measured all 20 scalar presets and all 11 supported uniaxial presets at 20 × 20 and 16 spp. Each completed with zero depth stops. The convex emerald OBJ also completed a 32 × 32 study at 32 spp. |
| Cut coverage | Ran 27-candidate sapphire searches for all 11 cut families at 16 × 16, 8 spp and one challenger. All 297 candidates were feasible. Every measured directional balance closed within 1e−10 and no spectral path reached the depth cap. |
| Largest grid | A 7 × 7 × 7 round-diamond search at 12 × 12 and 8 spp evaluated 343 designs, rechecked 10 challengers and the baseline, traced 1,337,472 spectral paths and generated 1,062 PNGs. This tested coverage at low sampling quality. |
| Render regression | Byte-identical PNG and linear PFM against v0.5.1 on the same CPU for all 11 sapphire cuts, a uniaxial case and two diagnostic views at 32 × 32 and 32 spp. All 21 retained catalogue, lighting, polarization and crystal examples ran at 24 × 24 and 16 spp. |
| Viewer | Real Chromium exercised a 27-cut custom search, both measurement maps, five-view sweep, matched candidate maps, selection, exports, recheck and Pareto filters, applying and undoing a cut, stale results, invalid inputs, no feasible design, replacing old reports and cancellation. No JavaScript errors or page overflow at tested widths of 320–1320 px. |
| Reproduction | The selected return-weighted design in the CLI test reproduced its confirmed metrics and the exact three PNG files when measured independently at the same seed, spp and probe density. |
| Sanitizers | The measurement and optimizer suites and a 27-design CLI search with previews passed AddressSanitizer and UndefinedBehaviorSanitizer. LeakSanitizer could not run under tracing in this environment. Leak detection was disabled for the rerun. |

## Two controlled searches

Both examples used the CPU in double precision, a 6.5 mm width, a 25° yaw, a face-up elevation of 89.9°, soft-window lighting, light surroundings, 550 nm scalar probes, an 8° tilt sweep and a 10° light rotation. The initial and confirmation seeds were 42 and 43. The directional grid changed from 2 × 2 to 4 × 4 subrays per pixel. Values below use the confirmation pass.

### Round diamond

The balanced grid included 27 candidates at 40 × 40 and 32 spp. The baseline and three challengers were rechecked at 128 spp. The 6,604,800 spectral paths had zero depth terminations.

| Quantity | Starting cut | Selected cut 15 |
| --- | ---: | ---: |
| Table | 58% | 55% |
| Crown | 34.5° | 36.5° |
| Pavilion | 40.75° | 40.75° |
| Score | 0.62605 | 0.63056 |
| Directional return | 75.90% | 75.36% |
| Mean Y | 0.98700 | 1.01084 |
| Depth | 3.892 mm | 4.036 mm |
| Nominal mass | 1.0092 ct | 1.0501 ct |

The balanced score rose while directional return fell slightly. The second- and third-ranked challengers exchanged places during confirmation. Small score differences need independent seed and resolution checks.

### Emerald-cut sapphire

Seven pavilion values spanning 30°–42° were compared with the crown fixed at 32° and the table at 64%. The grid used 96 × 96 at 32 spp. The baseline and best challenger were rechecked at 128 spp. The 13,271,040 spectral paths had zero depth terminations.

| Quantity | Starting cut | Selected cut 6 |
| --- | ---: | ---: |
| Pavilion | 36° | 42° |
| Worst direct window across five views | 57.40% | 38.10% |
| Mean Y | 0.14727 | 0.10373 |
| Depth | 3.252 mm | 3.809 mm |
| Nominal mass | 1.8646 ct | 2.1232 ct |

The direct window shrank by about 19.3 percentage points. The deeper model also appeared darker on average. The winning angle was at the edge of the tested range. These observations describe this particular grid, illustrative material and lighting. They do not predict an individual sapphire or establish an optimal commercial cut.

A separate browser run using Fine sampling at 64 × 64 and 96 spp with a 384 spp confirmation selected the same angle. Its worst window changed from 57.41% to 38.11%. Fractional differences come from the different spatial grids. The directly visible face-up window and the maximum across the sweep can differ.

## Repeat from the project root

```bash
make -j"$(nproc)"
make test
python3 tests/test_viewer.py --binary build/gemtrace
./build/gemtrace optimize --light soft-window --background light \
    --output renders/local/diamond.json
./build/gemtrace optimize --cut emerald --material sapphire --pavilion 36 \
    --pavilion-span 6 --crown-span 0 --table-span 0 --steps 7 \
    --objective window --light soft-window --background light \
    --width 96 --spp 32 --confirm 1 --output renders/local/sapphire.json
```

Optional browser testing requires Python Playwright and Chromium. Use `python3 tests/test_viewer_browser.py --binary build/gemtrace`. Pass `--chromium /path/to/chromium` to choose an existing executable. The viewer itself requires only Python's standard library, the built renderer and a browser.

For the RX 9070, a working HIP SDK and a visible GPU are required. The native test now includes optical measurements and a three-candidate search with confirmation at both precisions.

```bash
make -j"$(nproc)" hip GPU_ARCH=gfx1201
./build-hip/gemtrace devices
make gpu-check GPU_ARCH=gfx1201
```

Windowing, return and leakage are scalar directional references. Spectral brightness, colour, fire and scintillation depend on finite sampling and the selected light. These checks validate the software and numerical examples. Experimental calibration against physical gemstones is outside this validation.
