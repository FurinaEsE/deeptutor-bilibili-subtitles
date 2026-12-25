"""Run the pure JavaScript danmaku-policy checks in the shared Node runtime."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


class DanmakuPolicyTests(unittest.TestCase):
    def test_policy_defaults_filtering_and_clamping(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is not available")
        result = subprocess.run(
            [node, str(ROOT / "tests" / "danmaku_policy_test.js")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + "\n" + result.stderr)
        self.assertIn("danmaku policy tests passed", result.stdout)


if __name__ == "__main__":
    unittest.main()
