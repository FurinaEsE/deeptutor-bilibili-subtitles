from __future__ import annotations

import unittest

from deeptutor_bili_subtitles.client import (
    BiliError,
    _safe_subtitle_url,
    parse_bili_source,
    parse_pages_selector,
    select_track,
)


class SourceParsingTests(unittest.TestCase):
    def test_bv_and_video_url(self) -> None:
        self.assertEqual(
            parse_bili_source("BV1mN411r7VM"),
            {"bvid": "BV1mN411r7VM", "page": None, "short_url": None},
        )
        parsed = parse_bili_source("https://www.bilibili.com/video/BV1mN411r7VM?p=3")
        self.assertEqual((parsed["bvid"], parsed["page"]), ("BV1mN411r7VM", 3))

    def test_short_link_is_recognised_not_dereferenced(self) -> None:
        parsed = parse_bili_source("https://b23.tv/AbCdEf")
        self.assertIsNone(parsed["bvid"])
        self.assertEqual(parsed["short_url"], "https://b23.tv/AbCdEf")

    def test_rejects_other_hosts_and_bad_pages(self) -> None:
        for source in (
            "",
            "https://example.com/video/BV1mN411r7VM",
            "https://www.bilibili.com/video/av123",
            "https://www.bilibili.com/video/BV1mN411r7VM?p=0",
            "https://www.bilibili.com/video/BV1mN411r7VM?p=x",
            "file:///tmp/BV1mN411r7VM",
        ):
            with self.subTest(source=source), self.assertRaises(BiliError):
                parse_bili_source(source)


class PageSelectorTests(unittest.TestCase):
    def test_ranges_whitespace_and_chinese_comma(self) -> None:
        self.assertEqual(parse_pages_selector("1, 3-5，3", 6), [1, 3, 4, 5])
        self.assertEqual(parse_pages_selector("", 3), [1, 2, 3])

    def test_out_of_range_and_malformed(self) -> None:
        for selector in ("0", "4", "3-2", "1-4", "foo", "1,,x"):
            with self.subTest(selector=selector), self.assertRaises(BiliError):
                parse_pages_selector(selector, 3)


class TrackSelectionTests(unittest.TestCase):
    def test_prefers_chinese_human_then_chinese_ai(self) -> None:
        tracks = [
            {"id": "en-human", "lan": "en-US", "kind": "human"},
            {"id": "zh-ai", "lan": "ai-zh", "kind": "ai"},
            {"id": "zh-human", "lan": "zh-CN", "kind": "human"},
        ]
        self.assertEqual(select_track(tracks)["id"], "zh-human")
        self.assertEqual(select_track(tracks[:2])["id"], "zh-ai")
        self.assertIsNone(select_track([]))

    def test_subtitle_hosts_must_be_https_bilibili(self) -> None:
        self.assertEqual(
            _safe_subtitle_url("//i0.hdslb.com/bfs/subtitle/example.json"),
            "https://i0.hdslb.com/bfs/subtitle/example.json",
        )
        for url in (
            "http://example.com/sub.json",
            "https://example.com/sub.json",
            "https://i0.hdslb.com.evil.example/sub.json",
            "javascript:alert(1)",
        ):
            with self.subTest(url=url), self.assertRaises(BiliError):
                _safe_subtitle_url(url)


if __name__ == "__main__":
    unittest.main()
