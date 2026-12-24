"""Import Bilibili subtitles using DeepTutor's own Reading store.

This file is intentionally a standalone script. The plugin worker lives in a
managed virtual environment which does not contain DeepTutor itself, so the
worker runs this file with DeepTutor's host virtual-environment Python and
sends a small JSON document on standard input.

Two modes are supported:

* ``native`` (default in the public tool): install the saved, timed Bilibili
  captions as native reading materials.  DeepTutor then embeds the Bilibili
  player and links every transcript unit to its playback timestamp.
* ``text``: the legacy Markdown-only import, kept for old caches and for
  compatibility with callers from v0.1.x.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import sys
from typing import Any


def _clock(seconds: float) -> str:
    value = max(0, int(seconds))
    hours, remainder = divmod(value, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def _workspace_for(catalog: Any, marker: str, title: str, description: str) -> Any:
    workspace = next(
        (
            item
            for item in catalog.list_workspaces(limit=500)
            if marker in item.description
        ),
        None,
    )
    if workspace is None:
        workspace = catalog.create_workspace(
            title,
            material_ids=(),
            description=description,
            color="blue",
        )
    return workspace


def _checked_page_numbers(value: Any) -> list[int]:
    if not isinstance(value, list):
        raise ValueError("pages 必须是 B 站分P编号列表。")
    result: list[int] = []
    for raw in value:
        if isinstance(raw, bool):
            raise ValueError("pages 中包含无效的分P编号。")
        try:
            number = int(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError("pages 中包含无效的分P编号。") from exc
        if number < 1 or (isinstance(raw, float) and not raw.is_integer()):
            raise ValueError("pages 中只能包含正整数分P编号。")
        if number not in result:
            result.append(number)
    return result


def _import_text(
    payload: dict[str, Any],
    bvid: str,
    *,
    reading_store: Any,
    catalog: Any,
) -> dict[str, Any]:
    """Legacy Markdown-only import: one Reading material per saved page."""

    source_paths = [Path(item).expanduser().resolve() for item in payload.get("paths", [])]
    if not source_paths:
        raise ValueError("没有提供要导入的字幕文件。")
    if len(source_paths) > 300:
        raise ValueError("一次最多导入 300 个字幕文件，请分批进行。")
    for path in source_paths:
        if path.suffix.lower() != ".md" or not path.is_file():
            raise ValueError(f"字幕文件不存在或不是 Markdown：{path.name}")

    course_title = str(payload.get("title") or bvid).strip()[:240]
    marker = f"[bilibili-plugin:{bvid}]"
    marker_description = (
        f"由「哔哩哔哩字幕助手」导入的 B 站时间轴字幕 · {bvid} {marker}"
    )[:2000]
    workspace_title = f"B站课程｜{course_title}"[:300]
    workspace = _workspace_for(
        catalog, marker, workspace_title, marker_description
    )

    imported: list[dict[str, Any]] = []
    for index, path in enumerate(source_paths):
        manifest = reading_store.ingest(path, filename=path.name)
        record = catalog.register_manifest(manifest)
        catalog.add_material(
            workspace.workspace_id,
            record.material_id,
            make_active=index == 0,
        )
        imported.append(
            {
                "material_id": record.material_id,
                "filename": record.filename,
                "title": record.title,
                "status": record.status.value,
            }
        )
    return _import_result(catalog, workspace.workspace_id, imported, mode="text")


def _import_native(
    payload: dict[str, Any],
    bvid: str,
    *,
    reading_store: Any,
    catalog: Any,
) -> dict[str, Any]:
    """Install timed captions as native remote-video reading materials."""

    from deeptutor.reading.catalog_models import IngestionStatus, SourceKind
    from deeptutor.reading.ingestion import (
        build_transcript_segments,
        normalize_transcript_segments,
        parse_bilibili_url,
        url_material_id,
    )
    from deeptutor.reading.models import OutlineEntry, UnitReference

    raw_path_value = str(payload.get("cues_path") or "").strip()
    if not raw_path_value:
        raise ValueError("原生定时媒体导入缺少字幕时间轴缓存。")
    cues_path = Path(raw_path_value).expanduser().resolve()
    if cues_path.suffix.lower() != ".json" or not cues_path.is_file():
        raise ValueError("字幕时间轴缓存不存在或不是 JSON 文件。")
    if cues_path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError("字幕时间轴缓存超过 64 MB 的安全上限。")
    try:
        raw_cache = json.loads(cues_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError("字幕时间轴缓存不是有效的 JSON。") from exc
    if not isinstance(raw_cache, dict):
        raise ValueError("字幕时间轴缓存格式无效。")
    if raw_cache.get("schema_version") != 1 or raw_cache.get("bvid") != bvid:
        raise ValueError("字幕时间轴缓存与要导入的视频不匹配。")

    by_page: dict[int, dict[str, Any]] = {}
    raw_pages = raw_cache.get("pages")
    if not isinstance(raw_pages, list):
        raise ValueError("字幕时间轴缓存中没有分P列表。")
    for item in raw_pages:
        if not isinstance(item, dict):
            continue
        try:
            number = int(item.get("page") or 0)
        except (TypeError, ValueError):
            continue
        cues = item.get("cues")
        if number > 0 and isinstance(cues, list) and cues:
            by_page[number] = item
    if not by_page:
        raise ValueError("字幕时间轴缓存中没有可导入的逐句字幕。")

    requested = payload.get("pages")
    if requested is None or requested == []:
        selected = sorted(by_page)
    else:
        selected = _checked_page_numbers(requested)
        if not selected:
            selected = sorted(by_page)
    unavailable = [number for number in selected if number not in by_page]
    if unavailable:
        raise ValueError(
            "以下分P还没有原生时间轴，请重新运行 download_subtitles（旧缓存加 force=true）："
            + "、".join(str(number) for number in unavailable)
        )

    try:
        raw_duration = float(raw_cache.get("duration_seconds") or 0)
    except (TypeError, ValueError):
        raw_duration = 0.0
    try:
        total_pages = int(raw_cache.get("total_pages") or max(by_page))
    except (TypeError, ValueError):
        total_pages = max(by_page)
    total_pages = max(total_pages, max(by_page))
    base_title = str(
        raw_cache.get("title") or payload.get("title") or bvid
    ).strip()[:240] or bvid
    cover_url = str(raw_cache.get("cover_url") or "").strip()
    marker = f"[bilibili-plugin-timed:{bvid}]"
    marker_description = (
        f"由「哔哩哔哩字幕助手」导入的原生定时媒体 · {bvid} {marker}"
    )[:2000]
    workspace_title = f"B站原生播放｜{base_title}"[:300]
    workspace = _workspace_for(
        catalog, marker, workspace_title, marker_description
    )

    imported: list[dict[str, Any]] = []
    for index, page_number in enumerate(selected):
        item = by_page[page_number]
        source_url = parse_bilibili_url(
            f"https://www.bilibili.com/video/{bvid}/?p={page_number}"
        ).canonical_url
        material_id = url_material_id(source_url)
        if not material_id:
            raise ValueError("无法为这个 B 站分P生成 DeepTutor 材料编号。")

        clean_rows: list[dict[str, Any]] = []
        for cue in item.get("cues") or []:
            if not isinstance(cue, dict):
                continue
            text = str(cue.get("content") or cue.get("text") or "").strip()
            if not text:
                continue
            try:
                start = float(cue.get("from", cue.get("start", 0)))
                end = float(cue.get("to", cue.get("end", start)))
            except (TypeError, ValueError):
                continue
            if not (math.isfinite(start) and math.isfinite(end)):
                continue
            start = max(0.0, start)
            end = max(start, end)
            clean_rows.append({"from": start, "to": end, "content": text})
        segments = build_transcript_segments(
            normalize_transcript_segments(clean_rows)
        )
        if not segments:
            raise ValueError(f"第 {page_number} P 的字幕时间轴为空，无法导入。")

        title = base_title
        part = str(item.get("title") or "").strip()
        if total_pages > 1 and part and part != base_title:
            title = f"{base_title} · P{page_number} {part}"[:500]
        filename = f"bilibili-{bvid}-p{page_number}.vtt"
        outline_titles = [_clock(row.start_seconds) for row in segments]
        reading_store.ingest_units(
            material_id,
            filename=filename,
            units=[row.text.strip() for row in segments],
            unit="segment",
            title=title,
            mime="text/vtt",
            extractor="bilibili-subtitles",
            render_mode="video",
            outline=[
                OutlineEntry(locator=position, title=outline_titles[position - 1])
                for position in range(1, len(segments) + 1)
            ],
            unit_refs=[
                UnitReference(
                    locator=position,
                    source_href=f"#t={int(row.start_seconds)}",
                    title=outline_titles[position - 1],
                )
                for position, row in enumerate(segments, start=1)
            ],
        )
        try:
            page_duration = float(item.get("duration_seconds") or 0)
        except (TypeError, ValueError):
            page_duration = 0.0
        if not math.isfinite(page_duration) or page_duration <= 0:
            page_duration = raw_duration if total_pages == 1 else 0.0
        record = catalog.upsert_material(
            content_id=material_id,
            material_id=material_id,
            filename=filename,
            title=title,
            source_kind=SourceKind.BILIBILI,
            source_url=source_url,
            mime="text/vtt",
            render_mode="video",
            cover_url=cover_url,
            duration_seconds=page_duration,
            status=IngestionStatus.READY,
        )
        catalog.add_material(
            workspace.workspace_id,
            record.material_id,
            make_active=index == 0,
        )
        imported.append(
            {
                "material_id": record.material_id,
                "filename": record.filename,
                "title": record.title,
                "status": record.status.value,
                "page": page_number,
                "segment_count": len(segments),
                "cue_count": len(clean_rows),
            }
        )
    return _import_result(catalog, workspace.workspace_id, imported, mode="native")


def _import_result(
    catalog: Any,
    workspace_id: str,
    imported: list[dict[str, Any]],
    *,
    mode: str,
) -> dict[str, Any]:
    refreshed = catalog.get_workspace(workspace_id)
    if refreshed is None:  # pragma: no cover - created immediately above
        raise RuntimeError("DeepTutor 阅读工作区创建后无法读取。")
    return {
        "ok": True,
        "mode": mode,
        "workspace": {
            "workspace_id": refreshed.workspace_id,
            "title": refreshed.title,
            "active_material_id": refreshed.active_material_id,
            "material_count": len(refreshed.tabs),
        },
        "materials": imported,
    }


def _import(payload: dict[str, Any]) -> dict[str, Any]:
    runtime_home = Path(os.environ["DEEPTUTOR_HOME"]).expanduser().resolve()
    reading_root = runtime_home / "data" / "user" / "workspace" / "reading"

    from deeptutor.reading.catalog_store import ReadingCatalogStore
    from deeptutor.reading.store import ReadingStore

    bvid = str(payload.get("bvid") or "").strip()
    if not bvid.startswith("BV") or len(bvid) != 12:
        raise ValueError("缺少有效的 BV 号。")
    mode = str(payload.get("mode") or "text").strip().lower()
    if mode not in {"native", "text"}:
        raise ValueError("mode 只能是 native（原生定时媒体）或 text（纯文本稿）。")
    reading_store = ReadingStore(reading_root)
    catalog = ReadingCatalogStore(reading_root)
    if mode == "native":
        return _import_native(
            payload, bvid, reading_store=reading_store, catalog=catalog
        )
    return _import_text(
        payload, bvid, reading_store=reading_store, catalog=catalog
    )


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read())
        if not isinstance(payload, dict):
            raise ValueError("导入请求必须是 JSON 对象。")
        result = _import(payload)
    except Exception as exc:  # Return a stable JSON error to the worker.
        result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    sys.stdout.write(json.dumps(result, ensure_ascii=False))
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
