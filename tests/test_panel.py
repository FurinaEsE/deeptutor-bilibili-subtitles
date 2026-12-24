from __future__ import annotations

from collections import deque
import http.client
import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from urllib.request import urlopen

from deeptutor_bili_subtitles import __version__
from deeptutor_bili_subtitles.panel import (
    PanelController,
    PanelHTTPServer,
    _shortcut_specs,
)
from deeptutor_bili_subtitles.store import PluginStore


BV = "BV1mN411r7VM"
TOKEN = "unit-test-panel-token"


class StubPlugin:
    """Only the worker boundary is stubbed; all panel logic is real."""

    def __init__(self, root: Path) -> None:
        self.store = PluginStore(root / "data", root / "frontend")
        self.calls: list[dict] = []
        self.responses: dict[str, deque] = {}

    def queue(self, action: str, *results: dict) -> None:
        self.responses.setdefault(action, deque()).extend(results)

    def execute(self, arguments: dict) -> dict:
        self.calls.append(dict(arguments))
        action = str(arguments.get("action") or "")
        pending = self.responses.get(action)
        if pending:
            return pending.popleft()
        return {"success": False, "content": f"unexpected action: {action}", "metadata": {}}


def response(success: bool, metadata: dict | None = None, content: str = "") -> dict:
    return {"success": success, "content": content, "metadata": metadata or {}}


class PanelControllerCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plugin = StubPlugin(self.root)
        self.store = self.plugin.store
        self.controller = PanelController(
            self.plugin,
            token=TOKEN,
            port=8768,
            version=__version__,
            deep_tutor_url="http://localhost:3782/",
            now=lambda: 1000.0,
        )

    def call(
        self,
        method: str,
        path: str,
        *,
        payload: object | None = None,
        token: str | None = TOKEN,
        origin: str = "",
        raw_body: bytes | None = None,
    ) -> tuple[int, dict, dict]:
        headers: dict[str, str] = {}
        if token is not None:
            headers["X-Panel-Token"] = token
        if origin:
            headers["Origin"] = origin
        body = raw_body if raw_body is not None else (
            json.dumps(payload or {}, ensure_ascii=False).encode("utf-8") if payload is not None else b"{}"
        )
        status, content_type, data, _extra = self.controller.request(
            method, path, headers=headers, body=body
        )
        self.assertEqual(content_type.split(";")[0], "application/json")
        return status, json.loads(data.decode("utf-8")), {"content_type": content_type}

    def post(self, path: str, payload: dict | None = None, **kwargs) -> tuple[int, dict]:
        status, data, _ = self.call("POST", path, payload=payload, **kwargs)
        return status, data

    # ------------------------------------------------------------- pages & headers
    def test_index_inserts_token_and_serves_only_allowlisted_assets(self) -> None:
        status, content_type, data, _ = self.controller.request("GET", "/")
        page = data.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertEqual(content_type, "text/html; charset=utf-8")
        self.assertIn('name="panel-token" content="unit-test-panel-token"', page)
        self.assertIn("B站字幕操作台", page)
        self.assertIn("变成可点击的流程", page)
        self.assertNotIn("__PANEL_", page)
        self.assertNotIn("__DEEPTUTOR_URL__", page)

        for path, ctype in (
            ("/assets/panel.css", "text/css; charset=utf-8"),
            ("/assets/panel.js", "text/javascript; charset=utf-8"),
        ):
            status, actual_type, body, _ = self.controller.request("GET", path)
            self.assertEqual((status, actual_type), (200, ctype))
            self.assertGreater(len(body), 1000)
        status, _, _, _ = self.controller.request("GET", "/assets/../panel.py")
        self.assertEqual(status, 404)
        headers = self.controller.security_headers()
        self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(headers["Cache-Control"], "no-store")

    # ------------------------------------------------------------------ safe state
    def test_state_exposes_inventory_but_never_cookie_values(self) -> None:
        self.store.save_cookies({"SESSDATA": "private-session", "bili_jct": "private-csrf"})
        self.store.save_account({"uname": "薄荷的逗猫棒"})
        self.store.save_pending({"expires_at": 1120.0})
        self.store.save_qr_svg("<svg/>")
        directory = self.store.download_dir(BV)
        directory.mkdir(parents=True)
        (directory / "cues.json").write_text("{}", encoding="utf-8")
        self.store.save_download(
            BV,
            {
                "bvid": BV,
                "title": "高等数学",
                "owner": "框框老师",
                "total_pages": 12,
                "pages": {
                    "2": {"page": 2, "title": "第二讲", "cue_count": 42},
                    "1": {"page": 1, "title": "第一讲", "cue_count": 7},
                },
            },
        )
        status, _, data, _ = self.controller.request("GET", "/api/state")
        state = json.loads(data.decode("utf-8"))
        text = data.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertTrue(state["ok"])
        self.assertEqual(state["version"], __version__)
        self.assertTrue(state["logged_in"])
        self.assertEqual(state["username"], "薄荷的逗猫棒")
        self.assertTrue(state["pending_login"])
        self.assertEqual(state["login_expires_in_seconds"], 120.0)
        self.assertEqual(state["panel_url"], "http://127.0.0.1:8768/")
        self.assertEqual(state["deep_tutor_url"], "http://localhost:3782")
        self.assertEqual([page["page"] for page in state["downloads"][0]["pages"]], [1, 2])
        self.assertTrue(state["downloads"][0]["has_native_timeline"])
        self.assertNotIn("private-session", text)
        self.assertNotIn("private-csrf", text)

        status, _, _, _ = self.controller.request("GET", "/api/login/qr.svg")
        self.assertEqual(status, 200)
        self.store.clear_pending()
        status, _, qr_body, _ = self.controller.request("GET", "/api/login/qr.svg")
        self.assertEqual(status, 404)
        self.assertEqual(json.loads(qr_body)["metadata"]["error_code"], "QR_NOT_FOUND")

    def test_metadata_redaction_is_defence_in_depth(self) -> None:
        clean = self.controller._public_result(
            response(True, {"username": "同学", "cookies": "private", "SESSDATA": "private"})
        )
        self.assertEqual(clean["metadata"], {"username": "同学"})

    # ---------------------------------------------------------------- post guards
    def test_mutating_requests_require_local_session_and_origin(self) -> None:
        status, data = self.post("/api/logout", token=None)
        self.assertEqual((status, data["metadata"]["error_code"]), (401, "PANEL_TOKEN_INVALID"))
        status, data = self.post("/api/logout", token="wrong")
        self.assertEqual((status, data["metadata"]["error_code"]), (401, "PANEL_TOKEN_INVALID"))
        status, data = self.post("/api/logout", origin="https://evil.example")
        self.assertEqual((status, data["metadata"]["error_code"]), (403, "PANEL_ORIGIN_INVALID"))
        self.plugin.queue("logout", response(True, {"state": "logged_out"}))
        self.plugin.queue("logout", response(True, {"state": "logged_out"}))
        status, data = self.post("/api/logout", origin="http://127.0.0.1:8768")
        self.assertEqual((status, data["success"]), (200, True))
        self.assertEqual(self.plugin.calls[-1], {"action": "logout"})
        # A POST with an empty/missing Origin remains usable for non-browser local clients.
        status, data = self.post("/api/logout")
        self.assertEqual((status, data["success"]), (200, True))
        self.assertEqual(len(self.plugin.calls), 2)

        for raw in (b"not-json", b"[]", b"null"):
            status, data = self.post("/api/pages", raw_body=raw)
            self.assertEqual((status, data["metadata"]["error_code"]), (400, "INVALID_JSON"))
        status, data = self.post("/api/pages", {"source": "  "})
        self.assertEqual((status, data["metadata"]["error_code"]), (400, "INVALID_INPUT"))
        status, data = self.call("DELETE", "/api/state")[0:2]
        self.assertEqual((status, data["metadata"]["error_code"]), (405, "METHOD_NOT_ALLOWED"))

    # ------------------------------------------------------------- login & pages
    def test_login_routes_forward_to_worker_and_do_not_echo_credentials(self) -> None:
        self.plugin.queue("login_start", response(True, {"state": "waiting", "expires_in_seconds": 180}))
        self.plugin.queue("login_status", response(True, {"state": "logged_in", "username": "同学"}))
        self.plugin.queue("logout", response(True, {"state": "logged_out"}))
        status, data = self.post("/api/login/start")
        self.assertEqual((status, data["success"], data["metadata"]["state"]), (200, True, "waiting"))
        status, data = self.post("/api/login/status")
        self.assertEqual((status, data["metadata"]["username"]), (200, "同学"))
        status, data = self.post("/api/logout")
        self.assertEqual((status, data["success"]), (200, True))
        self.assertEqual(
            [call["action"] for call in self.plugin.calls],
            ["login_start", "login_status", "logout"],
        )

    def test_pages_and_import_workspace_url(self) -> None:
        pages = {
            "bvid": BV,
            "title": "高等数学",
            "owner": "老师",
            "total_pages": 2,
            "pages": [
                {"page": 1, "title": "极限", "duration_seconds": 12.5},
                {"page": 2, "title": "连续", "duration_seconds": 9},
            ],
        }
        self.plugin.queue("list_pages", response(True, pages, "找到了 2 个分P"))
        status, data = self.post("/api/pages", {"source": f"  {BV}  "})
        self.assertEqual((status, data["metadata"]["pages"][0]["title"]), (200, "极限"))
        self.assertEqual(self.plugin.calls[-1], {"action": "list_pages", "source": BV})

        self.plugin.queue(
            "import_to_library",
            response(
                True,
                {
                    "bvid": BV,
                    "mode": "native",
                    "native_timed": True,
                    "workspace_id": "rw_abc/123",
                    "imported_pages": [1, 2],
                    "not_downloaded": [],
                },
            ),
        )
        status, data = self.post("/api/import", {"source": BV, "pages": "1,2", "mode": "native"})
        self.assertEqual(status, 200)
        self.assertEqual(data["metadata"]["workspace_id"], "rw_abc/123")
        self.assertEqual(
            data["metadata"]["workspace_url"],
            "http://localhost:3782/learning/reading/rw_abc%2F123?workspace=",
        )
        self.assertEqual(
            self.plugin.calls[-1],
            {"action": "import_to_library", "source": BV, "pages": "1,2", "mode": "native"},
        )
        self.plugin.queue(
            "import_to_library",
            response(False, {"bvid": BV, "mode": "native", "not_downloaded": [2]}, "缺字幕"),
        )
        status, data = self.post("/api/import", {"source": BV, "pages": "1,2", "mode": "native"})
        self.assertEqual((status, data["success"], data["metadata"]["not_downloaded"]), (200, False, [2]))
        self.assertNotIn("workspace_url", data["metadata"])

    # ----------------------------------------------------------- download batching
    def test_download_automatically_uses_remaining_pages_without_force(self) -> None:
        self.plugin.queue(
            "download_subtitles",
            response(
                True,
                {"newly_downloaded": [1], "already_saved": [], "failed": [], "pending_pages": [2, 3]},
                "第 1 轮",
            ),
            response(
                True,
                {"newly_downloaded": [2], "already_saved": [3], "failed": [], "pending_pages": []},
                "第 2 轮",
            ),
        )
        status, data = self.post("/api/download", {"source": BV, "pages": "1,2,3", "force": True})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertTrue(data["success"])
        metadata = data["metadata"]
        self.assertEqual(metadata["newly_downloaded"], [1, 2])
        self.assertEqual(metadata["already_saved"], [3])
        self.assertEqual(metadata["pending_pages"], [])
        self.assertEqual(metadata["passes"], 2)
        self.assertIn("自动分批处理 2 轮", data["content"])
        self.assertEqual(self.plugin.calls[0]["force"], True)
        self.assertEqual(self.plugin.calls[1]["force"], False)
        self.assertEqual(self.plugin.calls[1]["pages"], "2,3")

    def test_download_reports_partial_progress_and_stops_without_progress(self) -> None:
        self.plugin.queue(
            "download_subtitles",
            response(
                True,
                {"newly_downloaded": [1], "failed": [{"page": 2, "error": "no track"}], "pending_pages": [2]},
                "还有分P未处理",
            ),
            response(True, {"newly_downloaded": [], "already_saved": [], "pending_pages": [2]}, "仍未取得"),
        )
        status, data = self.post("/api/download", {"source": BV, "pages": "1,2"})
        self.assertEqual(status, 200)
        self.assertFalse(data["success"])
        self.assertEqual(data["metadata"]["newly_downloaded"], [1])
        self.assertEqual(data["metadata"]["pending_pages"], [2])
        self.assertEqual(data["metadata"]["failed"], [{"page": 2, "error": "no track"}])
        self.assertEqual(data["metadata"]["passes"], 2)
        self.assertIn("本轮没有取得新字幕", data["content"])
        self.assertIn("仍有待处理分P", data["content"])

        self.plugin.queue("download_subtitles", response(False, {"error_code": "NO_SUBTITLES"}, "没有字幕"))
        status, data = self.post("/api/download", {"source": BV, "pages": "1,2"})
        self.assertEqual((status, data["success"], data["metadata"]["error_code"]), (200, False, "NO_SUBTITLES"))
        self.assertEqual(data["metadata"]["newly_downloaded"], [])

    def test_download_validates_input_and_sanitizes_worker_metadata(self) -> None:
        self.plugin.queue(
            "download_subtitles",
            response(
                True,
                {
                    "newly_downloaded": [1],
                    "already_saved": [],
                    "pending_pages": [],
                    "cookies": "private",
                    "bili_jct": "private",
                },
            ),
        )
        status, data = self.post("/api/download", {"source": BV, "pages": "1"})
        self.assertEqual(status, 200)
        self.assertNotIn("private", json.dumps(data, ensure_ascii=False))
        self.assertNotIn("cookies", data["metadata"])

        calls_before = len(self.plugin.calls)
        status, data = self.post("/api/download", {"source": "  "})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertFalse(data["success"])
        self.assertEqual(data["metadata"]["error_code"], "INVALID_INPUT")
        self.assertEqual(len(self.plugin.calls), calls_before)

    def test_worker_exception_is_generic_and_does_not_leak_details(self) -> None:
        def explode(_arguments: dict) -> dict:
            raise RuntimeError("private cookie value must never leak")

        self.plugin.execute = explode  # type: ignore[method-assign]
        status, data = self.post("/api/login/status")
        self.assertEqual((status, data["ok"]), (500, False))
        self.assertEqual(data["metadata"]["error_code"], "PANEL_ACTION_FAILED")
        self.assertNotIn("private cookie", json.dumps(data, ensure_ascii=False))

    # ----------------------------------------------------------------- BiliSail
    def test_bilisail_routes_and_state_failure_envelopes(self) -> None:
        opened = {"source": "BiliSail", "already_running": True, "pid": 321}
        self.plugin.queue("bilisail_open", response(True, opened, "BiliSail 已在运行"))
        self.plugin.queue(
            "bilisail_current",
            response(
                True,
                {
                    "source": "BiliSail",
                    "progress": {"bvid": BV, "position_seconds": 42.0},
                    "transcript": {"available": False, "reason": "MISSING_CUES"},
                },
            ),
        )
        self.plugin.queue(
            "bilisail_current",
            response(False, {"error_code": "BILISAIL_NO_PROGRESS", "source": "BiliSail"}, "还没有进度"),
        )
        status, data = self.post("/api/bilisail/open")
        self.assertEqual((status, data["metadata"]["already_running"]), (200, True))
        status, data = self.post("/api/bilisail/current", {"source": f" {BV} "})
        self.assertEqual((status, data["metadata"]["progress"]["bvid"]), (200, BV))
        self.assertEqual(self.plugin.calls[-1], {"action": "bilisail_current", "source": BV})
        status, data = self.post("/api/bilisail/current", {"source": ""})
        self.assertFalse(data["success"])
        self.assertEqual(data["metadata"]["error_code"], "BILISAIL_NO_PROGRESS")
        self.assertEqual(self.plugin.calls[-1], {"action": "bilisail_current", "source": ""})

    def test_unknown_and_shutdown_routes_do_not_call_worker(self) -> None:
        before = len(self.plugin.calls)
        for path in ("/api/shutdown", "/api/unknown"):
            status, data = self.post(path)
            self.assertEqual((status, data["metadata"]["error_code"]), (404, "NOT_FOUND"))
        self.assertEqual(len(self.plugin.calls), before)
        self.assertEqual(self.controller.request("GET", "/favicon.ico")[0], 204)


