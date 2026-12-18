#!/usr/bin/env python3
"""Print used and free space for the boot disk, the tank pool, and /mnt disks.

`df /tank` counts only the root dataset. The tank row uses `zpool`, so Used
includes every dataset and the reservation. A filesystem mounted at
`/mnt/<name>` is listed under that name. `/mnt/scratch` is one of those.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

POOL = "tank"
DF = "/usr/bin/df"
ZPOOL = "/usr/sbin/zpool"
ZFS = "/usr/sbin/zfs"
MOUNTS = Path("/proc/mounts")
SKIP_FSTYPES = {
    "zfs",
    "tmpfs",
    "devtmpfs",
    "overlay",
    "squashfs",
    "proc",
    "sysfs",
    "cgroup",
    "cgroup2",
    "autofs",
    "devpts",
    "securityfs",
    "pstore",
    "bpf",
    "tracefs",
    "debugfs",
    "fusectl",
    "configfs",
    "mqueue",
    "hugetlbfs",
    "ramfs",
}
HEADERS = ("Filesystem", "Size", "Used", "Avail", "Use%", "Mounted on")
RIGHT = {1, 2, 3, 4}


def human_bytes(n: int) -> str:
    """Format a byte count the way `df -h` does."""
    if n < 1024:
        return f"{n}B"
    value = float(n)
    unit = "B"
    for unit in "KMGTPE":
        value /= 1024
        if value < 1024:
            break
    if value < 10:
        return f"{value:.1f}{unit}"
    return f"{value:.0f}{unit}"


def parse_df(text: str) -> tuple[int, int, int, str]:
    """Return size, used, available, and Use% from `df -B1 -P` output."""
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        raise ValueError("df returned no filesystem")
    parts = lines[-1].split()
    if len(parts) < 6:
        raise ValueError(f"df line is short: {lines[-1]}")
    return int(parts[1]), int(parts[2]), int(parts[3]), parts[4]


def parse_zpool(text: str) -> tuple[int, int, int, str]:
    """Return size, allocated, free, and Use% from `zpool list -Hp`."""
    line = text.strip().splitlines()[-1]
    size, alloc, free, cap = line.split()
    return int(size), int(alloc), int(free), f"{cap}%"


def unescape_mount(path: str) -> str:
    return path.replace("\\040", " ")


def mnt_disks(mounts_text: str) -> list[tuple[str, str]]:
    """Return (name, mountpoint) for filesystems mounted at /mnt/<name>.

    scratch comes first. Other names follow in alphabetical order.
    """
    found: dict[str, str] = {}
    for line in mounts_text.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        mount = unescape_mount(parts[1])
        fstype = parts[2]
        if fstype in SKIP_FSTYPES:
            continue
        parent, _, name = mount.rpartition("/")
        if parent != "/mnt" or not name:
            continue
        found[mount] = name
    rows = [(name, mount) for mount, name in found.items()]
    rows.sort(key=lambda item: (item[0] != "scratch", item[0]))
    return rows


def bytes_row(
    name: str,
    stats: tuple[int, int, int, str],
    mount: str,
) -> tuple[str, str, str, str, str, str]:
    size, used, avail, usep = stats
    return (
        name,
        human_bytes(size),
        human_bytes(used),
        human_bytes(avail),
        usep,
        mount,
    )


def build_rows(
    boot: tuple[int, int, int, str],
    pool: tuple[int, int, int, str],
    pool_mount: str,
    disks: list[tuple[str, str, tuple[int, int, int, str]]],
) -> list[tuple[str, str, str, str, str, str]]:
    rows = [bytes_row("boot", boot, "/"), bytes_row(POOL, pool, pool_mount)]
    for name, mount, stats in disks:
        rows.append(bytes_row(name, stats, mount))
    return rows


def format_table(rows: list[tuple[str, str, str, str, str, str]]) -> str:
    widths = [len(header) for header in HEADERS]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def fmt(row: tuple[str, ...]) -> str:
        cells = []
        for index, cell in enumerate(row):
            if index in RIGHT:
                cells.append(cell.rjust(widths[index]))
            else:
                cells.append(cell.ljust(widths[index]))
        return " ".join(cells).rstrip()

    lines = [fmt(HEADERS), *[fmt(row) for row in rows]]
    return "\n".join(lines) + "\n"


def _run(argv: list[str]) -> str:
    result = subprocess.run(argv, check=False, text=True, capture_output=True)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise SystemExit(detail or f"{argv[0]} exited {result.returncode}")
    return result.stdout


def main() -> None:
    boot = parse_df(_run([DF, "-B1", "-P", "/"]))
    pool = parse_zpool(
        _run([ZPOOL, "list", "-Hp", "-o", "size,alloc,free,cap", POOL])
    )
    pool_mount = _run([ZFS, "get", "-H", "-o", "value", "mountpoint", POOL]).strip()
    disks = []
    for name, mount in mnt_disks(MOUNTS.read_text()):
        disks.append((name, mount, parse_df(_run([DF, "-B1", "-P", mount]))))
    sys.stdout.write(format_table(build_rows(boot, pool, pool_mount, disks)))


if __name__ == "__main__":
    main()
