"""Optional browser checks for the paired report, its live API and Measure links."""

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
from tools.research.paired import view
from tools.research.certification.protocol import STEEP, N2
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
        "--paired-results",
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
    for key in ("path", "prior", "pooling", "transport", "movies", "decisions"):
        p.click(f'[data-tab="{key}"]')
        assert p.locator("#table tbody tr").count(), key
        if key not in ("path", "decisions"):
            assert p.locator("#charts svg").count() == 2, key
        if key == "prior":
            p.select_option("#evidence", "open")
            assert "16–16" in p.inner_text("#insight")
        if key == "pooling":
            p.select_option("#arm", "keep-tir")
            p.select_option("#cut", "oec-n2")
            assert p.locator("#table tbody tr").count() == 6
        if key == "transport":
            for r in ("ratio_keep_ref", "ratio_standard_ref", "rmse_ratio"):
                p.select_option("#target", r)
                assert p.locator("#extra tbody tr").count() == 3
        if key == "movies":
            p.select_option("#domain", "stress")
            p.select_option("#threshold", "1.5")
            p.select_option("#metric", "duration_ms")
            p.select_option("#step", "2.5")
            assert p.locator("#extra tbody tr").count() == 3
        if key == "decisions":
            assert p.locator("#map .bar").count() == 8
            assert p.locator("#table tbody tr").count() == 5
        assert all(
            w not in p.inner_text("main") for w in ("undefined", "NaN", "Infinity")
        )
        with p.expect_download() as info:
            p.click("#export")
        rows = list(csv.reader(io.StringIO(info.value.path().read_text())))
        assert len(rows) == 1 + p.locator("#table tbody tr").count()
        p.set_viewport_size({"width": 390, "height": 852})
        assert p.evaluate("document.documentElement.scrollWidth") <= 390, key
        p.set_viewport_size({"width": 1240, "height": 920})


def main():
    from playwright.sync_api import sync_playwright

    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--binary", default="build/gemtrace")
    args.add_argument("--chromium")
    args.add_argument("--screenshot", type=Path)
    a = args.parse_args()
    errors = []
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        base = Path(folder)
        browser = pw.chromium.launch(headless=True, executable_path=a.chromium)
        p = browser.new_page(viewport={"width": 1240, "height": 920})
        p.set_default_timeout(60000)
        p.on("pageerror", lambda e: errors.append(str(e)))
        with server(a.binary, base, "paired") as url:
            p.goto(url)
            assert "waiting" in p.inner_text("#status")
            api = urljoin(url, "/api/paired-results")
            assert p.request.get(api + "?sample=bad").status == 400
            assert p.request.get(api + "?sample=smoke").json()["example"] == "smoke"
            (base / "summary.json").write_bytes(
                (ROOT / "tools/reference/paired.json").read_bytes()
            )
            p.wait_for_selector("#table tbody tr")
            assert p.request.get(api).json()["status"] == "complete"
            inspect(p)
            if a.screenshot:
                p.click('[data-tab="pooling"]')
                p.screenshot(path=a.screenshot, full_page=True)
            p.click('[data-tab="path"]')
            links = [
                urljoin(url, v.get_attribute("href"))
                for v in p.locator(".pairlinks a").all()
            ]
            for address, cut in zip(links[:2], (STEEP, N2), strict=True):
                p.goto(address)
                p.wait_for_function(
                    "v=>Number(document.getElementById('pavilion').value)===v",
                    arg=cut[2],
                )
                _, vals = viewer.validate_study("analyze", p.evaluate("studyRequest()"))
                assert tuple(vals[k] for k in NAMES) == cut
                assert p.get_attribute("#tab-paired", "href") == "/paired"
        offline = base / "report.html"
        offline.write_text(view.document(view.current(sample="smoke")))
        p.goto(offline.as_uri())
        inspect(p)
        assert not errors, errors
        browser.close()
        print(
            "Paired live polling, six tabs, both frozen geometries, CSV, offline and mobile passed."
        )


if __name__ == "__main__":
    main()
