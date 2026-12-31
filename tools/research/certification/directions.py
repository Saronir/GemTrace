"""Joint decisions at fixed poses. Grid phases are quadrature, not iid samples."""

import json
import math
import subprocess
import time

from ..design import NAMES
from ..engine import atomic, check, digest
from ..firelab.capture import Pause
from ..firelab.protocol import encode
from .protocol import LIMITS, exposures, poses

TABLES = ("angles", "checks", "probes", "angular_exposures")
RAW = ("angular_exposures",)
RET, EXT, WIN = LIMITS


def request(m, name, yaw, tilt, n, full=True, phase=(0.5, 0.5)):
    return {
        "cut": "old-european" if name.startswith("oec") else "round",
        "material": "diamond",
        "diameter": 6.5,
        **dict(zip(NAMES, m["anchors"][name], strict=True)),
        "yaw": yaw,
        "elevation": 90 - tilt,
        "fov": m["field"],
        "density": n,
        "phase-x": phase[0],
        "phase-y": phase[1],
        "probe-nm": 550,
        "transport": "full" if full else "window",
    }


def grid(db, x):
    key = db.key(x)
    path = db.root / "directions" / (key + ".json")
    new = not path.exists()
    if new:
        check(not db.verify, "Missing direction " + key)
        cmd = [
            str(db.binary),
            "direction",
            *[s for k, v in x.items() for s in ("--" + k, str(v))],
        ]
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
        check(run.returncode == 0, run.stderr[-1200:])
        obj = {"flags": x, "result": json.loads(run.stdout)}
    else:
        obj = json.loads(path.read_bytes())
        checksum = obj.pop("sha256")
        check(
            obj["flags"] == x and digest(encode(obj).encode()) == checksum,
            "Corrupt direction " + key,
        )
    r = obj["result"]
    check(
        r["yaw_deg"] == x["yaw"]
        and r["elevation_deg"] == x["elevation"]
        and 0 <= r["direct"] <= r["hits"] <= x["density"] ** 2
        and r["hits"] > 0
        and r["window"] == r["direct"] / r["hits"],
        "Invalid direction counts",
    )
    if x["transport"] == "full":
        energy = [r[k] for k in ("return", "leakage", "glare", "absorbed", "residual")]
        check(
            all(0 <= v <= 1 for v in energy)
            and abs(sum(energy) - 1) < 1e-9
            and r["residual"] < 1e-6,
            "Unbalanced directional energy",
        )
    else:
        check("return" not in r, "Unexpected transport mode")
    if new:
        atomic(path, encode(dict(**obj, sha256=digest(encode(obj).encode()))) + "\n")
    return dict(
        density=x["density"],
        dx=x["phase-x"],
        dy=x["phase-y"],
        hits=r["hits"],
        direct=r["direct"],
        window=r["window"],
        **{"return": r.get("return")},
    )


def batches(db, jobs):
    for i in range(0, len(jobs), db.jobs):
        if time.monotonic() >= db.limit:
            raise Pause()
        group = jobs[i : i + db.jobs]
        tasks = [db.pool.submit(grid, db, x) for x in group]
        for x, task in zip(group, tasks, strict=True):
            row = task.result()
            db.grids.add(db.key(x))
            yield row
        db.progress()


def baseline(m, name, yaw, tilt):
    n = m["grid"]
    return [
        request(m, name, yaw, tilt, n, False),
        request(m, name, yaw, tilt, n * 2, False),
        *[request(m, name, yaw, tilt, n, True, phase) for phase in m["phases"]],
    ]


def combine(rows):
    """Four disjoint translations partition the centered double-density grid."""
    first, fine, *phases = rows
    check(
        len(phases) == 4
        and all(sum(x[k] for x in phases) == fine[k] for k in ("hits", "direct")),
        "Phase partition mismatch",
    )
    fine["return"] = math.fsum(x["hits"] * x["return"] for x in phases) / fine["hits"]
    return fine