class PanelSocketTests(unittest.TestCase):
    def test_loopback_http_rejects_foreign_host_and_serves_state(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plugin = StubPlugin(root)
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = int(probe.getsockname()[1])
            controller = PanelController(plugin, token=TOKEN, port=port)
            server = PanelHTTPServer(("127.0.0.1", port), controller)
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            try:
                with urlopen(f"http://127.0.0.1:{port}/api/state", timeout=3) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                    self.assertEqual(payload["version"], __version__)
                    self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
                connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
                connection.request("GET", "/api/state", headers={"Host": "evil.example"})
                reply = connection.getresponse()
                self.assertEqual(reply.status, 403)
                reply.read()
                connection.close()
                connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
                connection.request(
                    "POST", "/api/logout", body=b"{}", headers={"Content-Type": "application/json"}
                )
                reply = connection.getresponse()
                self.assertEqual(reply.status, 401)
                reply.read()
                connection.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)
                self.assertFalse(thread.is_alive())


class ShortcutSpecTests(unittest.TestCase):
    def test_shortcut_arguments_cover_desktop_start_menu_and_silent_startup(self) -> None:
        specs = _shortcut_specs(Path("C:/plugin/python.exe"), 8768)
        self.assertEqual(len(specs), 3)
        self.assertTrue(all(args.startswith("-m deeptutor_bili_subtitles.panel --port 8768") for _, args in specs))
        self.assertTrue(specs[0][0].name.endswith("B站字幕操作台.lnk"))
        self.assertIn("Startup", specs[2][0].parts)
        self.assertTrue(specs[2][1].endswith(" --no-browser"))
        self.assertNotIn("--no-browser", specs[0][1])


if __name__ == "__main__":
    unittest.main()
