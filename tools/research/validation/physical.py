"""Predict calibrated rocking movies with a finite shutter and one fitted gain per clip.

No camera file is synthesized in a normal run. The simulated repeats establish
a numerical baseline. Physical inputs require an explicit recording directory.
"""

import math

from ..engine import check, digest
from ..robustness.protocol import flags

RAW = ("camera_frames", "camera_probes")
TABLES = ("comparisons", *RAW)
LIGHTS = ("studio", "stripboxes", "soft-window")
# Gauss–Legendre nodes and weights on a unit-width, centred box shutter.
SHUTTER = (
    (-math.sqrt(3 / 5) / 2, 5 / 18),
    (0.0, 8 / 18),
    (math.sqrt(3 / 5) / 2, 5 / 18),
)


def settings(profile, recordings):
    check(profile != "camera" or recordings, "Camera profile needs --measurements DIR")
    return dict(
        recordings=list(recordings),
        spp={"smoke": 8, "pilot": 32}.get(profile, 64),
        repeats=2,
        overlap=0.90,
        thresholds=[1.5, 2.0, 3.0],
        shutter=SHUTTER,
    )


def inspect(path):
    """Only the data and calibration fingerprints and optical settings enter the export."""
    import numpy as np
    from ..scintillation.flashes import load_measurement
    from zipfile import BadZipFile

    before = digest(path.read_bytes())
    try:
        data, angles, info = load_measurement(path)
    except (BadZipFile, EOFError) as exc:
        raise ValueError("Damaged recording " + path.name) from exc
    check(before == digest(path.read_bytes()), "Changed recording during load")
    check(
        info.get("cut") in ("old-european", "round")
        and info.get("material") == "diamond",
        "Provide cut old-european or round and material diamond",
    )
    check(
        info["light"] in LIGHTS, "Use a measured studio, soft-window or stripboxes rig"
    )
    check(
        12 <= data.shape[1] <= 384 and len(data) >= 3,
        "Use at least 3 frames of side 12..384",
    )
    check(
        5 <= info["field_deg"] <= 60
        and 0 <= info["fwhm_arcmin"] <= 300
        and 0.01 <= info["diameter_mm"] <= 100,
        "Unsupported camera field, blur or diameter",
    )
    w = info["exposure_s"] * info["speed_deg_s"]
    check(
        w <= np.diff(angles).min() + 1e-10
        and angles[0] - w / 2 >= 0.1 - 1e-12
        and angles[-1] + w / 2 <= 30,
        "Exposure must fit the frame interval and the positive tilt range [0.1,30] degrees",
    )
    check(
        0 <= info["yaw_deg"] <= 360 and np.nanmean(data) > 0,
        "Invalid yaw or dark recording",
    )
    check(
        all(type(v) in (int, float) for v in info["geometry"]),
        "Expected numeric geometry",
    )
    table, crown, pavilion, culet, lower, girdle = info["geometry"]
    check(
        0.1 <= table <= 0.88
        and 5 <= crown <= 75
        and 5 <= pavilion <= 80
        and 0 <= culet <= 0.25
        and culet < table
        and 0.25 <= lower <= 0.90
        and 0.001 <= girdle <= 0.2,
        "Cut proportions outside the diamond model",
    )
    check(
        culet < (1 - lower) * math.cos(math.pi / 8),
        "Culet too large for these lower halves",
    )
    sigma = (
        data.shape[1]
        * math.tan(math.radians(info["fwhm_arcmin"] / 120))
        / (math.tan(math.radians(info["field_deg"] / 2)) * math.sqrt(8 * math.log(2)))
    )
    check(sigma <= 64, "Point spread function exceeds the 64-pixel sigma limit")
    params = {
        k: info[k]
        for k in (
            "cut",
            "material",
            "light",
            "geometry",
            "field_deg",
            "fwhm_arcmin",
            "diameter_mm",
            "exposure_s",
            "speed_deg_s",
            "yaw_deg",
        )
    }
    # Arbitrary laboratory identifiers and local paths are never served by the viewer.
    return (
        dict(
            sha256=before,
            calibration_hash=digest(info["calibration"].encode()),
            frames=len(angles),
            side=data.shape[1],
            **params
        ),
        data,
        angles,
    )


