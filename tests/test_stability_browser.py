"""Check offline and monitored studies, selections and renderer handoff."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.research.stability import view


def inspect(page, url, live, snap, shot):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url)
    assert not errors, errors
    assert page.is_visible("#home") == live
    for cut in ("oec", "round"):
        page.select_option("#family", cut)
        for tab in ("detector", "depth", "feasibility", "weights"):
            page.click(f'[data-tab="{tab}"]')
            if tab == "detector":
                page.select_option("#light", "stripboxes")
                page.select_option("#arm", "matched-paths")
                page.select_option("#metric", "motion")
                assert (
                    len(page.locator("svg.plot circle").all())
                    == len(snap["protocol"]["settings"]["sides"]) * 2
                )
            if tab == "depth":
                page.select_option("#target", "deep")
                assert page.locator("table").last.locator("tbody tr").count() == 7
            if tab == "feasibility" and cut == "oec":
                page.select_option("#design", "oec-b2")
                assert "2.059%" in page.inner_text("#body")
                if live:
                    href = page.locator("#body a").first.get_attribute("href")
                    assert "geometry=" in href
                    handoff = page.context.new_page()
                    handoff.goto(url.removesuffix("stability") + href.lstrip("/"))
                    handoff.wait_for_function(
                        "Math.abs(+document.getElementById('lower-half').value-.5164261104)<1e-9"
                    )
                    handoff.close()
                if shot:
                    page.set_viewport_size({"width": 1200, "height": 1000})
                    page.screenshot(path=shot, full_page=True)
            if tab == "weights":
                page.select_option("#scope", "all")
                page.locator("#w3").fill("100")
                assert page.inner_text("#o3") == "57.1%"
                for i in range(4):
                    page.locator("#w" + str(i)).fill("0")
                assert page.inner_text("#o3") == "25.0%"
                page.click("#reset")
                assert page.input_value("#w3") == "25"
                equal = next(
                    r
                    for r in snap["weights"]
                    if r["family"] == cut
                    and r["scope"] == "all"
                    and r["kind"] == "motion"
                    and r["motion"] == 0.25
                )
                assert (equal["winner"] or "None eligible") in page.inner_text(".tiles")
            assert page.locator("tbody tr").count() > 0, (tab, errors)
            assert not any(x in page.inner_text("main") for x in ("NaN", "undefined", "Infinity"))
            for width in (390, 1280):
                page.set_viewport_size({"width": width, "height": 900})
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), tab
    assert not errors, errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", default="build/gemtrace")
    parser.add_argument("--chromium")
    parser.add_argument("--screenshot")
    parser.add_argument("--results", type=Path)
    args = parser.parse_args()
    snap = view.current(args.results)
    snap.pop("example", None)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "summary.json").write_text(json.dumps(snap))
        (root / "report.html").write_text(view.document(snap))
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
            "stability",
            "--stability-results",
            str(root),
        ]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True) as server:
            try:
                url = server.stdout.readline().split()[-1]
                assert url.endswith("/stability")
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=args.chromium)
                    page = browser.new_context().new_page()
                    inspect(page, url, True, snap, args.screenshot)
                    page.goto(url.removesuffix("stability"))
                    assert page.locator("#tab-stability").get_attribute("href") == "/stability"
                    (root / "summary.json").unlink()
                    page.goto(url)
                    assert "waiting" in page.inner_text("#status")
                    (root / "summary.json").write_text(json.dumps(snap))
                    page.wait_for_function(
                        "document.querySelectorAll('table tbody tr').length>0", timeout=20000
                    )
                    inspect(
                        browser.new_context(offline=True).new_page(),
                        (root / "report.html").as_uri(),
                        False,
                        snap,
                        None,
                    )
                    browser.close()
            finally:
                server.terminate()
    print("Stability report, mobile layout, monitor refresh, renderer links and weights passed")


if __name__ == "__main__":
    main()
