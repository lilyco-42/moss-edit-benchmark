import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from scripts.refine_uniform import SIZE, area_mask, finish, prepare


class UniformTest(unittest.TestCase):
    def test_only_chest_changes(self):
        base = Image.new("RGB", SIZE, "blue")
        result, metrics = finish(base, Image.new("RGB", (608, 800), "red"))
        self.assertEqual(metrics["changed_outside_mask"], 0)
        self.assertGreater(metrics["changed_inside_mask"], 0)
        for pixel in ((150, 240), (420, 240), (445, 295), (515, 90), (635, 220)):
            self.assertEqual(area_mask().getpixel(pixel), 0)
            self.assertEqual(result.getpixel(pixel), base.getpixel(pixel))

    def test_separate_reference_wiring(self):
        graph = {key: {"inputs": {}} for key in ("36", "37", "39", "801", "800", "9")}
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            prepare(Image.new("RGB", SIZE), Image.new("RGB", (615, 935)), graph, dest)
            result = json.loads((dest/"v7-uniform-graph.json").read_text())
            self.assertEqual(result["801"]["inputs"]["pixels"], ["812", 0])
            self.assertEqual(result["39"]["inputs"]["images.image_0"], ["812", 0])
            self.assertEqual(result["39"]["inputs"]["images.image_1"], ["810", 0])
