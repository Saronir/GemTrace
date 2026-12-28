"""Check interactive summary in the viewer and as a standalone offline document."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def inspect(page, url, expect):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    page.locator("#board tbody tr").first.wait_for()
    assert not errors, errors
    assert page.locator("#board tbody tr").count() == 8
    assert page.locator("#search tbody tr").count() == expect["config"]["sizes"][2] * 6
    assert page.locator("#confirm").is_visible() == ("effects" in expect)
    assert page.locator("#sensitivity tbody tr").count() == 8
    assert page.locator("#sensitivity tbody tr td:nth-child(2)").all_inner_texts() == [
        str(r["strict_success"]) + "/" + str(r["n"]) for r in expect["finalists"]
    ]
    board = page.locator("#board").inner_text()
    page.locator("#w3").fill("0")
    assert page.locator("#board").inner_text() != board
    page.locator("#reset").click()
    assert page.locator("#board").inner_text() == board
    page.locator("#b").select_option("0")
    assert "0.00000" in page.locator("#pair").inner_text()
    page.locator("#b").select_option("6")
    page.locator("#a").select_option("7")
    assert "bootstrap" in page.locator("#pair").inner_text()
    page.locator("#design").select_option("4")
    assert page.locator("#lighting tbody tr").count() > 0
    for i, val in enumerate(expect["config"]["limits"]):
        page.locator("#test" + str(i)).fill(str(val))
    assert page.locator("#sensitivity tbody tr td:nth-child(2)").all_inner_texts() == [
        str(r["success"]) + "/" + str(r["n"]) for r in expect["finalists"]
    ]
    with page.expect_download() as req:
        page.locator("#download").click()
    assert len(req.value.path().read_text().splitlines()) == 9
    for w in [1280, 768, 390]:
        page.set_viewport_size({"width": w, "height": 830})
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth"), w
    assert not errors, errors


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary", default="build/gemtrace")
    p.add_argument("--chromium")
    p.add_argument("--offline", type=Path)
    args = p.parse_args()
    expected = json.loads(Path("tools/reference/research.json").read_text())
    process = subprocess.Popen(
        [
            sys.executable,
            "tools/viewer.py",
            "--binary",
            args.binary,
            "--preset",
            "research",
            "--port",
            "0",
            "--no-browser",
        ],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        url = process.stdout.readline().split()[-1]
        assert url.endswith("/research")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, executable_path=args.chromium)
            page = browser.new_page()
            inspect(page, url, expected)
            page.goto(url.removesuffix("research"))
            assert page.locator("#tab-research").get_attribute("href") == "/research"
            if args.offline:
                context = browser.new_context(offline=True)
                inspect(
                    context.new_page(),
                    args.offline.resolve().as_uri(),
                    json.loads(args.offline.with_name("summary.json").read_text()),
                )
            browser.close()
        print(
            "Research controls, weights, constraints, paired comparisons, CSV and responsive layout passed"
        )
    finally:
        process.terminate()
        process.wait(10)


if __name__ == "__main__":
    main()
