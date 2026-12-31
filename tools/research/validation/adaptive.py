"""Paired finalist races with an independent score bank at identical fidelity.

Both policies consume the same number of selection arcs at each checkpoint.
Compute their union once. A decision sees only its policy's prefixes.
"""

from math import isfinite, sqrt
from statistics import mean, stdev

from ..design import LIGHTS, OBJECTIVES, utility
from ..engine import check, digest
from ..firelab.protocol import LIMITS, encode
from ..robustness.protocol import flags

RAW = ("adaptive_records", "adaptive_trace")
TABLES = ("adaptive", "adaptive_summary", "finalists", *RAW)
REFERENCE = "oec-5375"
# Best proxy-feasible utility in v0.26.0 search blocks 1–5. The block 0
# winner is the shared P008 anchor. Ties in this release use name order.
CHALLENGERS = {
    "oec-b1-p093": (
        0.4688374848,
        40.3471254001,
        39.3913220022,
        0.0408892959,
        0.5168285029,
        0.03,
    ),
    "oec-b2-p002": (
        0.4757034678,
        41.0102130814,
        39.2614494821,
        0.0366074633,
        0.5218874389,
        0.03,
    ),
    "oec-b3-p074": (
        0.4924455996,
        40.1284168454,
        39.5053926205,
        0.0390860457,
        0.5392213402,
        0.03,
    ),
    "oec-b4-p096": (
        0.4817205599,
        40.1878148921,
        39.3736905655,
        0.0393739232,
        0.548543097,
        0.03,
    ),
    "oec-b5-p083": (
        0.4772949451,
        40.3164974818,
        39.3267817156,
        0.0424590686,
        0.5682282403,
        0.03,
    ),
}
GATES = ("return", "extinction", "window")
POLICIES = ("equal", "adaptive")


def settings(profile):
    blocks, width, spp, initial, held, lights, wlr = {
        "smoke": (1, 12, 8, 2, 2, 1, 256),
        "pilot": (3, 16, 64, 3, 4, 2, 2048),
        "work": (8, 24, 256, 4, 12, 3, 8192),
    }[profile]
    return dict(
        blocks=blocks,
        width=width,
        spp=spp,
        initial=initial,
        held=held,
        lights=list(LIGHTS[:lights]),
        wlr=wlr,
        z=1.5,
        limits=list(LIMITS),
        challengers={k: list(g) for k, g in CHALLENGERS.items()},
    )


def pool(m):
    items = {k: list(m["anchors"][k]) for k in ("oec-p008", REFERENCE, "oec-n2")}
    items.update(m["adaptive"]["challengers"])
    check(
        len(items) == 8 and len(set(map(tuple, items.values()))) == 8,
        "Expected eight distinct finalists",
    )
    return items


def plan(m):
    s = m["adaptive"]
    # Equal sees 3n repeats of all eight designs. The adaptive survivors
    # see n, 3n, then 7n. Only two need anything beyond the equal bank.
    rows = []
    for label, count in (("Selection", 32 * s["initial"]), ("Holdout", 8 * s["held"])):
        arcs = count * s["blocks"] * len(s["lights"])
        rows.append(
            dict(
                stage="Finalists · " + label,
                arcs=arcs,
                paths=6 * s["width"] ** 2 * s["spp"] * arcs,
            )
        )
    return rows


def request(m, geometry, block, role, repeat, light):
    s = m["adaptive"]
    # Common path and wavelength streams across cuts and policies.
    return flags(
        m,
        "oec",
        light,
        s["width"],
        s["spp"],
        "validation-finalists",
        block,
        role,
        repeat,
        g=geometry,
        optics=(s["wlr"], 2 * s["width"]),
        grid=4,
    )


def _se(values):
    return stdev(values) / sqrt(len(values)) if len(values) > 1 else None


def paired(first, second):
    diffs = [x - y for x, y in zip(first, second, strict=True)]
    return mean(diffs), _se(diffs)


