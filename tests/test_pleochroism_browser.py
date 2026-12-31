"""End-to-end crystal controls and actual ray-traced previews. Run as a script."""
import argparse
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def check_sapphire(page, ui, wait_image):
    index = wait_image()
    assert ui("stone-title").inner_text() == "Trans pride sapphire"
    assert ui("sapphire-art").is_visible() and ui("zone-swatch").is_visible()
    assert ui("background").input_value() == "backlit"
    assert ui("silk-value").inner_text() == "0.24×"
    assert page.evaluate("params().zoning") == "trans"
    assert page.evaluate("params().temperature") == 6050
    ui("silk").fill("0")
    index = wait_image(index)
    assert page.evaluate("params().silk") == 0
    ui("zoning").select_option("off")
    assert ui("zone-swatch").is_hidden() and ui("art-note").is_hidden()
    ui("silk").fill("0.8")
    assert ui("art-note").is_visible()
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
    ui("material").select_option("diamond")
    assert ui("sapphire-art").is_hidden()
    assert page.evaluate('params().zoning==="off" && params().silk===0 && params().background==="light"')
    wait_image(index)


def check(binary, chromium, capture=None, preset="pink-sapphire"):
    from playwright.sync_api import sync_playwright
    with subprocess.Popen([sys.executable, "tools/viewer.py", "--binary", str(binary),
                           "--no-browser", "--preset", preset, "--port", "0"],
                          cwd=ROOT, stdout=subprocess.PIPE, text=True) as server:
        try:
            url = re.search(r"http://127[.]0[.]0[.]1:[0-9]+/", server.stdout.readline()).group()
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True, executable_path=chromium)
                page = browser.new_page(viewport={"width": 1440, "height": 1000})
                page.set_default_timeout(90000)
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.goto(url)
                ui = lambda name: page.locator("#" + name)

                def wait_image(previous=0):
                    page.wait_for_function("""n=>lastImage>n && $("rendered").complete &&
                                              $("rendered").naturalWidth===320""", arg=previous)
                    return page.evaluate("lastImage")

                def check_angle(expected):
                    assert ui("axis-view").inner_text() == expected + "° to view"

                if preset == "trans-sapphire":
                    check_sapphire(page, ui, wait_image)
                    assert not errors, errors
                    browser.close()
                    print("Trans sapphire preview, silk, zoning and material reset passed")
                    return

                index = wait_image()
                assert ui("material").input_value() == "pink-sapphire"
                assert ui("pleochroism-fields").is_visible()
                assert ui("birefringence").input_value() == "uniaxial"
                assert ui("analyzer").input_value() == "0"
                check_angle("90.0")
                assert "80.0%" in ui("band-perp").inner_text()
                assert "92.8%" in ui("band-parallel").inner_text()
                if capture:
                    page.screenshot(path=str(capture))
                # A band probe is local UI state and must not submit another render.
                before = page.evaluate("requestSerial")
                ui("band-nm").fill("400")
                assert "400 nm" in ui("band-output").inner_text()
                assert page.evaluate("requestSerial") == before
                ui("axis-lens").click()
                check_angle("0.0")
                ui("axis-normal").click()
                check_angle("1.0")
                ui("axis-elevation-slide").fill("45")
                assert ui("optic-axis-elevation").input_value() == "45"
                ui("pleochroism").select_option("off")
                assert "Control active" in ui("paired-help").inner_text()
                assert page.evaluate("params().pleochroism") == "off"
                ui("material").select_option("tourmaline")
                ui("axis-across").click()
                check_angle("90.0")
                assert ui("pleochroism").input_value() == "auto"
                assert "Rosina" in ui("paired-source").inner_text()
                assert ui("backend").input_value() == "cpu"
                assert ui("precision").input_value() == "double"
                assert ui("polarization").is_checked()
                ui("diameter").fill("1")
                ui("diameter").press("Tab")
                index = wait_image(index)
                page.set_viewport_size({"width": 390, "height": 844})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                assert ui("absorption-plot").bounding_box()["width"] > 180
                ui("material").select_option("diamond")
                assert ui("optic-axis-fields").is_hidden()
                assert ui("birefringence").input_value() == "off"
                assert page.evaluate("params().pleochroism") == "auto"
                assert not errors, errors
                browser.close()
        finally:
            server.terminate()
    print("Crystal presets, CPU previews, spectra, axis controls, scalar reset and mobile layout passed")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binary", type=Path, default=ROOT / "build/gemtrace")
    cli.add_argument("--chromium")
    cli.add_argument("--capture", type=Path)
    args = cli.parse_args()
    check(**vars(args))
    check(args.binary, args.chromium, preset="trans-sapphire")
