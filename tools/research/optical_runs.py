"""Verified three-pose, four-objective simulations for matched decision experiments."""

from random import Random

from .decision_core import stream
from .design import LIGHTS, aggregate, physical, scenario, violation
from .engine import check, trace
from .run import LIMITS, columns


def design(seed, family):
    rng = Random(seed)
    return physical(family, [rng.random() for _ in range(5)])


def panel(seed, role, block, n):
    """Balance lights exactly in each block. The two cuts see the same operating conditions."""
    check(n % 3 == 0 and n > 0, "Use a positive multiple of three scenarios")
    rows = []
    for i in range(n):
        scene = scenario(seed, role, block, i)
        scene["light"] = LIGHTS[i % 3]
        scene["seed"] = stream(seed, role, block, i, "rays")
        rows.append(scene)
    return rows


def simulate(s, rows):
    """Rows carry family, nominal geometry, scene and (side,spp,WLR,map,probe) spec."""

    def one(row):
        f, x, scene, spec = row
        return trace(s.binary, s.fingerprint, s.root / "cache", f, x, spec, scene, s.version)

    # Deduplicate native work even when several algorithms request the same design.
    unique = {}
    ids = []
    for job in rows:
        f, x, scene, spec = job
        key = (
            f,
            tuple(x),
            scene["seed"],
            scene["light"],
            scene["yaw"],
            scene["rotation"],
            scene["observer"],
            tuple(scene["offsets"]),
            tuple(spec),
        )
        unique[key] = job
        ids.append(key)
    by_key = dict(zip(unique, s.new_pool.map(one, unique.values()), strict=True))
    results = []
    for job, key in zip(rows, ids, strict=True):
        f, x, scene, spec = job
        record = by_key[key]
        m = record["metrics"]
        s.add(record["key"], m["paths"], m["closure"], m["residual"], record["seconds"])
        results.append(
            dict(
                family=f,
                side=spec[0],
                spp=spec[1],
                **columns(x),
                **columns(record["actual"], "made_"),
                **{k: v for k, v in scene.items() if k != "offsets"},
                **m,
                feasible=int(violation(m, LIMITS) == 0),
                key=record["key"],
                seconds=record["seconds"],
            )
        )
    return results


def evaluate(s, family, designs, scenes, spec, runs, **context):
    """A paired panel for each design. Preserve raw keys even on a cache hit."""
    jobs = [(family, d["geometry"], scene, spec) for d in designs for scene in scenes]
    results = simulate(s, jobs)
    aggregates = []
    for i, d in enumerate(designs):
        rows = results[i * len(scenes) : (i + 1) * len(scenes)]
        runs.extend(dict(**q, **context, design=d["id"]) for q in rows)
        aggregates.append(aggregate(rows, LIMITS))
    return aggregates
