"""Bilibili timestamped-subtitle tools for DeepTutor.

The package is deliberately independent of DeepTutor at import time: the
managed plugin worker runs in its own virtual environment, and only the small
library-import bridge talks to DeepTutor's own Python environment.
"""

from __future__ import annotations

__version__ = "0.7.10"

PLUGIN_ID = "io.github.furinaese.bilibili-subtitles"
TOOL_ID = "bilibili_subtitles"
PAGE_ID = "bilibili-subtitles"
PAGE_URL = f"/api/plugins/{PLUGIN_ID}/pages/{PAGE_ID}/"
