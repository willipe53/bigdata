#!/usr/bin/env python3
"""
prusa-monitor — long-running TFT UI service for the Pi 5 front panel.

Softkeys (bottom row labels):
  LEFT  → Backup
  MID   → Reset
  RIGHT → 3D Print

Wiring (BCM): LEFT=5  MID=3  RIGHT=13
  DI=10  SC=11  CS=CE0  RST=24  RS=25  BLK=18

Run under systemd via prusa-monitor.service, or manually:
  python3 prusa-monitor.py

Optional OctoPrint API key:
  /etc/prusa-monitor/octoprint.env  →  OCTOPRINT_API_KEY=...
"""

from __future__ import annotations

import json
import os
import plistlib
import random
import subprocess
import time
import urllib.error
import urllib.request

import board
import digitalio
import psutil
from adafruit_rgb_display import st7735
from PIL import Image, ImageDraw, ImageFont

BTN_PINS = {
    "LEFT": board.D5,
    "MID": board.D3,
    "RIGHT": board.D13,
}
BTN_INDEX = {"LEFT": 0, "MID": 1, "RIGHT": 2}

DC = board.D25
RST = board.D24
BLK = board.D18

PANEL_W = 128
PANEL_H = 128
ROTATION = 270
DEBOUNCE_S = 0.3
DETAIL_TIMEOUT_S = 30.0
SOFTKEY_FLASH_S = 0.18
BACKUP_MOUNT = "/mnt/backups"
BACKUP_SHARE = "/mnt/backups/backups"
IO_ACTIVE_WINDOW_S = 5.0
BACKLIGHT_IDLE_S = 300.0  # 5 minutes
HOME_FPS_ACTIVE = 0.125  # ~8 FPS
HOME_FPS_IDLE = 1.0
OCTOPRINT_POLL_S = 2.0
OCTOPRINT_URL = "http://127.0.0.1:5000/api/job"
OCTOPRINT_ENV = "/etc/prusa-monitor/octoprint.env"

# Layout
SOFTKEY_H = 14
BG = (0, 0, 0)
FG = (220, 220, 220)
DIM = (90, 90, 90)
OK = (80, 200, 100)
BAD = (220, 80, 80)
SOFTKEY_BG = (20, 20, 24)
SOFTKEY_LINE = (50, 50, 55)
SOFTKEY_FLASH = OK
BAR_FILL = (80, 180, 255)
BAR_BG = (40, 40, 45)
LED_GREEN = OK
# Panel path swaps R/B (bgr=True): pass red-orange so the LED reads blue on-screen.
LED_BLUE = (255, 60, 20)
# Panel path swaps R/B: pass blue-ish so the cup reads orange on-screen.
CUP_ORANGE = (60, 160, 255)
RAID_DRIVES = 4

HOME_LABELS = ("Backup", "Reset", "3D Print")


def make_buttons() -> dict[str, digitalio.DigitalInOut]:
    buttons = {}
    for name, pin in BTN_PINS.items():
        btn = digitalio.DigitalInOut(pin)
        btn.direction = digitalio.Direction.INPUT
        btn.pull = digitalio.Pull.UP
        buttons[name] = btn
    return buttons


def make_display():
    backlight = digitalio.DigitalInOut(BLK)
    backlight.direction = digitalio.Direction.OUTPUT
    backlight.value = True

    spi = board.SPI()
    dc = digitalio.DigitalInOut(DC)
    rst = digitalio.DigitalInOut(RST)
    display = st7735.ST7735R(
        spi,
        rotation=ROTATION,
        width=PANEL_W,
        height=PANEL_H,
        x_offset=2,
        y_offset=1,
        cs=None,
        dc=dc,
        rst=rst,
        baudrate=24_000_000,
        bgr=True,
    )
    return display, backlight


def font() -> ImageFont.ImageFont:
    return ImageFont.load_default()


