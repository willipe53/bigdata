#!/usr/bin/env python3
"""Print used and free space for the boot disk, the tank pool, and /mnt disks.

`df /tank` counts only the root dataset. The tank row uses `zpool`, so Used
includes every dataset and the reservation. A filesystem mounted at
`/mnt/<name>` is listed under that name. `/mnt/scratch` and `/mnt/spinner`
are two of those.

`--status` prints that table, then one line per Mac restic repository:
hostname, last successful snapshot, size, time, and whether a lock is held.
Password files are read from `~/.config/restic/`. The repositories are
readable by `willipe` through ACLs.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

POOL = "tank"
DF = "/usr/bin/df"
ZPOOL = "/usr/sbin/zpool"
ZFS = "/usr/sbin/zfs"
RESTIC = "/usr/local/bin/restic"
MOUNTS = Path("/proc/mounts")
REPOS = ("willipe", "jen")
LOCK_STALE_SECONDS = 30 * 60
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
BACKUP_HEADERS = (
    "Backup",
    "Host",
    "Snapshot",
    "Size",
    "Time",
    "Age",
    "State",
)
BACKUP_RIGHT = {3}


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


def format_table(
    rows: list[tuple[str, ...]],
    headers: tuple[str, ...] = HEADERS,
    right: set[int] = RIGHT,
) -> str:
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def fmt(row: tuple[str, ...]) -> str:
        cells = []
        for index, cell in enumerate(row):
            if index in right:
                cells.append(cell.rjust(widths[index]))
            else:
                cells.append(cell.ljust(widths[index]))
        return " ".join(cells).rstrip()

    lines = [fmt(headers), *[fmt(row) for row in rows]]
    return "\n".join(lines) + "\n"


def parse_restic_time(text: str) -> datetime:
    """Parse a restic timestamp, including nanoseconds."""
    stamp = text.strip()
    if stamp.endswith("Z"):
        stamp = stamp[:-1] + "+00:00"
    if "." in stamp:
        head, rest = stamp.split(".", 1)
        frac = ""
        tz = ""
        for index, char in enumerate(rest):
            if char.isdigit():
                frac += char
            else:
                tz = rest[index:]
                break
        stamp = f"{head}.{(frac + '000000')[:6]}{tz}"
    parsed = datetime.fromisoformat(stamp)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def human_age(seconds: int) -> str:
    if seconds < 0:
        seconds = 0
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    if seconds < 86400:
        return f"{seconds // 3600}h"
    return f"{seconds // 86400}d"


def latest_snapshot(payload: str) -> dict | None:
    """Return the newest snapshot object from `restic snapshots --json`."""
    data = json.loads(payload or "[]")
    if not data:
        return None
    newest = None
    newest_time = None
    for item in data:
        stamp = parse_restic_time(item["time"])
        if newest_time is None or stamp > newest_time:
            newest = item
            newest_time = stamp
    return newest


def parse_lock_ids(payload: str) -> list[str]:
    text = payload.strip()
    if not text:
        return []
    if text.startswith("["):
        data = json.loads(text)
        return [str(item) for item in data]
    return [line.strip() for line in text.splitlines() if line.strip()]


def lock_state(locks: list[dict], now: datetime) -> str:
    if not locks:
        return "idle"
    exclusive = [lock for lock in locks if lock.get("exclusive")]
    chosen = exclusive[0] if exclusive else locks[0]
    host = chosen.get("hostname") or "?"
    stamp = parse_restic_time(chosen["time"])
    age = int((now - stamp).total_seconds())
    kind = "in progress" if exclusive else "shared lock"
    if age > LOCK_STALE_SECONDS:
        kind = "stale lock"
    return f"{kind} ({host})"


def backup_row(
    repo: str,
    snapshot: dict | None,
    locks: list[dict],
    now: datetime,
    error: str = "",
) -> tuple[str, str, str, str, str, str, str]:
    if error:
        return (repo, "-", "-", "-", "-", "-", error)
    state = lock_state(locks, now)
    if snapshot is None:
        return (repo, "-", "-", "-", "-", "-", state if locks else "no snapshot")
    stamp = parse_restic_time(snapshot["time"])
    local = stamp.astimezone()
    age = human_age(int((now - stamp).total_seconds()))
    summary = snapshot.get("summary") or {}
    size_n = summary.get("total_bytes_processed")
    size = human_bytes(int(size_n)) if size_n is not None else "-"
    short_id = snapshot.get("short_id") or str(snapshot.get("id", "-"))[:8]
    host = snapshot.get("hostname") or "-"
    return (
        repo,
        host,
        short_id,
        size,
        local.strftime("%Y-%m-%d %H:%M"),
        age,
        state,
    )


def format_backup_table(rows: list[tuple[str, str, str, str, str, str, str]]) -> str:
    return format_table(rows, BACKUP_HEADERS, BACKUP_RIGHT)


def _run(argv: list[str]) -> str:
    result = subprocess.run(argv, check=False, text=True, capture_output=True)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise SystemExit(detail or f"{argv[0]} exited {result.returncode}")
    return result.stdout


def restic_password_file(repo: str, home: Path | None = None) -> Path:
    """Return a readable restic password file for repo."""
    home = home or Path.home()
    candidates = [
        home / ".config" / "restic" / f"restic-pass-{repo}",
        Path(f"/root/restic-pass-{repo}"),
    ]
    for path in candidates:
        if path.is_file() and os.access(path, os.R_OK):
            return path
    raise SystemExit(f"no readable restic password file for {repo}")


def _restic(repo: str, args: list[str]) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["RESTIC_PASSWORD_FILE"] = str(restic_password_file(repo))
    return subprocess.run(
        [RESTIC, "-r", f"/tank/backups/{repo}", "--no-lock", *args],
        check=False,
        text=True,
        capture_output=True,
        env=env,
    )


def repo_locks(repo: str) -> tuple[list[dict], str]:
    listed = _restic(repo, ["list", "locks"])
    if listed.returncode != 0:
        detail = (listed.stderr or listed.stdout).strip()
        return [], detail or f"list locks exited {listed.returncode}"
    locks = []
    for lock_id in parse_lock_ids(listed.stdout):
        cat = _restic(repo, ["cat", "lock", lock_id])
        if cat.returncode != 0:
            continue
        try:
            locks.append(json.loads(cat.stdout))
        except json.JSONDecodeError:
            continue
    return locks, ""


def repo_status(repo: str, now: datetime) -> tuple[str, str, str, str, str, str, str]:
    snaps = _restic(repo, ["snapshots", "--json"])
    if snaps.returncode != 0:
        detail = (snaps.stderr or snaps.stdout).strip()
        return backup_row(repo, None, [], now, detail or f"snapshots exited {snaps.returncode}")
    try:
        snapshot = latest_snapshot(snaps.stdout)
    except (json.JSONDecodeError, KeyError, ValueError) as exc:
        return backup_row(repo, None, [], now, f"snapshots: {exc}")
    locks, lock_error = repo_locks(repo)
    if lock_error:
        row = backup_row(repo, snapshot, [], now)
        return (*row[:6], lock_error)
    return backup_row(repo, snapshot, locks, now)


def disk_table() -> str:
    boot = parse_df(_run([DF, "-B1", "-P", "/"]))
    pool = parse_zpool(
        _run([ZPOOL, "list", "-Hp", "-o", "size,alloc,free,cap", POOL])
    )
    pool_mount = _run([ZFS, "get", "-H", "-o", "value", "mountpoint", POOL]).strip()
    disks = []
    for name, mount in mnt_disks(MOUNTS.read_text()):
        disks.append((name, mount, parse_df(_run([DF, "-B1", "-P", mount]))))
    return format_table(build_rows(boot, pool, pool_mount, disks))


def main() -> None:
    parser = argparse.ArgumentParser(description="Show disk use on BIGDATA")
    parser.add_argument(
        "--status",
        action="store_true",
        help="Also show the latest snapshot in each Mac restic repository",
    )
    args = parser.parse_args()
    sys.stdout.write(disk_table())
    if not args.status:
        return
    now = datetime.now().astimezone()
    rows = [repo_status(repo, now) for repo in REPOS]
    sys.stdout.write("\n")
    sys.stdout.write(format_backup_table(rows))


if __name__ == "__main__":
    main()
