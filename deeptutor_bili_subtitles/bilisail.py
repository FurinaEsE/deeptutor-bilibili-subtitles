"""Read-only bridge to BiliSail's local playback progress.

BiliSail (https://github.com/CKopoer/BiliSail) is an independent GPL-3.0
Flutter client. This module does not import, copy, modify or redistribute its
source. It reads one documented table from BiliSail's local SQLite database,
just as a user would inspect their own watch history. No credentials or BiliSail
settings are read.
"""

from __future__ import annotations

from bisect import bisect_right
import csv
from dataclasses import dataclass
import locale
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import time
from typing import Any, Mapping, Sequence
from urllib.parse import quote


_PROGRESS_COLUMNS = (
    "scope",
    "bvid",
    "cid",
    "title",
    "cover_url",
    "author",
    "duration_ms",
    "part_title",
    "part_number",
    "position_ms",
    "updated_at_ms",
    "pgc_episode_id",
    "course_episode_id",
)
_REQUIRED_COLUMNS = {"scope", "bvid", "cid", "title", "duration_ms", "position_ms", "updated_at_ms"}
_BV_LENGTH = 12


class BiliSailError(RuntimeError):
    """A local BiliSail integration problem with a user-presentable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class BiliSailProgress:
    scope: str
    bvid: str
    cid: str
    title: str
    author: str
    part_title: str
    part_number: int
    position_ms: int
    duration_ms: int
    updated_at_ms: int
    cover_url: str = ""
    pgc_episode_id: str = ""
    course_episode_id: str = ""

    @property
    def position_seconds(self) -> float:
        return max(0, self.position_ms) / 1000.0

    @property
    def duration_seconds(self) -> float:
        return max(0, self.duration_ms) / 1000.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "scope_kind": "guest" if self.scope == "guest" else "account",
            "bvid": self.bvid,
            "cid": self.cid,
            "title": self.title,
            "author": self.author,
            "part_title": self.part_title,
            "part_number": self.part_number,
            "position_seconds": round(self.position_seconds, 3),
            "duration_seconds": round(self.duration_seconds, 3),
            "updated_at_ms": self.updated_at_ms,
            "cover_url": self.cover_url,
        }


def _data_dirs() -> list[Path]:
    """Return likely BiliSail application-support roots on Windows and desktop."""

    dirs: list[Path] = []
    appdata = os.environ.get("APPDATA")
    local = os.environ.get("LOCALAPPDATA")
    home = Path.home()
    if appdata:
        base = Path(appdata)
        dirs.extend(
            [
                base / "dev.bilisail" / "BiliSail",
                base / "dev.bilisail" / "bilisail",
                base / "dev.bilisail",
                base / "BiliSail",
                base / "bilisail",
            ]
        )
    if local:
        base = Path(local)
        dirs.extend(
            [
                base / "dev.bilisail" / "BiliSail",
                base / "dev.bilisail" / "bilisail",
                base / "BiliSail",
            ]
        )
    dirs.extend(
        [
            home / "Library" / "Application Support" / "dev.bilisail" / "BiliSail",
            home / ".local" / "share" / "dev.bilisail" / "BiliSail",
        ]
    )
    return dirs


def bilisail_database_candidates() -> list[Path]:
    """Return explicit/detected database candidates, in priority order.

    Set ``BILISAIL_DB`` to an explicit path if a non-standard BiliSail package
    or portable build stores its data elsewhere. The plugin never writes this
    file.
    """

    explicit = os.environ.get("BILISAIL_DB", "").strip()
    if explicit:
        return [Path(explicit).expanduser()]
    result: list[Path] = []
    seen: set[str] = set()
    for directory in _data_dirs():
        path = directory / "bilisail.sqlite"
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen:
            seen.add(key)
            result.append(path)
    # App-support layouts differ slightly across path_provider/package builds.
    # Search only inside the app's own two possible parent directories.
    appdata = os.environ.get("APPDATA")
    if appdata:
        for parent in (Path(appdata) / "dev.bilisail", Path(appdata) / "BiliSail"):
            if parent.is_dir():
                try:
                    for path in parent.rglob("bilisail.sqlite"):
                        key = os.path.normcase(os.path.abspath(path))
                        if key not in seen:
                            seen.add(key)
                            result.append(path)
                except OSError:
                    pass
    return result


def find_bilisail_database() -> Path:
    """Locate BiliSail's existing local progress database without creating one."""

    candidates = bilisail_database_candidates()
    for path in candidates:
        if path.is_file():
            return path
    if os.environ.get("BILISAIL_DB", "").strip():
        raise BiliSailError(
            "BILISAIL_DB_NOT_FOUND",
            f"没有找到 BiliSail 的进度数据库：BILISAIL_DB 指向的文件不存在：{candidates[0]}。"
            "请把它设为 BiliSail 的 bilisail.sqlite；BiliSail 项目：https://github.com/CKopoer/BiliSail 。",
        )
    shown = "；".join(str(path) for path in candidates[:5])
    raise BiliSailError(
        "BILISAIL_NOT_FOUND",
        "没有找到 BiliSail 的本地进度数据库。请先安装并打开 BiliSail（https://github.com/CKopoer/BiliSail），"
        "播放一个视频几秒后重试。若安装在其他位置，请用环境变量 BILISAIL_DB 指定 bilisail.sqlite。"
        f"已检查：{shown}",
    )


