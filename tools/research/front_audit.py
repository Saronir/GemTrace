"""v0.20. Select a comparator on A, then evaluate the locked portfolios and comparator on B."""

from .decision_core import encode
from .design import CONTROLS, METHODS, preference
from .engine import check, digest
from .optical_runs import evaluate, panel
from .run import columns, stats
from .search_trial import front, hypervolume, summarize

SETTINGS = {
    "smoke": {"spp": 32, "scenes": 3},
    "study": {"spp": 128, "scenes": 3},
    "extended": {"spp": 512, "scenes": 12},
}


def portfolio(locks):
    """Stable integer identity by manufactured design parameters, including discarded NSGA-II parents."""
    candidates = sorted({tuple(x) for q in locks for x in [q["best"], *q["front"]]})
    by = {g: i for i, g in enumerate(candidates)}
    arms = {
        (q["method"], q["spp"]): {
            "best": by[tuple(q["best"])],
            "front": [by[tuple(x)] for x in q["front"]],
        }
        for q in locks
    }
    check(len(arms) == len(locks) == 2 * len(METHODS), "Incomplete matched lock")
    return [{"id": i, "geometry": x} for i, x in enumerate(candidates)], arms


def independent(*panels):
    seen = set()
    for scenes in panels:
        seeds = {q["seed"] for q in scenes}
        check(
            len(seeds) == len(scenes) and not seen.intersection(seeds), "Training or audit sample reused"
        )
        seen.update(seeds)


def audit_scores(verified, arms, reference):
    nondominated = front(verified)
    ids = {q["id"] for q in nondominated}
    by = {q["id"]: q for q in verified}
    out = {}
    for key, arm in arms.items():
        winner = by[arm["best"]]
        members = arm["front"]
        eligible = [by[i] for i in members if not by[i]["failures"]]
        out[key] = {
            "selected": arm["best"],
            "reference": reference,
            "score": winner["score"],
            "pass_rate": 1 - winner["failures"] / winner["n"],
            "violation": winner["violation"],
            "gap": by[reference]["score"] - winner["score"],
            "locked": len(members),
            "feasible": len(eligible),
            "surviving": sum(i in ids for i in members),
            "retention": sum(i in ids for i in members) / len(members) if members else None,
            "hv": hypervolume(eligible),
            "union_hv": hypervolume(nondominated),
            "winner_on_front": int(winner["id"] in ids),
        }
    return out, ids


def run(s, training):
    protocol = training["protocol"]
    check(
        protocol["stage"] == "search"
        and protocol["seed"] == s.seed
        and protocol["profile"] == s.profile,
        "Incompatible training run",
    )
    p = protocol["settings"]
    settings = s.settings
    check(settings["spp"] > max(p["levels"]), "Audit must have higher fidelity")
    spec = (p["width"], settings["spp"], p["wlr"], p["map"], p["probe"])
    s.seal("training", {"sha256": digest(encode(training).encode())})
    calls = []
    by_design = []
    comparisons = []
    paired = []
    catalog = []
    for b in range(p["blocks"]):
        a = panel(s.seed, "audit-select", b, settings["scenes"])
        test = panel(s.seed, "audit-held", b, settings["scenes"])
        independent(panel(s.seed, "paired-train", b, p["train"]), a, test)
        selected = {}
        for f in CONTROLS:
            locks = [q for q in training["locked"] if q["block"] == b and q["family"] == f]
            designs, arms = portfolio(locks)
            estimates = evaluate(s, f, designs, a, spec, calls, phase="select")
            records = [dict(**d, **r) for d, r in zip(designs, estimates, strict=True)]
            champion = min(records, key=preference)["id"]
            selected[f] = (designs, arms, champion, records)
        # The test panel has no influence on the reference design or training archives.
        s.seal(
            f"reference-{b}",
            {f: {"id": v[2], "geometry": v[0][v[2]]["geometry"]} for f, v in selected.items()},
        )
        for f, (designs, arms, champion, records) in selected.items():
            held = evaluate(s, f, designs, test, spec, calls, phase="held")
            verified = [dict(**d, **r) for d, r in zip(designs, held, strict=True)]
            result, ids = audit_scores(verified, arms, champion)
            for q, t in zip(verified, records, strict=True):
                row = dict(
                    family=f,
                    block=b,
                    id=q["id"],
                    geometry=q["geometry"],
                    reference=int(q["id"] == champion),
                    on_front=int(q["id"] in ids),
                    selection=t["score"],
                    **stats(q),
                )
                catalog.append(row)
                by_design.append(
                    {**{k: v for k, v in row.items() if k != "geometry"}, **columns(q["geometry"])}
                )
            for (method, n), q in result.items():
                comparisons.append(dict(family=f, block=b, method=method, spp=n, **q))
            for method in METHODS:
                low, high = [result[method, n] for n in p["levels"]]
                paired.append(
                    dict(
                        family=f,
                        method=method,
                        block=b,
                        **{
                            k: high[k] - low[k]
                            for k in ["score", "pass_rate", "hv", "gap", "winner_on_front"]
                        },
                    )
                )
        s.progress(f"block {b + 1}/{p['blocks']}")
    for name, data in [
        ("calls", calls),
        ("designs", by_design),
        ("portfolios", comparisons),
        ("contrasts", paired),
    ]:
        s.table(name, data)
    rows = summarize(
        comparisons,
        ["score", "pass_rate", "violation", "gap", "retention", "hv", "union_hv", "winner_on_front"],
        ("family", "method", "spp"),
    )
    delta = summarize(paired, ["score", "pass_rate", "hv", "gap", "winner_on_front"])
    return s.finish(
        {
            "rows": rows,
            "blocks": comparisons,
            "delta": delta,
            "catalog": catalog,
            "training_hash": digest(encode(training).encode()),
            "levels": p["levels"],
        }
    )
