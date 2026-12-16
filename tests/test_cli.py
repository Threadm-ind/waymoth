"""CLI startup checks; no system daemon or display."""

import io
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from waymoth import cli


class Startup(unittest.TestCase):
    def test_local_doctor_needs_ocr_but_not_pi_or_input_tools(self):
        available = {"hyprctl", "grim", "quickshell", "tesseract"}
        with (
            patch.dict(os.environ, WAYLAND_DISPLAY="fixture"),
            patch.object(cli, "Client") as client,
            patch.object(
                cli.shutil,
                "which",
                side_effect=lambda name: name if name in available else None,
            ),
            patch.object(
                cli.config, "pi_root", side_effect=AssertionError("local only")
            ),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(cli.main(["doctor", "--local"]), 0)
            available.remove("tesseract")
            self.assertEqual(cli.main(["doctor", "--local"]), 1)
            client.return_value.ensure_daemon.assert_not_called()

    def test_detached_daemon_keeps_limits_and_refuses_incompatible_daemon(self):
        with (
            patch.object(cli, "Client") as client,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            command = ["daemon", "--detach", "--dry-run", "--no-overlay"]
            daemon = client.return_value
            daemon.ping.return_value = {
                "pid": 1,
                "dry_run": True,
                "overlay_enabled": False,
            }
            self.assertEqual(cli.main(command), 0)
            daemon.ensure_daemon.assert_called_once_with(
                extra_env={"WAYMOTH_DRY_RUN": "1", "WAYMOTH_OVERLAY": "0"}
            )
            for mismatch in (
                {"dry_run": False, "overlay_enabled": False},
                {"dry_run": True, "overlay_enabled": True},
                {},
            ):
                daemon.ping.return_value = mismatch
                self.assertEqual(cli.main(command), 1)
            daemon.rpc.assert_not_called()
