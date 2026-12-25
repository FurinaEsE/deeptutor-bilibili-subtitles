"""DeepTutor plugin worker: Bilibili QR login, subtitle download and import."""

from __future__ import annotations

import io
import json
import sys
import time
from typing import Any, Mapping

import segno

from . import CONSOLE_URL, PAGE_URL, PLUGIN_ID, TOOL_ID, __version__
from .client import (
    BiliAuthError,
    BiliClient,
    BiliError,
    parse_pages_selector,
    resolve_source,
    select_track,
)
from .library_import import HostImportError, run_host_import
from .store import PluginStore
from .transcript import format_timestamp, page_filename, render_markdown


TOOL_DEFINITION: dict[str, Any] = {
    "name": TOOL_ID,
    "description": (
        "哔哩哔哩字幕助手。用户提到 B 站/Bilibili 网课、视频字幕、扫码登录或把视频字幕"
        "导入 DeepTutor 伴读时使用。支持：扫码登录（login_start 然后 login_status）、"
        "检查登录状态、退出登录、列出视频分P、下载平台已有的时间轴字幕、把字幕导入 "
        "DeepTutor 沉浸式阅读的原生定时媒体（自建网页播放器 + 可跳转时间轴、实时字幕和弹幕）。"
        "import_source 可把一条视频链接直接处理为已导入的课程，支持导入全部P或只导入链接指定的此P。"
        "用户说打开字幕操作台/字幕助手，或需要可视化点击登录/导入时，用 open_console 返回本机"
        "操作台的可点击入口；该动作只返回入口链接，不打开浏览器、不修改登录状态。"
        "只读取已有字幕，不下载视频/音频，"
        "不做语音识别/OCR，不能凭空生成视频没有的字幕。工具只返回状态，绝不返回 Cookie。"
        "典型流程：login_start → 请用户在「B站字幕操作台」扫码 → 用户确认后 login_status → "
        "用户给出视频链接时可用 import_source 直接导入；如果用户没有说明导入全部P还是此P，"
        "必须先询问清楚，不能擅自选择。"
    ),
    "parameters": [
        {
            "name": "action",
            "type": "string",
            "description": (
                "要执行的操作：login_start 生成扫码登录二维码；login_status 检查登录/扫码结果；"
                "logout 退出并清除插件保存的登录会话；list_pages 列出视频分P；"
                "download_subtitles 下载已有字幕并保存逐句时间轴到插件目录；import_to_library "
                "把已下载字幕导入 DeepTutor 沉浸式阅读，默认创建/更新原生定时媒体工作区；"
                "import_source 直接按 scope 下载并导入视频链接；open_console 返回本机 B站字幕操作台"
                "的可点击入口链接（不需要 source）。"
            ),
            "required": True,
            "enum": [
                "login_start",
                "login_status",
                "logout",
                "list_pages",
                "download_subtitles",
                "import_to_library",
                "import_source",
                "open_console",
            ],
        },
        {
            "name": "source",
            "type": "string",
            "description": (
                "B站视频的 BV 号（如 BV1xx...）、bilibili.com 视频链接或 b23.tv 短链。"
                "list_pages、download_subtitles、import_to_library 需要；链接里的 ?p= 可指定起始分P。"
            ),
            "required": False,
            "default": "",
        },
        {
            "name": "pages",
            "type": "string",
            "description": (
                "要处理的视频分P，例如 '1' 或 '1,3-5'。省略时：若 source 链接带 p 参数则处理该分P，"
                "否则处理全部分P（下载受单次运行时间预算限制，可再次调用继续剩余分P）。"
            ),
            "required": False,
            "default": "",
        },
        {
            "name": "scope",
            "type": "string",
            "description": (
                "仅 import_source 使用：all 表示下载并导入这个视频的全部分P；"
                "current 表示只下载并导入 source 链接指定的分P（没有 ?p= 时是第1P）。"
                "用户没有明确说全部P还是此P时必须先询问。"
            ),
            "required": False,
            "default": "all",
            "enum": ["all", "current"],
        },
        {
            "name": "force",
            "type": "boolean",
            "description": "仅 download_subtitles 使用：true 时重新下载已保存的分P，默认 false 跳过已有文件。",
            "required": False,
            "default": False,
        },
        {
            "name": "mode",
            "type": "string",
            "description": (
                "仅 import_to_library 使用：native（默认）导入自建定时媒体播放器模式，有实时字幕、基础弹幕和下方时间轴；"
                "text 只导入 Markdown 纯文本稿，不提供内嵌播放器，适合兼容旧缓存。"
            ),
            "required": False,
            "default": "native",
            "enum": ["native", "text"],
        },
    ],
}


