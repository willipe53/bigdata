#!/usr/bin/env python3
"""Tests for usage.py. No df, no zpool, no SSH."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import usage  # noqa: E402


DF_BOOT = """\
Filesystem     1B-blocks         Used    Available Use% Mounted on
/dev/sdb2    470000000000  17179869184  429496729600   4% /
"""

DF_SCRATCH = """\
Filesystem        1B-blocks          Used     Available Use% Mounted on
/dev/sda1    3958241859994 3075573497856 715392827392  81% /mnt/scratch
"""

MOUNTS = """\
/dev/sdb2 / ext4 rw,relatime 0 0
tank /tank zfs rw,relatime 0 0
tank/archive /tank/archive zfs rw,relatime 0 0
/dev/sda1 /mnt/scratch ext4 rw,relatime 0 0
/dev/sdc1 /mnt/brenda ext4 rw,relatime 0 0
tmpfs /mnt/hidden tmpfs rw 0 0
/dev/sdd1 /media/usb ext4 rw 0 0
"""


class UsageTests(unittest.TestCase):
    def test_human_bytes_matches_df_scale(self) -> None:
        self.assertEqual(usage.human_bytes(0), "0B")
        self.assertEqual(usage.human_bytes(128 * 1024), "128K")
        self.assertEqual(usage.human_bytes(16 * 1024**3), "16G")
        self.assertEqual(usage.human_bytes(int(2.5 * 1024**4)), "2.5T")
        self.assertEqual(usage.human_bytes(666 * 1024**3), "666G")

    def test_parse_df_uses_last_line(self) -> None:
        size, used, avail, usep = usage.parse_df(DF_BOOT)
        self.assertEqual(size, 470000000000)
        self.assertEqual(used, 17179869184)
        self.assertEqual(avail, 429496729600)
        self.assertEqual(usep, "4%")

    def test_parse_zpool(self) -> None:
        text = "4000000000000\t800000000000\t3200000000000\t20\n"
        self.assertEqual(
            usage.parse_zpool(text),
            (4000000000000, 800000000000, 3200000000000, "20%"),
        )

    def test_mnt_disks_keeps_scratch_first_and_skips_virtual(self) -> None:
        self.assertEqual(
            usage.mnt_disks(MOUNTS),
            [("scratch", "/mnt/scratch"), ("brenda", "/mnt/brenda")],
        )

    def test_table_names_boot_pool_and_mnt_disks(self) -> None:
        boot = usage.parse_df(DF_BOOT)
        scratch = usage.parse_df(DF_SCRATCH)
        brenda = (int(3.6 * 1024**4), 1024**4, int(2.6 * 1024**4), "28%")
        pool = (int(3.6 * 1024**4), 800 * 1024**3, int(2.8 * 1024**4), "22%")
        rows = usage.build_rows(
            boot,
            pool,
            "/tank",
            [
                ("scratch", "/mnt/scratch", scratch),
                ("brenda", "/mnt/brenda", brenda),
            ],
        )
        text = usage.format_table(rows)
        self.assertEqual(
            [line.split()[0] for line in text.splitlines()],
            ["Filesystem", "boot", "tank", "scratch", "brenda"],
        )
        self.assertIn("/mnt/brenda", text)
        self.assertNotIn("128K", text)
        self.assertNotIn("/tank/archive", text)


if __name__ == "__main__":
    unittest.main()
