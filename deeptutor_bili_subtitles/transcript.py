"""Markdown rendering for Bilibili timestamped subtitle tracks."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import re
from typing import Any


_INVALID_FILENAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_WINDOWS_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def format_timestamp(seconds: float) -> str:
    """Format seconds as MM:SS, adding hours only when the value needs them."""

    total = max(0, int(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _one_line(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def safe_filename(value: str, *, fallback: str = "part", limit: int = 96) -> str:
    """Create a readable filename component that is safe on Windows and POSIX."""

    name = _INVALID_FILENAME.sub("_", value)
    name = re.sub(r"\s+", " ", name).strip(" .")
    while ".." in name:
        name = name.replace("..", ".")
    if not name:
        name = fallback
    stem = name.split(".", 1)[0].upper()
    if stem in _RESERVED_WINDOWS_NAMES:
        name = f"{fallback}_{name}"
    return name[:limit].rstrip(" .") or fallback


def page_filename(page_number: int, part_title: str) -> str:
    safe = safe_filename(part_title, fallback=f"part-{page_number:02d}")
    return f"{page_number:02d}_{safe}.md"


def render_markdown(
    *,
    video: Mapping[str, Any],
    page: Mapping[str, Any],
    cues: Sequence[Mapping[str, Any]],
    track: Mapping[str, Any],
    total_pages: int,
) -> str:
    """Render one part as plain, timestamped Markdown for ReadingStore.ingest."""

    bvid = _one_line(video.get("bvid"))
    page_number = int(page["page"])
    part_title = _one_line(page.get("part")) or _one_line(video.get("title")) or bvid
    course_title = _one_line(video.get("title")) or bvid
    owner = _one_line(video.get("owner")) or "未知 UP 主"
    language_name = _one_line(track.get("lan_doc")) or _one_line(track.get("lan")) or "未知语言"
    kind = {"human": "人工字幕", "ai": "AI 字幕", "unknown": "字幕"}.get(
        str(track.get("kind") or "unknown"), "字幕"
    )
    source_url = f"https://www.bilibili.com/video/{bvid}/?p={page_number}"
    lines = [
        f"# {part_title}",
        "",
        f"> 课程：{course_title}",
        f"> 主讲：{owner}",
        f"> 来源：{source_url}",
        f"> 分P：第 {page_number} / {int(total_pages)} P　字幕：B站 {language_name} · {kind}",
        "> 以下时间戳为对应 B 站分P内的播放时间。",
        "",
        "---",
        "",
    ]
    for cue in cues:
        text = _one_line(cue.get("content"))
        if text:
            lines.append(f"{format_timestamp(float(cue.get('from', 0)))} {text}")
    lines.append("")
    return "\n".join(lines)

