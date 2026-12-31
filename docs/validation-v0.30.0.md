# GemTrace v0.30.0 verification

## Scope

These checks cover the CPU renderer, integrated exposures, clip assembly, timing, recovery, playback and archiving. The default 512 × 512 job contains 964 distinct exposures. One of those exposures and the complete lower-resolution comparisons were rendered during release testing. The complete 64.69-billion-path job remains a local production run. No HIP device was available for the release checks.

## Rendered cases

Each path count counts spectral paths once, before return-sweep reuse or making comparison grids.

| Case | Distinct exposures per clip¹ | Total traced paths | Outcome |
|---|---:|---:|---|
| Four clips, 60 fps, 1 second, 32², 16 spp, two shutter samples | 31 | 2,031,616 | Seven MP4s decoded and verified |
| Four clips, 60 fps, 4 seconds, 128², 32 spp, four shutter samples | 121 | 253,755,392 | Seven MP4s decoded and verified, 240 frames per file |
| N2 studio, 30 fps, 1 second, 48², 32 spp, four shutter samples | 16 | 1,179,648 | Detached pause, writer exclusion, resume and verification passed |
| Steep studio, 512², 256 spp, eight shutter samples | 1 | 67,108,864 | Frame 120 of the eight-second 60 fps schedule at 4° centre tilt |
| N2 studio, 24 fps, 1 second, 16², 8 spp | 13 | 26,624 | Three pilot exposures reused, one deliberately damaged frame detected and retraced |

¹ These counts refer to distinct exposure centres. The same random streams are reused across angles. The return sweep has no independent sampling. No medium inconsistencies or depth-limit terminations were reported for the verified film frames. The 24 fps count excludes the deliberate re-render.

The shutter regression compares a two-position native exposure with two separately traced linear images using the corresponding seeds. It checks per-pixel agreement, path accounting, thread invariance, invalid schedules and an undersized camera orbit. A separate CLI check wrote a PNG, PFM and report for 1,048,576 paths with a 1,024-interaction cap.

## Software checks

- Make and CMake Release builds identified themselves as v0.30.0. Each passed 20 native test programs, including the portable GPU transport checks.
- Python discovery reported 234 tests and five skips for the separately invoked CLI class and optional browser cases. There were no failures. All eight dedicated film and archive tests passed.
- The dedicated viewer and CLI suite passed 72 tests with the built binary. Four commands exceeded their 20-second timeouts during an earlier run with concurrent render and build jobs. All 72 passed on a separate rerun with the original timeouts.
- The browser test exercised the waiting page, seven choices, MP4 decoding, frame stepping across the loop seam, quarter-speed playback, changing clips at the same frame, valid and invalid byte ranges, a blocked non-video URL, the 30 fps command builder and the mobile layout.
- A temporary Linux directory fixture checked dry-run behaviour, exact names, open files, Git repositories, symbolic links, restoration and destination collisions. The test used synthetic folders only.
- The archived v0.29 examples retain their original provenance. The films do not change an optimization ranking or validate the visual predictions against a physical diamond.

## Repeat the checks

```bash
make -j"$(nproc)" && build/gemtrace --version
make test
cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release
cmake --build build-release -j"$(nproc)"
ctest --test-dir build-release --output-on-failure
python3 -m unittest discover -s tests -p 'test_*.py'
python3 tests/test_viewer.py --binary build/gemtrace
python3 tests/test_viewer_browser.py --binary build/gemtrace
python3 tests/test_film.py -v
python3 tests/test_film_browser.py
```

The dedicated film test requires FFmpeg and the CPU build for its integration cases. The optional browser script needs Playwright with an H.264-capable Chromium. Pass `--chromium PATH` to choose a local executable. The older research suite also needs NumPy. See the [render guide](films.md) for the preview, full-resolution pilot and production commands.
