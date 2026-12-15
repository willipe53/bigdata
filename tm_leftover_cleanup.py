#!/usr/bin/env python3
"""Remove interrupted Time Machine folders from the mounted prusa destination.

Run this on the Mac, after `tmutil stopbackup`, while the backup volume is
mounted. A dry run is the default. `--apply` is refused.

A recursive `rm` of one of these folders wedges `/usr/libexec/diskimagesiod`.
Each unlink of a symlink sits in an uninterruptible wait for minutes, and
the process will not take a signal until that call returns. Do not walk
these trees to delete them. The free-space failure (under 100 GB free) can
clear once a partial delete has already freed enough, which is a reason to
stop rather than finish the walk.

Time Machine refuses these folders. `tmutil delete -t`, `tmutil delete -p`,
and `tmutil deleteinprogress` return "no such file", "invalid deletion
target", or "undefined error 0". The folders are named

    YYYY-MM-DD-HHMMSS.previous
    YYYY-MM-DD-HHMMSS.interrupted
    YYYY-MM-DD-HHMMSS.inprogress

and sit on the live APFS volume (`/Volumes/Backups of <machine> N`). Older
`/Volumes/Backups of <machine>` directories are unmounted stubs. `ls` lists
the stubs first, so a cleanup must select the path that is actually mounted.

`chflags nosunlnk` on `Data` lets `rm` see past the nounlink flag, and
`rm` still stops on a Chrome Service Worker `CacheStorage/.../index-dir`
that lists as empty and returns "Directory not empty". On the larger
leftover, `rm` then stalls inside the disk image. This script only
identifies the mounted volume and lists the leftover names.

Completed backup dates, without one of those suffixes, are not touched.
Snapshot deletion by xid is not attempted; `tmutil` cannot see these
folders as snapshots, and `diskutil apfs listSnapshots` has hung on this
volume.
"""

from __future__ import annotations

import argparse
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

VOLUME_PREFIX = "Backups of "
LEFTOVER_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}-\d{6}\.(?:previous|interrupted|inprogress)$"
)


def backup_dirs(volumes_root: Path) -> tuple[list[Path], list[Path]]:
    """Return (mounted volumes, unmounted stub directories)."""
    mounted: list[Path] = []
    stubs: list[Path] = []
    if not volumes_root.is_dir():
        return mounted, stubs
    for entry in sorted(volumes_root.iterdir(), key=lambda path: path.name):
        if not entry.name.startswith(VOLUME_PREFIX) or not entry.is_dir():
            continue
        mode = entry.stat().st_mode
        readable = bool(mode & stat.S_IRUSR)
        if os.path.ismount(entry) and readable:
            mounted.append(entry)
        else:
            stubs.append(entry)
    return mounted, stubs


def leftover_folders(volume: Path) -> list[Path]:
    found: list[Path] = []
    for entry in sorted(volume.iterdir(), key=lambda path: path.name):
        if entry.is_dir() and LEFTOVER_RE.match(entry.name):
            found.append(entry)
    return found


def choose_volume(volumes_root: Path, requested: str | None) -> Path:
    if requested:
        volume = Path(requested)
        if not volume.is_dir() or not os.path.ismount(volume):
            raise SystemExit(f"{volume} is not a mounted backup volume")
        return volume
    mounted, stubs = backup_dirs(volumes_root)
    for stub in stubs:
        print(f"stub (not mounted): {stub}")
    if not mounted:
        raise SystemExit(
            "No mounted 'Backups of …' volume. Mount the destination before cleanup."
        )
    if len(mounted) > 1:
        names = "\n".join(f"  {path}" for path in mounted)
        raise SystemExit(f"More than one backup volume is mounted. Pass --volume.\n{names}")
    return mounted[0]


def print_free_space(volume: Path) -> None:
    completed = subprocess.run(
        ["df", "-h", str(volume)],
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.stdout.strip():
        print(completed.stdout.rstrip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--volume",
        help="Mounted backup volume. Default: the single mounted /Volumes/Backups of * path.",
    )
    parser.add_argument(
        "--volumes-root",
        type=Path,
        default=Path("/Volumes"),
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Refused. Recursive delete of these folders wedges the disk image.",
    )
    args = parser.parse_args(argv)

    volume = choose_volume(args.volumes_root, args.volume)
    print(f"volume: {volume}")
    print_free_space(volume)
    folders = leftover_folders(volume)
    if not folders:
        print("No .previous, .interrupted, or .inprogress folders.")
        return 0
    for folder in folders:
        print(f"leftover: {folder.name}")

    if args.apply:
        raise SystemExit(
            "Refusing --apply. rm -rf of these folders wedges diskimagesiod "
            "on individual unlinks. Do not walk the tree."
        )

    print("Listed only. These folders are not deleted by walking the tree.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
