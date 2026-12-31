"""Render two pages of v0.28 evidence for the v0.29 study. Requires Matplotlib."""

import argparse
import json
import textwrap
from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle
import numpy as np

DATA = Path(__file__).parent / "reference/evidence28.json"
sea, blue, rust, plum, ink, muted = (
    "#007366",
    "#345fab",
    "#a84d21",
    "#95415a",
    "#142e3d",
    "#456070",
)


def make_page(d, unknown):
    accent = rust if unknown else sea
    f = plt.figure(figsize=(11.3, 12.2), facecolor="white")

    def txt(x, y, s, size=11, color=ink, **kwargs):
        f.text(x, y, s, ha="left", va="top", fontsize=size, color=color, **kwargs)

    def rule(y, c="#d7e1e3", h=0.001):
        f.add_artist(
            Rectangle((0.047, y), 0.906, h, transform=f.transFigure, color=c, lw=0)
        )

    rule(0.963, accent, 0.003)
    txt(
        0.047,
        0.95,
        "GEMTRACE    /    0.29.0       +       MEASUREMENT STUDY",
        10,
        accent,
        weight="bold",
    )
    txt(0.80, 0.95, "WORK RUN     0.28", 10, accent, weight="bold")
    txt(
        0.046,
        0.92,
        (
            "What the next run needs to resolve"
            if unknown
            else "What the simulations establish"
        ),
        25,
        ink,
        family="DejaVu Serif",
    )
    txt(
        0.048,
        0.873,
        (
            "These v0.28 measurements motivate four tests. No overnight v0.29 results are assumed."
            if unknown
            else "The geometry pair is fixed. Each chart isolates a different change in how the light is measured."
        ),
        12,
        muted,
    )

    def panel(i, tag, title, body):
        top = 0.832 - 0.195 * i
        rule(top)
        txt(0.048, top - 0.016, f"0{i+1}     /     " + tag, 9.5, accent, weight="bold")
        txt(0.048, top - 0.042, title, 14, ink, weight="bold")
        txt(0.048, top - 0.074, textwrap.fill(body, 48), 10.6, muted, linespacing=1.36)
        a = f.add_axes([0.567, top - 0.141, 0.371, 0.108])
        a.spines[:].set_visible(False)
        a.tick_params(labelsize=9.5, colors=muted, length=0, pad=5)
        a.set_axisbelow(True)
        return a

    def label(a, s):
        a.set_xlabel(s, color=muted, size=9.5, labelpad=6)

    def ci(a, rows, key, labels, scale=1, zero=0):
        for i, r in enumerate(rows):
            v = r[key] * scale
            a.plot(
                [r["lo"] * scale, r["hi"] * scale],
                [i, i],
                lw=3,
                c=accent,
                alpha=0.63,
                solid_capstyle="round",
            )
            a.scatter(v, i, s=60, c=accent, zorder=3, edgecolors="white")
        a.axvline(zero, lw=1.15, c=plum, ls="--")
        a.set_yticks(range(len(rows)), labels)
        a.set_ylim(len(rows) - 0.55, -0.45)
        a.grid(axis="x", color="#e4e9eb")

    def legend(a, count=2):
        a.legend(
            loc="lower center",
            bbox_to_anchor=(0.5, 1.005),
            frameon=False,
            fontsize=9.3,
            labelcolor=ink,
            ncol=count,
            borderaxespad=0,
            handlelength=1.3,
            handletextpad=0.4,
            columnspacing=1.15,
        )

    def line(a, ys, labels, c, style="o-"):
        a.plot(range(len(ys)), ys, style, lw=2, ms=5, color=c, label=labels)
        a.grid(axis="y", color="#e4e9eb")

    rows = d["transport"]
    cells = ["N2", "P093", "Steep"]
    if not unknown:
        a = panel(
            0,
            "FIRE",
            "Scoring first adds 14.2%",
            "In all six scenes, averaging four scores gave more fire than scoring their pooled light. Each film had 2,048 samples per pixel (spp). The rays were identical and brightness agreed within rounding.",
        )
        for j, (light, name, col) in enumerate(
            [("stripboxes", "Stripboxes", blue), ("studio", "Studio", sea)]
        ):
            values = [
                100 * (r["score_first"] / r["pool_first"] - 1)
                for r in d["pooling"]
                if r["light"] == light
            ]
            a.barh(
                np.arange(3) + (j - 0.5) * 0.36,
                values,
                height=0.32,
                color=col,
                label=name,
            )
        legend(a)
        a.set_yticks(range(3), cells)
        a.set_xlim(0, 19)
        a.grid(axis="x", color="#e4e9eb")
        label(a, "Extra fire relative to pooling first (%)")
        a = panel(
            1,
            "RAY TRANSPORT",
            "Fire error falls 20% at 512 spp",
            "Continuing at total internal reflection reduced root mean square error at similar surface work. Ratios below one favour continuation. The 32 spp interval crosses one. All targets were finite.",
        )
        ci(
            a,
            [r for r in rows if r["arm"] == "matched"],
            "rmse_ratio",
            ["32 spp", "128 spp", "512 spp"],
            zero=1,
        )
        label(a, "Error ratio with paired 95% bootstrap intervals")
        a = panel(
            2,
            "SCINTILLATION",
            "Onsets depend on frame rate",
            "The last doubling raised flash counts by 30.2% and shortened mean duration by 24.1%. The average number of simultaneous complete flashes rose only 1.2%. Each curve uses its own finest value as 100%.",
        )
        for k, name, col in [
            ("rate_hz", "Onsets / s", blue),
            ("load", "Simultaneous", sea),
        ]:
            v = [100 * r[k] / d["cadence"][0][k] for r in reversed(d["cadence"])]
            line(a, v, name, col)
        legend(a)
        a.set_xticks(range(5), ["1/4°", "1/8°", "1/16°", "1/32°", "1/64°"])
        a.set_yticks([25, 50, 75, 100], ["25%", "50%", "75%", "100%"])
        label(a, "Native detector · angular step")
        a = panel(
            3,
            "WORST-VIEW RETURN",
            "Steep gains return margin",
            "Both designs passed all 32 cutting trials. On a supplementary common 192 × 192 grid, Steep had higher worst-view return in all 32 pairs. The three estimates reuse the same perturbations.",
        )
        ci(a, d["returns"], "mean_pp", ["96 × 96", "Adaptive", "192 × 192"])
        label(a, "Steep − N2 (percentage points) · paired 95% intervals")
    else:
        a = panel(
            0,
            "FIRE",
            "Does the offset decay predictably?",
            "At 512 spp, offsets from finite targets account for 97.9% of standard mean square error. SD measures repeat scatter. Vary budget and partition count to test how fast the scoring gap decays.",
        )
        for key, name, col in [
            ("mean_error", "Mean offset", rust),
            ("sd", "Within-scene SD", blue),
        ]:
            line(a, [r[key] * 1000 for r in rows if r["arm"] == "standard"], name, col)
        legend(a)
        a.set_xticks(range(3), ["32", "128", "512"])
        a.set_ylim(0, 8.2)
        label(a, "Samples per pixel · fire units × 1,000")
        a = panel(
            1,
            "RAY TRANSPORT",
            "Can the target change the verdict?",
            "At 512 spp, the target that would equalize the two policies’ errors lies above every single-film reference. Test this margin with independent, deeper targets for each policy.",
        )
        for key, name, col, symbol in [
            ("target", "Pooled", sea, "o"),
            ("max_single", "Max single", blue, "s"),
            ("tie", "Tie", rust, "D"),
        ]:
            a.scatter(
                range(6),
                [1000 * r[key] for r in d["sensitivity"]],
                color=col,
                marker=symbol,
                s=31,
                label=name,
            )
        legend(a, 3)
        a.grid(axis="y", color="#e4e9eb")
        a.set_xticks(range(6), cells * 2)
        a.set_xlim(-0.45, 5.45)
        a.set_ylim(6.7, 12.65)
        a.axvline(2.5, color="#d2dcdf")
        label(a, "Stripboxes (left) and studio (right) · fire × 1,000")
        a = panel(
            2,
            "SCINTILLATION",
            "Which cut looks livelier?",
            "The ranking changes with illumination and detector layout. Four repeats per scene leave substantial uncertainty. Repeat at fixed shutter and detection thresholds on matched arcs inside and beyond the audited angles.",
        )
        for j, (light, name, col) in enumerate(
            [("stripboxes", "Stripboxes", blue), ("studio", "Studio", rust)]
        ):
            values = [
                next(
                    r["load"]
                    for r in d["detector"]
                    if r["light"] == light and r["method"] == k
                )
                for k in ("native", "array", "binned")
            ]
            a.barh(
                np.arange(3) + (j - 0.5) * 0.36,
                values,
                height=0.32,
                color=col,
                label=name,
            )
        a.axvline(0, color=ink, lw=0.8)
        legend(a)
        a.set_yticks(range(3), ["Native", "Twins", "Binned"])
        a.grid(axis="x", color="#e4e9eb")
        label(a, "Steep − N2 · simultaneous complete tracks at 1/64°")
        a = panel(
            3,
            "DECISION STABILITY",
            "Is either cut preferable?",
            "The two cuts split utility wins 16–16. The average advantage for Steep crosses zero at a 10.4% motion weight. Hold the weights fixed and count decision errors on new cutting trials, including ties and gate failures.",
        )
        ci(
            a,
            d["utility"],
            "total",
            ["Studio", "Window", "Stripboxes", "All lights"],
            scale=1000,
        )
        label(a, "Steep − N2 utility × 1,000 · paired 95% intervals")
    rule(0.053)
    txt(
        0.048,
        0.041,
        "Simulated diamonds   /   Conditional intervals   /   P093 appears only in the earlier study.",
        9.3,
        muted,
    )
    txt(
        0.875,
        0.041,
        "02   /   02" if unknown else "01   /   02",
        9.5,
        accent,
        weight="bold",
    )
    return f


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("results/figures29"))
    out = p.parse_args().out
    out.mkdir(exist_ok=True, parents=True)
    data = json.loads(DATA.read_bytes())
    with PdfPages(out / "GemTrace-v0.29.0-evidence.pdf") as pdf:
        for i, name in enumerate(("findings", "questions")):
            fig = make_page(data, i)
            pdf.savefig(fig)
            fig.savefig(out / f"GemTrace-v0.29.0-{name}.png", dpi=165)
            plt.close(fig)


if __name__ == "__main__":
    main()