def inventory(folder):
    if folder is None:
        return []
    check(folder.is_dir(), "Expected a camera measurement directory")
    entries = sorted(
        (inspect(p)[0] for p in folder.glob("*.npz")), key=lambda r: r["sha256"]
    )
    check(
        entries and len(set(r["sha256"] for r in entries)) == len(entries),
        "Supply at least one unique NPZ. Remove duplicate recordings.",
    )
    return entries


def plan(m):
    s = m["physical"]
    jobs = s["repeats"] * len(SHUTTER)
    return [
        dict(
            stage="Camera matches",
            arcs=jobs * sum(e["frames"] for e in s["recordings"]),
            paths=jobs
            * sum(e["frames"] * 6 * e["side"] ** 2 * s["spp"] for e in s["recordings"]),
        )
    ]


def compare(ref, pred, angles, speed, common_min, thresholds, tag):
    """Compute shape residuals with one gain for the full clip. No per-frame fitting."""
    import numpy as np
    from ..scintillation.flashes import analyze

    check(
        ref.shape == pred.shape and len(angles) == len(ref), "Mismatched camera array"
    )
    mask = np.isfinite(ref) & np.isfinite(pred)
    union = np.isfinite(ref) | np.isfinite(pred)
    check(union.any(axis=(1, 2)).all(), "Empty camera frame")
    overlap = mask.sum(axis=(1, 2)) / union.sum(axis=(1, 2))
    check(
        float(overlap.min()) >= common_min,
        "Silhouette mismatch. Check registration or the measured geometry.",
    )
    ref = np.where(mask, ref, np.nan)
    pred = np.where(mask, pred, np.nan)
    a, b = float(np.nanmean(ref)), float(np.nanmean(pred))
    check(a > 0 and b > 0 and np.isfinite([a, b]).all(), "Invalid clip mean")
    diff = pred / b - ref / a
    rmse = float(np.sqrt(np.nanmean(diff**2)))
    frame_error = np.sqrt(np.nanmean(diff**2, axis=(1, 2)))
    curve = np.nanmean(diff, axis=(1, 2))
    frames = [
        dict(
            **tag,
            angle=float(v),
            overlap=float(overlap[i]),
            ref_relative=float(np.nanmean(ref[i]) / a),
            pred_relative=float(np.nanmean(pred[i]) / b),
            residual=float(curve[i]),
            rmse=float(frame_error[i])
        )
        for i, v in enumerate(angles)
    ]
    rows = []
    for threshold in thresholds:
        x, _ = analyze(ref, angles, threshold, speed)
        y, _ = analyze(pred, angles, threshold, speed)
        row = dict(
            **tag,
            threshold=threshold,
            frames=len(ref),
            scale=a / b,
            overlap=float(overlap.min()),
            rmse=rmse,
            curve_rmse=float(np.sqrt(np.mean(curve**2)))
        )
        for k in ("rate_hz", "area", "intensity", "contrast", "duration_s", "complete"):
            row["ref_" + k] = x[k]
            row["pred_" + k] = y[k]
            row["delta_" + k] = None if x[k] is None or y[k] is None else y[k] - x[k]
        rows.append(row)
    return rows, frames


def simulate(db, recording, angles, repeat, t):
    import numpy as np

    m = db.manifest
    r = recording
    side = r["side"]
    digest_id = r["sha256"]
    tag = "oec-camera" if r["cut"] == "old-european" else "round-camera"
    plate = np.full((len(angles), side, side), np.nan)
    for j in range(0, len(angles), 6):
        jobs = []
        for theta in angles[j : j + 6]:
            for offset, _ in SHUTTER:
                tilt = round(
                    float(theta + offset * r["exposure_s"] * r["speed_deg_s"]), 10
                )
                check(0.1 <= tilt <= 30, "Shutter position outside supported range")
                x = flags(
                    m,
                    tag,
                    r["light"],
                    side,
                    m["physical"]["spp"],
                    "v27-camera",
                    digest_id,
                    repeat,
                    g=r["geometry"],
                    tilt=tilt,
                    yaw=r["yaw_deg"],
                    blur=r["fwhm_arcmin"],
                )
                x.update(diameter=r["diameter_mm"], fov=r["field_deg"])
                jobs.append(x)
        for k, (job, capture) in enumerate(zip(jobs, db.batch(jobs), strict=True)):
            idx = j + k // len(SHUTTER)
            node = k % len(SHUTTER)
            weight = SHUTTER[node][1]
            pane = capture["panes"][2]
            check(
                abs(pane["elevation"] - (90 - job["tilt"])) < 1e-8
                and math.isclose(
                    pane["yaw"], math.remainder(job["yaw"], 360.0), abs_tol=1e-8
                ),
                "Camera pose mismatch",
            )
            arc = capture["arc"]
            ids = arc.panes[2][0]
            y = np.full((side, side), np.nan)
            y.flat[arc.labels[ids, 1]] = np.maximum(0, capture["xyz"][ids, 1])
            if node == 0:
                plate[idx] = weight * y
            else:
                plate[idx] += weight * y
            t["camera_probes"].append(
                dict(
                    record=digest_id,
                    repeat=repeat,
                    frame=idx,
                    tilt=job["tilt"],
                    node=node,
                    weight=weight,
                    key=db.key(job),
                )
            )
    return plate


