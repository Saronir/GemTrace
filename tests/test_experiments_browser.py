"""Check the live experiments, offline study, photo handling and lamp preset."""

import argparse
import csv
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import camera


def exercise(page, url, live, sample):
    requests = []
    page.goto(url)
    page.on("request", lambda req: requests.append(req.url))
    assert page.locator("#stone option").count() == 28
    page.select_option("#stone", "RD01")
    assert "RD01" in page.inner_text("#legend")
    page.select_option("#light", "open")
    assert "0.515" in page.inner_text("#zones")
    page.select_option("#light", "flat")
    assert "1.0000" in page.inner_text("#metrics")
    page.select_option("#light", "fit")
    page.click("#upload summary")
    page.set_input_files("#file", sample)
    page.wait_for_function("document.querySelector('#localMessage').textContent.includes('opaque pixels')")
    assert "Local photo" in page.inner_text("#legend")
    page.fill("#r2", "42")
    with page.expect_download() as pending:
        page.click("#save")
    with pending.value.path().open() as stream:
        records = list(csv.DictReader(stream))
    assert len(records) == 9 and records[0]["reference"] == "local"
    page.click("#clear")
    assert "GIA" in page.inner_text("#legend")
    assert not [url for url in requests if url.startswith("http")]
    print("Photo alignment, private measurement, reset and CSV export passed", flush=True)
    if live:
        page.click("details.live summary")
        for key, val in [("nm", "600"), ("table", "56"), ("grid", "1")]:
            page.fill("#i-" + key, val)
        page.click("#trace")
        page.wait_for_function("!document.querySelector('#trace').disabled")
        assert "Trace complete" in page.inner_text("#cameraMessage"), page.inner_text("#cameraMessage")
        assert "600 nm" in page.inner_text("#caption")
        assert "56%" in page.inner_text("#geo")
        page.click("#reset")
        assert "550 nm" in page.inner_text("#caption")
    else:
        assert not page.is_visible("#trace")
    for width in [320, 390, 560, 1320]:
        page.set_viewport_size({"width": width, "height": 900})
        for tab in ["plate", "dome", "prism", "pupil"]:
            page.click("[data-id=" + tab + "]")
            w = page.evaluate("document.documentElement.scrollWidth")
            assert w <= width, (tab, w, width)
            if tab == "dome":
                page.select_option("#tol", label="8 px")
                assert "24 / 68" in page.inner_text("#domeStats")
                page.select_option("#tol", label="4 px")
                assert "8 / 68" in page.inner_text("#domeStats")
            if tab == "prism":
                for name in ("moissanite", "diamond", "moissanite-6h"):
                    page.select_option("#material", name)
    print("All panels passed at four viewport widths", flush=True)


def run(args):
    errors = []
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as tmp:
        b = pw.chromium.launch(executable_path=args.chromium, headless=True)
        index = Path(tmp) / "study.html"
        index.write_text(camera.document())
        sample = Path(tmp) / "test-camera.png"
        camera.trace(args.binary, Path(tmp) / "test.json", camera.stones()["RD01"], grid=1)
        page = b.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        exercise(page, index.as_uri(), False, sample)
        page.close()
        for preset in ["experiments", "tungsten-6h"]:
            p = subprocess.Popen(
                [
                    sys.executable,
                    str(ROOT / "tools" / "viewer.py"),
                    "--port",
                    "0",
                    "--preset",
                    preset,
                    "--binary",
                    str(args.binary),
                    "--no-browser",
                ],
                stdout=subprocess.PIPE,
                text=True,
            )
            try:
                url = p.stdout.readline().strip().split()[-1]
                page = b.new_page()
                page.on("pageerror", lambda error: errors.append(str(error)))
                if preset == "experiments":
                    exercise(page, url, True, sample)
                else:
                    page.goto(url)
                    page.wait_for_function(
                        "document.querySelector('#material').value === 'moissanite-6h'", timeout=6000
                    )
                    for k, v in [
                        ("light", "soft-window"),
                        ("illuminant", "a"),
                        ("exposure", "-3.2"),
                        ("birefringence", "uniaxial"),
                        ("seed", "271"),
                        ("background", "dark"),
                        ("max-depth", "256"),
                    ]:
                        assert page.input_value("#" + k) == v, (k, page.input_value("#" + k))
                    assert page.is_checked("#polarization")
                    print("Tungsten setup passed")
                page.close()
            finally:
                p.terminate()
                p.wait()
        b.close()
        assert not errors, errors


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--binary", type=Path, default=ROOT / "build" / "gemtrace")
    cli.add_argument("--chromium")
    run(cli.parse_args())
