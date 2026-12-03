import unittest

from scripts.benchmark_speed_pair import CONTROL, DMD, make_graph, summarize, trial_schedule


class SpeedPairTest(unittest.TestCase):
    def test_order_and_shared_seeds(self):
        self.assertEqual(list(trial_schedule(42301, 3)), [
            ("warmup", 0, 42300, (CONTROL, DMD)),
            ("measured", 1, 42301, (CONTROL, DMD)),
            ("measured", 2, 42302, (DMD, CONTROL)),
            ("measured", 3, 42303, (CONTROL, DMD)),
        ])

    def test_matched_graphs(self):
        edit = {key: {"class_type": "example", "inputs": {}} for key in ("30", "33", "34", "38", "9")}
        a = make_graph(edit, CONTROL, 12345, "example.safetensors")
        b = make_graph(edit, DMD, 12345, "example.safetensors")
        for key in ("28", "30", "33", "34", "36", "39"):
            self.assertEqual(a[key], b[key])
        for key in ("seed", "sampler_name", "scheduler", "denoise"):
            self.assertEqual(a["37"]["inputs"][key], b["37"]["inputs"][key])
        self.assertEqual(a["37"]["inputs"]["steps"], 30)
        self.assertEqual(b["37"]["inputs"]["steps"], 8)
        self.assertEqual(b["37"]["inputs"]["cfg"], 1)
        self.assertEqual(b["880"]["inputs"]["strength_model"], .7)

    def test_excludes_warmup_and_incomplete_server_timing(self):
        def row(phase, pair, arm, server, wall):
            return dict(phase=phase, pair=pair, arm=arm, server_s=server, wall_s=wall)
        rows = [row("warmup", 0, CONTROL, 200, 202), row("warmup", 0, DMD, 20, 22),
                row("measured", 1, CONTROL, 9, 12), row("measured", 1, DMD, 3, 4),
                row("measured", 2, DMD, None, 2), row("measured", 2, CONTROL, 11, 8)]
        result = summarize(rows)
        self.assertEqual(result["server_s"], dict(n=1, sft30_median=9, dmd8_median=3,
                                                  median_paired_speedup=3))
        self.assertEqual(result["wall_s"], dict(n=2, sft30_median=10, dmd8_median=3,
                                                median_paired_speedup=3.5))