def _registry_install_dirs() -> list[Path]:
    """Read BiliSail's uninstall registration; never touches credentials."""

    if os.name != "nt":
        return []
    try:
        import winreg
    except ImportError:  # pragma: no cover - non-Windows Python
        return []
    locations: list[Path] = []
    access = winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0)
    access32 = winreg.KEY_READ | getattr(winreg, "KEY_WOW64_32KEY", 0)
    for hive, prefix, flags in (
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall", access),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall", access),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall", access32),
    ):
        try:
            root = winreg.OpenKey(hive, prefix, 0, flags)
        except OSError:
            continue
        with root:
            index = 0
            while True:
                try:
                    name = winreg.EnumKey(root, index)
                except OSError:
                    break
                index += 1
                try:
                    with winreg.OpenKey(root, name) as key:
                        try:
                            display_name, _ = winreg.QueryValueEx(key, "DisplayName")
                        except OSError:
                            continue
                        if "bilisail" not in str(display_name).lower():
                            continue
                        try:
                            install_location, _ = winreg.QueryValueEx(key, "InstallLocation")
                        except OSError:
                            install_location = ""
                        if str(install_location).strip():
                            locations.append(Path(str(install_location).strip().strip('"')))
                except OSError:
                    continue
    return locations


def bilisail_executable_candidates() -> list[Path]:
    """Return BiliSail executable candidates in discovery order.

    BiliSail's Windows installer registers its actual installation directory.
    ``BILISAIL_EXE`` overrides discovery for portable or non-standard builds.
    """

    explicit = os.environ.get("BILISAIL_EXE", "").strip()
    if explicit:
        return [Path(explicit).expanduser()]
    result: list[Path] = []
    seen: set[str] = set()

    def add(path: Path | None) -> None:
        if path is None:
            return
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen:
            seen.add(key)
            result.append(path)

    found = shutil.which("bilisail.exe") or shutil.which("bilisail")
    if found:
        add(Path(found))
    for directory in _registry_install_dirs():
        add(directory / "bilisail.exe")
        add(directory / "BiliSail.exe")
    if os.name == "nt":
        for variable in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
            value = os.environ.get(variable)
            if value:
                add(Path(value) / "BiliSail" / "bilisail.exe")
        local = os.environ.get("LOCALAPPDATA")
        if local:
            add(Path(local) / "Programs" / "BiliSail" / "bilisail.exe")
    else:
        home = Path.home()
        add(Path("/Applications/BiliSail.app/Contents/MacOS/BiliSail"))
        add(home / "Applications/BiliSail.app/Contents/MacOS/BiliSail")
        add(home / ".local/bin/bilisail")
    return result


def find_bilisail_executable() -> Path:
    """Locate the installed BiliSail desktop executable without launching it."""

    candidates = bilisail_executable_candidates()
    for path in candidates:
        if path.is_file():
            return path
    if os.environ.get("BILISAIL_EXE", "").strip():
        raise BiliSailError(
            "BILISAIL_EXE_NOT_FOUND",
            f"BILISAIL_EXE 指向的 BiliSail 可执行文件不存在：{candidates[0]}。"
            "请将它设为安装目录中的 bilisail.exe。",
        )
    raise BiliSailError(
        "BILISAIL_APP_NOT_FOUND",
        "没有找到 BiliSail 的桌面程序。请先从 https://github.com/CKopoer/BiliSail 安装；"
        "若安装在非标准目录，请用环境变量 BILISAIL_EXE 指定 bilisail.exe。",
    )


