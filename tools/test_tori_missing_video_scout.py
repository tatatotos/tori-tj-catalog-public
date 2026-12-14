#!/usr/bin/env python3
"""Regression tests: exact title+artist/channel and resumable scan."""
import json
import sys
from pathlib import Path
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).parent))
import tori_missing_video_scout as scout
import tori_safe_publish as publish


class ScoutTests(unittest.TestCase):
    def row(self, title, artist, category):
        return ["6102", title, artist, False, category, "", "", "NOT_YET_MATCHED"]

    def item(self, name, channel, vid="A1234567890"):
        return {"id": vid, "channel_id": channel, "title": name}


    def test_numbered_official_description_overrides_display_typo(self):
        row = self.row("10억뷰(Mar Vista Remix)", "세훈,찬열(EXO)(Feat.MOON)", "가요")
        row[0] = "75559"
        record = self.item("[TJ노래방] 110억뷰(Mar Vista Remix) - 세훈,찬열 / TJ Karaoke",
                           scout.CHANNELS["TJ"], "bt0fIaRxzoE")
        record["description"] = ("10억뷰(Mar Vista Remix)  --  세훈,찬열(EXO)(Feat.MOON)\n"
                                 "TJ 노래방 곡번호.75559")
        self.assertEqual(scout.pick_numbered_tj(row, [record])[0]["videoId"], "bt0fIaRxzoE")
        rejects = [
            {**record, "description": record["description"].replace("75559", "75341")},
            {**record, "description": record["description"] + "\nTJ 노래방 곡번호.75341"},
            {**record, "description": record["description"].replace("(Mar Vista Remix)", "")},
            {**record, "description": record["description"].replace("찬열", "다른가수")},
            {**record, "channel_id": scout.CHANNELS["KY"]},
            {**record, "title": record["title"] + " 남자키"},
            {**record, "description": ""},
        ]
        for candidate in rejects:
            with self.subTest(candidate=candidate):
                self.assertIsNone(scout.pick_numbered_tj(row, [candidate])[0])
        self.assertEqual(scout.pick_numbered_tj(
            row, [record, {**record, "id": "ABCDEFGHIJK"}])[1], "ambiguous-tj-number")

    def test_tj_exact_artist(self):
        row = self.row("사랑", "김철수", "가요")
        records = [self.item("[TJ노래방] 사랑 - 김철수 / TJ Karaoke", scout.CHANNELS["TJ"])]
        picked, status = scout.pick_video(row, records)
        self.assertEqual(status, "exact")
        self.assertEqual(picked["videoId"], "A1234567890")
        records[0]["title"] = "[TJ노래방] 사랑 - 박영희 / TJ Karaoke"
        self.assertEqual(scout.pick_video(row, records)[0], None)

    def test_japanese_anime_op_suffix(self):
        row = self.row("The Rumbling(進撃の巨人 OP)", "SiM", "일본곡")
        record = self.item("【カラオケ】The Rumbling / SiM", scout.CHANNELS["JAPANESE"])
        self.assertIsNotNone(scout.pick_video(row, [record])[0])

    def test_pop_only_instrumental(self):
        row = self.row("Paradise City", "Guns N' Roses", "팝송")
        melody = self.item("Guns N' Roses - Paradise City (Melody) (Karaoke Version)",
                           scout.CHANNELS["ZZANG"])
        self.assertIsNone(scout.pick_video(row, [melody])[0])
        inst = self.item("Guns N' Roses - Paradise City (Instrumental) (Karaoke Version)",
                         scout.CHANNELS["ZZANG"])
        self.assertIsNotNone(scout.pick_video(row, [inst])[0])

    def test_no_random_video_or_special_version(self):
        row = self.row("그리운 날", "노래가수", "가요")
        random_video = self.item("[TJ노래방] 그리운 날 - 노래가수 / TJ Karaoke", "BADCHANNEL")
        self.assertIsNone(scout.pick_video(row, [random_video])[0])
        remix = self.row("그리운 날(Remix)", "노래가수", "가요")
        official = self.item("[TJ노래방] 그리운 날 - 노래가수 / TJ Karaoke",
                             scout.CHANNELS["TJ"])
        self.assertIsNone(scout.pick_video(remix, [official])[0])
        official["title"] = "[TJ노래방] 그리운 날(Remix) - 노래가수 / TJ Karaoke"
        self.assertIsNotNone(scout.pick_video(remix, [official])[0])

    def test_second_pass_exact_labelled_mr(self):
        row = self.row("사랑", "김철수", "가요")
        item = self.item("김철수 - 사랑 (MR)", "independent-channel")
        self.assertEqual(scout.pick_fallback(row, [item])[1], "fallback-exact")
        item["title"] = "김철수 - 사랑"
        self.assertIsNone(scout.pick_fallback(row, [item])[0])
        item["title"] = "박영희 - 사랑 (MR)"
        self.assertIsNone(scout.pick_fallback(row, [item])[0])
        item["title"] = "김철수 - 사랑 (남자키) (MR)"
        self.assertIsNone(scout.pick_fallback(row, [item])[0])

    def test_second_pass_state_not_merged_with_old_sweep(self):
        old = {"schema": 1, "sweepScannedNumbers": ["6102"], "sweepComplete": True}
        new = {"schema": 1, "sweepPass": 2, "sweepScannedNumbers": [], "sweepComplete": False}
        self.assertEqual(publish.combine_state(old, new), new)
        self.assertEqual(publish.combine_state(new, old), new)

    def test_duplicates_count_once_and_cursor(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = root / "v2/number/61"
            p.mkdir(parents=True)
            song = self.row("첫째", "가수", "일본곡")
            other = ["6103", "둘째", "가수", False, "일본곡", "", "", "NOT_YET_MATCHED"]
            payload = {"songs": [song, other]}
            (p / "0.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            folder = root / "v2/number/610"
            folder.mkdir(parents=True)
            (folder / "0.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            found = scout.candidates(root)
            self.assertEqual(len(found["일본곡"]), 2)
            batch, new = scout.next_batch(found, {"일본곡": 6102}, {"일본곡": 1, "팝송": 0, "가요": 0})
            self.assertEqual(batch[0][0], "6103")
            self.assertEqual(new["일본곡"], 6103)
            batch, new = scout.next_batch(found, new, {"일본곡": 1, "팝송": 0, "가요": 0})
            self.assertEqual(batch[0][0], "6102")

    def test_ambiguous_official_video_not_auto_selected(self):
        row = self.row("사랑", "김철수", "가요")
        records = [self.item("[TJ노래방] 사랑 - 김철수 / TJ Karaoke", scout.CHANNELS["TJ"]),
                   self.item("[TJ노래방] 사랑 - 김철수 / TJ Karaoke", scout.CHANNELS["TJ"], "B1234567890")]
        self.assertIsNone(scout.pick_video(row, records)[0])

    def test_safe_publisher_joins_concurrent_results(self):
        remote = {"schema": 1, "verified": False,
                  "links": {"1": "A1234567890", "3": "C1234567890"}}
        local = {"schema": 1, "verified": False,
                 "links": {"2": "B1234567890", "3": "D1234567890"}}
        joined, new_count, conflicts = publish.combine_links(remote, local)
        self.assertEqual(new_count, 1)
        self.assertEqual(conflicts, ["3"])
        self.assertEqual(joined["links"]["1"], "A1234567890")
        self.assertEqual(joined["links"]["2"], "B1234567890")
        self.assertEqual(joined["links"]["3"], "C1234567890")
        self.assertEqual(remote["links"], {"1": "A1234567890", "3": "C1234567890"})

    def test_safe_publisher_does_not_rollback_search_state(self):
        remote = {"schema": 1, "cursors": {"일본곡": 6200, "팝송": 7040},
                  "lastRun": "2026-12-01T09:46:00Z",
                  "totalSearches": 100, "retryNumbers": ["6010"]}
        local = {"schema": 1, "cursors": {"일본곡": 6186, "팝송": 7090},
                 "lastRun": "2026-12-01T09:47:00Z",
                 "totalSearches": 120, "retryNumbers": ["6020"]}
        joined = publish.combine_state(remote, local)
        self.assertEqual(joined["cursors"]["일본곡"], 6200)
        self.assertEqual(joined["cursors"]["팝송"], 7090)
        self.assertEqual(joined["totalSearches"], 120)
        self.assertEqual(joined["retryNumbers"], ["6010", "6020"])


    def test_full_sweep_examines_each_missing_number_once(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = root / "v2/number/6"
            folder.mkdir(parents=True)
            rows = [self.row("일본곡A", "가수", "일본곡"),
                    ["6103", "일본곡B", "가수", False, "일본곡", "", "JPN", "NONE"]]
            (folder / "0.json").write_text(
                json.dumps({"songs": rows}, ensure_ascii=False), encoding="utf-8")
            (root / "incoming").mkdir()
            (root / "incoming/approved_video_links.json").write_text(
                json.dumps({"schema": 1, "verified": False, "links": {}}), encoding="utf-8")
            fixture = root / "fixture.json"
            fixture.write_text("{}", encoding="utf-8")
            args = ["scout", "--root", str(root), "--fixture", str(fixture),
                    "--limit", "2", "--workers", "1"]
            with patch.object(sys, "argv", args):
                scout.main()
                scout.main()
            state = json.loads(
                (root / "incoming/missing_search_state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["sweepScannedNumbers"], ["6102", "6103"])
            self.assertTrue(state["sweepComplete"])
            self.assertEqual(state["sweepRemainingToExamine"], 0)
            self.assertEqual(state["totalSearches"], 2)

if __name__ == "__main__":
    unittest.main()
