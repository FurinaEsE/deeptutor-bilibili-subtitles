"""Static checks for the optional DeepTutor-launcher panel hook."""

from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class AutostartPackagingTests(unittest.TestCase):
    def test_assets_are_present_and_wired_to_current_version(self) -> None:
        tools = ROOT / "tools" / "autostart"
        self.assertTrue((tools / "bilibili-panel-control.ps1").is_file())
        self.assertFalse((tools / "Start-DeepTutor-Autostart.vbs.template").exists())
        self.assertTrue((ROOT / "tools" / "install_deeptutor_autostart.ps1").is_file())
        manifest = json.loads((ROOT / "deeptutor_bili_subtitles" / "deeptutor.plugin.json").read_text(encoding="utf-8"))
        init = (ROOT / "deeptutor_bili_subtitles" / "__init__.py").read_text(encoding="utf-8")
        self.assertIn(f'__version__ = "{manifest["version"]}"', init)
        self.assertEqual(manifest["version"], "0.7.10")

    def test_installer_hooks_deeptutor_only_and_preserves_backups(self) -> None:
        installer = (ROOT / "tools" / "install_deeptutor_autostart.ps1").read_text(encoding="utf-8")
        for marker in (
            "bilibili-panel-control.ps1",
            "-Action start",
            "-Action stop",
            "Backup-Launcher",
            ".bak-bili-",
            "Removed legacy sign-in shortcut",
            "no Windows sign-in shortcut was created",
        ):
            self.assertIn(marker, installer)
        # The installer may clean a legacy shortcut created by v0.7.9, but it
        # must never create one or reference the old startup VBS launcher.
        self.assertNotIn("Start-DeepTutor-Autostart.vbs.template", installer)
        self.assertNotIn("CreateShortcut($shortcutPath)", installer)
        self.assertNotIn("Autostart shortcut:", installer)
        control = (ROOT / "tools" / "autostart" / "bilibili-panel-control.ps1").read_text(encoding="utf-8")
        for marker in ("plugin info io.github.furinaese.bilibili-subtitles", "installation.python_path", "--no-browser", "logged_in"):
            self.assertIn(marker, control)
        self.assertNotIn("Invoke-Expression", control)
        self.assertNotIn("Invoke-Expression", installer)

    def test_readme_describes_deeptutor_launch_hook_not_sign_in(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("v0.7.10", readme)
        self.assertIn("install_deeptutor_autostart.ps1", readme)
        self.assertIn("不会创建 Windows 登录自启项", readme)
        self.assertNotIn("安装登录自启", readme)
        self.assertNotIn("创建唯一的 `DeepTutor.lnk`", readme)

    def test_panel_shortcuts_are_desktop_and_start_menu_only(self) -> None:
        source = (ROOT / "deeptutor_bili_subtitles" / "panel.py").read_text(encoding="utf-8")
        self.assertNotIn('startup = start_menu / "Startup"', source)
        self.assertNotIn('(startup / SHORTCUT_NAME', source)
        self.assertNotIn("Desktop, Start Menu, and silent Startup", source)


if __name__ == "__main__":
    unittest.main()
