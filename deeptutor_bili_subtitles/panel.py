"""Local, clickable control panel for the Bilibili subtitle plugin.

The DeepTutor plugin frontend is deliberately served in a sandbox without
network or form permissions. This module therefore provides a companion UI on
loopback only. It reuses the same worker actions as the conversational tool;
it does not duplicate login, download, or import logic.

Run it with the plugin's managed Python::

    python -m deeptutor_bili_subtitles.panel

All state-changing HTTP calls require a random per-process token in
``X-Panel-Token``. The server binds to 127.0.0.1 only and serves a strict CSP.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping
import errno
import hmac
import html
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlsplit
import webbrowser

from . import __version__
from .worker import SubtitlesPlugin


DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8768
SHORTCUT_NAME = "B站字幕操作台.lnk"
_ASSETS = {
    "/assets/panel.css": ("panel.css", "text/css; charset=utf-8"),
    "/assets/panel.js": ("panel.js", "text/javascript; charset=utf-8"),
}
_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; "
    "img-src 'self' data:; connect-src 'self'; font-src 'self'; "
    "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
_MAX_BODY = 64 * 1024


def _js(payload: Mapping[str, Any], status: int = 200) -> tuple[int, str, bytes, dict[str, str]]:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return status, "application/json; charset=utf-8", body, {}


def _error(message: str, status: int, code: str) -> tuple[int, str, bytes, dict[str, str]]:
    return _js(
        {
            "ok": False,
            "success": False,
            "content": message,
            "metadata": {"error_code": code},
        },
        status,
    )


class PanelController:
    """Pure request dispatcher so the panel can be tested without sockets."""

    def __init__(
        self,
        plugin: SubtitlesPlugin | None = None,
        *,
        token: str | None = None,
        port: int = DEFAULT_PORT,
        version: str = __version__,
        deep_tutor_url: str = "http://localhost:3782",
        assets_dir: Path | str | None = None,
        now: Callable[[], float] = time.time,
        max_batch_passes: int = 30,
    ) -> None:
        self.plugin = plugin or SubtitlesPlugin()
        self.token = token or secrets.token_urlsafe(32)
        self.port = int(port)
        self.version = str(version)
        self.deep_tutor_url = deep_tutor_url.rstrip("/")
        self.assets_dir = Path(assets_dir) if assets_dir else Path(__file__).resolve().parent / "panel_assets"
        self.now = now
        self.max_batch_passes = max(1, int(max_batch_passes))
        self._lock = threading.Lock()
        self._origins = {
            f"http://127.0.0.1:{self.port}",
            f"http://localhost:{self.port}",
        }

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _public_result(result: Mapping[str, Any]) -> dict[str, Any]:
        metadata = dict(result.get("metadata") or {})
        # Defence in depth: worker results never contain credentials, and the
        # panel never accepts a credential-shaped field from plugin metadata.
        for key in ("cookies", "cookie", "SESSDATA", "bili_jct", "DedeUserID"):
            metadata.pop(key, None)
        return {
            "ok": True,
            "success": bool(result.get("success")),
            "content": str(result.get("content") or ""),
            "metadata": metadata,
        }

    @staticmethod
    def _busy() -> tuple[int, str, bytes, dict[str, str]]:
        return _error("另一项操作正在进行，请等它完成后再点击。", 409, "PANEL_BUSY")

    def _run(self, action: Callable[[], Mapping[str, Any]]) -> tuple[int, str, bytes, dict[str, str]]:
        if not self._lock.acquire(blocking=False):
            return self._busy()
        try:
            try:
                return _js(self._public_result(action()))
            except Exception as exc:  # keep the local UI usable after a bad action
                return _error(
                    f"操作失败（{type(exc).__name__}）。请刷新页面后重试；不会显示任何登录凭据。",
                    500,
                    "PANEL_ACTION_FAILED",
                )
        finally:
            self._lock.release()

    def _execute(self, arguments: Mapping[str, Any]) -> tuple[int, str, bytes, dict[str, str]]:
        return self._run(lambda: self.plugin.execute(arguments))

    # ------------------------------------------------------------ safe state API
    def _downloads(self) -> list[dict[str, Any]]:
        store = self.plugin.store
        root = store.data_dir / "subtitles"
        if not root.is_dir():
            return []
        rows: list[dict[str, Any]] = []
        for directory in root.iterdir():
            if not directory.is_dir():
                continue
            bvid = directory.name
            aggregate = store.load_download(bvid)
            if not isinstance(aggregate, Mapping):
                continue
            raw_pages = aggregate.get("pages")
            pages: list[dict[str, Any]] = []
            if isinstance(raw_pages, Mapping):
                for key, item in raw_pages.items():
                    if not isinstance(item, Mapping):
                        continue
                    try:
                        page_number = int(item.get("page") or key)
                    except (TypeError, ValueError):
                        continue
                    pages.append(
                        {
                            "page": page_number,
                            "title": str(item.get("title") or ""),
                            "cue_count": int(item.get("cue_count") or 0),
                        }
                    )
            pages.sort(key=lambda item: item["page"])
            try:
                updated = directory.stat().st_mtime
            except OSError:
                updated = 0.0
            rows.append(
                {
                    "bvid": str(aggregate.get("bvid") or bvid),
                    "title": str(aggregate.get("title") or bvid),
                    "owner": str(aggregate.get("owner") or ""),
                    "total_pages": int(aggregate.get("total_pages") or len(pages)),
                    "saved_pages": len(pages),
                    "has_native_timeline": store.cues_path(bvid).is_file(),
                    "pages": pages,
                    "updated_epoch": updated,
                }
            )
        return sorted(rows, key=lambda row: row["updated_epoch"], reverse=True)

    def state_payload(self) -> dict[str, Any]:
        store = self.plugin.store
        pending = store.load_pending()
        expires = 0.0
        if isinstance(pending, Mapping):
            try:
                expires = float(pending.get("expires_at") or 0)
            except (TypeError, ValueError):
                expires = 0.0
        account = store.load_account() or {}
        return {
            "ok": True,
            "version": self.version,
            "logged_in": bool(store.load_cookies()),
            "username": str(account.get("uname") or ""),
            "pending_login": isinstance(pending, Mapping),
            "login_expires_in_seconds": max(0, round(expires - self.now(), 1))
            if isinstance(pending, Mapping)
            else 0,
            "downloads": self._downloads(),
            "deep_tutor_url": self.deep_tutor_url,
            "panel_url": f"http://127.0.0.1:{self.port}/",
            "busy": self._lock.locked(),
        }

    # ----------------------------------------------------------- download batching
    def _download_from_payload(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        source = str(payload.get("source") or "").strip()
        pages = str(payload.get("pages") or "").strip()
        force = payload.get("force") is True
        if not source:
            return {"success": False, "content": "请先输入 BV 号或 B 站视频链接。", "metadata": {"error_code": "INVALID_INPUT"}}
        newly: list[int] = []
        skipped: list[int] = []
        failed: list[dict[str, Any]] = []
        pending: list[int] = []
        passes = 0
        last: Mapping[str, Any] = {}
        next_pages = pages
        next_force = force
        while passes < self.max_batch_passes:
            result = self._public_result(
                self.plugin.execute(
                    {
                        "action": "download_subtitles",
                        "source": source,
                        "pages": next_pages,
                        "force": next_force,
                    }
                )
            )
            passes += 1
            last = result
            md = result.get("metadata") or {}
            if not result.get("success"):
                combined = dict(md)
                combined.update(
                    {
                        "newly_downloaded": newly,
                        "already_saved": skipped,
                        "failed": failed + list(md.get("failed") or []),
                        "pending_pages": pending,
                        "passes": passes,
                    }
                )
                prefix = "已保存部分分P，但后续下载中断：\n" if newly or skipped else ""
                return {
                    "success": False,
                    "content": prefix + str(result.get("content") or ""),
                    "metadata": combined,
                }
            newly.extend(int(value) for value in md.get("newly_downloaded") or [])
            skipped.extend(int(value) for value in md.get("already_saved") or [])
            failed.extend(item for item in md.get("failed") or [] if isinstance(item, Mapping))
            pending = [int(value) for value in md.get("pending_pages") or []]
            if not pending:
                break
            if not md.get("newly_downloaded") and not md.get("already_saved"):
                break
            next_pages = ",".join(str(value) for value in pending)
            next_force = False
        combined = dict(last.get("metadata") or {})
        combined.update(
            {
                "newly_downloaded": newly,
                "already_saved": skipped,
                "failed": failed,
                "pending_pages": pending,
                "passes": passes,
            }
        )
        success = bool(newly or skipped) and not pending
        content = str(last.get("content") or "")
        if passes > 1:
            content = f"已自动分批处理 {passes} 轮，共新保存 {len(newly)} 个分P、复用 {len(skipped)} 个已保存分P。\n" + content
        if pending:
            if passes >= self.max_batch_passes:
                content += "\n自动化分批达到上限，仍有待处理分P；请再次点击下载继续。"
            else:
                content += "\n本轮没有取得新字幕，仍有待处理分P；请查看失败原因，或稍后再次点击下载继续。"
        return {"success": success, "content": content, "metadata": combined}

    # -------------------------------------------------------------- HTTP routing
    def request(
        self,
        method: str,
        raw_path: str,
        *,
        headers: Mapping[str, str] | None = None,
        body: bytes = b"",
    ) -> tuple[int, str, bytes, dict[str, str]]:
        method = method.upper()
        h = {str(key).lower(): str(value) for key, value in (headers or {}).items()}
        parts = urlsplit(raw_path)
        path = unquote(parts.path)
        query = parse_qs(parts.query)
        if method == "GET":
            if path in ("/", "/index.html"):
                return self._render_index()
            if path in _ASSETS:
                return self._asset(path)
            if path == "/api/state":
                return _js(self.state_payload())
            if path == "/api/login/qr.svg":
                svg = self.plugin.store.load_qr_svg()
                if not svg:
                    return _error("还没有登录二维码。", 404, "QR_NOT_FOUND")
                return 200, "image/svg+xml; charset=utf-8", svg.encode("utf-8"), {}
            if path == "/favicon.ico":
                return 204, "image/x-icon", b"", {}
            return _error("页面不存在。", 404, "NOT_FOUND")
        if method != "POST":
            return _error("不支持的请求方法。", 405, "METHOD_NOT_ALLOWED")
        provided = h.get("x-panel-token", "")
        if not provided or not hmac.compare_digest(provided.encode("utf-8"), self.token.encode("utf-8")):
            return _error("操作台会话校验失败。请刷新控制台页面后再试。", 401, "PANEL_TOKEN_INVALID")
        origin = h.get("origin", "").rstrip("/")
        if origin and origin not in self._origins:
            return _error("拒绝来自其他网页的操作请求。", 403, "PANEL_ORIGIN_INVALID")
        if len(body) > _MAX_BODY:
            return _error("请求内容过大。", 413, "REQUEST_TOO_LARGE")
        try:
            payload = json.loads(body.decode("utf-8")) if body.strip() else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return _error("请求内容不是有效的 JSON。", 400, "INVALID_JSON")
        if not isinstance(payload, dict):
            return _error("请求内容必须是 JSON 对象。", 400, "INVALID_JSON")
        if path.startswith("/api/login/") or path == "/api/logout":
            if path == "/api/login/start":
                return self._execute({"action": "login_start"})
            if path == "/api/login/status":
                return self._execute({"action": "login_status"})
            if path == "/api/logout":
                return self._execute({"action": "logout"})
        if path == "/api/pages":
            source = str(payload.get("source") or "").strip()
            if not source:
                return _error("请先输入 BV 号或 B 站视频链接。", 400, "INVALID_INPUT")
            return self._execute({"action": "list_pages", "source": source})
        if path == "/api/download":
            if not self._lock.acquire(blocking=False):
                return self._busy()
            try:
                result = self._download_from_payload(payload)
                return _js({"ok": True, **result})
            except Exception as exc:
                return _error(f"下载操作失败（{type(exc).__name__}）。请刷新后重试。", 500, "PANEL_ACTION_FAILED")
            finally:
                self._lock.release()
        if path == "/api/import":
            source = str(payload.get("source") or "").strip()
            if not source:
                return _error("请先输入 BV 号或 B 站视频链接。", 400, "INVALID_INPUT")
            mode = str(payload.get("mode") or "native")
            status, ctype, data, extra = self._execute(
                {
                    "action": "import_to_library",
                    "source": source,
                    "pages": str(payload.get("pages") or ""),
                    "mode": mode,
                }
            )
            if status == 200:
                try:
                    parsed = json.loads(data.decode("utf-8"))
                    if parsed.get("success"):
                        workspace_id = str((parsed.get("metadata") or {}).get("workspace_id") or "")
                        if workspace_id:
                            parsed["metadata"]["workspace_url"] = (
                                f"{self.deep_tutor_url}/learning/reading/{quote(workspace_id, safe='')}?workspace="
                            )
                            data = json.dumps(parsed, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
                    pass
            return status, ctype, data, extra
        if path == "/api/bilisail/open":
            return self._execute({"action": "bilisail_open"})
        if path == "/api/bilisail/current":
            return self._execute(
                {"action": "bilisail_current", "source": str(payload.get("source") or "").strip()}
            )
        if path == "/api/shutdown":
            # Kept intentionally absent: the shortcut/system manages lifetime;
            # no browser request should be able to stop a background helper.
            return _error("操作台由桌面快捷方式管理，不需要从网页关闭。", 404, "NOT_FOUND")
        return _error("接口不存在。", 404, "NOT_FOUND")

    def _render_index(self) -> tuple[int, str, bytes, dict[str, str]]:
        try:
            page = (self.assets_dir / "index.html").read_text(encoding="utf-8")
        except OSError:
            return _error("操作台界面文件缺失，请重新安装插件。", 500, "PANEL_ASSET_MISSING")
        page = (
            page.replace("__PANEL_TOKEN__", html.escape(self.token, quote=True))
            .replace("__PANEL_VERSION__", html.escape(self.version))
            .replace("__DEEPTUTOR_URL__", html.escape(self.deep_tutor_url, quote=True))
            .replace("__PANEL_PORT__", str(self.port))
        )
        return 200, "text/html; charset=utf-8", page.encode("utf-8"), {}

    def _asset(self, path: str) -> tuple[int, str, bytes, dict[str, str]]:
        name, content_type = _ASSETS[path]
        try:
            data = (self.assets_dir / name).read_bytes()
        except OSError:
            return _error("操作台资源文件缺失，请重新安装插件。", 500, "PANEL_ASSET_MISSING")
        return 200, content_type, data, {}

    @staticmethod
    def security_headers() -> dict[str, str]:
        return {
            "Content-Security-Policy": _CSP,
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        }


class PanelHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], controller: PanelController) -> None:
        super().__init__(address, PanelRequestHandler)
        self.controller = controller
        self.allowed_hosts = {
            f"127.0.0.1:{controller.port}",
            f"localhost:{controller.port}",
        }


class PanelRequestHandler(BaseHTTPRequestHandler):
    server: PanelHTTPServer
    protocol_version = "HTTP/1.1"

    def _serve(self, method: str) -> None:
        host = (self.headers.get("Host") or "").strip().lower()
        if host not in self.server.allowed_hosts:
            status, ctype, data, extra = _error("只接受本机操作台地址访问。", 403, "HOST_INVALID")
        elif method == "POST":
            length = self.headers.get("Content-Length") or "0"
            try:
                size = int(length)
            except ValueError:
                size = -1
            if size < 0 or size > _MAX_BODY:
                status, ctype, data, extra = _error("请求内容过大或长度无效。", 413, "REQUEST_TOO_LARGE")
            else:
                body = self.rfile.read(size) if size else b""
                status, ctype, data, extra = self.server.controller.request(
                    method,
                    self.path,
                    headers=dict(self.headers.items()),
                    body=body,
                )
        else:
            status, ctype, data, extra = self.server.controller.request(
                method, self.path, headers=dict(self.headers.items())
            )
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for key, value in self.server.controller.security_headers().items():
            self.send_header(key, value)
        for key, value in extra.items():
            self.send_header(key, value)
        self.end_headers()
        if method != "HEAD" and data:
            self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802 - stdlib handler naming
        self._serve("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._serve("POST")

    def do_HEAD(self) -> None:  # noqa: N802
        self._serve("HEAD")

    def log_message(self, fmt: str, *args: Any) -> None:
        # Do not log query strings, headers, or action bodies. The process is
        # started without a console by the desktop shortcut, so stay silent.
        return


def _port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.4)
        return probe.connect_ex((DEFAULT_HOST, port)) == 0


def _panel_already_running(port: int) -> bool:
    try:
        import urllib.request

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=1.5) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return isinstance(payload, dict) and payload.get("ok") is True and "downloads" in payload
    except Exception:
        return False


def _shortcut_specs(python_executable: Path, port: int) -> list[tuple[Path, str]]:
    """Build Windows shortcut paths and command-line arguments."""

    executable = Path(python_executable)
    pythonw = executable.with_name("pythonw.exe")
    target = pythonw if pythonw.is_file() else executable
    args = f'-m deeptutor_bili_subtitles.panel --port {int(port)}'
    home = Path.home()
    desktop = Path(os.environ.get("USERPROFILE") or home) / "Desktop"
    appdata = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
    start_menu = appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    startup = start_menu / "Startup"
    return [
        (desktop / SHORTCUT_NAME, args),
        (start_menu / SHORTCUT_NAME, args),
        (startup / SHORTCUT_NAME, args + " --no-browser"),
    ]


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def install_windows_shortcuts(*, port: int = DEFAULT_PORT, python_executable: str | None = None) -> list[str]:
    """Create Desktop, Start Menu, and silent Startup shortcuts on Windows.

    The Desktop and Start Menu entries start the helper if needed and open the
    browser. The Startup entry only starts the background helper silently.
    """

    if os.name != "nt":
        raise RuntimeError("桌面快捷方式安装仅支持 Windows；其他系统请直接运行 python -m deeptutor_bili_subtitles.panel。")
    python = Path(python_executable or sys.executable).resolve()
    specs = _shortcut_specs(python, port)
    created: list[str] = []
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    for shortcut, args in specs:
        shortcut.parent.mkdir(parents=True, exist_ok=True)
        description = "在本机打开 B站字幕操作台：扫码登录、下载字幕、导入 DeepTutor 原生课程、联动 BiliSail。"
        command = (
            "$ErrorActionPreference='Stop';"
            "$w=New-Object -ComObject WScript.Shell;"
            f"$s=$w.CreateShortcut({_ps_quote(str(shortcut))});"
            f"$s.TargetPath={_ps_quote(str((python.with_name('pythonw.exe')) if python.with_name('pythonw.exe').is_file() else python))};"
            f"$s.Arguments={_ps_quote(args)};"
            f"$s.WorkingDirectory={_ps_quote(str(Path.home()))};"
            f"$s.Description={_ps_quote(description)};"
            "$s.Save()"
        )
        completed = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", command],
            capture_output=True,
            text=True,
            creationflags=flags,
            timeout=30,
        )
        if completed.returncode != 0:
            raise RuntimeError(f"无法创建快捷方式 {shortcut.name}：{completed.stderr.strip() or completed.returncode}")
        created.append(str(shortcut))
    return created


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="本地可点击的 B站字幕操作台（仅监听 127.0.0.1）")
    parser.add_argument("--port", type=int, default=int(os.environ.get("BILI_SUBTITLES_PANEL_PORT") or DEFAULT_PORT))
    parser.add_argument("--no-browser", action="store_true", help="启动服务但不要自动打开浏览器")
    parser.add_argument("--install-shortcut", action="store_true", help="创建桌面、开始菜单与静默启动快捷方式后退出")
    args = parser.parse_args(argv)
    if args.install_shortcut:
        for path in install_windows_shortcuts(port=args.port):
            print(path)
        return 0
    port = int(args.port)
    url = f"http://127.0.0.1:{port}/"
    if _port_in_use(port):
        if not _panel_already_running(port):
            print(f"端口 {port} 已被其他程序占用，未启动操作台。", file=sys.stderr)
            return 2
        if not args.no_browser:
            webbrowser.open(url)
        return 0
    controller = PanelController(port=port)
    try:
        server = PanelHTTPServer((DEFAULT_HOST, port), controller)
    except OSError as exc:
        if exc.errno == errno.EADDRINUSE and _panel_already_running(port):
            if not args.no_browser:
                webbrowser.open(url)
            return 0
        raise
    if not args.no_browser:
        threading.Timer(0.45, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever(poll_interval=0.4)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
