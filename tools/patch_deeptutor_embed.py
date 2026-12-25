#!/usr/bin/env python3
"""Patch DeepTutor 1.7.7's compiled Bilibili adapter to host the local player.

DeepTutor 1.7.7 has no public embedding extension API. Its React bundle ships a
placeholder Bilibili iframe adapter (function ``$`` in one Next.js chunk). This
maintenance tool replaces only that function with the bridge in
``embed_bridge.js``. It is intentionally explicit: it writes to the installed
DeepTutor package and its runtime web copy, so the owner must choose to run it.

Usage (with DeepTutor stopped):
    python tools/patch_deeptutor_embed.py --site-packages PATH --apply
    python tools/patch_deeptutor_embed.py --site-packages PATH --restore
    python tools/patch_deeptutor_embed.py --site-packages PATH --status

DeepTutor's launcher serves its own copy under
``runtime/data/user/runtime/web``. If that directory exists beside the active
site-packages (or is supplied with ``--runtime-web``), the same adapter is
updated there too. Skip the runtime target with ``--no-runtime-web`` when only
preparing an offline wheel.

The patch is idempotent and a byte-for-byte backup is written once next to the
DeepTutor runtime before the first modification.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re
import shutil


STOCK_PREFIX = b"function $({source:e,startSeconds:t,duration:r,title:n,onController:l,onTime:i,onError:o})"
STOCK_END = b"var z=r(70165);"
BRIDGE_MARKER = b'var CHANNEL="deeptutor-bilibili-embed",ORIGIN="http://127.0.0.1:8768";'
READING_MARKER = b"window.__dtMaterialTitleFold"
READING_TOGGLE_MARKER = b"material-title-toggle"
READING_MODULES_MARKER = b"dt-reader-hidden-modules-v1"
BILIBILI_WRAPPER_OLD = (
    b'"bilibili"===e.source_kind&&ee?(0,a.jsx)("div",{className:`relative aspect-video w-full overflow-hidden '
    b'bg-black shadow-[0_18px_50px_rgba(0,0,0,.18)] ${eb?"mx-auto max-h-[calc(100vh-136px)] max-w-full rounded-lg":"rounded-2xl"}`,children:(0,a.jsx)($,{source:ee,'
)
BILIBILI_WRAPPER_NEW = (
    b'"bilibili"===e.source_kind&&ee?(0,a.jsx)("div",{className:"relative w-full",children:(0,a.jsx)($,{source:ee,'
)
PARAGRAPH_CLASS_OLD = b'className:"min-w-0",children:[(0,a.jsx)("p",{className:"text-[10px] font-semibold uppercase tracking-[0.14em] text-[var(--primary)]",children:I("Current passage")}),'
PARAGRAPH_CLASS_NEW = '''className:"min-w-0 flex-1",children:[(0,a.jsx)("p",{className:"text-[10px] font-semibold uppercase tracking-[0.14em] text-[var(--primary)]",children:"选择段落"}),'''.encode("utf-8")
PARAGRAPH_OLD = b'(0,a.jsx)("p",{className:"mt-1 truncate text-[11px] text-[var(--muted-foreground)] dark:text-[var(--foreground)]",children:eS?.title||I("Beginning")})'
PARAGRAPH_NEW = r'''(0,a.jsxs)("div",{style:{marginTop:4},children:[
    (0,a.jsx)("select",{"aria-label":"选择段落",value:M,onChange:function(e){R(Number(e.target.value))},style:{display:"block",width:"100%",maxWidth:"100%",borderRadius:8,border:"1px solid var(--border)",background:"var(--background)",color:"var(--foreground)",padding:"5px 8px",fontSize:11,lineHeight:1.5,cursor:"pointer"},children:(C||[]).map(function(e,t){return (0,a.jsx)("option",{value:e.locator,children:(0,z.X)((0,z.s)(e.sourceHref)||0)+" · "+String(e.text||"").slice(0,42)},String(e.locator)+"-"+t)})}),
    (0,a.jsx)("p",{style:{margin:"6px 0 0",whiteSpace:"pre-wrap",overflowWrap:"anywhere",fontSize:12,lineHeight:1.7,color:"var(--foreground)"},children:eL?.text||eS?.title||I("Beginning")})
  ]})'''.replace("\n", "").encode("utf-8")
PARAGRAPH_PREV = b'(0,a.jsx)("button",{type:"button",onClick:()=>R(Math.max(1,M-1)),disabled:M<=1,className:"rounded-lg px-2 py-1 text-[10.5px] text-[var(--muted-foreground)] hover:bg-[var(--muted)] disabled:opacity-30",children:I("Previous")}),'
PARAGRAPH_NEXT = b'(0,a.jsx)("button",{type:"button",onClick:()=>R(Math.min(r.length,M+1)),disabled:M>=r.length,className:"rounded-lg px-2 py-1 text-[10.5px] text-[var(--muted-foreground)] hover:bg-[var(--muted)] disabled:opacity-30",children:I("Next")})'
CAPTION_LIST_OLD = b',(0,a.jsx)("div",{"aria-live":"polite",className:"grid shrink-0 grid-cols-1 gap-1 rounded-xl bg-[var(--card)] px-3 py-2 text-[11.5px] leading-[1.55] shadow-[var(--dt-shadow-xs,0_0_0_1px_rgba(0,0,0,.06))]",children:[eL,ez].map('
CAPTION_LIST_HIDDEN = b',"bilibili"!==e.source_kind&&(0,a.jsx)("div",{"aria-live":"polite",className:"grid shrink-0 grid-cols-1 gap-1 rounded-xl bg-[var(--card)] px-3 py-2 text-[11.5px] leading-[1.55] shadow-[var(--dt-shadow-xs,0_0_0_1px_rgba(0,0,0,.06))]",children:[eL,ez].map('


def find_chunk(web_root: Path) -> Path:
    chunks = web_root / ".next" / "static" / "chunks"
    if not chunks.is_dir():
        raise SystemExit(f"找不到 DeepTutor 前端构建目录：{chunks}")
    candidates = [
        path
        for path in chunks.glob("*.js")
        if path.name != "1241.79d178d876a2610b.js" and STOCK_PREFIX in path.read_bytes()
    ]
    named = chunks / "1241.79d178d876a2610b.js"
    if named.is_file() and (STOCK_PREFIX in named.read_bytes() or BRIDGE_MARKER in named.read_bytes()):
        return named
    if len(candidates) == 1:
        return candidates[0]
    raise SystemExit("找不到唯一的 DeepTutor Bilibili 适配器 chunk；这个版本尚未适配。")


def backup_path(chunk: Path, backup_dir: Path) -> Path:
    digest = hashlib.sha256(str(chunk.resolve()).encode("utf-8")).hexdigest()[:16]
    # Backups live outside both web roots so the static servers never expose
    # them, and reinstalling the package does not remove the original.
    return backup_dir / f"deeptutor-web-bilibili-{digest}.orig"


def patch_bytes(source: bytes, bridge: bytes) -> bytes:
    if BRIDGE_MARKER not in source:
        start = source.find(STOCK_PREFIX)
        if start < 0:
            raise ValueError("找不到原生 Bilibili iframe 适配器")
        end = source.find(STOCK_END, start)
        if end < 0:
            raise ValueError("找不到 Bilibili 适配器的结束标记")
        source = source[:start] + bridge + source[end:]
    if BILIBILI_WRAPPER_NEW not in source:
        if BILIBILI_WRAPPER_OLD not in source:
            raise ValueError("找不到 Bilibili 阅读区容器（无法放置视频下方的实时字幕）")
        source = source.replace(BILIBILI_WRAPPER_OLD, BILIBILI_WRAPPER_NEW, 1)
    if PARAGRAPH_NEW not in source:
        if source.count(PARAGRAPH_CLASS_OLD) != 1 or source.count(PARAGRAPH_OLD) != 1:
            raise ValueError("找不到 DeepTutor 当前段落卡片（无法改成段落选择器）")
        source = source.replace(PARAGRAPH_CLASS_OLD, PARAGRAPH_CLASS_NEW, 1)
        source = source.replace(PARAGRAPH_OLD, PARAGRAPH_NEW, 1)
        if source.count(PARAGRAPH_PREV) != 1 or source.count(PARAGRAPH_NEXT) != 1:
            raise ValueError("找不到 DeepTutor 段落步进按钮（无法移除旧控件）")
        source = source.replace(PARAGRAPH_PREV + PARAGRAPH_NEXT, b"", 1)
    if CAPTION_LIST_HIDDEN not in source:
        if source.count(CAPTION_LIST_OLD) != 1:
            raise ValueError("找不到 DeepTutor 下方压缩字幕列表（无法为 B站阅读模式隐藏）")
        source = source.replace(CAPTION_LIST_OLD, CAPTION_LIST_HIDDEN, 1)
    return source


def find_reading_chunk(web_root: Path) -> Path:
    """Find the compiled reader chunk in a stock or already-enhanced install."""
    chunks = web_root / ".next" / "static" / "chunks"
    candidates = [path for path in chunks.glob("7764-*.js") if b"dt-crumb-rows" in path.read_bytes()]
    if not candidates:
        raise SystemExit("找不到 DeepTutor 资料选择器 chunk；这个版本尚未适配。")
    # An upgrade leaves the untouched stock-named chunk beside the previous
    # content-addressed enhancement. Always rebuild from that canonical stock
    # file so a newer reading_ui.js replaces the older injected implementation
    # instead of patch_reading_bytes() treating it as already up to date.
    stock = [p for p in candidates if READING_MARKER not in p.read_bytes()]
    if len(stock) == 1:
        return stock[0]
    enhanced = [p for p in candidates if READING_MARKER in p.read_bytes() and READING_TOGGLE_MARKER in p.read_bytes()]
    if len(enhanced) == 1:
        return enhanced[0]
    # A previous upgrade may have written the new implementation back into a
    # stock-named chunk before another old view still exists. Prefer the file
    # carrying the latest reader-module marker.
    latest = [p for p in enhanced if READING_MODULES_MARKER in p.read_bytes()]
    if latest:
        # Both the canonical staging name and a content-addressed copy can
        # contain identical latest bytes after a cache bust. They are
        # interchangeable; choose deterministically.
        return sorted(latest, key=lambda path: path.name)[0]
    raise SystemExit("无法唯一确定 DeepTutor 资料选择器 chunk；未修改任何文件。")


def patch_reading_bytes(source: bytes, reader_ui: bytes) -> bytes:
    """Append the self-contained material-title enhancement to the reader chunk."""
    if READING_MARKER in source:
        return source
    if b"dt-crumb-rows" not in source:
        raise ValueError("找不到资料选择器菜单（无法折叠长资料名）")
    return source.rstrip() + b"\n/* deeptutor-reading-ui-fold-v1 */\n" + reader_ui.rstrip() + b"\n"


def cache_bust_patched_bundle(root: Path, chunk: Path) -> None:
    """Give the patched module and its webpack runtime new content-addressed names.

    Next serves ``/_next/static/chunks/*`` as ``immutable`` for a year. The
    stock reader already cached the *old* JavaScript under the same file name,
    so changing bytes in place is invisible to a normal reload. A new chunk
    hash in webpack's runtime table, the react-loadable manifests and a new
    webpack runtime file name make every new HTML document request the fixed
    bridge without asking the learner to clear browser cache.
    """
    next_dir = root / ".next"
    chunks = next_dir / "static" / "chunks"
    if not chunks.is_dir():
        return
    parts = chunk.name.split(".")
    if len(parts) != 3 or parts[0] != "1241":
        return
    patched = chunk.read_bytes()
    new_hash = hashlib.sha256(patched).hexdigest()[:16]
    new_chunk = chunk.with_name(f"1241.{new_hash}.js")
    new_chunk.write_bytes(patched)

    new_mapping = f'1241:"{new_hash}"'.encode()
    replacements = {
        old.name.encode(): new_chunk.name.encode()
        for old in chunks.glob("1241.*.js")
        if old.is_file()
    }
    replacements[chunk.name.encode()] = new_chunk.name.encode()
    old_runtime_files = []
    mapping_pattern = re.compile(rb'1241:"[0-9a-f]{16}"')
    for runtime in chunks.glob("webpack-*.js"):
        data = runtime.read_bytes()
        if not mapping_pattern.search(data):
            continue
        new_data = mapping_pattern.sub(new_mapping, data)
        new_name = f"webpack-{hashlib.sha256(new_data).hexdigest()[:16]}.js"
        target = chunks / new_name
        if new_data != data or not target.exists() or target.read_bytes() != new_data:
            target.write_bytes(new_data)
        old_runtime_files.append(runtime)
        if runtime.name != new_name:
            replacements[runtime.name.encode()] = new_name.encode()

    # Apply all substitutions in one pass to the prerendered HTML, build and
    # route manifests, and server bundles that contain literal asset names.
    generated = {new_chunk, *(chunks / v.decode() for v in replacements.values())}
    for path in next_dir.rglob("*"):
        if not path.is_file() or path in generated or path in old_runtime_files:
            continue
        if path.parent == chunks and path.name.startswith("1241."):
            continue
        try:
            if path.stat().st_size > 25_000_000:
                continue
            data = path.read_bytes()
        except OSError:
            continue
        updated = data
        for old, new in replacements.items():
            updated = updated.replace(old, new)
        if updated != data:
            path.write_bytes(updated)


def cache_bust_reading_bundle(root: Path, chunk: Path) -> None:
    """Content-address the enhanced 7764 reader chunk and its webpack runtime."""
    next_dir = root / ".next"
    chunks = next_dir / "static" / "chunks"
    if not chunks.is_dir():
        return
    if not chunk.name.startswith("7764-") or not chunk.name.endswith(".js"):
        return
    patched = chunk.read_bytes()
    new_hash = hashlib.sha256(patched).hexdigest()
    # The build already uses a content hash. For an idempotent apply this is
    # normally the same name that find_reading_chunk returned.
    new_chunk = chunk.with_name(f"7764-{new_hash[:16]}.js")
    if new_chunk != chunk:
        new_chunk.write_bytes(patched)
    # On an upgrade the pre-patch source of truth can be the stock-named chunk
    # while Next's manifests still reference the previous enhanced name (or
    # vice versa). Point every existing 7764 bundle name at the new content-
    # addressed file, otherwise one stale reference keeps loading old bytes.
    replacements: dict[bytes, bytes] = {
        old.name.encode(): new_chunk.name.encode()
        for old in chunks.glob("7764-*.js")
        if old.is_file() and old.name != new_chunk.name
    }
    replacements[chunk.name.encode()] = new_chunk.name.encode()
    if new_chunk != chunk:
        for runtime in chunks.glob("webpack-*.js"):
            data = runtime.read_bytes()
            if chunk.name.encode() not in data:
                continue
            new_data = data.replace(chunk.name.encode(), new_chunk.name.encode())
            new_runtime_name = f"webpack-{hashlib.sha256(new_data).hexdigest()[:16]}.js"
            target = chunks / new_runtime_name
            if new_data != data or not target.exists() or target.read_bytes() != new_data:
                target.write_bytes(new_data)
            replacements[runtime.name.encode()] = new_runtime_name.encode()
    generated = {new_chunk, *(chunks / value.decode() for value in replacements.values())}
    for path in next_dir.rglob("*"):
        if not path.is_file() or path in generated or path.parent == chunks and path.name.startswith("7764-"):
            continue
        try:
            if path.stat().st_size > 25_000_000:
                continue
            data = path.read_bytes()
        except OSError:
            continue
        updated = data
        for old, new in replacements.items():
            updated = updated.replace(old, new)
        if updated != data:
            path.write_bytes(updated)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site-packages", type=Path, required=True)
    parser.add_argument("--runtime-web", type=Path, default=None)
    parser.add_argument("--backup-dir", type=Path, default=None)
    parser.add_argument("--no-runtime-web", action="store_true")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--apply", action="store_true")
    action.add_argument("--restore", action="store_true")
    action.add_argument("--status", action="store_true")
    args = parser.parse_args()
    if not args.site_packages.is_dir():
        raise SystemExit(f"找不到 DeepTutor site-packages：{args.site_packages}")
    install_root = args.site_packages.resolve().parents[2]
    backup_dir = args.backup_dir or install_root / "runtime" / "backups"
    roots = [args.site_packages / "deeptutor_web"]
    runtime_web = args.runtime_web
    if runtime_web is None and not args.no_runtime_web:
        candidate = install_root / "runtime" / "data" / "user" / "runtime" / "web"
        if candidate.is_dir():
            runtime_web = candidate
    if runtime_web is not None and runtime_web.resolve() not in {p.resolve() for p in roots}:
        roots.append(runtime_web)
    targets: list[tuple[Path, Path]] = []
    for root in roots:
        chunk = find_chunk(root)
        targets.append((chunk, backup_path(chunk, backup_dir)))
    reading_targets: list[tuple[Path, Path]] = []
    for root in roots:
        try:
            chunk = find_reading_chunk(root)
        except SystemExit:
            continue
        digest = hashlib.sha256(str(chunk.resolve()).encode("utf-8")).hexdigest()[:16]
        reading_targets.append((chunk, backup_dir / f"deeptutor-web-reader-{digest}.orig"))
    if args.status:
        for chunk, backup in targets:
            current = chunk.read_bytes()
            print(f"chunk={chunk}\npatched={BRIDGE_MARKER in current}\nbytes={len(current)}\nbackup={backup} exists={backup.is_file()}")
        for chunk, backup in reading_targets:
            current = chunk.read_bytes()
            print(f"reading_chunk={chunk}\nreadingPatched={READING_MARKER in current}\nbytes={len(current)}\nbackup={backup} exists={backup.is_file()}")
        return 0
    if args.restore:
        for chunk, backup in targets:
            if not backup.is_file():
                raise SystemExit(f"找不到备份，无法还原：{backup}")
        for chunk, backup in targets:
            shutil.copyfile(backup, chunk)
            print(f"已还原 DeepTutor 原生前端适配器：{chunk}")
        for chunk, backup in reading_targets:
            if backup.is_file():
                shutil.copyfile(backup, chunk)
                print(f"已还原 DeepTutor 原生资料选择器：{chunk}")
        return 0
    bridge_path = Path(__file__).with_name("embed_bridge.js")
    bridge = bridge_path.read_bytes().rstrip() + b"\n"
    for chunk, backup in targets:
        current = chunk.read_bytes()
        # Always rebuild an already patched file from the byte-exact original.
        # This lets ``--apply`` upgrade an earlier bridge template instead of
        # silently leaving the old version in place.
        original = backup.read_bytes() if backup.is_file() else current
        try:
            updated = patch_bytes(original, bridge)
        except ValueError as exc:
            raise SystemExit(f"{exc}；停止修改。") from exc
        if updated == current:
            print(f"补丁已是最新版本，无需重复应用：{chunk}")
            continue
        if not backup.is_file():
            backup.parent.mkdir(parents=True, exist_ok=True)
            backup.write_bytes(original)
        # The archive is served by Next; backups stay in the runtime backup
        # directory above, never under a static route.
        chunk.write_bytes(updated)
        print(f"已为 DeepTutor 接入内嵌 B站播放器适配器：{chunk}（{len(current)} → {len(updated)} 字节）")
    for root, (chunk, _backup) in zip(roots, targets):
        cache_bust_patched_bundle(root, chunk)
    reader_ui_path = Path(__file__).with_name("reading_ui.js")
    reader_ui = reader_ui_path.read_bytes().rstrip() + b"\n"
    refreshed_reading: list[tuple[Path, Path]] = []
    for root, (chunk, backup) in zip(roots, reading_targets):
        current = chunk.read_bytes()
        original = backup.read_bytes() if backup.is_file() else current
        try:
            updated = patch_reading_bytes(original, reader_ui)
        except ValueError as exc:
            raise SystemExit(f"{exc}；停止修改。") from exc
        if updated != current:
            if not backup.is_file():
                backup.parent.mkdir(parents=True, exist_ok=True)
                backup.write_bytes(current)
            chunk.write_bytes(updated)
            print(f"已为 DeepTutor 增加资料名展开/收起：{chunk}（{len(current)} → {len(updated)} 字节）")
        refreshed_reading.append((root, chunk))
    for root, chunk in refreshed_reading:
        cache_bust_reading_bundle(root, chunk)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