def _running_bilisail_pids() -> list[int]:
    """Return visible BiliSail process ids on Windows (best effort)."""

    if os.name != "nt":
        return []
    try:
        completed = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq bilisail.exe", "/FO", "CSV", "/NH"],
            capture_output=True,
            timeout=3,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    # tasklist uses the active Windows code page (cp936 on this machine).
    # Decoding as UTF-8 in the plugin's UTF-8 mode raises even for the
    # localized "no tasks" message, so decode bytes with the OS preference.
    encoding = locale.getpreferredencoding(False) or "utf-8"
    output = (completed.stdout or b"").decode(encoding, errors="replace")
    pids: list[int] = []
    for row in csv.reader(output.splitlines()):
        if len(row) >= 2 and row[0].strip().lower() == "bilisail.exe":
            try:
                pids.append(int(row[1]))
            except ValueError:
                continue
    return pids


def launch_bilisail() -> dict[str, Any]:
    """Open the installed BiliSail native window if it is not already running.

    The plugin only starts the user's own executable. It does not inject code,
    modify BiliSail, read its credentials, or pass guessed deep-link arguments.
    """

    executable = find_bilisail_executable()
    running = _running_bilisail_pids()
    if running:
        return {"executable": str(executable), "pid": running[0], "already_running": True}
    kwargs: dict[str, Any] = {
        "cwd": str(executable.parent),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        kwargs["creationflags"] = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )
    else:
        kwargs["start_new_session"] = True
    try:
        process = subprocess.Popen([str(executable)], **kwargs)
    except OSError as exc:
        raise BiliSailError("BILISAIL_LAUNCH_FAILED", f"无法启动 BiliSail：{exc}") from exc
    return {"executable": str(executable), "pid": process.pid, "already_running": False}


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _valid_bvid(value: Any) -> str:
    text = str(value or "").strip()
    if len(text) == _BV_LENGTH and text.startswith("BV") and text[2:].isalnum():
        return text
    return ""


def _row_to_progress(row: Mapping[str, Any]) -> BiliSailProgress:
    bvid = _valid_bvid(row.get("bvid"))
    cid = str(row.get("cid") or "").strip()
    if not bvid or not cid.isdigit():
        raise BiliSailError("BILISAIL_INVALID_PROGRESS", "BiliSail 进度记录的 BV 号或 CID 无效，无法定位字幕。")
    duration = max(0, _as_int(row.get("duration_ms")))
    position = max(0, _as_int(row.get("position_ms")))
    if duration:
        position = min(position, duration)
    return BiliSailProgress(
        scope=str(row.get("scope") or "guest"),
        bvid=bvid,
        cid=cid,
        title=str(row.get("title") or ""),
        cover_url=str(row.get("cover_url") or ""),
        author=str(row.get("author") or ""),
        duration_ms=duration,
        part_title=str(row.get("part_title") or ""),
        part_number=max(0, _as_int(row.get("part_number"))),
        position_ms=position,
        updated_at_ms=_as_int(row.get("updated_at_ms")),
        pgc_episode_id=str(row.get("pgc_episode_id") or ""),
        course_episode_id=str(row.get("course_episode_id") or ""),
    )


