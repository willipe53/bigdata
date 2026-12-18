#!/usr/bin/env python3
"""Deploy the prusa-monitor panel to the Pi 5 over SSH.

Idempotent: safe to re-run. Does not install the Time Machine share.

Usage:
  python3 deploy.py           # panel; restart prusa-monitor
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

PANEL_FILES = [
    "prusa-monitor.py",
    "requirements.txt",
    "prusa-monitor.service",
]

REPO_DIR = Path(__file__).resolve().parent


def remote_setup_script(*, reboot: bool) -> str:
    reboot_flag = "1" if reboot else "0"
    return f"""\
#!/usr/bin/env bash
set -e

PRUSA_DEPLOY_REBOOT={reboot_flag}
REMOTE_TMP={REMOTE_TMP}
INSTALL_DIR={INSTALL_DIR}

echo "[2/4] Installing prusa-monitor app..."
sudo apt-get update -qq
sudo apt-get install -y -qq python3-lgpio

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
echo "[3/4] Installing and restarting prusa-monitor.service..."
sudo cp "$REMOTE_TMP/prusa-monitor.service" /etc/systemd/system/prusa-monitor.service
sudo systemctl daemon-reload
sudo systemctl enable prusa-monitor.service
sudo systemctl restart prusa-monitor.service

rm -rf "$REMOTE_TMP"

echo ""
echo "=== Deploy complete ==="
sudo systemctl status prusa-monitor.service --no-pager || true
echo ""
echo "Logs: journalctl -u prusa-monitor -f"

if [ "$PRUSA_DEPLOY_REBOOT" = "1" ]; then
    echo ""
    echo "[4/4] Rebooting (--reboot)..."
    sudo reboot
else
    echo ""
    echo "[4/4] Skipping reboot (pass --reboot to reboot the Pi)."
fi
"""


def run(cmd: str, **kwargs) -> None:
    print(f"  $ {cmd}")
    subprocess.run(cmd, shell=True, check=True, **kwargs)


def main() -> None:
    parser = argparse.ArgumentParser(description="Deploy prusa-monitor to prusa")
    parser.add_argument(
        "--reboot",
        action="store_true",
        help="Reboot the Pi after a successful deploy (default: only restart prusa-monitor)",
    )
    args = parser.parse_args()

    print("=== Prusa — deploy (panel) ===\n")
    if args.reboot:
        print("Mode: restart prusa-monitor, then reboot\n")
    else:
        print("Mode: restart prusa-monitor, no reboot (use --reboot to reboot)\n")

    for name in PANEL_FILES:
        path = REPO_DIR / name
        if not path.is_file() or path.stat().st_size == 0:
            raise SystemExit(f"Refusing to deploy: {path} is missing or empty")

    setup_script = Path(tempfile.mktemp(suffix=".sh"))
    setup_script.write_text(remote_setup_script(reboot=args.reboot))

    try:
        print("[1/4] Copying files to Pi...")
        run(f"ssh {PI} 'mkdir -p {REMOTE_TMP}'")
        panel = " ".join(str(REPO_DIR / f) for f in PANEL_FILES)
        run(f"scp {panel} {setup_script} {PI}:{REMOTE_TMP}/")

        print()
        remote_script = f"{REMOTE_TMP}/{setup_script.name}"
        result = subprocess.run(["ssh", "-t", PI, f"bash {remote_script}"])
        # reboot drops SSH (often 255); treat as success when --reboot
        if args.reboot and result.returncode in (0, 255):
            print("\nPi is rebooting. After it comes back:")
            print("  ssh willipe@prusa 'systemctl status prusa-monitor'")
            return
        if result.returncode != 0:
            raise subprocess.CalledProcessError(result.returncode, "ssh")
        print("\nDone. Check:")
        print("  ssh willipe@prusa 'systemctl is-active prusa-monitor'")
    finally:
        setup_script.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        print(f"\nDeploy failed: {e}", file=sys.stderr)
        sys.exit(1)
