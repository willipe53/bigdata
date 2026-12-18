# prusa

Pi 5 running OctoPrint and a front panel. The panel is a 1.44" SPI TFT and three softkeys.

The retired OLED hat and the retired Time Machine share are in [archive/RETIRED.md](../archive/RETIRED.md).

## On the machine

- Protoboard: ST7735 1.44" TFT, three momentary softkeys, pin header
- Bring-up script: [tft_button_test.py](tft_button_test.py) (hardware only; not deployed)
- Long-running UI: [prusa-monitor.py](prusa-monitor.py) — Backup | Reset | 3D Print
- Deploy and systemd: [deploy.py](deploy.py), [prusa-monitor.service](prusa-monitor.service)
- OctoPrint installed (`~/oprint`, `octoprint.service`). Connect the printer USB when the printer is idle
- Home icon animations, softkey flash, and a 5 minute backlight idle
- Full 3D Print detail screen (temps / ETA) is not built
- Custom 3D-printed case is not built

## Deploy

From this directory on the operator Mac. SSH to `willipe@prusa` is required. Re-running is safe.

```bash
python3 deploy.py           # panel; restarts prusa-monitor
python3 deploy.py --reboot  # same, then reboot the Pi
```

Deploy installs `python3-lgpio`, refreshes `prusa-monitor`, and restarts that service. It does not install the Time Machine share.

```bash
ssh willipe@prusa
systemctl is-active prusa-monitor
journalctl -u prusa-monitor -f
```

SPI must already be enabled (`raspi-config` → Interface Options → SPI). The venv uses `--system-site-packages` (required for Blinka on Pi 5).

## OctoPrint

Installed under `/home/willipe/oprint`, run by `octoprint.service` on **127.0.0.1:5000**, with **nginx** reverse-proxying port **80** (same idea as OctoPi’s HAProxy).

- UI: [http://prusa.local](http://prusa.local) or [http://prusa](http://prusa) (complete the first-run wizard in the browser)
- **Do not** plug the printer USB into this Pi while a print is already running — wait until idle, then connect USB and pick the serial port in OctoPrint
- User `willipe` is in group `dialout` for serial access

```bash
sudo systemctl status octoprint nginx
journalctl -u octoprint -f
```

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
