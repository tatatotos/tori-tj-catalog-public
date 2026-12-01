#!/usr/bin/env python3
"""Regression tests for conservative server updates without Unity or external traffic."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from tori_catalog_autosync import bucket, parse_feed_title, routes


class TestToriCatalogSync(unittest.TestCase):
    def test_vrchat_route_calculation(self):
        self.assertEqual(bucket("가"), "h00")
        self.assertEqual(bucket("ab"), "a-2")
        paths = routes(["129", "꽃", "가수"])
        self.assertIn(("number", "1"), paths)
        self.assertIn(("number", "12"), paths)
        self.assertIn(("number", "129"), paths)

    def test_only_official_format_accepted(self):
        self.assertEqual(parse_feed_title("[TJ노래방] Test - Singer / TJ Karaoke"),
                         ("test", "singer"))
        self.assertIsNone(parse_feed_title("[TJ노래방 / 여자키] Test - Singer / TJ Karaoke"))
        self.assertIsNone(parse_feed_title("Random cover - Singer"))

    def test_approved_new_song_and_idempotency(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = ["128", "봄", "가수", False, "가요", "", "KOR", "NOT_YET_MATCHED"]
            added = ["129", "꽃", "가수", False, "가요", "", "KOR", "OPERATOR_APPROVED_NEW_SONG"]
            allkeys = set(routes(original) + routes(added))
            for mode, k in allkeys:
                folder = root / "v2" / mode / k
                folder.mkdir(parents=True, exist_ok=True)
                data = {"schema": 2, "provider": "TJ", "mode": mode, "key": k,
                        "page": 0, "pages": 1, "songs": [original] if (mode, k) in routes(original) else [],
                        "revision": "before"}
                (folder / "0.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            (root / "v2/info.json").write_text(json.dumps({"schema": 2, "provider": "TJ", "songs": 1}), encoding="utf-8")
            (root / "status.json").write_text(json.dumps({"songs": 1, "categories": {"가요": 1},
                                                          "links": {"NOT_YET_MATCHED": 1}}), encoding="utf-8")
            incoming = root / "incoming"
            incoming.mkdir()
            (incoming / "approved_songs.json").write_text(json.dumps({
                "schema": 1, "songs": [{"number": "129", "title": "꽃", "artist": "가수",
                                       "category": "가요", "videoId": ""}]
            }, ensure_ascii=False), encoding="utf-8")
            (incoming / "approved_video_links.json").write_text(json.dumps({
                "schema": 1, "verified": False, "links": {"128": "Abcdefghijk"}
            }), encoding="utf-8")
            script = Path(__file__).with_name("tori_catalog_autosync.py")
            for attempt in range(2):
                proc = subprocess.run([sys.executable, str(script), "--root", str(root),
                                       "--apply", "--no-rss"], capture_output=True,
                                      text=True, check=True)
                result = json.loads(proc.stdout)
                self.assertEqual(result["newSongCount"], 1 if attempt == 0 else 0)
                self.assertEqual(result["publishedSongCount"], 2)
                self.assertEqual(result["archivedVideoCandidatesMirrored"], 1 if attempt == 0 else 0)
                self.assertEqual(json.loads((root / "v2/info.json").read_text())["songs"], 2)
            for mode, k in allkeys:
                data = json.loads((root / "v2" / mode / k / "0.json").read_text())
                expected = int((mode, k) in routes(original)) + int((mode, k) in routes(added))
                self.assertEqual(len(data["songs"]), expected)
            self.assertEqual(json.loads((root / "status.json").read_text())["categories"]["가요"], 2)


if __name__ == "__main__":
    unittest.main()
