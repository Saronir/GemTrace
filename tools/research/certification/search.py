"""Nested local OEC searches. Freeze both selection rules before auditing any candidate."""

from collections import defaultdict
from math import isfinite
from random import Random
from statistics import mean

from ..design import OBJECTIVES, breed, preference, rank, violation
from ..engine import check
from ..firelab.protocol import LIMITS, seed
from ..robustness.protocol import ANCHORS, flags

RAW = ("search_pool", "search_records")
TABLES = ("search", *RAW)
METHODS = ("random", "nsga2")
POLICIES = ("ordinary", "guarded")
ROLES = ("train", "guard", "audit", "audit_view")


def settings(profile):
    # Acquisition side, nested proposal counts, train and audit samples per pixel.
    starts, width, budgets, train, confirm, repeats, wlr, scan = {
        "smoke": (1, 12, [3, 6], 8, 8, 1, 256, 8),
        "pilot": (2, 16, [4, 8, 16], 16, 64, 2, 1024, 16),
        "work": (6, 24, [8, 16, 32, 64], 32, 256, 2, 8192, 64),
    }[profile]
    n2 = list(ANCHORS["oec-n2"])
    center = n2.copy()
    center[4] = 0.5375
    radii = (0.02, 0.8, 0.30, 0.01, 0.0375)
    return dict(
        starts=starts,
        budgets=budgets,
        population=budgets[0],
        width=width,
        train=train,
        confirm=confirm,
        repeats=repeats,
        scan=scan,
        wlr=wlr,
        lights=["studio", "soft-window", "stripboxes"][
            : {"smoke": 1, "pilot": 2, "work": 3}[profile]
        ],
        controls=[center, n2],
        bounds=[
            [round(x - r, 10), round(x + r, 10)]
            for x, r in zip(center[:5], radii, strict=True)
        ],
        guard=[[15, 0.1], [20, 8]],
        audit_view=[[7.5, 0.1], [17.5, 4], [22.5, 8]],
        limits=list(LIMITS),
    )


