#!/usr/bin/env python3
"""Plot actual renderer material data, rather than duplicating its formulas.

Requires the optional matplotlib package; the renderer itself does not need it.
    python3 tools/plot_materials.py --output renders/materials.png
    python3 tools/plot_materials.py --thickness-mm 10 --csv-output renders/materials.csv

Each preset is exported by `gemtrace spectrum` into a temporary directory. The
plot compares refractive index and bulk transmission exp(-alpha * thickness).
Transmission excludes surface reflection and internal ray-path geometry.
"""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


PRESETS = (
    "diamond", "yellow-diamond", "blue-diamond", "sapphire", "ruby",
    "pink-spinel", "grey-spinel", "clear-spinel", "fused-silica",
)
INDEX_GROUPS = (
    ("Diamond", ("diamond", "yellow-diamond", "blue-diamond"), "#58687a", "-"),
    ("Sapphire / ruby (ordinary index)", ("sapphire", "ruby"), "#3157a6", "-"),
    ("Spinel (approximate Cauchy)", ("pink-spinel", "grey-spinel", "clear-spinel"), "#99528c", "--"),
    ("Fused silica", ("fused-silica",), "#42857d", "-"),
)
ABSORPTION_STYLES = {
    "yellow-diamond": ("Yellow diamond", "#c49b22", "-"),
    "blue-diamond": ("Blue diamond", "#4e8cbd", "-"),
    "sapphire": ("Sapphire", "#2d4093", "--"),
    "ruby": ("Ruby", "#b64052", "-"),
    "pink-spinel": ("Pink spinel", "#a46c99", "-"),
    "grey-spinel": ("Grey spinel", "#67717b", "--"),
}


def resolve_binary(value: str) -> str:
    candidate = Path(value).expanduser()
    if candidate.is_file():
        return str(candidate.resolve())
    located = shutil.which(value)
    if located:
        return located
    raise ValueError(f"Renderer not found: {value}. Build GemTrace first or pass --binary.")


