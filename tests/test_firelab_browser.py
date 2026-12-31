"""Browser checks for interactive studies and disconnected reports."""

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path


def inspect(page, url, live, screenshot=None):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    page.set_default_timeout(60000)
    assert not errors, errors
    assert page.locator("#tabs button").count() == 9
    assert page.is_visible("#live") == live
    for family in ["round", "oec"]:
        page.select_option("#family", family)
        for tab in [
            "illumination",
            "allocation",
            "variance",
            "depth",
            "forecast",
            "native",
            "lower",
            "contrasts",
            "restarts",
        ]:
            page.click('[data-tab="' + tab + '"]')
            if tab == "illumination":
                page.select_option("#spp", "32")
            if tab == "variance":
                page.select_option("#metric", "rmse")
            assert page.locator("#numbers tbody tr").count() > 0, (tab, errors)
            assert (
                page.locator(".bar").count()
                == page.locator("#numbers tbody tr").count()
            )
            assert all(
                v not in page.locator("main").inner_text()
                for v in ("NaN", "undefined", "Infinity")
            )
            for width in [390, 1280]:
                page.set_viewport_size({"width": width, "height": 900})
                assert page.evaluate(
                    "document.documentElement.scrollWidth<=innerWidth"
                ), (tab, width)
    if not live:
        page.select_option("#dataset", "1")
        page.select_option("#family", "round")
        assert page.locator("#numbers tbody tr").count() == 11
        page.click('[data-tab="contrasts"]')
        assert page.locator("#numbers tbody tr").count() == 12
        page.select_option("#dataset", "2")
        assert page.input_value("#family") == "oec"
        assert page.locator("#numbers tbody tr").count() == 8
        page.click('[data-tab="native"]')
        assert "262,144" in page.inner_text("#numbers")
        page.select_option("#dataset", "0")
        assert page.locator("#tabs button:visible").count() == 9
    if live:
        assert "geometry=" in page.locator("#numbers a").first.get_attribute("href")
        page.click('[data-tab="allocation"]')
        page.click("#live summary")
        page.select_option("#sppLive", "32")
        page.fill("#box-width", "0.5")
        page.select_option("#pixel", "sobol")
        page.select_option("#wave", "jittered")
        page.select_option("#packet", "4")
        page.fill("#lower", "0.45")
        assert "0.45" in page.locator("#open").get_attribute("href")
        page.click("#trace")
        page.wait_for_function("!document.querySelector('#trace').disabled")
        assert page.locator("#compare img").count() == 2, page.inner_text("#notice")
        page.wait_for_function(
            "[...document.querySelectorAll('#compare img')].every(e=>e.naturalWidth===48)"
        )
        assert "8 positions" in page.inner_text("#compare")
        if screenshot:
            page.screenshot(path=screenshot, full_page=True)
        page.click("#reset")
        assert page.input_value("#lower") == "0.6"
        page.goto(url.removesuffix("fire-lab"))
        assert page.locator("#tab-fire-lab").get_attribute("href") == "/fire-lab"
    assert not errors, errors


def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", default="build/gemtrace")
    parser.add_argument("--chromium")
    parser.add_argument("--screenshot")
    args = parser.parse_args()
    sys.path.insert(0, str(Path.cwd()))
    from tools.research.firelab.view import ROOT, bundled, document

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        import json

        data = json.loads((ROOT / "tools/reference/firelab.json").read_text())
        (root / "summary.json").write_text(json.dumps(data))
        (root / "report.html").write_text(document(bundled()))
        cmd = [
            sys.executable,
            "-S",
            "tools/viewer.py",
            "--binary",
            args.binary,
            "--port",
            "0",
            "--no-browser",
            "--preset",
            "fire-lab",
            "--fire-results",
            str(root),
        ]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True) as server:
            try:
                url = server.stdout.readline().split()[-1]
                assert url.endswith("/fire-lab")
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(
                        headless=True, executable_path=args.chromium
                    )
                    inspect(browser.new_page(), url, True, args.screenshot)
                    inspect(
                        browser.new_context(offline=True).new_page(),
                        (root / "report.html").as_uri(),
                        False,
                    )
                    browser.close()
            finally:
                server.terminate()
    print(
        "Fire lab live and offline reports, all filters, layout and pair preview passed"
    )


if __name__ == "__main__":
    main()
