# Retired

The OLED control board and the Time Machine share are not the live path. The live Pi is [prusa/PRUSA.md](../prusa/PRUSA.md). Mac backups are [bigdata/BIGDATA.md](../bigdata/BIGDATA.md).

## Time Machine share

The share ran on `prusa` from the USB disk labeled `backups`. `prusa/deploy.py` no longer installs it. How the share worked is [TIME_MACHINE.md](TIME_MACHINE.md). That SSD now lives in BIGDATA as scratch.

Files from that setup, in this directory:

- `smb.conf`
- `samba.service`
- `hdparm.conf`
- `wifi-powersave-off.conf`
- `tm_leftover_cleanup.py`
- `fstab` (a full old Pi fstab)
- `history.bash` (first-install scratch; the file says not to run it)
- `NASSetupArticle.pdf` (the superseded article)

## OLED control board

![nas_pi.png](nas_pi.png)

The original front panel: a prototype board with a 0.91" I2C OLED and two push buttons.

## Steps

1. Obtain parts. Raspberry Pi 5, a SATA drive + USB3 adapter, prototype board, headers, buttons, and a 0.91" I2C OLED.
2. The Samba and disk files for that setup are in this directory: `smb.conf`, `samba.service`, `hdparm.conf`, and `fstab`. See also [history.bash](history.bash). They are not the live install.
3. Support the Pi. Print [NAS_spacer.stl](NAS_spacer.stl) so the Pi is not suspended only by the USB cable — or use hot glue.
4. Enable I2C in `sudo raspi-config` → Interface Options.
5. Install [adafruit-circuitpython-ssd1306](https://docs.circuitpython.org/projects/ssd1306/en/latest/).
6. Build the hat. It uses pins 1 through 6 on the Pi header. Eagle files: [nas_control_v1.brd](nas_control_v1.brd), [nas_control_v1.sch](nas_control_v1.sch). Signals: `VCC`, `SDA`, `SCK`, `GPIO4`, `GND`, `GPIO17`:

![nas_control_brd.png](nas_control_brd.png)

Run [disk_status.py](disk_status.py) at boot, for example via crontab:

```bash
@reboot /home/pi/disk_status.py &
```

Left button cycles disk status on the OLED:

```python
oledPrint(f"{total_tb:.2f} TB total")
oledPrint(f"{used_tb:.2f} TB used")
oledPrint(f"{free_tb:.2f} TB free")
oledPrint(f"{percent_used:.1f}% used")
```

Right button reboots:

```python
oledPrint("Rebooting...")
os.system("sudo reboot")
```

(`io_stuff.py` is an unused scratch pad from early bring-up.)
