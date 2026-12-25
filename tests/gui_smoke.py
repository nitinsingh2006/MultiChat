"""GUI responsiveness smoke test for MultiChat (requires a display / Xvfb)."""

from __future__ import annotations

import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import ProfileManager
from launcher import MultiChatApp


class TestGuiSmoke(unittest.TestCase):
    def test_launcher_window_opens_and_responds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = tk.Tk()
            try:
                manager = ProfileManager(root_dir=Path(tmp))
                app = MultiChatApp(root, manager=manager)
                root.update_idletasks()
                root.update()

                self.assertTrue(bool(root.winfo_exists()))
                self.assertGreater(root.winfo_width(), 100)
                self.assertGreater(root.winfo_height(), 100)

                responded = {"event_loop": False}
                root.after(30, lambda: responded.__setitem__("event_loop", True))
                with (
                    mock.patch.object(manager, "get_browser", return_value=object()),
                    mock.patch.object(manager, "running_profile_ids", return_value=[]),
                    mock.patch.object(
                        manager,
                        "launch",
                        side_effect=lambda *_args: (time.sleep(0.15), SimpleNamespace(ok=True, message="Launched"))[1],
                    ) as launch,
                ):
                    app.launch_profile(1, "claude")

                    deadline = time.monotonic() + 3.0
                    while time.monotonic() < deadline and (
                        not responded["event_loop"] or app.status_var.get() != "Launched"
                    ):
                        root.update()
                        time.sleep(0.01)

                    self.assertTrue(responded["event_loop"], "Tkinter event loop did not respond during launch")
                    self.assertTrue(launch.called, "Profile launch was not invoked")
                    self.assertEqual(app.status_var.get(), "Launched")
            finally:
                try:
                    root.destroy()
                except tk.TclError:
                    pass


if __name__ == "__main__":
    unittest.main()