def text_size(draw: ImageDraw.ImageDraw, text: str, fnt) -> tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=fnt)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def draw_softkeys(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    labels: tuple[str, str, str],
    highlight: int | None = None,
) -> None:
    top = h - SOFTKEY_H
    draw.rectangle((0, top, w, h), fill=SOFTKEY_BG)
    draw.line((0, top, w, top), fill=SOFTKEY_LINE)
    col_w = w // 3
    fnt = font()
    for i, label in enumerate(labels):
        x0 = i * col_w
        x1 = w if i == 2 else (i + 1) * col_w
        if highlight == i:
            draw.rectangle((x0, top + 1, x1, h), fill=SOFTKEY_FLASH)
        tw, th = text_size(draw, label, fnt)
        x = x0 + (col_w - tw) // 2
        y = top + (SOFTKEY_H - th) // 2
        draw.text((x, y), label, font=fnt, fill=FG if highlight != i else BG)
        if i > 0:
            draw.line((i * col_w, top + 2, i * col_w, h - 2), fill=SOFTKEY_LINE)


def _raid_led_color(drive: int, frame: int, active: bool) -> tuple[int, int, int]:
    """Per-drive activity LED: black when idle/off; green/blue flicker when backing up."""
    if not active:
        return BG
    # Hold each drive's state for a couple of frames; stagger with drive index.
    rng = random.Random((frame // 2) * 1009 + drive * 7919)
    if rng.random() < 0.35:
        return BG  # briefly off
    return LED_GREEN if rng.random() < 0.5 else LED_BLUE


def draw_hdd_icon(draw: ImageDraw.ImageDraw, cx: int, cy: int, active: bool = False, frame: int = 0) -> None:
    """RAID-style stack of drive bays; activity LEDs flicker green/blue when backing up."""
    color = FG if active else DIM
    bay_h = 12  # 50% taller than the original 8px bays
    gap = 1
    stack_h = RAID_DRIVES * bay_h + (RAID_DRIVES - 1) * gap
    top = cy - stack_h // 2
    left, right = cx - 24, cx + 24

    for i in range(RAID_DRIVES):
        y0 = top + i * (bay_h + gap)
        y1 = y0 + bay_h - 1
        # Drive sled
        draw.rounded_rectangle((left, y0, right, y1), radius=1, outline=color, width=1)
        # Faceplate detail line (stops short of the LED)
        mid_y = (y0 + y1) // 2
        draw.line((left + 3, mid_y, right - 10, mid_y), fill=SOFTKEY_LINE)
        # Activity LED inside the bay, right side
        led = _raid_led_color(i, frame, active)
        led_r = 2  # ~25% smaller than the prior 3px radius
        led_cx = right - 5
        draw.ellipse((led_cx - led_r, mid_y - led_r, led_cx + led_r, mid_y + led_r), fill=led)


def draw_printer_icon(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    *,
    active: bool = False,
    frame: int = 0,
    progress: float = 0.0,
) -> None:
    """Printer gantry frame matching the NAS icon footprint (48x51)."""
    del frame, progress  # reserved for future print animation
    color = FG if active else DIM
    # Same outer box as RAID stack: cx±24, ~51px tall
    left, right = cx - 24, cx + 24
    top, bottom = cy - 25, cy + 25
    frame_w = 6  # 3x the previous outline width of 2
    inner_l = left + frame_w
    inner_t = top + frame_w

    # Thick frame via outer fill + inner punch (outline width clips oddly at 6px)
    draw.rectangle((left, top, right, bottom), fill=color)
    draw.rectangle((inner_l, inner_t, right - frame_w, bottom - frame_w), fill=BG)

    # Print head — isosceles triangle, tip down, top-left inside the frame
    head_w, head_h = 5, 5
    hx0 = inner_l + 2
    hy0 = inner_t + 2
    head_bottom = hy0 + head_h
    draw.polygon(
        [
            (hx0, hy0),
            (hx0 + head_w, hy0),
            (hx0 + head_w // 2, head_bottom),
        ],
        fill=FG,
    )

    # Print bed
    bed_h = 4
    inset = frame_w + 2
    bed_top = bottom - inset - bed_h
    bed_bottom = bottom - inset
    draw.rectangle(
        (left + inset, bed_top, right - inset, bed_bottom),
        fill=color,
    )

    # Coffee cup on the bed: 1px black gap above platter; top at/below print-head tip
    cup_bottom = bed_top - 2  # bed_top - 1 is the black gap pixel
    cup_h = min(14, cup_bottom - head_bottom)
    cup_top = cup_bottom - cup_h + 1
    if cup_h > 2:
        rim_half = 7
        base_half = 5
        draw.polygon(
            [
                (cx - rim_half, cup_top),
                (cx + rim_half, cup_top),
                (cx + base_half, cup_bottom),
                (cx - base_half, cup_bottom),
            ],
            fill=CUP_ORANGE,
        )
        # Handle
        draw.arc(
            (cx + rim_half - 2, cup_top + 2, cx + rim_half + 5, cup_bottom - 1),
            start=270,
            end=90,
            fill=CUP_ORANGE,
            width=2,
        )


def backups_mounted() -> bool:
    return os.path.ismount(BACKUP_MOUNT)


def samba_ok() -> bool:
    try:
        return subprocess.run(
            ["systemctl", "is-active", "--quiet", "smbd"],
            check=False,
        ).returncode == 0
    except OSError:
        return False


def time_machine_status() -> tuple[str, tuple[int, int, int]]:
    """Sparsebundle health for the Backup detail screen."""
    share = BACKUP_SHARE
    if not os.path.isdir(share):
        return ("--", DIM)
    failed = False
    incomplete = False
    has_bundle = False
    try:
        for name in os.listdir(share):
            path = os.path.join(share, name)
            if name.endswith(".incomplete"):
                incomplete = True
            if name.endswith(".sparsebundle") or name.endswith(".backupbundle"):
                has_bundle = True
            mid = os.path.join(path, "com.apple.TimeMachine.MachineID.plist")
            if not os.path.isfile(mid):
                continue
            try:
                with open(mid, "rb") as fh:
                    data = plistlib.load(fh)
                if int(data.get("VerificationState", 0)) == 2:
                    failed = True
            except (OSError, ValueError, plistlib.InvalidFileException, TypeError):
                continue
    except OSError:
        return ("--", DIM)
    if failed:
        return ("unfit", BAD)
    if incomplete:
        return ("partial", BAD)
    if has_bundle:
        return ("ok", OK)
    return ("none", DIM)


def backup_disk_names() -> list[str]:
    names: list[str] = []
    for part in psutil.disk_partitions(all=True):
        if part.mountpoint != BACKUP_MOUNT:
            continue
        base = os.path.basename(part.device)
        names.append(base)
        parent = base.rstrip("0123456789")
        if parent and parent != base:
            names.append(parent)
    return names


class BackupIoTracker:
    def __init__(self) -> None:
        self._prev: tuple[int, int] | None = None
        self.last_io_at: float | None = None

    def _counters(self) -> tuple[int, int] | None:
        names = backup_disk_names()
        if not names:
            return None
        per = psutil.disk_io_counters(perdisk=True) or {}
        r = w = 0
        found = False
        for name in names:
            c = per.get(name)
            if c is None:
                continue
            found = True
            r += c.read_bytes
            w += c.write_bytes
        return (r, w) if found else None

    def poll(self, now: float) -> bool:
        cur = self._counters()
        if cur is None:
            self._prev = None
            return False
        active = False
        if self._prev is not None:
            if cur[0] - self._prev[0] > 0 or cur[1] - self._prev[1] > 0:
                self.last_io_at = now
                active = True
        self._prev = cur
        return active

    def recently_active(self, now: float) -> bool:
        if self.last_io_at is None:
            return False
        return (now - self.last_io_at) < IO_ACTIVE_WINDOW_S

    def last_io_label(self, now: float) -> str:
        if self.last_io_at is None:
            return "Last I/O: never"
        ago = int(now - self.last_io_at)
        if ago < 1:
            return "Last I/O: now"
        if ago < 60:
            return f"Last I/O: {ago}s ago"
        if ago < 3600:
            return f"Last I/O: {ago // 60}m ago"
        return f"Last I/O: {ago // 3600}h ago"


def load_octoprint_api_key() -> str | None:
    try:
        with open(OCTOPRINT_ENV, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("OCTOPRINT_API_KEY="):
                    key = line.split("=", 1)[1].strip().strip('"').strip("'")
                    return key or None
    except OSError:
        return None
    return None


class OctoPrintStatus:
    """Poll /api/job for print_active + progress."""

    def __init__(self) -> None:
        self.api_key = load_octoprint_api_key()
        self.print_active = False
        self.progress = 0.0
        self._last_poll = 0.0

    def poll(self, now: float) -> None:
        if not self.api_key:
            self.print_active = False
            self.progress = 0.0
            return
        if now - self._last_poll < OCTOPRINT_POLL_S:
            return
        self._last_poll = now
        try:
            req = urllib.request.Request(
                OCTOPRINT_URL,
                headers={"X-Api-Key": self.api_key},
            )
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                data = json.loads(resp.read().decode())
            state = (data.get("state") or "").lower()
            self.print_active = state in ("printing", "pausing", "paused", "resuming")
            comp = (data.get("progress") or {}).get("completion")
            if comp is None:
                self.progress = 0.0
            else:
                self.progress = max(0.0, min(1.0, float(comp) / 100.0))
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, OSError):
            # Keep last known values on transient errors
            pass


def render_home(
    w: int,
    h: int,
    *,
    backup_active: bool = False,
    print_active: bool = False,
    print_progress: float = 0.0,
    anim_frame: int = 0,
    softkey_highlight: int | None = None,
) -> Image.Image:
    image = Image.new("RGB", (w, h), BG)
    draw = ImageDraw.Draw(image)

    content_h = h - SOFTKEY_H
    left_cx = w // 4
    right_cx = (3 * w) // 4
    icon_cy = content_h // 2 - 4

    draw.line((w // 2, 8, w // 2, content_h - 8), fill=SOFTKEY_LINE)

    draw_hdd_icon(draw, left_cx, icon_cy, active=backup_active, frame=anim_frame)
    draw_printer_icon(
        draw,
        right_cx,
        icon_cy,
        active=print_active,
        frame=anim_frame,
        progress=print_progress,
    )

    fnt = font()
    for label, cx, active in (("NAS", left_cx, backup_active), ("OctoPrint", right_cx, print_active)):
        tw, th = text_size(draw, label, fnt)
        draw.text((cx - tw // 2, icon_cy + 30), label, font=fnt, fill=FG if active else DIM)

    draw_softkeys(draw, w, h, HOME_LABELS, highlight=softkey_highlight)
    return image


def render_message(
    w: int,
    h: int,
    title: str,
    lines: list[str],
    labels: tuple[str, str, str],
    softkey_highlight: int | None = None,
) -> Image.Image:
    image = Image.new("RGB", (w, h), BG)
    draw = ImageDraw.Draw(image)
    fnt = font()
    tw, th = text_size(draw, title, fnt)
    draw.text(((w - tw) // 2, 8), title, font=fnt, fill=FG)
    y = 28
    for line in lines:
        draw.text((6, y), line, font=fnt, fill=DIM)
        y += 12
    draw_softkeys(draw, w, h, labels, highlight=softkey_highlight)
    return image


def render_centered(w: int, h: int, text: str) -> Image.Image:
    image = Image.new("RGB", (w, h), BG)
    draw = ImageDraw.Draw(image)
    fnt = font()
    tw, th = text_size(draw, text, fnt)
    draw.text(((w - tw) // 2, (h - th) // 2), text, font=fnt, fill=FG)
    return image


def render_backup(
    w: int,
    h: int,
    io: BackupIoTracker,
    now: float,
    softkey_highlight: int | None = None,
) -> Image.Image:
    image = Image.new("RGB", (w, h), BG)
    draw = ImageDraw.Draw(image)
    fnt = font()

    title = "Backup"
    tw, th = text_size(draw, title, fnt)
    draw.text(((w - tw) // 2, 4), title, font=fnt, fill=FG)

    y = 18
    mounted = backups_mounted()
    if mounted:
        usage = psutil.disk_usage(BACKUP_MOUNT)
        total_tb = usage.total / (1024**4)
        used_tb = usage.used / (1024**4)
        free_tb = usage.free / (1024**4)
        pct = usage.percent

        draw.text((6, y), f"{total_tb:.2f} TB  {pct:.0f}%", font=fnt, fill=FG)
        y += 12

        bar_x, bar_w, bar_h = 6, w - 12, 8
        draw.rectangle((bar_x, y, bar_x + bar_w, y + bar_h), fill=BAR_BG, outline=DIM)
        fill_w = max(0, min(bar_w, int(bar_w * pct / 100.0)))
        if fill_w > 0:
            draw.rectangle((bar_x, y, bar_x + fill_w, y + bar_h), fill=BAR_FILL)
        y += bar_h + 4

        draw.text((6, y), f"Used {used_tb:.1f}  Free {free_tb:.1f}", font=fnt, fill=DIM)
        y += 12
        disk_label, disk_color = "rw", OK
    else:
        draw.text((6, y), "Not mounted", font=fnt, fill=BAD)
        y += 12
        draw.text((6, y), "Check USB drive", font=fnt, fill=DIM)
        y += 12
        disk_label, disk_color = "--", BAD

    smb = samba_ok()
    smb_label, smb_color = ("ok", OK) if smb else ("down", BAD)

    draw.text((6, y), "Samba:", font=fnt, fill=DIM)
    sw, _ = text_size(draw, "Samba: ", fnt)
    draw.text((6 + sw, y), smb_label, font=fnt, fill=smb_color)
    mid_x = w // 2
    draw.text((mid_x, y), "Disk:", font=fnt, fill=DIM)
    dw, _ = text_size(draw, "Disk: ", fnt)
    draw.text((mid_x + dw, y), disk_label, font=fnt, fill=disk_color)
    y += 12

    tm_label, tm_color = time_machine_status()
    draw.text((6, y), "TM:", font=fnt, fill=DIM)
    tw2, _ = text_size(draw, "TM: ", fnt)
    draw.text((6 + tw2, y), tm_label, font=fnt, fill=tm_color)
    y += 12
    draw.text((6, y), io.last_io_label(now), font=fnt, fill=DIM)

    draw_softkeys(draw, w, h, ("Back", "", ""), highlight=softkey_highlight)
    return image


def push(display, image: Image.Image) -> None:
    display.image(image)


def wait_release(buttons: dict[str, digitalio.DigitalInOut]) -> None:
    while any(not b.value for b in buttons.values()):
        time.sleep(0.02)


def flash_softkey(display, image_with_highlight: Image.Image) -> None:
    push(display, image_with_highlight)
    time.sleep(SOFTKEY_FLASH_S)


def set_backlight(backlight, on: bool) -> None:
    backlight.value = bool(on)


def reboot_flow(display, buttons, w: int, h: int) -> None:
    push(display, render_centered(w, h, "Rebooting...."))
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        if not buttons["MID"].value:
            wait_release(buttons)
            return
        time.sleep(0.02)
    print("prusa-monitor: rebooting via Mid softkey", flush=True)
    os.system("systemctl reboot")


def backup_detail_flow(
    display,
    buttons,
    w: int,
    h: int,
    io: BackupIoTracker,
    touch_activity,
) -> None:
    detail_until = time.monotonic() + DETAIL_TIMEOUT_S
    last_refresh = 0.0
    while time.monotonic() < detail_until:
        now = time.monotonic()
        io.poll(now)
        if now - last_refresh >= 1.0:
            push(display, render_backup(w, h, io, now))
            last_refresh = now
        if not buttons["LEFT"].value:
            touch_activity()
            flash_softkey(
                display,
                render_backup(w, h, io, time.monotonic(), softkey_highlight=0),
            )
            wait_release(buttons)
            return
        time.sleep(0.02)


def main() -> None:
    display, backlight = make_display()
    buttons = make_buttons()
    w, h = display.width, display.height
    io = BackupIoTracker()
    octo = OctoPrintStatus()
    if octo.api_key:
        print("prusa-monitor: OctoPrint API key loaded", flush=True)
    else:
        print(f"prusa-monitor: no API key at {OCTOPRINT_ENV}", flush=True)

    anim_frame = 0
    last_press = 0.0
    last_draw = 0.0
    last_input = time.monotonic()
    backlight_on = True
    # TEMP: 3D Print softkey toggles forced icon animation for graphics tuning.
    force_anim = False

    def touch_activity() -> None:
        nonlocal last_input, backlight_on
        last_input = time.monotonic()
        if not backlight_on:
            set_backlight(backlight, True)
            backlight_on = True

    def home_image(**kwargs) -> Image.Image:
        now = time.monotonic()
        return render_home(
            w,
            h,
            backup_active=force_anim or io.recently_active(now),
            print_active=force_anim or octo.print_active,
            print_progress=octo.progress,
            anim_frame=anim_frame,
            **kwargs,
        )

    push(display, home_image())
    print("prusa-monitor home: Backup | Reset | 3D Print (TEMP: toggles anim)", flush=True)

    while True:
        now = time.monotonic()
        io.poll(now)
        octo.poll(now)
        backup_active = force_anim or io.recently_active(now)
        print_active = force_anim or octo.print_active
        busy = backup_active or print_active

        # Backlight idle blank
        if backlight_on and not busy and (now - last_input) >= BACKLIGHT_IDLE_S:
            set_backlight(backlight, False)
            backlight_on = False

        interval = HOME_FPS_ACTIVE if (busy and backlight_on) else HOME_FPS_IDLE
        if backlight_on and (now - last_draw) >= interval:
            anim_frame += 1
            push(
                display,
                render_home(
                    w,
                    h,
                    backup_active=backup_active,
                    print_active=print_active,
                    print_progress=octo.progress,
                    anim_frame=anim_frame,
                ),
            )
            last_draw = now

        if now - last_press < DEBOUNCE_S:
            time.sleep(0.01)
            continue

        pressed = None
        for name, btn in buttons.items():
            if not btn.value:
                pressed = name
                break

        if pressed is None:
            time.sleep(0.01)
            continue

        touch_activity()
        last_press = now
        idx = BTN_INDEX[pressed]

        if pressed == "LEFT":
            flash_softkey(display, home_image(softkey_highlight=idx))
            wait_release(buttons)
            backup_detail_flow(display, buttons, w, h, io, touch_activity)
            last_press = time.monotonic()
            push(display, home_image())
            last_draw = time.monotonic()

        elif pressed == "MID":
            flash_softkey(display, home_image(softkey_highlight=idx))
            wait_release(buttons)
            reboot_flow(display, buttons, w, h)
            push(display, home_image())
            last_draw = time.monotonic()
            last_press = time.monotonic()

        elif pressed == "RIGHT":
            # TEMP: toggle forced animation instead of opening 3D Print detail.
            force_anim = not force_anim
            flash_softkey(display, home_image(softkey_highlight=idx))
            wait_release(buttons)
            print(f"prusa-monitor: force_anim={'on' if force_anim else 'off'}", flush=True)
            push(display, home_image())
            last_draw = time.monotonic()

        time.sleep(0.01)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nbye")
