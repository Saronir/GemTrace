"""Flash tracks on linear luminance films and matched experimental comparisons."""

import json
import math
from itertools import product
from statistics import mean

import numpy as np

from ..engine import check

MIN_CONTRAST = 0.20


def _sequence(luma, angles):
    y, a = np.asarray(luma), np.asarray(angles)
    check(y.dtype.kind in "fiu" and a.dtype.kind in "fiu", "Expected numeric arrays")
    y, a = y.astype(float, copy=False), a.astype(float, copy=False)
    check(
        y.ndim == 3
        and y.shape[1] == y.shape[2]
        and y.shape[1] > 0
        and a.ndim == 1
        and len(a) == len(y)
        and len(a) >= 2,
        "Expected one square luminance film per angle and at least two angles",
    )
    check(
        np.isfinite(a).all() and np.all(np.diff(a) > 0), "Angles must strictly increase"
    )
    check(
        not np.isinf(y).any()
        and not (y < 0).any()
        and np.isfinite(y).any(axis=(1, 2)).all(),
        "Use nonnegative linear luminance with NaN outside the gem in every frame",
    )
    return y, a


def _components(active):
    """Flood-fill sparse 26-connected (frame, row, column) tracks in time order."""
    padded = np.pad(active, 1)
    width = padded.shape[1]
    offsets = [
        (t * width + r) * width + c
        for t, r, c in product((-1, 0, 1), repeat=3)
        if t or r or c
    ]
    pending = padded.ravel()
    for seed in np.flatnonzero(pending):
        if not pending[seed]:
            continue
        component = [int(seed)]
        pending[seed] = False
        for p in component:
            for delta in offsets:
                neighbor = p + delta
                if pending[neighbor]:
                    pending[neighbor] = False
                    component.append(neighbor)
        yield tuple(x - 1 for x in np.unravel_index(component, padded.shape))