def _result(
    success: bool,
    content: str,
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "success": bool(success),
        "content": content,
        "sources": [],
        "metadata": dict(metadata or {}),
    }


def _qr_svg(url: str) -> str:
    qr = segno.make(url, error="m", encoding="utf-8", micro=False)
    output = io.BytesIO()
    qr.save(
        output,
        kind="svg",
        scale=6,
        border=4,
        dark="#10223d",
        light="#ffffff",
        xmldecl=False,
        nl=False,
    )
    return output.getvalue().decode("utf-8")


class SubtitlesPlugin:
    """Testable worker implementation with no module-global login state."""

    def __init__(
        self,
        *,
        store: PluginStore | None = None,
        client: BiliClient | None = None,
        budget_seconds: float = 42.0,
        importer: Any = run_host_import,
        now: Any = time.time,
        monotonic: Any = time.monotonic,
    ) -> None:
        self.store = store or PluginStore()
        self.client = client or BiliClient()
        self.budget_seconds = float(budget_seconds)
        self.importer = importer
        self.now = now
        self.monotonic = monotonic

    # --------------------------------------------------------------- login flow
    def login_start(self) -> dict[str, Any]:
        generated = self.client.qr_generate()
        svg = _qr_svg(generated["url"])
        created_at = float(self.now())
        expires_at = min(float(generated["expires_at"]), created_at + 180.0)
        self.store.save_pending(
            {"key": generated["key"], "created_at": created_at, "expires_at": expires_at}
        )
        self.store.save_qr_svg(svg)
        shown = self.store.publish_ui("waiting", qr_svg=svg)
        return _result(
            True,
            "已生成哔哩哔哩扫码登录二维码。请打开桌面或开始菜单里的「B站字幕操作台」"
            "（或在本机浏览器打开 http://127.0.0.1:8768/ ），用手机哔哩哔哩 App 扫码并确认。"
            "二维码约 3 分钟内有效。确认后请对我说「已确认」，我再检查登录结果。"
            + ("" if shown else "（扫码页面刷新失败，请重新安装插件后再试。）"),
            {"state": "waiting", "login_page": PAGE_URL, "expires_in_seconds": 180},
        )

    def login_status(self) -> dict[str, Any]:
        pending = self.store.load_pending()
        if pending is None:
            cached_account = self.store.load_account()
            cookies = self.store.load_cookies()
            if cookies:
                if cached_account is None:
                    try:
                        cached_account = self.client.account(cookies)
                    except BiliAuthError:
                        self.store.clear_auth()
                        self.store.publish_ui("logged_out")
                        return _result(False, "哔哩哔哩登录已过期，请重新让我开始扫码登录。", {"state": "expired"})
                    except BiliError:
                        return _result(False, "暂时无法验证哔哩哔哩登录状态，请稍后重试。", {"state": "unknown"})
                    self.store.save_account(cached_account)
                self.store.publish_ui("logged_in", account=cached_account)
                name = cached_account.get("uname", "")
                return _result(
                    True,
                    f"已登录哔哩哔哩：{name}。可以把视频链接发给我，并说明导入全部P还是此P。",
                    {"state": "logged_in", "username": name},
                )
            return _result(False, "还没有登录哔哩哔哩。请先让我开始扫码登录。", {"state": "logged_out"})

        key = str(pending.get("key") or "")
        if not key:
            self.store.clear_pending()
            self.store.publish_ui("logged_out")
            return _result(False, "登录会话不存在，请重新开始扫码登录。", {"state": "logged_out"})
        polled = self.client.qr_poll(key)
        state = str(polled.get("state") or "waiting")
        if state == "success":
            cookies = polled.get("cookies") or {}
            self.store.save_cookies(cookies)
            self.store.clear_pending()
            account: dict[str, Any] = {"uname": ""}
            try:
                account = self.client.account(cookies)
            except BiliError:
                pass
            self.store.save_account(account)
            self.store.publish_ui("logged_in", account=account)
            name = account.get("uname") or "哔哩哔哩用户"
            return _result(
                True,
                f"登录成功：{name}。现在可以在操作台粘贴视频链接并选择全部P或此P导入，也可以直接告诉我链接和范围。",
                {"state": "logged_in", "username": str(account.get("uname") or "")},
            )
        if state == "scanned":
            self.store.publish_ui("scanned", qr_svg=self.store.load_qr_svg())
            return _result(
                True,
                "二维码已扫描。请在手机哔哩哔哩 App 上确认登录，然后再次查看登录状态。",
                {"state": "scanned"},
            )
        if state == "expired":
            self.store.clear_pending()
            self.store.publish_ui("expired")
            return _result(False, "登录二维码已过期，请重新让我生成二维码。", {"state": "expired"})
        self.store.publish_ui("waiting", qr_svg=self.store.load_qr_svg())
        return _result(
            True,
            "二维码尚未扫描。请打开桌面「B站字幕操作台」，或在本机浏览器打开 http://127.0.0.1:8768/ 扫码；"
            "确认后让我再次检查登录状态。",
            {"state": "waiting"},
        )

    def logout(self) -> dict[str, Any]:
        self.store.clear_auth()
        self.store.publish_ui("logged_out")
        return _result(True, "已退出哔哩哔哩登录，并清除插件保存的会话 Cookie。", {"state": "logged_out"})

    # -------------------------------------------------------------- video / pages
    def _source(self, source: str) -> dict[str, Any]:
        return resolve_source(self.client, source)

    @staticmethod
    def _selector(pages: str, parsed_page: Any) -> str:
        text = str(pages or "").strip()
        if text:
            return text
        return str(parsed_page) if parsed_page else ""

    def list_pages(self, source: str) -> dict[str, Any]:
        try:
            resolved = self._source(source)
            video = self.client.video(resolved["bvid"])
        except BiliError as exc:
            return _result(False, exc.message, {"error_code": exc.code})
        lines = [
            f"《{video['title']}》 · UP主：{video.get('owner') or '未知'} · 共 {len(video['pages'])} P",
            f"BV号：{video['bvid']}",
        ]
        for page in video["pages"]:
            lines.append(
                f"第 {page['page']} P｜{format_timestamp(float(page.get('duration') or 0))}｜{page['part']}"
            )
        lines.append("告诉我要下载哪些分P（如 1,3-5），或直接说下载全部分P。")
        return _result(
            True,
            "\n".join(lines),
            {
                "bvid": video["bvid"],
                "title": video["title"],
                "owner": str(video.get("owner") or ""),
                "total_pages": len(video["pages"]),
                "pages": [
                    {
                        "page": int(page["page"]),
                        "title": str(page.get("part") or ""),
                        "duration_seconds": float(page.get("duration") or 0),
                    }
                    for page in video["pages"]
                ],
            },
        )

    def download_subtitles(self, source: str, pages: str = "", force: bool = False) -> dict[str, Any]:
        try:
            resolved = self._source(source)
            video = self.client.video(resolved["bvid"])
            selected = parse_pages_selector(
                self._selector(pages, resolved.get("page")), len(video["pages"])
            )
        except BiliError as exc:
            return _result(False, exc.message, {"error_code": exc.code})

        bvid = video["bvid"]
        pages_by_number = {int(page["page"]): page for page in video["pages"]}
        aggregate = self.store.load_download(bvid) or {}
        saved_pages = aggregate.get("pages") if isinstance(aggregate.get("pages"), dict) else {}
        saved_pages = dict(saved_pages)
        raw_cache = self.store.load_cues(bvid) or {}
        cached_cue_pages: dict[int, dict[str, Any]] = {}
        for item in raw_cache.get("pages") or []:
            if not isinstance(item, dict):
                continue
            try:
                cached_number = int(item.get("page") or 0)
            except (TypeError, ValueError):
                continue
            if cached_number > 0 and isinstance(item.get("cues"), list) and item["cues"]:
                cached_cue_pages[cached_number] = item
        directory = self.store.download_dir(bvid)
        directory.mkdir(parents=True, exist_ok=True)
        cookies = self.store.load_cookies()
        deadline = self.monotonic() + self.budget_seconds
        newly: list[int] = []
        skipped: list[int] = []
        failed: list[dict[str, Any]] = []
        pending: list[int] = []

        for position, page_number in enumerate(selected):
            existing = saved_pages.get(str(page_number))
            existing_path = directory / str(existing.get("markdown_name", "")) if isinstance(existing, dict) else None
            if (
                not force
                and page_number in cached_cue_pages
                and existing_path is not None
                and existing_path.is_file()
                and existing_path.stat().st_size > 0
            ):
                skipped.append(page_number)
                continue
            if position > 0 and self.monotonic() >= deadline:
                pending = selected[position:]
                break
            page = pages_by_number[page_number]
            try:
                tracks = self.client.tracks(bvid, int(page["cid"]), cookies)
                available = tracks.get("tracks") or []
                track = select_track(available)
                if track is None:
                    if tracks.get("need_login_subtitle") and not cookies:
                        message = "B站提示该字幕需要登录，请先扫码登录。"
                    elif tracks.get("need_login_subtitle"):
                        message = "B站仍提示需要登录，登录状态可能需要刷新，请重新扫码登录后再试。"
                    else:
                        message = "这个分P没有可读取的字幕轨道（B站返回 0 条已有字幕）。"
                    failed.append({"page": page_number, "message": message})
                    continue
                cues = self.client.subtitle(track["subtitle_url"], cookies=cookies)
                if not cues:
                    failed.append({"page": page_number, "message": "字幕轨道为空，没有可用字幕文本。"})
                    continue
                markdown = render_markdown(
                    video=video,
                    page=page,
                    cues=cues,
                    track=track,
                    total_pages=len(video["pages"]),
                )
                filename = page_filename(page_number, str(page.get("part") or ""))
                target = directory / filename
                temporary = target.with_name(target.name + ".writing")
                temporary.write_text(markdown, encoding="utf-8", newline="\n")
                temporary.replace(target)
                saved_track = {
                    "id": str(track.get("id") or ""),
                    "lan": str(track.get("lan") or ""),
                    "lan_doc": str(track.get("lan_doc") or ""),
                    "kind": str(track.get("kind") or "unknown"),
                }
                saved_pages[str(page_number)] = {
                    "page": page_number,
                    "title": str(page.get("part") or ""),
                    "cid": int(page["cid"]),
                    "markdown_name": filename,
                    "cue_count": len(cues),
                    "track": saved_track,
                    "source_url": f"https://www.bilibili.com/video/{bvid}/?p={page_number}",
                    "downloaded_at": float(self.now()),
                }
                aggregate.update(
                    {
                        "schema_version": 1,
                        "bvid": bvid,
                        "title": video["title"],
                        "owner": str(video.get("owner") or ""),
                        "total_pages": len(video["pages"]),
                        "pages": saved_pages,
                    }
                )
                self.store.save_download(bvid, aggregate)
                cached_cue_pages[page_number] = {
                    "page": page_number,
                    "cid": int(page["cid"]),
                    "title": str(page.get("part") or ""),
                    "duration_seconds": float(page.get("duration") or 0),
                    "track": saved_track,
                    "cues": cues,
                }
                raw_duration = float(video.get("duration_seconds") or 0)
                if raw_duration <= 0:
                    raw_duration = sum(
                        float(item.get("duration") or 0)
                        for item in video["pages"]
                        if isinstance(item, dict)
                    )
                raw_cache.update(
                    {
                        "schema_version": 1,
                        "bvid": bvid,
                        "title": video["title"],
                        "owner": str(video.get("owner") or ""),
                        "cover_url": str(video.get("cover_url") or raw_cache.get("cover_url") or ""),
                        "duration_seconds": raw_duration,
                        "source_url": f"https://www.bilibili.com/video/{bvid}/",
                        "fetched_at": float(self.now()),
                        "total_pages": len(video["pages"]),
                        "pages": [
                            cached_cue_pages[number]
                            for number in sorted(cached_cue_pages)
                        ],
                    }
                )
                self.store.save_cues(bvid, raw_cache)
                newly.append(page_number)
            except BiliError as exc:
                if exc.code == "AUTH_REQUIRED":
                    return _result(
                        False,
                        "哔哩哔哩登录已过期，请先重新扫码登录，再下载字幕。",
                        {"error_code": exc.code, "bvid": bvid},
                    )
                failed.append({"page": page_number, "message": exc.message})

        summary = f"《{video['title']}》字幕处理结果：新保存 {len(newly)} 个分P"
        summary += f"，已有 {len(skipped)} 个分P被跳过" if skipped else ""
        summary += f"，失败 {len(failed)} 个分P" if failed else ""
        summary += "。"
        if newly:
            summary += "\n新保存：" + "、".join(f"第 {number} P" for number in newly)
        if failed:
            summary += "\n失败：" + "；".join(
                f"第 {item['page']} P：{item['message']}" for item in failed
            )
        if pending:
            summary += (
                "\n单次运行时间预算已用完，尚未处理："
                + "、".join(str(number) for number in pending)
                + "。请再次调用 download_subtitles 继续这些分P。"
            )
        if newly or skipped:
            summary += (
                "\n字幕 Markdown 和逐句原生时间轴已保存在插件数据目录。"
                "下一步可以执行 import_to_library 导入 DeepTutor 沉浸式阅读（默认原生定时媒体）。"
            )
        elif failed and not pending:
            summary += (
                "\n提示：本插件只读取B站视频已有的时间轴字幕；不会下载视频/音频，也不做语音识别。"
                "如果B站没有为这个分P提供字幕轨道，请先在B站端确认字幕/字幕设置，或使用有字幕的视频。"
            )
        return _result(
            bool(newly or skipped),
            summary,
            {
                "bvid": bvid,
                "newly_downloaded": newly,
                "already_saved": skipped,
                "failed": failed,
                "pending_pages": pending,
            },
        )

    def import_to_library(self, source: str, pages: str = "", mode: str = "native") -> dict[str, Any]:
        mode = str(mode or "native").strip().lower()
        if mode not in {"native", "text"}:
            return _result(False, "mode 只能是 native（原生定时媒体）或 text（纯文本稿）。", {"error_code": "INVALID_INPUT"})
        try:
            resolved = self._source(source)
            video = self.client.video(resolved["bvid"])
            selected = parse_pages_selector(
                self._selector(pages, resolved.get("page")), len(video["pages"])
            )
        except BiliError as exc:
            return _result(False, exc.message, {"error_code": exc.code})
        bvid = video["bvid"]
        aggregate = self.store.load_download(bvid) or {}
        saved_pages = aggregate.get("pages") if isinstance(aggregate.get("pages"), dict) else {}
        directory = self.store.download_dir(bvid)
        paths: list[str] = []
        imported_pages: list[int] = []
        not_downloaded: list[int] = []
        cues_path = self.store.cues_path(bvid)
        if mode == "native":
            raw_cache = self.store.load_cues(bvid) or {}
            raw_by_page: dict[int, dict[str, Any]] = {}
            for item in raw_cache.get("pages") or []:
                if not isinstance(item, dict):
                    continue
                try:
                    number = int(item.get("page") or 0)
                except (TypeError, ValueError):
                    continue
                if number > 0 and isinstance(item.get("cues"), list) and item["cues"]:
                    raw_by_page[number] = item
            for page_number in selected:
                if page_number in raw_by_page:
                    imported_pages.append(page_number)
                else:
                    not_downloaded.append(page_number)
            if not imported_pages:
                return _result(
                    False,
                    "还没有可导入的原生时间轴。请先执行 download_subtitles 下载这个视频的字幕"
                    "（v0.1.x 的旧缓存需要带 force=true 重新下载一次）；"
                    "如果只要兼容旧版的纯文本稿，可以用 mode=\"text\" 导入。",
                    {"bvid": bvid, "mode": mode, "missing_native_pages": not_downloaded},
                )
        else:
            for page_number in selected:
                entry = saved_pages.get(str(page_number))
                markdown_name = entry.get("markdown_name") if isinstance(entry, dict) else None
                path = directory / str(markdown_name) if markdown_name else None
                if path is not None and path.is_file():
                    paths.append(str(path))
                    imported_pages.append(page_number)
                else:
                    not_downloaded.append(page_number)
            if not paths:
                return _result(
                    False,
                    "还没有可导入的字幕。请先执行 download_subtitles 下载这个视频的字幕，再导入沉浸式阅读。",
                    {"bvid": bvid, "mode": mode},
                )
        try:
            if mode == "native":
                response = self.importer(
                    [],
                    bvid=bvid,
                    title=video["title"],
                    mode="native",
                    cues_path=str(cues_path),
                    pages=imported_pages,
                )
            else:
                response = self.importer(paths, bvid=bvid, title=video["title"], mode="text")
        except (HostImportError, OSError, RuntimeError) as exc:
            return _result(False, f"导入 DeepTutor 沉浸式阅读失败：{exc}", {"bvid": bvid, "mode": mode})
        workspace = response.get("workspace") or {}
        materials = response.get("materials") or []
        if mode == "native":
            content = (
                f"已将《{video['title']}》的 {len(imported_pages)} 个字幕分P导入 DeepTutor 的"
                "「沉浸式阅读」原生定时媒体模式。"
                f"\n工作区：《{workspace.get('title', '')}》（{workspace.get('workspace_id', '')}），"
                f"目前工作区共有 {workspace.get('material_count', len(materials))} 份材料。"
                "\n请打开「沉浸式阅读」进入这个课程工作区：材料使用自建内嵌播放器和下方时间轴，"
                "视频保持干净，实时字幕显示在播放器下方；点击带时间的字幕可定位到对应播放进度，"
                "也可以边播放边记带时间戳的笔记、向伴读追问当前片段。"
                "\n伴读读取的是字幕和当前播放时间，不看视频画面；幻灯片、板书和烧在画面里的硬字幕不会被识别。"
            )
        else:
            content = (
                f"已将《{video['title']}》的 {len(imported_pages)} 个字幕分P以纯文本稿导入 DeepTutor 的「沉浸式阅读」。"
                f"\n工作区：《{workspace.get('title', '')}》（{workspace.get('workspace_id', '')}），"
                f"目前工作区共有 {workspace.get('material_count', len(materials))} 份材料。"
                "\n这是兼容旧版的 Markdown 纯文本模式，不提供内嵌播放器或播放时间联动。"
                "如需原生定时媒体，请使用默认 mode=\"native\" 导入已下载的原生时间轴。"
            )
        if not_downloaded:
            label = "尚未取得原生时间轴" if mode == "native" else "尚未下载"
            content += f"\n本次未导入（{label}）：" + "、".join(f"第 {n} P" for n in not_downloaded)
        return _result(
            True,
            content,
            {
                "bvid": bvid,
                "mode": mode,
                "native_timed": mode == "native",
                "workspace_id": workspace.get("workspace_id", ""),
                "workspace_title": workspace.get("title", ""),
                "imported_pages": imported_pages,
                "not_downloaded": not_downloaded,
                "material_count": workspace.get("material_count", len(materials)),
            },
        )

    def import_source(
        self, source: str, scope: str = "all", force: bool = False
    ) -> dict[str, Any]:
        """Download any missing subtitles for a source and import the chosen pages."""

        scope = str(scope or "").strip().lower()
        if scope not in {"all", "current"}:
            return _result(
                False,
                "请选择导入全部P（scope=all）还是只导入此P（scope=current）。",
                {"error_code": "INVALID_INPUT"},
            )
        try:
            resolved = self._source(source)
            video = self.client.video(resolved["bvid"])
            total_pages = len(video["pages"])
            if total_pages < 1:
                return _result(False, "这个视频没有可用分P。", {"error_code": "NO_PAGES"})
            if scope == "current":
                selected = parse_pages_selector(
                    str(resolved.get("page") or "1"), total_pages
                )
            else:
                selected = list(range(1, total_pages + 1))
        except BiliError as exc:
            return _result(False, exc.message, {"error_code": exc.code})

        bvid = video["bvid"]
        remaining = [int(number) for number in selected]
        newly_downloaded: list[int] = []
        already_saved: list[int] = []
        failed: list[dict[str, Any]] = []
        pending: list[int] = list(remaining)
        attempts = 0
        last_download: dict[str, Any] | None = None
        while remaining and attempts < 30:
            attempts += 1
            page_text = ",".join(str(number) for number in remaining)
            downloaded = self.download_subtitles(
                source,
                pages=page_text,
                force=bool(force and attempts == 1),
            )
            last_download = downloaded
            metadata = downloaded.get("metadata") if isinstance(downloaded.get("metadata"), Mapping) else {}
            error_code = str(metadata.get("error_code") or "")
            if error_code:
                return _result(
                    False,
                    str(downloaded.get("content") or "下载字幕失败。"),
                    {
                        "error_code": error_code,
                        "bvid": bvid,
                        "scope": scope,
                        "requested_pages": selected,
                    },
                )
            new_pages = [int(number) for number in metadata.get("newly_downloaded") or []]
            saved_pages = [int(number) for number in metadata.get("already_saved") or []]
            failed_here = [
                dict(item) for item in metadata.get("failed") or [] if isinstance(item, Mapping)
            ]
            pending = [int(number) for number in metadata.get("pending_pages") or []]
            newly_downloaded.extend(new_pages)
            already_saved.extend(saved_pages)
            failed.extend(item for item in failed_here if item not in failed)
            progressed = bool(new_pages or saved_pages or failed_here)
            if pending == remaining and not progressed:
                break
            remaining = pending

        failed_numbers = {int(item.get("page") or 0) for item in failed}
        pending_numbers = [number for number in remaining if number not in failed_numbers]
        available = [
            number
            for number in selected
            if number not in failed_numbers and number not in pending_numbers
        ]
        if not available:
            fallback = str((last_download or {}).get("content") or "所选分P均未能取得可用字幕。")
            return _result(
                False,
                "没有可导入的字幕分P。\n" + fallback,
                {
                    "error_code": "NO_SUBTITLES",
                    "bvid": bvid,
                    "scope": scope,
                    "requested_pages": selected,
                    "failed_pages": failed,
                    "pending_pages": pending_numbers,
                },
            )

        imported = self.import_to_library(
            source,
            pages=",".join(str(number) for number in available),
            mode="native",
        )
        metadata = dict(imported.get("metadata") or {})
        metadata.update(
            {
                "scope": scope,
                "bvid": bvid,
                "requested_pages": selected,
                "downloaded_pages": sorted(set(newly_downloaded)),
                "cached_pages": sorted(set(already_saved)),
                "failed_pages": failed,
                "pending_pages": pending_numbers,
                "complete": not failed and not pending_numbers
                and len(metadata.get("imported_pages") or []) == len(selected),
            }
        )
        if not imported.get("success"):
            return _result(False, str(imported.get("content") or "导入失败。"), metadata)

        imported_pages = [int(number) for number in metadata.get("imported_pages") or []]
        if scope == "current":
            heading = f"已按「此P」导入《{video['title']}》第 {selected[0]} P。"
        else:
            heading = (
                f"已按「全部P」导入《{video['title']}》："
                f"{len(imported_pages)}/{total_pages} 个分P成功。"
            )
        lines = [heading, str(imported.get("content") or "")]
        if failed:
            lines.append(
                "未成功的分P："
                + "；".join(
                    f"第 {item.get('page', '?')} P：{item.get('message', '下载失败')}"
                    for item in failed
                )
            )
        if pending_numbers:
            lines.append(
                "仍待下载的分P："
                + "、".join(str(number) for number in pending_numbers)
                + "。请稍后再次导入继续。"
            )
        return _result(
            True,
            "\n".join(line for line in lines if line),
            metadata,
        )

    # ------------------------------------------------------------------- dispatch
    def open_console(self) -> dict[str, Any]:
        """Return a clickable entry to the loopback control console.

        Chat itself stays inside DeepTutor's UI. This action does not launch
        another process or open a browser: the user follows the returned
        Markdown link, just like any other link in an assistant reply.
        """

        return _result(
            True,
            "点击打开 [▶ B站字幕操作台](" + CONSOLE_URL + ")。"
            "如果浏览器提示无法连接，请先双击桌面「B站字幕操作台」或运行 DeepTutor 的启动脚本，"
            "再点这个链接。",
            {"console_url": CONSOLE_URL, "entry": "local_browser_link"},
        )

    def execute(self, arguments: Mapping[str, Any]) -> dict[str, Any]:
        action = str(arguments.get("action") or "").strip()
        try:
            if action == "login_start":
                return self.login_start()
            if action == "login_status":
                return self.login_status()
            if action == "logout":
                return self.logout()
            if action == "open_console":
                return self.open_console()
            if action in {"list_pages", "download_subtitles", "import_to_library", "import_source"}:
                source = str(arguments.get("source") or "").strip()
                if not source:
                    return _result(False, "请提供 BV 号或哔哩哔哩视频链接。", {"error_code": "INVALID_INPUT"})
                if action == "list_pages":
                    return self.list_pages(source)
                if action == "download_subtitles":
                    return self.download_subtitles(
                        source,
                        pages=str(arguments.get("pages") or ""),
                        force=bool(arguments.get("force", False)),
                    )
                if action == "import_source":
                    return self.import_source(
                        source,
                        scope=str(arguments.get("scope") or ""),
                        force=bool(arguments.get("force", False)),
                    )
                return self.import_to_library(
                    source,
                    pages=str(arguments.get("pages") or ""),
                    mode=str(arguments.get("mode") or "native"),
                )
            return _result(False, f"不支持的 action：{action or '（空）'}", {"error_code": "INVALID_ACTION"})
        except BiliError as exc:
            return _result(False, exc.message, {"error_code": exc.code})
        except Exception as exc:
            return _result(
                False,
                f"哔哩哔哩字幕助手内部错误（{type(exc).__name__}）：{exc}",
                {"error_code": "INTERNAL_ERROR"},
            )



    def http(self, http_request: Mapping[str, Any]) -> dict[str, Any]:
        account = self.store.load_account() or {}
        pending = self.store.load_pending()
        body = {
            "ok": True,
            "version": __version__,
            "logged_in": bool(self.store.load_cookies()),
            "username": str(account.get("uname") or ""),
            "pending_login": pending is not None,
        }
        return {"status": 200, "body": body, "headers": {"Cache-Control": "no-store"}}


def dispatch(request: Mapping[str, Any]) -> dict[str, Any]:
    operation = str(request.get("operation") or "")
    if operation == "describe_tool":
        return {"definition": TOOL_DEFINITION, "permissions": {}}
    plugin = SubtitlesPlugin()
    if operation == "execute_tool":
        arguments = request.get("arguments")
        if not isinstance(arguments, Mapping):
            return {"result": _result(False, "工具参数必须是对象。", {"error_code": "INVALID_ARGUMENTS"}), "permissions": {}}
        return {"result": plugin.execute(arguments), "permissions": {}}
    if operation == "handle_http":
        http_request = request.get("http")
        if not isinstance(http_request, Mapping):
            return {"error": "HTTP 请求格式不正确。"}
        return {"http": plugin.http(http_request), "permissions": {}}
    return {"error": f"Unsupported plugin operation: {operation}"}


def main() -> int:
    try:
        raw = sys.stdin.read()
        request = json.loads(raw)
        if not isinstance(request, dict):
            raise ValueError("请求必须是 JSON 对象。")
        response = dispatch(request)
    except Exception as exc:
        response = {"error": f"{type(exc).__name__}: {exc}"}
    sys.stdout.write(json.dumps(response, ensure_ascii=False))
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
