import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import check_wanxiang_upstream as w


class WanxiangTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.catalog = Path(temp.name) / "models.json"
        self.report = Path(temp.name) / "review.md"
        self.original = w.CATALOG.read_bytes()
        self.catalog.write_bytes(self.original)
        self.model = json.loads(self.original)["models"][0]

    def release(self, tag, size, sha, date="2026-10-01T00:00:00Z"):
        url = f"https://github.com/amzxyz/RIME-LMDG/releases/download/{tag}/{w.FILENAME}"
        return dict(tag_name=tag, published_at=date, assets=[
            dict(name=w.FILENAME, size=size, browser_download_url=url,
                 digest="sha256:" + sha if sha else None)])

    def run_check(self, releases, *responses):
        api = io.BytesIO(json.dumps(releases).encode())
        with patch.dict(os.environ, GH_TOKEN="fixture"), patch(
                "urllib.request.urlopen", side_effect=[api, *responses]) as fetch:
            changed = w.check(self.catalog, self.report)
        self.assertEqual(fetch.call_args_list[0].args[0].get_header("Authorization"), "Bearer fixture")
        self.assertEqual(fetch.call_count, 1 + len(responses))
        return changed

    def test_unchanged(self):
        for sha in (self.model["sha256"], None):
            release = self.release(w.asset_tag(self.model["url"]), self.model["size"], sha)
            release["assets"][0]["browser_download_url"] = self.model["url"]
            self.assertFalse(self.run_check([release]))
            self.assertEqual(self.catalog.read_bytes(), self.original)
            self.assertFalse(self.report.exists())

    def test_newest_stable_asset(self):
        latest = self.release("LTS2", 123, "b" * 64)
        older = self.release("LTS1", 100, "c" * 64, "2026-01-01T00:00:00Z")
        preview = dict(self.release("next", 200, "a" * 64, "2027-01-01T00:00:00Z"), prerelease=True)
        self.assertTrue(self.run_check([older, preview, latest]))
        model = json.loads(self.catalog.read_bytes())["models"][0]
        url = latest["assets"][0]["browser_download_url"]
        self.assertEqual(model, dict(self.model, size=123, sha256="b" * 64, url=url))
        for value in (self.model["url"], self.model["sha256"], str(self.model["size"]),
                      "LTS2", "123", url, "b" * 64, latest["published_at"], "sync_grammar_installers.py"):
            self.assertIn(value, self.report.read_text())

    def test_same_tag_replaced_asset(self):
        release = self.release(w.asset_tag(self.model["url"]), self.model["size"], "f" * 64)
        release["assets"][0]["browser_download_url"] = self.model["url"]
        self.assertTrue(self.run_check([release]))

    def test_missing_digest_stream_and_size(self):
        release = self.release("new", 3, None)
        for bad in (b"x", b"xxxx"):
            with self.assertRaises(ValueError):
                self.run_check([release], io.BytesIO(bad))
            self.assertEqual(self.catalog.read_bytes(), self.original)
        self.assertTrue(self.run_check([release], io.BytesIO(b"abc")))
        model = json.loads(self.catalog.read_bytes())["models"][0]
        self.assertEqual(model["sha256"], hashlib.sha256(b"abc").hexdigest())

    def test_invalid_metadata(self):
        invalid = self.release("new", 8, "not-a-hash")
        other = self.release("new", 8, None)
        other["assets"][0]["browser_download_url"] = "https://example.org/model"
        for batch in ([], [invalid], [other]):
            with self.assertRaises(ValueError):
                self.run_check(batch)
            self.assertEqual(self.catalog.read_bytes(), self.original)
