#!/usr/bin/env python3
"""Compare three dispersion treatments with Sasián Fig. 19 and two with Figs. 27–28."""

import argparse
from pathlib import Path
import subprocess

import numpy as np
import figure_maps as fm
from reproduce import write_csv


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binary", type=Path, default=Path("build/gemtrace"))
    cli.add_argument("--output", type=Path, default=Path("results/maps"))
    cli.add_argument("--pages", type=Path, required=True)
    cli.add_argument("--papers", type=Path, default=Path("results/papers"))
    cli.add_argument("--threads", type=int, default=2)
    cli.add_argument("--read-only", action="store_true")
    args = cli.parse_args()
    root = args.output

    def run(mode, stem, width, *opts):
        if args.read_only:
            return
        dest = root / mode / (stem + ".json")
        dest.parent.mkdir(exist_ok=True, parents=True)
        subprocess.run(
            [
                str(args.binary.resolve()),
                "literature",
                "--profile",
                "sasian",
                "--method",
                "sasian",
                "--spread-model",
                mode,
                "--width",
                str(width),
                "--threads",
                str(args.threads),
                "--output",
                str(dest),
                *map(str, opts),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )

    scores, areas = [], []
    for mode in ("legacy", "index", "figure"):
        run(mode, "tolkowsky", 384, "--frames", 7)
        for key in ("19a", "19b"):
            s, a, _ = fm.compare(args.pages, root / mode, key)
            scores.append(dict(model=mode, **s))
            areas.extend(dict(treatment=mode, **row) for row in a)
    write_csv(root / "agreement.csv", scores)
    write_csv(root / "bands.csv", areas)
    # At ~24 source pixels across, a pixel registration would be misleading.
    # Extract disk area fractions instead. Margins exclude white grid lines.
    page = fm.load(args.pages / "Sasian-p11.jpg")
    y, x = np.indices(page.shape[:2])
    printed, _ = fm.classify(page[:820], fm.FIRE)
    rows = []
    for j in range(15):
        for i in range(26):
            crown, pavilion = 24.5 + j, round(38.5 + 0.2 * i, 1)
            name = f"matrix/c{j}-p{i}"
            run("legacy", name, 64, "--crown", crown, "--pavilion", pavilion)
            for fig, layer, x0, y0 in [(27, "reverse", 169.5, 153), (28, "forward", 697, 151)]:
                cx = x0 + (j + 0.5) * 362 / 15
                cy = y0 + (25.5 - i) * 625 / 26
                sl = np.s_[int(cy) - 12 : int(cy) + 13, int(cx) - 12 : int(cx) + 13]
                radius = np.hypot(x[sl] + 0.5 - cx, y[sl] + 0.5 - cy) / 12
                maps = {"print": (printed[sl], radius)}
                for mode, source in (("figure", args.papers), ("legacy", root / "legacy")):
                    grid = fm.categories(source, name + "-paper-0", layer)
                    yy, xx = np.indices(grid.shape)
                    side = grid.shape[0]
                    maps[mode] = (grid, np.hypot(xx + 0.5 - side / 2, yy + 0.5 - side / 2) * 2.08 / side)
                for r in (0.8, 0.9, 0.95):
                    for k in (2, 3):
                        vals = {
                            mode: ((grid >= k) & (grid <= 3))[rr <= r].mean()
                            for mode, (grid, rr) in maps.items()
                        }
                        rows.append(
                            dict(
                                panel=fig,
                                crown=crown,
                                pavilion=pavilion,
                                radius=r,
                                above_mm=4.2 if k == 2 else 6.4,
                                **vals,
                            )
                        )
    write_csv(root / "matrix.csv", rows)
    summary = []
    for fig, r, k in sorted({(row["panel"], row["radius"], row["above_mm"]) for row in rows}):
        group = [row for row in rows if (row["panel"], row["radius"], row["above_mm"]) == (fig, r, k)]
        for mode in ("legacy", "figure"):
            a, b = np.array([(row["print"], row[mode]) for row in group]).T
            summary.append(
                dict(
                    panel=fig,
                    radius=r,
                    above_mm=k,
                    model=mode,
                    n=len(a),
                    paper_mean=a.mean(),
                    model_mean=b.mean(),
                    mae=np.abs(a - b).mean(),
                    pearson=np.corrcoef(a, b)[0, 1],
                )
            )
    write_csv(root / "summary.csv", summary)


if __name__ == "__main__":
    main()
