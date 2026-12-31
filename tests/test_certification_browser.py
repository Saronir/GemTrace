"""Optional end-to-end checks for the live monitor, controls and offline report."""

import argparse
import csv
import io
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import viewer as app
from tools.research.certification import view
from tools.research.certification.protocol import ANCHORS


@contextmanager
def viewer(binary, preset, root):
    command = [
        sys.executable, "-S", "tools/viewer.py", "--binary", binary, "--port", "0",
        "--no-browser", "--preset", preset,
    ]
    with subprocess.Popen(
        command, cwd=ROOT, env=dict(os.environ, GEMTRACE_CERTIFICATION_DIR=str(root)),
        stdout=subprocess.PIPE, text=True,
    ) as server:
        try:
            url = server.stdout.readline().split()[-1]
            assert url.startswith("http://127.0.0.1:"), url
            yield url
        finally:
            server.terminate()


def screen(page):
    for width in (390, 1300):
        page.set_viewport_size({"width": width, "height": 940})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.locator("#table tbody tr").count()
    assert page.locator(".plot circle").count()
    text = page.inner_text("main")
    assert all(word not in text for word in ("NaN", "undefined", "Infinity")), text


def four_tabs(page, live):
    assert page.is_visible("#home") == live
    assert page.is_visible("#source-wrap") == live
    for tab in ("angles", "fire", "detector", "search"):
        page.click(f'[data-tab="{tab}"]')
        if tab == "angles":
            page.select_option("#split", "audit")
            page.select_option("#metric", "window")
            page.locator(".matrix button").last.click()
            page.select_option("#metric", "max_extinction")
            assert "extinction" in page.inner_text("#focus")
        elif tab == "fire":
            page.select_option("#partition", "holdout")
            page.select_option("#ratio", "8")
            page.select_option("#method", "finite_half")
            assert "Locked rule" in page.inner_text("#table")
        elif tab == "detector":
            page.select_option("#metric", "motion")
            page.select_option("#fwhm", "0")
        else:
            page.select_option("#score", "false_accepts")
            page.select_option("#block", "0")
        screen(page)
    assert bool(page.locator("#table a").count()) == live
    with page.expect_download() as saving:
        page.click("#export")
    artifact = saving.value
    assert artifact.suggested_filename == "GemTrace-search.csv"
    rows = list(csv.reader(io.StringIO(artifact.path().read_text())))
    assert len(rows) == 1 + page.locator("#table tbody tr").count()
    assert all(len(row) == len(rows[0]) for row in rows)


def inspect_audit(page, shot):
    assert page.locator("#tabs button:visible").count() == 1
    assert page.locator(".matrix button").count() == 95
    assert page.locator("#table tbody tr").count() == 95
    page.locator('[data-pos="0.1|22.5"]').click()
    assert "22.5° yaw" in page.inner_text("#focus")
    assert page.locator("#extra details table tr").count() > 1
    screen(page)
    if shot:
        page.screenshot(path=shot, full_page=True)
    page.select_option("#split", "select")
    assert page.locator(".matrix button").count() == 50
    page.select_option("#split", "audit")
    assert page.locator(".matrix button").count() == 45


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
        snap = view.current(sample="smoke")
        snap.pop("example")
        (root / "report.html").write_text(view.document(snap), encoding="utf8")
        browser = pw.chromium.launch(executable_path=args.chromium, timeout=120000)
        page = browser.new_page()
        page.set_default_timeout(60000)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        with viewer(args.binary, "certification", root) as url:
            assert url.endswith("/certification")
            page.goto(url)
            assert "waiting" in page.inner_text("#status")
            (root / "summary.json").write_text(json.dumps(snap))
            page.wait_for_selector("#table tbody tr")
            four_tabs(page, True)
            page.select_option("#source", "audit")
            page.wait_for_url("**/certification?sample=audit")
            inspect_audit(page, args.screenshot)
            link = page.locator("#focus a").get_attribute("href")
            page.goto(urljoin(url, link))
            page.wait_for_function("document.getElementById('lower-half').value==='0.5375'")
            assert page.input_value("#yaw") == "22.5"
            assert page.input_value("#tilt") == "0.1"
            assert page.input_value("#detector-blur") == "60"
            assert page.locator("#tab-certification").get_attribute("href") == "/certification"
            bad = page.request.get(urljoin(url, "/api/certification-results?sample=invalid"))
            assert bad.status == 400
        with viewer(args.binary, "n2-5375", root) as url:
            page.goto(url)
            page.wait_for_function("document.getElementById('lower-half').value==='0.5375'")
            request = page.evaluate("studyRequest()")
            _, params = app.validate_study("analyze", request)
            fields = ("table", "crown", "pavilion", "culet", "lower-half", "girdle")
            assert all(abs(params[k] - x) < 1e-10 for k, x in zip(fields, ANCHORS["oec-5375"], strict=True))
            assert request["parameters"]["cut"] == "old-european"
            assert request["study"]["frames"] == 3
            assert request["study"]["detector-fwhm"] == 60
            assert request["study"]["tilt"] == 0.1
        offline = browser.new_context(offline=True).new_page()
        offline.set_default_timeout(60000)
        offline.on("pageerror", lambda exc: errors.append(str(exc)))
        offline.goto((root / "report.html").as_uri())
        four_tabs(offline, False)
        assert not errors, errors
        browser.close()
    print("Certification monitor, 95-view audit, N2 preset, four offline studies and CSV passed.")


if __name__ == "__main__":
    main()
