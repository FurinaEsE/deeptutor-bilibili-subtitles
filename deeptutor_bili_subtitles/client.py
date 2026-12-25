"""Small, dependency-free Bilibili HTTP client used by the plugin worker.

Only the endpoints needed for QR sign-in, public video metadata, existing
subtitle tracks, and subtitle JSON are implemented. No passwords, SMS codes,
DRM keys, video streams, or cookie-export helpers are involved.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from http.cookies import SimpleCookie
import gzip
import json
import re
import socket
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
import zlib


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
BILIBILI_HOME = "https://www.bilibili.com/"
API_BASE = "https://api.bilibili.com"
PASSPORT_BASE = "https://passport.bilibili.com"
QR_GENERATE_URL = f"{PASSPORT_BASE}/x/passport-login/web/qrcode/generate"
QR_POLL_URL = f"{PASSPORT_BASE}/x/passport-login/web/qrcode/poll"
QR_LIFETIME_SECONDS = 180
ALLOWED_LOGIN_COOKIE_NAMES = (
    "DedeUserID",
    "DedeUserID__ckMd5",
    "bili_jct",
    "SESSDATA",
    "sid",
)
_BV_RE = re.compile(r"BV[0-9A-Za-z]{10}")
_SHORT_HOSTS = {"b23.tv", "bili2233.cn"}
_CHINESE_LANGUAGES = {"zh-cn", "zh-hans", "zh-hant", "zh-tw", "zh-hk", "zh", "ai-zh"}
_LANGUAGE_PREFERENCE = {
    name: index
    for index, name in enumerate(
        (
            "zh-CN",
            "zh-Hans",
            "zh",
            "ai-zh",
            "zh-Hant",
            "zh-TW",
            "zh-HK",
            "en-US",
            "en",
            "ja",
            "ko",
        )
    )
}


class BiliError(RuntimeError):
    """A failed Bilibili operation with a stable, user-presentable code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class BiliAuthError(BiliError):
    """The Bilibili session is missing, expired, or not permitted to read subs."""


def _error_for_payload(payload: Mapping[str, Any], context: str) -> BiliError:
    raw_code = payload.get("code", -1)
    try:
        code = int(raw_code)
    except (TypeError, ValueError):
        code = -1
    message = str(payload.get("message") or payload.get("msg") or "").strip()
    suffix = f"：{message}" if message else ""
    if code in (-101, -403):
        return BiliAuthError(
            "AUTH_REQUIRED",
            "哔哩哔哩登录状态无效或已过期，请用 login_start 重新扫码登录。" + suffix,
        )
    if code == -404:
        return BiliError("NOT_FOUND", f"{context}不存在、不可见或没有这个分P。{suffix}")
    if code == -400:
        return BiliError("BAD_REQUEST", f"哔哩哔哩拒绝了{context}请求，请检查 BV 号和分P。{suffix}")
    if code == -352:
        return BiliError("SIGNATURE_REQUIRED", f"哔哩哔哩要求额外风控签名，暂时无法读取{context}。{suffix}")
    if code in (-412, -509, -799):
        return BiliError("RATE_LIMITED", "哔哩哔哩触发了访问频率限制，请稍后再试。")
    return BiliError("API_ERROR", f"读取{context}失败（B站返回 code={code}）。{suffix}")


def _decode_json(raw: bytes, context: str) -> dict[str, Any]:
    try:
        payload = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BiliError("INVALID_RESPONSE", f"哔哩哔哩返回的{context}不是有效 JSON，接口可能已变更。") from exc
    if not isinstance(payload, dict):
        raise BiliError("INVALID_RESPONSE", f"哔哩哔哩返回的{context}格式不正确。")
    return payload


def _data(payload: Mapping[str, Any], context: str) -> Mapping[str, Any]:
    if int(payload.get("code", -1)) != 0:
        raise _error_for_payload(payload, context)
    data = payload.get("data")
    if not isinstance(data, Mapping):
        raise BiliError("INVALID_RESPONSE", f"哔哩哔哩没有返回有效的{context}数据。")
    return data


def _normalise_cookie_header(cookies: Mapping[str, str] | None) -> str:
    chunks: list[str] = []
    for name, value in (cookies or {}).items():
        text_name, text_value = str(name), str(value)
        if not text_name or any(char in text_name + text_value for char in "\r\n;\0"):
            continue
        chunks.append(f"{text_name}={text_value}")
    return "; ".join(chunks)


