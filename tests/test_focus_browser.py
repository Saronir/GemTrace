"""Optional browser checks for the focus report, its live API and Measure links."""

from pathlib import Path
from contextlib import contextmanager
from urllib.parse import urljoin
import argparse
import csv
import io
import json
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import viewer
from tools.research.focus import view
from tools.research.certification.protocol import STEEP
from tools.research.design import NAMES


@contextmanager
def server(binary, root, preset):
    cmd = [
        sys.executable,
        "-S",
        "tools/viewer.py",
        "--port",
        "0",
        "--no-browser",
        "--binary",
        binary,
        "--preset",
        preset,
        "--focus-results",
        str(root),
    ]
    with subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, text=True) as child:
        try:
            banner = child.stdout.readline().strip()
            assert "http://127.0.0.1:" in banner, banner
            yield banner.split()[-1]
        finally:
            child.terminate()


def inspect(p):
    for key in ("path", "transport", "influence", "geometry", "movies"):
        p.click(f'[data-tab="{key}"]')
        assert p.locator("#table tbody tr").count(), key
        if key != "path":
            assert p.locator("#charts svg").count() == 2, key
        with p.expect_download() as info:
            p.click("#export")
        rows = list(csv.reader(io.StringIO(info.value.path().read_text())))
        assert len(rows) == 1 + p.locator("#table tbody tr").count()
        if key == "transport":
            p.select_option("#metric", "extinction")
            assert "undefined" not in p.inner_text("#table")
        if key == "influence":
            assert "242" in p.inner_text("#extra")
        if key == "geometry":
            assert p.input_value("#stage") == "audit"
            p.select_option("#stage", "train")
            assert p.locator("#map tbody tr").count() == 2
        if key == "movies":
            p.select_option("#layout", "all")
            assert p.locator("#table tbody tr").count() == 6
            p.select_option("#step", "4")
            assert "clip then bin" in p.inner_text("#table")
            assert p.locator("#extra tbody tr").count() == 7
            p.select_option("#layout", "saturation")
            assert p.locator("#table tbody tr").count() == 4
        p.set_viewport_size({"width": 390, "height": 852})
        assert p.evaluate("document.documentElement.scrollWidth") <= 390, key
        p.set_viewport_size({"width": 1240, "height": 920})


def measure(p, url):
    p.goto(url)
    p.wait_for_function('document.getElementById("pavilion").value === "39.573725662"')
    for mode in ("standard", "keep-tir"):
        p.select_option("#path-study", mode)
        _, vals = viewer.validate_study("analyze", p.evaluate("studyRequest()"))
        assert tuple(vals[k] for k in NAMES) == STEEP
        assert (
            vals["influence"] == "on"
            and vals["roulette"] == mode
            and vals["max-depth"] == 1024
        )
    assert p.get_attribute("#tab-focus", "href") == "/focus"


def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", default="build/gemtrace")
    parser.add_argument("--chromium")
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    errors = []
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        base = Path(tmp)
        browser = pw.chromium.launch(
            headless=True, executable_path=args.chromium, timeout=120000
        )
        page = browser.new_page(viewport={"width": 1240, "height": 920})
        page.set_default_timeout(60000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        with server(args.binary, base, "focus") as url:
            page.goto(url)
            assert "waiting" in page.inner_text("#status")
            api = urljoin(url, "/api/focus-results")
            assert page.request.get(api + "?sample=bad").status == 400
            (base / "summary.json").write_bytes(
                (ROOT / "tools/reference/focus.json").read_bytes()
            )
            page.wait_for_selector("#table tbody tr")
            assert page.request.get(api).json()["status"] == "complete"
            if args.screenshot:
                page.screenshot(path=args.screenshot, full_page=True)
            inspect(page)
            page.click('[data-tab="path"]')
            first = page.locator("#extra a").first.get_attribute("href")
            audit = page.locator("#extra a").last.get_attribute("href")
            page.goto(urljoin(url, audit))
            page.wait_for_selector("#table tbody tr")
            assert page.input_value("#source") == "steep"
            assert page.locator("#table tbody tr").count() == 95
            assert page.input_value("#geometry") == "oec-steep"
            measure(page, urljoin(url, first))
        with server(args.binary, base, "oec-steep") as url:
            measure(page, url)
        out = base / "offline.html"
        out.write_text(view.document(view.current(sample="smoke")))
        page.goto(out.as_uri())
        inspect(page)
        assert not errors, errors
        browser.close()
        print(
            "Focus live polling, CSV, mobile, offline and OEC Measure controls passed."
        )


if __name__ == "__main__":
    main()
