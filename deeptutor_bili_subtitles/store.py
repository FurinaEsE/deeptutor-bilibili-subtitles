"""Persistent state and output files for the Bilibili plugin worker."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time
from typing import Any, Mapping

from . import PLUGIN_ID
from .ui import PLACEHOLDER_SVG, write_frontend


def _is_runtime_data_root(path: Path) -> bool:
    return (path / "data" / "user" / "plugins").is_dir()


def find_runtime_root() -> Path | None:
    """Find the DeepTutor runtime home containing this managed plugin venv."""

    explicit = os.environ.get("DEEPTUTOR_HOME")
    if explicit:
        candidate = Path(explicit).expanduser().resolve()
        if _is_runtime_data_root(candidate):
            return candidate
    start = Path(sys.prefix).resolve()
    for candidate in (start, *start.parents):
        # Managed plugins can live in ``<install>/data/user/plugins`` while the
        # active DeepTutor profile lives in the sibling ``<install>/runtime``
        # tree. Prefer that runtime data root so shortcut-launched panels see
        # the same login and subtitle cache as the DeepTutor worker.
        for root in (candidate / "runtime", candidate):
            if _is_runtime_data_root(root):
                return root
    return None


def default_data_dir() -> Path:
    override = os.environ.get("BILI_SUBTITLES_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    runtime_root = find_runtime_root()
    if runtime_root is not None:
        return runtime_root / "data" / "user" / "plugins" / PLUGIN_ID / "data"
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / ".local" / "share"
    return base / "DeepTutor" / "plugins" / PLUGIN_ID / "data"


def _default_frontend_dir() -> Path:
    override = os.environ.get("BILI_SUBTITLES_FRONTEND_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return Path(__file__).resolve().parent / "frontend"


class PluginStore:
    def __init__(self, data_dir: Path | str | None = None, frontend_dir: Path | str | None = None) -> None:
        self.data_dir = Path(data_dir).expanduser().resolve() if data_dir else default_data_dir()
        self.frontend_dir = Path(frontend_dir).expanduser().resolve() if frontend_dir else _default_frontend_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.cookies_path = self.data_dir / "cookies.json"
        self.account_path = self.data_dir / "account.json"
        self.pending_path = self.data_dir / "pending.json"
        self.qr_path = self.data_dir / "login_qr.svg"

    # --------------------------------------------------------------- JSON files
    def _read_json(self, path: Path) -> Any:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, OSError, json.JSONDecodeError):
            return None

    def _write_private_json(self, path: Path, value: Any) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        os.replace(temporary, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass

    # ---------------------------------------------------------------- credentials
    def load_cookies(self) -> dict[str, str]:
        raw = self._read_json(self.cookies_path)
        if not isinstance(raw, dict):
            return {}
        return {str(key): str(value) for key, value in raw.items() if isinstance(value, (str, int, float))}

    def save_cookies(self, cookies: Mapping[str, str]) -> None:
        self._write_private_json(self.cookies_path, dict(cookies))

    def load_account(self) -> dict[str, Any] | None:
        raw = self._read_json(self.account_path)
        return dict(raw) if isinstance(raw, dict) else None

    def save_account(self, account: Mapping[str, Any]) -> None:
        self._write_private_json(self.account_path, dict(account))

    def clear_auth(self) -> None:
        for path in (self.cookies_path, self.account_path, self.pending_path, self.qr_path):
            try:
                path.unlink()
            except FileNotFoundError:
                pass

    # --------------------------------------------------------------- pending QR
    def load_pending(self) -> dict[str, Any] | None:
        raw = self._read_json(self.pending_path)
        return dict(raw) if isinstance(raw, dict) else None

    def save_pending(self, pending: Mapping[str, Any]) -> None:
        self._write_private_json(self.pending_path, dict(pending))

    def clear_pending(self) -> None:
        try:
            self.pending_path.unlink()
        except FileNotFoundError:
            pass
        try:
            self.qr_path.unlink()
        except FileNotFoundError:
            pass

    def save_qr_svg(self, svg: str) -> None:
        self.qr_path.write_text(svg, encoding="utf-8", newline="\n")

    def load_qr_svg(self) -> str | None:
        try:
            return self.qr_path.read_text(encoding="utf-8")
        except (FileNotFoundError, OSError):
            return None

    # ------------------------------------------------------------------- outputs
    def download_dir(self, bvid: str) -> Path:
        return self.data_dir / "subtitles" / bvid

    def load_download(self, bvid: str) -> dict[str, Any] | None:
        raw = self._read_json(self.download_dir(bvid) / "metadata.json")
        return dict(raw) if isinstance(raw, dict) else None

    def save_download(self, bvid: str, metadata: Mapping[str, Any]) -> Path:
        return self._write_download_json(self.download_dir(bvid) / "metadata.json", metadata)

    def cues_path(self, bvid: str) -> Path:
        return self.download_dir(bvid) / "cues.json"

    def load_cues(self, bvid: str) -> dict[str, Any] | None:
        raw = self._read_json(self.cues_path(bvid))
        return dict(raw) if isinstance(raw, dict) and raw.get("schema_version") == 1 else None

    def save_cues(self, bvid: str, cues: Mapping[str, Any]) -> Path:
        return self._write_download_json(self.cues_path(bvid), cues)

    def _write_download_json(self, target: Path, value: Mapping[str, Any]) -> Path:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + f".{os.getpid()}.tmp")
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
        os.replace(temporary, target)
        return target

    # ---------------------------------------------------------------- plugin page
    def publish_ui(
        self,
        state: str,
        *,
        qr_svg: str | None = None,
        account: Mapping[str, Any] | None = None,
    ) -> bool:
        try:
            write_frontend(self.frontend_dir, state=state, qr_svg=qr_svg, account=account)
            return True
        except OSError:
            # The QR is still returned in the tool result even if an unusual
            # read-only installation prevents refreshing the static page.
            return False

    def reset_ui(self, state: str = "logged_out", account: Mapping[str, Any] | None = None) -> bool:
        return self.publish_ui(state, qr_svg=None if state != "logged_in" else None, account=account)


def now_epoch() -> float:
    return time.time()
