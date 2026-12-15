#!/usr/bin/env python3
"""Deploy Time Machine NAS + prusa-monitor panel to the Pi 5 over SSH.

Idempotent: safe to re-run. Does not reformat the backup drive or reset
an existing Samba password.

Usage:
  python3 deploy.py           # NAS + panel; restart prusa-monitor
  python3 deploy.py --reboot  # same, then reboot the Pi
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

PI = "willipe@prusa"
REMOTE_TMP = "/tmp/prusa-monitor"
INSTALL_DIR = "/opt/prusa-monitor"
FSTAB_LINE = "LABEL=backups /mnt/backups ext4 noexec,nodev,noatime,nodiratime 0 0"

PANEL_FILES = [
    "prusa-monitor.py",
    "requirements.txt",
    "prusa-monitor.service",
]

# Repo-root NAS configs (sibling of V2/)
NAS_FILES = [
    "smb.conf",
    "samba.service",
    "hdparm.conf",
    "wifi-powersave-off.conf",
]

REPO_DIR = Path(__file__).resolve().parent
ROOT_DIR = REPO_DIR.parent


def remote_setup_script(*, reboot: bool) -> str:
    reboot_flag = "1" if reboot else "0"
    return f"""\
#!/usr/bin/env bash
set -e

PRUSA_DEPLOY_REBOOT={reboot_flag}
REMOTE_TMP={REMOTE_TMP}
INSTALL_DIR={INSTALL_DIR}
FSTAB_LINE={FSTAB_LINE!r}

install_if_changed() {{
    local src="$1" dest="$2"
    if sudo cmp -s "$src" "$dest" 2>/dev/null; then
        echo "  Unchanged $dest"
        return 1
    fi
    sudo mkdir -p "$(dirname "$dest")"
    sudo cp "$src" "$dest"
    echo "  Updated $dest"
    return 0
}}

echo "[2/5] Time Machine NAS (idempotent)..."
sudo apt-get update -qq
sudo apt-get install -y -qq samba avahi-daemon hdparm python3-lgpio

sudo mkdir -p /mnt/backups
if ! grep -qE '^[[:space:]]*LABEL=backups[[:space:]]' /etc/fstab; then
    echo "  Appending LABEL=backups to /etc/fstab"
    echo "$FSTAB_LINE" | sudo tee -a /etc/fstab >/dev/null
else
    echo "  fstab already has LABEL=backups"
fi
sudo mount -a
if ! findmnt -n /mnt/backups >/dev/null 2>&1; then
    echo "ERROR: /mnt/backups did not mount (is the USB drive labeled backups plugged in?)" >&2
    lsblk -o NAME,SIZE,LABEL,FSTYPE,MOUNTPOINT >&2 || true
    exit 1
fi
echo "  Mounted /mnt/backups"

if ! id keeper >/dev/null 2>&1; then
    echo "  Creating user keeper"
    sudo adduser --disabled-password --gecos "" keeper
else
    echo "  User keeper already exists"
fi
sudo mkdir -p /mnt/backups/backups
sudo chown -R keeper: /mnt/backups

install_if_changed "$REMOTE_TMP/smb.conf" /etc/samba/smb.conf || true
install_if_changed "$REMOTE_TMP/samba.service" /etc/avahi/services/samba.service || true
install_if_changed "$REMOTE_TMP/hdparm.conf" /etc/hdparm.conf || true
sudo mkdir -p /etc/NetworkManager/conf.d
install_if_changed "$REMOTE_TMP/wifi-powersave-off.conf" /etc/NetworkManager/conf.d/wifi-powersave-off.conf || true
sudo iw dev wlan0 set power_save off 2>/dev/null || true

if sudo pdbedit -L 2>/dev/null | grep -q '^keeper:'; then
    echo "  Samba user keeper already present (password unchanged)"
else
    echo "  Setting Samba password for keeper (interactive)..."
    sudo smbpasswd -a keeper
fi

sudo systemctl enable --now smbd nmbd avahi-daemon
sudo systemctl reload smbd 2>/dev/null || sudo systemctl restart smbd
sudo systemctl restart avahi-daemon
echo "  Samba / Avahi active"

echo ""
echo "[3/5] Installing prusa-monitor app..."
# Clear any leftover mask before installing the unit (symlink -> /dev/null).
sudo systemctl unmask prusa-monitor.service 2>/dev/null || true
sudo rm -f /etc/systemd/system/prusa-monitor.service

sudo mkdir -p "$INSTALL_DIR"
sudo cp "$REMOTE_TMP/prusa-monitor.py" "$REMOTE_TMP/requirements.txt" "$INSTALL_DIR"/
if [ ! -s "$INSTALL_DIR/prusa-monitor.py" ] || [ ! -s "$INSTALL_DIR/requirements.txt" ]; then
    echo "ERROR: app files in $INSTALL_DIR are missing or empty after copy" >&2
    ls -la "$REMOTE_TMP" "$INSTALL_DIR" >&2 || true
    exit 1