def export_material(binary: str, material: str, directory: Path) -> list[dict[str, float]]:
    target = directory / f"{material}.csv"
    completed = subprocess.run(
        [binary, "spectrum", "--material", material, "--output", str(target)],
        text=True, capture_output=True, check=False,
    )
    if completed.returncode:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise RuntimeError(f"Cannot export {material}: {detail}")
    with target.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != ["wavelength_nm", "n", "absorption_per_mm"]:
            raise RuntimeError(f"Unexpected spectrum CSV header for {material}")
        rows = [{key: float(value) for key, value in row.items()} for row in reader]
    if not rows or any(not math.isfinite(value) for row in rows for value in row.values()):
        raise RuntimeError(f"Empty or nonfinite spectrum for {material}")
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--binary", default="build/gemtrace", help="Renderer executable (default: build/gemtrace)")
    parser.add_argument("--output", type=Path, default=Path("renders/materials.png"), help="PNG chart output")
    parser.add_argument("--thickness-mm", type=float, default=5.0, help="Bulk path length for transmission (default: 5 mm)")
    parser.add_argument("--dpi", type=int, default=180, help="Raster resolution (default: 180 dpi)")
    parser.add_argument("--csv-output", type=Path, help="Optionally save the plotted data to one combined CSV")
    parser.add_argument("--materials", nargs="+", choices=PRESETS, default=list(PRESETS), help="Presets to compare (default: all)")
    args = parser.parse_args()
    if not math.isfinite(args.thickness_mm) or args.thickness_mm < 0:
        parser.error("--thickness-mm must be finite and nonnegative")
    if not 50 <= args.dpi <= 1200:
        parser.error("--dpi must be between 50 and 1200")
    if args.output.suffix.lower() != ".png":
        parser.error("--output must end in .png")
    try:
        binary = resolve_binary(args.binary)
    except ValueError as error:
        parser.error(str(error))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("This optional plotting tool requires matplotlib: python3 -m pip install matplotlib", file=sys.stderr)
        return 1

    selected = list(dict.fromkeys(args.materials))
    try:
        with tempfile.TemporaryDirectory(prefix="gemtrace-spectra-") as temporary:
            data = {name: export_material(binary, name, Path(temporary)) for name in selected}
        for rows in data.values():
            for row in rows:
                row["transmission"] = math.exp(-row["absorption_per_mm"] * args.thickness_mm)

        plt.rcParams.update({
            "font.family": "DejaVu Sans", "font.size": 9,
            "axes.labelsize": 10, "axes.titlesize": 11, "axes.titleweight": "semibold",
            "axes.edgecolor": "#b7b6b0", "axes.labelcolor": "#28333b",
            "text.color": "#28333b", "xtick.color": "#53616b", "ytick.color": "#53616b",
            "grid.color": "#dadbd7", "grid.linewidth": 0.6,
            "figure.facecolor": "white", "axes.facecolor": "#fcfcfa",
        })
        figure, (index_axis, transmission_axis) = plt.subplots(1, 2, figsize=(11.8, 5.4))
        figure.subplots_adjust(left=0.075, right=0.98, bottom=0.18, top=0.79, wspace=0.23)
        figure.suptitle("GemTrace · material models", x=0.075, y=0.955, ha="left", fontsize=17, fontweight="semibold")
        figure.text(0.075, 0.894, "Spectra exported from the C++ renderer · preset absorption scale = 1", fontsize=10, color="#607078")

        for label, members, colour, linestyle in INDEX_GROUPS:
            representative = next((member for member in members if member in data), None)
            if representative is None:
                continue
            rows = data[representative]
            index_axis.plot([row["wavelength_nm"] for row in rows], [row["n"] for row in rows],
                            label=label, color=colour, linestyle=linestyle, linewidth=2.0)
        for name in selected:
            if name not in ABSORPTION_STYLES:
                continue
            label, colour, linestyle = ABSORPTION_STYLES[name]
            rows = data[name]
            transmission_axis.plot([row["wavelength_nm"] for row in rows], [row["transmission"] for row in rows],
                                   label=label, color=colour, linestyle=linestyle, linewidth=1.8)
        clear_names = [name for name in ("diamond", "clear-spinel", "fused-silica") if name in data]
        if clear_names:
            rows = data[clear_names[0]]
            transmission_axis.plot([row["wavelength_nm"] for row in rows], [row["transmission"] for row in rows],
                                   label="Clear presets", color="#86968d", linestyle=":", linewidth=1.8)

        index_axis.set_title("Refractive index")
        index_axis.set_ylabel("n(λ)")
        transmission_axis.set_title(f"Bulk transmission · {args.thickness_mm:g} mm path")
        transmission_axis.set_ylabel("exp[−α(λ) d]")
        transmission_axis.set_ylim(-0.025, 1.075)
        for axis in (index_axis, transmission_axis):
            axis.set_xlabel("Wavelength (nm)")
            axis.set_xlim(380, 780)
            axis.set_xticks([380, 460, 540, 620, 700, 780])
            axis.grid(True, alpha=0.8)
            axis.spines["top"].set_visible(False)
            axis.spines["right"].set_visible(False)
            axis.legend(loc="best", framealpha=0.94, facecolor="white", edgecolor="#e4e5df", fontsize=8)
        figure.text(0.075, 0.072, "Absorption colours are illustrative. Transmission excludes interface reflection and facet-path geometry.", fontsize=8.5, color="#607078")
        figure.text(0.075, 0.038, "Spinel index is approximate; sapphire/ruby use one ordinary index as an isotropic model. See docs/physics.md.", fontsize=8.5, color="#607078")
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(output, dpi=args.dpi, facecolor="white")
        plt.close(figure)
        print(f"Saved {output}")

        if args.csv_output:
            csv_output = args.csv_output.expanduser().resolve()
            csv_output.parent.mkdir(parents=True, exist_ok=True)
            with csv_output.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["material", "wavelength_nm", "n", "absorption_per_mm", "path_mm", "bulk_transmission"])
                for name, rows in data.items():
                    for row in rows:
                        writer.writerow([name, row["wavelength_nm"], row["n"], row["absorption_per_mm"], args.thickness_mm, row["transmission"]])
            print(f"Saved {csv_output}")
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Material plot failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
