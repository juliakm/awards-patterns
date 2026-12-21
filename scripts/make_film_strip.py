"""Build assets/film-strip.jpg, the masthead image, from public-domain stills.

Usage: uv run python scripts/make_film_strip.py design/stills/a.jpg design/stills/b.jpg ...

Each still is cropped to a film frame, toned to the site's warm palette and
laid on a strip of film with sprocket holes. Credits for the stills live in
_quarto.yml (page-footer).
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

HEIGHT = 192  # 2x the 96px band on the page
FRAME_H = 132
FRAME_W = 176  # roughly the 4:3 silent-era frame
GAP = 14
FILM = (38, 33, 28)
HOLE = (233, 225, 207)
DARK, LIGHT = (40, 30, 20), (247, 240, 225)


def frame(path: Path) -> Image.Image:
    still = ImageOps.grayscale(Image.open(path))
    still = ImageOps.fit(still, (FRAME_W, FRAME_H), Image.LANCZOS, centering=(0.5, 0.4))
    still = ImageOps.autocontrast(still, cutoff=1)
    return ImageOps.colorize(still, black=DARK, white=LIGHT)


def main(paths: list[str]) -> None:
    if not paths:
        raise SystemExit(__doc__)
    width = len(paths) * (FRAME_W + GAP)
    strip = Image.new("RGB", (width, HEIGHT), FILM)
    draw = ImageDraw.Draw(strip)
    top = (HEIGHT - FRAME_H) // 2
    for i, p in enumerate(paths):
        strip.paste(frame(Path(p)), (i * (FRAME_W + GAP) + GAP // 2, top))
    pitch = 22  # sprocket holes, evenly spaced so the strip tiles seamlessly
    for x in range(pitch // 2, width, width // (width // pitch)):
        for y in (12, HEIGHT - 24):
            draw.rounded_rectangle((x - 6, y, x + 6, y + 12), radius=3, fill=HOLE)
    out = Path("assets/film-strip.jpg")
    strip.save(out, quality=82, progressive=True)
    print(f"wrote {out} ({width}x{HEIGHT})")


if __name__ == "__main__":
    main(sys.argv[1:])
