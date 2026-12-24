"""Unit tests for MultiChat core backend."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import (
    DEFAULT_PROFILE_COUNT,
    MAX_PROFILES,
    MIN_PROFILES,
    STALE_LOCK_FILES,
    AppConfig,
    ProfileManager,
    atomic_write_json,
    build_launch_command,
    detect_browsers,
    resolve_browser,
    sanitize_label,
)


class _FakeProcess:
    def __init__(self, pid: int = 12345) -> None:
        self.pid = pid
        self._returncode = None
        self.terminated = False
        self.killed = False

    def poll(self):
        return self._returncode

    def terminate(self):
        self.terminated = True
        self._returncode = 0

    def kill(self):
        self.killed = True
        self._returncode = -9

    def wait(self, timeout=None):
        if self._returncode is None:
            self._returncode = 0
        return self._returncode


class TestConfigAndProfiles(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.manager = ProfileManager(root_dir=self.root)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_default_profiles_created(self) -> None:
        self.assertEqual(len(self.manager.config.profiles), DEFAULT_PROFILE_COUNT)
        self.assertEqual([p.id for p in self.manager.config.profiles], [1, 2, 3])

    def test_sync_profiles_clamps_and_preserves_labels(self) -> None:
        self.manager.set_profile_label(1, "Personal")
        self.manager.set_profile_label(2, "College")

        self.manager.sync_profile_count(5)
        self.assertEqual(len(self.manager.config.profiles), 5)
        self.assertEqual(self.manager.get_profile(1).label, "Personal")
        self.assertEqual(self.manager.get_profile(2).label, "College")
        self.assertEqual(self.manager.get_profile(5).label, "Profile 5")

        self.manager.sync_profile_count(999)
        self.assertEqual(len(self.manager.config.profiles), MAX_PROFILES)

        self.manager.sync_profile_count(0)
        self.assertEqual(len(self.manager.config.profiles), MIN_PROFILES)
        self.assertEqual(self.manager.get_profile(1).label, "Personal")

    def test_sanitize_label_trims_and_bounds(self) -> None:
        self.assertEqual(sanitize_label("   ", "Fallback"), "Fallback")
        self.assertEqual(sanitize_label("  Work   Account  ", "Fallback"), "Work Account")
        self.assertEqual(len(sanitize_label("x" * 100, "Fallback")), 48)

    def test_atomic_config_roundtrip_and_no_temp_leftovers(self) -> None:
        self.manager.set_profile_label(1, "Personal")
        self.manager.set_browser_path("/usr/bin/google-chrome")
        self.manager.save_config()

        reloaded = ProfileManager(root_dir=self.root)
        self.assertEqual(reloaded.get_profile(1).label, "Personal")
        self.assertEqual(reloaded.config.browser_path, "/usr/bin/google-chrome")

        tmp_files = list(self.root.glob("*.tmp"))
        self.assertEqual(tmp_files, [])

    def test_atomic_write_json_creates_valid_file(self) -> None:
        target = self.root / "nested" / "data.json"
        atomic_write_json(target, {"hello": "world", "count": 2})
        self.assertTrue(target.exists())
        self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"hello": "world", "count": 2})

    def test_corrupt_config_falls_back_safely(self) -> None:
        self.manager.ensure_root()
        self.manager.config_path.write_text("{not valid json", encoding="utf-8")
        reloaded = ProfileManager(root_dir=self.root)
        self.assertEqual(len(reloaded.config.profiles), DEFAULT_PROFILE_COUNT)

    def test_scratchpad_roundtrip(self) -> None:
        self.assertEqual(self.manager.load_scratchpad(), "")
        self.manager.save_scratchpad("Continue debugging auth flow")
        self.assertEqual(self.manager.load_scratchpad(), "Continue debugging auth flow")

    def test_app_config_from_dict_deduplicates_and_filters_invalid(self) -> None:
        cfg = AppConfig.from_dict(
            {
                "version": 1,
                "profiles": [
                    {"id": 2, "label": "College"},
                    {"id": 2, "label": "Duplicate"},
                    {"id": 1, "label": "Personal"},
                    {"id": True, "label": "BadBool"},
                    {"id": 99, "label": "OutOfRange"},
                ],
            }
        )
        self.assertEqual([(p.id, p.label) for p in cfg.profiles], [(1, "Personal"), (2, "College")])


class TestBrowserDetectionAndCommands(unittest.TestCase):
    def test_linux_browser_priority(self) -> None:
        available = {
            "chromium": "/usr/bin/chromium",
            "brave-browser": "/usr/bin/brave-browser",
            "google-chrome": "/usr/bin/google-chrome",
        }
        detected = detect_browsers(system="Linux", which_fn=available.get, exists_fn=lambda _p: False)
        self.assertEqual([b.name for b in detected], ["Google Chrome", "Brave", "Chromium"])

    def test_macos_browser_detection(self) -> None:
        brave_path = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
        detected = detect_browsers(
            system="Darwin",
            which_fn=lambda _c: None,
            exists_fn=lambda p: p == brave_path,
        )
        self.assertEqual(len(detected), 1)
        self.assertEqual(detected[0].name, "Brave")
        self.assertEqual(detected[0].path, brave_path)

    def test_windows_browser_detection_fallback(self) -> None:
        edge_exe = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
        detected = detect_browsers(
            system="Windows",
            which_fn=lambda _c: None,
            exists_fn=lambda p: p == edge_exe,
            env={"ProgramFiles(x86)": r"C:\Program Files (x86)"},
        )
        self.assertEqual(len(detected), 1)
        self.assertEqual(detected[0].name, "Microsoft Edge")

    def test_resolve_browser_prefers_valid_override_then_fallback(self) -> None:
        custom = "/opt/custom/chrome"
        info = resolve_browser(
            configured_path=custom,
            system="Linux",
            which_fn=lambda _c: None,
            exists_fn=lambda p: p == custom,
        )
        self.assertIsNotNone(info)
        self.assertEqual(info.path, custom)

        fallback = resolve_browser(
            configured_path="/missing/browser",
            system="Linux",
            which_fn=lambda c: "/usr/bin/chromium" if c == "chromium" else None,
            exists_fn=lambda _p: False,
        )
        self.assertIsNotNone(fallback)
        self.assertEqual(fallback.name, "Chromium")

    def test_build_launch_command_isolation_and_wayland_flag(self) -> None:
        data_dir = Path("/tmp/profile_1/browser-data")
        cmd_x11 = build_launch_command(
            "/usr/bin/google-chrome",
            data_dir,
            "https://claude.ai",
            system="Linux",
            env={"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"},
        )
        self.assertIn(f"--user-data-dir={data_dir}", cmd_x11)
        self.assertIn("--new-window", cmd_x11)
        self.assertIn("--app=https://claude.ai", cmd_x11)
        self.assertIn("--no-first-run", cmd_x11)
        self.assertIn("--no-default-browser-check", cmd_x11)
        self.assertNotIn("--ozone-platform=x11", cmd_x11)

        cmd_wayland = build_launch_command(
            "/usr/bin/google-chrome",
            data_dir,
            "https://chatgpt.com",
            system="Linux",
            env={"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"},
        )
        self.assertIn("--app=https://chatgpt.com", cmd_wayland)
        self.assertIn("--ozone-platform=x11", cmd_wayland)


class TestLifecycleCacheAndReset(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.spawned: list[tuple[list[str], _FakeProcess]] = []

        def fake_popen(cmd, **_kwargs):
            proc = _FakeProcess(pid=1000 + len(self.spawned))
            self.spawned.append((cmd, proc))
            return proc

        self.manager = ProfileManager(root_dir=self.root, popen_fn=fake_popen)
        self.manager.set_browser_path("/usr/bin/chromium")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_stale_lock_cleanup(self) -> None:
        data_dir = self.manager.profile_data_dir(1)
        data_dir.mkdir(parents=True)
        for name in STALE_LOCK_FILES:
            (data_dir / name).write_text("stale", encoding="utf-8")

        removed = self.manager.cleanup_stale_locks(1)
        self.assertEqual(set(removed), set(STALE_LOCK_FILES))
        for name in STALE_LOCK_FILES:
            self.assertFalse((data_dir / name).exists())

    def test_clear_cache_keeps_logins_intact(self) -> None:
        data_dir = self.manager.profile_data_dir(1)
        cache_dir = data_dir / "Default" / "Cache"
        code_cache_dir = data_dir / "Default" / "Code Cache"
        cookies_file = data_dir / "Default" / "Cookies"
        local_storage = data_dir / "Default" / "Local Storage" / "leveldb"

        cache_dir.mkdir(parents=True)
        (cache_dir / "blob").write_text("cached", encoding="utf-8")
        code_cache_dir.mkdir(parents=True)
        (code_cache_dir / "js").write_text("cached", encoding="utf-8")
        local_storage.mkdir(parents=True)
        (local_storage / "00001.ldb").write_text("session", encoding="utf-8")
        cookies_file.write_text("cookies", encoding="utf-8")

        removed = self.manager.clear_cache(1)
        self.assertEqual(removed, 2)
        self.assertFalse(cache_dir.exists())
        self.assertFalse(code_cache_dir.exists())
        self.assertTrue(cookies_file.exists())
        self.assertTrue((local_storage / "00001.ldb").exists())

    def test_reset_profile_only_deletes_target_profile(self) -> None:
        p1_data = self.manager.profile_data_dir(1)
        p2_data = self.manager.profile_data_dir(2)
        p1_data.mkdir(parents=True)
        p2_data.mkdir(parents=True)
        (p1_data / "Cookies").write_text("p1", encoding="utf-8")
        (p2_data / "Cookies").write_text("p2", encoding="utf-8")

        self.assertTrue(self.manager.reset_profile(1))
        self.assertFalse(self.manager.profile_dir(1).exists())
        self.assertTrue((p2_data / "Cookies").exists())

    def test_launch_and_stop_lifecycle(self) -> None:
        with unittest.mock.patch("core.resolve_browser") as mock_resolve:
            from core import BrowserInfo

            mock_resolve.return_value = BrowserInfo(name="Chromium", path="/usr/bin/chromium")

            result = self.manager.launch(1, "claude")
            self.assertTrue(result.ok)
            self.assertTrue(self.manager.is_running(1))
            self.assertEqual(self.manager.running_profile_ids(), [1])

            with self.assertRaises(RuntimeError):
                self.manager.clear_cache(1)
            with self.assertRaises(RuntimeError):
                self.manager.reset_profile(1)

            self.assertTrue(self.manager.stop_profile(1))
            self.assertFalse(self.manager.is_running(1))
            self.assertEqual(self.manager.running_profile_ids(), [])


if __name__ == "__main__":
    unittest.main()