def _calibrate(y, edges, visible):
    baseline = float(np.average(np.nanmean(y, axis=(1, 2)), weights=np.diff(edges)))
    check(math.isfinite(baseline), "Nonfinite visible mean")
    # Each pixel has its own lower-quantile baseline on frames where it is
    # visible. The lower order statistic avoids interpolation across a flash.
    rank = np.maximum(0, (visible.sum(axis=0) - 1) // 5)
    low = np.take_along_axis(np.sort(y, axis=0), rank[None], axis=0)[0]
    return baseline, low


def calibrate(luma, angles):
    """Compute detection thresholds once for a registered movie and its subsets."""
    y, a = _sequence(luma, angles)
    edges = np.r_[a[0], (a[:-1] + a[1:]) * 0.5, a[-1]]
    return _calibrate(y, edges, np.isfinite(y))


def analyze(luma, angles, threshold=2.0, speed=8.0, *, calibration=None):
    """Return event statistics and observed flash tracks in degrees and seconds.

    The mask is NaN outside the visible stone. Threshold is a multiplier of the
    angular mean luminance. Constant-speed rotation is assumed for time units.
    Pass calibrate(full_movie, full_angles) to lock the detection baseline
    during decimation. Reported luminance always uses the observed frames.
    """
    y, a = _sequence(luma, angles)
    check(math.isfinite(threshold) and threshold >= 1, "Threshold must be at least one")
    check(math.isfinite(speed) and speed > 0, "Speed must be positive in degrees/s")
    edges = np.r_[a[0], (a[:-1] + a[1:]) * 0.5, a[-1]]
    visible = np.isfinite(y)
    counts = visible.sum(axis=(1, 2))
    if calibration is None:
        baseline, low = _calibrate(y, edges, visible)
        observed_mean = baseline
    else:
        baseline, low = calibration
        low = np.asarray(low, dtype=float)
        check(
            math.isfinite(baseline)
            and baseline >= 0
            and low.shape == y.shape[1:]
            and not np.isinf(low).any()
            and not (low < 0).any()
            and np.isfinite(low[visible.any(axis=0)]).all(),
            "Invalid fixed flash calibration",
        )
        observed_mean = float(
            np.average(np.nanmean(y, axis=(1, 2)), weights=np.diff(edges))
        )
        check(math.isfinite(observed_mean), "Nonfinite visible mean")
    contrast = np.divide(y - low, y + low, out=np.zeros_like(y), where=y + low > 0)
    active = (y > threshold * baseline) & (contrast >= MIN_CONTRAST)
    events = []
    isolated = 0
    for frame, row, col in _components(active):
        if len(frame) < 2:
            isolated += 1
            continue
        lo, hi = int(frame.min()), int(frame.max())
        opening, closing = frame == lo, frame == hi
        left = lo == 0 or not visible[lo - 1, row[opening], col[opening]].all()
        right = (
            hi + 1 == len(a) or not visible[hi + 1, row[closing], col[closing]].all()
        )
        # Missing support or the end of a scan bounds the observed duration.
        start = float(a[lo] if left else edges[lo])
        end = float(a[hi] if right else edges[hi + 1])
        sizes = np.bincount(frame - lo)
        means = np.bincount(frame - lo, weights=y[frame, row, col]) / sizes
        peak = int(np.argmax(means)) + lo
        events.append(
            dict(
                id=len(events) + 1,
                start=start,
                end=end,
                peak=float(a[peak]),
                area=float(np.max(sizes / counts[lo : hi + 1])),
                intensity=float(means[peak - lo] / baseline),
                contrast=float(contrast[frame, row, col][frame == peak].mean()),
                duration=end - start,
                duration_s=(end - start) / speed,
                left_censored=left,
                right_censored=right,
            )
        )
    complete = [r for r in events if not r["left_censored"] and not r["right_censored"]]
    onsets = sum(not r["left_censored"] for r in events)
    frequency = onsets / float(a[-1] - a[0])
    metrics = dict(
        events=len(events),
        complete=len(complete),
        onsets=onsets,
        left_censored=sum(r["left_censored"] for r in events),
        right_censored=sum(r["right_censored"] for r in events),
        isolated=isolated,
        frequency=frequency,
        rate_hz=frequency * speed,
        area=mean(r["area"] for r in events) if events else None,
        intensity=mean(r["intensity"] for r in events) if events else None,
        contrast=mean(r["contrast"] for r in events) if events else None,
        duration=mean(r["duration"] for r in complete) if complete else None,
        duration_s=mean(r["duration_s"] for r in complete) if complete else None,
        threshold=threshold,
        speed=speed,
        mean_luminance=observed_mean,
    )
    return metrics, events


def _metadata(metadata, physical):
    check(isinstance(metadata, dict), "Expected a metadata object")
    source = "measurement" if physical else "simulation"
    check(metadata.get("source") == source, f"Expected source={source}")
    check(
        isinstance(metadata.get("light"), str) and metadata["light"].strip(),
        "Missing light",
    )
    if physical:
        check(
            isinstance(metadata.get("calibration"), str)
            and metadata["calibration"].strip(),
            "Provide a calibration identifier for the measured linear luminance",
        )
    for k in (
        "field_deg",
        "yaw_deg",
        "diameter_mm",
        "speed_deg_s",
        "exposure_s",
        "fwhm_arcmin",
    ):
        x = metadata.get(k)
        check(type(x) in (int, float) and math.isfinite(x), "Invalid " + k)
    g = np.asarray(metadata.get("geometry"))
    check(
        g.shape == (6,) and g.dtype.kind in "fiu" and np.isfinite(g).all(),
        "Expected six nominal geometry coordinates",
    )
    check(
        0 < metadata["field_deg"] < 180
        and metadata["speed_deg_s"] > 0
        and metadata["diameter_mm"] > 0
        and metadata["fwhm_arcmin"] >= 0,
        "Invalid detector or rotation metadata",
    )
    check(
        metadata["exposure_s"] > 0 if physical else metadata["exposure_s"] == 0,
        "Use positive measured exposure and instantaneous simulation frames",
    )


def load_measurement(path):
    """Load a no-pickle NPZ carrying a calibration declaration and acquisition settings."""
    archive = np.load(path, allow_pickle=False)
    check(
        isinstance(archive, np.lib.npyio.NpzFile), "Expected an NPZ measurement archive"
    )
    with archive as z:
        check(
            {"luma", "angles", "metadata"} <= set(z.files), "Missing measurement arrays"
        )
        info = z["metadata"]
        check(
            info.ndim == 0 and info.dtype.kind in "US", "Expected scalar JSON metadata"
        )
        metadata = json.loads(info.item())
        _metadata(metadata, True)
        y, a = _sequence(z["luma"], z["angles"])
    return y, a, metadata


def _shutter(y, angles, width):
    """Centered box exposure of a piecewise-linear, edge-extended angular film."""
    step = np.diff(angles)
    check(
        0 < width <= float(step.min()) + 1e-12,
        "Exposure must fit between successive angle centers",
    )
    # Integrating the two half-exposure triangles gives a neighbour weight
    # width/(8*step). NaNs propagate across an incompletely sampled exposure.
    delta = np.diff(y, axis=0) * (width / (8 * step[:, None, None]))
    out = y.copy()
    out[:-1] += delta
    out[1:] -= delta
    return out


def compare_measurement(path, simulated, angles, metadata, threshold=2.0, speed=8.0):
    """Compare the same sampled angular path and aperture. Differences are sim − measured."""
    data, a, measured = load_measurement(path)
    sim, b = _sequence(simulated, angles)
    _metadata(metadata, False)
    check(
        data.shape == sim.shape and np.allclose(a, b, rtol=0, atol=1e-8),
        "Measurement must match simulated frame size and angular grid",
    )
    check(measured["light"] == metadata["light"], "Unmatched light")
    for key in (
        "geometry",
        "field_deg",
        "yaw_deg",
        "diameter_mm",
        "speed_deg_s",
        "fwhm_arcmin",
    ):
        check(
            np.allclose(measured[key], metadata[key], rtol=1e-7, atol=1e-7),
            "Unmatched " + key,
        )
    check(math.isclose(speed, measured["speed_deg_s"], rel_tol=1e-7), "Unmatched speed")
    filtered = _shutter(sim, b, speed * measured["exposure_s"])
    intersection = np.isfinite(data) & np.isfinite(filtered)
    union = np.isfinite(data) | np.isfinite(filtered)
    overlap = intersection.sum(axis=(1, 2)) / union.sum(axis=(1, 2))
    check(overlap.min() > 0, "No common visible pixels in a frame")
    real, real_events = analyze(
        np.where(intersection, data, np.nan), a, threshold, speed
    )
    predicted, sim_events = analyze(
        np.where(intersection, filtered, np.nan), a, threshold, speed
    )
    # Absolute units differ between the renderer and a calibrated instrument.
    differences = {
        k: (
            predicted[k] - real[k]
            if predicted[k] is not None and real[k] is not None
            else None
        )
        for k in (
            "events",
            "frequency",
            "rate_hz",
            "area",
            "intensity",
            "contrast",
            "duration",
            "duration_s",
        )
    }
    return dict(
        measured=real,
        simulated=predicted,
        differences=differences,
        measured_events=real_events,
        simulated_events=sim_events,
        metadata=measured,
        min_overlap=float(overlap.min()),
    )
