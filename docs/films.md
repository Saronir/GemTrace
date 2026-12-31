# Rocking diamond films · v0.30.0

Watch two old European cuts follow the same camera path through two lighting rigs. The geometry search stays frozen. **N2** is the original candidate with a 39.3737° pavilion and 56.9452% lower halves. **Steep** has a 39.5737° pavilion and 53.75% lower halves. Both use the same 6.5 mm diameter, table, crown, culet and girdle. The exact values come from the [certification protocol](../tools/research/certification/protocol.py).

## Start with a quick loop

Use Linux with Python 3, the v0.30.0 CPU build and FFmpeg with libx264, xstack and ffprobe. The film tool uses the Python standard library. Run the commands from the GemTrace checkout. If FFmpeg or ffprobe is missing on Ubuntu, install the `ffmpeg` package.

```bash
make -j"$(nproc)" && build/gemtrace --version
python3 tools/film.py run --side 128 --spp 32 --strata 4 --seconds 4 \
    --fps 60 --threads 12 --out results/film60-preview
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset films \
    --film-results results/film60-preview
```

This deliberately small preview shows the camera movement. Sparkle in a single low-sample frame can include Monte Carlo noise. For comparisons at a higher budget, use the standard run below.

## Full comparison

```bash
python3 tools/film.py plan
python3 tools/film.py pilot --threads 12 &&
python3 tools/film.py launch --threads 12
```

The pilot renders the first pose, the middle of the outward sweep and the far turn in each clip. These **12 frames count toward the full run**. It prints a local estimate for the remaining tracing time. Encoding, verification, machine load and sleep are separate. Skip the pilot and run `launch` directly if you have already chosen a budget. The default output is `results/film60`. Each frame splits its sample budget between the time samples.

| Run | Frames per clip | Traced exposures per clip | Total spectral paths for all four | Approximate PNG space |
|---|---:|---:|---:|---:|
| 8 s at 60 fps, 512², 256 spp | 480 | 241 | 64.69 billion | 723 MiB |
| 8 s at 30 fps, 512², 256 spp | 240 | 121 | 32.48 billion | 363 MiB |
| 4 s at 60 fps, 128², 32 spp | 240 | 121 | 254 million | 23 MiB |

Allow extra space for the MP4s and records. **Playback fps is independent of render throughput.** Reserve roughly twice the tracing time for 60 fps at the same seconds, size and samples per pixel (spp). To keep most of the angular smoothness at a lower work budget, try `--spp 128 --strata 4 --out results/film60-light`. This gives approximately the same number of rays as the 30 fps run at 256 spp, with noisier frames.

### Controls

```bash
python3 tools/film.py status
tail -f results/film60/film.log
python3 tools/film.py pause
python3 tools/film.py resume --threads 12
python3 tools/film.py verify
```

These are independent commands. Use `pause` only if you need to stop. Wait for `status` to say inactive before resuming or verifying. A detached `launch` or `resume` runs separately from the terminal and viewer. Ctrl+C in the viewer or log follower leaves that worker running. Sleep suspends work and a reboot ends the process. Resume the same directory after restarting. `run` and `pilot` run in the foreground. `--hours 8` requests a pause at a boundary after eight elapsed hours. A frame or encoder pass already in progress can finish first. The machine must stay awake.

To run the lower frame rate, pass `--fps 30` at launch and use `--out results/film30` on subsequent commands. Pick one production run at a time unless you have spare CPU capacity.

```bash
python3 tools/film.py launch --fps 30 --threads 12
python3 tools/film.py status --out results/film30
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset films \
    --film-results results/film30
```

To restrict the run to one cut or light, supply `--cut n2` or `--cut steep` and/or `--light studio` or `--light stripboxes` with a fresh `--out`. For a single 2048 spp Steep film, for example, use the following command. It requires about twice the spectral work of all four standard films together.

```bash
python3 tools/film.py launch --cut steep --light studio --spp 2048 \
    --threads 12 --out results/steep-studio-2048
```

### Playback

```bash
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset films
xdg-open results/film60/comparison.mp4
```

Use either player. The viewer reads the run status, plays finished clips and builds terminal commands. Use half or quarter speed to follow a flash. Step through it one frame at a time and switch films while paused to inspect the same instant. The frame number is zero-based and the tilt is evaluated at the shutter centre. Its controls never launch shell commands. Pass `--film-results PATH` to open a non-default run.

| File | Contents |
|---|---|
| `comparison.mp4` | N2 on the left and Steep on the right. Studio above stripboxes. |
| `studio-pair.mp4` and `stripboxes-pair.mp4` | The two cuts side by side under one light. |
| `n2-studio.mp4`, `steep-studio.mp4`, `n2-stripboxes.mp4`, `steep-stripboxes.mp4` | Individual square clips. |