def run(db, t, publish):
    from . import temporal
    from ..scintillation.flashes import _shutter

    m = db.manifest
    s = m["physical"]

    def append(ref, pred, angles, speed, **tag):
        rows, frames = compare(
            ref, pred, angles, speed, s["overlap"], s["thresholds"], tag
        )
        t["comparisons"].extend(rows)
        t["camera_frames"].extend(frames)
        publish()

    if "temporal" in m:
        # Use independent high-spp films, identically exposed and registered.
        films = {
            (x["name"], x["light"], x["repeat"]): x
            for x in t["films"]
            if x["spp"] == max(m["temporal"]["budgets"])
        }
        for name, light, r in sorted(films):
            if r != 0:
                continue
            db.phase = "Synthetic repeat comparison"
            a, angles, meta = temporal.load_film(db.root, films[name, light, 0])
            b, angles2, _ = temporal.load_film(db.root, films[name, light, 1])
            check(list(angles) == list(angles2), "Repeat angles changed")
            speed = meta["speed_deg_s"]
            exposure = min(min(m["temporal"]["steps"]) / speed, 1 / 256)
            append(
                _shutter(a, angles, exposure * speed),
                _shutter(b, angles, exposure * speed),
                angles,
                speed,
                source="simulation pair",
                name=name,
                light=light,
                repeat=1,
                exposure_s=exposure,
            )
    if not s["recordings"]:
        return
    folder = db.measurements
    paths = {digest(p.read_bytes()): p for p in folder.glob("*.npz")}
    for r in s["recordings"]:
        check(r["sha256"] in paths, "Missing original measurement")
        entry, y, angles = inspect(paths[r["sha256"]])
        check(entry == r, "Recording settings changed")
        for rep in range(s["repeats"]):
            db.phase = "Camera comparison · " + r["sha256"][:12]
            sim = simulate(db, r, angles, rep, t)
            append(
                y,
                sim,
                angles,
                r["speed_deg_s"],
                source="measurement",
                name=r["sha256"],
                light=r["light"],
                repeat=rep,
                exposure_s=r["exposure_s"],
            )


def validate(m, t):
    s = m["physical"]
    counts = {"measurement": s["repeats"] * len(s["recordings"]), "simulation pair": 0}
    frames = sum(r["frames"] * s["repeats"] for r in s["recordings"])
    check(
        len(t["camera_probes"]) == frames * len(SHUTTER), "Incomplete shutter sampling"
    )
    if "temporal" in m:
        v = m["temporal"]
        counts["simulation pair"] = len(v["names"]) * len(v["lights"])
        frames += counts["simulation pair"] * len(v["angles"])
    check(len(t["camera_frames"]) == frames, "Incomplete frame comparison")
    for source, expected in counts.items():
        subset = [r for r in t["comparisons"] if r["source"] == source]
        check(
            all(
                sum(r["threshold"] == v for r in subset) == expected
                for v in s["thresholds"]
            ),
            "Incomplete comparison or wrong provenance",
        )
        check(
            all(
                math.isfinite(r["rmse"]) and r["overlap"] >= s["overlap"]
                for r in subset
            ),
            "Invalid camera residual",
        )
