from __future__ import annotations

from collections import deque
from pathlib import Path
import tempfile
import unittest

from deeptutor_bili_subtitles.worker import SubtitlesPlugin, dispatch
from deeptutor_bili_subtitles.client import BiliAuthError
from deeptutor_bili_subtitles.store import PluginStore


BV = "BV1mN411r7VM"


class FakeClient:
    def __init__(self) -> None:
        self.polls: deque[dict] = deque()
        self.track_results: dict[int, dict] = {}
        self.subtitle_calls: list[str] = []
        self.calls: list[tuple] = []

    def qr_generate(self) -> dict:
        return {
            "key": "private-qr-key-do-not-return",
            "url": "https://example.invalid/qr/private-token",
            "expires_at": 10_000.0,
        }

    def qr_poll(self, key: str) -> dict:
        self.calls.append(("qr_poll", key))
        return self.polls.popleft()

    def account(self, cookies: dict) -> dict:
        self.calls.append(("account", tuple(sorted(cookies))))
        return {"uname": "测试同学", "mid": "42"}

    def video(self, bvid: str) -> dict:
        self.calls.append(("video", bvid))
        return {
            "bvid": bvid,
            "title": "高等数学 <字幕>",
            "owner": "测试UP",
            "pages": [
                {"page": 1, "cid": 101, "part": "第一讲 极限", "duration": 3600},
                {"page": 2, "cid": 102, "part": "第二讲/连续", "duration": 120},
                {"page": 3, "cid": 103, "part": "第三讲", "duration": 60},
            ],
        }

    def tracks(self, bvid: str, cid: int, cookies: dict | None) -> dict:
        self.calls.append(("tracks", bvid, cid, bool(cookies)))
        return self.track_results.get(cid, {"tracks": [], "need_login_subtitle": False})

    def subtitle(self, url: str, *, cookies: dict | None = None) -> list[dict]:
        self.subtitle_calls.append(url)
        return [
            {"from": 61.2, "to": 65.0, "content": "同学们好，今天学习极限。"},
            {"from": 3661.0, "to": 3668.0, "content": "这是第二段正文。"},
        ]


def track() -> dict:
    return {
        "id": "zh-ai",
        "lan": "ai-zh",
        "lan_doc": "中文（AI生成）",
        "subtitle_url": "https://i0.hdslb.com/bfs/subtitle/fake.json",
        "kind": "ai",
    }


