"""Shared detached sessions, manifest lock, safe resume and final replay."""

import json
import os
import subprocess
import sys
from pathlib import Path

from .engine import atomic, check
from .firelab.capture import Store
from .firelab.protocol import ROOT, encode


def detach(a, root, module, extra):
    """Use an independent session with all three standard streams redirected."""
    log = root.with_name(root.name + ".log")
    root.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-u",
        "-m",
        module,
        "run",
        "--binary",
        str(a.binary),
        "--out",
        str(root),
        "--profile",
        a.profile,
        "--seed",
        str(a.seed),
        "--jobs",
        str(a.jobs),
    ]
    cmd.extend(extra)
    if a.hours is not None:
        cmd.extend(["--hours", str(a.hours)])
    if os.environ.get("GEMTRACE_INHIBIT") == "1":
        cmd = [
            "systemd-inhibit",
            "--what=sleep:idle",
            "--why=GemTrace optical study",
            "--mode=block",
            *cmd,
        ]
    with log.open("a") as fp:
        job = subprocess.Popen(
            cmd,
            cwd=ROOT,
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=fp,
            stderr=subprocess.STDOUT,
        )
    try:
        code = job.wait(timeout=1.5)
        check(code == 0, f"Launch failed. See {log}")
        print("Worker finished. See", log)
    except subprocess.TimeoutExpired:
        print(f"Detached worker PID {job.pid}. Log at {log}")


def has_writer(root):
    """Check the kernel lock. A leftover status file alone cannot prove liveness."""
    import fcntl

    file = root / ".stability.lock"
    if not file.exists():
        return False
    with file.open("r") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


def run_locked(a, root, m, plan, execute, module, extra, restore, store=Store):
    import fcntl

    import numpy  # noqa: F401  Fail in the invoking shell if the scientific runtime is missing.

    path = root / "manifest.json"
    if a.action == "start":
        check(not has_writer(root), "Another writer is using this output directory")
        if path.exists():
            check(
                encode(json.loads(path.read_text())) == encode(m),
                "Manifest mismatch. Select the original plan or a fresh directory.",
            )
        elif root.exists():
            check(
                not any(x.name != ".stability.lock" for x in root.iterdir()),
                "Choose a fresh output directory",
            )
        detach(a, root, module, extra)
        return
    verify = a.action == "verify"
    check(
        not verify or (root / "complete.json").exists(),
        "Verify requires a complete study",
    )
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".stability.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as err:
            raise ValueError("Another writer is using this output directory") from err
        if verify:
            raw = json.loads(path.read_text())
            m = restore(raw)
        if path.exists():
            check(
                encode(json.loads(path.read_text())) == encode(m),
                "Manifest mismatch. Keep this run and choose a fresh directory for a changed plan or binary.",
            )
        else:
            check(
                not any(x.name != ".stability.lock" for x in root.iterdir()),
                "Choose a fresh output directory",
            )
            atomic(path, encode(m) + "\n")
        verify = verify or (root / "complete.json").is_file()
        if not verify:
            with store(root, m, a.binary, a.jobs, a.hours, budget=plan(m)) as db:
                if not execute(db):
                    return
        print("Replaying all captures and checking tables…", flush=True)
        with store(root, m, a.binary, a.jobs, None, verify=True, budget=plan(m)) as db:
            progress = root / "progress.json"
            info = json.loads(progress.read_text()) if progress.exists() else {}
            atomic(progress, encode(dict(info, phase="verifying")))
            try:
                execute(db)
            except BaseException:
                atomic(progress, encode(dict(info, phase="verification incomplete")))
                raise
            atomic(
                progress,
                encode(
                    dict(
                        info,
                        phase="verified",
                        arcs=len(db.index),
                        paths=sum(r["paths"] for r in db.index.values()),
                        path_upper=db.total["paths"],
                    )
                ),
            )


