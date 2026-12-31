"""Reproduce the optical measurements shipped with GemTrace.

Inputs are instrument readings and image summaries, separate from the literature
benchmark targets. Only the ten plate calibration stones may inform the lighting.
"""

import argparse
import base64
import csv
import json
import subprocess
from pathlib import Path

import camera
import numpy as np
from reproduce import write_csv
from scipy.optimize import nnls
from scipy.stats import spearmanr

REF = camera.ROOT
AREA = np.arange(1, 18, 2) / 81


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def rings(planes):
    side = len(planes)
    y, x = np.indices((side, side)) + 0.5 - side / 2
    bins = np.floor(np.hypot(x, y) * (20.8 / side))
    return np.array([planes[bins == k].mean(axis=0) for k in range(9)])


def radiometry(args):
    basis = []
    records = []
    keys = list(camera.stones())
    for stone, geometry in camera.stones().items():
        path = args.output / (stone + ".json")
        report = camera.trace(args.binary, path, geometry, threads=args.threads, read_only=args.read_only)
        px = np.array(list(camera.pixels(path))).reshape(96, 96, 6)
        if not np.allclose(
            px[:, :, 1:5].sum(axis=(0, 1)), np.array(report["fractions"]) * report["coverage"], rtol=1e-9
        ):
            raise ValueError("Camera CSV inconsistent with report")
        grid = px[:, :, 1:5]
        basis.append(rings(grid))
        records.append(
            {
                "stone": stone,
                "geometry": geometry,
                "closure": report["residual"],
                # Quantized bytes are for visual previews only.
                "thumbnail": base64.b64encode(np.rint(255 * grid).astype("u1").tobytes()).decode(),
            }
        )
    bases = np.array(basis)
    data = read(REF / "gia-plate.csv")
    train = np.array([k in {r["id"] for r in read(REF / "gia-photos.csv")} for k in keys])
    if train.sum() != 10 or len(keys) != 28:
        raise ValueError("Unexpected calibration set")

    def plate(delta):
        rows = [r for r in data if tuple(int(r[k]) for k in ("dx", "dy", "dr")) == delta]
        if [r["stone"] for r in rows] != keys:
            raise ValueError("Incomplete profiles")
        return np.array([[float(r[f"ring{j}"]) for j in range(9)] for r in rows])

    observed = plate((0, 0, 0))
    # Fit four nonnegative zone radiances once. Equally weight each annulus
    # regardless of pixel count. The brightness statistic below is area weighted.
    weights = nnls(bases[train].reshape(-1, 4), observed[train].flatten())[0]
    prediction = bases @ weights
    baseline = np.broadcast_to(observed[train].mean(axis=0), observed.shape)
    open_dome = bases @ np.array([0.0, 1.0, 1.0, 0.0])
    open_scale = float(np.sum(open_dome[train] * observed[train]) / np.sum(open_dome[train] ** 2))
    fixed = open_dome * open_scale

    def scores(target, model):
        p = model @ AREA
        y = target @ AREA
        return {
            "ring_mae": float(abs(model - target).mean()),
            "rmse": float(np.sqrt(((model - target) ** 2).mean())),
            "disk_mae": float(abs(p - y).mean()),
            "bias": float((p - y).mean()),
            "spearman": float(spearmanr(p, y).statistic) if np.ptp(p) > 1e-12 else None,
        }

    # Treatment comparisons are computed across stones, never as independent pixels.
    summary = []
    for split, mask in [("calibration", train), ("test", ~train)]:
        for kind, model in [("pooled", baseline), ("open", fixed), ("zones", prediction)]:
            summary.append(
                dict(split=split, model=kind, count=int(mask.sum()), **scores(observed[mask], model[mask]))
            )
    sensitivity = []
    for delta in [(0, 0, 0), (-2, 0, 0), (2, 0, 0), (0, -2, 0), (0, 2, 0), (0, 0, -2), (0, 0, 2)]:
        sensitivity.append(
            dict(dx=delta[0], dy=delta[1], dr=delta[2], **scores(plate(delta)[~train], prediction[~train]))
        )
    # Fixed-model resampling. This interval ignores calibration and digitization uncertainty.
    rng = np.random.default_rng(271)
    errors = np.abs(prediction - observed).mean(axis=1)
    improvement = (np.abs(baseline - observed).mean(axis=1) - errors)[~train]
    boot = rng.choice(improvement, size=(10000, len(improvement))).mean(axis=1)
    interval = np.quantile(boot, [0.025, 0.975])
    summary_csv = []
    for i, r in enumerate(records):
        r.update(
            split="calibration" if train[i] else "test",
            photo=observed[i].tolist(),
            basis=np.round(bases[i], 9).tolist(),
            model=prediction[i].tolist(),
            open=fixed[i].tolist(),
        )
        for j in range(9):
            summary_csv.append(
                dict(
                    stone=keys[i],
                    split=r["split"],
                    ring=j,
                    photo=observed[i, j],
                    model=prediction[i, j],
                    baseline=baseline[i, j],
                    open=fixed[i, j],
                    **dict(zip(camera.BANDS, bases[i, j])),
                )
            )
    write_csv(args.output / "annuli.csv", summary_csv)
    write_csv(args.output / "plate.csv", summary)
    write_csv(args.output / "sensitivity.csv", sensitivity)
    return {
        "plate": records,
        "lighting": weights.tolist(),
        "openScale": open_scale,
        "scores": summary,
        "pooled": baseline[0].tolist(),
        "improvement": float(improvement.mean()),
        "interval": interval.tolist(),
        "sensitivity": sensitivity,
    }


