"""Optional live and offline browser checks for the scintillation study."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.research.scintillation import view


def inspect(page, live, shot=None):
    assert page.is_visible("#home") == live
    for tab in ("spatial", "temporal", "flashes", "utility"):
        page.click('[data-tab="' + tab + '"]')
        if tab == "spatial":
            page.select_option("#metric", "fire")
            page.select_option("#repeat", index=1)
            assert page.locator(".chart").count() == 2
        if tab == "temporal":
            page.select_option("#geometry", index=1)
            assert "Stationary" in page.inner_text("#table")
        if tab == "flashes":
            for prop in ("duration_s", "intensity", "area", "frequency"):
                page.select_option("#property", prop)
                assert page.locator(".matrix tbody tr").count() == 3
            page.select_option("#threshold", "3")
            if shot:
                page.screenshot(path=shot, full_page=True)
        if tab == "utility":
            page.select_option("#mode", "motion")
            page.select_option("#mode", "flash")
            assert page.locator(".matrix tbody tr").count() == 2
        assert bool(page.locator("#table a").count()) == live
        assert page.locator("#table tbody tr").count() > 0
        assert page.locator(".plot circle").count() > 0
        assert all(
            token not in page.inner_text("main")
            for token in ("NaN", "undefined", "Infinity")
        )
        for width in (390, 1300):
            page.set_viewport_size({"width": width, "height": 960})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    with page.expect_download() as download:
        page.click("#export")
    assert download.value.suggested_filename == "GemTrace-scintillation-utility.csv"
    assert "Equal score" in download.value.path().read_text()


def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", default="build/gemtrace")
    parser.add_argument("--chromium")
    parser.add_argument("--screenshot")
    args = parser.parse_args()
    errors = []
    with TemporaryDirectory() as directory, sync_playwright() as pw:
        root = Path(directory)
        sample = ROOT / "tools/reference/scintillation.json"
        data = json.loads(sample.read_text())
        (root / "report.html").write_text(view.document(data), encoding="utf8")
        command = [
            sys.executable, "-S", "tools/viewer.py", "--binary", args.binary,
            "--preset", "scintillation", "--scintillation-results", directory,
            "--no-browser", "--port", "0",
        ]
        with subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, text=True) as server:
            try:
                url = server.stdout.readline().split()[-1]
                assert url.endswith("/scintillation")
                browser = pw.chromium.launch(executable_path=args.chromium, timeout=120000)
                page = browser.new_page()
                page.set_default_timeout(60000)
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.goto(url)
                assert "waiting" in page.inner_text("#status")
                (root / "summary.json").write_bytes(sample.read_bytes())
                page.wait_for_selector("#table tbody tr")
                inspect(page, True, args.screenshot)
                link = page.locator('#table a[href*="decision=oec"]').first.get_attribute("href")
                page.goto(urljoin(url, link))
                page.wait_for_function("document.getElementById('lower-half').value==='0.5375'")
                assert page.locator("#tab-scintillation").get_attribute("href") == "/scintillation"
                offline = browser.new_context(offline=True).new_page()
                offline.set_default_timeout(60000)
                offline.on("pageerror", lambda exc: errors.append(str(exc)))
                offline.goto((root / "report.html").as_uri())
                inspect(offline, False)
                browser.close()
                assert not errors, errors
            finally:
                server.terminate()
    print("Scintillation live and offline tabs, CSV, geometry and mobile checks passed.")


if __name__ == "__main__":
    main()