def requests(m, block, g, role):
    """Common streams within a block and role. No dependence on proposal order."""
    s = m["search"]
    early = role in ("train", "guard")
    w = min(16, s["width"]) if early else s["width"]
    if role in ("train", "audit"):
        poses = [(25, 8)]
        n = s["train"] if early else s["confirm"]
        optics = (max(256, s["wlr"] // 4), w) if early else (s["wlr"], 2 * w)
    else:
        poses = s[role]
        n = s["train"] if early else s["scan"]
        optics = None
    return [
        flags(
            m,
            "oec",
            light,
            w,
            n,
            "certification-search",
            block,
            role,
            i,
            yaw,
            tilt,
            g=g,
            yaw=yaw,
            tilt=tilt,
            optics=optics,
            grid=2 if role == "train" else 4,
        )
        for i in range(s["repeats"] if role == "audit" else 1)
        for yaw, tilt in poses
        for light in s["lights"]
    ]


def plan(m):
    s = m["search"]
    # Each method reuses the initial population. Later duplicate designs are cached too.
    count = s["starts"] * (2 * max(s["budgets"]) - s["population"])
    rows = []
    for role in ROLES:
        jobs = requests(m, 0, s["controls"][0], role)
        rows.append(
            dict(
                stage="Search · " + role,
                arcs=count * len(jobs),
                paths=count * sum(6 * x["width"] ** 2 * x["spp"] for x in jobs),
            )
        )
    return rows


def _observe(db, records, block, items, role):
    # Bound temporary XYZ storage even for the deepest prefixes.
    for start in range(0, len(items), 4):
        jobs = [
            (name, job)
            for name, geometry in items[start : start + 4]
            for job in requests(db.manifest, block, geometry, role)
        ]
        batch = db.batch([job for _, job in jobs])
        for (name, job), capture in zip(jobs, batch, strict=True):
            objective = role in ("train", "audit")
            if objective:
                v = capture["metrics"]
            else:
                v = capture["panes"][2]
                check(
                    v["yaw"] == job["yaw"] and v["elevation"] == 90 - job["tilt"],
                    "Unexpected constraint view",
                )
            records[name].append(
                {
                    "name": name,
                    "block": block,
                    "role": role,
                    "key": db.key(job),
                    "light": job["light"],
                    "yaw": job["yaw"],
                    "tilt": job["tilt"],
                    "seed": job["seed"],
                    "wave_seed": job["wavelength-seed"],
                    "density": job["width"] * job["probe-grid"],
                    "score": v["score"] if objective else None,
                    "obj": [v[k] for k in OBJECTIVES] if objective else None,
                    **{k: v[k] for k in ("return", "extinction", "window")},
                }
            )


def grade(rows, stage):
    roles = {
        "ordinary": ("train",),
        "guarded": ("train", "guard"),
        "audit": ("audit", "audit_view"),
    }[stage]
    objective = [r for r in rows if r["role"] == roles[0]]
    screen = [r for r in rows if r["role"] in roles]
    errors = [violation(r, LIMITS) for r in screen]
    return {
        "score": mean(r["score"] for r in objective),
        "obj": [mean(r["obj"][j] for r in objective) for j in range(len(OBJECTIVES))],
        "failures": sum(v > 0 for v in errors),
        "violation": mean(errors),
        "min_return": min(r["return"] for r in screen),
        "max_extinction": max(r["extinction"] for r in screen),
        "window": max(r["window"] for r in screen),
    }


def proposals(m, block, method, evaluate):
    """All policies see the same tape. NSGA-II breeds using ordinary training only."""
    s = m["search"]
    rng = Random(seed(m["master"], "certification-local", block))
    pop = s["population"]
    seen, history, parents = set(), [], []
    bounds = s["bounds"]
    for start in range(0, max(s["budgets"]), pop):
        batch = []
        while len(batch) < pop:
            idx = start + len(batch)
            if idx < len(s["controls"]):
                g = tuple(s["controls"][idx])
                u = tuple(
                    (x - a) / (b - a) for x, (a, b) in zip(g[:5], bounds, strict=True)
                )
            else:
                u = (
                    breed(parents, rng)
                    if parents
                    else tuple(rng.random() for _ in bounds)
                )
                g = tuple(
                    round(a + x * (b - a), 10)
                    for x, (a, b) in zip(u, bounds, strict=True)
                ) + (0.03,)
            if g not in seen:
                seen.add(g)
                batch.append(dict(id=idx, u=u, geometry=g))
        for x, result in zip(
            batch, evaluate([x["geometry"] for x in batch]), strict=True
        ):
            name, value = result
            x.update(value, name=name)
            history.append(
                dict(
                    block=block,
                    method=method,
                    id=x["id"],
                    name=name,
                    geometry=list(x["geometry"]),
                    ordinary=value,
                )
            )
        if method == "nsga2":
            merged = rank(parents + batch)
            rng.shuffle(merged)
            parents = sorted(merged, key=lambda x: (x["rank"], -x["crowd"]))[:pop]
    return history


def ordered(pool, stage):
    return sorted(pool, key=lambda x: preference(dict(x[stage], id=x["id"])))


def lock(s, pool):
    """Choose identities before evaluating the test bank."""
    return {
        (method, budget, policy): ordered(
            [x for x in pool if x["method"] == method and x["id"] < budget], policy
        )[0]["name"]
        for method in METHODS
        for budget in s["budgets"]
        for policy in POLICIES
    }


def decisions(pool, locked):
    best = max(
        (x["audit"]["score"] for x in pool if not x["audit"]["failures"]), default=None
    )
    for (method, budget, policy), name in locked.items():
        subset = [x for x in pool if x["method"] == method and x["id"] < budget]
        ranked = ordered(subset, "audit")
        position = next(i for i, x in enumerate(ranked) if x["name"] == name)
        pick = ranked[position]
        a, b = pick[policy], pick["audit"]
        valid = not (a["failures"] or b["failures"])
        feasible = [x for x in ranked if not x["audit"]["failures"]]
        predicted = {x["name"] for x in subset if not x[policy]["failures"]}
        actual = {x["name"] for x in feasible}
        yield dict(
            block=pick["block"],
            method=method,
            policy=policy,
            budget=budget,
            name=name,
            geometry=pick["geometry"],
            lower=pick["geometry"][4],
            selected_score=a["score"],
            audit_score=b["score"],
            selected_pass=not a["failures"],
            audit_pass=not b["failures"],
            eligible=valid,
            audit_rank=position + 1,
            audit_best=feasible[0]["name"] if feasible else None,
            regret=feasible[0]["audit"]["score"] - b["score"] if valid else None,
            global_regret=best - b["score"] if valid else None,
            false_accepts=len(predicted - actual),
            false_rejects=len(actual - predicted),
            feasible=len(feasible),
            min_return=b["min_return"],
            window=b["window"],
            max_extinction=b["max_extinction"],
        )


def run(db, t, publish):
    m = db.manifest
    s = m["search"]
    for block in range(s["starts"]):
        records, names = defaultdict(list), {}
        pool = []

        def evaluate(geometries):
            fresh = []
            for g in geometries:
                if g not in names:
                    names[g] = f"oec-b{block}-p{len(names):03d}"
                    fresh.append((names[g], g))
            _observe(db, records, block, fresh, "train")
            return [
                (names[g], grade(records[names[g]], "ordinary")) for g in geometries
            ]

        for method in METHODS:
            db.phase = f"Search · {block + 1} · {method}"
            pool.extend(proposals(m, block, method, evaluate))
        items = [(name, g) for g, name in names.items()]
        db.phase = f"Search · {block + 1} · guard"
        _observe(db, records, block, items, "guard")
        for row in pool:
            row["guarded"] = grade(records[row["name"]], "guarded")
        locked = lock(s, pool)
        for role in ("audit", "audit_view"):
            db.phase = f"Search · {block + 1} · {role}"
            _observe(db, records, block, items, role)
        for row in pool:
            row["audit"] = grade(records[row["name"]], "audit")
        t["search_pool"].extend(pool)
        t["search_records"].extend(x for rows in records.values() for x in rows)
        t["search"].extend(decisions(pool, locked))
        publish()


def validate(m, t):
    s = m["search"]
    expected, records, geometries = [], defaultdict(list), {}
    check(
        len(t["search_pool"]) == len(METHODS) * max(s["budgets"]) * s["starts"],
        "Incomplete search history",
    )
    for x in t["search_records"]:
        records[x["name"]].append(x)
        check(
            all(
                isfinite(x[k]) and 0 <= x[k] <= 1
                for k in ("return", "extinction", "window")
            ),
            "Invalid search gate",
        )
    for block in range(s["starts"]):
        pool = [x for x in t["search_pool"] if x["block"] == block]
        initial = None
        for method in METHODS:
            batch = [x for x in pool if x["method"] == method]
            check(
                [x["id"] for x in batch] == list(range(max(s["budgets"])))
                and len({tuple(x["geometry"]) for x in batch}) == len(batch),
                "Invalid nested pool",
            )
            first = [r["geometry"] for r in batch[: s["population"]]]
            check(
                first[:2] == s["controls"] and (initial is None or first == initial),
                "Unpaired search controls",
            )
            initial = first
        for x in pool:
            name, g = x["name"], x["geometry"]
            check(
                geometries.setdefault(name, g) == g
                and g[5] == 0.03
                and all(
                    a <= v <= b for v, (a, b) in zip(g[:5], s["bounds"], strict=True)
                ),
                "Search geometry mismatch",
            )
            rows = records[name]
            jobs = [
                (role, job) for role in ROLES for job in requests(m, block, g, role)
            ]
            check(len(rows) == len(jobs), "Missing search observation")
            for obs, (role, job) in zip(rows, jobs, strict=True):
                check(
                    obs["block"] == block
                    and obs["role"] == role
                    and obs["seed"] == job["seed"]
                    and obs["wave_seed"] == job["wavelength-seed"]
                    and all(obs[k] == job[k] for k in ("light", "yaw", "tilt")),
                    "Search stream or view mismatch",
                )
            for stage in (*POLICIES, "audit"):
                check(x[stage] == grade(rows, stage), "Inconsistent search objective")
        expected.extend(decisions(pool, lock(s, pool)))
    check(
        records.keys() == geometries.keys() and expected == t["search"],
        "Search decision or inventory mismatch",
    )