def package_tables(root, tables):
    """Create a compact, checked review archive without the raw signal cache."""
    from .engine import VERSION, digest
    import fcntl
    import tempfile
    import zipfile

    target = root.with_name(root.name + "-review.zip")
    check((root / "complete.json").is_file(), "Run is incomplete. Check status first.")
    with (root / ".stability.lock").open("r") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError as err:
            raise ValueError("Wait for the active worker to finish.") from err
        meta = {
            file: (root / file).read_bytes()
            for file in ("progress.json", "manifest.json", "complete.json")
        }
        check(
            json.loads(meta["progress.json"])["phase"] == "verified",
            "Complete the verify step first.",
        )
        stamp = json.loads(meta["complete.json"])
        m = json.loads(meta["manifest.json"])
        check(
            digest(encode(m).encode()) == stamp["manifest"],
            "Manifest checksum mismatch",
        )
        names = {"summary.json", "report.html", "captures.csv"} | {
            f"{x}.csv" for x in tables
        }
        check(
            set(stamp["files"]) == names and m["version"] == VERSION,
            "Unexpected study outputs.",
        )
        with tempfile.TemporaryDirectory(dir=root.parent) as scratch:
            working = Path(scratch) / "review.zip"
            with zipfile.ZipFile(
                working, "w", compression=zipfile.ZIP_DEFLATED
            ) as archive:
                for name, data in meta.items():
                    archive.writestr(name, data)
                for name in sorted(names):
                    data = (root / name).read_bytes()
                    check(
                        digest(data) == stamp["files"][name], "Changed output " + name
                    )
                    archive.writestr(name, data)
            working.replace(target)
    print("Review archive", target)
    return target


def run_stages(db, stages, document, validate):
    """Checkpoint, reduce and replay an ordered set of study modules."""
    from .engine import digest
    from .firelab.capture import Pause, csv_text

    root = db.root
    t = {k: [] for stage in stages for k in stage.TABLES}
    raw = {k for stage in stages for k in stage.RAW}

    def snapshot(status):
        return dict(
            protocol=db.manifest,
            plan=db.total,
            status=status,
            counts={
                "arcs": len(db.index),
                "paths": sum(r["paths"] for r in db.index.values()),
                "grids": len(getattr(db, "grids", ())),
                "probes": sum(x["density"] ** 2 for x in t.get("probes", ())),
                "max_fire_error": max(
                    (r["reconstruction"] for r in db.index.values()), default=0
                ),
            },
            **{k: v for k, v in t.items() if k not in raw},
        )

    def publish(status="running"):
        if db.verify:
            return
        db.progress(True)
        data = snapshot(status)
        atomic(root / "summary.json", encode(data) + "\n")
        atomic(root / "report.html", document(data))

    try:
        publish()
        for stage in stages:
            stage.run(db, t, publish)
        validate(db, t)
        data = snapshot("complete")
        files = {
            "summary.json": encode(data) + "\n",
            "report.html": document(data),
            "captures.csv": csv_text([db.index[k] for k in sorted(db.index)]),
        }
        files.update(
            {k + ".csv": (csv_text(rows) if rows else "") for k, rows in t.items()}
        )
        files["complete.json"] = (
            encode(
                {
                    "manifest": digest(encode(db.manifest).encode()),
                    "files": {k: digest(txt.encode()) for k, txt in files.items()},
                }
            )
            + "\n"
        )
        for name, txt in files.items():
            if db.verify:
                check(
                    (root / name).read_bytes() == txt.encode(),
                    "Replay mismatch in " + name,
                )
            else:
                atomic(root / name, txt)
        db.phase = "complete"
        db.progress(True)
        print(
            "Verified" if db.verify else "Complete", encode(data["counts"]), flush=True
        )
        print(root / "report.html")
        return True
    except (Pause, KeyboardInterrupt) as e:
        if db.verify:
            raise
        db.phase = "paused"
        publish("paused")
        print("Paused. Run the same start command to resume.")
        if isinstance(e, KeyboardInterrupt):
            raise
        return False
    except Exception:
        db.phase = "failed"
        publish("failed")
        raise
