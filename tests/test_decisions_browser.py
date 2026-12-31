"""Exercise the local and disconnected decision results with a real browser."""

import argparse
import csv
import json
import math
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright


def inspect(page, url, live):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(12000)
    page.goto(url)
    data = json.loads(page.locator("#data").text_content())
    assert not errors, errors
    assert page.locator("#tabs button").count() == len(data)
    assert page.locator("#links").is_visible() is live
    total = sum(
        d["counts"]["paths"] + d.get("replication", {}).get("counts", {}).get("paths", 0)
        for d in data.values()
    )
    assert f"{total:,}" in page.inner_text("#total")
    for key, stage in data.items():
        page.click(f'button[data-stage="{key}"]')
        assert stage["protocol"]["version"] in page.inner_text("#step")
        for dropdown in page.locator("#filters select").all():
            for j in range(dropdown.locator("option").count()):
                dropdown.select_option(index=j)
                assert not errors, (key, errors)
                assert page.locator("#figs svg").count() == 2
                assert page.locator("#table tbody tr").count() > 0
                assert all(
                    w
                    not in page.inner_text("#figs")
                    + page.inner_text("#table")
                    + page.inner_text("#insight")
                    + page.inner_text("#detail")
                    for w in ("NaN", "undefined", "Infinity")
                )
        if key == "audit":
            page.select_option("#horizontal", "motion")
            page.select_option("#vertical", "spread")
            assert (
                page.locator("#plot circle[data-id]").count()
                == page.locator("#candidate option").count()
            )
            point = page.locator("#plot circle[data-id]").last
            cid = point.get_attribute("data-id")
            point.dispatch_event("click")
            assert page.input_value("#candidate") == cid
            assert "Design " + cid in page.inner_text("#selection")
        for w in [390, 768, 1320]:
            page.set_viewport_size({"width": w, "height": 960})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (w, key)
        with page.expect_download() as download:
            page.click("#save")
        rows = list(csv.DictReader(download.value.path().read_text().splitlines()))
        if "replication" in stage:
            stage = stage["replication"]
        assert {int(q["master_seed"]) for q in rows} == {stage["protocol"]["seed"]}
        assert len(rows) == page.locator("#table tbody tr").count()
        assert {q["family"] for q in rows} == {page.input_value("#family")}
        assert all(
            any(
                all(
                    str(v) == q[k]
                    or v is None
                    and not q[k]
                    or isinstance(v, (float, int))
                    and math.isclose(v, float(q[k]))
                    for k, v in r.items()
                )
                for r in stage["rows"]
                if r["family"] == q["family"]
            )
            for q in rows
        )
        if not live:
            assert not page.locator(".inspect").count()
        elif key != "thresholds":
            link = page.locator(".inspect").first
            query = parse_qs(urlsplit(link.get_attribute("href")).query)
            expected = [float(x) for x in query["geometry"][0].split(",")]
            with page.expect_popup() as tab:
                link.click()
            view = tab.value
            view.wait_for_load_state()
            view.wait_for_function("document.getElementById('frames').value==='3'")
            fields = ["table", "crown", "pavilion", "culet", "lower-half", "girdle"]
            for field, v in zip(fields, expected, strict=True):
                assert math.isclose(float(view.input_value("#" + field)), v, abs_tol=1e-12), (
                    key,
                    field,
                    v,
                )
            assert view.input_value("#cut") == (
                "old-european" if query["decision"] == ["oec"] else "round"
            )
            view.close()
        assert not errors, (key, errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", default="build/gemtrace")
    parser.add_argument("--offline", type=Path)
    parser.add_argument("--chromium")
    args = parser.parse_args()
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
        "decisions",
    ]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True) as server:
        try:
            url = server.stdout.readline().split()[-1]
            assert url.endswith("/decisions")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True, executable_path=args.chromium)
                page = browser.new_page()
                inspect(page, url, True)
                page.goto(url.removesuffix("decisions"))
                assert page.locator("#tab-decisions").get_attribute("href") == "/decisions"
                if args.offline:
                    inspect(
                        browser.new_context(offline=True).new_page(),
                        args.offline.resolve().as_uri(),
                        False,
                    )
                browser.close()
        finally:
            server.terminate()
    print("Decision pages, filters, linked geometries, CSV values and layout passed")


if __name__ == "__main__":
    main()
