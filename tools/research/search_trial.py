"""v0.19. Compare searches at two camera budgets with matched proposal counts."""

from collections import defaultdict

from .analyze import volume
from .decision_core import interval, stream
from .design import CONTROLS, METHODS, SCALES, rank, search
from .engine import check
from .optical_runs import evaluate, panel
from .run import columns, stats

SETTINGS = {
    "smoke": {
        "blocks": 2,
        "population": 4,
        "generations": 2,
        "width": 12,
        "levels": [8, 16],
        "train": 3,
        "wlr": 512,
        "map": 16,
        "probe": 2,
    },
    "study": {
        "blocks": 8,
        "population": 8,
        "generations": 2,
        "width": 12,
        "levels": [8, 64],
        "train": 3,
        "wlr": 1024,
        "map": 24,
        "probe": 2,
    },
    "extended": {
        "blocks": 32,
        "population": 27,
        "generations": 9,
        "width": 24,
        "levels": [32, 256],
        "train": 6,
        "wlr": 8192,
        "map": 64,
        "probe": 4,
    },
}


def front(pop):
    """The feasible nondominated set. No feasible design means an empty set."""
    return [q for q in rank(pop) if q["rank"] == 0 and q["failures"] == 0]


def hypervolume(pop):
    return volume([tuple(v / (v + s) for v, s in zip(q["obj"], SCALES, strict=True)) for q in pop])


def signature(row):
    return tuple(row["geometry"])


def jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a or b else None


def compare(a, b, method, population):
    l, r = [{signature(q) for q in group["population"]} for group in (a, b)]
    check(
        [signature(q) for q in a["population"][:population]]
        == [signature(q) for q in b["population"][:population]],
        "Initial population changed",
    )
    check(method == "nsga2" or l == r, "Fixed proposals changed")
    return {
        "changed": int(signature(a["best"]) != signature(b["best"])),
        "design_overlap": jaccard(l, r),
        "front_overlap": jaccard(map(signature, a["members"]), map(signature, b["members"])),
        "low_hv": hypervolume(a["members"]),
        "high_hv": hypervolume(b["members"]),
        "low_front": len(a["members"]),
        "high_front": len(b["members"]),
        "low_failures": a["best"]["failures"],
        "high_failures": b["best"]["failures"],
    }


def summarize(rows, metrics, keys=("family", "method")):
    groups = defaultdict(list)
    for q in rows:
        groups[tuple(q[k] for k in keys)].append(q)
    summary = []
    for values, draws in groups.items():
        check(len({q["block"] for q in draws}) == len(draws), "Use one result per block")
        row = dict(zip(keys, values, strict=True), blocks=len(draws))
        for k in metrics:
            sample = [q[k] for q in draws if q[k] is not None]
            ci = interval(sample) if sample else {"mean": None, "low": None, "high": None, "n": 0}
            row[k] = ci["mean"]
            for z in ["low", "high", "n"]:
                row[k + "_" + z] = ci[z]
        summary.append(row)
    return summary


def run(s):
    p = s.settings
    calls = []
    proposals = []
    comparisons = []
    archives = []
    for b in range(p["blocks"]):
        scenes = panel(s.seed, "paired-train", b, p["train"])
        locks = []
        for f in CONTROLS:
            for method in METHODS:
                results = []
                for n in p["levels"]:
                    spec = (p["width"], n, p["wlr"], p["map"], p["probe"])

                    def score(rows, f=f, method=method, spec=spec, scenes=scenes):
                        return evaluate(s, f, rows, scenes, spec, calls, method=method)

                    history, best = search(
                        f,
                        method,
                        stream(s.seed, "proposals"),
                        b,
                        p["population"],
                        p["generations"],
                        score,
                    )
                    members = front(history)
                    check(len(history) == p["population"] * p["generations"], "Proposal count changed")
                    results.append({"best": best, "members": members, "population": history})
                    for d in history:
                        proposals.append(
                            dict(
                                block=b,
                                family=f,
                                method=method,
                                spp=n,
                                proposal=d["id"],
                                generation=d["gen"],
                                **columns(d["geometry"]),
                                **stats(d),
                                rank=d["rank"],
                                chosen=int(d is best),
                                front=int(d in members),
                            )
                        )
                    # Store physical geometries. Proposal numbers can denote different children in two searches.
                    lock = {
                        "family": f,
                        "method": method,
                        "spp": n,
                        "best": signature(best),
                        "front": [signature(d) for d in members],
                    }
                    locks.append(lock)
                    archives.append(dict(block=b, **lock))
                comparisons.append(
                    dict(block=b, family=f, method=method, **compare(*results, method, p["population"]))
                )
        s.seal(f"train-{b}", locks)
        s.progress(f"block {b + 1}/{p['blocks']}")
    s.table("calls", calls)
    s.table("proposals", proposals)
    s.table("changes", comparisons)
    rows = summarize(
        comparisons,
        ["changed", "design_overlap", "front_overlap", "low_hv", "high_hv", "low_front", "high_front"],
    )
    return s.finish({"rows": rows, "blocks": comparisons, "locked": archives})
