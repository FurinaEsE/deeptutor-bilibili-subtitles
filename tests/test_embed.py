from __future__ import annotations

import gzip
import json
from pathlib import Path
import tempfile
import unittest
import zlib

from deeptutor_bili_subtitles.client import (
    BiliError,
    _decode_xml_bytes,
    _safe_media_url,
    parse_danmaku_xml,
)
from deeptutor_bili_subtitles.embed import EmbedService
from deeptutor_bili_subtitles.panel import PanelController
from deeptutor_bili_subtitles.store import PluginStore


BV = "BV1mN411r7VM"


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.danmaku_rows: list[object] = [
            {"time": 1.0, "mode": 1, "color": "#ffffff", "text": "前方高能"},
            {"time": 2.5, "mode": 4, "color": "#fe0302", "text": "重点"},
        ]
        self.danmaku_error: Exception | None = None

    def playurl(self, bvid: str, cid: int, *, cookies=None) -> dict:
        self.calls.append(("playurl", bvid, cid, dict(cookies or {})))
        return {
            "quality": 64,
            "quality_label": "高清 720P",
            "format": "mp4720",
            "timelength_ms": 61000,
            "segments": [
                {
                    "url": "https://cdn.example.bilivideo.com/video.mp4?token=secret",
                    "backup_urls": [],
                    "size": 1000,
                    "length_ms": 60000,
                    "order": 1,
                },
                {
                    "url": "https://cdn.example.bilivideo.com/video-2.mp4?token=secret",
                    "backup_urls": [],
                    "size": 500,
                    "length_ms": 1000,
                    "order": 2,
                },
            ],
        }

    def danmaku(self, cid: int, *, cookies=None) -> list[dict]:
        self.calls.append(("danmaku", cid, dict(cookies or {})))
        if self.danmaku_error is not None:
            raise self.danmaku_error
        return [dict(row) if isinstance(row, dict) else row for row in self.danmaku_rows]


class EmbedServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = PluginStore(self.root / "data", self.root / "frontend")
        self.client = FakeClient()
        self.store.save_cookies({"SESSDATA": "private-session", "bili_jct": "private-csrf"})
        self.store.save_cues(
            BV,
            {
                "schema_version": 1,
                "bvid": BV,
                "title": "高等数学",
                "owner": "框框老师",
                "pages": [
                    {
                        "page": 1,
                        "cid": 1171945206,
                        "title": "第一讲",
                        "duration_seconds": 60.0,
                        "cues": [
                            {"from": 2.0, "to": 3.5, "content": " 第二句 "},
                            {"from": 0.5, "to": 1.25, "content": "第一句"},
                            {"from": 3.0, "to": 2.0, "content": "倒序结束时间"},
                            {"from": "bad", "to": 4, "content": "坏时间"},
                            {"from": 4, "to": 5, "content": "   "},
                            "not-a-row",
                        ],
                    }
                ],
            },
        )
        self.service = EmbedService(self.store, self.client)

    def test_payload_assembles_sorted_cues_stream_and_danmaku_without_cookies(self) -> None:
        payload = self.service.payload(f" {BV} ", 1)
        self.assertTrue(payload["ok"])
        self.assertEqual((payload["bvid"], payload["page"], payload["cid"]), (BV, 1, 1171945206))
        self.assertEqual((payload["title"], payload["owner"], payload["duration_seconds"]), ("第一讲", "框框老师", 60.0))
        self.assertEqual(
            payload["subtitles"],
            [
                {"from": 0.5, "to": 1.25, "text": "第一句"},
                {"from": 2.0, "to": 3.5, "text": "第二句"},
                {"from": 3.0, "to": 3.0, "text": "倒序结束时间"},
            ],
        )
        self.assertEqual(len(payload["danmaku"]), 2)
        self.assertEqual(payload["warnings"], [])
        self.assertEqual(len(payload["stream"]["segments"]), 2)
        self.assertEqual(self.client.calls[0][0:3], ("playurl", BV, 1171945206))
        self.assertEqual(self.client.calls[0][3]["SESSDATA"], "private-session")
        self.assertEqual(self.client.calls[1][0:2], ("danmaku", 1171945206))
        text = json.dumps(payload, ensure_ascii=False)
        self.assertNotIn("private-session", text)
        self.assertNotIn("private-csrf", text)

    def test_page_mapping_and_danmaku_failure_are_supported(self) -> None:
        self.store.save_cues(
            BV,
            {
                "schema_version": 1,
                "title": "高等数学",
                "pages": {
                    "2": {
                        "page": 2,
                        "cid": 42,
                        "title": "第二讲",
                        "duration_seconds": 0,
                        "cues": [{"from": 0, "to": 1, "content": "开场"}],
                    }
                },
            },
        )
        self.client.danmaku_error = BiliError("RATE_LIMITED", "哔哩哔哩暂时限制了弹幕访问，请稍后再试。")
        payload = self.service.payload(BV, 2)
        self.assertEqual((payload["title"], payload["owner"], payload["duration_seconds"]), ("第二讲", "", 61.0))
        self.assertEqual(payload["danmaku"], [])
        self.assertEqual(len(payload["warnings"]), 1)
        self.assertIn("弹幕暂时未能加载", payload["warnings"][0])
        self.assertIn("RATE_LIMITED", str(self.client.danmaku_error.code))

    def test_danmaku_is_sorted_and_uses_basic_top_bottom_scroll_modes(self) -> None:
        self.client.danmaku_rows = [
            {"time": 3.0, "mode": 5, "color": "#abcdef", "text": "顶部", "extra": "保留"},
            {"time": 2.0, "mode": 7, "color": "#00ff00", "text": "特殊模式也滚动"},
            {"time": 1.0, "mode": 4, "color": "#fe0302", "text": "底部"},
            {"time": 0.25, "mode": 1, "color": "#ffffff", "text": "普通滚动"},
            {"time": 0.5, "mode": 9, "color": "#123456", "text": "未知模式也滚动"},
            {"time": 0.75, "mode": 0, "color": "#654321", "text": "零编号也滚动"},
            {"time": 0.9, "mode": 4, "color": "", "text": "默认颜色"},
            {"time": "bad", "mode": 1, "color": "#ffffff", "text": "无效时间"},
            "not-a-row",
        ]

        self.assertEqual(
            self.service.payload(BV, 1)["danmaku"],
            [
                {"time": 0.25, "mode": 0, "color": "#ffffff", "text": "普通滚动"},
                {"time": 0.5, "mode": 0, "color": "#123456", "text": "未知模式也滚动"},
                {"time": 0.75, "mode": 0, "color": "#654321", "text": "零编号也滚动"},
                {"time": 0.9, "mode": 2, "color": "#ffffff", "text": "默认颜色"},
                {"time": 1.0, "mode": 2, "color": "#fe0302", "text": "底部"},
                {"time": 2.0, "mode": 0, "color": "#00ff00", "text": "特殊模式也滚动"},
                {"time": 3.0, "mode": 1, "color": "#abcdef", "text": "顶部", "extra": "保留"},
            ],
        )

    def test_validation_and_not_ready_errors(self) -> None:
        for bvid, page, code in (
            ("not-a-bv", 1, "INVALID_INPUT"),
            ("", 1, "INVALID_INPUT"),
            (BV, 0, "INVALID_INPUT"),
            (BV, "x", "INVALID_INPUT"),
            (BV, 2, "PAGE_NOT_READY"),
        ):
            with self.subTest(bvid=bvid, page=page), self.assertRaises(BiliError) as caught:
                self.service.payload(bvid, page)
            self.assertEqual(caught.exception.code, code)
        self.assertEqual(self.client.calls, [])

        other = "BV1ys411472E"
        with self.assertRaises(BiliError) as caught:
            self.service.payload(other, 1)
        self.assertEqual(caught.exception.code, "SUBTITLES_NOT_READY")

        self.store.save_cues(BV, {"schema_version": 1, "pages": [{"page": 1, "cues": []}]})
        with self.assertRaises(BiliError) as caught:
            self.service.payload(BV, 1)
        self.assertEqual(caught.exception.code, "INVALID_RESPONSE")
        self.assertEqual(self.client.calls, [])