def dispersion(args):
    # Read the actual CPU material values, at the reported wavelengths (not interpolated).
    rows = read(REF / "prism.csv")
    result = []
    for material in ("diamond", "moissanite", "moissanite-6h"):
        diamond = material == "diamond"
        data = [r for r in rows if (r["source"] == "diamond") == diamond]
        nm = sorted({float(r["nm"]) for r in data})
        path = args.output / (material + ".csv")
        if not args.read_only:
            subprocess.run(
                [
                    args.binary,
                    "spectrum",
                    "--material",
                    material,
                    "--birefringence",
                    "off" if diamond else "uniaxial",
                    "--wavelengths",
                    ",".join(map(str, nm)),
                    "--output",
                    path,
                ],
                check=True,
                stdout=subprocess.DEVNULL,
            )
        lines = {float(r["wavelength_nm"]): r for r in read(path)}
        if sorted(lines) != nm:
            raise ValueError("Unexpected spectral lines")
        for row in data:
            w = float(row["nm"])
            values = lines[w]
            source = row["source"]
            x = [float(row["ordinary"])]
            y = [float(values["n" if diamond else "n_o"])]
            if not diamond:
                x.append(float(row["extraordinary"]))
                y.append(float(values["n_e"]))
                x.append(x[1] - x[0])
                y.append(y[1] - y[0])
            split = (
                "compilation"
                if diamond
                else "fit"
                if source == "Powell"
                else "extrapolation"
                if w > 650.9
                else "comparison"
            )
            for channel, a, b in zip(("ordinary", "extraordinary", "difference"), x, y):
                result.append(
                    {
                        "material": material,
                        "source": source,
                        "nm": w,
                        "split": split,
                        "channel": channel,
                        "measured": a,
                        "model": b,
                        "error": b - a,
                    }
                )
    metrics = []
    for kind in ("compilation", "fit", "comparison", "extrapolation"):
        for mat in ("diamond", "moissanite", "moissanite-6h"):
            for chan in ("ordinary", "extraordinary", "difference", "principal"):
                err = [
                    r["error"]
                    for r in result
                    if r["material"] == mat
                    and r["split"] == kind
                    and (r["channel"] == chan or (chan == "principal" and r["channel"] != "difference"))
                ]
                if err:
                    metrics.append(
                        {
                            "split": kind,
                            "material": mat,
                            "channel": chan,
                            "n": len(err),
                            "mae": float(np.mean(np.abs(err))),
                            "bias": float(np.mean(err)),
                            "max_abs": float(np.max(np.abs(err))),
                        }
                    )
    write_csv(args.output / "dispersion.csv", result)
    write_csv(args.output / "index-errors.csv", metrics)
    return {"indices": result, "indexErrors": metrics}


