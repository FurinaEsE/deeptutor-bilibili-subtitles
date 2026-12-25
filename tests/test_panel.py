from __future__ import annotations

import copy
import json
from pathlib import Path
import tempfile
import unittest

from deeptutor_bili_subtitles.panel import PanelController
from deeptutor_bili_subtitles.store import PluginStore


BV = "BV1mN411r7VM"


class FakePlugin:
    """Only the state store and worker boundary are needed by the panel."""

    def __init__(self, root: Path) -> None:
        self.store = PluginStore(root / "data", root / "frontend")
        self.calls: list[dict] = []
        self.result: dict = {
            "success": True,
            "content": "操作完成",
            "metadata": {"state": "ok"},
        }

    def execute(self, arguments: dict) -> dict:
        self.calls.append(dict(arguments))
        return copy.deepcopy(self.result)


class FakeEmbedService:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []

    def payload(self, bvid: str, page: int) -> dict:
        self.calls.append((bvid, page))
        return {"ok": True, "bvid": bvid, "page": page, "subtitles": [], "danmaku": []}


class PanelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plugin = FakePlugin(self.root)
        self.embed = FakeEmbedService()
        self.token = "test-panel-token"
        self.port = 8768
        self.controller = PanelController(
            self.plugin,
            token=self.token,
            port=self.port,
        version="0.7.0-test",
            deep_tutor_url="http://localhost:3782/",
            embed_service=self.embed,
            now=lambda: 1000.0,
        )

    def _headers(self, token: str | None = "valid", origin: str | None = "valid") -> dict[str, str]:
        headers: dict[str, str] = {}
        if token == "valid":
            headers["x-panel-token"] = self.token
        elif token is not None:
            headers["x-panel-token"] = token
        if origin == "valid":
            headers["origin"] = f"http://127.0.0.1:{self.port}"
        elif origin is not None:
            headers["origin"] = origin
        return headers

    def _get(self, path: str):
        return self.controller.request("GET", path)

    def _post(
        self,
        path: str,
        payload: object | None = None,
        *,
        raw: bytes | None = None,
        token: str | None = "valid",
        origin: str | None = "valid",
    ):
        body = raw if raw is not None else (
            json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else b""
        )
        return self.controller.request(
            "POST", path, headers=self._headers(token, origin), body=body
        )

    @staticmethod
    def _json(response) -> dict:
        return json.loads(response[2].decode("utf-8"))

    # -------------------------------------------------------------- safe state
    def test_state_is_safe_and_reports_login_and_pending_expiry(self) -> None:
        response = self._get("/api/state")
        self.assertEqual((response[0], response[1]), (200, "application/json; charset=utf-8"))
        initial = self._json(response)
        self.assertEqual(
            {key: initial[key] for key in ("version", "logged_in", "pending_login", "busy")},
        {"version": "0.7.0-test", "logged_in": False, "pending_login": False, "busy": False},
        )
        self.assertEqual(initial["deep_tutor_url"], "http://localhost:3782")
        self.assertEqual(initial["panel_url"], "http://127.0.0.1:8768/")
        self.assertNotIn("downloads", initial)
        self.assertNotIn("bilisail", initial)

        self.plugin.store.save_cookies({"SESSDATA": "private-session", "bili_jct": "private-csrf"})
        self.plugin.store.save_account({"uname": "测试同学", "mid": "42"})
        self.plugin.store.save_pending({"key": "private-pending", "expires_at": 1060.0})
        response = self._get("/api/state")
        state = self._json(response)
        self.assertEqual(
            (state["logged_in"], state["username"], state["pending_login"]),
            (True, "测试同学", True),
        )
        self.assertEqual(state["login_expires_in_seconds"], 60.0)
        self.assertNotIn("private-session", response[2].decode("utf-8"))
        self.assertNotIn("private-csrf", response[2].decode("utf-8"))
        self.assertNotIn("private-pending", response[2].decode("utf-8"))

    # ------------------------------------------------------------ static assets
    def test_index_is_rendered_with_token_version_and_only_new_controls(self) -> None:
        response = self._get("/")
        self.assertEqual(response[0], 200)
        page = response[2].decode("utf-8")
        for placeholder in ("__PANEL_TOKEN__", "__PANEL_VERSION__", "__DEEPTUTOR_URL__", "__PANEL_PORT__"):
            self.assertNotIn(placeholder, page)
        for expected in (
            self.token,
            "0.7.0-test",
            "http://localhost:3782",
            "/assets/panel.js",
            "/assets/panel.css",
            'id="btnImport"',
            'id="scopeDialog"',
            'id="btnScopeAll"',
            'id="btnScopeCurrent"',
            'id="btnLogout"',
        ):
            self.assertIn(expected, page)
        for removed in ("BiliSail", "downloadsPanel", "pagesPanel", "导入原生定时媒体"):
            self.assertNotIn(removed, page)

        js_response = self._get("/assets/panel.js")
        self.assertEqual(js_response[0], 200)
        script = js_response[2].decode("utf-8")
        for expected in (
            "/api/state",
            "/api/login/start",
            "/api/login/status",
            "/api/logout",
            "/api/import",
            "scopeDialog.showModal",
            "btnScopeAll",
            "btnScopeCurrent",
        ):
            self.assertIn(expected, script)
        for removed in ("/api/pages", "/api/download", "/api/bilisail", "/api/library", "/api/reset"):
            self.assertNotIn(removed, script)

    def test_old_pages_and_bilisail_apis_are_gone(self) -> None:
        for path in (
            "/api/pages",
            "/api/import-to-library",
            "/api/bilisail/open",
            "/api/bilisail/progress",
            "/api/library/import",
            "/api/state/downloads",
            "/assets/../panel.py",
            "/api/nope",
        ):
            with self.subTest(method="GET", path=path):
                response = self._get(path)
                self.assertEqual((response[0], self._json(response)["metadata"]["error_code"]), (404, "NOT_FOUND"))
            with self.subTest(method="POST", path=path):
                response = self._post(path, {})
                self.assertEqual((response[0], self._json(response)["metadata"]["error_code"]), (404, "NOT_FOUND"))
        self.assertEqual(self.plugin.calls, [])

    # -------------------------------------------------------- POST guard checks
    def test_state_changing_requests_require_token_and_same_origin(self) -> None:
        for token in (None, "", "wrong"):
            with self.subTest(token=token):
                response = self._post("/api/logout", token=token)
                self.assertEqual(response[0], 401)
                self.assertEqual(self._json(response)["metadata"]["error_code"], "PANEL_TOKEN_INVALID")
        response = self._post("/api/logout", origin="https://evil.example")
        self.assertEqual(response[0], 403)
        self.assertEqual(self._json(response)["metadata"]["error_code"], "PANEL_ORIGIN_INVALID")
        self.assertEqual(self.plugin.calls, [])

        # The Electron renderer may omit Origin on same-process fetch; the
        # random capability token is still mandatory and sufficient.
        response = self._post("/api/logout", origin=None)
        self.assertEqual(response[0], 200)
        self.assertEqual(self.plugin.calls[-1], {"action": "logout"})
        response = self._post("/api/logout", origin="http://localhost:8768")
        self.assertEqual(response[0], 200)

    def test_malformed_oversize_and_busy_requests_fail_closed(self) -> None:
        response = self._post("/api/import", raw=b"{" + b" " * 20)
        self.assertEqual((response[0], self._json(response)["metadata"]["error_code"]), (400, "INVALID_JSON"))
        response = self._post("/api/import", payload=["not", "an", "object"])
        self.assertEqual((response[0], self._json(response)["metadata"]["error_code"]), (400, "INVALID_JSON"))
        response = self._post("/api/import", raw=b"x" * (64 * 1024 + 1))
        self.assertEqual((response[0], self._json(response)["metadata"]["error_code"]), (413, "REQUEST_TOO_LARGE"))
        self.assertEqual(self.plugin.calls, [])

        self.assertTrue(self.controller._lock.acquire(blocking=False))
        try:
            response = self._post("/api/logout")
        finally:
            self.controller._lock.release()
        self.assertEqual((response[0], self._json(response)["metadata"]["error_code"]), (409, "PANEL_BUSY"))
        self.assertEqual(self.plugin.calls, [])

    # ------------------------------------------------------------ login routes
    def test_login_and_logout_routes_dispatch_and_filter_credentials(self) -> None:
        self.plugin.result = {
            "success": True,
            "content": "已完成",
            "sources": [],
            "metadata": {
                "state": "logged_in",
                "username": "测试同学",
                "safe": "visible",
                "cookies": {"SESSDATA": "secret"},
                "cookie": "secret",
                "SESSDATA": "secret",
                "bili_jct": "secret",
                "DedeUserID": "42",
            },
        }
        for path, action in (
            ("/api/login/start", "login_start"),
            ("/api/login/status", "login_status"),
            ("/api/logout", "logout"),
        ):
            with self.subTest(path=path):
                response = self._post(path)
                self.assertEqual(response[0], 200)
                payload = self._json(response)
                self.assertTrue(payload["ok"])
                self.assertEqual(payload["metadata"], {"state": "logged_in", "username": "测试同学", "safe": "visible"})
                self.assertNotIn("secret", response[2].decode("utf-8"))
                self.assertEqual(self.plugin.calls[-1], {"action": action})

    def test_qr_svg_is_served_only_when_generated(self) -> None:
        response = self._get("/api/login/qr.svg")
        self.assertEqual((response[0], self._json(response)["metadata"]["error_code"]), (404, "QR_NOT_FOUND"))
        self.plugin.store.save_qr_svg("<svg xmlns='http://www.w3.org/2000/svg'></svg>")
        response = self._get("/api/login/qr.svg")
        self.assertEqual((response[0], response[1]), (200, "image/svg+xml; charset=utf-8"))
        self.assertIn(b"<svg", response[2])

    # ---------------------------------------------------------------- imports
    def test_import_requires_source_and_explicit_scope_and_never_guesses(self) -> None:
        cases = (
            ({}, "INVALID_INPUT"),
            ({"source": "   "}, "INVALID_INPUT"),
            ({"source": BV}, "SCOPE_REQUIRED"),
            ({"source": BV, "scope": ""}, "SCOPE_REQUIRED"),
            ({"source": BV, "scope": "everything"}, "SCOPE_REQUIRED"),
        )
        for payload, code in cases:
            with self.subTest(payload=payload):
                response = self._post("/api/import", payload)
                self.assertEqual(response[0], 400)
                self.assertEqual(self._json(response)["metadata"]["error_code"], code)
        self.assertEqual(self.plugin.calls, [])
        description = __import__(
            "deeptutor_bili_subtitles.worker", fromlist=["TOOL_DEFINITION"]
        ).TOOL_DEFINITION
        self.assertIn("必须先询问清楚，不能擅自选择", description["description"])
        scope = next(item for item in description["parameters"] if item["name"] == "scope")
        self.assertEqual(scope["enum"], ["all", "current"])
        self.assertIn("必须先询问", scope["description"])

    def test_import_all_and_current_pass_scope_and_add_workspace_url(self) -> None:
        self.plugin.result = {
            "success": True,
            "content": "导入成功",
            "metadata": {
                "bvid": BV,
                "scope": "all",
                "workspace_id": "rw_abc123",
                "imported_pages": [1, 2],
                "complete": True,
            },
        }
        response = self._post("/api/import", {"source": f"  https://www.bilibili.com/video/{BV}/?p=2  ", "scope": "all"})
        self.assertEqual(response[0], 200)
        result = self._json(response)
        self.assertTrue(result["success"])
        self.assertEqual(self.plugin.calls[-1], {
            "action": "import_source",
            "source": f"https://www.bilibili.com/video/{BV}/?p=2",
            "scope": "all",
        })
        self.assertEqual(
            result["metadata"]["workspace_url"],
            "http://localhost:3782/learning/reading/rw_abc123?workspace=",
        )

        response = self._post("/api/import", {"source": BV, "scope": "CURRENT"})
        self.assertEqual(response[0], 200)
        self.assertEqual(self.plugin.calls[-1], {"action": "import_source", "source": BV, "scope": "current"})
        self.assertEqual(self._json(response)["metadata"]["workspace_url"], result["metadata"]["workspace_url"])

    def test_failed_import_does_not_expose_a_workspace_link(self) -> None:
        self.plugin.result = {
            "success": False,
            "content": "没有可导入的字幕分P。",
            "metadata": {"error_code": "NO_SUBTITLES", "workspace_id": "rw_should_not_link"},
        }
        response = self._post("/api/import", {"source": BV, "scope": "all"})
        self.assertEqual(response[0], 200)
        result = self._json(response)
        self.assertFalse(result["success"])
        self.assertNotIn("workspace_url", result["metadata"])
        self.assertEqual(result["metadata"]["error_code"], "NO_SUBTITLES")

    def test_worker_exception_becomes_safe_action_error(self) -> None:
        def broken(arguments):
            raise RuntimeError("do-not-leak-internal-detail")

        self.plugin.execute = broken  # type: ignore[method-assign]
        response = self._post("/api/logout")
        self.assertEqual((response[0], self._json(response)["metadata"]["error_code"]), (500, "PANEL_ACTION_FAILED"))
        self.assertNotIn(b"do-not-leak-internal-detail", response[2])

    def test_embedded_player_keeps_only_authenticated_local_route(self) -> None:
        response = self._get("/embed?bvid=ignored")
        self.assertEqual((response[0], response[1]), (200, "text/html; charset=utf-8"))
        self.assertNotIn("ignored", response[2].decode("utf-8"))
        response = self._get(f"/api/embed/player?bvid={BV}&p=2")
        self.assertEqual(response[0], 200)
        self.assertEqual(self.embed.calls, [(BV, 2)])
        self.assertEqual(self._json(response)["ok"], True)


if __name__ == "__main__":
    unittest.main()
