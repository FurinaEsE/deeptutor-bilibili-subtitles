"""Import rendered subtitle Markdown using DeepTutor's own Reading store.

This file is intentionally a standalone script. The plugin worker lives in a
managed virtual environment which does not contain DeepTutor itself, so the
worker runs this file with DeepTutor's host virtual-environment Python and
sends a small JSON document on standard input.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from typing import Any


def _import(payload: dict[str, Any]) -> dict[str, Any]:
    runtime_home = Path(os.environ["DEEPTUTOR_HOME"]).expanduser().resolve()
    reading_root = runtime_home / "data" / "user" / "workspace" / "reading"

    from deeptutor.reading.catalog_store import ReadingCatalogStore
    from deeptutor.reading.store import ReadingStore

    source_paths = [Path(item).expanduser().resolve() for item in payload.get("paths", [])]
    if not source_paths:
        raise ValueError("没有提供要导入的字幕文件。")
    if len(source_paths) > 300:
        raise ValueError("一次最多导入 300 个字幕文件，请分批进行。")
    for path in source_paths:
        if path.suffix.lower() != ".md" or not path.is_file():
            raise ValueError(f"字幕文件不存在或不是 Markdown：{path.name}")

    bvid = str(payload.get("bvid") or "").strip()
    if not bvid.startswith("BV") or len(bvid) != 12:
        raise ValueError("缺少有效的 BV 号。")
    course_title = str(payload.get("title") or bvid).strip()[:240]
    marker = f"[bilibili-plugin:{bvid}]"
    marker_description = (
        f"由「哔哩哔哩字幕助手」导入的 B 站时间轴字幕 · {bvid} {marker}"
    )[:2000]
    workspace_title = f"B站课程｜{course_title}"[:300]

    reading_store = ReadingStore(reading_root)
    catalog = ReadingCatalogStore(reading_root)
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
            workspace_title,
            material_ids=(),
            description=marker_description,
            color="blue",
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
    refreshed = catalog.get_workspace(workspace.workspace_id)
    if refreshed is None:  # pragma: no cover - created immediately above
        raise RuntimeError("DeepTutor 阅读工作区创建后无法读取。")
    return {
        "ok": True,
        "workspace": {
            "workspace_id": refreshed.workspace_id,
            "title": refreshed.title,
            "active_material_id": refreshed.active_material_id,
            "material_count": len(refreshed.tabs),
        },
        "materials": imported,
    }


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

