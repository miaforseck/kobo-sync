import os
from pathlib import Path
import pymupdf
from PIL import Image

SRC = Path(os.path.expanduser("~/Documents/kobo-backup/2026-11-30/markups"))
OUT = SRC.parent / "composites"
OUT.mkdir(exist_ok=True)

for svg in sorted(SRC.glob("*.svg")):
    jpg = svg.with_suffix(".jpg")
    base = Image.open(jpg).convert("RGBA")
    page = pymupdf.open(str(svg))[0]
    zoom = base.width / page.rect.width
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=True)
    ink = Image.frombytes("RGBA", (pix.width, pix.height), pix.samples)
    if ink.size != base.size:
        ink = ink.resize(base.size)
    Image.alpha_composite(base, ink).convert("RGB").save(OUT / f"{svg.stem}.png")
    print("listo:", svg.stem)
