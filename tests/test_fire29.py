"""Same-ray order, disjoint finite references and paired trial reduction."""

import unittest

from tools.research.paired import fire, protocol


def plan(profile):
    return dict(
        master=2901,
        fire=fire.settings(profile),
        field=30,
        blur=60,
        anchors=protocol.ANCHORS,
    )


class FireProtocol(unittest.TestCase):
    def test_ceiling_and_packet_rounding(self):
        m = plan("overnight")
        cfg = m["fire"]
        self.assertEqual(sum(r["paths"] for r in fire.plan(m)), 7254835200)
        self.assertEqual(cfg["reference_spp"] * cfg["reference_count"], 65536)
        self.assertEqual(cfg["levels"], [32 << i for i in range(8)])
        self.assertEqual(set(cfg["names"]), {"oec-steep", "oec-n2"})
        self.assertEqual(fire.sizes(32, 1.18), {"standard": 8, "keep-tir": 8})
        self.assertEqual(fire.sizes(512, 1.18)["matched"], 112)
        with self.assertRaises(ValueError):
            fire.sizes(36, 1.18)

    def test_pairing_and_reference_independence(self):
        m = plan("overnight")

        def stream(
            role="trial", arm="standard", budget=128, j=0, k=0, name="oec-steep"
        ):
            x = fire.request(m, name, "studio", role, arm, budget, j, k, 32)
            return x["seed"], x["wavelength-seed"]

        self.assertEqual(stream(), stream(arm="keep-tir"))
        self.assertEqual(stream(), stream(arm="matched", name="oec-n2"))
        seeds = {
            stream(),
            stream("calibration"),
            stream("reference"),
            stream("reference", "keep-tir"),
            stream(budget=512),
            stream(j=1),
            stream(k=1),
        }
        self.assertEqual(len(seeds), 7)

    def test_undefined_power(self):
        self.assertAlmostEqual(fire.local_power(0.04, 0.02, 4), 0.5)
        for previous, gap in ((None, 1), (-1, 1), (1, 0)):
            self.assertIsNone(fire.local_power(previous, gap, 2))
        self.assertIsNone(fire.ratio(1, 0))


class SameRays(unittest.TestCase):
    def setUp(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("Requires NumPy")
        from tools.research.estimators import Arc

        arc = Arc(np.array([[j, 0, 0] for j in range(3)]), 1)
        # Opposite chromatic displacements, identical luminance. Two red-shifted,
        # two blue-shifted. Pooling all four exactly cancels their chromaticity.
        self.films = [
            dict(
                xyz=np.array([[x, 1.0, 1.0, 1.0, 1.0, 1.0]] * 3),
                paths=48,
                mask="same",
                arc=arc,
            )
            for x in (0.5, 0.5, 1.5, 1.5)
        ]

    def test_all_bisections(self):
        z = fire.partition(self.films)
        self.assertEqual(z[1]["fire"], 0)
        self.assertGreater(z[4]["gap"], 0)
        self.assertAlmostEqual(z[2]["gap"], z[4]["gap"] / 3)
        for r in z.values():
            self.assertEqual(r["brightness_error"], 0)
            self.assertAlmostEqual(r["gap"], r["view_gap"] + r["worst_gap"])
        self.assertAlmostEqual(fire.partition(self.films[::-1])[2]["gap"], z[2]["gap"])

    def test_reject_mixing(self):
        for k, v in (("mask", "different"), ("paths", 100)):
            with self.assertRaises(ValueError):
                fire.partition([*self.films[:3], dict(self.films[3], **{k: v})])

    def test_bootstrap_pairs_reference_sensitivity(self):
        records = []
        for arm, scale in (("standard", 1.0), ("keep-tir", 0.5)):
            for j in range(3):
                for parts in fire.PARTS:
                    records.append(
                        dict(
                            name="oec-n2",
                            light="studio",
                            budget=32,
                            arm=arm,
                            repeat=j,
                            parts=parts,
                            spp=32,
                            fire=(j + 1) * scale,
                            brightness_error=0.0,
                            gap=0.0,
                            view_gap=0.0,
                            worst_gap=0.0,
                            hits=128,
                            seconds=0.0,
                        )
                    )
        t = dict(pooling=[], roulette=[])
        targets = {"standard": 2.0, "keep-tir": 0.0, "shared": 0.0}
        fire.summarize(t, records, targets, 15, fire.settings("smoke"), {})
        r = t["roulette"][-1]
        self.assertEqual((r["rmse_ratio"], r["lo"], r["hi"]), (0.5, 0.5, 0.5))
        self.assertEqual(r["ratio_keep_ref"], 0.5)
        self.assertGreater(r["ratio_standard_ref"], 1)
        self.assertIsNone(r["seconds_ratio"])
        with self.assertRaises(ValueError):
            fire.summarize(t, records[:-1], targets, 15, fire.settings("smoke"), {})


if __name__ == "__main__":
    unittest.main()
