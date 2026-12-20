#!/usr/bin/env python3
"""Report chassis fan speeds and spin down the spinner disk.

The spinner disk is the HGST identified by WWN, not by sda or sdb.
The disk node is owned by willipe, and hdparm has cap_sys_rawio, so
hdparm does not use sudo.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

WWN = "wwn-0x5000cca25cd2be96"
BY_ID_DIR = Path("/dev/disk/by-id")
SYS_BLOCK = Path("/sys/block")
HWMON_ROOT = Path("/sys/class/hwmon")
SPINNER_MOUNT = "/mnt/spinner"
HDPARM = "/usr/sbin/hdparm"
FUSER = "/usr/bin/fuser"
REPORTED_FANS = ("CPU Fan", "System Fan #2")


def fan_sort_key(path: Path) -> int:
    digits = "".join(ch for ch in path.name if ch.isdigit())
    return int(digits) if digits else 0


def collect_fans(hwmon_root: Path) -> list[tuple[str, str]]:
    """Return (label, rpm) for every fan*_input under hwmon_root."""
    fans: list[tuple[int, str, str]] = []
    if not hwmon_root.is_dir():
        return []
    for hwmon in sorted(hwmon_root.glob("hwmon*")):
        if not hwmon.is_dir():
            continue
        for fan in sorted(hwmon.glob("fan*_input"), key=fan_sort_key):
            rpm = fan.read_text().strip()
            label_path = fan.with_name(fan.name.replace("_input", "_label"))
            if label_path.is_file():
                label = label_path.read_text().strip()
            else:
                label = fan.name.replace("_input", "")
            fans.append((fan_sort_key(fan), label, rpm))
    fans.sort(key=lambda item: item[0])
    return [(label, rpm) for _, label, rpm in fans]


def select_fans(fans: list[tuple[str, str]]) -> list[tuple[str, str]] | None:
    """Keep the two installed fans. None means the driver exposed no fans."""
    if not fans:
        return None
    by_label = dict(fans)
    return [(label, by_label[label]) for label in REPORTED_FANS if label in by_label]


def resolve_spinner(by_id_dir: Path, sys_block: Path) -> tuple[str, str]:
    """Return (kernel name, model) for the spinner WWN."""
    link = by_id_dir / WWN
    kernel = Path(os.readlink(link)).name
    model_path = sys_block / kernel / "device" / "model"
    if model_path.is_file():
        model = model_path.read_text().strip()
    else:
        model = "unknown"
    return kernel, model


def parse_drive_state(hdparm_output: str) -> str:
    for line in hdparm_output.splitlines():
        if "drive state is:" in line:
            return line.split(":", 1)[1].strip()
    return "unknown"


def format_report(
    fans: list[tuple[str, str]] | None,
    kernel: str,
    model: str,
    before: str,
    after: str,
    holders: str | None,
) -> str:
    lines = ["Fans"]
    if fans is None:
        lines.append("  fan driver is not loaded")
    elif not fans:
        lines.append("  CPU Fan and System Fan #2 were not found")
    else:
        for label, rpm in fans:
            lines.append(f"  {label}  {rpm} rpm")
    lines.append("Spinner")
    lines.append(f"  {model}  {kernel}  {WWN}")
    lines.append(f"  before: {before}")
    lines.append("  spindown requested")
    lines.append(f"  after: {after}")
    if after == "active/idle":
        lines.append("  spinner stayed active")
        if holders:
            lines.append(holders.rstrip())
    return "\n".join(lines) + "\n"


def _run(argv: list[str]) -> str:
    result = subprocess.run(argv, check=False, text=True, capture_output=True)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise SystemExit(detail or f"{argv[0]} exited {result.returncode}")
    return result.stdout


def main() -> None:
    kernel, model = resolve_spinner(BY_ID_DIR, SYS_BLOCK)
    device = str(BY_ID_DIR / WWN)
    fans = select_fans(collect_fans(HWMON_ROOT))
    before = parse_drive_state(_run([HDPARM, "-C", device]))
    _run([HDPARM, "-y", device])
    after = parse_drive_state(_run([HDPARM, "-C", device]))
    holders = None
    if after == "active/idle":
        held = subprocess.run(
            [FUSER, "-vm", SPINNER_MOUNT],
            check=False,
            text=True,
            capture_output=True,
        )
        holders = (held.stdout + held.stderr).strip() or None
    sys.stdout.write(
        format_report(fans, kernel, model, before, after, holders)
    )


if __name__ == "__main__":
    main()
