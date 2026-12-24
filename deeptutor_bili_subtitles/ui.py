"""Static plugin page rendered without scripts or external resources.

DeepTutor serves executable frontend pages inside an opaque-origin iframe with
``connect-src 'none'``. This page therefore needs no JavaScript, fetch calls,
or remote fonts. The worker refreshes its HTML when the QR-login state changes.
"""

from __future__ import annotations

import base64
import html
from pathlib import Path
from typing import Any, Mapping

from . import PAGE_ID, PLUGIN_ID, __version__


PLACEHOLDER_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 360" role="img" aria-label="等待生成登录二维码">
  <rect width="360" height="360" rx="20" fill="#f6f8fc"/>
  <rect x="20" y="20" width="320" height="320" rx="15" fill="none" stroke="#cbd5e1" stroke-width="3" stroke-dasharray="12 10"/>
  <text x="180" y="173" text-anchor="middle" font-family="Microsoft YaHei, Segoe UI, sans-serif" font-size="20" fill="#475569">在 DeepTutor 中开始扫码登录后</text>
  <text x="180" y="204" text-anchor="middle" font-family="Microsoft YaHei, Segoe UI, sans-serif" font-size="20" fill="#475569">登录二维码会显示在这里</text>
</svg>
"""


def _account_name(account: Mapping[str, Any] | None) -> str:
    if not isinstance(account, Mapping):
        return ""
    return str(account.get("uname") or "").strip()


def render_page(
    state: str = "logged_out",
    *,
    qr_svg: str | None = None,
    account: Mapping[str, Any] | None = None,
) -> str:
    name = html.escape(_account_name(account)) if state == "logged_in" else ""
    if state == "logged_in":
        badge = f"已登录：{name}" if name else "已登录 Bilibili"
        badge_class = "ok"
        body = (
            f"<div class='status ok'><strong>{badge}</strong></div>"
            "<p>回到 DeepTutor 的对话窗口，对助手说：</p>"
            "<blockquote>用 Bilibili 字幕插件下载 <code>BV…</code> 的字幕并导入沉浸式阅读。</blockquote>"
            "<p>默认会导入「沉浸式阅读」的<strong>原生定时媒体</strong>工作区："
            "内嵌 B 站播放器、可跳转的逐句时间轴，以及能结合字幕和当前位置回答的伴读。</p>"
            "<p>导入成功后，可在工作区里边看边问，也可以把字幕加入课程知识库。</p>"
        )
    elif state in {"waiting", "scanned"} and qr_svg:
        badge = "请用哔哩哔哩手机 App 扫码" if state == "waiting" else "已扫码，请在手机上确认"
        badge_class = "wait"
        encoded = base64.b64encode(qr_svg.encode("utf-8")).decode("ascii")
        body = (
            f"<div class='status {badge_class}'><strong>{badge}</strong></div>"
            f"<img class='qr' alt='哔哩哔哩登录二维码' src='data:image/svg+xml;base64,{encoded}'>"
            "<p class='small'>二维码约 3 分钟内有效；只在哔哩哔哩官方登录页使用，不要截图转发。</p>"
            "<p>扫码后回到 DeepTutor 对话，让助手检查登录状态。</p>"
        )
    elif state == "expired":
        card = (
            "<div class='status warn'><strong>登录二维码已过期</strong></div>"
            "<p>请回到 DeepTutor 对话，让助手重新开始扫码登录；此页面会在新的二维码生成后自动更新。</p>"
        )
        body = card
    else:
        body = (
            "<div class='status'><strong>还没有登录哔哩哔哩</strong></div>"
            "<p>在 DeepTutor 对话里对助手说：</p>"
            "<blockquote>用 Bilibili 字幕插件扫码登录。</blockquote>"
            "<p>登录二维码生成后，这个页面会直接显示，无需复制 Cookie。</p>"
        )
    plugin_label = html.escape("哔哩哔哩字幕助手")
    version = html.escape(__version__)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{plugin_label} · DeepTutor</title>
  <style>
    :root {{ color-scheme: light; --ink:#14213d; --muted:#52627a; --line:#dbe4f0; --blue:#0b74d1; --pink:#fb7299; }}
    * {{ box-sizing: border-box; }}
    body {{ margin:0; min-height:100vh; font-family:"Segoe UI","Microsoft YaHei",system-ui,sans-serif; color:var(--ink);
      background:radial-gradient(circle at 8% 0%,#e0f2fe 0,transparent 42%),radial-gradient(circle at 95% 10%,#ffe4ec 0,transparent 36%),#f8fafc; }}
    main {{ max-width:680px; margin:0 auto; padding:42px 24px; }}
    header {{ display:flex; gap:16px; align-items:center; margin-bottom:22px; }}
    .logo {{ width:58px; height:58px; flex:0 0 58px; border-radius:18px; display:grid; place-items:center; font-weight:800;
      color:#fff; font-size:24px; background:linear-gradient(135deg,var(--blue),#37a5ff 58%,var(--pink)); box-shadow:0 9px 24px #0b74d133; }}
    h1 {{ font-size:25px; margin:0 0 4px; letter-spacing:.01em; }}
    .sub {{ margin:0; color:var(--muted); font-size:14px; }}
    .card {{ background:#ffffffed; border:1px solid #dbe4f0cc; border-radius:24px; padding:30px; box-shadow:0 18px 55px #274c7712; }}
    .status {{ display:inline-flex; align-items:center; gap:8px; border-radius:999px; padding:9px 15px; background:#eef4fb; color:#334e70; font-size:14px; margin-bottom:18px; }}
    .status::before {{ content:""; width:8px; height:8px; border-radius:50%; background:#6485a9; }}
    .status.ok {{ background:#e8f8ef; color:#0b6b3a; }}
    .status.ok::before {{ background:#16a35f; }}
    .status.wait {{ background:#fff3e2; color:#8d4c08; }}
    .status.wait::before {{ background:#ec8a18; }}
    .status.warn {{ background:#ffe9ee; color:#9a2547; }}
    .status.warn::before {{ background:#e44b76; }}
    .console-hint {{ margin:0 0 20px; padding:18px 20px; border:1px solid #b8dcf8; border-radius:18px; background:linear-gradient(135deg,#edf8ff,#eef3ff); }}
    .console-hint strong {{ display:block; margin-bottom:5px; font-size:17px; color:#0a4f95; }}
    .console-hint p {{ margin:5px 0; font-size:14px; }}
    .console-hint a {{ color:#075fb5; font-weight:700; text-underline-offset:3px; overflow-wrap:anywhere; }}
    .console-url {{ display:inline-block; margin-top:4px; padding:3px 7px; border-radius:6px; background:#ffffffb8; color:#16558c; font-family:"Cascadia Code",Consolas,monospace; font-size:13px; }}
    p {{ line-height:1.8; margin:13px 0; font-size:15px; }}
    blockquote {{ margin:15px 0; padding:13px 16px; background:#f1f7fd; border-left:4px solid var(--blue); border-radius:0 12px 12px 0; line-height:1.75; }}
    code {{ font-family:"Cascadia Code",Consolas,monospace; background:#e8f0f9; padding:2px 6px; border-radius:6px; font-size:.92em; }}
    blockquote code {{ background:#dbeafa; }}
    .qr {{ display:block; width:min(100%,300px); height:auto; margin:10px auto 14px; border-radius:16px; border:1px solid var(--line); background:white; image-rendering:pixelated; }}
    .small {{ color:var(--muted); font-size:13px; text-align:center; }}
    .steps {{ display:grid; grid-template-columns:repeat(3,1fr); gap:11px; margin:26px 0 4px; }}
    .step {{ border:1px solid var(--line); border-radius:15px; padding:15px; background:#fbfdff; }}
    .num {{ font-weight:800; color:var(--blue); font-size:12px; letter-spacing:.1em; }}
    .step strong {{ display:block; margin:6px 0 3px; font-size:14px; }}
    .step span {{ font-size:12px; line-height:1.65; color:var(--muted); }}
    footer {{ display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap; color:#63758d; font-size:12px; margin-top:20px; padding:0 4px; }}
    @media (max-width:560px) {{ main {{ padding:25px 14px; }} .card {{ padding:22px 18px; border-radius:20px; }} .steps {{ grid-template-columns:1fr; }} }}
  </style>
</head>
<body>
<main>
  <header>
    <div class="logo" aria-hidden="true">B</div>
    <div>
      <h1>{plugin_label}</h1>
      <p class="sub">把 B 站视频字幕，变成可以追问的学习材料。</p>
    </div>
  </header>
  <aside class="console-hint">
    <strong>可视化操作台已提供点击流程</strong>
    <p>扫码登录、查看分P、下载字幕、导入 DeepTutor 原生课程和 BiliSail 联动，都可以在桌面「B站字幕操作台」里直接点击完成。</p>
    <p>如果还没有打开：双击桌面快捷方式，或<a href="http://127.0.0.1:8768/" target="_blank" rel="noopener">在本机浏览器打开操作台</a>。</p>
    <span class="console-url">http://127.0.0.1:8768</span>
  </aside>
  <section class="card" aria-live="polite">
    {body}
    <div class="steps">
      <div class="step"><div class="num">01 / LOGIN</div><strong>扫码登录</strong><span>使用自己的哔哩哔哩账号，插件不索取密码。</span></div>
      <div class="step"><div class="num">02 / KEEP</div><strong>保存完整时间轴</strong><span>读取平台已有的字幕轨道，保留逐句时间和 Markdown 文稿。</span></div>
      <div class="step"><div class="num">03 / LEARN</div><strong>导入原生定时媒体</strong><span>在沉浸式阅读里打开内嵌播放器或可跳转时间轴，边看边问。</span></div>
    </div>
  </section>
  <footer><span>DeepTutor plugin · v{version}</span><span>只在官方哔哩哔哩域名请求，无遥测、无广告、无付费模型调用。</span></footer>
</main>
</body>
</html>
"""


def write_frontend(
    frontend_dir: Path | str,
    *,
    state: str = "logged_out",
    qr_svg: str | None = None,
    account: Mapping[str, Any] | None = None,
) -> None:
    root = Path(frontend_dir)
    root.mkdir(parents=True, exist_ok=True)
    page = render_page(state, qr_svg=qr_svg, account=account)
    for name, content in (("index.html", page), ("qr.svg", qr_svg or PLACEHOLDER_SVG)):
        target = root / name
        temporary = target.with_name(target.name + ".rendering")
        temporary.write_text(content, encoding="utf-8", newline="\n")
        temporary.replace(target)


def plugin_page_badge() -> str:
    """Small stable identifier used in README/static tests."""

    return f"{PLUGIN_ID}:{PAGE_ID}"
