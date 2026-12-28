#!/usr/bin/env python3
"""Optional end-to-end test. Requires Playwright for Python and Chromium."""
import argparse
import csv
import io
from pathlib import Path
import re
import subprocess
import sys
import unittest
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(__name__ == "__main__", "Run separately with Playwright and Chromium.")
class BrowserTest(unittest.TestCase):
    def test_measure_search_compare_restore_and_cancel(self):
        from playwright.sync_api import sync_playwright
        process = subprocess.Popen(
            [sys.executable, "tools/viewer.py", "--port", "0", "--no-browser", "--binary", str(BINARY)],
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait, timeout=10)
        self.addCleanup(process.terminate)
        greeting = process.stdout.readline()
        match = re.search(r"http://127[.]0[.]0[.]1:[0-9]+/", greeting)
        self.assertIsNotNone(match, greeting)
        url = match.group()
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, executable_path=CHROMIUM)
            page = browser.new_page(viewport={"width": 1320, "height": 1080})
            page.set_default_timeout(120000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))

            def control(name):
                return page.locator("#" + name)

            def run():
                control("study-run").click()
                page.wait_for_function("!studyBusy")
                self.assertFalse(control("study-error").is_visible(), control("study-error").inner_text())

            def check_widths():
                for width in (875, 760, 540, 390, 320):
                    page.set_viewport_size({"width": width, "height": 950})
                    self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
                page.set_viewport_size({"width": 1320, "height": 1080})

            def check_maps(stage, suffix):
                page.wait_for_function(
                    """([stage,suffix]) => [...document.querySelectorAll(".comparison-maps img")].every(
                        img => img.complete && img.naturalWidth===32 && img.src.includes("/"+stage+"-")
                               && img.src.endsWith(suffix+".png"))""", arg=[stage, suffix])

            page.goto(url)
            page.wait_for_selector("#rendered[src]")
            control("tab-analyze").click()
            control("study-quality").select_option("quick")
            run()
            self.assertTrue(control("analysis-results").is_visible())
            page.wait_for_function('[...document.querySelectorAll(".maps img[src]")].every(i=>i.complete&&i.naturalWidth===48)')
            self.assertEqual(control("sweep").locator("tr").count(), 6)
            check_widths()
            for width, stale in [("4", True), ("6.5", False)]:
                control("diameter").fill(width)
                control("diameter").press("Tab")
                self.assertEqual(control("study-stale").is_visible(), stale)

            control("tab-optimize").click()
            control("objective").select_option("custom")
            control("w-return").fill("60")
            control("w-volume").fill("0")
            control("w-depth").fill("10")
            self.assertIn("27", control("grid-size").text_content())
            run()
            self.assertTrue(control("search-results").is_visible())
            self.assertEqual(control("candidate-body").locator("tr").count(), 27)
            report_url = urljoin(url, control("study-export").get_attribute("href"))
            report = page.request.get(report_url).json()
            opt = report["optimization"]
            self.assertEqual((opt["feasible"], opt["objective"]), (27, "custom"))
            csv_url = urljoin(url, control("csv-export").get_attribute("href"))
            rows = list(csv.DictReader(io.StringIO(page.request.get(csv_url).text())))
            self.assertEqual(len(rows), 27)
            self.assertEqual(sum(x["selected"] == "True" for x in rows), 1)
            self.assertEqual(control("comparison-body").locator("tr").count(), 22)
            for mode, count in [("front", sum(x["pareto"] for x in opt["candidates"])), ("checked", 4), ("all", 27)]:
                control("show-cuts").select_option(mode)
                self.assertEqual(control("candidate-body").locator("tr").count(), count)
            self.assertIn("Rechecked", control("comparison-pass").inner_text())
            for suffix in ["", "-window", "-return"]:
                control("compare-map").select_option(suffix)
                check_maps("check", suffix)
            check_widths()
            candidate = next(c["id"] for c in opt["candidates"] if not c.get("confirmation"))

            def select_candidate():
                control("candidate-body").get_by_role("button", name=re.compile(f"^#{candidate}( |$)")).click()
                self.assertIn(f"#{candidate}", control("comparison-title").text_content())
                check_maps("grid", "-return")

            select_candidate()
            control("pick-winner").click()
            self.assertIn("winner", control("comparison-title").text_content())
            select_candidate()
            axes = 'searchAxis.map(k=>Number($(k).value))'
            original = page.evaluate(axes)
            old_image = page.evaluate("lastImage")
            control("apply-cut").click()
            page.wait_for_function("lastImage>" + str(old_image))
            for value, key in zip(page.evaluate(axes), ("table", "crown", "pavilion")):
                self.assertAlmostEqual(value, opt["candidates"][candidate][key], places=10)
            self.assertNotEqual(page.evaluate(axes), original)
            control("restore-inline").click()
            self.assertEqual(page.evaluate(axes), original)
            control("tab-optimize").click()
            self.assertFalse(control("study-stale").is_visible())
            control("cut").select_option("emerald")
            self.assertTrue(control("study-stale").is_visible())
            self.assertTrue(control("apply-cut").is_disabled())
            control("cut").select_option("round")
            control("objective").select_option("fire")
            control("min-return").fill("74")
            control("crown-span").fill("0")
            control("table-span").fill("0")
            run()
            self.assertTrue(control("tradeoff").is_visible())
            # A vertical SVG line has a zero-width bounding box. Verify its
            # painted stroke, height and location relative to the points.
            self.assertTrue(control("trade-plot").is_visible())
            self.assertTrue(control("return-line").evaluate("""line=>{
                const limit=line.x1.baseVal.value;
                return getComputedStyle(line).stroke!=="none" && line.getTotalLength()>100 &&
                    [...line.ownerSVGElement.querySelectorAll(".choice")].every(p=>p.cx.baseVal.value>=limit);
            }"""))
            self.assertIn("74%", control("search-warning").inner_text())
            self.assertEqual(control("trade-plot").locator(".choice").count(), 2)
            self.assertEqual(control("trade-plot").locator(".excluded").count(), 1)
            self.assertIn("Above minimum", control("trade-summary").inner_text())
            self.assertTrue(control("apply-cut").is_enabled())
            control("trade-plot").locator('[data-cut="1"]').click()
            self.assertIn("#1", control("comparison-title").text_content())
            control("trade-pass").select_option("confirmation")
            self.assertEqual(control("trade-plot").locator(".choice").count(), 2)
            check_widths()
            control("show-cuts").select_option("rejected")
            self.assertIn("minimum light return", control("candidate-body").inner_text())
            control("min-return").fill("75")
            self.assertTrue(control("study-stale").is_visible())
            self.assertTrue(control("apply-cut").is_disabled())
            control("min-return").fill("74")
            self.assertTrue(control("apply-cut").is_enabled())
            control("min-return").fill("100")
            run()
            self.assertIn("No cut", control("search-warning").inner_text())
            self.assertFalse(control("compare-wrap").is_visible())
            self.assertEqual(control("trade-plot").locator(".excluded").count(), 3)
            self.assertIn("Highest plotted return", control("trade-caption").inner_text())
            control("min-return").fill("0")
            control("crown-span").fill("2")
            control("objective").select_option("window")
            control("pavilion-span").fill("0")
            control("table-span").fill("0")
            control("min-carat").fill("99")
            run()
            self.assertIn("No cut", control("search-warning").inner_text())
            self.assertFalse(control("compare-wrap").is_visible())
            self.assertEqual(control("candidate-body").locator("tr").count(), 3)
            self.assertEqual(page.request.get(report_url).status, 404)
            self.assertEqual(page.request.get(csv_url).status, 404)
            control("min-carat").fill("0")
            control("crown-span").fill("0")
            control("study-run").click()
            page.wait_for_function("!studyBusy")
            self.assertTrue(control("study-error").is_visible())
            control("crown-span").fill("2")
            control("table-span").fill("0.02")
            control("pavilion-span").fill("1.5")
            control("study-quality").select_option("fine")
            control("study-run").click()
            control("study-stop").click()
            page.wait_for_function("!studyBusy")
            self.assertIn("Stopped", control("study-progress").text_content())
            control("tab-analyze").click()
            self.assertTrue(control("analysis-results").is_visible())
            self.assertFalse(control("search-results").is_visible())
            control("tab-optimize").click()
            self.assertTrue(control("search-results").is_visible())
            self.assertFalse(control("analysis-results").is_visible())
            control("tab-analyze").click()
            control("study-quality").select_option("quick")
            control("material").select_option("yellow-diamond")
            control("fluorescence").select_option("n3")
            control("uv-mixed").click()
            run()
            self.assertTrue(control("uv-panel").is_visible())
            page.wait_for_function('[...document.querySelectorAll("#uv-panel img")].every(i=>i.complete&&i.naturalWidth===48)')
            self.assertIn("Brightness change", control("uv-metrics").inner_text())
            for key in ("uv-off", "combined", "emission"):
                url_map = urljoin(url, control(key + "-link").get_attribute("href"))
                self.assertTrue(page.request.get(url_map).body().startswith(b"\x89PNG"))
            check_widths()
            control("quenching").fill("1")
            self.assertTrue(control("study-stale").is_visible())
            run()
            report = page.request.get(urljoin(url, control("study-export").get_attribute("href"))).json()
            self.assertEqual(report["performance"]["fluorescence"]["delta_y"], 0)
            self.assertEqual(report["fluorescence"]["pump_budget"]["emitted"], 0)
            control("material").select_option("sapphire")
            self.assertTrue(control("fluorescence").is_disabled())
            run()
            self.assertFalse(control("uv-panel").is_visible())
            self.assertFalse(errors)
            browser.close()

    def test_rocking_studies_and_scope(self):
        from playwright.sync_api import sync_playwright
        process = subprocess.Popen(
            [sys.executable, "tools/viewer.py", "--port", "0", "--no-browser", "--preset", "rock-oec",
             "--binary", str(BINARY)], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait, timeout=10)
        self.addCleanup(process.terminate)
        url = re.search(r"http://127[.]0[.]0[.]1:[0-9]+/", process.stdout.readline()).group()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, executable_path=CHROMIUM)
            page = browser.new_page(viewport={"width": 1320, "height": 950})
            page.set_default_timeout(120000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            def control(name):
                return page.locator("#"+name)

            def run():
                control("study-run").click()
                page.wait_for_function("!studyBusy")
                self.assertFalse(control("study-error").is_visible(), control("study-error").inner_text())
                return get("study-export").json()

            def get(name):
                response = page.request.get(urljoin(url, control(name).get_attribute("href")))
                self.assertTrue(response.ok, name)
                return response

            page.goto(url)
            control("study-run").wait_for()
            req = page.evaluate("studyRequest()")
            self.assertEqual(req["parameters"]["cut"], "old-european")
            self.assertEqual(req["study"]["frames"], 3)
            self.assertEqual(req["study"]["risk"], .25)
            control("tab-analyze").click()
            for name, table in (("rock-oec-view", .475), ("rock-round-view", .57)):
                control(name).click()
                replay = page.evaluate("studyRequest()")
                self.assertEqual(replay["parameters"]["table"], table)
                self.assertEqual(replay["parameters"]["seed"], 271)
                self.assertEqual(replay["study"]["frames"], 7)
                self.assertEqual(replay["study"]["quality"], "comparison")
            control("tab-optimize").click()
            control("rock-oec-local").click()
            self.assertIn("27", control("grid-size").inner_text())
            self.assertEqual(control("study-quality").input_value(), "standard")
            control("rock-round-local").click()
            self.assertEqual(float(control("pavilion").input_value()), 40.2)
            control("rock-round").click()
            self.assertEqual(control("cut").input_value(), "round")
            self.assertEqual(control("observer").input_value(), "15")
            self.assertTrue(control("study-camera").is_disabled())
            for key in ("culet-span", "crown-span", "pavilion-span", "lower-half-span", "min-return"):
                control(key).fill("0")
            control("max-extinction").fill("100")
            control("max-window").fill("100")
            for which, dims in [("multi-oec-local", (.465,41,40.5,.02,.6)),
                                ("multi-round-local", (.54,36,41.4,0,.75))]:
                control(which).click()
                params=page.evaluate("studyRequest().parameters")
                self.assertEqual(tuple(params[k] for k in ("table","crown","pavilion","culet","lower-half")), dims)
                self.assertEqual(page.evaluate("studyRequest().study['wlr-samples']"),65536)
            control("multi-round").click()
            four = page.evaluate("studyRequest()")
            self.assertEqual((four["study"]["objective"], four["study"]["dispersion-width"]),("multi",64))
            control("tune-four").click()
            self.assertEqual(page.evaluate("studyRequest().study.weights"),[0,0,0,25]+[0]*8+[25]*3)
            for key in ("culet-span", "crown-span", "pavilion-span", "lower-half-span", "min-return"):
                control(key).fill("0")
            control("max-extinction").fill("100")
            control("max-window").fill("100")
            control("confirm").select_option("1")
            control("wlr-samples").fill("2048")
            control("dispersion-width").fill("24")
            control("min-wlr").fill(".10")
            control("min-dispersion").fill("1")
            result = run()["optimization"]
            self.assertEqual((result["min_wlr"],result["min_dispersion"]),(.1,.01))
            self.assertIn("WLR",control("comparison-body").inner_text())
            self.assertIn(b"confirmed_forward",get("csv-export").body())
            self.assertEqual(control("trade-x").input_value(),"wlr")
            control("trade-x").select_option("return")
            self.assertIn("Internal return",control("trade-title").inner_text())
            control("trade-metric").select_option("wlr")
            self.assertIn("WLR",control("trade-title").inner_text())
            control("show-cuts").select_option("confirmed-front")
            self.assertEqual(control("candidate-body").locator("tr").count(),
                             sum(c.get("confirmed_pareto",False) for c in result["candidates"]))
            control("show-cuts").select_option("all")
            control("measure-cut").click()
            control("frames").select_option("3")
            control("lights").select_option("")
            view = run()["performance"]["optics"]
            self.assertEqual(len(view["views"]),6)
            self.assertIn("forward >6.4",control("rock-current").inner_text())
            self.assertTrue(control("optics-panel").is_visible())
            for which,dims in [("multi-oec-view",(.475,41.75,40.5,.02,.60)),
                               ("multi-round-view",(.53,36.75,41.4,0,.75))]:
                control(which).click()
                req=page.evaluate("studyRequest()")
                self.assertEqual(tuple(req["parameters"][k] for k in ("table","crown","pavilion","culet","lower-half")), dims)
                self.assertEqual((req["study"]["dispersion-width"],req["study"]["frames"]),(256,7))
            control("tab-optimize").click()
            control("rock-round").click()
            for key in ("culet-span", "crown-span", "pavilion-span", "lower-half-span", "min-return"):
                control(key).fill("0")
            control("max-extinction").fill("100")
            control("max-window").fill("100")
            control("objective").select_option("motion")
            control("limit-scope").select_option("worst")
            control("confirm").select_option("1")
            opt = run()["optimization"]
            self.assertEqual((len(opt["candidates"]), opt["limit_scope"]), (3, "worst"))
            self.assertIn("Facet motion", control("comparison-body").inner_text())
            self.assertIn(b"confirmed_arc_motion", get("csv-export").body())
            control("risk").fill("55")
            self.assertTrue(control("measure-cut").is_disabled())
            control("risk").fill("25")
            control("measure-cut").click()
            self.assertEqual(control("frames").input_value(), "7")
            control("frames").select_option("3")
            control("tolerance-controls").locator("summary").click()
            control("tolerance-angle").fill(".1")
            report = run()
            self.assertEqual(report["performance"]["rocking"]["transitions"], 12)
            self.assertEqual(len(report["tolerance"]["cases"]), 4)
            self.assertEqual(control("tolerance-body").locator("tr").count(), 5)
            for key in ("facets", "diagram", "obj", "panes", "pane", "change"):
                self.assertGreater(len(get(key+"-link").body()), 60)
            control("rock-light").select_option("stripboxes")
            control("rock-axis").select_option("1")
            control("rock-next").click()
            self.assertIn("pane-17.png", control("rock-film").get_attribute("src"))
            self.assertIn("shared facets", control("rock-current").inner_text())
            control("rock-darkest").click()
            peak = max(report["performance"]["rocking"]["panes"], key=lambda p: p["extinction"])
            self.assertEqual(control("rock-light").input_value(), peak["light"])
            self.assertEqual(int(control("rock-position").input_value()), peak["frame"])
            control("rock-play").click()
            page.wait_for_function('$("rock-position").value!=="2"')
            control("tab-maps").click()
            self.assertTrue(page.evaluate("playTimer===null"))
            control("map-camera").select_option("face")
            control("map-size").select_option("96")
            control("map-grid").select_option("2")
            control("map-fov").select_option("5")
            report = run()
            self.assertEqual(report["maps"]["fov"], 5)
            self.assertAlmostEqual(sum(report["maps"]["aset"].values()), 1)
            control("map-layer").select_option("aset")
            page.wait_for_function("simulatedScope!==null")
            control("aset-file").set_input_files(
                {"name": "scope.png", "mimeType": "image/png", "buffer": get("map-save").body()})
            page.wait_for_function("photoScope!==null")
            self.assertIn("100.00% colour agreement", control("aset-score").inner_text())
            control("aset-rotation").fill("20")
            self.assertLess(page.evaluate("scopeCompare().agreement"), 1)
            control("aset-align").click()
            self.assertIn("100.00% colour agreement", control("aset-score").inner_text())
            for width in (390, 1320):
                page.set_viewport_size({"width": width, "height": 900})
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"))
            self.assertFalse(errors)
            browser.close()


    def test_pride_maps_and_glow_search(self):
        from playwright.sync_api import sync_playwright
        process = subprocess.Popen(
            [sys.executable, "tools/viewer.py", "--port", "0", "--no-browser", "--preset", "pride-side",
             "--binary", str(BINARY)], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait, timeout=10)
        self.addCleanup(process.terminate)
        greeting = process.stdout.readline()
        match = re.search(r"http://127[.]0[.]0[.]1:[0-9]+/", greeting)
        self.assertIsNotNone(match, greeting)
        url = match.group()
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, executable_path=CHROMIUM)
            page = browser.new_page(viewport={"width": 1360, "height": 1000})
            page.set_default_timeout(120000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))

            def control(name):
                return page.locator("#" + name)

            def run():
                control("study-run").click()
                page.wait_for_function("!studyBusy")
                self.assertFalse(control("study-error").is_visible(), control("study-error").inner_text())

            def report():
                return page.request.get(urljoin(url, control("study-export").get_attribute("href"))).json()

            page.goto(url)
            page.wait_for_selector("#map-image[src]")
            first = report()["maps"]
            self.assertEqual((first["width"], first["grid"], first["elevation"]), (512, 2, 0))
            self.assertEqual(first["primary_rays"], 1048576)
            control("map-tilted").click()
            control("map-size").select_option("96")
            control("map-grid").select_option("8")
            self.assertTrue(control("study-stale").is_visible())
            run()
            self.assertEqual(report()["maps"]["primary_rays"], 96*96*64)
            self.assertEqual(report()["maps"]["elevation"], -22)
            for layer in ("return", "window", "pride"):
                control("map-layer").select_option(layer)
                page.wait_for_function("""layer => {
                    const im=document.getElementById('map-image');
                    return im.complete && im.naturalWidth===96 && im.src.endsWith('/'+layer+'.png')
                        && im.src===document.getElementById('map-save').href;
                }""", arg=layer)
                self.assertFalse(control("study-stale").is_visible())
            for width in (360, 768, 1360):
                page.set_viewport_size({"width": width, "height": 1000})
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
            control("map-grid").select_option("16")
            control("map-size").select_option("1024")
            control("study-run").click()
            control("study-stop").click()
            page.wait_for_function("!studyBusy")
            self.assertEqual(report()["maps"]["width"], 96)
            self.assertTrue(control("map-image").is_visible())
            control("tab-optimize").click()
            control("objective").select_option("glow")
            self.assertTrue(control("study-run").is_disabled())
            control("enable-glow").click()
            self.assertTrue(control("study-run").is_enabled())
            control("study-quality").select_option("quick")
            control("table-span").fill("0")
            control("crown-span").fill("0")
            control("confirm").select_option("1")
            control("max-contrast-loss").fill("80")
            run()
            opt = report()["optimization"]
            self.assertEqual((opt["objective"], opt["max_contrast_loss"]), ("glow", .8))
            self.assertIn("Added Y", control("trade-title").inner_text())
            self.assertIn("ΔP10", control("comparison-body").inner_text())
            for suffix in ("-uv-off", "-emission"):
                control("compare-map").select_option(suffix)
                page.wait_for_function("""suffix=>[...document.querySelectorAll(".comparison-maps img")].every(
                    i=>i.complete&&i.naturalWidth===32&&i.src.endsWith(suffix+".png"))""", arg=suffix)
            control("max-contrast-loss").fill("79")
            self.assertTrue(control("apply-cut").is_disabled())
            control("objective").select_option("lift")
            run()
            self.assertIn("Shadow lift", control("trade-title").inner_text())
            self.assertTrue(control("apply-cut").is_enabled())
            control("quenching").fill("1")
            control("quenching").press("Tab")
            self.assertTrue(control("study-run").is_disabled())
            self.assertTrue(control("apply-cut").is_disabled())
            control("tab-analyze").click()
            self.assertTrue(control("study-run").is_enabled())
            control("measure-grid").select_option("4")
            run()
            self.assertEqual(report()["performance"]["probe_grid"], 4)
            control("tab-optimize").click()
            control("oec-finalist").click()
            self.assertEqual(control("study-quality").input_value(), "reference")
            self.assertEqual(control("measure-grid").input_value(), "4")
            self.assertEqual(control("study-run").inner_text(), "Measure cut")
            control("tab-optimize").click()
            control("oec-open").click()
            opened = page.evaluate("studyRequest()")
            self.assertEqual(opened["study"]["quality"], "reference")
            self.assertEqual(tuple(opened["parameters"][key] for key in
                                   ("table", "crown", "pavilion", "culet", "lower-half")),
                             (.53, 38, 42, .06, .50))
            self.assertEqual(control("study-run").inner_text(), "Measure cut")
            control("tab-optimize").click()
            control("oec-refine").click()
            fine = page.evaluate("studyRequest()")
            self.assertEqual(fine["parameters"]["seed"], 104)
            self.assertEqual(fine["study"]["culet-span"], .01)
            control("oec-fire").click()
            self.assertIn("243", control("grid-size").inner_text())
            request = page.evaluate("studyRequest()")
            p, s = request["parameters"], request["study"]
            self.assertEqual((p["cut"], p["culet"], p["lower-half"]), ("old-european", .06, .50))
            self.assertEqual((p["light"], p["background"], p["fluorescence"]), ("studio", "dark", "off"))
            self.assertEqual((s["objective"], s["min-return"], s["max-extinction"], s["max-window"]),
                             ("fire", .75, .02, .01))
            self.assertEqual((s["culet-span"], s["lower-half-span"]), (.04, .1))
            for name in ("table-span", "crown-span", "pavilion-span", "min-return"):
                control(name).fill("0")
            for name in ("max-extinction", "max-window"):
                control(name).fill("100")
            control("confirm").select_option("0")
            control("study-quality").select_option("quick")
            run()
            opt = report()["optimization"]
            self.assertEqual(len(opt["candidates"]), 9)
            self.assertIn("Lower half", control("comparison-body").inner_text())
            page.evaluate("selectForComparison(4)")
            control("max-window").fill("1")
            self.assertTrue(control("apply-cut").is_disabled())
            control("max-window").fill("100")
            control("apply-cut").click()
            for name in ("culet", "lower-half"):
                self.assertAlmostEqual(float(control(name).input_value()),
                                       opt["candidates"][4][name.replace("-", "_")])
            control("restore-inline").click()
            self.assertEqual(float(control("lower-half").input_value()), .5)
            self.assertEqual(float(control("culet").input_value()), .06)
            control("cut").select_option("emerald")
            self.assertTrue(control("lower-half").is_disabled())
            control("tab-optimize").click()
            self.assertTrue(control("lower-half-span").is_disabled())
            self.assertNotIn("lower-half", page.evaluate("studyRequest().parameters"))
            self.assertEqual(page.evaluate("studyRequest().study['lower-half-span']"), 0)
            self.assertFalse(errors)
            browser.close()


    def test_paper_benchmarks(self):
        from playwright.sync_api import sync_playwright
        process = subprocess.Popen(
            [sys.executable, "tools/viewer.py", "--port", "0", "--no-browser", "--preset", "paper-sasian",
             "--binary", str(BINARY)], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait, timeout=10)
        self.addCleanup(process.terminate)
        url = re.search(r"http://127[.]0[.]0[.]1:[0-9]+/", process.stdout.readline()).group()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, executable_path=CHROMIUM)
            page = browser.new_page(viewport={"width": 1300, "height": 940})
            page.set_default_timeout(90000)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(url)
            page.wait_for_selector("#paper-controls")
            self.assertEqual(page.input_value("#paper-profile"), "sasian")
            page.select_option("#paper-width", "80")
            page.select_option("#paper-samples", "32768")
            page.select_option("#paper-frames", "3")
            page.click("#study-run")
            page.wait_for_function("!studyBusy")
            self.assertFalse(page.is_visible("#study-error"), page.inner_text("#study-error"))
            page.wait_for_function('[...document.querySelectorAll(".paper-grid img")].every(i=>i.complete&&i.naturalWidth===80)')
            self.assertIn("67.0%", page.inner_text("#paper-compare"))
            page.click("#paper-play")
            page.wait_for_function('document.getElementById("paper-frame").value!=="1"')
            page.click("#paper-play")
            self.assertEqual(page.inner_text("#paper-play"), "Play")
            rows = page.request.get(urljoin(url, page.get_attribute("#paper-csv", "href")))
            self.assertEqual(len(list(csv.DictReader(io.StringIO(rows.text())))), 3)
            for key in ("oec", "round", "gia"):
                page.click("#paper-"+key)
                self.assertTrue(page.is_visible("#study-stale"))
                self.assertEqual(page.is_visible("#paper-star-field"), key=="gia")
            page.select_option("#paper-frames", "1")
            page.click("#study-run")
            page.wait_for_function("!studyBusy")
            self.assertIn("0.283", page.inner_text("#paper-reference"))
            self.assertTrue(page.is_disabled("#paper-play"))
            page.fill("#culet", "0.20")
            page.select_option("#paper-lower", "vertex")
            self.assertTrue(page.is_visible("#vertex-note"))
            page.click("#study-run")
            page.wait_for_function("!studyBusy")
            self.assertFalse(page.is_visible("#study-error"), page.inner_text("#study-error"))
            self.assertIn("Vertex sensitivity", page.inner_text("#paper-reference"))
            page.click("#paper-rd01")
            self.assertEqual(page.input_value("#paper-lower"), "center")
            self.assertAlmostEqual(float(page.input_value("#diameter")), 5.4868)
            self.assertEqual(page.input_value("#paper-star"), "53.8")
            self.assertEqual(page.locator("#paper-stone option").count(), 29)
            page.select_option("#paper-stone", "RD27")
            self.assertEqual(page.input_value("#crown"), "11.1")
            page.select_option("#paper-model", "legacy")
            page.click("#study-run")
            page.wait_for_function("!studyBusy")
            self.assertFalse(page.is_visible("#study-error"), page.inner_text("#study-error"))
            self.assertIn("RD27", page.inner_text("#paper-reference"))
            self.assertIn("Fig. 1 photo", page.inner_text("#paper-reference"))
            page.click("#paper-aperture")
            self.assertEqual(page.input_value("#paper-pupil"), "64")
            page.select_option("#paper-pupil", "16")
            page.select_option("#paper-lens", "35")
            page.select_option("#paper-model", "index")
            page.click("#study-run")
            page.wait_for_function("!studyBusy")
            self.assertFalse(page.is_visible("#study-error"), page.inner_text("#study-error"))
            self.assertIn("35 mm", page.inner_text("#lens-note"))
            page.wait_for_function('document.querySelectorAll(".lens-grid img").length===4 && [...document.querySelectorAll(".lens-grid img")].every(i=>i.complete&&i.naturalWidth===96)')
            spots = page.request.get(urljoin(url, page.get_attribute("#flare-save", "href")))
            self.assertTrue(spots.ok)
            self.assertGreater(len(spots.text().splitlines()), 2)
            self.assertFalse(page.is_visible("#study-stale"))
            page.set_viewport_size({"width": 390, "height": 865})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"))
            page.click("#tab-analyze")
            self.assertFalse(page.is_visible("#paper-results"))
            page.click("#tab-literature")
            self.assertTrue(page.is_visible("#paper-results"))
            self.assertFalse(errors)
            browser.close()


BINARY = ROOT / "build" / "gemtrace"
CHROMIUM = None
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=BINARY)
    parser.add_argument("--chromium", help="Optional path to a local Chromium executable.")
    args = parser.parse_args()
    BINARY = args.binary.resolve()
    CHROMIUM = args.chromium
    unittest.main(argv=[sys.argv[0]], verbosity=2)
