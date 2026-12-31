#!/usr/bin/env python3
"""Viewer request, HTTP and CLI contracts; optional Node checks exercise UI state.

Run request/API tests with: python3 tests/test_viewer.py
Include real renderer integration with: python3 tests/test_viewer.py --binary build/gemtrace
"""

from __future__ import annotations

import argparse
import copy
import csv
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
sys.path.insert(0,str(ROOT / "tools"))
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

    def test_diamond_fluorescence_controls_and_validation(self):
        self.assertEqual(self.request()[1]["fluorescence"], "off")
        for mat in ("diamond", "yellow-diamond", "blue-diamond"):
            controls = {"material": mat, "fluorescence": "n3", "uv-power": .4,
                        "visible-scale": 0, "quenching": .25, "quantum-yield": .9,
                        "n3-absorption": .3, "uv-loss": .2, "visible-extinction": .01}
            _, request = self.request(controls)
            for phase in ("analyze", "optimize"):
                _, study = viewer.validate_study(phase, {"parameters": controls})
                for key, value in controls.items():
                    self.assertEqual((request[key], study[key]), (value, value))
        for bad in ({"fluorescence": "blue"}, {"material": "moissanite"}, {"mode": "leakage"},
                    {"quenching": True}, {"quenching": 1.01}, {"quantum-yield": -.1},
                    {"uv-power": float("nan")}, {"uv-power": 11}, {"uv-loss": -2},
                    {"n3-absorption": 101}, {"visible-scale": 2}, {"visible-extinction": -1}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.request({"fluorescence": "n3", **bad})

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

    def test_pleochroism_presets_and_invalid_combinations(self):
        for name in viewer.pleochroism.PROFILES:
            self.assertIn(name, viewer.START_PRESETS)
            self.assertEqual(self.request({"material": name})[1]["birefringence"], "uniaxial")
            values = viewer.starting_view(name)["values"]
            del values["resolution"]
            params = self.request(values)[1]
            self.assertEqual(params["material"], name)
            self.assertEqual(params["pleochroism"], "auto")
            self.assertEqual(params["optic-axis-yaw"], 90)
            self.assertEqual(params["analyzer"], "0")
            for invalid in ({"backend": "hip"}, {"device": "1"}, {"precision": "float"},
                            {"mode": "normals"}, {"polarization": "off"}, {"pleochroism": 0},
                            {"birefringence": "off", "pleochroism": "on"}):
                with self.assertRaises(ValueError):
                    self.request({"material": name, **invalid})
        with self.assertRaises(ValueError):
            self.request({"material": "quartz", "birefringence": "uniaxial", "pleochroism": "on"})

    def test_trans_sapphire_preset(self):
        values = viewer.starting_view("trans-sapphire")["values"]
        del values["resolution"]
        parameters = self.request(values)[1]
        self.assertEqual(parameters["birefringence"], "uniaxial")
        self.assertEqual(parameters["material"], "pink-sapphire")
        cmd = viewer.render_command("gemtrace", parameters, "sapphire.png")
        for key, value in (("zoning", "trans"), ("silk", "0.24"), ("background", "backlit")):
            self.assertEqual(cmd[cmd.index("--" + key) + 1], value)
        for change in ({"silk": -1}, {"silk": 3.1}, {"zoning": "bad"}, {"material": "tourmaline"},
                       {"birefringence": "off"}, {"backend": "hip"}):
            with self.assertRaises(ValueError):
                self.request({**values, **change})
        for key in ("analyze", "optimize", "maps"):
            with self.assertRaisesRegex(ValueError, "illustrative sapphire"):
                viewer.validate_study(key, {"parameters": values})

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
        self.assertEqual(report["version"], "0.29.0")
        self.assertEqual(report["defaults"]["preview-spp"], 64)
        self.assertEqual(report["options"]["preview-spp"], [24, 64, 128, 256])
        self.assertEqual(report["defaults"]["light-softness"], "auto")
        self.assertTrue(set(NEW_LIGHTS) <= set(report["options"]["light"]))
        self.assertEqual(report["defaults"]["birefringence"], "off")
        self.assertEqual(report["options"]["source-polarizer"], ["none", "0", "45", "90", "135"])
        self.assertEqual(report["cut_defaults"]["asscher"]["corner"], 0.30)
        self.assertEqual(set(report["uniaxial_materials"]), set(viewer.UNIAXIAL_MATERIALS))

    def test_studies_override_render_sampling_and_keep_validated_physics(self):
        params = {"cut": "emerald", "material": "sapphire", "birefringence": "uniaxial",
                  "elevation": 39, "width": 1024, "preview-spp": 256, "analyzer": "45"}
        for name, quality, camera, side, spp, elevation in (
            ("analyze", "quick", "current", 48, 32, 39),
            ("analyze", "fine", "face", 160, 192, 89.9),
            ("optimize", "standard", "face", 40, 32, 89.9),
            ("optimize", "fine", "current", 64, 96, 39),
        ):
            with self.subTest(name=name, quality=quality):
                controls = {"quality": quality, "camera": camera, "turn": 12, "probe-nm": 450}
                status, reply = self.call("POST", "/api/" + name, {"parameters": params, "study": controls})
                self.assertEqual(status, 202, reply)
                phase, actual = self.server.manager.calls[-1]
                self.assertEqual(phase, name)
                self.assertEqual((actual["width"], actual["height"], actual["spp"]), (side, side, spp))
                self.assertEqual((actual["elevation"], actual["mode"]), (elevation, "beauty"))
                self.assertGreaterEqual(actual["max-depth"], 192)
                self.assertEqual((actual["birefringence"], actual["analyzer"]), ("uniaxial", "45"))
                self.assertEqual((actual["table"], actual["probe-nm"], actual["turn"]), (.64, 450, 12))
                self.assertFalse({"quality", "camera", "preview-spp"} & set(actual))

    def test_gia_proportions(self):
        stones = viewer.paper_stones()
        self.assertEqual(len(stones), 28)
        self.assertEqual(sum("spot_s" in stone for stone in stones.values()), 10)
        for stone in stones.values():
            parameters = {k.replace("_", "-"): stone[k] / 100 for k in ("table", "girdle", "culet", "lower_half")}
            parameters.update({k: stone[k] for k in ("crown", "pavilion")})
            study = {"profile": "gia", "star": stone["star"] / 100}
            self.assertEqual(self.call("POST", "/api/literature", {"parameters": parameters, "study": study})[0], 202)

    def test_paper_study_settings(self):
        status, _ = self.call("POST", "/api/literature", {"parameters": {"cut": "old-european"},
                              "study": {"profile": "native", "frames": 7, "axes": 2, "width": 256}})
        self.assertEqual(status, 202)
        name, opts = self.server.manager.calls[-1]
        self.assertEqual(name, "literature")
        self.assertEqual(opts["lower-half"], .54)
        self.assertFalse(set(opts) & {"backend", "light", "spp", "star", "observer"})
        for key in viewer.PAPER_PRESETS:
            self.assertEqual(viewer.starting_view(key)["preset"], key)

    def test_paper_study_rejects_incompatible_inputs(self):
        for params in ({"material": "ruby"}, {"cut": "pear"}, {"fluorescence": "n3"}, {"diameter": 35}):
            self.assertEqual(self.call("POST", "/api/literature", {"parameters": params})[0], 400)
        for study in ({"profile": "bad"}, {"star": .50}, {"frames": 2}, {"frames": 1, "axes": 2},
                      {"axes": True}, {"width": 4000}, {"profile": "gia", "star": .99},
                      {"lower-reference": "vertex"}, {"lower-reference": "rim"},
                      {"spread-model": "unknown"}, {"pupil-samples": -1}, {"lens-mm": 35},
                      {"pupil-samples": 16, "lens-mm": 0}, {"pupil-samples": True},
                      {"tilt": 0}, {"samples": 1}, {"output": "oops.json"}):
            self.assertEqual(self.call("POST", "/api/literature", {"study": study})[0], 400)

    def test_study_map_api_and_dense_grids(self):
        settings = {"size": 1024, "probe-grid": 8, "probe-nm": 450}
        status, _ = self.call("POST", "/api/maps", {"parameters": {"spp": 512, "backend": "hip",
                                "elevation": -22, "yaw": 33}, "study": settings})
        self.assertEqual(status, 202)
        name, opts = self.server.manager.calls[-1]
        self.assertEqual((name, opts["width"], opts["height"], opts["elevation"]), ("maps", 1024, 1024, -22))
        self.assertFalse(set(opts) & {"spp", "light", "seed", "backend", "analyzer"})
        self.assertEqual(opts["probe-grid"], 8)
        for name, study in (("maps", {"size": 2049}), ("maps", {"size": True}),
                            ("maps", {"probe-grid": True}), ("maps", {"probe-grid": 3}),
                            ("maps", {"probe-nm": 950}), ("maps", {"output": "test"}),
                            ("optimize", {"probe-grid": 8, "confirm": 1}),
                            ("analyze", {"probe-grid": 16})):
            self.assertEqual(self.call("POST", "/api/"+name, {"study": study})[0], 400)

    def test_shape_controls_and_constraint_api(self):
        params = {"cut": "old-european", "culet": .06, "lower-half": .50}
        _, params_ref = viewer.validate_study("analyze", {"study": {"quality": "reference"}})
        self.assertEqual((params_ref["width"], params_ref["spp"]), (256, 512))
        with self.assertRaises(ValueError):
            viewer.validate_study("optimize", {"study": {"quality": "reference"}})
        for phase in ("analyze", "maps", "optimize"):
            study = {} if phase != "optimize" else {"culet-span": .04, "lower-half-span": .1,
                                                     "max-extinction": .02, "max-window": .01}
            _, p = viewer.validate_study(phase, {"parameters": params, "study": study})
            self.assertEqual((p["culet"], p["lower-half"]), (.06, .5))
            for key, value in study.items():
                self.assertEqual(p[key], value)
        for key, bad in [("max-window", 1.01), ("max-extinction", -1), ("max-window", True),
                         ("culet-span", .07), ("lower-half-span", .3), ("lower-half-span", -1)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                viewer.validate_study("optimize", {"parameters": params, "study": {key: bad}})
        for style in ("emerald", "baguette", "asscher", "trillion"):
            with self.subTest(style=style):
                _, opts = viewer.validate_study("maps", {"parameters": {"cut": style}})
                self.assertNotIn("lower-half", opts)
                with self.assertRaises(ValueError):
                    viewer.validate_study("optimize", {"parameters": {"cut": style},
                                                       "study": {"lower-half-span": .1}})
                with self.assertRaises(ValueError):
                    viewer.validate_request({"phase": "final", "parameters": {**params, "cut": style}})

    def test_glow_objectives_and_presets(self):
        for name in viewer.START_PRESETS:
            self.assertEqual(viewer.starting_view(name)["preset"], name)
        study = {"objective": "lift", "max-contrast-loss": .08}
        emit = {"fluorescence": "n3", "uv-power": .4}
        for invalid in ({"fluorescence": "off"}, {"uv-power": 0}, {"n3-absorption": 0},
                        {"quenching": 1}, {"quantum-yield": 0}):
            self.assertEqual(self.call("POST", "/api/optimize",
                              {"parameters": {**emit, **invalid}, "study": study})[0], 400)
        for opts in (study, {"objective": "glow"}, {"objective": "custom", "weights": [1]*12}):
            self.assertEqual(self.call("POST", "/api/optimize", {"parameters": emit, "study": opts})[0], 202)
        for loss in (-.01, 1.1, True):
            with self.assertRaises(ValueError):
                viewer.validate_study("optimize", {"parameters": emit, "study": {"max-contrast-loss": loss}})

    def test_custom_weights_become_one_argument(self):
        study = {"objective": "custom", "weights": list(range(10)), "steps": 5.0, "confirm": 1.0}
        status, _ = self.call("POST", "/api/optimize", {"study": study})
        self.assertEqual(status, 202)
        name, params = self.server.manager.calls[-1]
        command = viewer.study_command("gemtrace", name, params, "out.json")
        self.assertEqual(command[command.index("--weights") + 1], "0,1,2,3,4,5,6,7,8,9")
        self.assertEqual(command[command.index("--steps") + 1], "5")
        self.assertEqual(command[command.index("--confirm") + 1], "1")
        self.assertNotIn("--objective", command)

    def test_return_constraint_and_objective_at_http_boundary(self):
        for floor in (0, .65125, 1):
            for objective in ("fire", "balanced", "custom"):
                study = {"objective": objective, "min-return": floor}
                if objective == "custom":
                    study["weights"] = [1] * 10
                status, body = self.call("POST", "/api/optimize", {"study": study})
                self.assertEqual(status, 202, body)
                phase, params = self.server.manager.calls[-1]
                self.assertEqual(params["min-return"], floor)
                command = viewer.study_command("gemtrace", phase, params, "search.json")
                self.assertEqual(float(command[command.index("--min-return") + 1]), floor)
                if objective != "custom":
                    self.assertEqual(params["objective"], objective)
        for value in (-.01, 65, 1.1, True, "0.5", None, [], float("nan"), float("inf")):
            count = len(self.server.manager.calls)
            status, _ = self.call("POST", "/api/optimize", {"study": {"min-return": value}})
            self.assertEqual(status, 400, value)
            self.assertEqual(len(self.server.manager.calls), count)
        status, _ = self.call("POST", "/api/analyze", {"study": {"min-return": 0}})
        self.assertEqual(status, 400)

    def test_invalid_studies_do_not_start_jobs(self):
        n = len(self.server.manager.calls)
        for name, variants in [
            ("analyze", ({"steps": 5}, {"camera": "side"}, {"quality": "huge"}, {"turn": -1},
                         {"probe-nm": 0}, {"tilt": 90}, {"output": "elsewhere.json"}, [])),
            ("optimize", ({"steps": 4}, {"confirm": 1.2}, {"table-span": .6}, {"crown-span": -1},
                          {"min-carat": True}, {"objective": "typo"}, {"weights": [1] * 10},
                          {"objective": "custom", "weights": [0] * 10},
                          {"objective": "custom", "weights": [1] * 9 + [False]},
                          {"objective": "custom", "weights": [1, 2]},
                          {"table-span": 0, "crown-span": 0, "pavilion-span": 0})),
        ]:
            for study in variants:
                with self.subTest(study=study):
                    status, info = self.call("POST", "/api/" + name, {"study": study})
                    self.assertEqual(status, 400)
                    self.assertIn("error", info)
        self.assertEqual(len(self.server.manager.calls), n)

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
        self.assertIn("v0.29.0", self.html)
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

    def test_javascript_return_percent_and_stale_controls(self):
        self.run_js(r"""
workspace="optimize";
$("objective").value="fire";
$("min-return").value="65.25";
describeSearch();
assert.equal(studyRequest().study["min-return"],0.6525);
assert.equal(studyRequest().study.objective,"fire");
assert.equal($("fire-warning").hidden,true);
const original=signature(studyRequest());
$("min-return").value="0";
assert.notEqual(signature(studyRequest()),original);
$("dispersion").checked=false;
describeSearch();
assert.equal($("fire-warning").hidden,false);
workspace="analyze";
assert.equal("min-return" in studyRequest().study,false);
""")

    def test_javascript_fluorescence_state_and_presets(self):
        self.run_js(r"""
assert.equal($("uv-fields").hidden,true);
change("fluorescence","n3");
assert.equal($("uv-fields").hidden,false);
$("uv-only").listeners.click[0]();
assert.equal(params()["visible-scale"],0);
assert.equal(params()["uv-power"],1);
$("uv-cut").listeners.click[0]();
assert.equal(params()["uv-power"],0);
assert.equal(params()["visible-scale"],1);
$("uv-mixed").listeners.click[0]();
assert.equal(params()["uv-power"],.15);
change("quenching","1");
assert.match($("uv-note").textContent,/extinguished/);
change("material","blue-diamond");
assert.equal(studyRequest().parameters.fluorescence,"n3");
change("material","zircon");
assert.equal($("fluorescence").disabled,true);
assert.equal(params().fluorescence,"off");
assert.equal(params()["quenching"],0);
change("material","diamond");change("fluorescence","n3");change("mode","normals");
assert.equal(params().fluorescence,"off");
assert.equal($("uv-power").disabled,true);
""")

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

    def study(self, name, *extra, output="result.json", spp=8):
        path = self.directory / output
        command = (name, "--width", 16, "--spp", spp, "--backend", "cpu", "--threads", 2,
                   "--output", path, *extra)
        result = self.cli(*command)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(path.read_text())

    def test_four_objective_contract(self):
        options = {"objective": "multi", "frames": 3, "wlr-samples": 2048, "dispersion-width": 32,
                   "min-wlr": .20, "min-dispersion": .10}
        data = {"study": options, "parameters": {"cut": "round", "material": "diamond"}}
        _, p = viewer.validate_study("optimize", data)
        self.assertEqual((p["objective"], p["min-wlr"], p["dispersion-width"]), ("multi", .2, 32))
        for change in ({"frames": 1}, {"min-wlr": -1}, {"min-dispersion": 2}, {"tilt": 31},
                       {"wlr-samples": 257}, {"dispersion-width": 514}, {"dispersion-width": 32.5}):
            with self.assertRaises(ValueError):
                viewer.validate_study("optimize",{**data, "study": {**options, **change}})
        for change in ({"material":"ruby"}, {"diameter":26}, {"cut":"emerald"}, {"dispersion-scale":0}):
            with self.assertRaises(ValueError):
                viewer.validate_study("optimize",{**data,"parameters":{**data["parameters"],**change}})
        for key in ("wlr", "dispersion"):
            viewer.validate_study("optimize", {**data, "study":{"objective":key}})
        viewer.validate_study("optimize", {**data,"study":{"objective":"custom","weights":[0]*13+[1,1]}})
        _, p = viewer.validate_study("analyze", {**data,"study":{"optics":True}})
        self.assertEqual(p["optics"],"on")
        with self.assertRaises(ValueError):
            viewer.validate_study("analyze", {**data,"study":{"optics":"false"}})

    def test_optical_measurement_parity(self):
        opts = ("--cut","round","--elevation","89.9","--frames","3","--axes","2","--turn","0",
                "--lights","studio,office","--wlr-samples","2048","--dispersion-width","32")
        r = self.study("optimize",*opts,"--objective","multi","--table-span","0","--crown-span","0",
                       "--confirm","1","--risk",".25")["optimization"]
        self.assertEqual(len(r["candidates"]),3)
        main = r["candidates"][0]["metrics"]["optics"]
        self.assertEqual(len(main["views"]),6)
        self.assertEqual(main,self.study("analyze",*opts,"--optics","on")["performance"]["optics"])
        path = self.directory/"four.csv"
        viewer.write_candidates(path,r)
        import csv
        with path.open() as stream:
            row = next(csv.DictReader(stream))
        self.assertEqual(float(row["wlr"]),main["wlr"])
        self.assertEqual(float(row["confirmed_width"]),64)
        self.assertIn("confirmed_pareto",row)
        for flags in (("--optics","on","--cut","emerald"),("--wlr-samples","2048"),
                      ("--optics","on","--material","ruby"),("--optics","on","--dispersion-scale","0")):
            self.assertNotEqual(self.cli("analyze",*flags,"--output",self.directory/"bad.json").returncode,0)

    def test_angular_study_contract(self):
        values = {"parameters": {"observer": 15, "observer-opacity": .75},
                  "study": {"frames": 5, "axes": 2, "quality": "quick", "risk": .25, "limit-scope": "worst",
                            "lights": "studio,office", "objective": "custom", "weights": [0]*12+[1]}}
        _, opts = viewer.validate_study("optimize", values)
        self.assertEqual((opts["width"], opts["elevation"], opts["observer"]), (20, 89.9, 15))
        self.assertEqual(opts["weights"].split(","), ["0"]*12+["1"])
        for bad in ({"frames": 4}, {"frames": 35}, {"frames": True}, {"axes": 1.1}, {"axes": 3},
                    {"tilt": .1}, {"lights": "studio,studio"}, {"lights": "studio,"}, {"lights": ["studio"]},
                    {"camera": "current"}, {"risk": 2}, {"limit-scope": "maybe"}, {"tolerance-angle": .5}):
            with self.assertRaises(ValueError):
                viewer.validate_study("optimize", {**values, "study": {**values["study"], **bad}})
        for bad in ({"fov": 4}, {"fov": 121}, {"fov": False}):
            with self.assertRaises(ValueError):
                viewer.validate_study("maps", {"study": bad})

    def test_rocking_tolerance_and_diagram(self):
        import math
        from xml.etree import ElementTree
        report = self.study("analyze", "--frames", 3, "--axes", 2, "--lights", "studio,soft-window",
                            "--observer", 14, "--observer-opacity", .5, "--turn", 0, "--culet", 0,
                            "--tolerance-angle", .2, "--tolerance-ratio", .005)
        m = report["performance"]
        r = m["rocking"]
        self.assertEqual((len(r["panes"]), r["transitions"]), (12, 8))
        self.assertAlmostEqual(sum(x["fire"] for x in r["panes"])/12, m["fire"])
        self.assertEqual(sum("motion" in p for p in r["panes"]), 8)
        self.assertEqual(len(list(self.directory.glob("result-pane-*.png"))), 24)
        self.assertEqual(report["render"]["observer_opacity"], .5)
        cases = report["tolerance"]["cases"]
        self.assertEqual(len(cases), 12)
        self.assertEqual([(c["parameter"], c["delta"]) for c in cases if "invalid" in c], [("culet", -.005)])
        self.assertEqual(report["tolerance"]["extra_paths"], m["paths"]*11)
        root = ElementTree.parse(self.directory / "result.svg").getroot()
        self.assertTrue(root.findall(".//{http://www.w3.org/2000/svg}polygon"))
        with (self.directory / "result-facets.csv").open() as f:
            planes = list(csv.DictReader(f))
        self.assertEqual(len(planes), report["geometry"]["facets"])
        for plane in planes:
            n = [float(plane["n"+k]) for k in "xyz"]
            self.assertAlmostEqual(math.hypot(*n), 1)
            xyz = list(map(float, plane["vertices_mm_x_y_z"].split()))
            self.assertEqual(len(xyz) % 3, 0)
            self.assertGreaterEqual(len(xyz), 9)
            for j in range(0, len(xyz), 3):
                self.assertAlmostEqual(sum(n[i]*xyz[j+i] for i in range(3)), float(plane["offset_mm"]))
        obj = self.directory / "result.obj"
        original = obj.read_bytes()
        self.assertEqual(self.cli("export", "--mesh", obj, "--output", obj.with_suffix(".svg")).returncode, 0)
        self.assertEqual(obj.read_bytes(), original)

    def test_rocking_n3_and_custom_motion(self):
        args = ("--frames", 3, "--lights", "studio,daylight", "--fluorescence", "n3",
                "--uv-power", .2, "--observer", 15, "--turn", 0)
        report = self.study("optimize", *args, "--table-span", 0, "--crown-span", 0,
                            "--weights", "0,0,0,0,0,0,0,0,0,0,0,0,1", "--limit-scope", "worst",
                            "--risk", .4, "--confirm", 1)
        opt = report["optimization"]
        self.assertEqual(len(opt["candidates"]), 3)
        self.assertEqual(opt["weights"]["motion"], 1)
        path = self.directory / "grid.csv"
        viewer.write_candidates(path, opt)
        with path.open() as f:
            rows = list(csv.DictReader(f))
        for candidate, row in zip(opt["candidates"], rows):
            m = candidate["metrics"]
            a = m["rocking"]
            self.assertAlmostEqual(float(row["return_margin"]), a["min_return"])
            self.assertAlmostEqual(candidate["score"], .6*a["motion"]+.4*a["min_motion"])
            self.assertAlmostEqual(float(row["arc_motion"]), a["motion"])
            self.assertGreater(m["fluorescence"]["delta_y"], 0)
            self.assertGreaterEqual(a["max_contrast_loss"]+1e-10, -m["fluorescence"]["delta_contrast"])
            if "confirmation" in candidate:
                self.assertAlmostEqual(float(row["confirmed_arc_motion"]), candidate["confirmation"]["rocking"]["motion"])

    def test_reject_invalid_angular_options(self):
        for mode, extra in (("optimize", ["--objective", "motion"]), ("optimize", ["--risk", .4]),
                            ("optimize", ["--limit-scope", "off"]), ("analyze", ["--frames", 4]),
                            ("analyze", ["--lights", "studio,studio"]), ("analyze", ["--lights", "studio,"]),
                            ("analyze", ["--observer", 61]), ("analyze", ["--observer-opacity", 2]),
                            ("analyze", ["--tolerance-angle", 5.1]), ("analyze", ["--tolerance-ratio", -.1]),
                            ("maps", ["--observer", 20])):
            result = self.cli(mode, "--output", self.directory/"bad.json", "--width", 16, *extra)
            self.assertNotEqual(result.returncode, 0, extra)
            self.assertFalse(list(self.directory.glob("bad*")))


    def test_five_axis_geometry_and_caps(self):
        flags = ("--cut", "old-european", "--culet", .06, "--lower-half", .5,
                 "--culet-span", .04, "--lower-half-span", .1, "--objective", "fire")
        # A mass filter avoids tracing all 243 candidates in this enumeration check.
        grid = self.study("optimize", *flags, "--min-carat", 90)["optimization"]
        axes = ("table", "crown", "pavilion", "culet", "lower_half")
        self.assertEqual(len({tuple(row[k] for k in axes) for row in grid["candidates"]}), 243)
        self.assertIsNone(grid["winner_id"])
        report = self.study("optimize", *flags, "--table-span", 0, "--crown-span", 0,
                            "--pavilion-span", 0, "--max-extinction", .12, "--max-window", .03,
                            "--confirm", 8)
        opt = report["optimization"]
        self.assertEqual((opt["culet_span"], opt["lower_half_span"]), (.04, .1))
        self.assertEqual(len(opt["candidates"]), 9)
        self.assertEqual(report["cut_parameters"]["lower_half_ratio"], .5)
        self.assertTrue(0 < opt["feasible"] < 9)
        best = opt["candidates"][opt["winner_id"]]
        for r in opt["candidates"]:
            for m in (r.get("metrics"), r.get("confirmation")):
                if r["eligible"]:
                    self.assertLessEqual(m["extinction"], .12)
                    self.assertLessEqual(max(m["window"], m["worst_window"]), .03)
                    self.assertLessEqual(r["confirmation"]["fire"], best["confirmation"]["fire"])
        csv_path = self.directory / "shapes.csv"
        viewer.write_candidates(csv_path, opt)
        with csv_path.open() as f:
            chosen, = [r for r in csv.DictReader(f) if r["selected"] == "True"]
        for k in axes:
            self.assertEqual(float(chosen[k]), best[k])
        for k in ("max_window", "max_extinction"):
            self.assertEqual(float(chosen[k]), opt[k])
        recheck = self.study("analyze", "--cut", "old-european", "--culet", best["culet"],
                             "--lower-half", best["lower_half"], "--seed", 43, "--probe-grid", 4, spp=32)
        for metric in ("return", "extinction", "worst_window", "fire"):
            self.assertEqual(recheck["performance"][metric], best["confirmation"][metric])
        for bad in [("--culet-span", -1), ("--lower-half-span", -1), ("--max-window", -1),
                    ("--max-extinction", 1.01), ("--lower-half", .1),
                    ("--cut", "emerald", "--lower-half-span", .02)]:
            self.assertNotEqual(self.cli("optimize", *bad).returncode, 0)

    def test_maps_match_analysis_and_reject_irrelevant_options(self):
        args = ("--cut", "old-european", "--culet", .12, "--yaw", 33, "--elevation", -22,
                "--probe-grid", 8, "--probe-nm", 450, "--fluorescence", "n3", "--visible-extinction", .025)
        ref = self.study("analyze", *args)
        path = self.directory / "large.json"
        result = self.cli("maps", "--width", 16, "--output", path, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        info = json.loads(path.read_text())["maps"]
        self.assertEqual(info["primary_rays"], 16*16*64)
        self.assertEqual(info["hits"], ref["performance"]["view"]["hits"])
        for layer in ("return", "window"):
            self.assertEqual((self.directory / f"result-{layer}.png").read_bytes(),
                             (self.directory / f"large-{layer}.png").read_bytes())
        self.assertTrue((self.directory / "large-pride.png").is_file())
        for bad in (("--spp", 1024), ("--backend", "hip"), ("--probe-grid", 3), ("--width", 4097),
                    ("--visible-extinction", .01), ("--linear",), ("--uv-power", .5)):
            target = self.directory / "invalid.json"
            result = self.cli("maps", "--output", target, *bad)
            self.assertNotEqual(result.returncode, 0, bad)
            self.assertFalse(target.exists())

    def test_glow_recheck_replacement_and_paired_exports(self):
        # #4 has the largest added Y on the coarse grid but loses 3.845 pp
        # on recheck. #6 is the next contender and loses only 3.535 pp.
        args = ("--objective", "glow", "--fluorescence", "n3", "--uv-power", .3,
                "--quantum-yield", .8, "--visible-scale", .45, "--steps", 7,
                "--crown-span", 0, "--table-span", 0, "--confirm", 1)
        opt = self.study("optimize", *args, "--max-contrast-loss", .037, "--previews", "on")["optimization"]
        self.assertEqual((opt["grid_feasible"], opt["feasible"], opt["winner_id"]), (2, 1, 6))
        self.assertIn("contrast loss on recheck", opt["candidates"][4]["rejection"])
        self.assertFalse(opt["candidates"][4]["pareto"])
        winner = opt["candidates"][6]
        self.assertGreaterEqual(winner["confirmation"]["fluorescence"]["delta_contrast"], -.037)
        for stem in ("grid-4", "grid-6", "check-0", "check-6"):
            for layer in ("uv-off", "emission"):
                self.assertTrue((self.directory / f"result-{stem}-{layer}.png").is_file())
        csv_path = self.directory / "paired.csv"
        viewer.write_candidates(csv_path, opt)
        with csv_path.open() as file:
            rows = list(csv.DictReader(file))
        self.assertEqual(float(rows[6]["delta_y"]), winner["metrics"]["fluorescence"]["delta_y"])
        self.assertEqual(float(rows[6]["confirmed_delta_p10"]), winner["confirmation"]["fluorescence"]["delta_p10"])
        self.assertEqual(rows[6]["selected"], "True")
        self.assertEqual(rows[1]["confirmed_delta_contrast"], "")
        exhausted = self.study("optimize", *args, "--max-contrast-loss", .034)["optimization"]
        self.assertIsNone(exhausted["winner_id"])

    def test_no_emission_cannot_win_on_ties(self):
        for bad in (("--objective", "glow"), ("--objective", "lift", "--fluorescence", "n3", "--uv-power", 0),
                    ("--max-contrast-loss", 0), ("--weights", "0,0,0,0,0,0,0,0,0,0,1,0"),
                    ("--weights", "1,0,0,0,0,0,0,0,0,0,1"), ("--max-contrast-loss", 2)):
            result = self.cli("optimize", *bad, "--output", self.directory / "bad.json")
            self.assertNotEqual(result.returncode, 0, bad)
        lifted = self.study("optimize", "--fluorescence", "n3", "--visible-scale", 0,
                            "--weights", "0,0,0,0,0,0,0,0,0,0,0,1",
                            "--crown-span", 0, "--table-span", 0, "--confirm", 0)["optimization"]
        p10 = [c["metrics"]["fluorescence"]["delta_p10"] for c in lifted["candidates"]]
        self.assertEqual(max(p10), p10[lifted["winner_id"]])

    def test_measure_files_and_matched_transport(self):
        report = self.study("analyze", "--linear", "--material", "sapphire", "--cut", "emerald",
                            "--birefringence", "uniaxial", "--probe-nm", 450, "--probe-grid", 4)
        self.assertEqual(report["probe"]["wavelength_nm"], 450)
        self.assertEqual(report["performance"]["probe_grid"], 4)
        self.assertEqual(report["render"]["elevation"], 89.9)
        self.assertEqual(len(report["performance"]["tilt_sweep"]), 5)
        self.assertEqual(report["performance"]["paths"], 3 * 16 * 16 * 8)
        self.assertTrue((self.directory / "result.pfm").is_file())
        for suffix in ("", "-window", "-return"):
            self.assertTrue((self.directory / ("result" + suffix + ".png")).read_bytes().startswith(b"\x89PNG"))
        report = self.study("analyze", "--dispersion-scale", 0, "--turn", 0)
        self.assertEqual(report["performance"]["paths"], 16 * 16 * 8)
        self.assertEqual(report["performance"]["fire"] + report["performance"]["scintillation"], 0)

    def test_fluorescent_outputs_and_passive_probe(self):
        controls = ("--fluorescence", "n3", "--uv-power", .3, "--uv-loss", .1,
                    "--quenching", .25, "--quantum-yield", .8)
        lit = self.study("analyze", *controls)
        fl = lit["fluorescence"]
        self.assertEqual(fl["pump_nm"], 365)
        self.assertAlmostEqual(fl["effective_yield"], .6)
        b = fl["pump_budget"]
        self.assertGreater(b["emitted"], 0)
        self.assertLess(b["emitted"], b["absorbed_n3"] * .6)
        self.assertAlmostEqual(sum(b[k] for k in ("absorbed_n3", "absorbed_other", "escaped",
                                                  "reflected", "residual")) / b["incident"], 1)
        for name in ("uv-off", "emission"):
            self.assertTrue((self.directory / f"result-{name}.png").read_bytes().startswith(b"\x89PNG"))
        passive = self.study("analyze", output="base.json")
        self.assertEqual((self.directory / "base.png").read_bytes(),
                         (self.directory / "result-uv-off.png").read_bytes())
        self.assertEqual(lit["performance"]["return"], passive["performance"]["return"])
        self.assertGreater(lit["performance"]["fluorescence"]["delta_y"], 0)
        self.assertEqual(lit["performance"]["paths"], 4 * 16 * 16 * 8)
        black = self.study("analyze", *controls, "--visible-scale", 0, output="dark.json")
        self.assertIsNone(black["performance"]["fluorescence"]["delta_uv_prime"])
        self.assertEqual((self.directory / "dark.png").read_bytes(),
                         (self.directory / "dark-emission.png").read_bytes())
        opt = self.study("optimize", *controls, "--table-span", 0, "--crown-span", 0,
                         "--objective", "fire", "--min-return", .65, "--confirm", 1)["optimization"]
        best = opt["candidates"][opt["winner_id"]]
        for key in ("metrics", "confirmation"):
            self.assertGreaterEqual(best[key]["return"], .65)
            self.assertGreater(best[key]["fluorescence"]["delta_y"], 0)

    def test_fluorescence_cli_validation(self):
        for args in (("--material", "quartz"), ("--mode", "normals"), ("--quantum-yield", 2),
                     ("--quenching", -1), ("--n3-absorption", -1), ("--uv-power", "nan"),
                     ("--visible-scale", 2), ("--visible-extinction", -1), ("--uv-loss", 101)):
            with self.subTest(args=args):
                result, path = self.render("--fluorescence", "n3", *args)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(path.exists())
        result, _ = self.render("--fluorescence", "other")
        self.assertNotEqual(result.returncode, 0)

    def test_search_recheck_matches_direct_measurement_and_exports_csv(self):
        report = self.study("optimize", "--table-span", 0, "--crown-span", 0, "--seed", 17,
                            "--weights", "1,0,0,0,0,0,0,0,0,0", "--confirm", 1, "--previews", "on")
        result = report["optimization"]
        self.assertEqual((result["feasible"], result["objective"]), (3, "custom"))
        self.assertEqual((result["confirmation_seed"], result["confirmation_spp"]), (18, 32))
        rows = result["candidates"]
        self.assertEqual(sum("confirmation" in row for row in rows), 2)
        winner = rows[result["winner_id"]]
        self.assertEqual(winner["confirmed_score"], winner["confirmation"]["return"])
        self.assertEqual(winner["confirmation"]["probe_grid"], 4)
        check = self.study("analyze", "--pavilion", winner["pavilion"], "--seed", 18,
                           "--probe-grid", 4, output="recheck.json", spp=32)
        self.assertEqual(winner["confirmed_score"], check["performance"]["return"])
        for metric in ("brightness", "contrast", "fire", "scintillation", "worst_window"):
            self.assertEqual(winner["confirmation"][metric], check["performance"][metric])
        for suffix in ("", "-window", "-return"):
            preview = self.directory / f"result-check-{winner['id']}{suffix}.png"
            self.assertEqual(preview.read_bytes(), (self.directory / ("recheck" + suffix + ".png")).read_bytes())
        csv_path = self.directory / "results.csv"
        viewer.write_candidates(csv_path, result)
        with csv_path.open(newline="") as stream:
            table = list(csv.DictReader(stream))
        self.assertEqual(len(table), 3)
        self.assertEqual(sum(x["selected"] == "True" for x in table), 1)
        self.assertEqual(float(table[winner["id"]]["confirmed_return"]), winner["confirmed_score"])

    def test_maximum_fire_matches_top_eligible_and_filters_csv(self):
        opt = self.study("optimize", "--objective", "fire", "--confirm", 0, "--min-return", .75,
                         "--steps", 5, "--table-span", 0, "--crown-span", 0)["optimization"]
        self.assertEqual(opt["min_return"], .75)
        self.assertEqual(opt["weights"]["fire"], sum(opt["weights"].values()))
        rows = opt["candidates"]
        valid = [c for c in rows if c["metrics"]["return"] >= .75]
        self.assertEqual(opt["feasible"], len(valid))
        self.assertEqual(opt["winner_id"], max(valid, key=lambda c: c["metrics"]["fire"])["id"])
        self.assertTrue(0 < len(valid) < len(rows))
        for c in rows:
            self.assertEqual(c["eligible"], c in valid)
            if c not in valid:
                self.assertIn("minimum light return", c["rejection"])
                self.assertEqual((c["rank"], c["pareto"]), (0, False))
            self.assertNotIn("confirmation", c)
        csv_path = self.directory / "fire.csv"
        viewer.write_candidates(csv_path, opt)
        with csv_path.open(newline="") as stream:
            table = list(csv.DictReader(stream))
        for c, record in zip(rows, table):
            self.assertEqual(record["objective"], "fire")
            self.assertEqual(float(record["min_return"]), .75)
            self.assertEqual(float(record["return_margin"]), c["metrics"]["return"] - .75)
            self.assertEqual(record["confirmed_return_margin"], "")

    def test_recheck_excludes_and_replaces_failed_leader(self):
        opt = self.study("optimize", "--objective", "fire", "--confirm", 1, "--min-return", .75,
                         "--steps", 5, "--table-span", 0, "--crown-span", 0)["optimization"]
        self.assertEqual((opt["grid_feasible"], opt["feasible"]), (3, 2))
        failed = next(c for c in opt["candidates"] if c["grid_rank"] == 1)
        self.assertGreaterEqual(failed["metrics"]["return"], .75)
        self.assertLess(failed["confirmation"]["return"], .75)
        self.assertFalse(failed["eligible"] or failed["rank"] or failed["pareto"])
        self.assertIn("recheck", failed["rejection"])
        finalists = [c for c in opt["candidates"] if c["eligible"] and c.get("confirmation")]
        self.assertEqual(len(finalists), 2)
        best = max(finalists, key=lambda c: c["confirmation"]["fire"])
        self.assertEqual(opt["winner_id"], best["id"])
        self.assertGreaterEqual(best["confirmation"]["return"], .75)
        output = self.directory / "rechecked.csv"
        viewer.write_candidates(output, opt)
        with output.open(newline="") as stream:
            table = list(csv.DictReader(stream))
        self.assertLess(float(table[failed["id"]]["confirmed_return_margin"]), 0)
        self.assertEqual([i for i, r in enumerate(table) if r["selected"] == "True"], [best["id"]])

    def test_recheck_can_exhaust_the_entire_grid(self):
        path = self.directory / "empty.json"
        result = self.cli("optimize", "--width", 12, "--spp", 8, "--objective", "fire",
                          "--table-span", 0, "--crown-span", 0, "--steps", 5, "--min-return", .763,
                          "--confirm", 1, "--output", path)
        self.assertEqual(result.returncode, 0, result.stderr)
        opt = json.loads(path.read_text())["optimization"]
        self.assertEqual((opt["grid_feasible"], opt["feasible"], opt["winner_id"]), (2, 0, None))
        self.assertTrue(all(not c["eligible"] and not c["rank"] for c in opt["candidates"]))
        self.assertEqual(sum("confirmation" in c for c in opt["candidates"]), 2)
        self.assertIn("no eligible design", result.stdout)

    def test_return_floor_applies_with_custom_weights_and_geometry_limits(self):
        opt = self.study("optimize", "--weights", "0,0,0,1,0,0,0,0,0,0", "--min-return", .74,
                         "--max-depth-mm", 3.95, "--min-carat", 1, "--confirm", 0)["optimization"]
        self.assertTrue(0 < opt["feasible"] < 27)
        reasons = {c["rejection"] for c in opt["candidates"]}
        self.assertIn("Exceeds depth limit", reasons)
        self.assertIn("Below minimum carat weight", reasons)
        for c in opt["candidates"]:
            if c["eligible"]:
                self.assertGreaterEqual(c["metrics"]["return"], .74)
                self.assertLessEqual(c["depth_mm"], 3.95)
                self.assertGreaterEqual(c["carats"], 1)

    def test_invalid_and_disabled_return_limits(self):
        for limit in ("-.1", "1.00001", "65", "nan", "inf", "12%"):
            result = self.cli("optimize", "--min-return", limit, "--output", self.directory / "invalid.json")
            self.assertNotEqual(result.returncode, 0, limit)
        for mode in ("analyze", "render"):
            self.assertNotEqual(self.cli(mode, "--min-return", 0).returncode, 0)
        opt = self.study("optimize", "--objective", "fire", "--min-return", 1)["optimization"]
        self.assertIsNone(opt["winner_id"])
        self.assertTrue(all(c["metrics"]["return"] < 1 for c in opt["candidates"]))
        opt = self.study("optimize", "--objective", "fire", "--dispersion-scale", 0,
                         "--table-span", 0, "--crown-span", 0)["optimization"]
        self.assertEqual(opt["min_return"], 0)
        self.assertEqual(opt["winner_id"], 0)
        self.assertTrue(all(c["score"] == 0 for c in opt["candidates"]))

    def test_no_eligible_cut_has_no_winner_and_retains_baseline(self):
        opt = self.study("optimize", "--min-carat", 100)["optimization"]
        self.assertIsNone(opt["winner_id"])
        self.assertEqual(opt["feasible"], 0)
        self.assertTrue(all(not c["eligible"] and c["rejection"] for c in opt["candidates"]))
        self.assertIn("metrics", opt["candidates"][0])
        self.assertFalse(any("confirmation" in c for c in opt["candidates"]))
        viewer.write_candidates(self.directory / "excluded.csv", opt)

    def test_invalid_analysis_and_optimization_flags_fail_before_outputs(self):
        out = self.directory / "bad.json"
        for name, args in [
            ("analyze", ("--probe-grid", 3)), ("analyze", ("--spp", 17)),
            ("analyze", ("--mode", "normals")), ("analyze", ("--steps", 3)),
            ("optimize", ("--linear",)), ("optimize", ("--steps", 8)),
            ("optimize", ("--objective", "unknown")), ("optimize", ("--weights", "1,2")),
            ("optimize", ("--weights", "0,0,0,0,0,0,0,0,0,0")),
            ("optimize", ("--objective", "return", "--weights", "1,0,0,0,0,0,0,0,0,0")),
        ]:
            with self.subTest(args=args):
                self.assertNotEqual(self.cli(name, "--output", out, *args).returncode, 0)
                self.assertFalse(out.exists())

    def test_version_help_and_device_report_match_release(self):
        version = self.cli("--version")
        self.assertEqual(version.returncode, 0, version.stderr)
        self.assertEqual(version.stdout.strip(), "GemTrace 0.29.0")
        help_text = self.cli("--help")
        self.assertEqual(help_text.returncode, 0, help_text.stderr)
        self.assertIn("GemTrace 0.29.0", help_text.stdout)
        for flag in ("--light-rotation", "--light-size", "--light-fill", "--light-softness",
                     "--source-polarizer", "--birefringence", "--optic-axis-yaw", "--optic-axis-elevation", "--corner"):
            self.assertIn(flag, help_text.stdout)
        for light in NEW_LIGHTS:
            self.assertIn(light, help_text.stdout)
        device_path = self.directory / "devices.json"
        devices = self.cli("devices", "--output", device_path)
        self.assertEqual(devices.returncode, 0, devices.stderr)
        self.assertEqual(json.loads(device_path.read_text())["version"], "0.29.0")

    def test_cli_default_preserves_classic_studio_and_requested_auto(self):
        result, path = self.render()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(path.read_text())
        self.assertEqual(report["version"], "0.29.0")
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

    def test_polarized_spectrum_and_independent_green_trace(self):
        def spectrum(name, *extra):
            path = self.directory / (name + ".csv")
            proc = self.cli("spectrum", "--material", name, "--output", path, *extra)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            with path.open() as f:
                return list(csv.DictReader(f))

        tables = viewer.pleochroism
        self.assertEqual(tables.header(), tables.HEADER.read_text())
        for name in tables.PROFILES:
            out = spectrum(name)
            self.assertEqual(len(out), 401)
            for nm, a, b in tables.pairs(name):
                point = out[nm - 380]
                self.assertEqual(int(point["wavelength_nm"]), nm)
                self.assertAlmostEqual(float(point["alpha_perp_per_mm"]), a, places=9)
                self.assertAlmostEqual(float(point["alpha_parallel_per_mm"]), b, places=9)
            old = spectrum(name, "--birefringence", "off", "--wavelengths", "550")[0]
            self.assertEqual(old["absorption_per_mm"], out[170]["alpha_perp_per_mm"])
        self.assertEqual(set(spectrum("sapphire", "--birefringence", "uniaxial")[0]),
                         {"wavelength_nm", "n_o", "n_e", "absorption_per_mm"})
        # The unpolarized curve is not used to build either principal spectrum.
        # Normal to wafer, perpendicular to c. No air/wafer Fresnel losses here.
        from math import exp
        out = spectrum("pink-sapphire")
        errors = []
        with (tables.DATA / "unpolarized.csv").open() as f:
            for row in csv.DictReader(f):
                point = out[int(row["nm"]) - 380]
                prediction = sum(exp(-2.754 * float(point[f"alpha_{k}_per_mm"]))
                                 for k in ("perp", "parallel")) / 2
                errors.append(abs(prediction - exp(-.2754 * float(row["unpolarized_cm_inv"]))))
        self.assertEqual(len(errors), 26)
        self.assertLess(sum(errors) / len(errors), .01)
        self.assertLess(max(errors), .03)

    def test_trans_sapphire_cli(self):
        args = ("--material", "pink-sapphire", "--cut", "emerald", "--background", "backlit")
        result, path = self.render(*args, "--zoning", "trans", "--silk", .24)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(path.read_text())
        self.assertEqual(report["render"]["zoning"], "trans")
        self.assertEqual(report["render"]["silk"], .24)
        self.assertFalse(report["sapphire_art"]["calibrated"])
        self.assertEqual(report["statistics"]["medium_errors"], 0)
        for invalid in (("--material", "tourmaline", "--silk", 1), ("--zoning", "trans"),
                        (*args, "--silk", 3.1), (*args, "--zoning", "other"),
                        ("--background", "backlit")):
            self.assertNotEqual(self.render(*invalid)[0].returncode, 0)
        self.assertNotEqual(self.cli("analyze", "--silk", 1).returncode, 0)

    def test_pleochroic_cli_modes_and_controls(self):
        for material in viewer.pleochroism.PROFILES:
            result, path = self.render("--material", material, "--optic-axis-elevation", 32)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(path.read_text())
            self.assertTrue(report["crystal"]["pleochroism_active"])
            self.assertIn("Fig.", report["crystal"]["absorption_source"])
            self.assertEqual(report["render"]["optic_axis_elevation_deg"], 32)
            self.assertEqual(report["render"]["birefringence"], "uniaxial")
            self.assertEqual(report["compute"]["precision"], "double")
            result, path = self.render("--material", material, "--pleochroism", "off")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(path.read_text())
            self.assertFalse(report["crystal"]["pleochroism_active"])
            self.assertGreater(report["statistics"]["crystal_extraordinary_segments"], 0)
        for args in (("--material", "tourmaline", "--pleochroism", "invalid"),
                     ("--material", "sapphire", "--birefringence", "uniaxial", "--pleochroism", "on"),
                     ("--material", "pink-sapphire", "--birefringence", "off", "--pleochroism", "on"),
                     ("--material", "tourmaline", "--precision", "float"),
                     ("--material", "pink-sapphire", "--polarization", "off")):
            result, path = self.render(*args)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(path.exists())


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
                self.assertEqual(report["cut_parameters"].get("lower_half_ratio"), expected.get("lower-half"))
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

    def test_paper_modes(self):
        path = self.directory / "paper.json"
        for method in ("wlr", "dclr", "sasian"):
            result = self.cli("literature", "--method", method, "--samples", 32768,
                              "--output", path, "--width", 48, "--images", "off", "--threads", 2)
            self.assertEqual(result.returncode, 0, result.stderr)
            info = json.loads(path.read_text())
            self.assertEqual(info["geometry"]["facets"], 122)
            self.assertEqual("gia1998" in info["literature"], method == "wlr")
            self.assertEqual("gia2001" in info["literature"], method == "dclr")
            self.assertEqual("sasian2007" in info["literature"], method == "sasian")
        self.assertFalse(list(self.directory.glob("*.png")))

    def test_vertex_reference(self):
        path = self.directory / "vertex.json"
        result = self.cli("literature", "--method", "sasian", "--profile", "gia",
                          "--lower-reference", "vertex", "--culet", .2, "--images", "off",
                          "--width", 48, "--threads", 2, "--output", path)
        self.assertEqual(result.returncode, 0, result.stderr)
        item = json.loads(path.read_text())
        self.assertAlmostEqual(item["geometry"]["lower_half"], .58764116996)
        self.assertEqual(item["literature"]["lower_input"], .75)

    def test_paper_validation(self):
        for args in (("--profile", "native", "--star", ".45"), ("--frames", 6), ("--cut", "pear"),
                     ("--method", "grade"), ("--material", "ruby"), ("--samples", 257), ("--linear",),
                     ("--profile", "native", "--lower-half", ".92"), ("--backend", "hip"),
                     ("--star", .15), ("--frames", 1, "--axes", 2), ("--width", 1025),
                     ("--lower-reference", "invalid"), ("--profile", "native", "--lower-reference", "vertex"),
                     ("--lower-reference", "vertex", "--lower-half", 1.1), ("--pupil-samples", 3), ("--lens-mm", 50), ("--pupil-samples", 4, "--images", "off"),
                     ("--spots", "on", "--method", "wlr"), ("--spread-model", "invalid"),
                     ("--spread-model", "index", "--method", "dclr"),
                     ("--diameter", 28), ("--images", "yes"), ("--profile", "other")):
            path = self.directory / "bad.json"
            result = self.cli("literature", *args, "--output", path)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(path.exists())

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
