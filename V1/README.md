# V1 — OLED NAS control board (retired)

![nas_pi.png](nas_pi.png)

This is the original front-panel design: a small prototype board with a 0.91" I2C OLED and two push buttons. It is **retired** in favor of [V2](../V2/) (TFT + softkeys + OctoPrint). The files here remain for anyone who wants the simpler build.

Shared Time Machine / Samba setup is still documented in the [root README](../README.md) and config files at the repo root.

## Steps

1. Obtain parts. Raspberry Pi 5, a SATA drive + USB3 adapter, prototype board, headers, buttons, and a 0.91" I2C OLED.
2. Set up the Pi / NAS using the Ovechkin article and the root `smb.conf`, `samba.service`, `hdparm.conf`, and `fstab` files. See also [`history.bash`](../history.bash).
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
