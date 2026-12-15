# pi_nas

Raspberry Pi 5 used as a local Time Machine backup server (and, in V2, an OctoPrint host for a Prusa MK3+).

Setup of the Samba / Time Machine side started from [Using a Raspberry Pi for Time Machine](NASSetupArticle.pdf) by Oleg Ovechkin. That article is historical. Live fruit settings in [`smb.conf`](smb.conf) supersede it — especially `fruit:time machine max size = 3T`, which is what makes Time Machine thin old snapshots before the 3.6 TB USB disk fills. When backups stop, use the [Time Machine runbook](TIME_MACHINE.md).

Objective was to have a simple small NAS server for local Mac backups using Time Machine.

Shared NAS config templates live at the repo root (`smb.conf`, `samba.service`, `fstab`, `hdparm.conf`, and notes in `history.bash`). Front-panel hardware and UI are versioned below. **Live install path:** [`V2/deploy.py`](V2/deploy.py).

## Versions

| Version | Status | What it is |
|---------|--------|------------|
| **[V1](V1/)** | Retired / reference | Simple OLED + two-button control board and spacer |
| **[V2](V2/)** | In progress | OctoPrint + 1.44" TFT + three softkeys + new printed case |

### V1 — OLED control board (retired)

The original build: a prototype “hat” with a 0.91" I2C OLED and two buttons for disk status and reboot, plus a printed [NAS spacer](V1/NAS_spacer.stl).

If you want the simpler design, see **[V1/README.md](V1/README.md)** for parts, Eagle files, and `disk_status.py`. Those files remain in the repo for reference but are not the active path forward.

### V2 — TFT panel + OctoPrint (current)

V2 keeps the Time Machine NAS role and adds:

- **OctoPrint** on the same Pi 5 (USB to the Prusa MK3+)
- **1.44" SPI TFT** (ST7735) with three momentary **softkeys** under the screen
- A **new 3D-printed case** (still to come) for the Pi, drive, display, and buttons
- A softkey UI: home screen with printer + disk icons (animated when active), detail status screens, idle timeout back to home

Hardware bring-up: [V2/tft_button_test.py](V2/tft_button_test.py). Panel + NAS deploy: [V2/deploy.py](V2/deploy.py) / [V2/prusa-monitor.py](V2/prusa-monitor.py).

## Quick start (NAS / Time Machine + panel)

1. Flash 64-bit Raspberry Pi OS on a Pi 5; set hostname (e.g. `prusa`) and SSH.
2. Plug in the existing USB drive labeled **`backups`**. **Do not reformat** it.
3. From this repo on your laptop:

```bash
python3 V2/deploy.py           # idempotent NAS + panel; restarts prusa-monitor
python3 V2/deploy.py --reboot  # same, then reboot the Pi
```

4. On first run, set the Samba password for user **`keeper`** when prompted.
5. On your Mac: Time Machine → connect to `prusa.local`, share **`backups`**, user **`keeper`**.

Config templates (`smb.conf`, Avahi `samba.service`, `hdparm.conf`) are installed by deploy from the repo root. Only the `LABEL=backups` fstab line is appended — the whole system fstab is never replaced.

## Time Machine

| | |
| --- | --- |
| Host | `prusa.local` / `prusa` |
| Share | `backups` |
| User | `keeper` |
| Path on the Pi | `/mnt/backups/backups` |
| Advertised cap | **3 TB** (`fruit:time machine max size = 3T` in [`smb.conf`](smb.conf)) |

The USB disk is about 3.6 TB. The 3 TB cap leaves ext4 headroom and is what tells Time Machine to delete old snapshots before the filesystem is exhausted. A new sparsebundle must be created after this setting changes; an existing 16 TB image will not shrink.

The Pi and Mac both use WiFi. A reboot mid-copy is enough for Time Machine to mark a new backup unfit even with terabytes free. Diagnose and reset steps: [TIME_MACHINE.md](TIME_MACHINE.md).
