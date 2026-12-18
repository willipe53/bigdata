#!/usr/bin/env python3
"""Deploy BIGDATA scripts over SSH.

Copies quiet.py and usage.py, points the quiet alias at the scratch disk
by WWN, and loads the NCT6687D fan driver. Safe to re-run.

DO NOT RUN THIS SCRIPT DIRECTLY -- show it to the developer.

Usage:
    ./bigdata/deploy-bigdata.py
    ./bigdata/deploy-bigdata.py --ssh
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

HOST = "willipe@bigdata"
REMOTE_TMP = "/tmp/bigdata-deploy"
REMOTE_QUIET = "/home/willipe/quiet.py"
REMOTE_USAGE = "/home/willipe/usage.py"
SCRIPT_DIR = Path(__file__).resolve().parent
QUIET_PY = SCRIPT_DIR / "quiet.py"
USAGE_PY = SCRIPT_DIR / "usage.py"
SSH_BASE = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", HOST]

REMOTE_INSTALL = r"""#!/usr/bin/env bash
set -e

QUIET_SRC=/tmp/bigdata-deploy/quiet.py
QUIET_DEST=/home/willipe/quiet.py
USAGE_SRC=/tmp/bigdata-deploy/usage.py
USAGE_DEST=/home/willipe/usage.py
BASHRC=/home/willipe/.bashrc
ALIAS_LINE="alias quiet='/home/willipe/quiet.py'"
USAGE_ALIAS="alias usage='/home/willipe/usage.py'"
BLACKLIST=/etc/modprobe.d/nct6683_blacklist.conf
MODULES_LOAD=/etc/modules-load.d/nct6687.conf
FORCE_CONF=/etc/modprobe.d/nct6687.conf

sudo -v

echo "[1/6] packages"
kver=$(uname -r)
sudo apt-get update
apt_out=$(sudo apt-get install -y dkms "linux-headers-$kver" git build-essential psmisc hdparm)
printf '%s\n' "$apt_out"
if printf '%s\n' "$apt_out" | grep -Eq '[1-9][0-9]* upgraded|[1-9][0-9]* newly installed'; then
    echo "  Updated packages"
else
    echo "  Unchanged packages"
fi

echo "[2/6] scripts"
if cmp -s "$QUIET_SRC" "$QUIET_DEST"; then
    echo "  Unchanged $QUIET_DEST"
else
    cp "$QUIET_SRC" "$QUIET_DEST"
    chmod 755 "$QUIET_DEST"
    echo "  Updated $QUIET_DEST"
fi
if cmp -s "$USAGE_SRC" "$USAGE_DEST"; then
    echo "  Unchanged $USAGE_DEST"
else
    cp "$USAGE_SRC" "$USAGE_DEST"
    chmod 755 "$USAGE_DEST"
    echo "  Updated $USAGE_DEST"
fi

echo "[3/6] alias"
if grep -qx "$ALIAS_LINE" "$BASHRC"; then
    echo "  Unchanged quiet alias"
elif grep -q '^alias quiet=' "$BASHRC"; then
    tmp=$(mktemp)
    grep -v '^alias quiet=' "$BASHRC" > "$tmp" || true
    printf '%s\n' "$ALIAS_LINE" >> "$tmp"
    mv "$tmp" "$BASHRC"
    echo "  Updated quiet alias"
else
    printf '\n%s\n' "$ALIAS_LINE" >> "$BASHRC"
    echo "  Updated quiet alias"
fi
if grep -qx "$USAGE_ALIAS" "$BASHRC"; then
    echo "  Unchanged usage alias"
elif grep -q '^alias usage=' "$BASHRC"; then
    tmp=$(mktemp)
    grep -v '^alias usage=' "$BASHRC" > "$tmp" || true
    printf '%s\n' "$USAGE_ALIAS" >> "$tmp"
    mv "$tmp" "$BASHRC"
    echo "  Updated usage alias"
else
    printf '%s\n' "$USAGE_ALIAS" >> "$BASHRC"
    echo "  Updated usage alias"
fi

echo "[4/6] nct6683 blacklist"
if sudo grep -qx 'blacklist nct6683' "$BLACKLIST" 2>/dev/null; then
    echo "  Unchanged $BLACKLIST"
else
    echo 'blacklist nct6683' | sudo tee "$BLACKLIST" >/dev/null
    echo "  Updated $BLACKLIST"
fi
if lsmod | grep -q '^nct6683 '; then
    sudo rmmod nct6683
    echo "  Updated rmmod nct6683"
else
    echo "  Unchanged nct6683 not loaded"
fi

echo "[5/6] nct6687d"
kver=$(uname -r)
if sudo dkms status | grep -F "$kver" | grep -q 'nct6687d/'; then
    echo "  Unchanged nct6687d $kver"
else
    work=$(mktemp -d)
    git clone --depth 1 https://github.com/Fred78290/nct6687d "$work/nct6687d"
    sudo make -C "$work/nct6687d" dkms/install
    sudo rm -rf "$work"
    echo "  Updated nct6687d $kver"
