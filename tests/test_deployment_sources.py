import unittest
from urllib.parse import urlsplit

from deployment.bootstrap import HF_ORIGIN, manifest, validate_endpoint


class ModelSources(unittest.TestCase):
    def test_pinned_paths_digests_and_sizes_survive_switch(self):
        official = manifest(extras=True)
        mirror = manifest(extras=True, endpoint="https://hf-mirror.com/")
        self.assertEqual(6, len(mirror))
        for expected, actual in zip(official, mirror):
            self.assertEqual(expected[:3], actual[:3])
            self.assertEqual("hf-mirror.com", urlsplit(actual[3]).netloc)
            self.assertEqual(urlsplit(expected[3]).path, urlsplit(actual[3]).path)
        self.assertTrue(all(url.startswith(HF_ORIGIN+"/") for *_, url in official))

    def test_rejects_invalid_or_ambiguous_sources(self):
        for endpoint in ("http://hf-mirror.com", "https://user:secret@hf-mirror.com",
                         "https://site.test/a", "https://site.test?a=1", "https://site.test/#x",
                         "https://site.test:abc", "https:// site.test", "https://site.test\\x"):
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                validate_endpoint(endpoint)