class TemporaryPlugin(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.client = FakeClient()
        self.plugin = SubtitlesPlugin(
            store=PluginStore(self.root / "data", self.root / "frontend"),
            client=self.client,
            budget_seconds=42,
            now=lambda: 100.0,
            monotonic=lambda: 50.0,
        )


class LoginTests(TemporaryPlugin):
    def test_qr_login_lifecycle_and_result_redaction(self) -> None:
        start = self.plugin.execute({"action": "login_start"})
        self.assertTrue(start["success"])
        self.assertEqual(start["metadata"]["state"], "waiting")
        self.assertNotIn("private-qr", str(start))
        self.assertTrue((self.root / "data" / "pending.json").exists())
        self.assertIn("data:image/svg+xml;base64,", (self.root / "frontend" / "index.html").read_text(encoding="utf-8"))

        self.client.polls.extend(
            [
                {"state": "waiting"},
                {"state": "scanned"},
                {
                    "state": "success",
                    "cookies": {"SESSDATA": "secret-session", "bili_jct": "secret-csrf"},
                },
            ]
        )
        waiting = self.plugin.execute({"action": "login_status"})
        self.assertEqual(waiting["metadata"]["state"], "waiting")
        scanned = self.plugin.execute({"action": "login_status"})
        self.assertEqual(scanned["metadata"]["state"], "scanned")
        self.assertIn("已扫码，请在手机上确认", (self.root / "frontend" / "index.html").read_text(encoding="utf-8"))
        success = self.plugin.execute({"action": "login_status"})
        self.assertTrue(success["success"])
        self.assertEqual(success["metadata"], {"state": "logged_in", "username": "测试同学"})
        self.assertNotIn("secret-session", str(success))
        self.assertFalse((self.root / "data" / "pending.json").exists())
        self.assertEqual(self.plugin.store.load_cookies()["bili_jct"], "secret-csrf")
        self.assertIn("测试同学", self.plugin.http({})["body"]["username"])

    def test_expired_and_logout_clear_pending(self) -> None:
        self.plugin.execute({"action": "login_start"})
        self.client.polls.append({"state": "expired"})
        self.assertFalse(self.plugin.execute({"action": "login_status"})["success"])
        self.assertEqual(self.plugin.http({})["body"]["pending_login"], False)
        self.plugin.store.save_cookies({"SESSDATA": "secret"})
        self.plugin.execute({"action": "logout"})
        self.assertEqual(self.plugin.store.load_cookies(), {})
        self.assertEqual(self.plugin.http({})["body"]["logged_in"], False)

    def test_cached_account_requires_no_network(self) -> None:
        self.plugin.store.save_cookies({"SESSDATA": "secret"})
        self.plugin.store.save_account({"uname": "缓存用户"})
        result = self.plugin.execute({"action": "login_status"})
        self.assertTrue(result["success"])
        self.assertEqual(result["metadata"]["username"], "缓存用户")
        self.assertEqual([call for call in self.client.calls if call[0] == "account"], [])


class DownloadTests(TemporaryPlugin):
    def setUp(self) -> None:
        super().setUp()
        self.client.track_results[101] = {"tracks": [track()], "need_login_subtitle": False}
        self.plugin.store.save_cookies({"SESSDATA": "private-session"})

    def test_list_pages(self) -> None:
        result = self.plugin.execute({"action": "list_pages", "source": BV})
        self.assertTrue(result["success"])
        self.assertEqual(result["metadata"]["total_pages"], 3)
        self.assertEqual(result["metadata"]["owner"], "测试UP")
        self.assertEqual(result["metadata"]["pages"][0]["title"], "第一讲 极限")
        self.assertEqual(result["metadata"]["pages"][1]["duration_seconds"], 120.0)
        self.assertIn("第 2 P", result["content"])
        self.assertNotIn("private-session", str(result))

    def test_download_skip_and_force(self) -> None:
        first = self.plugin.execute({"action": "download_subtitles", "source": BV, "pages": "1"})
        self.assertTrue(first["success"])
        self.assertEqual(first["metadata"]["newly_downloaded"], [1])
        aggregate = self.plugin.store.load_download(BV)
        entry = aggregate["pages"]["1"]
        markdown_path = self.plugin.store.download_dir(BV) / entry["markdown_name"]
        markdown = markdown_path.read_text(encoding="utf-8")
        self.assertIn("01:01 同学们好，今天学习极限。", markdown)
        self.assertIn("01:01:01 这是第二段正文。", markdown)
        self.assertEqual(entry["cue_count"], 2)
        self.assertEqual(entry["track"]["kind"], "ai")
        self.assertTrue(self.client.calls[-1][3])  # cookie was passed to tracks
        cached = self.plugin.store.load_cues(BV)
        self.assertEqual(cached["schema_version"], 1)
        self.assertEqual(cached["bvid"], BV)
        self.assertEqual(cached["total_pages"], 3)
        self.assertEqual(cached["pages"][0]["page"], 1)
        self.assertEqual(cached["pages"][0]["cues"][0]["from"], 61.2)
        self.assertIn("同学们好", cached["pages"][0]["cues"][0]["content"])
        self.assertNotIn("private-session", str(cached))

        second = self.plugin.execute({"action": "download_subtitles", "source": BV, "pages": "1"})
        self.assertTrue(second["success"])
        self.assertEqual(second["metadata"]["already_saved"], [1])
        self.assertEqual(len(self.client.subtitle_calls), 1)
        third = self.plugin.execute(
            {"action": "download_subtitles", "source": BV, "pages": "1", "force": True}
        )
        self.assertEqual(third["metadata"]["newly_downloaded"], [1])
        self.assertEqual(len(self.client.subtitle_calls), 2)

    def test_legacy_markdown_without_raw_cues_is_downloaded_again(self) -> None:
        first = self.plugin.execute({"action": "download_subtitles", "source": BV, "pages": "1"})
        self.assertTrue(first["success"])
        self.plugin.store.cues_path(BV).unlink()
        self.assertIsNone(self.plugin.store.load_cues(BV))

        repaired = self.plugin.execute({"action": "download_subtitles", "source": BV, "pages": "1"})
        self.assertTrue(repaired["success"])
        self.assertEqual(repaired["metadata"]["newly_downloaded"], [1])
        self.assertEqual(len(self.client.subtitle_calls), 2)
        self.assertIsNotNone(self.plugin.store.load_cues(BV))

    def test_missing_track_explains_login_and_no_subtitles(self) -> None:
        self.client.track_results[102] = {"tracks": [], "need_login_subtitle": True}
        result = self.plugin.execute({"action": "download_subtitles", "source": BV, "pages": "2"})
        self.assertFalse(result["success"])
        self.assertIn("仍提示需要登录", result["content"])
        self.plugin.store.clear_auth()
        result = self.plugin.execute({"action": "download_subtitles", "source": BV, "pages": "2"})
        self.assertIn("请先扫码登录", result["content"])
        self.client.track_results[101] = {"tracks": [], "need_login_subtitle": False}
        result = self.plugin.execute(
            {"action": "download_subtitles", "source": BV, "pages": "1", "force": True}
        )
        self.assertFalse(result["success"])
        self.assertIn("没有可读取的字幕轨道", result["content"])

    def test_time_budget_returns_remaining_pages(self) -> None:
        self.client.track_results[102] = {"tracks": [track()], "need_login_subtitle": False}
        self.client.track_results[103] = {"tracks": [track()], "need_login_subtitle": False}
        ticks = iter([0.0, 100.0])
        self.plugin.budget_seconds = 42
        self.plugin.monotonic = lambda: next(ticks)
        result = self.plugin.execute({"action": "download_subtitles", "source": BV, "pages": "1-3"})
        self.assertTrue(result["success"])
        self.assertEqual(result["metadata"]["newly_downloaded"], [1])
        self.assertEqual(result["metadata"]["pending_pages"], [2, 3])
        self.assertIn("尚未处理：2、3", result["content"])

    def test_auth_error_aborts_download_with_relogin_message(self) -> None:
        self.client.track_results[102] = {"raise": True}
        original = self.client.tracks

        def tracks(bvid: str, cid: int, cookies: dict | None) -> dict:
            if self.client.track_results[cid].get("raise"):
                raise BiliAuthError("AUTH_REQUIRED", "登录过期")
            return original(bvid, cid, cookies)

        self.client.tracks = tracks  # type: ignore[method-assign]
        result = self.plugin.execute({"action": "download_subtitles", "source": BV, "pages": "2"})
        self.assertFalse(result["success"])
        self.assertEqual(result["metadata"]["error_code"], "AUTH_REQUIRED")
        self.assertIn("重新扫码登录", result["content"])

    def test_import_requires_download_then_delegates(self) -> None:
        captured: dict = {}

        def importer(paths: list[str], **kwargs) -> dict:
            captured.update({"paths": paths, **kwargs})
            return {
                "ok": True,
                "workspace": {
                    "workspace_id": "rw_test",
                    "title": "B站课程｜高等数学",
                    "active_material_id": "mat_test",
                    "material_count": 3,
                },
                "materials": [{"material_id": "mat_test", "status": "ready"}],
            }

        self.plugin.importer = importer
        missing = self.plugin.execute({"action": "import_to_library", "source": BV, "pages": "1"})
        self.assertFalse(missing["success"])
        self.plugin.execute({"action": "download_subtitles", "source": BV, "pages": "1"})
        result = self.plugin.execute({"action": "import_to_library", "source": BV, "pages": "1"})
        self.assertTrue(result["success"])
        self.assertEqual(result["metadata"]["workspace_id"], "rw_test")
        self.assertEqual(result["metadata"]["imported_pages"], [1])
        self.assertEqual(result["metadata"]["material_count"], 3)
        self.assertEqual(result["metadata"]["mode"], "native")
        self.assertTrue(result["metadata"]["native_timed"])
        self.assertEqual(captured["bvid"], BV)
        self.assertEqual(captured["paths"], [])
        self.assertEqual(captured["mode"], "native")
        self.assertEqual(captured["pages"], [1])
        self.assertEqual(Path(captured["cues_path"]), self.plugin.store.cues_path(BV))
        self.assertNotIn("private-session", str(result))
        self.assertIn("原生定时媒体", result["content"])
        self.assertIn("不看视频画面", result["content"])

    def test_text_mode_still_imports_markdown(self) -> None:
        captured: dict = {}

        def importer(paths: list[str], **kwargs) -> dict:
            captured.update({"paths": paths, **kwargs})
            return {
                "ok": True,
                "workspace": {
                    "workspace_id": "rw_text",
                    "title": "B站课程｜高等数学",
                    "active_material_id": "mat_test",
                    "material_count": 1,
                },
                "materials": [{"material_id": "mat_test", "status": "ready"}],
            }

        self.plugin.importer = importer
        self.plugin.execute({"action": "download_subtitles", "source": BV, "pages": "1"})
        result = self.plugin.execute(
            {"action": "import_to_library", "source": BV, "pages": "1", "mode": "text"}
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["metadata"]["mode"], "text")
        self.assertFalse(result["metadata"]["native_timed"])
        self.assertEqual(captured["mode"], "text")
        self.assertEqual(len(captured["paths"]), 1)
        self.assertNotIn("cues_path", captured)
        self.assertIn("纯文本稿", result["content"])

    def test_native_import_rejects_missing_cues_and_invalid_mode(self) -> None:
        captured: dict = {}

        def importer(paths: list[str], **kwargs) -> dict:
            captured.update(kwargs)
            return {
                "ok": True,
                "workspace": {
                    "workspace_id": "rw_test",
                    "title": "B站课程｜高等数学",
                    "active_material_id": "mat_test",
                    "material_count": 1,
                },
                "materials": [{"material_id": "mat_test", "status": "ready"}],
            }

        self.plugin.importer = importer
        self.plugin.execute({"action": "download_subtitles", "source": BV, "pages": "1"})
        partial = self.plugin.execute(
            {"action": "import_to_library", "source": BV, "pages": "1-2"}
        )
        self.assertTrue(partial["success"])
        self.assertEqual(captured["pages"], [1])
        self.assertEqual(partial["metadata"]["imported_pages"], [1])
        self.assertEqual(partial["metadata"]["not_downloaded"], [2])
        self.assertIn("尚未取得原生时间轴", partial["content"])
        invalid = self.plugin.execute(
            {"action": "import_to_library", "source": BV, "pages": "1", "mode": "video"}
        )
        self.assertFalse(invalid["success"])
        self.assertEqual(invalid["metadata"]["error_code"], "INVALID_INPUT")

    def test_validation_and_dispatch(self) -> None:
        self.assertFalse(self.plugin.execute({"action": "list_pages"})["success"])
        self.assertFalse(self.plugin.execute({"action": "unknown"})["success"])
        self.assertEqual(dispatch({"operation": "describe_tool"})["definition"]["name"], "bilibili_subtitles")
        self.assertEqual(dispatch({"operation": "nope"})["error"].split(":")[0], "Unsupported plugin operation")
        http = dispatch({"operation": "handle_http", "http": {"method": "GET"}})["http"]
        self.assertEqual((http["status"], http["body"]["version"]), (200, "0.7.5"))
        self.assertIsInstance(http["body"]["logged_in"], bool)

    def test_open_console_returns_clickable_local_link_without_changing_state(self) -> None:
        before = self.plugin.store.load_cookies()
        definition = dispatch({"operation": "describe_tool"})["definition"]
        action = next(item for item in definition["parameters"] if item["name"] == "action")
        self.assertIn("open_console", action["enum"])
        self.assertIn("不打开浏览器", definition["description"])

        result = self.plugin.execute({"action": "open_console"})
        self.assertTrue(result["success"])
        self.assertEqual(result["metadata"]["console_url"], "http://127.0.0.1:8768/")
        self.assertEqual(result["metadata"]["entry"], "local_browser_link")
        self.assertIn("[▶ B站字幕操作台](http://127.0.0.1:8768/)", result["content"])
        self.assertIn("桌面「B站字幕操作台」", result["content"])
        self.assertEqual(self.plugin.store.load_cookies(), before)

    def test_import_failure_is_a_tool_error_not_a_crash(self) -> None:
        from deeptutor_bili_subtitles.library_import import HostImportError

        self.plugin.execute({"action": "download_subtitles", "source": BV, "pages": "1"})

        def broken_importer(*args, **kwargs) -> dict:
            raise HostImportError("模拟失败")

        self.plugin.importer = broken_importer
        result = self.plugin.execute({"action": "import_to_library", "source": BV, "pages": "1"})
        self.assertFalse(result["success"])
        self.assertIn("模拟失败", result["content"])


class ImportSourceTests(TemporaryPlugin):
    def setUp(self) -> None:
        super().setUp()
        self.client.track_results[101] = {"tracks": [track()], "need_login_subtitle": False}
        self.plugin.store.save_cookies({"SESSDATA": "private-session"})

    def _capture_importer(self) -> list[dict]:
        captured: list[dict] = []

        def importer(paths: list[str], **kwargs) -> dict:
            pages = list(kwargs.get("pages") or [])
            captured.append({"paths": paths, **kwargs})
            return {
                "ok": True,
                "workspace": {
                    "workspace_id": "rw_source",
                    "title": "B站课程｜高等数学",
                    "active_material_id": "mat_one",
                    "material_count": len(pages),
                },
                "materials": [{"material_id": f"mat_{page}", "status": "ready"} for page in pages],
            }

        self.plugin.importer = importer
        return captured

    def test_import_source_refuses_to_guess_between_all_and_current(self) -> None:
        captured = self._capture_importer()
        for arguments in (
            {"action": "import_source", "source": BV},
            {"action": "import_source", "source": BV, "scope": ""},
            {"action": "import_source", "source": BV, "scope": "everything"},
        ):
            with self.subTest(arguments=arguments):
                result = self.plugin.execute(arguments)
                self.assertFalse(result["success"])
                self.assertEqual(result["metadata"]["error_code"], "INVALID_INPUT")
                self.assertIn("全部P", result["content"])
                self.assertIn("此P", result["content"])
        self.assertEqual(captured, [])
        self.assertEqual(self.client.subtitle_calls, [])

    def test_import_source_current_only_handles_the_selected_page(self) -> None:
        captured = self._capture_importer()
        self.client.track_results[102] = {"tracks": [track()], "need_login_subtitle": False}
        result = self.plugin.execute(
            {"action": "import_source", "source": f"https://www.bilibili.com/video/{BV}?p=2", "scope": "current"}
        )
        self.assertTrue(result["success"], result)
        self.assertEqual(result["metadata"]["scope"], "current")
        self.assertEqual(result["metadata"]["requested_pages"], [2])
        self.assertEqual(result["metadata"]["imported_pages"], [2])
        self.assertEqual(result["metadata"]["downloaded_pages"], [2])
        self.assertTrue(result["metadata"]["complete"])
        self.assertEqual(result["metadata"]["workspace_id"], "rw_source")
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0]["mode"], "native")
        self.assertEqual(captured[0]["pages"], [2])
        self.assertEqual(len(self.client.subtitle_calls), 1)
        self.assertIn("「此P」", result["content"])
        self.assertIn("第 2 P", result["content"])
        self.assertNotIn("private-session", str(result))

    def test_import_source_all_downloads_and_imports_every_page(self) -> None:
        captured = self._capture_importer()
        for cid in (101, 102, 103):
            self.client.track_results[cid] = {"tracks": [track()], "need_login_subtitle": False}
        result = self.plugin.execute({"action": "import_source", "source": BV, "scope": "all"})
        self.assertTrue(result["success"], result)
        self.assertEqual(result["metadata"]["scope"], "all")
        self.assertEqual(result["metadata"]["requested_pages"], [1, 2, 3])
        self.assertEqual(result["metadata"]["downloaded_pages"], [1, 2, 3])
        self.assertEqual(result["metadata"]["imported_pages"], [1, 2, 3])
        self.assertEqual(result["metadata"]["failed_pages"], [])
        self.assertEqual(result["metadata"]["pending_pages"], [])
        self.assertTrue(result["metadata"]["complete"])
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0]["pages"], [1, 2, 3])
        self.assertEqual(len(self.client.subtitle_calls), 3)
        self.assertIn("已按「全部P」导入", result["content"])
        self.assertIn("3/3", result["content"])
        self.assertIn("下方时间轴", result["content"])
        self.assertNotIn("B 站内嵌播放器", result["content"])
        self.assertNotIn("private-session", str(result))

    def test_import_source_all_reuses_saved_pages_without_redownloading(self) -> None:
        captured = self._capture_importer()
        for cid in (101, 102, 103):
            self.client.track_results[cid] = {"tracks": [track()], "need_login_subtitle": False}
        self.plugin.execute({"action": "download_subtitles", "source": BV, "pages": "1-3"})
        calls_before = len(self.client.subtitle_calls)
        result = self.plugin.execute({"action": "import_source", "source": BV, "scope": "all"})
        self.assertTrue(result["success"], result)
        self.assertEqual(result["metadata"]["downloaded_pages"], [])
        self.assertEqual(result["metadata"]["cached_pages"], [1, 2, 3])
        self.assertEqual(len(self.client.subtitle_calls), calls_before)
        self.assertEqual(captured[0]["pages"], [1, 2, 3])
        self.assertTrue(result["metadata"]["complete"])

    def test_import_source_requires_at_least_one_available_subtitle(self) -> None:
        captured = self._capture_importer()
        self.client.track_results[101] = {"tracks": [], "need_login_subtitle": False}
        result = self.plugin.execute({"action": "import_source", "source": BV, "scope": "current"})
        self.assertFalse(result["success"])
        self.assertEqual(result["metadata"]["error_code"], "NO_SUBTITLES")
        self.assertIn("没有可导入的字幕", result["content"])
        self.assertEqual(captured, [])


if __name__ == "__main__":
    unittest.main()