def ambiguous(previous, current, limit, floor):
    # A deterministic last-step sensitivity, not a confidence interval.
    return abs(current - limit) <= max(floor, abs(current - previous))


def decide(ret, win, ext):
    """Any resolved violation excludes the view. A straddling band cannot pass."""
    errors, uncertain = [], []
    for metric, vals, limit, higher, margin in (
        ("return", ret, RET, True, 0.0005),
        ("window", win, WIN, False, 0.0001),
        ("extinction", ext, EXT, False, 0.005),
    ):
        if len(vals) > 1 and ambiguous(vals[-2], vals[-1], limit, margin):
            uncertain.append(metric)
        elif (higher and vals[-1] < limit) or (not higher and vals[-1] > limit):
            errors.append(metric)
    if errors:
        return "fail", ", ".join(errors)
    if uncertain:
        return "unresolved", ", ".join(uncertain)
    return "pass", ""


def spectral(db, t, name, points, confirm=False):
    m = db.manifest
    out = []
    for start in range(0, len(points), 6):
        chunk = points[start : start + 6]
        batch = [x for p in chunk for x in exposures(m, name, *p, confirm)]
        it = iter(zip(batch, db.batch(batch), strict=True))
        for split, yaw, tilt in chunk:
            panes = []
            for light in m["rigs"]:
                flags, v = next(it)
                pane = v["panes"][2]
                check(
                    pane["yaw"] == yaw
                    and pane["elevation"] == 90 - tilt
                    and pane["light"] == light,
                    "Wrong exposure",
                )
                panes.append(pane)
                t["angular_exposures"].append(
                    dict(
                        name=name,
                        split=split,
                        yaw=yaw,
                        tilt=tilt,
                        light=light,
                        confirmation=confirm,
                        spp=flags["spp"],
                        key=db.key(flags),
                        **{
                            k: pane[k]
                            for k in (
                                "return",
                                "window",
                                "extinction",
                                "brightness",
                                "fire",
                            )
                        },
                    )
                )
            out.append(
                (
                    min(p["return"] for p in panes),
                    max(p["extinction"] for p in panes),
                    panes[0]["window"],
                )
            )
    return out


def triggered(v, bounds, margins):
    first, second = v["ret"]
    w0, w1 = v["win"]
    low, high = bounds
    # Use all tied extrema, including mirror poses. A vanishing window is flat.
    r = (
        min(first, second) <= RET + margins["return"]
        or math.isclose(second, low, abs_tol=1e-12)
        or v["low_phase"] < RET
    )
    w = (high > 0 and math.isclose(w1, high, abs_tol=1e-12)) or (
        max(w0, w1, v["high_phase"]) >= WIN - margins["window"]
    )
    return r, w