def camera_controls(args, result):
    checks = []
    # Bracket the chosen wavelength and repeat at higher spatial resolution.
    for stone in ("RD01", "RD22", "RD27"):
        item = next(r for r in result["plate"] if r["stone"] == stone)
        for nm, grid in ((450, 3), (650, 3), (550, 5)):
            path = args.output / f"{stone}-{nm}-{grid}.json"
            cam = camera.trace(
                args.binary,
                path,
                item["geometry"],
                threads=args.threads,
                nm=nm,
                grid=grid,
                read_only=args.read_only,
            )
            grid_data = np.array(list(camera.pixels(path))).reshape(96, 96, 6)
            value = rings(grid_data[:, :, 1:5]) @ result["lighting"]
            checks.append(
                {
                    "stone": stone,
                    "nm": nm,
                    "grid": grid,
                    "residual": cam["residual"],
                    "disk_change": float((value - item["model"]) @ AREA),
                    "ring_change": float(np.mean(abs(value - item["model"]))),
                }
            )
    write_csv(args.output / "controls.csv", checks)


def flare_study(args):
    from flare_test import compare
    from reproduce import check

    # RD01 is a plausible identification from its mass. No ID in the caption.
    path = args.output / "dome.json"
    if not args.read_only:
        cmd = [
            args.binary,
            "literature",
            "--method",
            "dclr",
            "--profile",
            "gia",
            "--diameter",
            "5.4868",
            "--threads",
            str(args.threads),
            "--images",
            "off",
            "--spots",
            "on",
            "--output",
            path,
        ]
        for k, v in camera.stones()["RD01"].items():
            cmd.extend(("--" + k.replace("_", "-"), str(v)))
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    meta = json.loads(path.read_text())
    check(meta)
    if not all(
        np.isclose(meta["geometry"][k], v)
        for k, v in {**camera.stones()["RD01"], "diameter": 5.4868}.items()
    ):
        raise ValueError("Wrong dome geometry")
    return compare(args.output / "dome-spots.csv", args.output)


def apertures(args):
    from compare_photos import saturation
    from PIL import Image

    path = args.output / "pupil.json"
    if not args.read_only:
        subprocess.run(
            [
                args.binary,
                "literature",
                "--profile",
                "sasian",
                "--method",
                "sasian",
                "--width",
                "96",
                "--threads",
                str(args.threads),
                "--lens-mm",
                "50",
                "--pupil-samples",
                "64",
                "--output",
                path,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
    meta = json.loads(path.read_text())
    series = meta["literature"]["aperture"]
    if (
        meta["version"] != "0.30.0"
        or meta["profile"] != "sasian"
        or series["samples"] != 64
        or series["lens_mm"] != 50
        or series["width"] != 96
    ):
        raise ValueError("Unexpected aperture inputs")
    files = [args.output / f"pupil-f{k}.png" for k in (10, 20, 30, 40)]
    models = np.array(
        [saturation(np.asarray(Image.open(f), float), 47.5, 47.5, 96 / 2.08 * 0.9) for f in files]
    )
    measured = np.array([float(r["saturation"]) for r in read(REF / "sasian-aperture.csv")])
    # Compare transfer of a single colour gain and a straight-line baseline.
    gain = (models[::3] @ measured[::3]) / (models[::3] @ models[::3])
    line = np.linspace(measured[0], measured[3], 4)
    rows = [
        {
            "stop": (i + 1) * 10,
            "split": "anchors" if i in (0, 3) else "test",
            "photo": measured[i],
            "raw": models[i],
            "gain": float(gain),
            "calibrated": gain * models[i],
            "line": line[i],
        }
        for i in range(4)
    ]
    write_csv(args.output / "apertures.csv", rows)
    return {"apertures": rows, "pupilImages": [base64.b64encode(f.read_bytes()).decode() for f in files]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=Path("build/gemtrace"))
    parser.add_argument("--output", type=Path, default=Path("results/experiment"))
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--read-only", action="store_true", help="Replay from existing numeric outputs")
    parser.add_argument("--html", type=Path, help="Build an offline laboratory")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    args.binary = args.binary.resolve()
    data = dict(
        version="0.30.0", **radiometry(args), **dispersion(args), **flare_study(args), **apertures(args)
    )
    camera_controls(args, data)
    for row in data["scores"][-3:]:
        print(row)
    print("Light levels", data["lighting"], "paired MAE gain interval", data["interval"])
    print("Dome F1", data["dome"]["scores"][2]["f1"])
    doc = json.dumps(data, separators=(",", ":"), allow_nan=False, indent=1)
    (args.output / "bench.json").write_text(doc + "\n")
    if args.html:
        args.html.write_text(camera.document(doc), encoding="utf-8")


if __name__ == "__main__":
    main()
