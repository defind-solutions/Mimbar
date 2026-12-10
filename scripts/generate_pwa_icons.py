#!/usr/bin/env python3
"""Render platform-sized MIMBAR PWA icons from the canonical SVG artwork."""
from pathlib import Path
import cairosvg
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"mimbar-icon.svg"
for size,name in [(192,"icon-192.png"),(512,"icon-512.png"),(180,"apple-touch-icon.png")]:
    target=ROOT/name
    cairosvg.svg2png(url=str(SOURCE),write_to=str(target),output_width=size,output_height=size)
    image=Image.open(target).convert("RGBA")
    image.save(target,format="PNG",optimize=True)
    print(f"Generated {name}: {size}x{size}")