def _header_values(headers: Any, name: str) -> list[str]:
    if headers is None:
        return []
    get_all = getattr(headers, "get_all", None)
    if callable(get_all):
        return list(get_all(name) or [])
    value = headers.get(name) if hasattr(headers, "get") else None
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    return [str(value)] if value else []


def extract_login_cookies(headers: Any, login_url: str = "") -> dict[str, str]:
    """Return only the cookies useful for a Bilibili web session.

    Bilibili usually sets these with several ``Set-Cookie`` response headers.
    Some login edge cases also put the same values in the success URL query.
    The helper never logs header values and never reads browser cookie stores.
    """

    found: dict[str, str] = {}
    for raw in _header_values(headers, "Set-Cookie"):
        jar = SimpleCookie()
        try:
            jar.load(raw)
        except Exception:  # pragma: no cover - malformed upstream headers
            continue
        for name, morsel in jar.items():
            if name in ALLOWED_LOGIN_COOKIE_NAMES and morsel.value:
                found[name] = morsel.value
    if login_url:
        query = parse_qs(urlsplit(login_url).query)
        for name in ALLOWED_LOGIN_COOKIE_NAMES:
            if not found.get(name) and query.get(name):
                found[name] = query[name][0]
    return found


class BiliClient:
    """Blocking Bilibili client with injectable URL opener for unit tests."""

    def __init__(
        self,
        timeout: float = 18.0,
        *,
        opener: Any | None = None,
        sleep: Any | None = None,
    ) -> None:
        self.timeout = float(timeout)
        self._opener = opener or urlopen
        self._sleep = sleep or time.sleep

    def _get_json(
        self,
        url: str,
        *,
        cookies: Mapping[str, str] | None = None,
        context: str,
        timeout: float | None = None,
    ) -> tuple[dict[str, Any], Any, str]:
        headers = {
            "User-Agent": USER_AGENT,
            "Referer": BILIBILI_HOME,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
        }
        cookie_header = _normalise_cookie_header(cookies)
        if cookie_header:
            headers["Cookie"] = cookie_header
        request = Request(url, headers=headers, method="GET")
        try:
            with self._opener(request, timeout=timeout or self.timeout) as response:
                body = response.read()
                final_url = response.geturl() if hasattr(response, "geturl") else url
                return _decode_json(body, context), response.headers, final_url
        except HTTPError as exc:
            if exc.code in (412, 429):
                raise BiliError("RATE_LIMITED", "哔哩哔哩暂时限制了访问频率，请稍后再试。") from exc
            try:
                payload = _decode_json(exc.read(), context)
                raise _error_for_payload(payload, context) from exc
            except BiliError:
                raise
            except Exception:
                raise BiliError("HTTP_ERROR", f"请求{context}失败（HTTP {exc.code}）。") from exc
        except (URLError, TimeoutError, socket.timeout, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise BiliError("NETWORK_ERROR", f"无法连接哔哩哔哩读取{context}：{reason}") from exc

    # ------------------------------------------------------------------ login
    def qr_generate(self) -> dict[str, Any]:
        payload, _, _ = self._get_json(QR_GENERATE_URL, context="登录二维码")
        data = _data(payload, "登录二维码")
        qr_key = data.get("qrcode_key")
        qr_url = data.get("url")
        if not isinstance(qr_key, str) or not qr_key or not isinstance(qr_url, str) or not qr_url.startswith("https://"):
            raise BiliError("INVALID_RESPONSE", "哔哩哔哩返回的二维码数据不完整。")
        return {
            "key": qr_key,
            "url": qr_url,
            "expires_in": QR_LIFETIME_SECONDS,
            "expires_at": time.time() + QR_LIFETIME_SECONDS,
        }

    def qr_poll(self, qr_key: str) -> dict[str, Any]:
        url = f"{QR_POLL_URL}?{urlencode({'qrcode_key': qr_key})}"
        payload, headers, _ = self._get_json(url, context="扫码状态")
        data = _data(payload, "扫码状态")
        try:
            status_code = int(data.get("code", -1))
        except (TypeError, ValueError):
            status_code = -1
        raw_message = str(data.get("message") or "")
        if status_code == 0:
            cookies = extract_login_cookies(headers, str(data.get("url") or ""))
            if not cookies.get("SESSDATA"):
                raise BiliError(
                    "COOKIE_MISSING",
                    "扫码已通过，但哔哩哔哩没有返回会话 Cookie。请重试 login_start；不要使用第三方代登录。",
                )
            return {"state": "success", "cookies": cookies, "message": raw_message}
        states = {
            86101: ("waiting", "等待扫码"),
            86090: ("scanned", "已扫码，请在手机上确认登录"),
            86038: ("expired", "二维码已过期"),
            86039: ("expired", "二维码已过期"),
        }
        state, default_message = states.get(status_code, ("waiting", "等待扫码确认"))
        return {"state": state, "message": raw_message or default_message, "upstream_code": status_code}

    def account(self, cookies: Mapping[str, str]) -> dict[str, Any]:
        payload, _, _ = self._get_json(f"{API_BASE}/x/web-interface/nav", cookies=cookies, context="登录状态")
        raw_code = payload.get("code", -1)
        try:
            code = int(raw_code)
        except (TypeError, ValueError):
            code = -1
        if code in (-101, -403):
            raise BiliAuthError("AUTH_REQUIRED", "哔哩哔哩登录状态无效或已过期，请重新扫码登录。")
        data = _data(payload, "登录状态")
        if data.get("isLogin") is not True:
            raise BiliAuthError("AUTH_REQUIRED", "哔哩哔哩登录状态无效或已过期，请重新扫码登录。")
        return {
            "uname": str(data.get("uname") or "Bilibili 用户"),
            "mid": str(data.get("mid") or data.get("DedeUserID") or ""),
        }

    # ------------------------------------------------------------- public data
    def video(self, bvid: str) -> dict[str, Any]:
        url = f"{API_BASE}/x/web-interface/view?{urlencode({'bvid': bvid})}"
        payload, _, _ = self._get_json(url, context="视频信息")
        data = _data(payload, "视频信息")
        pages: list[dict[str, Any]] = []
        raw_pages = data.get("pages")
        if isinstance(raw_pages, list) and raw_pages:
            for index, raw in enumerate(raw_pages):
                if not isinstance(raw, Mapping):
                    continue
                try:
                    cid = int(raw.get("cid") or 0)
                    page = int(raw.get("page") or index + 1)
                    duration = int(float(raw.get("duration") or 0))
                except (TypeError, ValueError):
                    continue
                if cid <= 0 or page <= 0:
                    continue
                pages.append(
                    {
                        "page": page,
                        "cid": cid,
                        "part": str(raw.get("part") or data.get("title") or bvid).strip(),
                        "duration": duration,
                    }
                )
        elif data.get("cid"):
            try:
                pages.append(
                    {
                        "page": 1,
                        "cid": int(data["cid"]),
                        "part": str(data.get("title") or bvid),
                        "duration": int(float(data.get("duration") or 0)),
                    }
                )
            except (TypeError, ValueError):
                pages = []
        if not pages:
            raise BiliError("NO_PAGES", "这个视频没有可读取的分P信息，可能已下架或受地区限制。")
        pages.sort(key=lambda item: item["page"])
        owner = data.get("owner") if isinstance(data.get("owner"), Mapping) else {}
        cover_url = str(data.get("pic") or "").strip()
        if cover_url.startswith("http://"):
            cover_url = "https://" + cover_url.removeprefix("http://")
        elif cover_url.startswith("//"):
            cover_url = "https:" + cover_url
        try:
            duration_seconds = max(0.0, float(data.get("duration") or 0))
        except (TypeError, ValueError):
            duration_seconds = 0.0
        return {
            "bvid": str(data.get("bvid") or bvid),
            "title": str(data.get("title") or bvid).strip(),
            "owner": str(owner.get("name") or "").strip(),
            "pages": pages,
            "cover_url": cover_url,
            "duration_seconds": duration_seconds,
        }

    def tracks(self, bvid: str, cid: int, cookies: Mapping[str, str] | None) -> dict[str, Any]:
        query = urlencode({"bvid": bvid, "cid": str(cid)})
        last_error: BiliError | None = None
        candidates = (f"{API_BASE}/x/player/wbi/v2?{query}", f"{API_BASE}/x/player/v2?{query}")
        for index, url in enumerate(candidates):
            try:
                payload, _, _ = self._get_json(url, cookies=cookies, context="字幕轨道列表")
                if int(payload.get("code", -1)) != 0:
                    raise _error_for_payload(payload, "字幕轨道列表")
                break
            except BiliError as exc:
                last_error = exc
                if index == 0 and exc.code in {
                    "API_ERROR",
                    "SIGNATURE_REQUIRED",
                    "NOT_FOUND",
                    "BAD_REQUEST",
                }:
                    continue
                raise
        else:
            raise last_error or BiliError("API_ERROR", "无法读取字幕轨道列表。")
        data = payload.get("data")
        if not isinstance(data, Mapping):
            raise BiliError("INVALID_RESPONSE", "播放器接口没有返回字幕数据。")
        subtitle = data.get("subtitle") if isinstance(data.get("subtitle"), Mapping) else {}
        raw_tracks = subtitle.get("subtitles") if isinstance(subtitle.get("subtitles"), list) else []
        result: list[dict[str, Any]] = []
        for item in raw_tracks:
            if not isinstance(item, Mapping):
                continue
            language = str(item.get("lan") or "").strip()
            raw_url = str(item.get("subtitle_url") or "").strip()
            if not language or not raw_url:
                continue
            try:
                subtitle_url = _safe_subtitle_url(raw_url)
            except BiliError:
                continue
            result.append(
                {
                    "id": str(item.get("id") or language),
                    "lan": language,
                    "lan_doc": str(item.get("lan_doc") or language).strip(),
                    "subtitle_url": subtitle_url,
                    "kind": _classify_track(item, subtitle_url),
                }
            )
        return {"tracks": result, "need_login_subtitle": data.get("need_login_subtitle") is True}

    def subtitle(self, subtitle_url: str, *, cookies: Mapping[str, str] | None = None) -> list[dict[str, Any]]:
        url = _safe_subtitle_url(subtitle_url)
        payload, _, _ = self._get_json(url, cookies=cookies, context="字幕内容")
        body = payload.get("body")
        if not isinstance(body, list):
            raise BiliError("INVALID_RESPONSE", "字幕文件格式无效（缺少 body 数组）。")
        cues: list[dict[str, Any]] = []
        for item in body:
            if not isinstance(item, Mapping):
                continue
            content = item.get("content")
            try:
                start = float(item.get("from"))
                end = float(item.get("to"))
            except (TypeError, ValueError):
                continue
            if not isinstance(content, str) or not content.strip():
                continue
            if start < 0 or end < start:
                continue
            # Keep subtitle text as plain text. A hard line break would otherwise
            # split one timed line in the Markdown reading material.
            clean = re.sub(r"\s+", " ", content).strip()
            if clean:
                cues.append({"from": start, "to": end, "content": clean})
        cues.sort(key=lambda cue: (cue["from"], cue["to"]))
        return cues

    # ------------------------------------------------- embedded playback
    def playurl(self, bvid: str, cid: int, *, cookies: Mapping[str, str] | None = None) -> dict[str, Any]:
        """Return Bilibili's own progressive video stream for a cached page.

        The caller must keep the signed CDN URLs out of logs and persistent
        output.  They are short-lived playback capabilities, not stable links.
        """

        if not isinstance(bvid, str) or not _BV_RE.fullmatch(bvid):
            raise BiliError("INVALID_INPUT", "视频BV号格式不正确。")
        try:
            numeric_cid = int(cid)
        except (TypeError, ValueError) as exc:
            raise BiliError("INVALID_INPUT", "分P的 cid 格式不正确。") from exc
        if numeric_cid <= 0:
            raise BiliError("INVALID_INPUT", "分P的 cid 必须大于零。")
        query = urlencode(
            {
                "bvid": bvid,
                "cid": str(numeric_cid),
                "qn": "64",
                "fnval": "1",
                "fnver": "0",
                "fourk": "1",
                "otype": "json",
                "platform": "html5",
                "high_quality": "1",
            }
        )
        payload, _, _ = self._get_json(
            f"{API_BASE}/x/player/playurl?{query}",
            cookies=cookies,
            context="视频播放地址",
            timeout=max(self.timeout, 30.0),
        )
        data = _data(payload, "视频播放地址")
        raw_durl = data.get("durl")
        if not isinstance(raw_durl, list):
            raise BiliError("NO_STREAM", "哔哩哔哩没有返回可播放的视频流。")
        segments: list[dict[str, Any]] = []
        for raw in raw_durl:
            if not isinstance(raw, Mapping):
                continue
            raw_url = str(raw.get("url") or "").strip()
            if not raw_url:
                continue
            try:
                url = _safe_media_url(raw_url)
            except BiliError:
                continue
            backups: list[str] = []
            raw_backups = raw.get("backup_url")
            if isinstance(raw_backups, list):
                for candidate in raw_backups:
                    try:
                        backups.append(_safe_media_url(str(candidate or "")))
                    except BiliError:
                        continue
            try:
                size = max(0, int(raw.get("size") or 0))
                length = max(0, int(raw.get("length") or 0))
                order = max(1, int(raw.get("order") or len(segments) + 1))
            except (TypeError, ValueError):
                size, length, order = 0, 0, len(segments) + 1
            segments.append(
                {
                    "url": url,
                    "backup_urls": backups,
                    "size": size,
                    "length_ms": length,
                    "order": order,
                }
            )
        segments.sort(key=lambda item: item["order"])
        if not segments:
            raise BiliError("NO_STREAM", "哔哩哔哩没有返回受信任域名的视频流。")
        try:
            quality = int(data.get("quality") or data.get("qn") or 0)
            timelength = max(0, int(data.get("timelength") or 0))
        except (TypeError, ValueError):
            quality, timelength = 0, 0
        quality_label = ""
        raw_qualities = data.get("accept_quality")
        raw_descriptions = data.get("accept_description")
        if isinstance(raw_qualities, list) and isinstance(raw_descriptions, list):
            for item_quality, item_description in zip(raw_qualities, raw_descriptions):
                try:
                    if int(item_quality) == quality:
                        quality_label = str(item_description or "").strip()
                        break
                except (TypeError, ValueError):
                    continue
        return {
            "quality": quality,
            "quality_label": quality_label,
            "format": str(data.get("format") or "").strip(),
            "timelength_ms": timelength,
            "segments": segments,
        }

    def danmaku(self, cid: int, *, cookies: Mapping[str, str] | None = None) -> list[dict[str, Any]]:
        """Fetch the public XML danmaku list for a video part."""

        try:
            numeric_cid = int(cid)
        except (TypeError, ValueError) as exc:
            raise BiliError("INVALID_INPUT", "弹幕对应的 cid 格式不正确。") from exc
        if numeric_cid <= 0:
            raise BiliError("INVALID_INPUT", "弹幕对应的 cid 必须大于零。")
        url = f"{API_BASE}/x/v1/dm/list.so?{urlencode({'oid': str(numeric_cid)})}"
        headers = {
            "User-Agent": USER_AGENT,
            "Referer": BILIBILI_HOME,
            "Accept": "application/xml, text/xml, */*",
        }
        cookie_header = _normalise_cookie_header(cookies)
        if cookie_header:
            headers["Cookie"] = cookie_header
        request = Request(url, headers=headers, method="GET")
        try:
            with self._opener(request, timeout=self.timeout) as response:
                raw = response.read()
                response_headers = getattr(response, "headers", None)
                encoding = ""
                if response_headers is not None and hasattr(response_headers, "get"):
                    encoding = str(response_headers.get("Content-Encoding") or "").lower()
        except HTTPError as exc:
            if exc.code in (412, 429):
                raise BiliError("RATE_LIMITED", "哔哩哔哩暂时限制了弹幕访问，请稍后再试。") from exc
            raise BiliError("HTTP_ERROR", f"读取视频弹幕失败（HTTP {exc.code}）。") from exc
        except (URLError, TimeoutError, socket.timeout, OSError) as exc:
            raise BiliError("NETWORK_ERROR", f"无法读取视频弹幕：{getattr(exc, 'reason', exc)}") from exc
        return parse_danmaku_xml(_decode_xml_bytes(raw, encoding))

    def resolve_short_link(self, short_url: str) -> str:
        parsed = urlsplit(short_url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or not any(host == item or host.endswith("." + item) for item in _SHORT_HOSTS):
            raise BiliError("INVALID_INPUT", "只支持 b23.tv / bili2233.cn 的哔哩哔哩短链。")
        request = Request(short_url, headers={"User-Agent": USER_AGENT, "Referer": BILIBILI_HOME}, method="GET")
        try:
            with self._opener(request, timeout=self.timeout) as response:
                return str(response.geturl())
        except (URLError, TimeoutError, socket.timeout, OSError) as exc:
            raise BiliError("NETWORK_ERROR", f"无法展开哔哩哔哩短链：{getattr(exc, 'reason', exc)}") from exc


def _classify_track(item: Mapping[str, Any], subtitle_url: str) -> str:
    language = str(item.get("lan") or "").lower()
    lowered = subtitle_url.lower()
    if language.startswith("ai-") or "ai_subtitle" in lowered or "/ai/" in lowered:
        return "ai"
    if isinstance(item.get("ai_status"), (int, float)) and item["ai_status"] > 0:
        return "ai"
    if item.get("ai_type") == 1:
        return "ai"
    if isinstance(item.get("author_mid"), (int, float)) and item["author_mid"] > 0:
        return "human"
    return "unknown"


def _safe_subtitle_url(raw: str) -> str:
    value = raw.strip()
    if value.startswith("//"):
        value = "https:" + value
    elif value.startswith("http://"):
        value = "https://" + value[len("http://") :]
    parsed = urlsplit(value)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not (
        host == "hdslb.com" or host.endswith(".hdslb.com") or host == "bilibili.com" or host.endswith(".bilibili.com")
    ):
        raise BiliError("INVALID_RESPONSE", "字幕地址不是哔哩哔哩的 HTTPS 媒体域名，已拒绝下载。")
    return value


def _safe_media_url(raw: str) -> str:
    value = str(raw or "").strip()
    if value.startswith("//"):
        value = "https:" + value
    elif value.startswith("http://"):
        value = "https://" + value[len("http://") :]
    parsed = urlsplit(value)
    host = (parsed.hostname or "").lower()
    suffixes = (
        "bilivideo.com",
        "bilivideo.cn",
        "hdslb.com",
        "akamaized.net",
        "bilibili.com",
        "biliapi.net",
        "biliapi.com",
    )
    if parsed.scheme != "https" or not host or not any(host == item or host.endswith("." + item) for item in suffixes):
        raise BiliError("INVALID_RESPONSE", "视频流地址不是哔哩哔哩的 HTTPS 媒体域名，已拒绝播放。")
    return value


def _decode_xml_bytes(raw: bytes, encoding: str = "") -> bytes:
    stripped = raw.lstrip()
    if stripped.startswith(b"<"):
        return raw
    try:
        if raw.startswith(b"\x1f\x8b") or "gzip" in encoding:
            return gzip.decompress(raw)
        if "deflate" in encoding:
            try:
                return zlib.decompress(raw, -zlib.MAX_WBITS)
            except zlib.error:
                return zlib.decompress(raw)
    except (OSError, EOFError, zlib.error) as exc:
        raise BiliError("INVALID_RESPONSE", "读取到的弹幕内容无法解压。") from exc
    return raw


def parse_danmaku_xml(raw: bytes | str) -> list[dict[str, Any]]:
    """Parse the public Bilibili danmaku XML into compact, inert JSON rows."""

    if isinstance(raw, str):
        payload = raw.encode("utf-8")
    else:
        payload = raw
    try:
        root = ET.fromstring(payload)
    except (ET.ParseError, ValueError) as exc:
        raise BiliError("INVALID_RESPONSE", "弹幕数据格式无效，无法解析。") from exc
    rows: list[dict[str, Any]] = []
    for node in root.iter():
        if not isinstance(node.tag, str) or node.tag.rsplit("}", 1)[-1] != "d":
            continue
        values = str(node.attrib.get("p") or "").split(",")
        if len(values) < 4:
            continue
        try:
            moment = float(values[0])
            mode = int(float(values[1]))
            color_value = int(float(values[3])) & 0xFFFFFF
        except (TypeError, ValueError, OverflowError):
            continue
        if moment != moment or moment < 0 or moment > 10**7 or mode not in {1, 2, 3, 4, 5, 6, 7, 8, 9}:
            continue
        text = re.sub(r"\s+", " ", "".join(node.itertext())).strip()
        if not text:
            continue
        row: dict[str, Any] = {
            "time": round(moment, 3),
            "mode": mode,
            "color": f"#{color_value:06x}",
            "text": text,
        }
        # 公开 XML 的 p 属性第 9 项是权重（0–10）。旧格式没有这一项，按
        # BiliSail 的规则缺省视作 0；只有原始值存在时才写入，保持兼容。
        if len(values) > 8:
            try:
                weight = int(float(values[8]))
            except (TypeError, ValueError, OverflowError):
                weight = 0
            row["weight"] = max(0, min(10, weight))
        rows.append(row)
    rows.sort(key=lambda item: item["time"])
    return rows[:30000]


def _language_rank(language: str) -> int:
    return _LANGUAGE_PREFERENCE.get(language, len(_LANGUAGE_PREFERENCE))


def select_track(tracks: Sequence[Mapping[str, Any]]) -> dict[str, Any] | None:
    if not tracks:
        return None

    def key(track: Mapping[str, Any]) -> tuple[int, int, int, str]:
        language = str(track.get("lan") or "").strip().lower()
        if language in _CHINESE_LANGUAGES:
            tier = 0
        elif language == "en" or language.startswith("en-") or language.startswith("ai-en"):
            tier = 1
        else:
            tier = 2
        kind_rank = {"human": 0, "ai": 1, "unknown": 2}.get(str(track.get("kind") or "unknown"), 2)
        return tier, kind_rank, _language_rank(language), str(track.get("id") or "")

    return dict(sorted(tracks, key=key)[0])


def track_kind_label(kind: str) -> str:
    return {"human": "人工字幕", "ai": "AI 字幕", "unknown": "字幕"}.get(kind, "字幕")


def parse_bili_source(source: str) -> dict[str, Any]:
    if not isinstance(source, str) or not source.strip():
        raise BiliError("INVALID_INPUT", "请提供 BV 号、哔哩哔哩视频链接或 b23.tv 短链。")
    text = source.strip()
    if _BV_RE.fullmatch(text):
        return {"bvid": text, "page": None, "short_url": None}
    if not re.match(r"^[a-z][a-z0-9+.-]*://", text, flags=re.IGNORECASE):
        text = "https://" + text
    parsed = urlsplit(text)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise BiliError("INVALID_INPUT", "视频链接必须是 http 或 https 地址。")
    host = (parsed.hostname or "").lower()
    if host in _SHORT_HOSTS:
        return {"bvid": None, "page": None, "short_url": text}
    if host != "bilibili.com" and not host.endswith(".bilibili.com"):
        raise BiliError("INVALID_INPUT", "只接受 bilibili.com 的视频链接或 b23.tv 短链。")
    match = re.search(r"/video/(BV[0-9A-Za-z]{10})(?:/|$)", parsed.path)
    if not match:
        raise BiliError("INVALID_INPUT", "链接里没有找到有效的 BV 号。")
    page_values = parse_qs(parsed.query).get("p")
    page: int | None = None
    if page_values:
        raw_page = str(page_values[0]).strip()
        if not raw_page.isdigit() or int(raw_page) < 1:
            raise BiliError("INVALID_INPUT", "视频链接里的 p 必须是大于等于 1 的整数。")
        page = int(raw_page)
    return {"bvid": match.group(1), "page": page, "short_url": None}


def resolve_source(client: BiliClient, source: str) -> dict[str, Any]:
    parsed = parse_bili_source(source)
    if parsed.get("short_url"):
        resolved = client.resolve_short_link(str(parsed["short_url"]))
        parsed = parse_bili_source(resolved)
        if parsed.get("short_url"):
            raise BiliError("INVALID_INPUT", "短链跳转后仍然不是有效的 B 站视频链接。")
    return parsed


def parse_pages_selector(selector: str | None, total: int) -> list[int]:
    """Parse ``1,3-5`` into a unique, sorted list of valid page numbers."""

    if selector is None or not str(selector).strip():
        return list(range(1, total + 1))
    result: set[int] = set()
    text = str(selector).replace("，", ",").strip()
    for token in re.split(r"[,\s]+", text):
        if not token:
            continue
        match = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+))?", token)
        if not match:
            raise BiliError("INVALID_INPUT", f"分P选择「{token}」格式不对，请使用 1 或 1-3,5 这样的写法。")
        start = int(match.group(1))
        end = int(match.group(2) or start)
        if start < 1 or end < start or end > total:
            raise BiliError("INVALID_INPUT", f"分P范围 {token} 超出范围；这个视频共有 {total} P。")
        result.update(range(start, end + 1))
    if not result:
        raise BiliError("INVALID_INPUT", "没有选择任何分P。")
    return sorted(result)