Combined movies are built from the original source frames. Each 512 × 512 view keeps its resolution in the 1024 × 1024 grid. The files use silent H.264 with 4:2:0 chroma, fast-start MP4 and constant frame timing. FFprobe decodes and checks the number of frames, duration, frame rate, pixel format and dimensions. The cache keeps PNGs, native reports, an exposure schedule, a manifest, progress and file hashes. Full verification checks these records. Repeating the same run or using `resume` repairs damaged frames and re-encodes the films as needed. A changed schedule, executable or plan needs a fresh output directory. Use the original `--binary` again if you chose a custom executable.

## How the movie is made

The camera moves in elevation at 25° yaw, fixed field of view (30°) and fixed 14.75 mm orbit radius. The two lighting rigs stay still. A fixed radius avoids the small zooms that result from fitting the frame at every orientation. The default CPU configuration uses double precision, D65, polarized transport and continuation through total internal reflection. No per-frame brightness normalization is applied.

Let $T$ be the loop duration and $f$ the frame rate. At time $t$ the tilt from face-up is

$$
\theta(t)=\theta_0+\tfrac12(\theta_1-\theta_0)\left[1-\cos(2\pi t/T)\right].
$$

The camera elevation is $90^\circ-\theta$. The default limits are 0.25° and 7.75°. Over eight seconds the peak speed is about 2.95°/s. A 180° shutter exposes for $1/(2f)$ seconds. In frame $i$ the ray tracer samples the midpoints of $K$ equal shutter intervals. For shutter angle $\alpha$ in degrees, those times are

$$
t_{ik}=\frac{i}{f}+\frac{\alpha}{360f}\left(\frac{k+1/2}{K}-\frac12\right),\quad k=0,\ldots,K-1.
$$

GemTrace averages the resulting **linear radiances** before applying the display curve. Eight strata at 256 total spp give 32 samples per pixel at each time. The total must be divisible by $8K$ for whole spectral packets. Each stratum uses its own deterministic seed. Reusing the same streams between camera positions reduces random flicker, though correlations and visible grain can remain.

The return sweep visits the same sets of poses in reverse order. Frame $i$ reuses the integrated image for $\min(i,fT-i)$, including the same random realization. Neither turn is held for an extra frame. There is no optical flow or invented in-between pose. The two sweeps are correlated. The effective shutter shortens at higher fps for a fixed shutter angle. Set `--shutter 0` for instantaneous views. For a matched real exposure of 1/120 s choose 180° at 60 fps and 90° at 30 fps.

### Native exposure and optional HIP

The following example averages two elevations into a single linear PFM before the PNG display transform. The output JSON records the exposure and ray counts.

```bash
build/gemtrace render --cut old-european --material diamond --diameter 6.5 \
    --width 128 --height 128 --yaw 25 --elevation 86 --camera-distance 14.75 \
    --shutter-elevations 86.01,85.99 --max-depth 1024 --spp 64 --linear --output results/exposure.png
```

Use `--backend hip` only with a matching HIP build. The optional GPU route uses standard roulette and automatic precision. It is a separate run from CPU double with continued total internal reflection. Benchmark locally before committing to a long job.

```bash
make hip -j"$(nproc)" GPU_ARCH=gfx1201
python3 tools/film.py pilot --backend hip --out results/film60-hip
python3 tools/film.py launch --backend hip --out results/film60-hip
```

**Interpretation.** The movie is a visual comparison. It uses a smooth variable speed, a finite shutter, tone mapping and video compression. The [v0.29 flash study](movie29.md) uses constant angular speed and linear detector samples. Use those data for event rates, durations and optical scores. Neither visual preference nor the movie establishes a universal winner.

## Keep a single checkout

After completing any runs, leave shells inside old folders and stop old viewers. Run the following from the current `~/projects/dev/GemTrace` checkout. The first command previews moves. The second actually moves eligible folders.

```bash
python3 tools/archive_versions.py
python3 tools/archive_versions.py --apply
```

Only exact `GemTrace-v0.23.0` through `GemTrace-v0.29.0` directory names qualify. The script leaves the current checkout, separate Git checkouts, mounts, links and unrelated projects in place. It checks Linux `/proc` for the user's open files, working directories and executables. This check is best effort. Finish running jobs first. With `--include-backups` the preview or move also includes date-stamped backup folders matching `GemTrace-backup-YYYYMMDD-HHMMSS` or the underscore variant. The script moves complete folders to a new timestamped directory under `~/projects/archive` and prints the restore command. It never recursively deletes files. It needs a common filesystem and does not free disk space. Virtual environments or absolute paths inside an archive may need the original location restored to work again.

The normal update in a clean checkout is `git fetch origin main && git merge --ff-only origin/main`. If it reports divergence or conflicting local edits, preserve the old checkout. A clean clone can be built in a sibling directory first without touching the old files. Use the SSH URL if that is how you normally authenticate. Keep any results you want to inspect where they are and point the viewer at them explicitly.