def read_bilisail_progress(
    database: Path | str | None = None,
    *,
    bvid: str = "",
    timeout: float = 2.0,
) -> BiliSailProgress:
    """Read the newest matching playback_progress row, never writing the DB.

    BiliSail records a checkpoint roughly every five seconds while playing and
    saves on pause. This returns the latest *saved* position. It is not a
    real-time memory read and cannot distinguish buffering from a paused app.
    """

    path = Path(database).expanduser() if database is not None else find_bilisail_database()
    if not path.is_file():
        raise BiliSailError("BILISAIL_DB_NOT_FOUND", f"BiliSail 的进度数据库不存在：{path}")
    bvid = _valid_bvid(bvid) or ("" if not bvid else bvid)
    # Opening mode=ro prevents accidental creation or writes. The URI must use
    # forward slashes and quote characters that are special in SQLite URIs.
    uri = "file:" + quote(path.resolve().as_posix(), safe="/:") + "?mode=ro"
    last_error: Exception | None = None
    for attempt in range(3):
        connection: sqlite3.Connection | None = None
        try:
            connection = sqlite3.connect(uri, uri=True, timeout=timeout)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA query_only = ON")
            columns = {str(row[1]) for row in connection.execute("PRAGMA table_info(playback_progress)")}
            if not columns:
                raise BiliSailError(
                    "BILISAIL_SCHEMA",
                    "BiliSail 数据库中还没有 playback_progress 表。请更新 BiliSail 并先播放一个视频。",
                )
            missing = sorted(_REQUIRED_COLUMNS - columns)
            if missing:
                raise BiliSailError(
                    "BILISAIL_SCHEMA",
                    f"BiliSail 进度表缺少必要字段：{', '.join(missing)}。请更新 BiliSail 后重试。",
                )
            selected = [name for name in _PROGRESS_COLUMNS if name in columns]
            sql = f"SELECT {', '.join(selected)} FROM playback_progress"
            params: list[Any] = []
            if bvid:
                sql += " WHERE bvid = ?"
                params.append(bvid)
            sql += " ORDER BY updated_at_ms DESC LIMIT 1"
            row = connection.execute(sql, params).fetchone()
            if row is None:
                if bvid:
                    raise BiliSailError(
                        "BILISAIL_NO_PROGRESS",
                        f"BiliSail 的本地进度里还没有 {bvid}。请先在 BiliSail 中打开这个视频并播放至少几秒。",
                    )
                raise BiliSailError(
                    "BILISAIL_NO_PROGRESS",
                    "BiliSail 的进度表还是空的。请先在 BiliSail 中打开课程视频并播放至少几秒。",
                )
            return _row_to_progress(dict(row))
        except BiliSailError:
            raise
        except sqlite3.OperationalError as exc:
            last_error = exc
            text = str(exc).lower()
            if "locked" in text or "busy" in text:
                time.sleep(0.15 * (attempt + 1))
                continue
            raise BiliSailError(
                "BILISAIL_READ_FAILED",
                f"无法只读打开 BiliSail 进度库（它可能正在升级或迁移）：{exc}",
            ) from exc
        except (OSError, sqlite3.Error) as exc:
            raise BiliSailError("BILISAIL_READ_FAILED", f"读取 BiliSail 进度库失败：{exc}") from exc
        finally:
            if connection is not None:
                connection.close()
    raise BiliSailError(
        "BILISAIL_BUSY",
        f"BiliSail 进度库暂时被占用，未能读取：{last_error or 'timeout'}。请稍后重试。",
    )


def cue_at(cues: Sequence[Mapping[str, Any]], position_seconds: float) -> dict[str, Any]:
    """Locate a cue and its neighbours in one part's timestamped transcript."""

    normalized: list[dict[str, Any]] = []
    for cue in cues:
        if not isinstance(cue, Mapping):
            continue
        try:
            start = float(cue.get("from"))
            end = float(cue.get("to"))
        except (TypeError, ValueError):
            continue
        text = str(cue.get("content") or "").strip()
        if text and end >= start >= 0:
            normalized.append({"start": start, "end": end, "text": text})
    normalized.sort(key=lambda item: item["start"])
    if not normalized:
        return {"current": None, "previous": None, "next": None, "context": [], "index": None}
    starts = [item["start"] for item in normalized]
    index = bisect_right(starts, position_seconds) - 1
    if index < 0:
        return {"current": None, "previous": None, "next": normalized[0], "context": normalized[:3], "index": None}
    chosen = normalized[index]
    current = chosen if position_seconds <= chosen["end"] + 0.05 else None
    previous = normalized[index - 1] if index > 0 else None
    next_cue = normalized[index + 1] if index + 1 < len(normalized) else None
    if current is None and position_seconds > chosen["end"]:
        previous = chosen
    if current is None and next_cue is None:
        # There is no upcoming cue; keep the most recent completed cue as context.
        pass
    context = normalized[max(0, index - 2) : min(len(normalized), index + 3)]
    return {"current": current, "previous": previous, "next": next_cue, "context": context, "index": index}


