#!/usr/bin/env python3
"""Preview or move old GemTrace release directories on Linux. Never delete a file."""

import argparse
from datetime import datetime
import os
from pathlib import Path
import re
import sys

VERSION = re.compile(r"GemTrace-v0\.2[3-9]\.0")
BACKUP = re.compile(r"GemTrace-backup-20\d{6}[-_]\d{6}")
DEFAULT_DEV = Path(__file__).resolve().parents[2]


def open_paths():
    """Best effort for local processes owned by the current user."""
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            paths = [proc / "cwd", proc / "exe", *(proc / "fd").iterdir()]
        except OSError:
            continue
        for link in paths:
            try:
                path = link.readlink()
            except OSError:
                continue
            if path.is_absolute():
                yield path


def reason(source, destination, in_use):
    if source.is_symlink() or not source.is_dir() or source.is_mount():
        return "link, mount or non-directory"
    if (source / ".git").exists() or (source / ".git").is_symlink():
        return "Git checkout"
    if source in in_use or Path(__file__).resolve().is_relative_to(source):
        return "in use"
    if destination.exists() or destination.is_symlink():
        return "destination exists"
    return ""


def move(dev, apply=False, backups=False, restore=None):
    dev = dev.expanduser().resolve(strict=True)
    if not dev.is_dir() or not (dev / "GemTrace").is_dir():
        raise ValueError("Expected a dev folder with a GemTrace checkout")
    if apply and not Path("/proc/self/fd").is_dir():
        raise ValueError("The active process check requires Linux /proc")
    archive = dev.parent / "archive"
    if archive.is_symlink() or archive == dev:
        raise ValueError("Use a separate, non-linked archive directory")
    if restore:
        src = restore.expanduser().resolve(strict=True)
        if src.parent != archive or not re.fullmatch(
            r"GemTrace-20\d{6}-\d{6}-\d{6}", src.name
        ):
            raise ValueError(
                "Select the timestamped GemTrace archive made by this tool"
            )
        dst = dev
    else:
        src = dev
        dst = archive / datetime.now().strftime("GemTrace-%Y%m%d-%H%M%S-%f")
    candidates = [
        p
        for p in sorted(src.iterdir())
        if VERSION.fullmatch(p.name)
        or ((backups or restore) and BACKUP.fullmatch(p.name))
    ]
    busy = {
        parent
        for f in open_paths()
        for parent in (f, *f.parents)
        if parent.parent == src
    }
    moved = 0
    for source in candidates:
        target = dst / source.name
        why = reason(source, target, busy)
        if why:
            print(f"Skip {source.name} ({why})")
            continue
        if apply:
            if not restore and not moved:
                dst.mkdir(mode=0o700, parents=True, exist_ok=False)
            # rename fails across filesystems. Never copy and remove as a fallback.
            source.rename(target)
        print(f"{'Moved' if apply else 'Would move'} {source} → {target}")
        moved += 1
    if not moved:
        print("No eligible directories")
    elif not apply:
        print("Preview only. Repeat with --apply to move these directories.")
    elif not restore:
        print(f"Restore with --restore '{dst}' --apply")
    return dst


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dev",
        type=Path,
        default=DEFAULT_DEV,
        help="Parent directory of the main GemTrace checkout",
    )
    parser.add_argument(
        "--include-backups",
        action="store_true",
        help="Also archive date-stamped backup folders",
    )
    parser.add_argument(
        "--restore",
        type=Path,
        metavar="ARCHIVE",
        help="Move archived releases back without overwriting anything",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually move directories, default is a dry run",
    )
    args = parser.parse_args()
    move(args.dev, args.apply, args.include_backups, args.restore)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as err:
        sys.exit(f"Archive stopped: {err}")
