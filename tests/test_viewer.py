#!/usr/bin/env python3
"""Viewer request, HTTP and CLI contracts; optional Node checks exercise UI state.

Run request/API tests with: python3 tests/test_viewer.py
Include real renderer integration with: python3 tests/test_viewer.py --binary build/gemtrace
"""

from __future__ import annotations

import argparse
import copy
from html.parser import HTMLParser
import http.client
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("gemtrace_viewer", ROOT / "tools" / "viewer.py")
viewer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(viewer)
BINARY = None
NEW_LIGHTS = ("soft-window", "light-tent", "stripboxes", "dark-field")
NEW_CUTS = ("oval", "pear", "marquise", "asscher", "baguette", "trillion")
NEW_MATERIALS = ("quartz", "amethyst", "citrine", "smoky-quartz", "calcite", "moissanite",
                 "emerald", "aquamarine", "peridot", "garnet", "zircon")


class RequestTests(unittest.TestCase):
    def request(self, parameters=None, phase="final"):
        return viewer.validate_request({"phase": phase, "parameters": parameters or {}})

    def test_viewer_defaults_are_soft_daylight_with_64_sample_preview(self):
        phase, parameters = viewer.validate_request({})
        self.assertEqual(phase, "preview")
        self.assertEqual(parameters["light"], "soft-window")
        self.assertEqual(parameters["illuminant"], "auto")
        self.assertEqual(parameters["background"], "light")
        self.assertEqual(parameters["light-softness"], "auto")
        self.assertEqual((parameters["width"], parameters["height"], parameters["spp"]), (320, 320, 64))
        self.assertNotIn("preview-spp", parameters)
        self.assertEqual(parameters["source-polarizer"], "none")
        self.assertEqual(parameters["birefringence"], "off")
        self.assertEqual((parameters["optic-axis-yaw"], parameters["optic-axis-elevation"]), (0, 90))

    def test_new_and_legacy_environments_are_selectable(self):
        for light in NEW_LIGHTS + ("studio", "daylight", "warm", "office", "uniform"):
            with self.subTest(light=light):
                self.assertEqual(self.request({"light": light})[1]["light"], light)

    def test_lighting_control_boundaries(self):
        cases = {
            "light-rotation": (-3600, 0, 37.5, 3600),
            "light-size": (0.25, 1, 4),
            "light-fill": (0, 1, 4),
            "light-softness": ("auto", 0, 0.37, 1),
        }
        for key, values in cases.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    self.assertEqual(self.request({key: value})[1][key], value)

    def test_invalid_lighting_controls_are_rejected(self):
        cases = {
            "light": ("soft_window", "unknown", 1, None),
            "light-rotation": (-3600.1, 3600.1, "90", True, float("nan"), float("inf")),
            "light-size": (0, 0.24, 4.01, "1", False, float("nan")),
            "light-fill": (-0.01, 4.01, "1", True, float("inf")),
            "light-softness": (-1, -0.01, 1.01, "0.3", "Auto", True, None, float("nan")),
        }
        for key, values in cases.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    with self.assertRaises(ValueError):
                        self.request({key: value})

    def test_preview_quality_does_not_change_final_quality_or_input(self):
        for samples in viewer.PREVIEW_SAMPLES:
            supplied = {"preview-spp": samples, "spp": 2048, "width": 1024, "height": 768}
            original = copy.deepcopy(supplied)
            preview = self.request(supplied, "preview")[1]
            final = self.request(supplied, "final")[1]
            with self.subTest(samples=samples):
                self.assertEqual((preview["width"], preview["height"], preview["spp"]), (320, 240, samples))
                self.assertEqual((final["width"], final["height"], final["spp"]), (1024, 768, 2048))
                self.assertNotIn("preview-spp", preview)
                self.assertNotIn("preview-spp", final)
                self.assertEqual(supplied, original)
                self.assertEqual(viewer.DEFAULTS["spp"], 512)

    def test_invalid_preview_quality_is_rejected_even_for_final(self):
        for samples in (0, 1, 25, 63.5, 512, "64", True, None, float("nan")):
            for phase in ("preview", "final"):
                with self.subTest(samples=samples, phase=phase):
                    with self.assertRaisesRegex(ValueError, "Preview samples"):
                        self.request({"preview-spp": samples}, phase)

    def test_command_uses_auto_softness_without_viewer_flags(self):
        for phase, expected_samples in (("preview", 128), ("final", 2048)):
            parameters = self.request({"preview-spp": 128, "spp": 2048,
                                       "light": "light-tent", "light-softness": "auto"}, phase)[1]
            command = viewer.render_command(Path("/renderer path/gemtrace"), parameters, Path("/output path/result.png"))
            with self.subTest(phase=phase):
                self.assertEqual(command[:2], ["/renderer path/gemtrace", "render"])
                self.assertEqual(command[command.index("--spp") + 1], str(expected_samples))
                self.assertEqual(command[command.index("--light-softness") + 1], "auto")
                self.assertNotIn("--preview-spp", command)
                self.assertEqual(command[-2:], ["--output", "/output path/result.png"])

    def test_command_guard_rejects_unvalidated_viewer_or_unknown_flags(self):
        for key in ("preview-spp", "light-rotate", "output"):
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, "Not a renderer parameter"):
                    viewer.render_command("gemtrace", {key: 64}, "render.png")
        with self.assertRaisesRegex(ValueError, "Unknown parameter"):
            self.request({"light-rotate": 12})

    def test_existing_gpu_and_physics_controls_remain_validated(self):
        _, parameters = self.request({"backend": "hip", "precision": "float", "device": 2,
                                      "polarization": "on", "mode": "dolp", "analyzer": "none"})
        self.assertEqual(parameters["device"], "2")
        self.assertEqual(parameters["precision"], "float")
        for supplied in ({"backend": "cpu", "precision": "float"},
                         {"backend": "cpu", "device": "1"},
                         {"polarization": "off", "analyzer": "45"},
                         {"polarization": "off", "mode": "docp"},
                         {"mode": "normals", "analyzer": "90"}):
            with self.subTest(parameters=supplied):
                with self.assertRaises(ValueError):
                    self.request(supplied)

    def test_cut_defaults_and_material_catalog(self):
        self.assertEqual(set(viewer.CUT_DEFAULTS), set(viewer.ENUMS["cut"]))
        self.assertTrue(set(NEW_CUTS) <= set(viewer.ENUMS["cut"]))
        self.assertTrue(set(NEW_MATERIALS) <= set(viewer.ENUMS["material"]))
        for cut, defaults in viewer.CUT_DEFAULTS.items():
            with self.subTest(cut=cut):
                parameters = self.request({"cut": cut})[1]
                for key, value in defaults.items():
                    self.assertEqual(parameters[key], value)
                self.assertEqual(self.request({"cut": cut, "corner": 0.27})[1]["corner"], 0.27)
        for material in viewer.ENUMS["material"]:
            self.assertEqual(self.request({"material": material})[1]["material"], material)

    def test_source_filter_and_uniaxial_controls(self):
        for angle in viewer.ENUMS["source-polarizer"]:
            self.assertEqual(self.request({"source-polarizer": angle})[1]["source-polarizer"], angle)
        for material in viewer.UNIAXIAL_MATERIALS:
            for backend in ("auto", "cpu"):
                with self.subTest(material=material, backend=backend):
                    parameters = self.request({"material": material, "birefringence": "uniaxial",
                                               "backend": backend, "precision": "double",
                                               "source-polarizer": "0", "analyzer": "90"})[1]
                    self.assertEqual(parameters["birefringence"], "uniaxial")
                    self.assertEqual(parameters["device"], "auto")
        for key, values in {"optic-axis-yaw": (-3600, 0, 37.5, 3600),
                            "optic-axis-elevation": (-90, 0, 90), "corner": (0.02, 0.45)}.items():
            for value in values:
                self.assertEqual(self.request({key: value})[1][key], value)

    def test_incompatible_crystal_requests_and_invalid_filters_are_rejected(self):
        base = {"birefringence": "uniaxial", "material": "calcite"}
        cases = [{"backend": "hip"}, {"precision": "float"}, {"device": "0"},
                 {"polarization": "off"}, {"mode": "normals"}, {"mode": "dolp"},
                 {"mode": "pathlength"}, {"mode": "leakage"}, {"mode": "docp"}]
        cases += [{"material": name} for name in viewer.ENUMS["material"]
                  if name not in viewer.UNIAXIAL_MATERIALS]
        for override in cases:
            with self.subTest(override=override):
                with self.assertRaises(ValueError):
                    self.request({**base, **override})
        for supplied in ({"polarization": "off", "source-polarizer": "0"},
                         {"source-polarizer": "30"}, {"source-polarizer": 0},
                         {"source-polarizer": None}, {"birefringence": "biaxial"},
                         {"optic-axis-yaw": float("nan")}, {"optic-axis-yaw": 3601},
                         {"optic-axis-elevation": 90.01}, {"optic-axis-elevation": -90.01},
                         {"optic-axis-elevation": "30"}, {"corner": 0.019}, {"corner": 0.451}):
            with self.subTest(supplied=supplied):
                with self.assertRaises(ValueError):
                    self.request(supplied)

    def test_crystal_command_preserves_filters_and_axis(self):
        supplied = {"cut": "asscher", "material": "calcite", "birefringence": "uniaxial",
                    "source-polarizer": "45", "analyzer": "135", "optic-axis-yaw": 31,
                    "optic-axis-elevation": -12, "backend": "cpu", "precision": "double"}
        parameters = self.request(supplied)[1]
        command = viewer.render_command("gemtrace", parameters, "crystal.png")
        for key, value in {**supplied, "corner": 0.30, "device": "auto"}.items():
            self.assertEqual(command[command.index("--" + key) + 1], str(parameters[key]))
        self.assertNotIn("--preview-spp", command)


