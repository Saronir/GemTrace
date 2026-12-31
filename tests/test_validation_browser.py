"""Optional Playwright checks for the validation dashboard and P008 geometry."""

import argparse
import csv
import io
import json
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import viewer as app
from tools.research.certification.protocol import P008
from tools.research.design import NAMES
from tools.research.validation import view


@contextmanager
def server(binary, preset, directory):
    cmd = [
        sys.executable,
        "-S",
        "tools/viewer.py",
        "--no-browser",
        "--port",
        "0",
        "--preset",
        preset,
        "--binary",
        binary,
        "--validation-results",
        str(directory),
    ]
    with subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, text=True) as proc:
        try:
            greeting = proc.stdout.readline().strip()
            assert "http://127.0.0.1:" in greeting, greeting
            yield greeting.split()[-1]
        finally:
            proc.terminate()


def export(page, tab):
    with page.expect_download() as download:
        page.click("#export")
    file = download.value
    assert file.suggested_filename == f"GemTrace-{tab}.csv"
    rows = list(csv.reader(io.StringIO(file.path().read_text(encoding="utf8"))))
    assert len(rows) == 1 + page.locator("#table tbody tr").count() > 1
    assert all(len(row) == len(rows[0]) for row in rows)
    assert not any("href=" in cell for row in rows for cell in row)
    return rows


def screen(page, tab, live):
    assert page.locator("#table tbody tr").count() > 0
    assert page.locator(".plot circle, .bar i").count() > 0
    assert page.locator(f'[data-tab="{tab}"]').get_attribute("aria-pressed") == "true"
    assert bool(page.locator("#table a").count()) == (live and tab != "physical")
    for width in (390, 1300):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), tab
    text = page.inner_text("main")
    assert not any(word in text for word in ("NaN", "Infinity", "undefined")), text
    return export(page, tab)


def inspect(page, data, live):
    assert page.is_visible("#home") == page.is_visible("#source-wrap") == live
    assert page.locator("#tabs button:visible").count() == 5
    assert page.locator(".matrix button").count() == len(data["angles"])
    page.select_option("#split", "audit")
    page.select_option("#metric", "window")
    page.locator(".matrix button").last.click()
    assert page.locator("#extra details tbody tr").count()
    page.select_option("#metric", "max_extinction")
    assert "extinction" in page.inner_text("#focus")
    rows = screen(page, "angles", live)
    assert all(r[1] == "audit" for r in rows[1:])
    if live:
        link = page.locator("#focus a").get_attribute("href")
        assert parse_qs(urlsplit(link).query)["decision"] == ["oec"]
    page.click('[data-tab="adaptive"]')
    for k in (1, 2, 3):
        page.select_option("#stage", str(k))
        page.select_option("#method", "equal" if k == 2 else "adaptive")
        page.select_option("#block", "0")
        assert page.locator("#table tbody tr").count() == 1
    assert page.locator("#extra tbody tr").count() == 8
    rows = screen(page, "adaptive", live)
    assert rows[1][1] == "adaptive"

    page.click('[data-tab="tolerance"]')
    page.select_option("#bank", "train")
    page.select_option("#parent", "oec-p008")
    page.select_option("#order", "tail")
    page.select_option("#bank", "audit")
    rows = screen(page, "tolerance", live)
    designs = [
        r
        for r in data["tolerance"]
        if r["stage"] == "audit" and r["parent"] == "oec-p008"
    ]
    assert [r[0] for r in rows[1:]] == [
        r["name"] for r in sorted(designs, key=lambda r: -r["tail"])
    ]

    page.click('[data-tab="temporal"]')
    page.select_option("#cut", "oec-5375")
    page.select_option("#rig", "studio")
    page.select_option("#exposure", index=1)
    page.select_option("#spp", index=0)
    for metric in ("duration_s", "phase_span_hz", "variation", "short_fraction"):
        page.select_option("#metric", metric)
        assert "Stationary" in page.inner_text("#charts")
    rows = screen(page, "temporal", live)
    assert all(r[0] == "oec-5375" and float(r[5]) > 0 for r in rows[1:])

    page.click('[data-tab="physical"]')
    assert "Simulation controls only" in page.inner_text("#insight")
    page.select_option("#threshold", "1.5")
    page.select_option("#threshold", "3")
    rows = screen(page, "physical", live)
    assert len(rows) == 1 + sum(r["threshold"] == 3 for r in data["comparisons"])
    if live:
        return link


