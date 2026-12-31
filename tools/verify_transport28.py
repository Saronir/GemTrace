"""Replay selected 0.27.0 outliers through the 0.29.0 CPU command line.

An optional, strict numerical check. Compiler differences near geometric
boundaries can invalidate an individual path replay. Keep these observations
outside independent variance or optimizer experiments.
"""

import argparse
import json
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

NAMES = ("table", "crown", "pavilion", "culet", "lower-half", "girdle")
GUARD = (
    0.4826435225,
    40.0186142221,
    39.0190889881,
    0.0406213651,
    0.5349781077,
    0.0286900234,
)
N2 = (0.4801612494, 40.2167372818, 39.373725662, 0.0398499953, 0.5694522299, 0.03)
P008 = (0.4710314321, 39.6593328139, 39.5466008855, 0.0414110812, 0.5065280776, 0.03)


def match(result, **expected):
    for k, v in expected.items():
        if not math.isclose(result[k], v, rel_tol=1e-10, abs_tol=1e-10):
            raise ValueError(f"Replay mismatch for {k}, got {result[k]}, expected {v}")


def measure(
    binary,
    folder,
    label,
    geometry,
    light,
    tilt,
    spp,
    seed,
    wave,
    policy="standard",
    diagnostic=True,
):
    guard = geometry == GUARD
    flags = dict(zip(NAMES, geometry, strict=True))
    flags.update(
        {
            "material": "diamond",
            "cut": "old-european",
            "diameter": 6.5,
            "backend": "cpu",
            "precision": "double",
            "max-depth": 1024,
            "threads": 1,
            "width": 24 if guard else 40,
            "spp": spp,
            "light": light,
            "box-power": "fixed",
            "observer": 15,
            "observer-opacity": 0.75,
            "probe-grid": 4 if guard else 2,
            "yaw": 10 if guard else 25,
            "frames": 3,
            "tilt": tilt,
            "turn": 0,
            "seed": seed,
            "wavelength-seed": wave,
            "detector-fwhm": 60,
            "signals": "on",
            "output": folder / (label + ".json"),
        }
    )
    if diagnostic:
        flags.update(roulette=policy, influence="on")
    args = [s for key, value in flags.items() for s in ("--" + key, str(value))]
    subprocess.run([binary, "analyze", *args], check=True, stdout=subprocess.DEVNULL)
    data = json.loads(flags["output"].read_bytes())
    arc = data["performance"]
    pane = arc["rocking"]["panes"][2]
    if (
        data["render"]["roulette"] != policy
        or data["render"]["influence"] != diagnostic
    ):
        raise ValueError("Wrong renderer settings")
    match(arc, paths=6 * flags["width"] ** 2 * spp, depth_terminated=0)
    if diagnostic:
        d = pane["influence"]
        match(d, omitted_brightness=pane["brightness"] * (1 - d["share"]))
        print(
            f'{label:14s}   largest share {d["share"]:.5%}   '
            f'extinction {pane["extinction"]:.4%}   omitted {d["omitted_extinction"]:.4%}'
        )
    return pane, arc


def verify(binary, folder):
    base = (GUARD, "stripboxes", 2, 64, 84022674292071, 3083313542640930)
    pane, arc = measure(binary, folder, "standard", *base)
    match(arc, surface_hits=770797)
    match(
        pane,
        brightness=2.988951309761856,
        extinction=242 / 308,
        motion=0.834271023826307,
        fire=0.017453182792082002,
    )
    match(
        pane["influence"],
        x=15,
        y=11,
        sample=49,
        wavelength_nm=470.29705186729086,
        hits=197,
        tir=193,
        inverse_survival=19044.654231727167,
        interior_pixels=308,
        share=0.8992187549265269,
        changed_pixels=25,
        dark_flips=242,
        omitted_brightness=0.30123023446178787,
        omitted_fire=0.011744109495209418,
        omitted_motion=0.11978989763603123,
        omitted_extinction=0,
    )
    _, control = measure(binary, folder, "control", *base, diagnostic=False)
    match(control, surface_hits=arc["surface_hits"], fire=arc["fire"])
    if (folder / "standard-signals.csv").read_bytes() != (
        folder / "control-signals.csv"
    ).read_bytes():
        raise ValueError("Influence altered the original signal stream")
    pane, arc = measure(binary, folder, "keep-tir", *base, policy="keep-tir")
    match(arc, surface_hits=912036)
    match(
        pane,
        brightness=0.300427929575777,
        extinction=0,
        motion=0.11638790793097686,
        fire=0.01091645842135166,
    )
    pane, _ = measure(
        binary,
        folder,
        "N2",
        N2,
        "studio",
        15.296875,
        16,
        3924949137280304,
        3360312271180619,
    )
    match(pane, brightness=5.2791351057418465)
    match(
        pane["influence"],
        x=15,
        y=10,
        sample=10,
        wavelength_nm=515.4735444985405,
        hits=148,
        tir=143,
        omitted_brightness=1.251859325220232,
    )
    pane, _ = measure(
        binary,
        folder,
        "P008",
        P008,
        "stripboxes",
        11.46875,
        64,
        3639389537035360,
        995849421051658,
    )
    match(pane, brightness=0.7465342559566135)
    match(
        pane["influence"],
        x=5,
        y=20,
        sample=27,
        wavelength_nm=553.9654778939478,
        hits=136,
        tir=133,
        omitted_brightness=0.31656355301595285,
    )
    print("PASS   selected CPU replays and unchanged signal export")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=Path("build/gemtrace"))
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        verify(args.binary.resolve(), Path(tmp))
