from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from deeptutor_bili_subtitles.library_import import host_python, run_host_import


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


class HostImportRequestTests(unittest.TestCase):
    def test_native_request_carries_timed_cue_path_and_pages(self) -> None:
        with tempfile.TemporaryDirectory() as temporary, patch.dict(
            os.environ, {}, clear=False
        ):
            install = Path(temporary)
            runtime = install / "runtime"
            executable = make_venv_python(install)
            completed = subprocess.CompletedProcess(
                args=[], returncode=0, stdout='{"ok": true}', stderr=""
            )
            with patch(
                "deeptutor_bili_subtitles.library_import.subprocess.run",
                autospec=True,
                return_value=completed,
            ) as run:
                result = run_host_import(
                    [],
                    bvid="BV1mN411r7VM",
                    title="高等数学",
                    mode="native",
                    cues_path=runtime / "cues.json",
                    pages=[1, 2],
                    runtime_root=runtime,
                    python=executable,
                )
            self.assertTrue(result["ok"])
            request = json.loads(run.call_args.kwargs["input"])
            self.assertEqual(
                request,
                {
                    "paths": [],
                    "bvid": "BV1mN411r7VM",
                    "title": "高等数学",
                    "mode": "native",
                    "cues_path": str(runtime / "cues.json"),
                    "pages": [1, 2],
                },
            )
            self.assertEqual(run.call_args.kwargs["env"]["DEEPTUTOR_HOME"], str(runtime))
            self.assertTrue(run.call_args.kwargs["capture_output"])

    def test_text_request_stays_compatible_with_old_callers(self) -> None:
        with tempfile.TemporaryDirectory() as temporary, patch.dict(
            os.environ, {}, clear=False
        ):
            install = Path(temporary)
            runtime = install / "runtime"
            executable = make_venv_python(install)
            completed = subprocess.CompletedProcess(
                args=[], returncode=0, stdout='{"ok": true}', stderr=""
            )
            with patch(
                "deeptutor_bili_subtitles.library_import.subprocess.run",
                autospec=True,
                return_value=completed,
            ) as run:
                run_host_import(
                    ["C:/notes/page.md"],
                    bvid="BV1mN411r7VM",
                    title="高等数学",
                    runtime_root=runtime,
                    python=executable,
                )
            request = json.loads(run.call_args.kwargs["input"])
            self.assertEqual(request["mode"], "text")
            self.assertEqual(request["paths"], ["C:/notes/page.md"])
            self.assertNotIn("cues_path", request)
            self.assertNotIn("pages", request)

    def test_host_error_is_wrapped_with_detail(self) -> None:
        from deeptutor_bili_subtitles.library_import import HostImportError

        with tempfile.TemporaryDirectory() as temporary, patch.dict(
            os.environ, {}, clear=False
        ):
            install = Path(temporary)
            runtime = install / "runtime"
            executable = make_venv_python(install)
            completed = subprocess.CompletedProcess(
                args=[],
                returncode=0,
                stdout='{"ok": false, "error": "ValueError: bad cue cache"}',
                stderr="",
            )
            with patch(
                "deeptutor_bili_subtitles.library_import.subprocess.run",
                autospec=True,
                return_value=completed,
            ):
                with self.assertRaisesRegex(HostImportError, "bad cue cache"):
                    run_host_import(
                        [],
                        bvid="BV1mN411r7VM",
                        title="高等数学",
                        mode="native",
                        runtime_root=runtime,
                        python=executable,
                    )


if __name__ == "__main__":
    unittest.main()