fi

if [ ! -s "$INSTALL_DIR/venv/bin/pip" ] || [ ! -s "$INSTALL_DIR/venv/bin/python" ]; then
    echo "  Recreating Python venv (missing or corrupt)..."
    sudo rm -rf "$INSTALL_DIR/venv"
    sudo python3 -m venv --system-site-packages "$INSTALL_DIR/venv"
fi
echo "  Installing pip packages..."
sudo "$INSTALL_DIR/venv/bin/pip" install --quiet -r "$INSTALL_DIR/requirements.txt"
if ! sudo "$INSTALL_DIR/venv/bin/python" -c "import lgpio, board; board.D5"; then
    echo "  Venv/Blinka import failed; recreating venv..."
    sudo rm -rf "$INSTALL_DIR/venv"
    sudo python3 -m venv --system-site-packages "$INSTALL_DIR/venv"
    sudo "$INSTALL_DIR/venv/bin/pip" install --quiet -r "$INSTALL_DIR/requirements.txt"
fi
sudo "$INSTALL_DIR/venv/bin/python" -c "import lgpio, board; board.D5" \\
    || {{ echo "ERROR: lgpio/Blinka import failed after reinstall" >&2; exit 1; }}

echo ""
echo "[4/5] Installing and restarting prusa-monitor.service..."
sudo cp "$REMOTE_TMP/prusa-monitor.service" /etc/systemd/system/prusa-monitor.service
sudo systemctl daemon-reload
sudo systemctl enable prusa-monitor.service
sudo systemctl restart prusa-monitor.service

rm -rf "$REMOTE_TMP"

echo ""
echo "=== Deploy complete ==="
sudo systemctl status prusa-monitor.service --no-pager || true
echo ""
echo "NAS: mount=$(findmnt -n -o SOURCE /mnt/backups)  smbd=$(systemctl is-active smbd)  avahi=$(systemctl is-active avahi-daemon)"
echo "Logs: journalctl -u prusa-monitor -f"

if [ "$PRUSA_DEPLOY_REBOOT" = "1" ]; then
    echo ""
    echo "[5/5] Rebooting (--reboot)..."
    sudo reboot
else
    echo ""
    echo "[5/5] Skipping reboot (pass --reboot to reboot the Pi)."
fi
"""


def run(cmd: str, **kwargs) -> None:
    print(f"  $ {cmd}")
    subprocess.run(cmd, shell=True, check=True, **kwargs)


def main() -> None:
    parser = argparse.ArgumentParser(description="Deploy NAS + prusa-monitor to prusa")
    parser.add_argument(
        "--reboot",
        action="store_true",
        help="Reboot the Pi after a successful deploy (default: only restart prusa-monitor)",
    )
    args = parser.parse_args()

    print("=== Prusa — deploy (NAS + panel) ===\n")
    if args.reboot:
        print("Mode: restart prusa-monitor, then reboot\n")
    else:
        print("Mode: restart prusa-monitor, no reboot (use --reboot to reboot)\n")

    for name in PANEL_FILES:
        path = REPO_DIR / name
        if not path.is_file() or path.stat().st_size == 0:
            raise SystemExit(f"Refusing to deploy: {path} is missing or empty")
    for name in NAS_FILES:
        path = ROOT_DIR / name
        if not path.is_file() or path.stat().st_size == 0:
            raise SystemExit(f"Refusing to deploy: {path} is missing or empty")

    setup_script = Path(tempfile.mktemp(suffix=".sh"))
    setup_script.write_text(remote_setup_script(reboot=args.reboot))

    try:
        print("[1/5] Copying files to Pi...")
        run(f"ssh {PI} 'mkdir -p {REMOTE_TMP}'")
        panel = " ".join(str(REPO_DIR / f) for f in PANEL_FILES)
        nas = " ".join(str(ROOT_DIR / f) for f in NAS_FILES)
        run(f"scp {panel} {nas} {setup_script} {PI}:{REMOTE_TMP}/")

        print()
        remote_script = f"{REMOTE_TMP}/{setup_script.name}"
        result = subprocess.run(["ssh", "-t", PI, f"bash {remote_script}"])
        # reboot drops SSH (often 255); treat as success when --reboot
        if args.reboot and result.returncode in (0, 255):
            print("\nPi is rebooting. After it comes back:")
            print("  ssh willipe@prusa 'systemctl status prusa-monitor smbd'")
            return
        if result.returncode != 0:
            raise subprocess.CalledProcessError(result.returncode, "ssh")
        print("\nDone. Check:")
        print("  ssh willipe@prusa 'findmnt /mnt/backups; systemctl is-active smbd avahi-daemon prusa-monitor'")
    finally:
        setup_script.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        print(f"\nDeploy failed: {e}", file=sys.stderr)
        sys.exit(1)