def snapshot_from_progress(
    progress: BiliSailProgress,
    cues_document: Mapping[str, Any] | None,
    *,
    now: float | None = None,
) -> dict[str, Any]:
    """Combine a saved BiliSail position with cached plugin subtitles."""

    now = time.time() if now is None else float(now)
    age = max(0.0, now - progress.updated_at_ms / 1000.0) if progress.updated_at_ms else None
    recent = age is not None and age <= 15.0
    page: Mapping[str, Any] | None = None
    transcript: dict[str, Any] = {
        "available": False,
        "reason": "MISSING_CUES",
        "current": None,
        "previous": None,
        "next": None,
        "context": [],
    }
    if isinstance(cues_document, Mapping) and cues_document.get("schema_version") == 1:
        pages = cues_document.get("pages")
        if isinstance(pages, list):
            for candidate in pages:
                if isinstance(candidate, Mapping) and str(candidate.get("cid") or "") == progress.cid:
                    page = candidate
                    break
        if page is not None:
            found = cue_at(list(page.get("cues") or []), progress.position_seconds)
            transcript.update(found)
            transcript["available"] = found.get("index") is not None
            transcript["reason"] = "OK" if found.get("index") is not None else "BEFORE_FIRST_CUE"
            track = page.get("track")
            if isinstance(track, Mapping):
                transcript["track"] = {
                    "lan": str(track.get("lan") or ""),
                    "lan_doc": str(track.get("lan_doc") or ""),
                    "kind": str(track.get("kind") or ""),
                }
            transcript["page_title"] = str(page.get("title") or progress.part_title)
            transcript["page_duration_seconds"] = float(page.get("duration_seconds") or progress.duration_seconds)
    elif page is None:
        transcript["reason"] = "MISSING_CUES"
    if page is None:
        transcript["reason"] = "CID_NOT_IN_CACHE" if cues_document else "MISSING_CUES"
    metadata: dict[str, Any] = {
        "source": "BiliSail",
        "progress": progress.to_dict(),
        "saved_age_seconds": None if age is None else round(age, 2),
        "recently_updated": recent,
        "transcript": transcript,
        "note": "这是 BiliSail 最近一次写入本地的续播检查点，不是实时读取播放器内存；播放中约每5秒更新，暂停后可能保持不动。",
    }
    return metadata


def _clock(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def describe_snapshot(snapshot: Mapping[str, Any]) -> str:
    """Render a concise Chinese tool answer from a BiliSail snapshot."""

    progress = snapshot.get("progress") or {}
    transcript = snapshot.get("transcript") or {}
    bvid = str(progress.get("bvid") or "")
    title = str(progress.get("title") or bvid)
    part_number = int(progress.get("part_number") or 0)
    part_title = str(progress.get("part_title") or "")
    position = float(progress.get("position_seconds") or 0)
    duration = float(progress.get("duration_seconds") or 0)
    heading = f"BiliSail 最近一次保存的播放位置：{title}"
    if part_title or part_number:
        heading += f" · P{part_number or '?'} {part_title}".rstrip()
    lines = [
        heading,
        f"位置：{_clock(position)} / {_clock(duration)}（BV {bvid}，CID {progress.get('cid', '')}）",
    ]
    age = snapshot.get("saved_age_seconds")
    if age is not None:
        freshness = "，刚更新，可能正在播放" if snapshot.get("recently_updated") else "，已有一段时间未更新（可能已暂停或离开）"
        lines.append(f"进度保存于 {float(age):.1f} 秒前{freshness}。")
    if transcript.get("available"):
        current = transcript.get("current")
        if current:
            lines.append(f"当前字幕 [{_clock(current['start'])}–{_clock(current['end'])}]：{current['text']}")
        else:
            previous = transcript.get("previous")
            upcoming = transcript.get("next")
            lines.append("这个保存位置落在字幕间隙，当前没有正在显示的一句。")
            if previous:
                lines.append(f"上一句 [{_clock(previous['start'])}]：{previous['text']}")
            if upcoming:
                lines.append(f"下一句 [{_clock(upcoming['start'])}]：{upcoming['text']}")
        context = transcript.get("context") or []
        if context:
            lines.append("附近上下文：")
            for cue in context:
                marker = "▶" if current and cue is current else " "
                lines.append(f"{marker} [{_clock(cue['start'])}] {cue['text']}")
    else:
        reason = transcript.get("reason")
        if reason == "MISSING_CUES":
            lines.append("BiliSail 最近保存的播放记录是这个视频，但插件还没有它的字幕缓存。")
            lines.append(f"请先调用 download_subtitles(source='{bvid}', pages='{part_number or 1}') 下载这一分P，再重试。")
        elif reason == "CID_NOT_IN_CACHE":
            lines.append("插件缓存中没有这个 CID 的字幕，可能这个分P还没下载。请先下载包含这一分P的字幕。")
        else:
            lines.append("当前保存位置还没有到达第一条字幕，暂时没有可显示的句子。")
    lines.append(str(snapshot.get("note") or ""))
    return "\n".join(line for line in lines if line)