def audit_split(db, t, name, split):
    m = db.manifest
    n = m["grid"]
    points = [p for p in poses(m) if p[0] == split]
    db.phase = f"Exposure · {name} · {split}"
    native = spectral(db, t, name, points)
    db.phase = f"Phase checks · {name} · {split}"
    jobs = [x for _, y, a in points for x in baseline(m, name, y, a)]
    records = list(batches(db, jobs))
    states = []
    for i, ((_, yaw, tilt), (ret, ext, window)) in enumerate(
        zip(points, native, strict=True)
    ):
        group = records[6 * i : 6 * (i + 1)]
        fine = combine(group)
        check(window == group[0]["window"], "Window and spectral probes disagree")
        group[0]["return"] = ret
        states.append(
            dict(
                yaw=yaw,
                tilt=tilt,
                rows=group,
                ret=[ret, fine["return"]],
                win=[window, fine["window"]],
                ext=[ext],
                low_phase=min(x["return"] for x in group[2:]),
                high_phase=max(x["window"] for x in group[2:]),
                rg=2 * n,
                wg=2 * n,
            )
        )
    bounds = (min(v["ret"][-1] for v in states), max(v["win"][-1] for v in states))
    for v in states:
        v["deep_r"], v["deep_w"] = triggered(v, bounds, m["margins"])
    for factor in (4, 8, 16):
        db.phase = f"Refinement · {name} · {split} · {factor*n}"
        pending = [v for v in states if v["deep_r"] or v["deep_w"]]
        cells = [
            request(m, name, v["yaw"], v["tilt"], factor * n, v["deep_r"])
            for v in pending
        ]
        for v, obs in zip(pending, batches(db, cells), strict=True):
            v["rows"].append(obs)
            if v["deep_r"]:
                v["ret"].append(obs["return"])
                v["rg"] = factor * n
            v["win"].append(obs["window"])
            v["wg"] = factor * n
            v["deep_r"] = (
                factor == 4 and v["deep_r"] and ambiguous(*v["ret"][-2:], RET, 0.0005)
            )
            v["deep_w"] = v["deep_w"] or obs["window"] >= WIN - m["margins"]["window"]
    ext_check = [v for v in states if v["ext"][0] >= EXT - m["margins"]["extinction"]]
    db.phase = f"Extinction checks · {name} · {split}"
    more = spectral(
        db, t, name, [(split, v["yaw"], v["tilt"]) for v in ext_check], True
    )
    for v, (ret, ext, w) in zip(ext_check, more, strict=True):
        check(abs(ret - v["ret"][0]) < 1e-12 and w == v["win"][0], "Changed geometry")
        v["ext"].append(ext)
    result = []
    for v in states:
        tag = dict(name=name, split=split, yaw=v["yaw"], tilt=v["tilt"])
        t["probes"].extend(dict(**tag, **row) for row in v["rows"])
        ret, win, ext = v["ret"], v["win"], v["ext"]
        status, reason = decide(ret, win, ext)
        # Count raw gate reversals separately from the guard against unresolved passes.
        initial = ret[0] >= RET and win[0] <= WIN and ext[0] <= EXT
        final = ret[-1] >= RET and win[-1] <= WIN and ext[-1] <= EXT
        result.append(
            dict(
                **tag,
                base_return=ret[0],
                base_window=win[0],
                base_extinction=ext[0],
                min_return=ret[-1],
                window=win[-1],
                max_extinction=ext[-1],
                return_grid=v["rg"],
                window_grid=v["wg"],
                spp=m["scan_spp"] * (4 if len(ext) > 1 else 1),
                status=status,
                reason=reason,
                flipped=initial != final,
                return_step=abs(ret[-1] - ret[-2]),
                window_step=abs(win[-1] - win[-2]),
                phase_min_return=v["low_phase"],
                phase_max_window=v["high_phase"],
            )
        )
    t["angles"].extend(result)
    failures = sum(x["status"] == "fail" for x in result)
    uncertain = sum(x["status"] == "unresolved" for x in result)
    outcome = "fail" if failures else "unresolved" if uncertain else "pass"
    t["checks"].append(
        dict(
            name=name,
            split=split,
            geometry=m["anchors"][name],
            views=len(result),
            min_return=min(x["min_return"] for x in result),
            window=max(x["window"] for x in result),
            max_extinction=max(x["max_extinction"] for x in result),
            status=outcome,
            passed=outcome == "pass",
            refined=sum(len(v["rows"]) > 6 or len(v["ext"]) > 1 for v in states),
            flips=sum(x["flipped"] for x in result),
            unresolved=uncertain,
            failed=failures,
        )
    )


def run(db, t, publish):
    for name in db.manifest["anchors"]:
        for split in ("select", "audit"):
            audit_split(db, t, name, split)
            publish()


