import copy
import unittest

from PIL import Image

from scripts.patch_graph import patch
from scripts.protect import compare, protect


class MaskTest(unittest.TestCase):
    def setUp(self):
        self.source = Image.new("RGB", (4, 2), "blue")
        self.candidate = Image.new("RGB", (4, 2), "red")
        self.mask = Image.frombytes("L", (4, 2), bytes([0, 0, 100, 255] * 2))

    def test_pixel_lock(self):
        image, stats = protect(self.source, self.candidate, self.mask)
        self.assertEqual(stats["changed_outside_mask"], 0)
        self.assertEqual(stats["changed_inside_mask"], 4)
        self.assertEqual(image.getpixel((0, 0)), self.source.getpixel((0, 0)))
        self.assertEqual(image.getpixel((3, 0)), self.candidate.getpixel((3, 0)))

    def test_detects_unmasked_drift(self):
        self.assertEqual(compare(self.source, self.candidate, self.mask)["changed_outside_mask"], 4)

    def test_size_check(self):
        with self.assertRaises(ValueError):
            protect(self.source, Image.new("RGB", (2, 2)), self.mask)

    def test_no_change_rejected(self):
        with self.assertRaises(ValueError):
            protect(self.source, self.source, self.mask)

    def test_full_canvas_mask_rejected(self):
        with self.assertRaises(ValueError):
            protect(self.source, self.candidate, Image.new("L", self.source.size, 255))


class GraphTest(unittest.TestCase):
    def setUp(self):
        kinds = {"8": "LoadImage", "29": "ImageScaleToTotalPixels", "31": "LoraLoaderModelOnly",
                 "34": "VAELoader", "36": "TextEncodeMOSSImageEdit", "37": "KSampler",
                 "39": "TextEncodeMOSSImageEdit"}
        self.graph = {k: {"class_type": v, "inputs": {}} for k, v in kinds.items()}
        for k in ("36", "39"):
            self.graph[k]["inputs"] = {"edit_format": "Moss-Image-Edit", "images.image_0": ["29", 0]}

    def test_patch_preserves_original_graph_and_changes_sampling(self):
        original = copy.deepcopy(self.graph)
        edited = patch(self.graph)
        self.assertEqual(self.graph, original)
        self.assertEqual(edited["37"]["inputs"]["latent_image"], ["802", 0])
        self.assertEqual(edited["39"]["inputs"]["images.image_0"], ["8", 0])
        self.assertEqual(edited["800"]["inputs"]["channel"], "red")

    def test_invalid_graph_rejected(self):
        with self.assertRaises(ValueError):
            patch({})
