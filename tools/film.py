#!/usr/bin/env python3
"""Ray-trace synchronized OEC movies. Python standard library, FFmpeg and ffprobe."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from fractions import Fraction
from pathlib import Path

if __package__:
    from .research.certification.protocol import N2, STEEP
    from .research.engine import VERSION
else:
    from research.certification.protocol import N2, STEEP
    from research.engine import VERSION

ROOT = Path(__file__).resolve().parents[1]
CUTS = {"n2": N2, "steep": STEEP}
LIGHTS = ("studio", "stripboxes")
PARAMS = ("table", "crown", "pavilion", "culet", "lower-half", "girdle")
DEFAULT = ROOT / "results/film60"
RADIUS = 14.75
YAW = 25
SCHEMA = "rock-film-1"


@dataclass(frozen=True)
class Plan:
    fps: int = 60
    seconds: int = 8
    side: int = 512
    spp: int = 256
    strata: int = 8
    shutter: float = 180.0
    seed: int = 3001
    cut: str = "both"
    light: str = "both"
    backend: str = "cpu"
    exposure: float = 0.0
    start: float = 0.25
    end: float = 7.75

    def __post_init__(self):
        if self.fps not in (24, 25, 30, 50, 60) or not 1 <= self.seconds <= 120:
            raise ValueError("Choose 24, 25, 30, 50 or 60 fps and 1..120 whole seconds")
        if self.frames % 2:
            raise ValueError("Choose an even number of frames for a symmetric loop")
        if self.side % 2 or not 16 <= self.side <= 4096:
            raise ValueError("Use an even side from 16 to 4096 pixels")
        if not (
            1 <= self.strata <= 64
            and 8 <= self.spp <= 1048576
            and self.spp % (8 * self.strata) == 0
        ):
            raise ValueError(
                "Use 1..64 time samples and total spp divisible by 8 × strata"
            )
        if not (0 <= self.shutter <= 360 and -32 <= self.exposure <= 32):
            raise ValueError(
                "Shutter must be 0..360 degrees and exposure within ±32 stops"
            )
        if not 0.1 <= self.start <= self.end <= 16.125:
            raise ValueError(
                "Use 0.1 <= starting tilt <= ending tilt <= 16.125 degrees"
            )
        if not 0 <= self.seed < 2**64:
            raise ValueError("Seed must be a nonnegative 64-bit integer")
        if (
            self.cut not in (*CUTS, "both")
            or self.light not in (*LIGHTS, "both")
            or self.backend not in ("cpu", "hip")
        ):
            raise ValueError("Invalid design, light or backend")

    @property
    def frames(self):
        return self.fps * self.seconds

    @property
    def unique(self):
        return self.frames // 2 + 1

    @property
    def clips(self):
        return [
            (c, l)
            for l in LIGHTS
            for c in CUTS
            if self.cut in ("both", c) and self.light in ("both", l)
        ]

    @property
    def total(self):
        return self.unique * len(self.clips)

    @property
    def roulette(self):
        return "keep-tir" if self.backend == "cpu" else "standard"

    def tilt(self, frame):
        return (
            self.start
            + (self.end - self.start)
            * (1 - math.cos(2 * math.pi * frame / self.frames))
            / 2
        )

    def angles(self, frame):
        # Time in frame intervals, centred on the output sample. The cosine
        # automatically wraps the opening exposure across t=0.
        return [
            90 - self.tilt(frame + self.shutter / 360 * ((k + 0.5) / self.strata - 0.5))
            for k in range(self.strata)
        ]

    def timeline(self):
        # The negative velocity half has exactly the same shutter poses in
        # reverse order. Reuse common random numbers and the integrated frame.
        return [min(i, self.frames - i) for i in range(self.frames)]

    def schedule(self):
        out = io.StringIO()
        w = csv.writer(out, lineterminator="\n")
        w.writerow(
            [
                "frame",
                "time_s",
                "source",
                "tilt_deg",
                "yaw_deg",
                "shutter_elevations_deg",
            ]
        )
        for i, j in enumerate(self.timeline()):
            angles = self.angles(j)
            if i != j:
                angles.reverse()
            w.writerow([i, i / self.fps, j, self.tilt(j), YAW, json.dumps(angles)])
        return out.getvalue()

    def command(self, binary, threads, cut, light, frame, png):
        options = dict(zip(PARAMS, CUTS[cut]))
        options.update(
            {
                "cut": "old-european",
                "material": "diamond",
                "diameter": 6.5,
                "max-depth": 1024,
                "width": self.side,
                "height": self.side,
                "spp": self.spp,
                "yaw": YAW,
                "elevation": 90 - self.tilt(frame),
                "camera-distance": RADIUS,
                "fov": 30,
                "light": light,
                "shutter-elevations": ",".join(map(str, self.angles(frame))),
                "background": "dark",
                "illuminant": "d65",
                "polarization": "on",
                "seed": self.seed,
                "roulette": self.roulette,
                "exposure": self.exposure,
                "backend": self.backend,
                "precision": "double" if self.backend == "cpu" else "auto",
                "threads": threads,
                "output": png,
            }
        )
        return [
            str(binary),
            "render",
            *[s for k, v in options.items() for s in ("--" + k, str(v))],
        ]


def digest(file):
    h = hashlib.sha256()
    with file.open("rb") as f:
        for block in iter(lambda: f.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def atomic(file, value):
    tmp = file.with_suffix(file.suffix + ".tmp")
    tmp.write_text(
        value if isinstance(value, str) else json.dumps(value, indent=2) + "\n"
    )
    tmp.replace(file)


def identity(plan, binary):
    return {
        "schema": SCHEMA,
        "version": VERSION,
        "plan": asdict(plan),
        "radius_mm": RADIUS,
        "yaw": YAW,
        "roulette": plan.roulette,
        "binary_sha256": digest(binary),
        "renderer": str(binary),
        "schedule_sha256": hashlib.sha256(plan.schedule().encode()).hexdigest(),
        "cuts": {k: list(v) for k, v in CUTS.items()},
    }


def locations(root, name, i):
    dest = root / "frames" / name
    return dest / f"{i:05}.png", dest / f"{i:05}.json"


def valid_frame(root, name, i, run_id):
    png, meta = locations(root, name, i)
    if not (meta.is_file() and png.is_file()):
        return False
    try:
        record = json.loads(meta.read_bytes())
        body = record["report"]
        expected = [run_id, name, i, digest(png), body]
        return (
            record["checksum"]
            == hashlib.sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest()
        )
    except (KeyError, TypeError, ValueError):
        return False


def check_png(path, side):
    # Catch incomplete output before it can acquire a valid cache checksum.
    with path.open("rb") as f:
        header = f.read(24)
        f.seek(-12, os.SEEK_END)
        end = f.read()
    if (
        header[:8] != bytes.fromhex("89504e470d0a1a0a")
        or header[12:16] != b"IHDR"
        or header[16:24] != side.to_bytes(4, "big") * 2
        or end != bytes.fromhex("0000000049454e44ae426082")
    ):
        raise ValueError(f"Incomplete or wrong-size PNG: {path.name}")


def trace(plan, binary, threads, root, run_id, cut, light, i):
    name = f"{cut}-{light}"
    png, meta = locations(root, name, i)
    png.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as temp:
        target = Path(temp) / "frame.png"
        r = subprocess.run(
            plan.command(binary, threads, cut, light, i, target),
            capture_output=True,
            text=True,
        )
        if r.returncode:
            raise RuntimeError(
                f"{name} frame {i}: {r.stderr.strip() or r.stdout[-500:]}"
            )
        check_png(target, plan.side)
        body = json.loads(target.with_suffix(".json").read_bytes())
        stats, config = body["statistics"], body["render"]
        if (
            body["version"] != VERSION
            or body["compute"]["backend"] != plan.backend
            or stats["paths"] != plan.side**2 * plan.spp
            or stats["medium_errors"]
            or stats["depth_terminated"]
            or config["light"] != light
            or config["camera_distance_mm"] != RADIUS
            or config["width"] != plan.side
            or config["height"] != plan.side
            or config["seed"] != plan.seed
            or config["roulette"] != plan.roulette
            or config["spp"] != plan.spp
            or config["yaw"] != YAW
            or body["shutter"]["spp_each"] * plan.strata != plan.spp
            or body["shutter"]["elevations_deg"] != plan.angles(i)
        ):
            raise RuntimeError(
                f"Failed frame checks for {name} {i}, inspect transport and build"
            )
        key = [run_id, name, i, digest(target), body]
        checksum = hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()
        target.replace(png)
        atomic(meta, {"checksum": checksum, "report": body})


def names(plan):
    return [f"{cut}-{light}" for cut, light in plan.clips]


def movie_layouts(plan):
    # List the clean individual encodes first. Combined films keep N2 at left.
    result = {name: (1, 1) for name in names(plan)}
    if plan.cut == "both":
        for light in dict.fromkeys(l for c, l in plan.clips):
            result[f"{light}-pair"] = (2, 1)
        if plan.light == "both":
            result["comparison"] = (2, 2)
    return result


def checked(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{cmd[0]} failed: {r.stderr[-1000:]}")
    return r.stdout


def probe(path, plan, layout):
    fields = (
        "stream=width,height,codec_name,pix_fmt,avg_frame_rate,nb_read_frames,duration"
    )
    r = json.loads(
        checked(
            [
                "ffprobe",
                "-v",
                "error",
                "-count_frames",
                "-show_entries",
                fields,
                "-of",
                "json",
                str(path),
            ]
        )
    )["streams"]
    w, h = layout
    if len(r) != 1:
        raise ValueError(f"Unexpected streams in {path}")
    s = r[0]
    if (
        s["codec_name"] != "h264"
        or s["pix_fmt"] != "yuv420p"
        or (s["width"], s["height"]) != (w * plan.side, h * plan.side)
        or Fraction(s["avg_frame_rate"]) != plan.fps
        or int(s["nb_read_frames"]) != plan.frames
        or abs(float(s["duration"]) - plan.seconds) > 1.0e-4
    ):
        raise ValueError(f"Movie failed timing or format check: {path}")


def encode(plan, root, name, layout):
    # Symlinks point directly to the source PNGs. No duplicate frames on disk
    # and no intermediate MP4 transcodes for the comparison grids.
    if layout == (1, 1):
        inputs = [name]
    elif layout == (2, 1):
        inputs = [f"{cut}-{name[:-5]}" for cut in CUTS]
    else:
        inputs = names(plan)
    with tempfile.TemporaryDirectory(dir=root) as temp:
        tmp = Path(temp)
        out = tmp / "movie.mp4"
        cmd = [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-xerror",
            "-filter_complex_threads",
            "2",
        ]
        for j, stream in enumerate(inputs):
            linkdir = tmp / str(j)
            linkdir.mkdir()
            for frame, idx in enumerate(plan.timeline()):
                png, _ = locations(root, stream, idx)
                (linkdir / f"{frame:05}.png").symlink_to(png.resolve())
            cmd += [
                "-framerate",
                str(plan.fps),
                "-threads",
                "2",
                "-i",
                str(linkdir / "%05d.png"),
            ]
        stacked = {
            (1, 1): "[0:v]",
            (2, 1): "[0:v][1:v]hstack=inputs=2,",
            (2, 2): "[0:v][1:v][2:v][3:v]xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0,",
        }
        filt = (
            stacked[layout]
            + "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p[v]"
        )
        cmd += [
            "-filter_complex",
            filt,
            "-map",
            "[v]",
            "-an",
            "-c:v",
            "libx264",
            "-threads",
            "4",
            "-preset",
            "fast",
            "-crf",
            "15",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "iec61966-2-1",
            "-movflags",
            "+faststart",
            str(out),
        ]
        checked(cmd)
        probe(out, plan, layout)
        out.replace(root / (name + ".mp4"))


def describe(plan, root):
    rays = plan.total * plan.side**2 * plan.spp
    print(
        f"{len(plan.clips)} clips · {plan.seconds} s × {plan.fps} fps · "
        f"{plan.frames} output frames each · {plan.unique} unique exposures each"
    )
    print(
        f"{plan.side} square · {plan.spp} total spp · {plan.strata} shutter samples · "
        f"{plan.shutter/(360*plan.fps)*1000:.2f} ms · {plan.backend} {plan.roulette}"
    )
    print(f"{rays:,} paths · about {3*rays/plan.spp/2**30:.2f} GiB PNG cache plus MP4s")
    print(f"Output {root}", flush=True)


def read(file):
    return json.loads(file.read_bytes())


def require_encoder():
    for name in ("ffmpeg", "ffprobe"):
        if not shutil.which(name):
            raise ValueError("Install ffmpeg and ffprobe before rendering")
    if "libx264 " not in checked(["ffmpeg", "-hide_banner", "-encoders"]):
        raise ValueError("FFmpeg needs the libx264 encoder")
    if "xstack" not in checked(["ffmpeg", "-hide_banner", "-filters"]):
        raise ValueError("FFmpeg needs the xstack filter for the comparison")


def verify(root):
    manifest = read(root / "manifest.json")
    plan = Plan(**manifest["plan"])
    run_id = digest(root / "manifest.json")
    complete = read(root / "complete.json")
    if (
        complete["manifest_sha256"] != run_id
        or digest(root / "schedule.csv") != manifest["schedule_sha256"]
        or (root / "schedule.csv").read_bytes() != plan.schedule().encode()
    ):
        raise ValueError("Changed manifest or schedule")
    for name in names(plan):
        for i in range(plan.unique):
            if not valid_frame(root, name, i, run_id):
                raise ValueError(f"Damaged or missing frame {name} {i}")
    for name, layout in movie_layouts(plan).items():
        path = root / (name + ".mp4")
        if digest(path) != complete["movies"][name]:
            raise ValueError(f"Changed video {path.name}")
        probe(path, plan, layout)
    print("Verified all source frames, metadata, schedules and MP4s", flush=True)


def prepare(plan, binary, root):
    require_encoder()
    if checked([str(binary), "--version"]).strip() != "GemTrace " + VERSION:
        raise ValueError(f"Rebuild GemTrace v{VERSION} or supply --binary")
    manifest = identity(plan, binary)
    file = root / "manifest.json"
    if file.exists():
        if read(file) != manifest:
            raise ValueError(
                "Existing run uses other settings or binary. Use resume or a new --out"
            )
    else:
        if any(p.name != "manifest.json.tmp" for p in root.iterdir()):
            raise ValueError("Choose an empty output directory or an existing film run")
        atomic(file, manifest)
    schedule = root / "schedule.csv"
    if not schedule.exists():
        atomic(schedule, plan.schedule())
    if digest(schedule) != manifest["schedule_sha256"]:
        raise ValueError("Changed camera schedule")
    return digest(file)


def active(root):
    import fcntl

    if not root.is_dir():
        return False
    fd = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    finally:
        os.close(fd)
    return False


def worker(plan, binary, threads, root, run_id, pilot, hours):
    started = time.monotonic()
    done = set()
    traced = 0
    files = {}
    status = root / "status.json"
    marker = root / "complete.json"

    def update(phase, detail=""):
        elapsed = time.monotonic() - started
        rate = elapsed / traced if traced else None
        current = dict(
            phase=phase,
            detail=detail,
            pid=os.getpid(),
            done=len(done),
            total=plan.total,
            new=traced,
            elapsed_s=elapsed,
            movies=list(files),
            estimated_render_s=rate * (plan.total - len(done)) if rate else None,
        )
        atomic(status, current)
        print(f"{phase} {len(done)}/{plan.total} · {detail}", flush=True)

    try:
        update("checking")
        for name in names(plan):
            for i in range(plan.unique):
                if valid_frame(root, name, i, run_id):
                    done.add((name, i))
        if marker.is_file() and len(done) == plan.total:
            try:
                verify(root)
            except (OSError, KeyError, ValueError, RuntimeError, TypeError):
                pass  # Re-encode a damaged deliverable from its verified input films.
            else:
                files.update(read(marker)["movies"])
                update("verified")
                return
        marker.unlink(missing_ok=True)
        indices = (
            (0, plan.frames // 4, plan.frames // 2) if pilot else range(plan.unique)
        )
        for i in indices:
            for cut, light in plan.clips:
                name = f"{cut}-{light}"
                if (name, i) in done:
                    continue
                if (root / "pause").exists() or (
                    hours and time.monotonic() - started >= hours * 3600
                ):
                    update("paused", "Resume in the same output directory")
                    return
                if digest(root / "manifest.json") != run_id:
                    raise ValueError("Manifest changed during acquisition")
                if digest(binary) != read(root / "manifest.json")["binary_sha256"]:
                    raise ValueError("Binary changed during acquisition")
                update("rendering", f"{name} · frame {i}")
                trace(plan, binary, threads, root, run_id, cut, light, i)
                done.add((name, i))
                traced += 1
        if pilot:
            update("pilot", "Three angles per clip are now cached")
            if traced:
                print(
                    f"Estimated remaining rendering time "
                    f"{(plan.total-len(done))*(time.monotonic()-started)/traced/3600:.2f} hours"
                )
            return
        for name, layout in movie_layouts(plan).items():
            if (root / "pause").exists() or (
                hours and time.monotonic() - started >= hours * 3600
            ):
                update("paused", "Resume to finish encoding")
                return
            update("encoding", name)
            encode(plan, root, name, layout)
            files[name] = digest(root / (name + ".mp4"))
        atomic(marker, dict(manifest_sha256=run_id, movies=files))
        try:
            verify(root)
        except BaseException:
            marker.unlink(missing_ok=True)
            raise
        update("verified")
    except KeyboardInterrupt:
        update("paused", "Interrupted between committed frames")
        raise
    except Exception as exc:
        update("failed", str(exc))
        raise


def arguments(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "action",
        choices=(
            "plan",
            "pilot",
            "run",
            "launch",
            "resume",
            "pause",
            "status",
            "verify",
        ),
    )
    p.add_argument("--binary", type=Path)
    p.add_argument("--out", type=Path, help="Default results/film<FPS>")
    p.add_argument(
        "--threads", type=int, default=0, help="CPU workers, 0 for automatic"
    )
    p.add_argument(
        "--hours", type=float, default=0, help="Pause between frames after this time"
    )
    for name, t in (
        ("fps", int),
        ("seconds", int),
        ("side", int),
        ("spp", int),
        ("strata", int),
        ("seed", int),
        ("shutter", float),
        ("exposure", float),
        ("start", float),
        ("end", float),
    ):
        p.add_argument("--" + name, type=t, help="Default " + str(getattr(Plan, name)))
    p.add_argument("--cut", choices=(*CUTS, "both"))
    p.add_argument("--light", choices=(*LIGHTS, "both"))
    p.add_argument("--backend", choices=("cpu", "hip"))
    a = p.parse_args(argv)
    if not 0 <= a.threads <= 1024 or not 0 <= a.hours <= 1.0e6:
        p.error("Check --threads and --hours")
    return a


def main(argv=None):
    a = arguments(argv)
    root = (
        a.out.resolve()
        if a.out
        else ROOT / f"results/film{a.fps if a.fps is not None else 60}"
    )
    if a.action == "status":
        if not (root / "status.json").is_file():
            print("No recorded film status in", root)
            return
        data = read(root / "status.json")
        print("Worker", "active" if active(root) else "inactive")
        print(json.dumps(data, indent=2))
        print(root)
        return
    if a.action == "verify":
        if active(root):
            raise ValueError("Worker still active")
        verify(root)
        return
    if a.action == "pause":
        if not active(root) or not (root / "manifest.json").is_file():
            raise ValueError("No active film worker in that directory")
        (root / "pause").touch()
        print("Requested a pause at the next frame boundary")
        return
    supplied = {
        k: getattr(a, k) for k in Plan.__dataclass_fields__ if getattr(a, k) is not None
    }
    if a.action == "resume":
        m = read(root / "manifest.json")
        if any(m["plan"][k] != v for k, v in supplied.items()):
            raise ValueError("Cannot change film settings during resume")
        plan = Plan(**m["plan"])
    else:
        plan = Plan(**supplied)
    describe(plan, root)
    if a.action == "plan":
        return
    binary = (
        a.binary
        or ROOT / ("build-hip" if plan.backend == "hip" else "build") / "gemtrace"
    ).resolve()
    if not binary.is_file():
        raise ValueError(f"Build {binary} first")
    import fcntl

    root.mkdir(parents=True, exist_ok=True)
    inherited = os.environ.pop("GEMTRACE_FILM_LOCK", None)
    fd = int(inherited) if inherited else os.open(root, os.O_RDONLY)
    try:
        if not os.path.samestat(os.fstat(fd), root.stat()):
            raise ValueError("Wrong output directory lock")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("A worker already owns this directory") from None
        if not inherited and (root / "manifest.json").is_file():
            (root / "pause").unlink(missing_ok=True)
        run_id = prepare(plan, binary, root)
        if a.action in ("launch", "resume"):
            # Pass the same open file description to the child. No race between
            # checking a directory and the detached renderer taking ownership.
            cmd = [
                sys.executable,
                str(Path(__file__).resolve()),
                "run",
                "--out",
                str(root),
                "--binary",
                str(binary),
                "--threads",
                str(a.threads),
                "--hours",
                str(a.hours),
            ]
            for k, v in asdict(plan).items():
                cmd.extend(["--" + k, str(v)])
            previous = (
                read(root / "status.json") if (root / "status.json").is_file() else {}
            )
            atomic(
                root / "status.json",
                dict(
                    phase="starting",
                    done=previous.get("done", 0),
                    total=plan.total,
                    movies=[],
                ),
            )
            with (root / "film.log").open("ab") as log:
                proc = subprocess.Popen(
                    cmd,
                    start_new_session=True,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    pass_fds=(fd,),
                    env={**os.environ, "GEMTRACE_FILM_LOCK": str(fd)},
                )
            print(f"Detached worker {proc.pid} · log {root/'film.log'}")
            return
        worker(plan, binary, a.threads, root, run_id, a.action == "pilot", a.hours)
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        sys.exit(f"Film error: {exc}")
