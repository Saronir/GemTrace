"""Fixed-budget designs and constrained NSGA-II. No renderer or numerical package needed."""

from itertools import product
from math import inf
from random import Random
from statistics import mean

NAMES = ("table", "crown", "pavilion", "culet", "lower-half", "girdle")
DOMAINS = {
    "oec": ((0.40, 0.53), (38.0, 44.0), (39.0, 42.0), (0.02, 0.10), (0.40, 0.60)),
    "round": ((0.54, 0.58), (33.0, 36.0), (40.2, 41.4), (0.0, 0.01), (0.75, 0.85)),
}
# Prior release controls are deliberately not constrained to the first-pass grids.
CONTROLS = {"oec": (0.475, 41.75, 40.5, 0.02, 0.60, 0.03), "round": (0.53, 36.75, 41.4, 0.0, 0.75, 0.03)}
TOL = (0.005, 0.2, 0.2, 0.005, 0.005, 0.005)
LIGHTS = ("studio", "soft-window", "stripboxes")
OBJECTIVES = ("wlr", "spread", "fire", "motion")
SCALES = (0.25, 0.15, 0.010, 0.10)
METHODS = ("grid", "random", "nsga2")
PROFILES = {
    # population, generations, blocks, screen scenarios, selection, audit, repeats
    "smoke": (4, 2, 1, 1, 2, 3, 2),
    "pilot": (16, 2, 2, 3, 8, 24, 6),
    "study": (27, 9, 3, 3, 16, 128, 12),
    "extended": (27, 9, 10, 6, 64, 512, 32),
}
LEVELS = {
    "screen": (12, 8, 1024, 32, 2),
    "select": (20, 24, 4096, 48, 2),
    "audit": (24, 32, 8192, 64, 4),
    "dense": (40, 128, 32768, 96, 4),
}


def scenario(seed, stage, block, i):
    rng = Random(f"gemtrace.study.1/{seed}/{stage}/{block}/{i}")
    light = rng.choice(LIGHTS)
    if stage == "screen":
        light = LIGHTS[(i + block) % len(LIGHTS)]
    if stage == "stress":
        light = ("light-tent", "office", "warm")[i % 3]
    return {
        "stage": stage,
        "block": block,
        "i": i,
        "seed": rng.randrange(1, 2**31),
        "light": light,
        "yaw": rng.uniform(0.0, 45.0),
        "rotation": rng.uniform(-180.0, 180.0),
        "observer": rng.uniform(10.0, 20.0),
        "offsets": [rng.uniform(-v, v) for v in TOL],
    }


def manufacture(geometry, scene):
    values = [x + d for x, d in zip(geometry, scene["offsets"], strict=True)]
    values[3] = max(0.0, values[3])
    return tuple(values)


def physical(family, u):
    return tuple(
        round(lo + t * (hi - lo), 10) for (lo, hi), t in zip(DOMAINS[family], u, strict=True)
    ) + (0.03,)


def utility(values):
    return mean(v / (v + k) for v, k in zip(values, SCALES, strict=True))


def violation(r, limits):
    ret, ext, win = limits
    return sum(
        (
            max(0.0, 1 - r["return"] / ret),
            max(0.0, r["extinction"] / ext - 1),
            max(0.0, r["window"] / win - 1),
        )
    )


def aggregate(records, limits):
    z = [violation(r, limits) for r in records]
    return {
        "obj": tuple(mean(r[k] for r in records) for k in OBJECTIVES),
        "score": mean(r["score"] for r in records),
        "failures": sum(v > 0 for v in z),
        "violation": mean(z),
        "n": len(records),
    }


def preference(row):
    return row["failures"], row["violation"], -row["score"], row["id"]


def dominates(a, b):
    va = (a["failures"], a["violation"])
    vb = (b["failures"], b["violation"])
    if va != vb:
        return va < vb
    return all(x >= y for x, y in zip(a["obj"], b["obj"])) and a["obj"] != b["obj"]


def rank(pop):
    """Assign Pareto front and normalized crowding distance in place."""
    out = [[] for _ in pop]
    degree = [0] * len(pop)
    for i, a in enumerate(pop):
        for j in range(i):
            if dominates(a, pop[j]):
                out[i].append(j)
                degree[j] += 1
            elif dominates(pop[j], a):
                out[j].append(i)
                degree[i] += 1
    level = 0
    front = [i for i, n in enumerate(degree) if n == 0]
    while front:
        current = [pop[i] for i in front]
        for r in current:
            r.update(rank=level, crowd=0.0)
        for k in range(len(current[0]["obj"])):
            current.sort(key=lambda r: r["obj"][k])
            low, high = current[0]["obj"][k], current[-1]["obj"][k]
            if low == high:
                continue
            current[0]["crowd"] = current[-1]["crowd"] = inf
            for prev, r, nxt in zip(current, current[1:], current[2:]):
                r["crowd"] += (nxt["obj"][k] - prev["obj"][k]) / (high - low)
        nxt = []
        for i in front:
            for j in out[i]:
                degree[j] -= 1
                if not degree[j]:
                    nxt.append(j)
        level += 1
        front = nxt
    return pop


def breed(pop, rng):
    def pick():
        a, b = rng.sample(pop, 2)
        return min((a, b), key=lambda r: (r["rank"], -r["crowd"]))["u"]

    # Arithmetic recombination followed by Gaussian mutation and clipping.
    a, b = pick(), pick()
    child = []
    for x, y in zip(a, b):
        t = rng.uniform(-0.2, 1.2)
        z = t * x + (1 - t) * y
        if rng.random() < 0.2:
            z += rng.gauss(0, 0.15)
        child.append(max(0.0, min(1.0, z)))
    return tuple(child)


def search(family, method, seed, block, population, generations, evaluate, *, lower_bounds=None):
    """evaluate(batch) returns one aggregate per design, in the same order."""
    rng = Random(f"gemtrace.search.1/{seed}/{family}/{block}")
    size = population * generations
    # Partial profiles use a deterministic space-filling subset of the same 3^5 grid.
    grid = list(product((0.0, 0.5, 1.0), repeat=5))
    if size != len(grid):
        Random(1701).shuffle(grid)
    history, parents, seen = [], [], set()
    for gen in range(generations):
        batch = []
        while len(batch) < population:
            if method == "grid":
                u = grid[len(history) + len(batch)]
            elif method == "nsga2" and parents:
                u = breed(parents, rng)
            else:
                u = tuple(rng.random() for _ in range(5))
            geom = physical(family, u)
            if lower_bounds is not None:
                lo,hi = lower_bounds
                geom = (*geom[:4], round(lo + (hi-lo)*u[4],10), geom[5])
            if geom in seen:
                continue
            seen.add(geom)
            batch.append({"id": len(history) + len(batch), "gen": gen, "u": u, "geometry": geom})
        for r, estimate in zip(batch, evaluate(batch), strict=True):
            r.update(estimate)
        history.extend(batch)
        if method == "nsga2":
            merged = rank(parents + batch)
            rng.shuffle(merged)
            parents = sorted(merged, key=lambda r: (r["rank"], -r["crowd"]))[:population]
    # Retain all evaluation results, even individuals discarded by NSGA-II.
    rank(history)
    return history, min(history, key=preference)
