from __future__ import annotations

from pathlib import Path
import os
import sqlite3
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from deeptutor_bili_subtitles.bilisail import (
    BiliSailError,
    BiliSailProgress,
    bilisail_executable_candidates,
    cue_at,
    describe_snapshot,
    find_bilisail_database,
    find_bilisail_executable,
    launch_bilisail,
    read_bilisail_progress,
    snapshot_from_progress,
)
from deeptutor_bili_subtitles.store import PluginStore
from deeptutor_bili_subtitles.worker import SubtitlesPlugin


BV = "BV1mN411r7VM"
OTHER_BV = "BV1ys411472E"
CID = "1171945206"
NOW_MS = 1_800_000_000_000


def make_progress_database(path: Path, rows: list[tuple] | None = None) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            """
            CREATE TABLE playback_progress (
                scope TEXT NOT NULL, bvid TEXT NOT NULL, cid TEXT NOT NULL,
                title TEXT NOT NULL, cover_url TEXT, author TEXT,
                duration_ms INTEGER NOT NULL, part_title TEXT, part_number INTEGER,
                position_ms INTEGER NOT NULL, updated_at_ms INTEGER NOT NULL,
                pgc_episode_id TEXT, course_episode_id TEXT,
                PRIMARY KEY(scope, bvid)
            )
            """
        )
        if rows is None:
            rows = [
                (
                    "guest", BV, CID, "高等数学（上）", "https://example.invalid/cover.jpg", "框框老师",
                    2761000, "第一讲 极限", 1, 1080000, NOW_MS - 3000, "", "",
                ),
                (
                    "user:42", OTHER_BV, "1171945207", "线性代数", "", "另一位老师",
                    600000, "第二讲", 2, 250000, NOW_MS - 60000, "", "",
                ),
            ]
        connection.executemany(
            "INSERT INTO playback_progress VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows
        )
        connection.commit()
    finally:
        connection.close()


def cues_document() -> dict:
    return {
        "schema_version": 1,
        "bvid": BV,
        "title": "高等数学（上）",
        "pages": [
            {
                "page": 1,
                "cid": int(CID),
                "title": "第一讲 极限",
                "duration_seconds": 2761.0,
                "track": {"lan": "ai-zh", "lan_doc": "中文（AI生成）", "kind": "ai"},
                "cues": [
                    {"from": 0.58, "to": 2.28, "content": "同学们好，今天学习极限。"},
                    {"from": 3.0, "to": 5.0, "content": "先看七种未定式。"},
                    {"from": 8.0, "to": 9.0, "content": "接下来讲洛必达法则。"},
                ],
            }
        ],
    }


class BiliSailDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.database = self.root / "bilisail.sqlite"
        make_progress_database(self.database)

    def test_reads_newest_row_and_optional_source_filter(self) -> None:
        newest = read_bilisail_progress(self.database)
        self.assertEqual((newest.bvid, newest.cid), (BV, CID))
        self.assertEqual((newest.position_ms, newest.duration_ms), (1080000, 2761000))
        self.assertEqual(newest.position_seconds, 1080.0)
        selected = read_bilisail_progress(self.database, bvid=OTHER_BV)
        self.assertEqual((selected.bvid, selected.scope), (OTHER_BV, "user:42"))
        self.assertEqual(selected.part_number, 2)
        with self.assertRaisesRegex(BiliSailError, "还没有 BV1gp411R7Q2") as caught:
            read_bilisail_progress(self.database, bvid="BV1gp411R7Q2")
        self.assertEqual(caught.exception.code, "BILISAIL_NO_PROGRESS")

    def test_database_is_not_modified_by_reading(self) -> None:
        before = self.database.read_bytes()
        read_bilisail_progress(self.database)
        self.assertEqual(before, self.database.read_bytes())

    def test_clamps_position_and_rejects_corrupt_bv_or_cid(self) -> None:
        rows = [
            ("guest", BV, CID, "课程", "", "", 1000, "", 1, 3000, NOW_MS, "", ""),
        ]
        make = self.root / "clamp.sqlite"
        make_progress_database(make, rows)
        self.assertEqual(read_bilisail_progress(make).position_ms, 1000)
        bad = self.root / "bad.sqlite"
        make_progress_database(
            bad, [("guest", "not-a-bv", "abc", "坏记录", "", "", 1, "", 1, 1, NOW_MS, "", "")]
        )
        with self.assertRaises(BiliSailError) as caught:
            read_bilisail_progress(bad)
        self.assertEqual(caught.exception.code, "BILISAIL_INVALID_PROGRESS")

    def test_empty_or_missing_table_has_actionable_error(self) -> None:
        empty = self.root / "empty.sqlite"
        sqlite3.connect(empty).close()
        with self.assertRaises(BiliSailError) as caught:
            read_bilisail_progress(empty)
        self.assertEqual(caught.exception.code, "BILISAIL_SCHEMA")
        no_rows = self.root / "no-rows.sqlite"
        make_progress_database(no_rows, [])
        with self.assertRaises(BiliSailError) as caught:
            read_bilisail_progress(no_rows)
        self.assertEqual(caught.exception.code, "BILISAIL_NO_PROGRESS")

    def test_explicit_environment_path_and_missing_database(self) -> None:
        with patch.dict(os.environ, {"BILISAIL_DB": str(self.database)}, clear=False):
            self.assertEqual(find_bilisail_database(), self.database)
        missing = self.root / "missing.sqlite"
        with patch.dict(os.environ, {"BILISAIL_DB": str(missing)}, clear=False):
            with self.assertRaises(BiliSailError) as caught:
                find_bilisail_database()
        self.assertEqual(caught.exception.code, "BILISAIL_DB_NOT_FOUND")

    def test_detects_windows_app_support_directory_without_override(self) -> None:
        appdata = self.root / "AppData" / "Roaming"
        expected = appdata / "dev.bilisail" / "BiliSail" / "bilisail.sqlite"
        expected.parent.mkdir(parents=True)
        make_progress_database(expected)
        saved = os.environ.pop("BILISAIL_DB", None)
        self.addCleanup(lambda: os.environ.__setitem__("BILISAIL_DB", saved) if saved is not None else None)
        with patch.dict(os.environ, {"APPDATA": str(appdata), "LOCALAPPDATA": str(self.root / "AppData" / "Local")}, clear=False):
            self.assertEqual(find_bilisail_database(), expected)


class CueMatchingTests(unittest.TestCase):
    cues = [
        {"from": 0.58, "to": 2.28, "content": " 同学们好 "},
        {"from": 3.0, "to": 5.0, "content": "先看七种未定式。"},
        {"from": 8.0, "to": 9.0, "content": "接下来讲洛必达法则。"},
    ]

    def test_inside_cue_and_neighbours(self) -> None:
        found = cue_at(self.cues, 3.5)
        self.assertEqual(found["current"]["text"], "先看七种未定式。")
        self.assertEqual(found["previous"]["text"], "同学们好")
        self.assertEqual(found["next"]["text"], "接下来讲洛必达法则。")
        self.assertLessEqual(found["current"]["start"], 3.5)
        self.assertLessEqual(3.5, found["current"]["end"])
        self.assertIsInstance(found["index"], int)

    def test_before_first_between_cues_and_after_last(self) -> None:
        before = cue_at(self.cues, 0.1)
        self.assertIsNone(before["current"])
        self.assertEqual(before["next"]["text"], "同学们好")
        gap = cue_at(self.cues, 6.0)
        self.assertIsNone(gap["current"])
        self.assertEqual(gap["previous"]["text"], "先看七种未定式。")
        self.assertEqual(gap["next"]["text"], "接下来讲洛必达法则。")
        after = cue_at(self.cues, 100.0)
        self.assertIsNone(after["current"])
        self.assertIsNone(after["next"])
        self.assertEqual(after["previous"]["text"], "接下来讲洛必达法则。")
        self.assertEqual(cue_at([], 1.0)["current"], None)

    def test_boundary_is_inclusive_with_small_rounding_tolerance(self) -> None:
        self.assertEqual(cue_at(self.cues, 0.58)["current"]["text"], "同学们好")
        self.assertEqual(cue_at(self.cues, 5.03)["current"]["text"], "先看七种未定式。")
        self.assertIsNone(cue_at(self.cues, 5.2)["current"])


class SnapshotAndWorkerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.database = self.root / "bilisail.sqlite"
        make_progress_database(self.database)
        self.store = PluginStore(self.root / "data", self.root / "frontend")
        self.store.save_cues(BV, cues_document())

    def snapshot(self, position_ms: int, *, now: float) -> dict:
        progress = BiliSailProgress(
            scope="guest", bvid=BV, cid=CID, title="高等数学（上）", author="框框老师",
            part_title="第一讲 极限", part_number=1, position_ms=position_ms,
            duration_ms=2761000, updated_at_ms=NOW_MS,
        )
        return snapshot_from_progress(progress, cues_document(), now=now)

    def test_snapshot_matches_cid_and_reports_freshness(self) -> None:
        snapshot = self.snapshot(3500, now=NOW_MS / 1000 + 6)
        self.assertTrue(snapshot["recently_updated"])
        self.assertEqual(snapshot["saved_age_seconds"], 6.0)
        transcript = snapshot["transcript"]
        self.assertTrue(transcript["available"])
        self.assertEqual(transcript["current"]["text"], "先看七种未定式。")
        self.assertEqual(transcript["track"]["lan"], "ai-zh")
        self.assertEqual(transcript["page_title"], "第一讲 极限")
        self.assertEqual(snapshot["progress"]["part_number"], 1)

    def test_snapshot_is_stale_after_pause_or_exit(self) -> None:
        snapshot = self.snapshot(3500, now=NOW_MS / 1000 + 60)
        self.assertFalse(snapshot["recently_updated"])
        self.assertEqual(snapshot["saved_age_seconds"], 60.0)
        self.assertIn("不是实时读取", snapshot["note"])

    def test_missing_cues_or_cid_is_explained(self) -> None:
        progress = read_bilisail_progress(self.database)
        missing = snapshot_from_progress(progress, None, now=NOW_MS / 1000)
        self.assertFalse(missing["transcript"]["available"])
        self.assertEqual(missing["transcript"]["reason"], "MISSING_CUES")
        altered = cues_document()
        altered["pages"][0]["cid"] = 999
        mismatch = snapshot_from_progress(progress, altered, now=NOW_MS / 1000)
        self.assertFalse(mismatch["transcript"]["available"])
        self.assertEqual(mismatch["transcript"]["reason"], "CID_NOT_IN_CACHE")

    def test_tool_response_contains_subtitle_and_only_safe_progress_fields(self) -> None:
        connection = sqlite3.connect(self.database)
        try:
            connection.execute(
                "UPDATE playback_progress SET position_ms = 3500 WHERE scope = 'guest'"
            )
            connection.commit()
        finally:
            connection.close()
        with patch.dict(os.environ, {"BILISAIL_DB": str(self.database)}, clear=False):
            plugin = SubtitlesPlugin(store=self.store, now=lambda: NOW_MS / 1000 + 3)
            result = plugin.execute({"action": "bilisail_current"})
        self.assertTrue(result["success"])
        self.assertIn("第一讲 极限", result["content"])
        self.assertIn("先看七种未定式。", result["content"])
        self.assertIn("00:03 / 46:01", result["content"])
        self.assertTrue(result["metadata"]["recently_updated"])
        self.assertEqual(result["metadata"]["transcript"]["current"]["start"], 3.0)
        self.assertNotIn("scope", result["metadata"]["progress"])
        self.assertNotIn("cookies", result["content"].lower())

    def test_tool_accepts_bv_or_link_filter_and_explains_no_progress(self) -> None:
        with patch.dict(os.environ, {"BILISAIL_DB": str(self.database)}, clear=False):
            plugin = SubtitlesPlugin(store=self.store)
            matched = plugin.execute({"action": "bilisail_current", "source": BV})
            self.assertTrue(matched["success"])
            missing = plugin.execute({"action": "bilisail_current", "source": "BV1gp411R7Q2"})
        self.assertFalse(missing["success"])
        self.assertEqual(missing["metadata"]["error_code"], "BILISAIL_NO_PROGRESS")
        self.assertIn("请先在 BiliSail", missing["content"])

    def test_missing_database_is_actionable_and_no_secret_is_reported(self) -> None:
        missing_path = self.root / "not-installed.sqlite"
        with patch.dict(os.environ, {"BILISAIL_DB": str(missing_path)}, clear=False):
            plugin = SubtitlesPlugin(store=self.store)
            result = plugin.execute({"action": "bilisail_current"})
        self.assertFalse(result["success"])
        self.assertEqual(result["metadata"]["error_code"], "BILISAIL_DB_NOT_FOUND")
        self.assertIn("BILISAIL_DB", result["content"])
        self.assertIn("CKopoer/BiliSail", result["content"])
        self.assertNotIn("Traceback", result["content"])

    def test_description_advertises_bilisail_action(self) -> None:
        from deeptutor_bili_subtitles.worker import TOOL_DEFINITION

        action = TOOL_DEFINITION["parameters"][0]
        self.assertIn("bilisail_current", action["enum"])
        self.assertIn("bilisail_open", action["enum"])
        self.assertIn("BiliSail", TOOL_DEFINITION["description"])
        self.assertIn("只读", action["description"])
        self.assertIn("内嵌", TOOL_DEFINITION["description"])


class BiliSailLauncherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.install = self.root / "Custom Drive" / "BiliSail"
        self.install.mkdir(parents=True)
        self.exe = self.install / "bilisail.exe"
        self.exe.write_bytes(b"MZ-placeholder")

    def _empty_environment(self) -> dict[str, str]:
        return {
            "BILISAIL_EXE": "",
            "ProgramFiles": str(self.root / "pf"),
            "ProgramW6432": str(self.root / "pf64"),
            "ProgramFiles(x86)": str(self.root / "pf86"),
            "LOCALAPPDATA": str(self.root / "local"),
        }

    def test_explicit_executable_wins_and_missing_override_is_actionable(self) -> None:
        with patch.dict(os.environ, {"BILISAIL_EXE": str(self.exe)}, clear=False):
            self.assertEqual(bilisail_executable_candidates(), [self.exe])
            self.assertEqual(find_bilisail_executable(), self.exe)
        missing = self.root / "missing.exe"
        with patch.dict(os.environ, {"BILISAIL_EXE": str(missing)}, clear=False):
            with self.assertRaises(BiliSailError) as caught:
                find_bilisail_executable()
        self.assertEqual(caught.exception.code, "BILISAIL_EXE_NOT_FOUND")
        self.assertIn("BILISAIL_EXE", caught.exception.message)

    def test_registry_install_location_is_discovered_without_override(self) -> None:
        import deeptutor_bili_subtitles.bilisail as module

        with patch.dict(os.environ, self._empty_environment(), clear=False):
            with patch.object(module.shutil, "which", return_value=None):
                with patch.object(module, "_registry_install_dirs", return_value=[self.install]):
                    self.assertEqual(find_bilisail_executable(), self.exe)

    def test_missing_app_is_actionable(self) -> None:
        import deeptutor_bili_subtitles.bilisail as module

        with patch.dict(os.environ, self._empty_environment(), clear=False):
            with patch.object(module.shutil, "which", return_value=None):
                with patch.object(module, "_registry_install_dirs", return_value=[]):
                    with self.assertRaises(BiliSailError) as caught:
                        find_bilisail_executable()
        self.assertEqual(caught.exception.code, "BILISAIL_APP_NOT_FOUND")
        self.assertIn("BILISAIL_EXE", caught.exception.message)

    def test_launch_existing_process_does_not_spawn_another(self) -> None:
        import deeptutor_bili_subtitles.bilisail as module

        with patch.object(module, "find_bilisail_executable", return_value=self.exe):
            with patch.object(module, "_running_bilisail_pids", return_value=[2468]):
                with patch.object(module.subprocess, "Popen") as popen:
                    opened = launch_bilisail()
        popen.assert_not_called()
        self.assertEqual(opened, {"executable": str(self.exe), "pid": 2468, "already_running": True})

    def test_launch_spawns_detached_native_executable(self) -> None:
        import deeptutor_bili_subtitles.bilisail as module

        fake = SimpleNamespace(pid=4321)
        with patch.object(module, "find_bilisail_executable", return_value=self.exe):
            with patch.object(module, "_running_bilisail_pids", return_value=[]):
                with patch.object(module.subprocess, "Popen", return_value=fake) as popen:
                    opened = launch_bilisail()
        popen.assert_called_once()
        args, kwargs = popen.call_args
        self.assertEqual(args[0], [str(self.exe)])
        self.assertEqual(kwargs["cwd"], str(self.install))
        self.assertTrue(kwargs["close_fds"])
        if os.name == "nt":
            self.assertTrue(kwargs["creationflags"] & getattr(module.subprocess, "DETACHED_PROCESS", 0))
            self.assertTrue(kwargs["creationflags"] & getattr(module.subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        self.assertEqual(opened, {"executable": str(self.exe), "pid": 4321, "already_running": False})

    def test_launch_failure_has_stable_code(self) -> None:
        import deeptutor_bili_subtitles.bilisail as module

        with patch.object(module, "find_bilisail_executable", return_value=self.exe):
            with patch.object(module, "_running_bilisail_pids", return_value=[]):
                with patch.object(module.subprocess, "Popen", side_effect=OSError("denied")):
                    with self.assertRaises(BiliSailError) as caught:
                        launch_bilisail()
        self.assertEqual(caught.exception.code, "BILISAIL_LAUNCH_FAILED")
        self.assertIn("denied", caught.exception.message)

    def test_worker_open_success_already_running_and_failure(self) -> None:
        plugin = SubtitlesPlugin(store=PluginStore(self.root / "data", self.root / "frontend"))
        with patch(
            "deeptutor_bili_subtitles.worker.launch_bilisail",
            return_value={"executable": str(self.exe), "pid": 4321, "already_running": False},
        ):
            opened = plugin.execute({"action": "bilisail_open", "source": BV})
        self.assertTrue(opened["success"])
        self.assertIn("已启动 BiliSail", opened["content"])
        self.assertIn("并排", opened["content"])
        self.assertEqual(opened["metadata"]["pid"], 4321)
        self.assertEqual(opened["metadata"]["source"], "BiliSail")
        with patch(
            "deeptutor_bili_subtitles.worker.launch_bilisail",
            return_value={"executable": str(self.exe), "pid": 4321, "already_running": True},
        ):
            running = plugin.execute({"action": "bilisail_open"})
        self.assertTrue(running["success"])
        self.assertIn("已经在运行", running["content"])
        with patch(
            "deeptutor_bili_subtitles.worker.launch_bilisail",
            side_effect=BiliSailError("BILISAIL_APP_NOT_FOUND", "请先安装 BiliSail"),
        ):
            missing = plugin.execute({"action": "bilisail_open"})
        self.assertFalse(missing["success"])
        self.assertEqual(missing["metadata"]["error_code"], "BILISAIL_APP_NOT_FOUND")
        self.assertIn("请先安装", missing["content"])


if __name__ == "__main__":
    unittest.main()
