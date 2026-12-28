"""Static checks for the optional Windows login-autostart integration."""

from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class AutostartPackagingTests(unittest.TestCase):
    def test_assets_are_present_and_wired_to_current_version(self) -> None:
        tools = ROOT / "tools" / "autostart"
        self.assertTrue((tools / "bilibili-panel-control.ps1").is_file())
        self.assertTrue((tools / "Start-DeepTutor-Autostart.vbs.template").is_file())
        self.assertTrue((ROOT / "tools" / "install_deeptutor_autostart.ps1").is_file())
        manifest = json.loads((ROOT / "deeptutor_bili_subtitles" / "deeptutor.plugin.json").read_text(encoding="utf-8"))
        init = (ROOT / "deeptutor_bili_subtitles" / "__init__.py").read_text(encoding="utf-8")
        self.assertIn(f'__version__ = "{manifest["version"]}"', init)
        self.assertEqual(manifest["version"], "0.7.9")

    def test_template_renders_only_the_configured_start_command(self) -> None:
        template = (ROOT / "tools" / "autostart" / "Start-DeepTutor-Autostart.vbs.template").read_text(encoding="utf-8")
        self.assertEqual(template.count("@@START_CMD@@"), 1)
        self.assertIn("shell.Run command, 0, False", template)
        installed = Path(r"D:\Program Files\DeepTutor\scripts\Start-DeepTutor-Autostart.vbs")
        if installed.is_file():
            self.assertIn('Start-DeepTutor.cmd', installed.read_text(encoding="ascii"))
            self.assertNotIn("@@START_CMD@@", installed.read_text(encoding="ascii"))

    def test_installer_is_idempotent_and_preserves_backups(self) -> None:
        installer = (ROOT / "tools" / "install_deeptutor_autostart.ps1").read_text(encoding="utf-8")
        for marker in (
            "bilibili-panel-control.ps1",
            "-Action start",
            "-Action stop",
            "Backup-Launcher",
            ".bak-bili-",
            "Start Menu\\Programs\\Startup",
            "DeepTutor.lnk",
        ):
            self.assertIn(marker, installer)
        control = (ROOT / "tools" / "autostart" / "bilibili-panel-control.ps1").read_text(encoding="utf-8")
        for marker in ("plugin info io.github.furinaese.bilibili-subtitles", "installation.python_path", "--no-browser", "logged_in"):
            self.assertIn(marker, control)
        self.assertNotIn("Invoke-Expression", control)
        self.assertNotIn("Invoke-Expression", installer)

    def test_readme_mentions_autostart_and_current_release(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("v0.7.9", readme)
        self.assertIn("install_deeptutor_autostart.ps1", readme)
        self.assertIn("DeepTutor.lnk", readme)


if __name__ == "__main__":
    unittest.main()
