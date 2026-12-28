"""Exercise convergence in a local browser and with networking disabled."""

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def inspect(page, url, stats, live):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url)
    page.locator("#curve tbody tr").first.wait_for()
    s = stats["spectral"]
    count = len(s["protocol"]["levels"])
    assert page.locator("#curve tbody tr").count() == count
    assert page.locator("#controls tbody tr").count() == count
    assert page.locator("#spread circle").count() == count * 2
    assert page.locator("#live").is_visible() is live
    for case in dict.fromkeys(q["case"] for q in s["curves"]):
        page.select_option("#case", case)
        for metric in ("brightness", "extinction", "motion", "fire"):
            page.select_option("#metric", metric)
            q = next(r for r in s["curves"] if r["case"] == case and r["metric"] == metric)
            assert float(page.locator("#margin").input_value()) == q["margin"]
            assert page.locator("#pools tbody tr").count() == sum(
                r["case"] == case and r["metric"] == metric for r in s["pools"]
            )
            assert "NaN" not in page.locator("main").inner_text()
    page.fill("#margin", "-1")
    assert "Enter a tolerance" in page.locator("#decision").inner_text()
    page.fill("#margin", "1")
    assert "From 8" in page.locator("#decision").inner_text()
    with page.expect_download() as download:
        page.click("#download")
    rows = list(csv.DictReader(download.value.path().read_text().splitlines()))
    assert len(rows) == count and all(r["inside"] == "1" and r["margin"] == "1" for r in rows)
    page.click("#default")
    assert float(page.locator("#margin").input_value()) == 0.0005
    for family in ("round", "oec"):
        page.select_option("#family", family)
        assert (
            page.locator("#picks tbody tr").count() == stats["optimizers"]["protocol"]["budget"][0] * 3
        )
        assert page.locator("#effects tbody tr").count() == 3
        assert page.locator("#method tbody tr").count() == 3
        assert page.locator("#picks tbody tr td").first.text_content().startswith("0-" + family)
    if live:
        page.select_option("#case", "oec-studio")
        page.fill("#seed", "-1")
        page.click("#run")
        page.get_by_text("Seed must be", exact=False).wait_for(timeout=5000)
        page.fill("#seed", str(s["protocol"]["master"]))
        page.click("#run")
        page.locator("#result tbody tr").first.wait_for(timeout=60000)
        assert page.locator("#images canvas").count() == 3
        with page.expect_download() as download:
            page.click("#saveLive")
        out = json.loads(download.value.path().read_text())
        a, b, c = out["arms"]
        assert a["stationary"] == 0 and a["seed"] == b["seed"] and a["seed"] != c["seed"]
        assert (
            a["wavelength_seed"] != b["wavelength_seed"] and b["stationary"] > 0 and c["stationary"] > 0
        )
        assert len(a["center"]) == 576
        page.select_option("#spp", "128")
        assert page.locator("#saveLive").is_hidden()
        assert page.locator("#images canvas").count() == 0
    for width in (390, 768, 1280):
        page.set_viewport_size({"width": width, "height": 860})
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth"), width
    assert not errors, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium")
    parser.add_argument("--offline", type=Path)
    parser.add_argument("--binary", default="build/gemtrace")
    args = parser.parse_args()
    with subprocess.Popen(
        [
            sys.executable,
            "tools/viewer.py",
            "--binary",
            args.binary,
            "--port",
            "0",
            "--no-browser",
            "--preset",
            "convergence",
        ],
        stdout=subprocess.PIPE,
        text=True,
    ) as server:
        try:
            url = server.stdout.readline().split()[-1]
            assert url.endswith("/convergence")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True, executable_path=args.chromium)
                page = browser.new_page()
                data = json.loads(Path("tools/reference/precision.json").read_text())
                inspect(page, url, data, True)
                page.goto(url.removesuffix("convergence"))
                assert page.locator("#tab-convergence").get_attribute("href") == "/convergence"
                if args.offline:
                    ctx = browser.new_context(offline=True)
                    inspect(
                        ctx.new_page(),
                        args.offline.resolve().as_uri(),
                        json.loads(args.offline.with_name("precision.json").read_text()),
                        False,
                    )
                browser.close()
        finally:
            server.terminate()
    print(
        "Convergence curves, reference pools, stationary controls, reruns, downloads, layout and search comparisons passed"
    )


if __name__ == "__main__":
    main()
