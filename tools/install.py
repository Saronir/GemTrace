#!/usr/bin/env python3
"""Install a GemTrace release into ~/projects/dev/GemTrace and build it.

An existing destination is preserved in a dated sibling directory. Copying is
staged before the destination changes. This script installs no system packages.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile


SOURCE = Path(__file__).resolve().parents[1]
REQUIRED = ("Makefile", "src/main.cpp", "tools/viewer.py")
EXCLUDED_NAMES = {".git", ".hg", ".svn", "__pycache__", ".pytest_cache",
                  ".mypy_cache", ".ruff_cache"}


class InstallError(RuntimeError):
    pass


@dataclass(frozen=True)
class InstallResult:
    destination: Path
    backup: Path | None
    in_place: bool = False


def available_jobs():
    try:
        return max(1, len(os.sched_getaffinity(0)))
    except (AttributeError, OSError):
        return max(1, os.cpu_count() or 1)


def copy_ignore(directory, names):
    return [name for name in names if name in EXCLUDED_NAMES
            or (name.startswith(("build", "cmake-build")) and (Path(directory) / name).is_dir())
            or name.endswith((".pyc", ".pyo", ".log"))]


def validate_source(source):
    if not source.is_dir() or any(not (source / name).is_file() for name in REQUIRED):
        raise InstallError(f"Not a complete GemTrace source directory: {source}")


def backup_name(destination):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    candidate = destination.with_name(f"{destination.name}-backup-{stamp}")
    suffix = 1
    while os.path.lexists(candidate):
        candidate = destination.with_name(f"{destination.name}-backup-{stamp}-{suffix}")
        suffix += 1
    return candidate


def install_project(source, destination):
    source = Path(source).expanduser().resolve()
    raw_destination = Path(destination).expanduser().absolute()
    validate_source(source)
    if raw_destination.is_symlink():
        raise InstallError(f"Destination is a symbolic link; choose its real directory explicitly: {raw_destination}")
    destination = raw_destination.resolve()
    if destination.exists() and not destination.is_dir():
        raise InstallError(f"Destination exists and is not a directory: {destination}")
    if source == destination:
        return InstallResult(destination, None, True)
    if source in destination.parents or destination in source.parents:
        raise InstallError("Source and destination must not contain each other.")

    destination.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=f".{destination.name}-install-", dir=destination.parent))
    backup = None
    try:
        # Build outputs and version-control internals are not release content.
        # Source symlinks are preserved, not followed into unrelated directories.
        shutil.copytree(source, stage, dirs_exist_ok=True, symlinks=True, ignore=copy_ignore)
        validate_source(stage)
        if destination.is_symlink() or (destination.exists() and not destination.is_dir()):
            raise InstallError("Destination changed while the copy was being staged.")
        if destination.exists():
            backup = backup_name(destination)
            destination.rename(backup)
        try:
            stage.rename(destination)
        except OSError as exc:
            restored = False
            if backup is not None and not os.path.lexists(destination):
                try:
                    backup.rename(destination)
                    backup = None
                    restored = True
                except OSError as restore_error:
                    raise InstallError(
                        f"Could not finish installation or restore its original location. "
                        f"Your previous project remains intact at {backup}. "
                        f"Restore error: {restore_error}"
                    ) from exc
            if backup is not None:
                raise InstallError(f"Could not finish installation. Your previous project remains at {backup}: {exc}") from exc
            detail = "The previous destination was restored." if restored else "The source release was not changed."
            raise InstallError(f"Could not finish installation. {detail} {exc}") from exc
        return InstallResult(destination, backup)
    finally:
        # Only the temporary directory created by this invocation is removed.
        # Existing projects, successful installations and backups are never deleted.
        if stage.exists():
            shutil.rmtree(stage)


def display_command(arguments):
    return subprocess.list2cmdline(arguments) if os.name == "nt" else shlex.join(arguments)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--destination", type=Path, default=Path.home() / "projects/dev/GemTrace",
                        help="Install directory (default: ~/projects/dev/GemTrace)")
    parser.add_argument("--source", type=Path, default=SOURCE,
                        help="Source release directory (default: this script's project)")
    parser.add_argument("--no-build", action="store_true", help="Install the sources without compiling")
    parser.add_argument("--build-jobs", type=int, default=available_jobs(), help="Parallel Make jobs (default: available CPUs)")
    parser.add_argument("--launch", action="store_true", help="Open the viewer after a successful build")
    args = parser.parse_args(argv)
    if not 1 <= args.build_jobs <= 1024:
        parser.error("--build-jobs must be between 1 and 1024")
    if args.no_build and args.launch:
        parser.error("--launch requires a build; omit --no-build")
    try:
        result = install_project(args.source, args.destination)
    except (InstallError, OSError, shutil.Error) as exc:
        print(f"GemTrace installation failed: {exc}", file=sys.stderr)
        return 1

    print(f"{'Using existing source directory' if result.in_place else 'Installed source'}: {result.destination}", flush=True)
    if result.backup:
        print(f"Previous project preserved: {result.backup}", flush=True)
        print("Local edits, Git history and previous renders remain in that backup; they were not merged into the new release.", flush=True)
    if not args.no_build:
        make = shutil.which("make")
        if make is None:
            print("Sources are installed, but Make was not found. Install the compiler/build tools separately or use the documented CMake build.", file=sys.stderr)
            return 1
        print(f"Building with {args.build_jobs} parallel jobs…", flush=True)
        try:
            completed = subprocess.run([make, "-j", str(args.build_jobs)], cwd=result.destination, check=False)
        except OSError as exc:
            print(f"Build could not start: {exc}. Installed sources and any backup have been kept.", file=sys.stderr)
            return 1
        if completed.returncode:
            print("Build failed. Installed sources and any previous-project backup have been kept for inspection.", file=sys.stderr)
            return completed.returncode if completed.returncode > 0 else 1
        print("Build finished.", flush=True)
    viewer = [sys.executable, str(result.destination / "tools/viewer.py")]
    print("Start the viewer with:\n  " + display_command(viewer), flush=True)
    print("Run validation with:\n  " + display_command(["make", "-C", str(result.destination), "test"]), flush=True)
    if args.launch:
        try:
            return subprocess.call(viewer, cwd=result.destination)
        except OSError as exc:
            print(f"Could not start the viewer: {exc}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nInstallation/build interrupted. Existing backups have been kept.", file=sys.stderr)
        raise SystemExit(130)
