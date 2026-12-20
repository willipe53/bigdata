#!/usr/bin/env python3
"""Tests for deploy-bigdata.py. No SSH."""

from __future__ import annotations

import unittest
from pathlib import Path

DIR = Path(__file__).resolve().parent


def sections(text: str) -> dict[str, dict[str, str]]:
    current = ""
    out: dict[str, dict[str, str]] = {}
    for line in text.splitlines():
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1]
            out[current] = {}
            continue
        if current and "=" in line:
            key, value = line.split("=", 1)
            out[current][key.strip()] = value.strip()
    return out


class DeployTests(unittest.TestCase):
    def test_smb_conf_exports_scratch_spinner_boot_tank(self) -> None:
        conf = sections((DIR / "smb.conf").read_text())
        self.assertEqual(set(conf), {"global", "scratch", "spinner", "boot", "tank"})
        self.assertEqual(conf["scratch"]["path"], "/mnt/scratch")
        self.assertEqual(conf["spinner"]["path"], "/mnt/spinner")
        self.assertEqual(conf["boot"]["path"], "/")
        self.assertEqual(conf["tank"]["path"], "/tank")
        for name in ("scratch", "spinner", "boot", "tank"):
            self.assertEqual(conf[name]["valid users"], "willipe")
            self.assertEqual(conf[name]["read only"], "no")
            self.assertEqual(conf[name]["browseable"], "yes")

    def test_deploy_installs_smb_conf(self) -> None:
        script = (DIR / "deploy-bigdata.py").read_text()
        self.assertIn("smb.conf", script)
        self.assertIn("/etc/samba/smb.conf", script)
        self.assertIn("reload-or-restart smbd", script)

    def test_file_manager_places(self) -> None:
        bookmarks = (DIR / "gtk-bookmarks").read_text().splitlines()
        self.assertEqual(
            bookmarks,
            [
                "file:/// Root",
                "file:///mnt/scratch Scratch",
                "file:///tank Tank",
            ],
        )
        dirs = {
            key: value
            for key, value in (
                line.split("=", 1)
                for line in (DIR / "user-dirs.dirs").read_text().splitlines()
                if line.startswith("XDG_")
            )
        }
        self.assertEqual(dirs["XDG_DESKTOP_DIR"], '"$HOME/Desktop"')
        for key in (
            "XDG_DOWNLOAD_DIR",
            "XDG_TEMPLATES_DIR",
            "XDG_PUBLICSHARE_DIR",
            "XDG_DOCUMENTS_DIR",
            "XDG_MUSIC_DIR",
            "XDG_PICTURES_DIR",
            "XDG_VIDEOS_DIR",
        ):
            self.assertEqual(dirs[key], '"$HOME"')
        self.assertEqual((DIR / "user-dirs.conf").read_text(), "enabled=False\n")
        script = (DIR / "deploy-bigdata.py").read_text()
        self.assertIn("/home/willipe/.config/gtk-3.0/bookmarks", script)
        self.assertIn("/home/willipe/.config/user-dirs.dirs", script)
        self.assertIn("/home/willipe/.config/user-dirs.conf", script)

    def test_deploy_installs_status_alias(self) -> None:
        script = (DIR / "deploy-bigdata.py").read_text()
        self.assertIn("alias status='/home/willipe/usage.py --status'", script)
        self.assertIn("/home/willipe/usage.py", script)

    def test_deploy_grants_operator_access_without_sudo(self) -> None:
        script = (DIR / "deploy-bigdata.py").read_text()
        rules = (DIR / "spinner.rules").read_text()
        self.assertIn("spinner.rules", script)
        self.assertIn("/home/willipe/.config/restic/restic-pass-$repo", script)
        self.assertIn("setfacl -R -m u:willipe:rX", script)
        self.assertIn('OWNER="willipe"', rules)
        self.assertIn("0x5000cca25cd2be96", rules)
        self.assertIn("setcap cap_sys_rawio+ep /usr/sbin/hdparm", script)
        self.assertNotIn("sda", rules)
        self.assertNotIn("sdb", rules)


if __name__ == "__main__":
    unittest.main()
