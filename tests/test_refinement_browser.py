"""Playwright checks for the live and fully offline v0.16 study."""

import argparse
import csv
import json
import math
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def inspect(page, url, live, archive):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url)
    page.locator("#curve tbody tr").first.wait_for()
    assert "0.16.0" in page.inner_text("#tag")
    assert page.locator("#links").is_visible() is live
    assert page.locator("#live").is_visible() is live
    assert page.locator("#curve tbody tr").count() == 5
    assert page.locator("#hero-round").evaluate("a=>a.width") == 192
    page.select_option("#metric", "motion")
    assert page.locator("#mean polyline").count() == 4
    for n in (3, 9, 17, 33):
        page.select_option("#frames", str(n))
        assert page.locator("#trajectory circle").count() == n + 1
        page.locator("#angle").press("End")
        assert "8°" in page.inner_text("#position")
        assert "0° with 8°" in page.inner_text("#angleInfo")
    page.click("#play")
    page.wait_for_function("!document.getElementById('position').textContent.includes('33 / 33')")
    page.click("#play")
    assert page.inner_text("#play") == "Play arc"
    for axis in ["equal", "spatial", "angular", "spectral"]:
        page.click("[data-axis=" + axis + "]")
        assert page.locator("#tolerance").is_hidden() == (axis == "equal")
        if axis == "equal":
            assert "Equal-cost" in page.inner_text("#interpret")
            assert page.locator("#live").is_hidden()
        if axis == "spatial":
            page.select_option("#detector", "common")
            assert page.locator("#live").is_hidden()
            assert "linear XYZ" in page.inner_text("#design")
        for j, k in enumerate(["brightness", "motion", "extinction", "fire"]):
            page.select_option("#light", ["studio", "stripboxes", "soft-window", "studio"][j])
            page.select_option("#family", ["round", "oec"][j % 2])
            page.select_option("#metric", k)
            assert page.locator("#mean svg").count() == page.locator("#delta svg").count() == 1
            assert page.locator("#curve tbody tr").count() * 2 == page.locator("#delta circle").count()
            assert "NaN" not in page.locator("main").inner_text()
        for w in (390, 768, 1280):
            page.set_viewport_size({"width": w, "height": 900})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (w, axis)
    page.select_option("#fixed", "96")
    assert page.locator("#wave").is_hidden()
    page.select_option("#fixed", "24")
    assert page.locator("#waveChart circle").count() == 10
    assert page.locator("#waveTable tbody tr").count() == 5
    assert page.locator("#previewGrid canvas").count() == 5
    assert page.locator("#deepTable tbody tr").count() == 2
    page.select_option("#light", "soft-window")
    assert page.locator("#sensitivity").is_hidden()
    page.select_option("#light", "studio")
    page.fill("#margin", "-1")
    assert page.locator("#download").is_disabled()
    page.fill("#margin", "1")
    assert "8 paths per pixel" in page.inner_text("#interpret")
    with page.expect_download() as down:
        page.click("#download")
    rows = list(csv.DictReader(down.value.path().read_text().splitlines()))
    assert len(rows) == 10 and {x["family"] for x in rows} == {"oec", "round"}
    for x in rows:
        assert x["inside"] == ("" if x["x"] == x["reference"] else "1")
        assert x["margin"] == "1" and float(x["wave_sd"]) >= 0
    page.click("#reset")
    assert page.input_value("#margin") == "0.0005"
    if live:
        page.select_option("#family", "oec")
        page.fill("#seed", "-1")
        page.click("#run")
        assert "integer" in page.inner_text("#status")
        page.fill("#seed", "16012026")
        for mode in ("levels", "wave"):
            page.select_option("#mode", mode)
            page.click("#run")
            page.locator("#save").wait_for(timeout=60000)
            assert page.locator("#liveResults tbody tr").count() == 4
            with page.expect_download() as down:
                page.click("#save")
            a, b = json.loads(down.value.path().read_text())["pair"]
            assert a["seed"] == b["seed"] and a["spp"] == 8
            assert (a["wavelength_seed"] == b["wavelength_seed"]) == (mode == "levels")
            assert b["spp"] == (32 if mode == "levels" else 8)
            if archive:
                for q, name in [(a, "scores"), (b, "wavelength_b" if mode == "wave" else "scores")]:
                    with archive.with_name(name + ".csv").open() as stream:
                        row = next(
                            x
                            for x in csv.DictReader(stream)
                            if x["family"] == "oec"
                            and x["light"] == "studio"
                            and x["side"] == "24"
                            and x["rep"] == "0"
                            and x["views"] == "3"
                            and int(x["spp"]) == q["spp"]
                            and x["detector"] == "native"
                        )
                    for k in ("brightness", "motion", "fire", "extinction"):
                        assert math.isclose(q[k], float(row[k]), abs_tol=3e-11), k
            page.select_option("#start", "32")
            assert page.locator("#save").is_hidden()
    assert not errors, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", default="build/gemtrace")
    parser.add_argument("--offline", type=Path, help="Path to refinement.html beside replayed CSV files")
    parser.add_argument("--chromium")
    args = parser.parse_args()
    with subprocess.Popen(
        [
            sys.executable,
            "-S",
            "tools/viewer.py",
            "--binary",
            args.binary,
            "--port",
            "0",
            "--no-browser",
            "--preset",
            "refinement",
        ],
        stdout=subprocess.PIPE,
        text=True,
    ) as server:
        try:
            url = server.stdout.readline().split()[-1]
            assert url.endswith("/refinement")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True, executable_path=args.chromium)
                page = browser.new_page()
                inspect(page, url, True, args.offline)
                page.goto(url.removesuffix("refinement"))
                assert page.locator("#tab-refinement").get_attribute("href") == "/refinement"
                assert page.locator('#frames option[value="33"]').count() == 1
                page.goto(url.removesuffix("refinement") + "convergence")
                assert page.locator('a[href="/refinement"]').is_visible()
                if args.offline:
                    ctx = browser.new_context(offline=True)
                    inspect(ctx.new_page(), args.offline.resolve().as_uri(), False, None)
                browser.close()
        finally:
            server.terminate()
    print(
        "Refinement charts, controls, raw score comparisons, local reruns, downloads and layout passed"
    )


if __name__ == "__main__":
    main()
