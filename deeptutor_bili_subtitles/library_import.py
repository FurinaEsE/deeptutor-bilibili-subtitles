"""Bridge from the managed plugin worker to DeepTutor's host environment."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
from typing import Any

from .store import find_runtime_root


class HostImportError(RuntimeError):
    """The host could not import the prepared Markdown into Reading."""


def _venv_python(root: Path) -> Path:
    if os.name == "nt":
        return root / ".venv" / "Scripts" / "python.exe"
    return root / ".venv" / "bin" / "python"


def host_python(runtime_root: Path) -> Path:
    """Find the interpreter that owns DeepTutor's installed packages.

    A source checkout may use ``<home>/.venv``.  The packaged Windows launcher
    uses ``<install>/.venv`` next to a ``runtime`` data directory, so the parent
    is the second candidate.  DEEPTUTOR_PYTHON lets non-standard deployments
    point at the host interpreter explicitly.
    """

    override = os.environ.get("DEEPTUTOR_PYTHON")
    if override:
        return Path(override).expanduser()
    for root in (runtime_root, runtime_root.parent):
        executable = _venv_python(root)
        if executable.is_file():
            return executable
    return _venv_python(runtime_root)


def run_host_import(
    paths: list[str] | None = None,
    *,
    bvid: str,
    title: str,
    mode: str = "text",
    cues_path: Path | str | None = None,
    pages: list[int] | None = None,
    runtime_root: Path | None = None,
    python: Path | str | None = None,
    timeout: float = 45.0,
) -> dict[str, Any]:
    """Run the standalone host importer and return its validated JSON result.

    ``mode="native"`` passes the plugin's timed-cue cache to the host importer
    so it can create native Bilibili reading materials.  The default remains
    the legacy Markdown-only mode for callers written against v0.1.x.
    """

    root = runtime_root or find_runtime_root()
    if root is None:
        raise HostImportError(
            "找不到 DeepTutor 运行目录。请确认插件通过 DeepTutor 插件管理器安装。"
        )
    executable = Path(python) if python is not None else host_python(root)
    if not executable.is_file():
        raise HostImportError(
            "找不到 DeepTutor 的 Python 环境，无法写入沉浸式阅读书库。"
        )
    script = Path(__file__).with_name("host_import.py")
    request: dict[str, Any] = {
        "paths": list(paths or []),
        "bvid": bvid,
        "title": title,
        "mode": mode,
    }
    if cues_path is not None:
        request["cues_path"] = str(cues_path)
    if pages is not None:
        request["pages"] = list(pages)
    environment = dict(os.environ)
    environment["DEEPTUTOR_HOME"] = str(root)
    environment["PYTHONUTF8"] = "1"
    environment["PYTHONIOENCODING"] = "utf-8"
    try:
        completed = subprocess.run(
            [str(executable), str(script)],
            input=json.dumps(request, ensure_ascii=False),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=environment,
            cwd=str(root),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise HostImportError("导入 DeepTutor 沉浸式阅读超时，请稍后重试。") from exc
    except OSError as exc:
        raise HostImportError(f"无法启动 DeepTutor 宿主导入程序：{exc}") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()[-1000:]
        raise HostImportError(
            "DeepTutor 宿主导入程序异常退出"
            + (f"：{detail}" if detail else "。")
        )
    try:
        response = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise HostImportError("DeepTutor 宿主导入程序没有返回有效 JSON。") from exc
    if not isinstance(response, dict) or not response.get("ok"):
        detail = response.get("error") if isinstance(response, dict) else "未知错误"
        raise HostImportError(f"导入沉浸式阅读失败：{detail}")
    return response