fi
boot_kver=$(basename "$(readlink -f /vmlinuz)" | sed 's/^vmlinuz-//')
if test "$boot_kver" != "$kver"; then
    if sudo dkms status | grep -F "$boot_kver" | grep -q 'nct6687d/'; then
        echo "  Unchanged nct6687d $boot_kver"
    elif test -d "/lib/modules/$boot_kver/build"; then
        ver=$(sudo dkms status | sed -n 's|^nct6687d/\([^,]*\),.*|\1|p' | head -1)
        sudo dkms install -m nct6687d -v "$ver" -k "$boot_kver"
        echo "  Updated nct6687d $boot_kver"
    else
        echo "  Unchanged nct6687d $boot_kver (no headers)"
    fi
fi
if sudo grep -qx 'nct6687' "$MODULES_LOAD" 2>/dev/null; then
    echo "  Unchanged $MODULES_LOAD"
else
    echo 'nct6687' | sudo tee "$MODULES_LOAD" >/dev/null
    echo "  Updated $MODULES_LOAD"
fi
if test -d /sys/module/nct6687; then
    echo "  Unchanged nct6687 module"
elif sudo modprobe nct6687; then
    echo "  Updated nct6687 module"
else
    if sudo grep -qx 'options nct6687 force=1' "$FORCE_CONF" 2>/dev/null; then
        echo "  Unchanged $FORCE_CONF"
    else
        echo 'options nct6687 force=1' | sudo tee "$FORCE_CONF" >/dev/null
        echo "  Updated $FORCE_CONF"
    fi
    sudo modprobe nct6687
    echo "  Updated nct6687 force=1"
fi

echo "[6/6] check"
sudo dkms status || true
if test -d /sys/module/nct6687; then
    echo "  nct6687 module: present"
else
    echo "  nct6687 module: absent"
fi
count=$(find /sys/class/hwmon -name 'fan*_input' 2>/dev/null | wc -l | tr -d ' ')
echo "  fan inputs: $count"
grep '^alias quiet=' "$BASHRC" || true
grep '^alias usage=' "$BASHRC" || true
"""


def require_key() -> None:
    probe = subprocess.run(
        [*SSH_BASE, "true"],
        capture_output=True,
        text=True,
    )
    if probe.returncode == 0:
        return
    print("Key login to willipe@bigdata failed.", file=sys.stderr)
    print(
        "ssh-copy-id -i ~/.ssh/id_ed25519.pub willipe@bigdata",
        file=sys.stderr,
    )
    raise SystemExit(probe.returncode or 1)


def open_shell() -> None:
    require_key()
    subprocess.run(["ssh", "-t", HOST], check=True)


def deploy() -> None:
    for script in (QUIET_PY, USAGE_PY):
        if not script.is_file() or script.stat().st_size == 0:
            raise SystemExit(f"Refusing to deploy: {script} is missing or empty")
    require_key()

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".sh", delete=False
    ) as handle:
        handle.write(REMOTE_INSTALL)
        local_script = Path(handle.name)

    try:
        print(f"{'=' * 60}")
        print("Deploying to BIGDATA")
        print(f"{'=' * 60}")
        subprocess.run(
            [*SSH_BASE, f"mkdir -p {REMOTE_TMP}"],
            check=True,
        )
        subprocess.run(
            [
                "scp",
                "-o",
                "BatchMode=yes",
                str(QUIET_PY),
                f"{HOST}:{REMOTE_TMP}/quiet.py",
            ],
            check=True,
        )
        subprocess.run(
            [
                "scp",
                "-o",
                "BatchMode=yes",
                str(USAGE_PY),
                f"{HOST}:{REMOTE_TMP}/usage.py",
            ],
            check=True,
        )
        subprocess.run(
            [
                "scp",
                "-o",
                "BatchMode=yes",
                str(local_script),
                f"{HOST}:{REMOTE_TMP}/install.sh",
            ],
            check=True,
        )
        subprocess.run(
            [
                "ssh",
                "-o",
                "BatchMode=yes",
                "-t",
                HOST,
                f"bash {REMOTE_TMP}/install.sh",
            ],
            check=True,
        )
    finally:
        local_script.unlink(missing_ok=True)

    print()
    print("=" * 60)
    print("DEPLOYMENT COMPLETE")
    print("=" * 60)
    print(f"  quiet: {REMOTE_QUIET}")
    print(f"  usage: {REMOTE_USAGE}")
    print("  Re-running this script is safe.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Deploy BIGDATA scripts to willipe@bigdata"
    )
    parser.add_argument(
        "--ssh",
        action="store_true",
        help="Open an SSH shell on BIGDATA",
    )
    args = parser.parse_args()
    if args.ssh:
        open_shell()
        return
    deploy()


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        print(f"\nDeploy failed: {exc}", file=sys.stderr)
        raise SystemExit(exc.returncode) from exc
