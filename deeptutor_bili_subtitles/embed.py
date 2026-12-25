"""Data for the local embedded Bilibili player.

The player only uses a video part whose subtitle timeline was already fetched
through the plugin. Stream URLs stay short-lived and are returned only to the
loopback player page; cookies are sent to Bilibili from Python and never leave
this process.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .client import BiliClient, BiliError, _BV_RE
from .store import PluginStore


_DANMAKU_MODE_MAP = {4: 2, 5: 1}


def _normalise_danmaku(rows: object) -> list[dict[str, Any]]:
    """Keep normal colours/sizes and map every source mode to three render modes.

    Our player uses 0 for scrolling, 1 for top and 2 for bottom.
    Bilibili's bottom and top modes are 4 and 5; all other source modes
    (including reverse and special modes) fall back to a normal scrolling
    comment. Extra source fields are retained for the player adapter.
    """
    if not isinstance(rows, (list, tuple)):
        return []
    result: list[dict[str, Any]] = []
    for raw in rows:
        if not isinstance(raw, Mapping):
            continue
        text = raw.get("text")
        if not isinstance(text, str) or not text:
            continue
        try:
            when = max(0.0, float(raw.get("time")))
        except (TypeError, ValueError):
            continue
        try:
            source_mode = int(raw.get("mode", 1))
        except (TypeError, ValueError):
            source_mode = 1
        item = dict(raw)
        item.update(
            time=when,
            mode=_DANMAKU_MODE_MAP.get(source_mode, 0),
            color=str(raw.get("color") or "#ffffff"),
            text=text,
        )
        result.append(item)
    result.sort(key=lambda item: item["time"])
    return result


class EmbedService:
    """Assemble one loopback player payload from a cached subtitle timeline."""

    def __init__(self, store: PluginStore, client: BiliClient | None = None) -> None:
        self.store = store
        self.client = client or BiliClient(timeout=24.0)

    @staticmethod
    def _cues_page(document: Mapping[str, Any], page_number: int) -> Mapping[str, Any] | None:
        raw_pages = document.get("pages")
        if isinstance(raw_pages, Mapping):
            raw_pages = list(raw_pages.values())
        if not isinstance(raw_pages, list):
            return None
        for row in raw_pages:
            if not isinstance(row, Mapping):
                continue
            try:
                if int(row.get("page") or 0) == page_number:
                    return row
            except (TypeError, ValueError):
                continue
        return None

    def payload(self, bvid: str, page: int = 1) -> dict[str, Any]:
        value = str(bvid or "").strip()
        if not _BV_RE.fullmatch(value):
            raise BiliError("INVALID_INPUT", "视频BV号格式不正确。")
        try:
            page_number = int(page)
        except (TypeError, ValueError) as exc:
            raise BiliError("INVALID_INPUT", "分P编号格式不正确。") from exc
        if page_number < 1:
            raise BiliError("INVALID_INPUT", "分P编号必须大于等于 1。")
        document = self.store.load_cues(value)
        if not document:
            raise BiliError("SUBTITLES_NOT_READY", "这个视频还没有缓存的逐句字幕，请在操作台粘贴视频链接并导入这个分P后重试。")
        page_row = self._cues_page(document, page_number)
        if page_row is None:
            raise BiliError("PAGE_NOT_READY", f"这个视频的第 {page_number} P 还没有缓存字幕，请先下载这一分P的字幕。")
        try:
            cid = int(page_row.get("cid") or 0)
        except (TypeError, ValueError) as exc:
            raise BiliError("INVALID_RESPONSE", "已缓存的分P数据缺少有效的 cid。") from exc
        if cid <= 0:
            raise BiliError("INVALID_RESPONSE", "已缓存的分P数据缺少有效的 cid。")

        cookies = self.store.load_cookies() or {}
        stream = self.client.playurl(value, cid, cookies=cookies or None)
        subtitle_rows: list[dict[str, Any]] = []
        raw_cues = page_row.get("cues")
        if isinstance(raw_cues, list):
            for cue in raw_cues:
                if not isinstance(cue, Mapping):
                    continue
                try:
                    start = max(0.0, float(cue.get("from")))
                    end = max(start, float(cue.get("to")))
                except (TypeError, ValueError):
                    continue
                content = str(cue.get("content") or "").strip()
                if not content:
                    continue
                subtitle_rows.append({"from": start, "to": end, "text": content})
        subtitle_rows.sort(key=lambda item: (item["from"], item["to"]))

        warnings: list[str] = []
        danmaku: list[dict[str, Any]] = []
        try:
            danmaku = _normalise_danmaku(
                self.client.danmaku(cid, cookies=cookies or None)
            )
        except BiliError as exc:
            warnings.append(f"弹幕暂时未能加载：{exc.message}")

        metadata = self.store.load_download(value) or {}
        try:
            duration = float(page_row.get("duration_seconds") or document.get("duration_seconds") or 0)
        except (TypeError, ValueError):
            duration = 0.0
        if duration <= 0:
            duration = float(stream.get("timelength_ms") or 0) / 1000.0
        title = str(
            page_row.get("title")
            or document.get("title")
            or metadata.get("title")
            or value
        ).strip()
        return {
            "ok": True,
            "bvid": value,
            "page": page_number,
            "cid": cid,
            "title": title,
            "owner": str(document.get("owner") or metadata.get("owner") or "").strip(),
            "duration_seconds": duration,
            "stream": stream,
            "subtitles": subtitle_rows,
            "danmaku": danmaku,
            "warnings": warnings,
        }
