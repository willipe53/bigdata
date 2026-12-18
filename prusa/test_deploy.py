#!/usr/bin/env python3
"""Tests for deploy.py. No SSH."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import deploy  # noqa: E402


class DeployTests(unittest.TestCase):
    def test_remote_script_does_not_install_time_machine(self) -> None:
        script = deploy.remote_setup_script(reboot=False)
        self.assertNotIn("smb.conf", script)
        self.assertNotIn("LABEL=backups", script)
        self.assertNotIn("/mnt/backups", script)
        self.assertIn("python3-lgpio", script)
        self.assertIn("prusa-monitor", script)


if __name__ == "__main__":
    unittest.main()
