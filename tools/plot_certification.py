"""Optional Matplotlib plot of one complete 95-pose certification panel."""

import argparse
from collections import Counter
import json
from pathlib import Path


def plot(data, name, output, detail=None):
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt, font_manager
    from matplotlib.ticker import PercentFormatter
    from matplotlib.patches import Rectangle

    m = data["protocol"]
    rows = [r for r in data["angles"] if r["name"] == name]
    if m["schema"] not in ("certification-1", "validation-1") or len(rows) != 95:
        raise ValueError("Select one complete 95-pose panel")
    indexed = {(r["tilt"], r["yaw"]): r for r in rows}
    yaws = sorted({r["yaw"] for r in rows})
    tilts = sorted({r["tilt"] for r in rows})
    if len(yaws) != 19 or len(tilts) != 5 or len(indexed) != 95:
        raise ValueError("Expected 19 distinct yaws and five tilts")
    ret, ext, win = m["limits"]
    counts = Counter(r["status"] for r in rows)
    worst = min(rows, key=lambda x: x["min_return"])
    ink = "#112f3e"
    muted = "#485f6b"
    grey = "#dfe9ed"
    blue = "#4269b5"
    teal = "#007969"
    red = "#ad3654"
    if any(f.name == "IBM Plex Sans" for f in font_manager.fontManager.ttflist):
        matplotlib.rcParams["font.family"] = "IBM Plex Sans"
    height = 9.25 if detail else 6.8
    fig = plt.figure(figsize=(11.6, height), facecolor="white")
    scale = 6.8 / height

    def top(y):
        return 1 - (1 - y) * scale

    def label(x, y, s, pt=12, col=ink, b=False, **kwargs):
        fig.text(
            x,
            top(y),
            s,
            fontsize=pt,
            color=col,
            fontweight="bold" if b else "normal",
            **kwargs,
        )

    label(
        0.055,
        0.938,
        "GEMTRACE   /   V" + m["version"] + "      +      DIRECTIONAL AUDIT",
        10,
        teal,
        True,
    )
    title = (
        "N2 at 53.75% lower halves"
        if name == "oec-5375"
        else ("P008 at 50.65% lower halves" if name == "oec-p008" else name)
    )
    label(0.055, 0.865, title, 24, ink, True)
    label(
        0.945,
        0.87,
        f'{counts["pass"]} passed   ·   {counts["fail"]} failed   ·   {counts["unresolved"]} unresolved',
        12,
        ink,
        True,
        ha="right",
    )
    for i, (metric, val, gate) in enumerate(
        [
            ("Minimum return", worst["min_return"], f"≥ {ret:.0%}"),
            ("Largest window", max(r["window"] for r in rows), f"≤ {win:.0%}"),
            (
                "Worst extinction",
                max(r["max_extinction"] for r in rows),
                f"≤ {ext:.0%}",
            ),
        ]
    ):
        x = 0.055 + 0.303 * i
        fig.add_artist(
            Rectangle(
                (x, top(0.731)),
                0.284,
                0.102 * scale,
                transform=fig.transFigure,
                color="#ecf6f3",
                lw=0,
            )
        )
        label(x + 0.013, 0.796, metric, 10, muted, True)
        label(x + 0.013, 0.751, f"{val:.3%}", 16, ink, True)
        label(x + 0.263, 0.756, gate, 11, ink, False, ha="right")
    label(0.055, 0.66, "Directional return across 19 yaws", 14, ink, True)
    label(0.945, 0.662, "Tilt from face-up", 10, muted, False, ha="right")
    ax = fig.add_axes([0.109, top(0.188), 0.817, 0.395 * scale])
    ax.spines[:].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="y", linewidth=0.9, color=grey)
    for t, col, mk in zip(
        tilts,
        [teal, blue, "#8c5899", "#bb6315", "#687e89"],
        ["o", "^", "s", "D", "v"],
        strict=True,
    ):
        ax.plot(
            yaws,
            [indexed[t, y]["min_return"] for y in yaws],
            color=col,
            label=f"{t:g}°",
            lw=2 if t == 0.1 else 1.4,
            marker=mk,
            markersize=5,
            mec="white",
            mew=0.6,
        )
    ax.axhline(ret, color=red, ls="--", linewidth=1.2, label=f"{ret:.0%} minimum")
    ax.legend(
        loc="lower right",
        ncol=6,
        bbox_to_anchor=(1.02, 1.004),
        frameon=False,
        columnspacing=1.3,
        fontsize=10,
    )
    ax.set_xticks(yaws, [f"{y:g}" for y in yaws])
    ax.tick_params(length=0, pad=8, labelcolor=muted, labelsize=9.6)
    ax.set_xlim(-0.4, 45.4)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=1))
    ax.set_xlabel("Yaw (degrees)", labelpad=10, color=muted)
    ax.set_ylabel("Return", labelpad=12, color=muted)
    ax.margins(y=0.095)
    label(
        0.055,
        0.051 if not detail else 1 - 0.966 / scale,
        "Finite simulation   ·   50 selection and 45 interleaved views   ·   3 lights   ·   550 nm geometric probe   ·   Lines connect tested angles.",
        10,
        muted,
    )
    if detail:
        yaw, tilt = detail
        samples = sorted(
            (r["density"], r["return"])
            for r in data["probes"]
            if r["name"] == name
            and r["yaw"] == yaw
            and r["tilt"] == tilt
            and r["dx"] == r["dy"] == 0.5
            and r["return"] is not None
        )
        if len(samples) < 2:
            raise ValueError("Choose a tested yaw and tilt for the grid detail")
        grid, values = zip(*samples)
        fig.text(
            0.055,
            0.29,
            f"Return at {yaw:g}° yaw and {tilt:g}° tilt",
            color=ink,
            fontsize=14,
            fontweight="bold",
        )
        fig.text(
            0.945,
            0.29,
            "Centred grids   ·   probes per axis",
            color=muted,
            fontsize=10,
            ha="right",
        )
        sub = fig.add_axes([0.109, 0.106, 0.817, 0.142])
        sub.spines[:].set_visible(False)
        sub.set_axisbelow(True)
        sub.grid(axis="y", linewidth=0.9, color=grey)
        sub.axhline(ret, color=red, ls="--", lw=1.25)
        sub.plot(range(len(grid)), values, color=blue, linewidth=1.9)
        span = max(*values, ret) - min(*values, ret) or 0.001
        sub.set_ylim(min(*values, ret) - 0.23 * span, max(*values, ret) + 0.27 * span)
        for i, v in enumerate(values):
            sub.scatter(i, v, s=65, fc=teal if v >= ret else red, ec="white", zorder=5)
            sub.annotate(
                f"{v:.3%}",
                (i, v),
                xytext=(0, 9 if v >= ret else -16),
                textcoords="offset points",
                ha="center",
                color=ink,
                fontsize=10,
                fontweight="bold",
            )
        sub.set_xticks(range(len(grid)), grid)
        sub.margins(x=0.09)
        sub.tick_params(length=0, pad=7, labelcolor=muted, labelsize=10)
        sub.yaxis.set_major_formatter(PercentFormatter(1, decimals=2))
        sub.yaxis.set_major_locator(plt.MaxNLocator(4))
    fig.savefig(output, dpi=165)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--name", default="oec-5375")
    parser.add_argument(
        "--detail",
        nargs=2,
        type=float,
        metavar=("YAW", "TILT"),
        help="Show return on each centred grid at this pose",
    )
    a = parser.parse_args()
    plot(json.loads(a.summary.read_text()), a.name, a.output, a.detail)
