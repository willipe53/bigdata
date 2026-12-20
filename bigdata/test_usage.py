#!/usr/bin/env python3
"""Tests for usage.py. No df, no zpool, no SSH."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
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
/dev/sdc1 /mnt/spinner ext4 rw,relatime 0 0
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
            [("scratch", "/mnt/scratch"), ("spinner", "/mnt/spinner")],
        )

    def test_table_names_boot_pool_and_mnt_disks(self) -> None:
        boot = usage.parse_df(DF_BOOT)
        scratch = usage.parse_df(DF_SCRATCH)
        spinner = (int(3.6 * 1024**4), 1024**4, int(2.6 * 1024**4), "28%")
        pool = (int(3.6 * 1024**4), 800 * 1024**3, int(2.8 * 1024**4), "22%")
        rows = usage.build_rows(
            boot,
            pool,
            "/tank",
            [
                ("scratch", "/mnt/scratch", scratch),
                ("spinner", "/mnt/spinner", spinner),
            ],
        )
        text = usage.format_table(rows)
        self.assertEqual(
            [line.split()[0] for line in text.splitlines()],
            ["Filesystem", "boot", "tank", "scratch", "spinner"],
        )
        self.assertIn("/mnt/spinner", text)
        self.assertNotIn("128K", text)
        self.assertNotIn("/tank/archive", text)


SNAPSHOTS = json.dumps(
    [
        {
            "time": "2026-12-18T07:00:00.123456789-05:00",
            "hostname": "pwmacbook",
            "short_id": "aaa11111",
            "id": "aaa11111ffff",
            "summary": {"total_bytes_processed": 100 * 1024**3},
        },
        {
            "time": "2026-12-19T08:12:00.987654321-05:00",
            "hostname": "pwmacbook",
            "short_id": "bbb22222",
            "id": "bbb22222ffff",
            "summary": {"total_bytes_processed": 412 * 1024**3},
        },
    ]
)


class StatusTests(unittest.TestCase):
    def test_parse_restic_time_truncates_nanoseconds(self) -> None:
        stamp = usage.parse_restic_time("2026-12-19T08:12:00.987654321-05:00")
        self.assertEqual(stamp.microsecond, 987654)
        self.assertEqual(stamp.hour, 8)

    def test_latest_snapshot_picks_newest_time(self) -> None:
        newest = usage.latest_snapshot(SNAPSHOTS)
        self.assertIsNotNone(newest)
        self.assertEqual(newest["short_id"], "bbb22222")

    def test_latest_snapshot_empty(self) -> None:
        self.assertIsNone(usage.latest_snapshot("[]"))

    def test_parse_lock_ids_plain_and_json(self) -> None:
        self.assertEqual(usage.parse_lock_ids("abc\ndef\n"), ["abc", "def"])
        self.assertEqual(usage.parse_lock_ids('["abc","def"]'), ["abc", "def"])
        self.assertEqual(usage.parse_lock_ids(""), [])

    def test_lock_state_idle_progress_and_stale(self) -> None:
        now = datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc)
        self.assertEqual(usage.lock_state([], now), "idle")
        fresh = [
            {
                "time": "2026-12-19T08:50:00Z",
                "exclusive": True,
                "hostname": "pwmacbook",
            }
        ]
        self.assertEqual(usage.lock_state(fresh, now), "in progress (pwmacbook)")
        stale = [
            {
                "time": "2026-12-19T08:00:00Z",
                "exclusive": True,
                "hostname": "BIGDATA",
            }
        ]
        self.assertEqual(usage.lock_state(stale, now), "stale lock (BIGDATA)")

    def test_backup_row_shows_host_snapshot_size_time_state(self) -> None:
        now = datetime(2026, 12, 19, 14, 13, tzinfo=timezone.utc)
        snapshot = usage.latest_snapshot(SNAPSHOTS)
        row = usage.backup_row("willipe", snapshot, [], now)
        self.assertEqual(row[0], "willipe")
        self.assertEqual(row[1], "pwmacbook")
        self.assertEqual(row[2], "bbb22222")
        self.assertEqual(row[3], "412G")
        self.assertEqual(row[5], "1h")
        self.assertEqual(row[6], "idle")
        text = usage.format_backup_table([row])
        self.assertEqual(
            [line.split()[0] for line in text.splitlines()],
            ["Backup", "willipe"],
        )
        self.assertIn("pwmacbook", text)
        self.assertIn("bbb22222", text)

    def test_backup_row_no_snapshot(self) -> None:
        now = datetime(2026, 12, 19, 9, 12, tzinfo=timezone.utc)
        row = usage.backup_row("jen", None, [], now)
        self.assertEqual(row[6], "no snapshot")

    def test_restic_password_file_prefers_home_config(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            home = Path(raw)
            path = home / ".config" / "restic" / "restic-pass-willipe"
            path.parent.mkdir(parents=True)
            path.write_text("secret\n")
            self.assertEqual(
                usage.restic_password_file("willipe", home),
                path,
            )


if __name__ == "__main__":
    unittest.main()
