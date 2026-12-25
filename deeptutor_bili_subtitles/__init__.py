"""Bilibili timestamped-subtitle tools for DeepTutor.

The package is deliberately independent of DeepTutor at import time: the
managed plugin worker runs in its own virtual environment, and only the small
library-import bridge talks to DeepTutor's own Python environment.
"""

from __future__ import annotations

__version__ = "0.7.5"

PLUGIN_ID = "io.github.furinaese.bilibili-subtitles"
TOOL_ID = "bilibili_subtitles"
PAGE_ID = "bilibili-subtitles"
PAGE_URL = f"/api/plugins/{PLUGIN_ID}/pages/{PAGE_ID}/"
QR_ASSET_URL = f"{PAGE_URL}assets/frontend/qr.svg"
CONSOLE_URL = "http://127.0.0.1:8768/"
