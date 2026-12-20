#!/usr/bin/env python3
"""Tests for quiet.py. No hdparm, no SSH."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import quiet  # noqa: E402


class QuietTests(unittest.TestCase):
    def test_resolve_spinner_follows_wwn(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            by_id = root / "by-id"
            sys_block = root / "sys" / "block"
            by_id.mkdir()
            model = sys_block / "sda" / "device"
            model.mkdir(parents=True)
            (model / "model").write_text("HGST HUS726040ALE614\n")
            os.symlink("../../sda", by_id / quiet.WWN)
            kernel, name = quiet.resolve_spinner(by_id, sys_block)
            self.assertEqual(kernel, "sda")
            self.assertEqual(name, "HGST HUS726040ALE614")

    def test_collect_fans_uses_label_or_name(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            hwmon = Path(raw) / "hwmon4"
            hwmon.mkdir()
            (hwmon / "fan2_input").write_text("650\n")
            (hwmon / "fan1_input").write_text("800\n")
            (hwmon / "fan1_label").write_text("System Fan #1\n")
            fans = quiet.collect_fans(Path(raw))
            self.assertEqual(
                fans,
                [("System Fan #1", "800"), ("fan2", "650")],
            )
            self.assertEqual(
                quiet.select_fans(fans),
                [],
            )

    def test_select_fans_keeps_installed_pair(self) -> None:
        fans = [
            ("CPU Fan", "854"),
            ("Pump Fan", "0"),
            ("System Fan #1", "0"),
            ("System Fan #2", "739"),
            ("System Fan #3", "0"),
        ]
        self.assertEqual(
            quiet.select_fans(fans),
            [("CPU Fan", "854"), ("System Fan #2", "739")],
        )
        self.assertIsNone(quiet.select_fans([]))

    def test_collect_fans_empty(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            self.assertEqual(quiet.collect_fans(Path(raw)), [])

    def test_parse_drive_state(self) -> None:
        text = "/dev/sda:\n drive state is:  active/idle\n"
        self.assertEqual(quiet.parse_drive_state(text), "active/idle")
        self.assertEqual(
            quiet.parse_drive_state(" drive state is:  standby\n"),
            "standby",
        )
        self.assertEqual(quiet.parse_drive_state(""), "unknown")

    def test_report_standby_omits_holders(self) -> None:
        report = quiet.format_report(
            [("CPU Fan", "854"), ("System Fan #2", "739")],
            "sda",
            "HGST HUS726040ALE614",
            "active/idle",
            "standby",
            "should not appear",
        )
        self.assertIn("  CPU Fan  854 rpm\n", report)
        self.assertIn("  System Fan #2  739 rpm\n", report)
        self.assertNotIn("Pump Fan", report)
        self.assertIn("Spinner\n", report)
        self.assertIn(f"  HGST HUS726040ALE614  sda  {quiet.WWN}\n", report)
        self.assertIn("  before: active/idle\n", report)
        self.assertIn("  after: standby\n", report)
        self.assertNotIn("should not appear", report)
        self.assertNotIn("stayed active", report)

    def test_report_still_active_includes_holders(self) -> None:
        report = quiet.format_report(
            None,
            "sda",
            "HGST HUS726040ALE614",
            "active/idle",
            "active/idle",
            "USER PID ACCESS COMMAND\nwillipe 1 .. bash",
        )
        self.assertIn("  fan driver is not loaded\n", report)
        self.assertIn("  spinner stayed active\n", report)
        self.assertIn("willipe 1 .. bash", report)


if __name__ == "__main__":
    unittest.main()
