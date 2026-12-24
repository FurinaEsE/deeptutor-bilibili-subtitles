from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from deeptutor_bili_subtitles.transcript import (
    format_timestamp,
    page_filename,
    render_markdown,
    safe_filename,
)
from deeptutor_bili_subtitles.ui import render_page, write_frontend


class MarkdownTests(unittest.TestCase):
    def test_timestamp_and_filename_safety(self) -> None:
        self.assertEqual(format_timestamp(59.9), "00:59")
        self.assertEqual(format_timestamp(3600), "01:00:00")
        self.assertEqual(safe_filename(' a<b>:"c/d\\e|f?g* '), "a_b___c_d_e_f_g_")
        self.assertEqual(safe_filename("CON"), "part_CON")
        self.assertEqual(page_filename(2, "../连续"), "02__连续.md")

    def test_render_markdown_has_provenance_and_plain_lines(self) -> None:
        markdown = render_markdown(
            video={"bvid": "BV1mN411r7VM", "title": "高数", "owner": "老师"},
            page={"page": 2, "part": "极限"},
            cues=[{"from": 1.5, "to": 3, "content": "第一行\n第二行"}],
            track={"lan_doc": "中文", "kind": "human"},
            total_pages=5,
        )
        self.assertTrue(markdown.startswith("# 极限\n"))
        self.assertIn("来源：https://www.bilibili.com/video/BV1mN411r7VM/?p=2", markdown)
        self.assertIn("第 2 / 5 P", markdown)
        self.assertIn("00:01 第一行 第二行", markdown)


class UiTests(unittest.TestCase):
    def test_account_name_is_escaped_and_page_is_static(self) -> None:
        page = render_page("logged_in", account={"uname": '<img src=x onerror="alert(1)">'})
        self.assertNotIn("<img src=x", page)
        self.assertIn("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;", page)
        self.assertNotIn("<script", page.lower())
        self.assertIn("可视化操作台已提供点击流程", page)
        self.assertIn('href="http://127.0.0.1:8768/"', page)

    def test_qr_page_has_no_plaintext_key_and_no_script(self) -> None:
        page = render_page("waiting", qr_svg='<svg xmlns="http://www.w3.org/2000/svg"><rect/></svg>')
        self.assertIn("data:image/svg+xml;base64,", page)
        self.assertNotIn("<script", page.lower())

    def test_write_frontend_assets_are_generated_together(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            write_frontend(root)
            self.assertIn("还没有登录哔哩哔哩", (root / "index.html").read_text(encoding="utf-8"))
            write_frontend(root, state="waiting", qr_svg='<svg xmlns="http://www.w3.org/2000/svg"/>')
            self.assertIn("data:image/svg+xml;base64,", (root / "index.html").read_text(encoding="utf-8"))
            self.assertEqual((root / "qr.svg").read_text(encoding="utf-8"), '<svg xmlns="http://www.w3.org/2000/svg"/>')

    def test_frontend_manifest_contract(self) -> None:
        root = Path(__file__).resolve().parents[1] / "deeptutor_bili_subtitles"
        raw = json.loads((root / "frontend" / "page.json").read_text(encoding="utf-8"))
        self.assertEqual(
            set(raw),
            {"schema_version", "entry", "assets"},
        )
        self.assertEqual(raw["schema_version"], "deeptutor.plugin-frontend-page/v1")
        self.assertIn(raw["entry"], raw["assets"])
        for asset in raw["assets"]:
            resolved = (root / asset).resolve()
            self.assertTrue(resolved.is_file())
            resolved.relative_to(root.resolve())


if __name__ == "__main__":
    unittest.main()
