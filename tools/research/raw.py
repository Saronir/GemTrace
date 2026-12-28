"""Stream cache records into a portable, verified archive or check it without rerendering."""

import argparse
import gzip
import json
import math
from contextlib import nullcontext
from pathlib import Path

from .analyze import read
from .engine import check, digest, summarize


def source(root, pack):
    if pack:
        paths = sorted((root / "cache").glob("*/*.json"))
        for path in paths:
            yield path.read_text()
    else:
        with gzip.open(root / "records.jsonl.gz", "rt") as stream:
            yield from stream


def process(root, pack):
    manifest = json.loads((root / "manifest.json").read_text())
    binary = manifest["binary"]
    check(manifest["version"] in ("0.14.0", "0.15.0", "0.16.0"), "Unsupported study version")
    tables = [root / "runs.csv"]
    if (root / "confirm").is_dir():
        tables.extend(
            root / "confirm" / (level + ".csv") for level in ("screen", "audit", "spp128", "dense")
        )
    targets = {}
    rows = 0
    total = 0
    for table in tables:
        for row in read(table):
            targets.setdefault(row["key"], []).append(row)
            rows += 1
            total += int(row["paths"])
    count = len(targets)
    tmp = root / "records.jsonl.gz.tmp"
    unique_paths = 0
    with gzip.open(tmp, "wt", compresslevel=5) if pack else nullcontext() as stream:
        for text in source(root, pack):
            rec = json.loads(text)
            key = rec["key"]
            flags = rec["flags"]
            detail = rec["record"]
            check(key == digest(json.dumps([binary, flags], sort_keys=True).encode()), "Bad key")
            check(
                rec["checksum"] == digest(json.dumps(detail, sort_keys=True).encode()),
                "Bad raw checksum",
            )
            metrics = summarize(detail, flags, manifest["version"])
            for row in targets.pop(key):
                for name, value in metrics.items():
                    check(
                        math.isclose(value, float(row[name]), rel_tol=1e-12, abs_tol=1e-14),
                        "Raw value changed " + key + " " + name,
                    )
            if stream:
                stream.write(text.strip() + "\n")
            unique_paths += metrics["paths"]
    check(not targets, "Missing raw records")
    if pack:
        tmp.replace(root / "records.jsonl.gz")
    print(
        json.dumps(
            {
                "evaluations": rows,
                "distinct": count,
                "logical_paths": total,
                "distinct_paths": unique_paths,
            }
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--pack", action="store_true", help="Create records.jsonl.gz from the local cache")
    args = p.parse_args()
    process(args.data, args.pack)