def inspect_geometry(page, url, yaw, tilt):
    page.goto(url)
    page.wait_for_function(
        "document.getElementById('lower-half').value === '0.5065280776'"
    )
    request = page.evaluate("studyRequest()")
    _, params = app.validate_study("analyze", request)
    assert request["parameters"]["cut"] == "old-european"
    assert all(abs(params[k] - z) < 1e-10 for k, z in zip(NAMES, P008, strict=True))
    assert float(page.input_value("#yaw")) == yaw
    assert float(page.input_value("#tilt")) == tilt
    assert request["study"]["detector-fwhm"] == 60
    assert page.get_attribute("#tab-validation", "href") == "/validation"


def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", default="build/gemtrace")
    parser.add_argument("--chromium")
    parser.add_argument(
        "--results", type=Path, help="Optional completed smoke directory."
    )
    args = parser.parse_args()
    reference = ROOT / "tools/reference/validation.json"
    sample = args.results / "summary.json" if args.results else reference
    data = json.loads(sample.read_bytes())
    assert data["status"] == "complete" and data["protocol"]["profile"] == "smoke"
    errors = []
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        root = Path(tmp)
        browser = pw.chromium.launch(executable_path=args.chromium, timeout=120000)
        page = browser.new_page()
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.set_default_timeout(60000)
        with server(args.binary, "validation", root) as url:
            assert url.endswith("/validation")
            page.goto(url)
            assert "waiting" in page.inner_text("#status")
            (root / "summary.json").write_bytes(sample.read_bytes())
            page.wait_for_selector("#table tbody tr")
            api = urljoin(url, "/api/validation-results")
            assert page.request.get(api).json()["counts"] == data["counts"]
            assert page.request.get(api + "?sample=invalid").status == 400
            link = inspect(page, data, True)
            page.select_option("#source", "smoke")
            page.wait_for_url("**/validation?sample=smoke")
            assert "Saved example" in page.inner_text("#status")
            assert page.request.get(api + "?sample=smoke").json()["example"] == "smoke"
            if (ROOT / "tools/reference/p008.json").is_file():
                page.select_option("#source", "p008")
                page.wait_for_url("**/validation?sample=p008")
                assert page.locator("#tabs button:visible").count() == 1
                assert page.locator(".matrix button").count() == 95
                page.locator('[data-pos="2|10"]').click()
                assert "10° yaw" in page.inner_text("#focus")
                for split, size in (("select", 50), ("audit", 45)):
                    page.select_option("#split", split)
                    assert page.locator(".matrix button").count() == size
                screen(page, "angles", True)
            query = parse_qs(urlsplit(link).query)
            inspect_geometry(
                page,
                urljoin(url, link),
                float(query["yaw"][0]),
                float(query["tilt"][0]),
            )
        with server(args.binary, "p008", root) as preset:
            inspect_geometry(page, preset, 10, 2)
        offline = browser.new_context(offline=True).new_page()
        offline.on("pageerror", lambda exc: errors.append(str(exc)))
        report = root / "report.html"
        report.write_text(view.document(data), encoding="utf8")
        offline.goto(report.as_uri())
        inspect(offline, data, False)
        browser.close()
        assert not errors, errors
    print(
        "Validation live polling, five tabs, CSV, P008 geometry, mobile and offline checks passed."
    )


if __name__ == "__main__":
    main()