def halve(samples, z):
    """Protect the highest mean. Let noisy challengers compete for other slots."""
    score = {k: mean(v) for k, v in samples.items()}
    leader = min(score, key=lambda k: (-score[k], k))
    gaps = {k: paired(v, samples[leader]) for k, v in samples.items()}
    upper = {k: d + z * se for k, (d, se) in gaps.items()}
    order = sorted(samples, key=lambda k: (k != leader, -upper[k], -score[k], k))
    survivors = order[: len(samples) // 2]
    rows = [
        dict(
            name=k,
            leader=leader,
            score=score[k],
            gap=gaps[k][0],
            gap_se=gaps[k][1],
            upper_gap=upper[k],
            retained=k in survivors,
        )
        for k in order
    ]
    return leader, survivors, rows


def _block(m, block, fetch, t):
    """Perform one race. fetch(role, requests) returns rows keyed by request."""
    s = m["adaptive"]
    items = pool(m)
    all_names = sorted(items)
    data = {}

    def observe(role, names, count):
        coords = [
            (name, i, light)
            for i in range(count)
            for name in names
            for light in s["lights"]
        ]
        missing = [c for c in coords if (role, c) not in data]
        if missing:
            jobs = [
                request(m, items[name], block, role, i, light)
                for name, i, light in missing
            ]
            for c, row in zip(missing, fetch(role, missing, jobs), strict=True):
                data[role, c] = row
        return {
            name: [
                mean(data[role, (name, i, light)]["score"] for light in s["lights"])
                for i in range(count)
            ]
            for name in names
        }

    active = all_names
    locked = []
    for stage in (1, 2, 3):
        base = stage * s["initial"]
        race = (2**stage - 1) * s["initial"]
        equal = observe("select", all_names, base)
        adaptive = observe("select", active, race)
        leader, keep, trace = halve(adaptive, s["z"])
        uniform = min(all_names, key=lambda k: (-mean(equal[k]), k))
        for row in trace:
            t["adaptive_trace"].append(
                dict(block=block, stage=stage, repeats=race, **row)
            )
        budget = base * len(all_names) * len(s["lights"])
        locked.append(
            (
                stage,
                budget,
                [
                    (uniform, base, mean(equal[uniform])),
                    (leader, race, mean(adaptive[leader])),
                ],
            )
        )
        active = keep

    # Holdout starts only after locking all six choices. Ranking is by
    # utility. A failed arc check is reported separately and never censored.
    test = observe("holdout", all_names, s["held"])
    scores = {name: mean(v) for name, v in test.items()}
    best = max(scores.values())
    results = {}
    for name in all_names:
        delta, se = paired(test[name], test[REFERENCE])
        rows = [
            data["holdout", (name, i, light)]
            for i in range(s["held"])
            for light in s["lights"]
        ]
        ret, ext, win = s["limits"]
        passed = all(
            r["return"] >= ret and r["extinction"] <= ext and r["window"] <= win
            for r in rows
        )
        results[name] = dict(
            block=block,
            name=name,
            geometry=items[name],
            audit_score=scores[name],
            audit_se=_se(test[name]),
            audit_rank=1 + sum(v > scores[name] for v in scores.values()),
            audit_pass=passed,
            delta=delta,
            se=se,
        )
        t["finalists"].append(results[name])
    for stage, budget, picks in locked:
        gain, gain_se = paired(test[picks[1][0]], test[picks[0][0]])
        for policy, (name, count, selected) in zip(POLICIES, picks, strict=True):
            t["adaptive"].append(
                dict(
                    **results[name],
                    method=policy,
                    budget=budget,
                    stage=stage,
                    repeats=count,
                    selected_score=selected,
                    regret=best - scores[name],
                    gain=gain,
                    gain_se=gain_se,
                )
            )


def summaries(choices):
    rows = []
    for stage in (1, 2, 3):
        a, b = [
            [r for r in choices if r["stage"] == stage and r["method"] == policy]
            for policy in POLICIES
        ]
        gains = [r["gain"] for r in b]
        rows.append(
            dict(
                stage=stage,
                budget=b[0]["budget"],
                blocks=len(b),
                gain=mean(gains),
                gain_se=_se(gains),
                wins=sum(v > 0 for v in gains),
                ties=gains.count(0),
                losses=sum(v < 0 for v in gains),
                adaptive_regret=mean(r["regret"] for r in b),
                equal_regret=mean(r["regret"] for r in a),
                adaptive_passes=sum(r["audit_pass"] for r in b),
                equal_passes=sum(r["audit_pass"] for r in a),
            )
        )
    return rows


def run(db, t, publish):
    m = db.manifest
    blocks = m["adaptive"]["blocks"]
    for block in range(blocks):

        def fetch(role, coords, jobs):
            db.phase = f"Finalists · {block+1}/{blocks} · {role}"
            for start in range(0, len(jobs), 24):
                batch = jobs[start : start + 24]
                for j, (x, cap) in enumerate(
                    zip(batch, db.batch(batch), strict=True), start
                ):
                    v = cap["metrics"]
                    name, repeat, light = coords[j]
                    row = dict(
                        block=block,
                        role=role,
                        name=name,
                        repeat=repeat,
                        light=light,
                        key=db.key(x),
                        seed=x["seed"],
                        wave_seed=x["wavelength-seed"],
                        score=v["score"],
                        obj=[v[k] for k in OBJECTIVES],
                        **{k: v[k] for k in GATES},
                    )
                    t["adaptive_records"].append(row)
                    yield row

        _block(m, block, fetch, t)
        t["adaptive_summary"] = summaries(t["adaptive"])
        publish()


def validate(m, t):
    """Rebuild the allocation and the decisions from the actual ordered tape."""
    rows = t["adaptive_records"]
    expected_count = sum(r["arcs"] for r in plan(m))
    check(
        len(rows) == expected_count == len({r["key"] for r in rows}),
        "Incomplete or duplicate finalist captures",
    )
    expected = {k: [] for k in TABLES}
    tape = iter(rows)
    for block in range(m["adaptive"]["blocks"]):

        def fetch(role, coords, jobs):
            for c, x in zip(coords, jobs, strict=True):
                row = next(tape, None)
                check(
                    row is not None
                    and row["block"] == block
                    and row["role"] == role
                    and (row["name"], row["repeat"], row["light"]) == c
                    and row["key"] == digest(encode([m["binary"], x]).encode())
                    and row["seed"] == x["seed"]
                    and row["wave_seed"] == x["wavelength-seed"],
                    "Finalist stream mismatch",
                )
                check(
                    len(row["obj"]) == len(OBJECTIVES)
                    and all(isfinite(v) and v >= 0 for v in row["obj"])
                    and all(0 <= row[k] <= 1 for k in GATES)
                    and row["score"] == utility(row["obj"]),
                    "Invalid finalist measurement",
                )
                yield row

        _block(m, block, fetch, expected)
    expected["adaptive_summary"] = summaries(expected["adaptive"])
    check(
        next(tape, None) is None
        and all(t[k] == expected[k] for k in TABLES if k != "adaptive_records"),
        "Inconsistent finalist allocation or choices",
    )
