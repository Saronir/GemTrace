"""Self-contained refinement charts and fresh bounded CPU comparisons. No NumPy required."""

import json
import subprocess
import tempfile
import threading
from pathlib import Path

from .design import CONTROLS, LIGHTS
from .engine import check, digest
from .refinement import control_task, protocol, record, task
from .trajectory import integrate, motion, read_facets

_lock = threading.Lock()


def document(path=None, token=""):
    here = Path(__file__).resolve().parent
    data = json.loads((path or here.parent / "reference" / "refinement.json").read_text(encoding="utf8"))
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    return (
        (here / "refinement.html")
        .read_text(encoding="utf8")
        .replace("__TOKEN__", json.dumps(token))
        .replace("__STUDY__", payload)
    )


def live(binary, params):
    """One independently reproducible seed block. No user-supplied CLI flags."""
    check(
        isinstance(params, dict)
        and set(params) == {"family", "light", "seed", "axis", "fixed", "start", "end"},
        "Expected case, axis, fixed setting, start, end and seed",
    )
    f, light, axis = [params[k] for k in ("family", "light", "axis")]
    check(f in tuple(CONTROLS) and light in LIGHTS, "Invalid cut family or lighting")
    start, end, fixed, seed = [params[k] for k in ("start", "end", "fixed", "seed")]
    check(
        all(type(v) is int for v in (start, end, fixed, seed)) and 0 <= seed < 2**31,
        "Use integer levels and a seed in 0..2147483647",
    )
    check(
        (axis in ("spatial", "angular", "spectral") and start < end)
        or (axis == "wavelength" and start == end and fixed == 24),
        "Choose increasing native levels or equal wavelength budgets",
    )
    # Accept only the native comparisons that the shipped study actually contains.
    cfg = protocol("study", seed, "")
    plan = {(w, n) for w, n, _ in cfg["plan"]}
    tasks = []
    for value in (start, end):
        if axis == "angular":
            check(value in (3, 5, 9, 17, 33) and fixed in (32, 128), "Unknown angular comparison")
            w, n, views = 24, fixed, value
        else:
            w, n = (value, fixed) if axis == "spatial" else (fixed, value)
            check((w, n) in plan, "Unsupported spatial or spectral level")
            views = 3
        tasks.append(task(cfg, f, light, 0, w, n, views))
    if axis == "wavelength":
        tasks[1] = control_task(cfg, f, light, 0, start)
    check(_lock.acquire(blocking=False), "Another refinement pair is running")
    try:
        cfg["binary"] = digest(Path(binary).read_bytes())
        results = []
        with tempfile.TemporaryDirectory(prefix="gt-refine-") as tmp:
            for meta, flags in tasks:
                stats, d, txt = record(Path(tmp), cfg, flags, binary)
                views = d["performance"]["rocking"]["panes"]
                cells = read_facets(txt, len(views))
                metrics = integrate(
                    views, lambda i, j, cells=cells: motion(cells[i], cells[j]), len(views)
                )
                results.append({**meta, **stats, **metrics})
        return {"pair": results, "settings": params}
    except (subprocess.SubprocessError, RuntimeError, OSError) as exc:
        raise ValueError(
            "Could not trace the CPU comparison. Check the executable and available disk space."
        ) from exc
    finally:
        _lock.release()
