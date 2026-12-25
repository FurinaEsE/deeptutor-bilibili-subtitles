from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from deeptutor_bili_subtitles import store


class RuntimeRootTests(unittest.TestCase):
    def _layout(self, root: Path) -> Path:
        for relative in (
            "data/user/plugins",
            "runtime/data/user/plugins",
            "data/user/plugins/io.github.furinaese.bilibili-subtitles/versions/0.7.0/venv",
        ):
            (root / relative).mkdir(parents=True, exist_ok=True)
        return root / "data/user/plugins/io.github.furinaese.bilibili-subtitles/versions/0.7.0/venv"

    def test_shortcut_launch_prefers_sibling_runtime_profile(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "DeepTutor"
            prefix = self._layout(root)
            expected = root / "runtime"
            with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(sys, "prefix", str(prefix)):
                self.assertEqual(store.find_runtime_root(), expected.resolve())
                self.assertEqual(store.default_data_dir(), expected.resolve() / "data/user/plugins/io.github.furinaese.bilibili-subtitles/data")

    def test_explicit_home_still_wins(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "DeepTutor"
            prefix = self._layout(root)
            explicit = Path(directory) / "chosen-home"
            (explicit / "data/user/plugins").mkdir(parents=True)
            with mock.patch.dict(os.environ, {"DEEPTUTOR_HOME": str(explicit)}, clear=True), mock.patch.object(sys, "prefix", str(prefix)):
                self.assertEqual(store.find_runtime_root(), explicit.resolve())


if __name__ == "__main__":
    unittest.main()
