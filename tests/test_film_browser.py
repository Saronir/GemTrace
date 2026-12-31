"""Optional live film player checks. Requires Playwright and Chromium with H.264."""

import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def check(browser, args, root, ready):
    cmd = [
        sys.executable,
        "-S",
        "tools/viewer.py",
        "--binary",
        str(args.binary),
        "--port",
        "0",
        "--preset",
        "films",
        "--no-browser",
        "--film-results",
        str(root),
    ]
    with subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, text=True) as proc:
        page = browser.new_page(viewport={"width": 1280, "height": 890})
        try:
            url = proc.stdout.readline().strip().split()[-1]
            assert url.endswith("/films")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url)
            page.wait_for_function(
                'document.querySelector("#state").textContent!=="Checking"'
            )
            assert page.locator("#film option").count() == (7 if ready else 0)
            assert page.locator("#empty").is_visible() != ready
            page.select_option("#rate", "30")
            page.select_option("#quality", "light")
            page.select_option("#mode", "launch")
            cmdline = page.locator("#code").inner_text()
            assert (
                "--fps 30" in cmdline
                and "film30-light" in cmdline
                and "--spp 128" in cmdline
            )
            if ready:
                page.wait_for_function('document.querySelector("video").videoWidth>0')
                page.select_option("#speed", ".25")
                page.click("#prev")
                page.wait_for_function(
                    'document.querySelector("#position").textContent.startsWith("Frame 59 /")'
                )
                page.click("#next")
                page.wait_for_function(
                    'document.querySelector("#position").textContent.startsWith("Frame 0 /")'
                )
                page.click("#next")
                page.select_option("#film", "steep-studio")
                page.wait_for_function(
                    'document.querySelector("video").videoWidth===32 && document.querySelector("video").currentTime>0'
                )
                assert (
                    page.evaluate('document.querySelector("video").playbackRate')
                    == 0.25
                )
                assert page.locator("#position").text_content().startswith("Frame 1 /")
                page.evaluate('document.querySelector("video").play()')
                page.wait_for_function(
                    'document.querySelector("video").currentTime>.10'
                )
                page.evaluate('document.querySelector("video").pause()')
                r = page.request.get(
                    url + "/comparison.mp4", headers={"Range": "bytes=5-10"}
                )
                assert (
                    r.status == 206
                    and r.body() == (root / "comparison.mp4").read_bytes()[5:11]
                )
                assert page.request.get(url + "/manifest.json").status == 404
                r = page.request.get(
                    url + "/comparison.mp4", headers={"Range": "bytes=99999999-"}
                )
                assert r.status == 416
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert not errors, errors
        finally:
            page.close()
            proc.terminate()


def main():
    from playwright.sync_api import sync_playwright

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary", type=Path, default=ROOT / "build/gemtrace")
    p.add_argument("--chromium")
    args = p.parse_args()
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as api:
        browser = api.chromium.launch(executable_path=args.chromium)
        root = Path(tmp)
        check(browser, args, root, False)
        subprocess.run(
            [
                sys.executable,
                "-S",
                "tools/film.py",
                "run",
                "--out",
                tmp,
                "--side",
                "32",
                "--fps",
                "60",
                "--seconds",
                "1",
                "--spp",
                "16",
                "--strata",
                "2",
                "--threads",
                "2",
                "--binary",
                str(args.binary),
            ],
            cwd=ROOT,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        check(browser, args, root, True)
        browser.close()
    print("Passed film player, scrubbing, range requests and command builder")


if __name__ == "__main__":
    main()
