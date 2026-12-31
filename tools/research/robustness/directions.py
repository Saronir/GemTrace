"""Window-only CPU grids and matched spectral views on disjoint azimuths."""

import json
import subprocess
import time

from ..design import NAMES
from ..engine import atomic, check, digest
from ..firelab.capture import Pause
from ..firelab.protocol import encode
from .protocol import ANCHORS, LIMITS, PROFILES, SHIFTS, flags


def get_grid(db, x):
    path = db.root / "directions" / (db.key(x) + ".json")
    if path.is_file():
        v = json.loads(path.read_bytes())
        checksum = v.pop("sha256")
        check(
            v["flags"] == x and checksum == digest(encode(v).encode()),
            "Corrupt directional counts",
        )
        result = v["result"]
    else:
        check(not db.verify, "Missing direction capture")
        args = [
            str(db.binary),
            "direction",
            *[s for k, v in x.items() for s in ("--" + k, str(v))],
        ]
        run = subprocess.run(
            args, check=False, capture_output=True, text=True, timeout=1800
        )
        check(run.returncode == 0, run.stderr[-1200:])
        result = json.loads(run.stdout)
        v = {"flags": x, "result": result}
        atomic(path, encode(dict(**v, sha256=digest(encode(v).encode()))) + "\n")
    check(
        result["yaw_deg"] == x["yaw"]
        and result["elevation_deg"] == x["elevation"]
        and 0 <= result["direct"] <= result["hits"] <= x["density"] ** 2
        and result["hits"] > 0
        and result["window"] == result["direct"] / result["hits"],
        "Invalid direction",
    )
    return {
        "hits": result["hits"],
        "direct": result["direct"],
        "window": result["window"],
    }


def measure(db, t, name, g, split, points, refine):
    m = db.manifest
    s = PROFILES[m["profile"]]
    spec = []
    factors = (4, 8, 16) if refine else (1, 2)
    for yaw, tilt in points:
        sizes = [(i, 0.5, 0.5) for i in factors] + [
            (factors[0], x, y) for x, y in SHIFTS
        ]
        for k, x, y in sizes:
            opts = {
                "cut": "old-european" if name.startswith("oec") else "round",
                **dict(zip(NAMES, g, strict=True)),
                "diameter": 6.5,
                "material": "diamond",
                "fov": m["field"],
                "yaw": yaw,
                "elevation": 90 - tilt,
                "density": s.grid * k,
                "phase-x": x,
                "phase-y": y,
            }
            spec.append((opts, tilt))
    new = []
    for start in range(0, len(spec), db.jobs):
        if time.monotonic() >= db.limit:
            raise Pause()
        futures = [
            (db.pool.submit(get_grid, db, x), x, tilt)
            for x, tilt in spec[start : start + db.jobs]
        ]
        for task, x, tilt in futures:
            v = task.result()
            row = dict(
                name=name,
                split=split,
                yaw=x["yaw"],
                tilt=tilt,
                density=x["density"],
                dx=x["phase-x"],
                dy=x["phase-y"],
                **v,
            )
            new.append(row)
            db.grids.add(db.key(x))
            t["probes"].append(row)
        db.progress()
    for yaw, tilt in points:
        # The four translated coarse lattices partition the next centered grid.
        sub = [r for r in new if r["yaw"] == yaw and r["tilt"] == tilt]
        for count in ("direct", "hits"):
            check(
                sum(r[count] for r in sub if r["dx"] != 0.5) == sub[1][count],
                "Grid partition mismatch",
            )
    return new


def test_cut(db, t, publish, name, g):
    m = db.manifest
    s = PROFILES[m["profile"]]
    for split, yaws in m["yaws"].items():
        db.phase = f"Directions · {name} · {split}"
        points = [(yaw, tilt) for tilt in s.tilts for yaw in yaws]
        grids = measure(db, t, name, g, split, points, False)
        peak = max(
            (v for v in grids if v["density"] == s.grid * 2), key=lambda r: r["window"]
        )
        high = measure(db, t, name, g, split, [(peak["yaw"], peak["tilt"])], True)
        fine = max(high, key=lambda r: r["density"])
        shifts = [v["window"] for v in high if v["dx"] != 0.5]
        rows = []
        for yaw, tilt in points:
            jobs = [
                flags(
                    m,
                    name,
                    l,
                    s.width,
                    s.scan_spp,
                    "angle",
                    split,
                    name,
                    yaw,
                    tilt,
                    g=g,
                    tilt=tilt,
                    yaw=yaw,
                    grid=s.grid // s.width,
                )
                for l in s.rigs
            ]
            values = db.batch(jobs)
            cells = [x for x in grids if x["yaw"] == yaw and x["tilt"] == tilt]
            primary, second = cells[:2]
            for light, v in zip(s.rigs, values, strict=True):
                pane = v["panes"][2]
                check(
                    pane["window"] == primary["window"]
                    and pane["yaw"] == yaw
                    and pane["elevation"] == 90 - tilt,
                    "Native and window-only views disagree",
                )
                t["angular_exposures"].append(
                    dict(
                        name=name,
                        split=split,
                        yaw=yaw,
                        tilt=tilt,
                        light=light,
                        **{
                            k: pane[k]
                            for k in (
                                "return",
                                "extinction",
                                "fire",
                                "brightness",
                                "window",
                            )
                        },
                    )
                )
            shifted = [x["window"] for x in cells[2:]]
            poses = [v["panes"][2] for v in values]
            rows.append(
                {
                    "name": name,
                    "split": split,
                    "yaw": yaw,
                    "tilt": tilt,
                    "coarse": primary["window"],
                    "window": second["window"],
                    "shift_min": min(shifted),
                    "shift_max": max(shifted),
                    "shift_fails": sum(x > LIMITS[2] for x in shifted),
                    "min_return": min(v["return"] for v in poses),
                    "max_extinction": max(v["extinction"] for v in poses),
                }
            )
        t["angles"].extend(rows)
        ret = min(x["min_return"] for x in rows)
        ext = max(x["max_extinction"] for x in rows)
        # Replace the chosen peak only. Do not erase a failure at another view.
        maximum = max(
            [fine["window"]]
            + [
                x["window"]
                for x in rows
                if (x["yaw"], x["tilt"]) != (peak["yaw"], peak["tilt"])
            ]
        )
        t["checks"].append(
            {
                "name": name,
                "geometry": g,
                "split": split,
                "views": len(rows),
                "yaw": peak["yaw"],
                "tilt": peak["tilt"],
                "coarse_peak": peak["window"],
                "refined": fine["window"],
                "density": fine["density"],
                "shift_min": min(shifts),
                "shift_max": max(shifts),
                "window": maximum,
                "min_return": ret,
                "max_extinction": ext,
                "passed": maximum <= LIMITS[2]
                and ret >= LIMITS[0]
                and ext <= LIMITS[1],
            }
        )
        publish()


def angular(db, t, publish, nominees=False):
    if nominees:
        for row in t["decisions"]:
            if row["scope"] == "overall":
                test_cut(db, t, publish, row["name"], row["geometry"])
    else:
        for name, g in ANCHORS.items():
            test_cut(db, t, publish, name, g)