class CaptureManager:
    """Capture API requests without starting a renderer or producing image results."""

    def __init__(self):
        self.calls = []

    def start(self, phase, parameters):
        self.calls.append((phase, parameters))
        return len(self.calls)


class QuietHandler(viewer.Handler):
    def log_message(self, *args):
        pass


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = viewer.ViewerServer(("127.0.0.1", 0), QuietHandler)
        cls.server.manager = CaptureManager()
        cls.server.token = "interface-test-token"
        cls.server.capabilities = {"hip_compiled": False, "devices": []}
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def call(self, method, path, payload=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            headers = {"Content-Type": "application/json", "X-GemTrace-Token": self.server.token}
            connection.request(method, path, body=None if payload is None else json.dumps(payload), headers=headers)
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def test_config_exposes_new_controls_and_preview_choices(self):
        status, report = self.call("GET", "/api/config")
        self.assertEqual(status, 200)
        self.assertEqual(report["version"], "0.5.1")
        self.assertEqual(report["defaults"]["preview-spp"], 64)
        self.assertEqual(report["options"]["preview-spp"], [24, 64, 128, 256])
        self.assertEqual(report["defaults"]["light-softness"], "auto")
        self.assertTrue(set(NEW_LIGHTS) <= set(report["options"]["light"]))
        self.assertEqual(report["defaults"]["birefringence"], "off")
        self.assertEqual(report["options"]["source-polarizer"], ["none", "0", "45", "90", "135"])
        self.assertEqual(report["cut_defaults"]["asscher"]["corner"], 0.30)
        self.assertEqual(set(report["uniaxial_materials"]), set(viewer.UNIAXIAL_MATERIALS))

    def test_preview_and_final_api_deliver_only_renderer_parameters(self):
        parameters = {"light": "stripboxes", "light-rotation": 30, "light-size": 1.4,
                      "light-fill": 0.5, "light-softness": 0.25, "preview-spp": 256, "spp": 1024}
        for phase, expected_samples in (("preview", 256), ("final", 1024)):
            with self.subTest(phase=phase):
                status, result = self.call("POST", "/api/render", {"phase": phase, "parameters": parameters})
                self.assertEqual(status, 202)
                self.assertEqual(result["phase"], phase)
                actual_phase, actual = self.server.manager.calls[-1]
                self.assertEqual(actual_phase, phase)
                self.assertEqual(actual["spp"], expected_samples)
                self.assertEqual(actual["light-softness"], 0.25)
                self.assertNotIn("preview-spp", actual)

    def test_invalid_lighting_and_unknown_parameters_do_not_start_jobs(self):
        for parameters in ({"light-size": 9}, {"light-softness": -1},
                           {"preview-spp": 100}, {"light-power": 2}):
            with self.subTest(parameters=parameters):
                count = len(self.server.manager.calls)
                status, report = self.call("POST", "/api/render", {"parameters": parameters})
                self.assertEqual(status, 400)
                self.assertIn("error", report)
                self.assertEqual(len(self.server.manager.calls), count)

    def test_crystal_api_accepts_supported_pair_and_rejects_gpu_or_unsupported_material(self):
        valid = {"cut": "trillion", "material": "quartz", "birefringence": "uniaxial",
                 "source-polarizer": "0", "analyzer": "90", "optic-axis-yaw": 45,
                 "optic-axis-elevation": 25, "light": "dark-field", "light-fill": 0}
        status, _ = self.call("POST", "/api/render", {"parameters": valid})
        self.assertEqual(status, 202)
        _, delivered = self.server.manager.calls[-1]
        self.assertEqual(delivered["source-polarizer"], "0")
        self.assertEqual(delivered["birefringence"], "uniaxial")
        self.assertEqual(delivered["corner"], 0.10)
        for override in ({"backend": "hip"}, {"precision": "float"}, {"material": "peridot"},
                         {"polarization": "off"}, {"optic-axis-elevation": 91}):
            with self.subTest(override=override):
                count = len(self.server.manager.calls)
                status, report = self.call("POST", "/api/render", {"parameters": {**valid, **override}})
                self.assertEqual(status, 400)
                self.assertIn("error", report)
                self.assertEqual(len(self.server.manager.calls), count)


class ControlMarkup(HTMLParser):
    """Read actual menu/field attributes for catalog and JavaScript contract checks."""

    def __init__(self, html):
        super().__init__()
        self.controls = {}
        self.select = None
        self.option = None
        self.feed(html)

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if "id" in attrs:
            identifier = attrs["id"]
            if identifier in self.controls:
                raise AssertionError("Duplicate HTML id: " + identifier)
            self.controls[identifier] = {"value": attrs.get("value", ""), "type": attrs.get("type", tag),
                                         "checked": "checked" in attrs, "hidden": "hidden" in attrs,
                                         "disabled": "disabled" in attrs, "options": []}
        if tag == "select":
            self.select = self.controls[attrs["id"]]
        elif tag == "option" and self.select is not None:
            self.option = {"value": attrs["value"], "textContent": "", "disabled": "disabled" in attrs}
            self.select["options"].append(self.option)
            if len(self.select["options"]) == 1 or "selected" in attrs:
                self.select["value"] = attrs["value"]

    def handle_data(self, data):
        if self.option is not None:
            self.option["textContent"] += data

    def handle_endtag(self, tag):
        if tag == "option":
            self.option = None
        elif tag == "select":
            self.select = None


class UiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = viewer.HTML.read_text(encoding="utf-8")
        cls.controls = ControlMarkup(cls.html).controls

    def test_html_catalog_matches_server_and_version(self):
        self.assertIn("v0.5.1", self.html)
        for name, values in viewer.ENUMS.items():
            if name == "polarization":
                continue
            with self.subTest(menu=name):
                self.assertEqual([option["value"] for option in self.controls[name]["options"]], values)
        for name in ("corner", "optic-axis-yaw", "optic-axis-elevation", "filters-parallel", "filters-crossed"):
            self.assertIn(name, self.controls)

    def run_js(self, assertions):
        node = shutil.which("node")
        if node is None:
            self.skipTest("Node is optional; install it to execute viewer JavaScript state checks.")
        script = re.search(r"<script>(.*?)</script>", self.html, re.S).group(1)
        harness = r'''
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const data=JSON.parse(fs.readFileSync(0,"utf8")),controls=data.controls;
for(const element of Object.values(controls)){
    element.style={};element.classList={add(){},remove(){},toggle(){}};element.listeners={};
    element.addEventListener=(type,callback)=>(element.listeners[type]??=[]).push(callback);
    element.appendChild=option=>element.options.push(option);element.reportValidity=()=>true;
    element.setPointerCapture=()=>{};
    Object.defineProperty(element,"selectedOptions",{get(){return element.options.filter(o=>o.value===String(element.value))}});
}
const context=vm.createContext({assert,controls,config:data.config,document:{
    getElementById(id){assert.ok(controls[id],"Missing control: "+id);return controls[id]},
    querySelectorAll(selector){return selector==="input[type=number]"?Object.values(controls).filter(e=>e.type==="number"):[]},
    createElement(){return {value:"",textContent:"",disabled:false}}
},fetch(){return new Promise(()=>{})},setTimeout(){return 0},clearTimeout(){}});
vm.runInContext(data.script,context,{filename:"viewer.html"});
vm.runInContext(`
defaults=config.defaults;cutDefaults=config.cut_defaults;uniaxialMaterials=new Set(config.uniaxial_materials);
for(const [key,value] of Object.entries(defaults))if(controls[key])controls[key].value=String(value);
$("polarization").checked=true;$("dispersion").checked=true;$("resolution").value="768";
$("light-softness-mode").value="auto";
configureCompute({hip_compiled:true,devices:[{id:0,name:"test device",integrated:false,pci_bus_id:"0000:03:00.0"}]});
synchronizePhysics();describe();
function option(id,value){return $(id).options.find(x=>x.value===value)}
function change(id,value){$(id).value=value;synchronizePhysics(id);synchronizeCompute();describe()}
`,context);
vm.runInContext(data.assertions,context,{filename:"viewer-state-checks"});
console.log("Viewer JavaScript contract passed");
'''
        payload = {"controls": self.controls, "script": script, "assertions": assertions,
                   "config": {"defaults": {**viewer.DEFAULTS, **viewer.VIEWER_DEFAULTS},
                              "cut_defaults": viewer.CUT_DEFAULTS, "uniaxial_materials": viewer.UNIAXIAL_MATERIALS}}
        result = subprocess.run([node, "-e", harness], input=json.dumps(payload), text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_javascript_crystal_activation_and_polarization_shutdown(self):
        self.run_js(r'''
assert.equal($("optic-axis-fields").hidden,true);
assert.equal(option("backend","hip").disabled,false);
change("material","calcite");$("backend").value="hip";$("precision").value="float";
$("device").value="0";$("mode").value="dolp";$("polarization").checked=false;
change("birefringence","uniaxial");
assert.equal($("backend").value,"cpu");assert.equal($("precision").value,"double");
assert.equal($("device").value,"auto");assert.equal($("device").disabled,true);
assert.equal($("mode").value,"beauty");assert.equal($("polarization").checked,true);
assert.equal(option("backend","hip").disabled,true);assert.equal(option("precision","float").disabled,true);
assert.equal(option("mode","dolp").disabled,true);assert.equal($("optic-axis-fields").hidden,false);
assert.equal($("optic-axis-yaw").disabled,false);assert.equal($("threads").disabled,false);
change("backend","auto");change("precision","auto");assert.equal($("threads").disabled,false);
change("source-polarizer","45");change("analyzer","135");
$("polarization").checked=false;synchronizePhysics("polarization");synchronizeCompute();describe();
assert.equal($("source-polarizer").value,"none");assert.equal($("analyzer").value,"none");
assert.equal($("birefringence").value,"off");assert.equal($("polarization").checked,false);
assert.equal($("optic-axis-fields").hidden,true);assert.equal(option("backend","hip").disabled,false);
assert.equal(option("precision","float").disabled,false);assert.equal(option("mode","dolp").disabled,false);
change("birefringence","uniaxial");change("material","peridot");
assert.equal($("birefringence").value,"off");assert.equal(option("birefringence","uniaxial").disabled,true);
assert.match($("crystal-description").textContent,/biaxial/);
''')

    def test_javascript_filter_pair_and_source_diagnostic_contract(self):
        self.run_js(r'''
$("polarization").checked=false;change("mode","normals");change("source-polarizer","45");
assert.equal($("polarization").checked,true);assert.equal($("mode").value,"normals");
change("analyzer","90");assert.equal($("mode").value,"beauty");
setFilterPair(false);assert.equal($("analyzer").value,"45");
setFilterPair(true);assert.equal($("analyzer").value,"135");
change("source-polarizer","none");setFilterPair(true);
assert.equal($("source-polarizer").value,"0");assert.equal($("analyzer").value,"90");
change("mode","dolp");assert.equal($("analyzer").value,"none");
assert.equal($("source-polarizer").value,"0");assert.equal($("polarization").checked,true);
''')

    def test_javascript_cut_reset_and_darkfield_controls(self):
        self.run_js(r'''
$("diameter").value="7.1";
for(const [style,expected] of Object.entries(cutDefaults)){
    $("cut").value=style;
    for(const listener of $("cut").listeners.change)listener({target:{id:"cut"}});
    for(const [key,value] of Object.entries(expected))assert.equal(Number($(key).value),value,style+" "+key);
    assert.equal($("diameter").value,"7.1");
    assert.equal($("ratio").disabled,["round","old-european","asscher"].includes(style));
    assert.equal($("corner").disabled,!["emerald","radiant","asscher","trillion"].includes(style));
}
change("light","dark-field");assert.equal($("light-rotation").disabled,true);
assert.equal($("light-size").disabled,false);assert.match($("light-controls-note").textContent,/35°/);
change("light","soft-window");assert.equal($("light-rotation").disabled,false);
assert.equal(params()["preview-spp"],64);assert.equal(params().spp,512);
assert.equal(params().birefringence,"off");assert.equal(params()["source-polarizer"],"none");
''')


class CliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if BINARY is None:
            raise unittest.SkipTest("Pass --binary to include real renderer integration tests.")
        if not BINARY.is_file():
            raise AssertionError(f"Renderer not found: {BINARY}")

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="gemtrace-interface-")
        self.directory = Path(self.temporary.name)
        self.render_number = 0

    def tearDown(self):
        self.temporary.cleanup()

    def cli(self, *arguments):
        return subprocess.run([str(BINARY), *map(str, arguments)], cwd=ROOT, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20, check=False)

    def render(self, *arguments):
        self.render_number += 1
        output = self.directory / f"render-{self.render_number}.png"
        result = self.cli("render", "--width", "8", "--height", "8", "--spp", "8", "--threads", "1",
                          "--backend", "cpu", "--output", output, *arguments)
        return result, output.with_suffix(".json")

    def test_version_help_and_device_report_are_050(self):
        version = self.cli("--version")
        self.assertEqual(version.returncode, 0, version.stderr)
        self.assertEqual(version.stdout.strip(), "GemTrace 0.5.1")
        help_text = self.cli("--help")
        self.assertEqual(help_text.returncode, 0, help_text.stderr)
        self.assertIn("GemTrace 0.5.1", help_text.stdout)
        for flag in ("--light-rotation", "--light-size", "--light-fill", "--light-softness",
                     "--source-polarizer", "--birefringence", "--optic-axis-yaw", "--optic-axis-elevation", "--corner"):
            self.assertIn(flag, help_text.stdout)
        for light in NEW_LIGHTS:
            self.assertIn(light, help_text.stdout)
        device_path = self.directory / "devices.json"
        devices = self.cli("devices", "--output", device_path)
        self.assertEqual(devices.returncode, 0, devices.stderr)
        self.assertEqual(json.loads(device_path.read_text())["version"], "0.5.1")

    def test_cli_default_preserves_classic_studio_and_requested_auto(self):
        result, path = self.render()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(path.read_text())
        self.assertEqual(report["version"], "0.5.1")
        settings = report["render"]
        self.assertEqual(settings["light"], "studio")
        self.assertEqual(settings["background"], "dark")
        self.assertEqual(settings["light_rotation_deg"], 0)
        self.assertEqual(settings["light_size"], 1)
        self.assertEqual(settings["light_fill"], 1)
        self.assertEqual(settings["light_softness"], "auto")
        self.assertIsNone(settings["source_polarizer"])
        self.assertEqual(settings["birefringence"], "off")
        self.assertEqual(settings["optic_axis_elevation_deg"], 90)

    def test_new_rigs_render_with_reproducible_requested_controls(self):
        for light in NEW_LIGHTS:
            with self.subTest(light=light):
                result, path = self.render("--light", light, "--background", "light", "--light-rotation", "37.5",
                                           "--light-size", "1.5", "--light-fill", "0.4", "--light-softness", "0.3")
                self.assertEqual(result.returncode, 0, result.stderr)
                report = json.loads(path.read_text())
                settings = report["render"]
                self.assertEqual(settings["light"], light)
                self.assertEqual(settings["light_rotation_deg"], 37.5)
                self.assertEqual(settings["light_size"], 1.5)
                self.assertEqual(settings["light_fill"], 0.4)
                self.assertEqual(settings["light_softness"], 0.3)
                self.assertEqual(settings["illuminant"].lower(), "d65")
                self.assertEqual(report["illumination"]["requested"], "auto")

    def test_auto_softness_reaches_internal_sentinel_and_numeric_limits_are_valid(self):
        for rotation, size, fill, softness in ((-3600, 0.25, 0, "auto"), (3600, 4, 4, 1), (0, 1, 1, 0)):
            with self.subTest(softness=softness):
                result, path = self.render("--light", "soft-window", "--light-rotation", rotation,
                                           "--light-size", size, "--light-fill", fill, "--light-softness", softness)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(path.read_text())["render"]["light_softness"], softness)

    def test_invalid_controls_unknown_and_viewer_only_flags_fail(self):
        cases = (("light", "soft_window"), ("light-rotation", "3600.01"),
                 ("light-rotation", "-3600.01"), ("light-size", "0.24"), ("light-size", "4.01"),
                 ("light-fill", "-0.01"), ("light-fill", "4.01"),
                 ("light-softness", "-1"), ("light-softness", "1.01"), ("light-softness", "Auto"),
                 ("light-softness", "nan"), ("light-size", "inf"),
                 ("light-rotation-deg", "90"), ("preview-spp", "64"))
        for key, value in cases:
            with self.subTest(key=key, value=value):
                result, path = self.render("--" + key, value)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(path.exists())
                self.assertTrue(result.stderr.strip())
        repeated, _ = self.render("--light-size", "1", "--light-size", "2")
        self.assertNotEqual(repeated.returncode, 0)
        self.assertIn("Repeated option", repeated.stderr)

    def test_viewer_material_and_crystal_support_catalog_matches_executable(self):
        result = self.cli("materials")
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = [line.split() for line in result.stdout.splitlines()[1:] if line.strip()]
        self.assertEqual([row[0] for row in rows], viewer.ENUMS["material"])
        self.assertEqual({row[0] for row in rows if row[4] == "yes"}, set(viewer.UNIAXIAL_MATERIALS))

    def test_all_viewer_cut_defaults_match_real_cli_geometry(self):
        keys = {"ratio": "length_ratio", "table": "table_ratio", "crown": "crown_angle_deg",
                "pavilion": "pavilion_angle_deg", "girdle": "girdle_ratio",
                "culet": "culet_ratio", "corner": "corner_ratio"}
        for cut, expected in viewer.CUT_DEFAULTS.items():
            with self.subTest(cut=cut):
                result, path = self.render("--cut", cut, "--mode", "normals")
                self.assertEqual(result.returncode, 0, result.stderr)
                report = json.loads(path.read_text())
                self.assertTrue(report["geometry"]["watertight"])
                self.assertTrue(report["geometry"]["convex"])
                for key, field in keys.items():
                    self.assertAlmostEqual(report["cut_parameters"][field], expected[key], places=10)

    def test_viewer_generated_crystal_command_renders_and_records_controls(self):
        _, parameters = viewer.validate_request({"phase": "final", "parameters": {
            "cut": "trillion", "material": "quartz", "birefringence": "uniaxial",
            "source-polarizer": "45", "analyzer": "135", "optic-axis-yaw": 37,
            "optic-axis-elevation": 22, "backend": "auto", "precision": "auto",
            "light": "dark-field", "light-fill": 0, "width": 128, "height": 128, "spp": 1, "threads": 1,
        }})
        output = self.directory / "viewer-crystal.png"
        result = subprocess.run(viewer.render_command(BINARY, parameters, output), cwd=ROOT, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(output.is_file())
        report = json.loads(output.with_suffix(".json").read_text())
        settings = report["render"]
        self.assertEqual(settings["birefringence"], "uniaxial")
        self.assertEqual((settings["source_polarizer"], settings["analyzer"]), (45, 135))
        self.assertEqual((settings["optic_axis_yaw_deg"], settings["optic_axis_elevation_deg"]), (37, 22))
        self.assertEqual((settings["backend_requested"], settings["precision_requested"]), ("auto", "auto"))
        self.assertEqual((report["compute"]["backend"], report["compute"]["precision"]), ("cpu", "double"))
        self.assertEqual(report["statistics"]["paths"], 128 * 128)
        self.assertGreater(report["statistics"]["primary_hits"], 0)
        self.assertEqual(report["statistics"]["medium_errors"], 0)
        self.assertGreater(report["statistics"]["crystal_ordinary_segments"], 0)
        self.assertGreater(report["statistics"]["crystal_extraordinary_segments"], 0)
        self.assertEqual(settings["light"], "dark-field")
        self.assertEqual(report["cut_parameters"]["corner_ratio"], 0.10)

    def test_cli_rejects_incompatible_crystal_or_source_filter_requests(self):
        for arguments in (("--source-polarizer", "0", "--polarization", "off"),
                          ("--source-polarizer", "nan"), ("--birefringence", "biaxial"),
                          ("--birefringence", "uniaxial", "--material", "diamond"),
                          ("--birefringence", "uniaxial", "--material", "quartz", "--precision", "float"),
                          ("--birefringence", "uniaxial", "--material", "quartz", "--mode", "dolp"),
                          ("--birefringence", "uniaxial", "--material", "quartz", "--polarization", "off"),
                          ("--optic-axis-elevation", "91")):
            with self.subTest(arguments=arguments):
                result, path = self.render(*arguments)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(path.exists())
                self.assertTrue(result.stderr.strip())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--binary", type=Path)
    args, remaining = parser.parse_known_args()
    BINARY = args.binary.expanduser().resolve() if args.binary else None
    unittest.main(argv=[sys.argv[0], *remaining], verbosity=2)
