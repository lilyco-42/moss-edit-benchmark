"""Offline API and graph checks (mock ComfyUI; this suite does not use a GPU)."""
import importlib
import os
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from deployment.web.comfy import ComfyError, image, png
from deployment.web.graphs import Models, text_graph

studio = importlib.import_module("deployment.web.app")


class FakeComfy:
    def __init__(self):
        self.graphs = []
        self.uploads = {}
        self.require_nested = False

    def readiness(self, models):
        return True, {"sft30": True, "dmd8": True, "edit": True}, None

    def upload(self, im, name):
        self.uploads[name] = im
        return name

    def submit(self, graph):
        self.graphs.append(graph)
        if self.require_nested and "images.image_0" in graph["39"]["inputs"]:
            raise ComfyError("invalid images", 400)
        return "mock"

    def wait(self, key, on_stage):
        on_stage("mock GPU")
        g = self.graphs[-1]
        if "8" in g:
            size = self.uploads[g["8"]["inputs"]["image"]].size
        else:
            opts = g["28"]["inputs"]
            size = (opts["width"], opts["height"])
        return png(Image.new("RGB", size, "red"))


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.fake = FakeComfy()
        self.p = patch.object(studio, "comfy", self.fake)
        self.p.start()
        self.addCleanup(self.p.stop)
        with studio.lock:
            studio.jobs.clear()
        self.client = TestClient(studio.app)

    def wait_until_ready(self, reply):
        self.assertEqual(reply.status_code, 202, reply.text)
        key = reply.json()["id"]
        for _ in range(50):
            body = self.client.get(f"/api/jobs/{key}").json()
            if body["state"] in ("done", "error"):
                self.assertEqual(body["state"], "done", body)
                return key, body
            time.sleep(.02)
        self.fail("mock job did not finish")

    def test_homepage_and_health(self):
        self.assertIn("局部重绘", self.client.get("/").text)
        self.assertEqual(self.client.get("/healthz").json(), {"status": "ok"})
        self.assertIn("application", self.client.get("/api/capabilities").headers["content-type"])
        self.assertEqual(self.client.get("/studio.css").status_code, 200)
        self.assertEqual(self.client.get("/studio.js").status_code, 200)

    def test_dmd_returns_real_response_png(self):
        key, body = self.wait_until_ready(self.client.post("/api/jobs", data={
            "preset": "dmd8", "prompt": "红色测试板", "seed": "18446744073709551615",
            "size": "768x512"}, headers={"Origin": "http://testserver"}))
        self.assertEqual(body["seed"], "18446744073709551615")
        g = self.fake.graphs[-1]
        self.assertEqual(g["37"]["inputs"]["steps"], 8)
        self.assertEqual(g["31"]["inputs"]["lora_name"], "bench-dmd.safetensors")
        response = self.client.get(f"/api/jobs/{key}/image?download=true")
        self.assertIn("attachment;", response.headers["content-disposition"])
        self.assertEqual(image(response.content, "测试").size, (768, 512))

    def test_mask_reference_and_nested_compatibility(self):
        self.fake.require_nested = True
        source = Image.new("RGB", (685, 436), "blue")
        mask = Image.new("RGBA", source.size)
        ImageDraw.Draw(mask).rectangle((100, 50, 120, 80), fill=(12, 150, 197, 255))
        files = {"source": ("source.png", png(source), "image/png"),
                 "mask": ("mask.png", png(mask), "image/png"),
                 "reference": ("ref.png", png(source), "image/png")}
        key, body = self.wait_until_ready(self.client.post("/api/jobs", data={
            "preset": "edit", "prompt": "只换领结颜色"}, files=files))
        self.assertEqual(body["changed_outside_mask"], 0)
        self.assertEqual(len(self.fake.graphs), 2)
        self.assertEqual(self.fake.graphs[-1]["39"]["inputs"]["images"]["image_1"], ["810", 0])
        result = image(self.client.get(f"/api/jobs/{key}/image").content, "测试")
        self.assertEqual(result.size, source.size)
        self.assertEqual(result.getpixel((0, 0)), (0, 0, 255))
        self.assertEqual(result.getpixel((105, 55)), (255, 0, 0))

    def test_off_origin_denied(self):
        r = self.client.post("/api/jobs", data={"preset": "sft30", "prompt": "测试"},
                             headers={"Origin": "https://example.test"})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(self.fake.graphs)

    def test_invalid_seed_and_missing_mask(self):
        bad = self.client.post("/api/jobs", data={"preset": "sft30", "prompt": "测试", "seed": "18446744073709551616"})
        self.assertEqual(bad.status_code, 400)
        bad = self.client.post("/api/jobs", data={"preset": "edit", "prompt": "测试"})
        self.assertEqual(bad.status_code, 400)
        # Validate both stock presets use the stock scheduler by construction.
        g = text_graph(Models(), "sft30", "测试", "blurry", (768, 512), 23, "smoke")
        self.assertEqual(g["37"]["inputs"]["steps"], 30)

    def test_password_gate(self):
        with patch.dict(os.environ, {"MOSS_WEB_PASSWORD": "private-test", "MOSS_WEB_USERNAME": "moss"}):
            self.assertEqual(self.client.get("/").status_code, 401)
            self.assertIn("Basic", self.client.get("/api/capabilities").headers["www-authenticate"])
            self.assertEqual(self.client.get("/healthz").status_code, 200)
            self.assertEqual(self.client.get("/", auth=("moss", "wrong")).status_code, 401)
            self.assertEqual(self.client.get("/", auth=("moss", "private-test")).status_code, 200)