class DanmakuParsingTests(unittest.TestCase):
    def test_xml_rows_are_sorted_sanitized_and_invalid_rows_are_ignored(self) -> None:
        raw = """<i><chatserver>x</chatserver>
        <d p="2.5,4,25,16776960,0,0,0,x"> 底部 &amp; 固定 </d>
        <d p="0.25,1,25,16777215,0,0,0,x">前方 &lt;高能&gt;</d>
        <d p="1.0,7,25,255,0,0,0,x">高级弹幕也按滚动处理</d>
        <d p="1.0,99,25,1,0,0,0,x">不支持的弹幕模式</d>
        <d p="NaN,1,25,1,0,0,0,x">坏时间</d>
        <d p="3.0,1,25">字段不足</d>
        <d p="4.0,1,25,16777215,0,0,0,x">   </d>
        </i>"""
        rows = parse_danmaku_xml(raw)
        self.assertEqual(
            rows,
            [
                {"time": 0.25, "mode": 1, "color": "#ffffff", "text": "前方 <高能>"},
                {"time": 1.0, "mode": 7, "color": "#0000ff", "text": "高级弹幕也按滚动处理"},
                {"time": 2.5, "mode": 4, "color": "#ffff00", "text": "底部 & 固定"},
            ],
        )

    def test_xml_gzip_deflate_and_invalid_bytes(self) -> None:
        raw = '<i><d p="1,1,25,16777215,0,0,0,x">压缩测试</d></i>'
        self.assertEqual(len(parse_danmaku_xml(raw)), 1)
        self.assertEqual(len(parse_danmaku_xml(_decode_xml_bytes(gzip.compress(raw.encode()), "gzip"))), 1)
        self.assertEqual(len(parse_danmaku_xml(_decode_xml_bytes(zlib.compress(raw.encode()), "deflate"))), 1)
        self.assertEqual(len(parse_danmaku_xml(_decode_xml_bytes(gzip.compress(raw.encode(), mtime=0), ""))), 1)
        self.assertEqual(_decode_xml_bytes(raw.encode(), "gzip"), raw.encode())
        with self.assertRaises(BiliError) as caught:
            parse_danmaku_xml(b"<i><d></i>")
        self.assertEqual(caught.exception.code, "INVALID_RESPONSE")
        with self.assertRaises(BiliError) as caught:
            _decode_xml_bytes(b"\x1f\x8bnot-gzip")
        self.assertEqual(caught.exception.code, "INVALID_RESPONSE")

    def test_xml_weight_is_clamped_and_optional(self) -> None:
        raw = """<i>
        <d p="1,1,25,16777215,0,0,0,x,7">权重七</d>
        <d p="2,1,25,16777215,0,0,0,x,99">过高权重</d>
        <d p="3,1,25,16777215,0,0,0,x,-4">负权重</d>
        <d p="4,1,25,16777215,0,0,0,x,not-a-number">坏权重</d>
        <d p="5,4,25,16777215,0,0,0,x">旧字段</d>
        </i>"""
        rows = parse_danmaku_xml(raw)
        self.assertEqual([row["weight"] for row in rows[:4]], [7, 10, 0, 0])
        self.assertNotIn("weight", rows[4])

    def test_media_url_allowlist_and_upgrade(self) -> None:
        self.assertEqual(
            _safe_media_url("http://cn-gddg.bilivideo.com/a.mp4?x=1"),
            "https://cn-gddg.bilivideo.com/a.mp4?x=1",
        )
        self.assertEqual(
            _safe_media_url("//upos-sz.bilivideo.cn/a.mp4"),
            "https://upos-sz.bilivideo.cn/a.mp4",
        )
        for value in (
            "javascript:alert(1)",
            "file:///etc/passwd",
            "https://evil.example/video.mp4",
            "https://bilivideo.com.evil.example/video.mp4",
            "https://evilbilivideo.com/video.mp4",
            "",
        ):
            with self.subTest(value=value), self.assertRaises(BiliError) as caught:
                _safe_media_url(value)
            self.assertEqual(caught.exception.code, "INVALID_RESPONSE")


class FakeEmbedService:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []
        self.error: BiliError | None = None
        self.payload_data: dict = {"ok": True, "bvid": BV, "page": 1, "subtitles": [], "danmaku": []}

    def payload(self, bvid: str, page: int) -> dict:
        self.calls.append((bvid, page))
        if self.error is not None:
            raise self.error
        return dict(self.payload_data)


class FakePlugin:
    def __init__(self, root: Path) -> None:
        self.store = PluginStore(root / "data", root / "frontend")


class EmbedPanelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.visible = FakeEmbedService()
        self.controller = PanelController(
            FakePlugin(self.root),
            token="embed-panel-token",
            port=8768,
        version="0.7.0-test",
            deep_tutor_url="http://localhost:3782/",
            embed_service=self.visible,
        )

    def test_embed_shell_assets_and_security_headers_are_separate_from_console(self) -> None:
        status, ctype, body, _ = self.controller.request("GET", "/embed?bvid=ignored")
        self.assertEqual((status, ctype), (200, "text/html; charset=utf-8"))
        page = body.decode("utf-8")
        self.assertIn('id="video"', page)
        self.assertIn('id="subtitle"', page)
        self.assertIn('id="danmaku"', page)
        self.assertIn('src="/embed/danmaku-policy.js?v=0.7.4-ui3"', page)
        self.assertIn('src="/embed/player.js?v=0.7.4-ui3"', page)
        self.assertNotIn('id="title"', page)
        self.assertNotIn('class="topbar"', page)
        self.assertNotIn('shade-top', page)
        self.assertNotIn('实时字幕 · 弹幕', page)
        self.assertIn('id="danmakuSettings"', page)
        self.assertIn('id="settingFontScale"', page)
        self.assertIn('id="settingArea"', page)
        self.assertIn('id="settingSpeed"', page)
        self.assertNotIn('settingBlockColored', page)
        self.assertNotIn('blockColored', page)
        self.assertNotIn("ignored", page)
        for path, ctype in (
            ("/embed/danmaku-policy.js", "text/javascript; charset=utf-8"),
            ("/embed/player.js", "text/javascript; charset=utf-8"),
            ("/embed/player.css", "text/css; charset=utf-8"),
        ):
            status, actual_type, content, _ = self.controller.request("GET", path)
            self.assertEqual((status, actual_type), (200, ctype))
            self.assertGreater(len(content), 1000)
        embed_headers = self.controller.embed_security_headers()
        csp = embed_headers["Content-Security-Policy"]
        self.assertIn("frame-ancestors 'self' http://localhost:3782 http://127.0.0.1:3782", csp)
        self.assertIn("media-src https://*.bilivideo.com", csp)
        self.assertIn("connect-src 'self'", csp)
        self.assertNotIn("X-Frame-Options", embed_headers)
        console_headers = self.controller.security_headers()
        self.assertEqual(console_headers["X-Frame-Options"], "DENY")
        self.assertIn("frame-ancestors 'none'", console_headers["Content-Security-Policy"])

    def test_embedded_player_keeps_subtitle_control_visible_and_wires_settings(self) -> None:
        status, _, content, _ = self.controller.request("GET", "/embed/player.js")
        self.assertEqual(status, 200)
        script = content.decode("utf-8")
        self.assertIn("var subtitlesVisible = true;", script)
        self.assertIn('toggleSub.classList.toggle("on", subtitlesVisible);', script)
        self.assertNotIn("toggleSub.hidden = true;", script)
        self.assertIn("subtitleEl.hidden = !subtitlesVisible;", script)
        self.assertNotIn("subtitleEl.hidden = embeddedMode || !subtitlesVisible;", script)
        self.assertIn('caption: displayedSubtitle ? String(displayedSubtitle.text || "") : ""', script)
        self.assertIn("captionsEnabled: subtitlesVisible", script)
        self.assertNotIn('getElementById("title")', script)
        self.assertNotIn("var titleEl", script)
        self.assertIn("if (payload) sendState();", script)
        self.assertIn("if (mode === 1 || mode === 2) {", script)
        self.assertIn('mode === 1 ? "top" : "bottom"', script)
        self.assertNotIn("mode === 4 || mode === 5", script)
        self.assertIn("var mode = row.mode === undefined || row.mode === null ? 0 : Number(row.mode);", script)
        self.assertIn("policy.filterDanmaku(sourceDanmaku, settings)", script)
        self.assertIn("settings.mergeDuplicates && policy.isActiveDuplicate(activeDanmaku, row)", script)
        self.assertIn("policy.effectiveMaxOnScreen(settings)", script)
        self.assertIn("settings.opacity", script)
        self.assertIn("settings.fontScale", script)
        self.assertIn("settings.area", script)
        self.assertIn("settings.speed", script)
        self.assertIn("window.localStorage.setItem(SETTINGS_KEY", script)
        self.assertIn('post("state", {', script)
        self.assertIn("var now = globalTime();", script)
        self.assertIn("currentTime: now", script)
        self.assertIn("syncSubtitle(now)", script)
        self.assertIn("setInterval(function () {", script)

        policy_source = self.controller.request("GET", "/embed/danmaku-policy.js")[2].decode("utf-8")
        self.assertNotIn("blockColored", policy_source)
        self.assertNotIn("isColored", policy_source)
        self.assertIn("function filterDanmaku(rows, rawSettings)", policy_source)
        self.assertIn("function effectiveMaxOnScreen(settings)", policy_source)
        self.assertIn("function isActiveDuplicate(active, row)", policy_source)

    def test_player_controls_auto_hide_during_playback_and_return_on_activity(self) -> None:
        script = self.controller.request("GET", "/embed/player.js")[2].decode("utf-8")
        styles = self.controller.request("GET", "/embed/player.css")[2].decode("utf-8")
        self.assertIn("var CONTROLS_IDLE_MS = 3000;", script)
        self.assertIn("function controlsCanIdle()", script)
        self.assertIn("function showControls(", script)
        self.assertIn('player.classList.add("controls-hidden")', script)
        self.assertIn('player.classList.remove("controls-hidden")', script)
        self.assertIn('player.addEventListener("pointermove", onControlsActivity, { passive: true });', script)
        self.assertIn('player.addEventListener("wheel", onControlsActivity, { passive: true });', script)
        self.assertIn('document.addEventListener("keydown", function (event) {', script)
        self.assertIn('showControls(false);', script)
        self.assertIn('showControls(true); kick(); sendState();', script)
        self.assertIn('.player.controls-hidden { cursor: none; }', styles)
        self.assertIn('.player.controls-hidden .controls {', styles)
        self.assertIn('transform: translateY(10px);', styles)
        self.assertIn('.player.controls-hidden .shade-bottom { opacity: 0; }', styles)
        self.assertIn('transition: opacity .2s ease, transform .2s ease;', styles)

    def test_invideo_caption_is_bottom_anchored_and_controls_reserve_space_for_it(self) -> None:
        script = self.controller.request("GET", "/embed/player.js")[2].decode("utf-8")
        styles = self.controller.request("GET", "/embed/player.css")[2].decode("utf-8")
        self.assertIn("function updateSubtitleInset()", script)
        self.assertIn('player.style.setProperty("--subtitle-height", height + "px")', script)
        self.assertIn("window.addEventListener(\"resize\", updateSubtitleInset);", script)
        self.assertIn("bottom: 0;", styles)
        self.assertIn("bottom: var(--subtitle-height, 0px);", styles)
        self.assertIn("bottom: calc(84px + var(--subtitle-height, 0px));", styles)

    def test_third_party_notices_name_sources_and_licenses(self) -> None:
        repository = Path(__file__).resolve().parents[1]
        notice = (repository / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        for token in ("DeepTutor", "Apache-2.0", "BiliSail", "GPL-3.0", "Segno", "BSD-3-Clause"):
            self.assertIn(token, notice)
        self.assertIn("THIRD_PARTY_NOTICES.md", (repository / "README.md").read_text(encoding="utf-8"))

    def test_player_endpoint_passes_query_and_maps_errors(self) -> None:
        status, ctype, data, _ = self.controller.request("GET", f"/api/embed/player?bvid={BV}&p=2")
        self.assertEqual((status, ctype), (200, "application/json; charset=utf-8"))
        self.assertEqual(json.loads(data), self.visible.payload_data)
        self.assertEqual(self.visible.calls, [(BV, 2)])
        for query in ("bvid=", "bvid=%20"):
            status, _, data, _ = self.controller.request("GET", f"/api/embed/player?{query}")
            self.assertEqual(status, 400)
        self.assertEqual(self.visible.calls, [(BV, 2)])
        status, _, data, _ = self.controller.request("GET", f"/api/embed/player?bvid={BV}&p=x")
        self.assertEqual((status, json.loads(data)["code"]), (400, "INVALID_INPUT"))
        self.assertEqual(self.visible.calls, [(BV, 2)])

        for code, expected in (
            ("SUBTITLES_NOT_READY", 404),
            ("PAGE_NOT_READY", 404),
            ("INVALID_INPUT", 400),
            ("HTTP_ERROR", 502),
        ):
            self.visible.error = BiliError(code, "测试错误")
            status, _, data, _ = self.controller.request("GET", f"/api/embed/player?bvid={BV}&p=1")
            payload = json.loads(data)
            self.assertEqual((status, payload["ok"], payload["code"], payload["error"]), (expected, False, code, "测试错误"))

    def test_embed_assets_do_not_traverse_and_shell_needs_no_token(self) -> None:
        for path in ("/embed/../../panel.py", "/embed/player.js?x=1", "/embed/missing.js"):
            status, _, _, _ = self.controller.request("GET", path)
            self.assertEqual(status, 404 if path != "/embed/player.js?x=1" else 200)
        self.assertEqual(self.controller.request("POST", "/embed/player.js", body=b"{}")[0], 401)


if __name__ == "__main__":
    unittest.main()
