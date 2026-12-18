#!/usr/bin/env python3
"""
Quick bring-up for the 1.44" ST7735 TFT + three softkeys.

Wiring (BCM):
  LEFT=5  MID=3  RIGHT=13
  DI=10 (MOSI)  SC=11 (SCLK)  CS=8 (CE0)
  RST=24  RS/DC=25  BLK=18

Install on the Pi (once):
  sudo raspi-config   # Interface Options -> SPI -> Enable
  pip3 install pillow adafruit-blinka adafruit-circuitpython-rgb-display

Run:
  python3 tft_button_test.py
"""

from __future__ import annotations

import time

import board
import digitalio
from adafruit_rgb_display import st7735
from PIL import Image, ImageDraw, ImageFont

# Softkeys (active low, internal pull-up)
BTN_PINS = {
    "LEFT": board.D5,
    # physical pin 5 (I2C SDA pin — fine as a button if I2C unused)
    "MID": board.D3,
    "RIGHT": board.D13,
}

# Display control (CS stays on hardware CE0 / GPIO8 — do not claim as DigitalInOut)
DC = board.D25
RST = board.D24
BLK = board.D18

WIDTH = 128
HEIGHT = 128
ROTATION = 270  # clockwise
DEBOUNCE_S = 0.25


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
    # CS is wired to CE0 (GPIO8). With SPI enabled, the kernel already owns
    # that pin via /dev/spidev0.0 — claiming it again raises "GPIO busy".
    # Pass cs=None and let hardware CE0 do chip-select.
    dc = digitalio.DigitalInOut(DC)
    rst = digitalio.DigitalInOut(RST)

    # MCUDEV 1.44" boards vary; if the image is shifted/wrong colors,
    # try bgr=False or tweak x_offset/y_offset (common: 2,1 or 0,0).
    display = st7735.ST7735R(
        spi,
        rotation=ROTATION,
        width=WIDTH,
        height=HEIGHT,
        x_offset=2,
        y_offset=1,
        cs=None,
        dc=dc,
        rst=rst,
        baudrate=24_000_000,
        bgr=True,
    )
    return display, backlight


def show_text(display, text: str, fill=(255, 255, 255), bg=(0, 0, 0)) -> None:
    # After rotation, width/height are swapped for 90/270
    w, h = display.width, display.height
    image = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((w - tw) // 2, (h - th) // 2), text, font=font, fill=fill)
    display.image(image)


def main() -> None:
    display, _backlight = make_display()
    buttons = make_buttons()

    show_text(display, "press a key")
    print("TFT test running. Press LEFT / MID / RIGHT. Ctrl+C to quit.")
    print("Idle should read 1; pressed should read 0.")
    print("MID = BCM3 = physical pin 5.")

    last_press = 0.0
    last_state = None
    while True:
        # Raw levels: True/1 = not pressed (pulled up), False/0 = pressed
        state = tuple(int(buttons[n].value) for n in ("LEFT", "MID", "RIGHT"))
        if state != last_state:
            print(f"L={state[0]} M={state[1]} R={state[2]}")
            last_state = state

        now = time.monotonic()
        if now - last_press >= DEBOUNCE_S:
            for name, btn in buttons.items():
                if not btn.value:  # active low
                    print(name)
                    show_text(display, name)
                    last_press = now
                    break
        time.sleep(0.01)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nbye")