def validate(m, t):
    expected = {(name, *p) for name in m["anchors"] for p in poses(m)}
    key = lambda r: (r["name"], r["split"], r["yaw"], r["tilt"])
    check(
        len(t["angles"]) == len(expected) and {key(x) for x in t["angles"]} == expected,
        "Missing or duplicate view",
    )
    check(len(t["checks"]) == len(m["anchors"]) * 2, "Missing joint audit")
    check(
        len(t["angular_exposures"])
        == len(m["rigs"]) * sum(1 + (v["spp"] > m["scan_spp"]) for v in t["angles"]),
        "Exposure count mismatch",
    )
    for x in t["angles"]:
        check(
            x["status"] != "pass"
            or (
                x["min_return"] >= RET
                and x["window"] <= WIN
                and x["max_extinction"] <= EXT
            ),
            "False acceptance",
        )
        check(
            x["return_grid"] in [2 * m["grid"], 4 * m["grid"], 8 * m["grid"]]
            and x["return_grid"] <= x["window_grid"] <= 16 * m["grid"],
            "Invalid refinement",
        )

    # Rebuild the outcomes from the individual records. This catches a stale
    # maximum, a missing tie, or accidentally using the first grid after refinement.
    from collections import defaultdict

    probes = defaultdict(list)
    spectra = defaultdict(list)
    for row in t["probes"]:
        probes[key(row)].append(row)
    for row in t["angular_exposures"]:
        spectra[key(row)].append(row)
    check(set(probes) == set(spectra) == expected, "Wrong pose inventory")
    for v in t["angles"]:
        group = probes[key(v)]
        center = sorted(
            (z for z in group if z["dx"] == z["dy"] == 0.5), key=lambda z: z["density"]
        )
        shifts = [z for z in group if z["dx"] != 0.5]
        check(
            len(shifts) == 4
            and len(center) + 4 == len(group)
            and {(z["dx"], z["dy"]) for z in shifts} == set(map(tuple, m["phases"]))
            and [z["density"] for z in center]
            == [m["grid"] * 2**i for i in range(len(center))],
            "Missing phase or skipped level",
        )
        check(
            all(z["direct"] / z["hits"] == z["window"] for z in group),
            "Window ratio mismatch",
        )
        fine = combine([center[0], center[1].copy(), *shifts])
        check(fine["return"] == center[1]["return"], "Shifted return mismatch")
        ret = [z["return"] for z in center if z["return"] is not None]
        win = [z["window"] for z in center]
        ext = []
        for repeat in [False, True]:
            bank = [z for z in spectra[key(v)] if z["confirmation"] == repeat]
            if repeat and not bank:
                check(
                    ext[0] < EXT - m["margins"]["extinction"], "No extinction follow-up"
                )
                continue
            check(
                sorted(z["light"] for z in bank) == sorted(m["rigs"])
                and all(
                    z["window"] == win[0]
                    and abs(z["return"] - ret[0]) < 1e-12
                    and z["spp"] == m["scan_spp"] * (4 if repeat else 1)
                    for z in bank
                ),
                "Inconsistent angular exposures",
            )
            ext.append(max(z["extinction"] for z in bank))
        check(
            v["base_return"] == ret[0]
            and v["base_extinction"] == ext[0]
            and v["base_window"] == win[0]
            and v["min_return"] == ret[-1]
            and v["window"] == win[-1]
            and v["max_extinction"] == ext[-1]
            and v["return_grid"] == center[len(ret) - 1]["density"]
            and v["window_grid"] == center[-1]["density"]
            and (v["status"], v["reason"]) == decide(ret, win, ext),
            "Inconsistent retained view",
        )
    check(
        {(x["name"], x["split"]) for x in t["checks"]}
        == {(x[0], x[1]) for x in expected},
        "Duplicate direction bank",
    )
    for bank in t["checks"]:
        group = [z for z in t["angles"] if key(z)[:2] == (bank["name"], bank["split"])]
        nfail = sum(z["status"] == "fail" for z in group)
        nun = sum(z["status"] == "unresolved" for z in group)
        summary = "fail" if nfail else "unresolved" if nun else "pass"
        check(
            bank["views"] == len(group)
            and bank["status"] == summary
            and bank["failed"] == nfail
            and bank["unresolved"] == nun
            and bank["passed"] == (summary == "pass")
            and bank["min_return"] == min(z["min_return"] for z in group)
            and bank["max_extinction"] == max(z["max_extinction"] for z in group)
            and bank["window"] == max(z["window"] for z in group),
            "Wrong direction bank decision",
        )
