from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from deeptutor_bili_subtitles.library_import import host_python


def make_venv_python(root: Path) -> Path:
    executable = (
        root / ".venv" / "Scripts" / "python.exe"
        if os.name == "nt"
        else root / ".venv" / "bin" / "python"
    )
    executable.parent.mkdir(parents=True)
    executable.touch()
    return executable


class HostPythonTests(unittest.TestCase):
    def test_runtime_local_venv_is_preferred(self) -> None:
        with tempfile.TemporaryDirectory() as temporary, patch.dict(
            os.environ, {}, clear=False
        ):
            os.environ.pop("DEEPTUTOR_PYTHON", None)
            install = Path(temporary)
            runtime = install / "runtime"
            make_venv_python(install)
            expected = make_venv_python(runtime)
            self.assertEqual(host_python(runtime), expected)

    def test_parent_install_venv_supports_packaged_layout(self) -> None:
        with tempfile.TemporaryDirectory() as temporary, patch.dict(
            os.environ, {}, clear=False
        ):
            os.environ.pop("DEEPTUTOR_PYTHON", None)
            install = Path(temporary)
            runtime = install / "runtime"
            runtime.mkdir()
            expected = make_venv_python(install)
            self.assertEqual(host_python(runtime), expected)

    def test_explicit_python_override(self) -> None:
        with tempfile.TemporaryDirectory() as temporary, patch.dict(
            os.environ, {"DEEPTUTOR_PYTHON": temporary}, clear=False
        ):
            self.assertEqual(host_python(Path(temporary) / "runtime"), Path(temporary))

    def test_missing_venv_returns_runtime_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as temporary, patch.dict(
            os.environ, {}, clear=False
        ):
            os.environ.pop("DEEPTUTOR_PYTHON", None)
            install = Path(temporary)
            runtime = install / "runtime"
            runtime.mkdir()
            expected = (
                runtime / ".venv" / "Scripts" / "python.exe"
                if os.name == "nt"
                else runtime / ".venv" / "bin" / "python"
            )
            self.assertEqual(host_python(runtime), expected)


if __name__ == "__main__":
    unittest.main()
