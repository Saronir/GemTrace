"""Exercise the live monitor, detector controls and offline report."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.research.robustness import view


def inspect(page, url, live, shot=None):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url)
    assert not errors, errors
    assert page.is_visible("#home") == live
    for key in ("detector", "motion", "lower", "fire", "angles"):
        page.click('[data-tab="' + key + '"]')
        if key == "detector":
            page.select_option("#metric", "brightness")
        if key == "motion":
            page.select_option("#coupling", "shared")
        if key == "lower":
            page.select_option("#family", "round")
        if key == "fire":
            page.select_option("#method", "finite_one")
            page.select_option("#ratio", "8")
        if key == "angles":
            page.select_option("#split", "audit")
            if shot:
                page.screenshot(path=shot, full_page=True)
        assert not errors, errors
        assert page.locator("#table tbody tr").count() > 0, key
        assert page.locator("svg.plot circle").count() > 0, key
        assert not any(
            x in page.inner_text("main") for x in ("NaN", "undefined", "Infinity")
        )
        for w in [390, 1300]:
            page.set_viewport_size({"width": w, "height": 940})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (
                key
            )
    if live:
        link = page.locator("#table a").last.get_attribute("href")
        page.goto(url.removesuffix("robustness") + link)
        page.wait_for_function(
            "document.getElementById('table').value.startsWith('0.463660')"
        )
        assert page.input_value("#detector-blur") == "60"
        assert page.input_value("#detector-field") == "30"
        page.fill("#detector-blur", "35")
        page.fill("#detector-field", "15")
        assert page.evaluate("studyRequest().study['detector-fwhm']") == 35
        assert page.evaluate("studyRequest().study.fov") == 15
        assert "Central pixel" in page.inner_text("#detector-scale")
        page.select_option("#study-quality", "comparison")
        assert "Central pixel 11.31" in page.inner_text("#detector-scale")
        assert page.locator("#tab-robustness").get_attribute("href") == "/robustness"
    assert not errors, errors


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--chromium")
    p.add_argument("--binary", default="build/gemtrace")
    p.add_argument("--screenshot")
    a = p.parse_args()
    with TemporaryDirectory() as temp:
        root = Path(temp)
        snap = json.loads((ROOT / "tools/reference/robustness.json").read_text())
        (root / "report.html").write_text(view.document(snap))
        cmd = [
            sys.executable,
            "-S",
            "tools/viewer.py",
            "--binary",
            a.binary,
            "--port",
            "0",
            "--no-browser",
            "--preset",
            "robustness",
            "--robustness-results",
            str(root),
        ]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True) as server:
            try:
                url = server.stdout.readline().split()[-1]
                assert url.endswith("/robustness"), url
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=a.chromium)
                    page = browser.new_page()
                    page.goto(url)
                    assert "waiting" in page.inner_text("#status")
                    (root / "summary.json").write_text(json.dumps(snap))
                    page.wait_for_selector("#table tbody tr", timeout=25000)
                    inspect(page, url, True, a.screenshot)
                    inspect(
                        browser.new_context(offline=True).new_page(),
                        (root / "report.html").as_uri(),
                        False,
                    )
                    browser.close()
            finally:
                server.terminate()
    print(
        "All five live and offline study tabs, small screens, polling and renderer links passed."
    )


if __name__ == "__main__":
    main()
