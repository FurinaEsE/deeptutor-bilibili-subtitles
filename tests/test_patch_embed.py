"""Safe offline tests for the DeepTutor bridge installer and cache busting."""
from __future__ import annotations

import importlib.util
import hashlib
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("patch_deeptutor_embed", ROOT / "tools" / "patch_deeptutor_embed.py")
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


class PatchEmbedTests(unittest.TestCase):
    def test_reader_ui_patch_includes_layout_fix_and_is_idempotent(self) -> None:
        ui = (ROOT / "tools" / "reading_ui.js").read_bytes()
        self.assertIn(b"dt-reader-hidden-modules-v1", ui)
        self.assertIn(b"dt-reader-module-bar", ui)
        source = b"stock-reader;dt-crumb-rows"
        patched = mod.patch_reading_bytes(source, ui)
        self.assertIn(mod.READING_MODULES_MARKER, patched)
        self.assertEqual(mod.patch_reading_bytes(patched, ui), patched)
        with self.assertRaises(ValueError):
            mod.patch_reading_bytes(b"unrelated", ui)

    def test_reader_cache_bust_updates_stock_previous_and_runtime_references(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            chunks = root / ".next" / "static" / "chunks"
            chunks.mkdir(parents=True)
            staging = chunks / "7764-4335d54f3e7d9eca.js"
            previous = chunks / "7764-e188538c739af292.js"
            runtime = chunks / "webpack-old.js"
            manifest = root / ".next" / "page_client-reference-manifest.js"
            data = b"new-reader-bytes"
            staging.write_bytes(data)
            previous.write_bytes(b"old-enhanced-reader")
            runtime.write_text('u=()=>"static/chunks/7764-e188538c739af292.js"', encoding="utf-8")
            manifest.write_text('["static/chunks/7764-4335d54f3e7d9eca.js","static/chunks/7764-e188538c739af292.js","static/chunks/webpack-old.js"]', encoding="utf-8")
            mod.cache_bust_reading_bundle(root, staging)
            digest = hashlib.sha256(data).hexdigest()[:16]
            current = chunks / f"7764-{digest}.js"
            self.assertEqual(current.read_bytes(), data)
            expected = f"7764-{digest}.js"
            self.assertIn(expected, manifest.read_text(encoding="utf-8"))
            self.assertNotIn("7764-e188538c739af292.js", manifest.read_text(encoding="utf-8"))
            rt = [p for p in chunks.glob("webpack-*.js") if expected.encode() in p.read_bytes()]
            self.assertEqual(len(rt), 1)
            self.assertIn(rt[0].name, manifest.read_text(encoding="utf-8"))

    def test_patch_replaces_bridge_and_expands_bilibili_stage_for_caption_strip(self) -> None:
        bridge = b"function $(){var CHANNEL=\"deeptutor-bilibili-embed\",ORIGIN=\"http://127.0.0.1:8768\";return [VIDEO,CAPTION];}"
        stock = (
            b"prefix;"
            + mod.STOCK_PREFIX
            + b"{native-iframe-body}"
            + mod.STOCK_END
            + b"middle;"
            + mod.BILIBILI_WRAPPER_OLD
            + b"rest;"
            + mod.PARAGRAPH_CLASS_OLD
            + mod.PARAGRAPH_OLD
            + b","
            + mod.PARAGRAPH_PREV
            + mod.PARAGRAPH_NEXT
            + b"]}];}"
            + b"after-paragraph;"
            + mod.CAPTION_LIST_OLD
            + b"eL,ez].map(...)})]"
        )
        patched = mod.patch_bytes(stock, bridge)
        self.assertIn(bridge, patched)
        self.assertIn(mod.BILIBILI_WRAPPER_NEW, patched)
        self.assertNotIn(mod.BILIBILI_WRAPPER_OLD, patched)
        self.assertNotIn(b"{native-iframe-body}", patched)
        self.assertIn(mod.PARAGRAPH_CLASS_NEW, patched)
        self.assertIn(mod.PARAGRAPH_NEW, patched)
        self.assertIn("选择段落".encode(), patched)
        self.assertIn("R(Number(e.target.value))".encode(), patched)
        self.assertNotIn(mod.PARAGRAPH_PREV, patched)
        self.assertNotIn(mod.PARAGRAPH_NEXT, patched)
        self.assertNotIn(mod.CAPTION_LIST_OLD, patched)
        self.assertIn(mod.CAPTION_LIST_HIDDEN, patched)
        self.assertIn(b'"bilibili"!==e.source_kind&&(0,a.jsx)', patched)
        self.assertEqual(mod.patch_bytes(patched, bridge), patched, "re-applying must be idempotent")
        broken = stock.replace(mod.BILIBILI_WRAPPER_OLD, b"unexpected-layout")
        with self.assertRaises(ValueError):
            mod.patch_bytes(broken, bridge)

    def test_cache_bust_updates_existing_version_and_old_runtime_to_new_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            next_dir = root / ".next"
            chunks = next_dir / "static" / "chunks"
            chunks.mkdir(parents=True)
            named = chunks / "1241.79d178d876a2610b.js"
            runtime = chunks / "webpack-old.js"
            manifest = next_dir / "app-build-manifest.json"
            first = b"patched-bundle-version-one"
            named.write_bytes(first)
            runtime.write_bytes(b'x={1241:"79d178d876a2610b"};')
            manifest.write_text('{"files":["static/chunks/1241.79d178d876a2610b.js","static/chunks/webpack-old.js"]}', encoding="utf-8")

            mod.cache_bust_patched_bundle(root, named)
            h1 = hashlib.sha256(first).hexdigest()[:16]
            c1 = chunks / f"1241.{h1}.js"
            self.assertEqual(c1.read_bytes(), first)
            r1 = next(p for p in chunks.glob("webpack-*.js") if f'1241:"{h1}"'.encode() in p.read_bytes())
            text = manifest.read_text(encoding="utf-8")
            self.assertIn(c1.name, text)
            self.assertIn(r1.name, text)
            self.assertNotIn("79d178d876a2610b", text)
            self.assertNotIn("webpack-old.js", text)

            # Upgrade a previously cache-busted bridge. The live runtime already
            # points at h1, while the on-disk stock-named chunk is being rebuilt.
            second = b"patched-bundle-version-two-with-live-captions"
            named.write_bytes(second)
            mod.cache_bust_patched_bundle(root, named)
            h2 = hashlib.sha256(second).hexdigest()[:16]
            self.assertNotEqual(h2, h1)
            self.assertEqual((chunks / f"1241.{h2}.js").read_bytes(), second)
            rt = next(p for p in chunks.glob("webpack-*.js") if f'1241:"{h2}"'.encode() in p.read_bytes())
            self.assertNotIn(f'1241:"{h1}"'.encode(), rt.read_bytes())
            text = manifest.read_text(encoding="utf-8")
            self.assertIn(f"1241.{h2}.js", text)
            self.assertIn(rt.name, text)
            self.assertNotIn(f"1241.{h1}.js", text)
            self.assertNotIn(r1.name, text)

            # Reapplying the same bytes does not create a different runtime.
            before = {p.name for p in chunks.glob("*.js")}
            mod.cache_bust_patched_bundle(root, named)
            self.assertEqual({p.name for p in chunks.glob("*.js")}, before)


if __name__ == "__main__":
    unittest.main()
