# V2 — TFT panel + OctoPrint (in progress)

V2 turns the Pi 5 into a dual-purpose **Time Machine NAS** and **OctoPrint** server, with a front panel based on a 1.44" SPI TFT and three softkeys.

The older OLED hat and spacer are in [V1](../V1/) (retired). NAS config templates remain at the [repo root](../) (`smb.conf`, `samba.service`, `hdparm.conf`); [deploy.py](deploy.py) installs them.

## Planned / in progress

- [x] Protoboard: ST7735 1.44" TFT + three momentary softkeys + pin header
- [x] Bring-up script: [tft_button_test.py](tft_button_test.py) (hardware only; not deployed)
- [x] Long-running UI: [prusa-monitor.py](prusa-monitor.py) — Backup | Reset | 3D Print
- [x] Deploy + systemd: [deploy.py](deploy.py), [prusa-monitor.service](prusa-monitor.service)
- [x] Time Machine NAS via deploy (existing `LABEL=backups` USB drive)
- [x] OctoPrint installed (`~/oprint`, `octoprint.service`) — connect printer USB when idle
- [x] Home icon animations (RAID LED flicker / printer frame accent) + softkey flash + 5 min backlight idle
- [ ] Full 3D Print detail screen (temps / ETA)
- [ ] Custom 3D-printed case

## Deploy to `prusa`

From this directory on your laptop (SSH to `willipe@prusa` required). **Idempotent** — safe to re-run; does not reformat the disk or reset an existing Samba password.

```bash
python3 deploy.py           # NAS + panel; always restarts prusa-monitor; no reboot
python3 deploy.py --reboot  # same, then reboot the Pi
```

Deploy will:

1. Mount `LABEL=backups` at `/mnt/backups` (append fstab line if missing)
2. Ensure user `keeper`, share path `/mnt/backups/backups`, Samba + Avahi Time Machine configs
3. Prompt for `smbpasswd` **only** if Samba user `keeper` is missing
4. Install/refresh `prusa-monitor` and **always** `systemctl restart prusa-monitor`

```bash
ssh willipe@prusa
findmnt /mnt/backups
systemctl is-active smbd avahi-daemon prusa-monitor
journalctl -u prusa-monitor -f
```

SPI must already be enabled (`raspi-config` → Interface Options → SPI). Deploy installs `python3-lgpio` and uses a venv with `--system-site-packages` (required for Blinka on Pi 5).

## OctoPrint

Installed under `/home/willipe/oprint`, run by `octoprint.service` on **127.0.0.1:5000**, with **nginx** reverse-proxying port **80** (same idea as OctoPi’s HAProxy).

- UI: [http://prusa.local](http://prusa.local) or [http://prusa](http://prusa) (complete the first-run wizard in the browser)
- **Do not** plug the printer USB into this Pi while a print is already running — wait until idle, then connect USB and pick the serial port in OctoPrint
- User `willipe` is in group `dialout` for serial access

```bash
sudo systemctl status octoprint nginx
journalctl -u octoprint -f
```

## Time Machine (Mac)

- Host: `prusa.local` (or `prusa`)
- Share: `backups`
- User: `keeper` (Samba password set on first deploy)
- Advertised size: **3 TB** (`fruit:time machine max size` in [`../smb.conf`](../smb.conf)), not the full 3.6 TB USB disk

In **System Settings → General → Time Machine**, add the disk / connect to the server and select the `backups` share. If you previously used hostname `nas`, select the new destination.

Changing Samba does **not** resize an existing sparsebundle. A 16 TB image (the old default) will keep growing until ext4 fills and Time Machine fails; replace that image rather than hoping it will thin.

The Pi and Mac both use WiFi. A first backup that gets interrupted (panel reboot mid-copy, USB adapter sleep) leaves a `.incomplete` bundle with `VerificationState=2` and you have to start over even though the disk is not full. Full diagnosis and reset: [TIME_MACHINE.md](../TIME_MACHINE.md).

## Display + softkey wiring

MCUDEV-style 1.44" module (`1512 V3.0`), pins `BLK RS RST CS SC DI GND VCC`, plus three buttons.

| Signal | Color | Pi pin | BCM |
|--------|-------|--------|-----|
| LEFT | red | 29 | 5 |
| VCC | brn | 1 | 3V3 |
| GND | blk | 6 | GND |
| DI | wht | 19 | 10 |
| SC | gry | 23 | 11 |
| CS | prp | 24 | 8 |
| RST | blu | 18 | 24 |
| RS | grn | 22 | 25 |
| BLK | yel | 12 | 18 |
| RIGHT | org | 33 | 13 |
| MID | red | 5 | 3 |

Notes:

- Enable **SPI** in `raspi-config`. CS uses hardware **CE0** — do not also claim GPIO 8 as a Blinka `DigitalInOut` (causes `GPIO busy`).
- MID is on **GPIO 3** (physical pin 5, I2C SDA). Leave I2C unused on that bus while the Mid button is wired there.
- Try **3.3V** on VCC first; some modules prefer 5V on VCC only (never on logic lines).

## Bring-up (optional)

On the Pi, before deploying, you can smoke-test hardware:

```bash
sudo raspi-config   # Interface Options → SPI → Enable
pip3 install -r requirements.txt   # or use the deployed venv

python3 tft_button_test.py
```

Press LEFT / MID / RIGHT — the TFT should show the button name.

### Home UI (manual)

```bash
python3 prusa-monitor.py
# or after deploy:
sudo systemctl start prusa-monitor
```

Bottom softkey labels: **Backup** | **Reset** | **3D Print**. Icons for NAS (left) and OctoPrint (right) sit above.

- **Backup** opens capacity / Samba / last-I/O status (Left = back, 30s timeout). NAS icon is a 4-bay RAID stack; activity LEDs flicker green/blue while backup I/O is active (gray when idle).
- **Reset** flashes Mid, shows **Rebooting....** for 3 seconds, then reboots (Mid again cancels).
- **3D Print** is still a placeholder screen; the home icon is a thick printer gantry frame (same size as the NAS stack; white when active, gray when idle).
- Softkey press flashes that column green briefly before the action.
- Backlight blanks after **5 minutes** idle (no softkeys, no backup I/O, no active print); any softkey wakes it.

Optional OctoPrint API key (for future progress UI) — create `/etc/prusa-monitor/octoprint.env` on the Pi (not in git):

```bash
sudo mkdir -p /etc/prusa-monitor
echo 'OCTOPRINT_API_KEY=your_key_here' | sudo tee /etc/prusa-monitor/octoprint.env
sudo chmod 600 /etc/prusa-monitor/octoprint.env
sudo systemctl restart prusa-monitor
```

Create the key in OctoPrint → Settings → API.
