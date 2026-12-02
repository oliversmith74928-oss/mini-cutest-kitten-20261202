"""Cutest Kitten Picture Showdown -- a ginger kitten in a cardboard box.

A tiny ginger kitten peeks out of a cardboard box on a sunny rug, a
ball of red yarn beside it and a butterfly drifting overhead. Drawn
entirely with the Python standard library at run time: a small
scanline rasterizer (ellipses, polygons, rounded rectangles, thick
lines, arcs) paints a 1024x1024 RGB canvas, and a hand-written PNG
encoder (signature, IHDR, zlib IDAT, IEND) writes the picture.

Deterministic: fixed coordinates, no clock, no randomness, no file
reads, no network. Two runs produce byte-identical PNG bytes.
Writes $MAKEFUN_OUTPUT_DIR/entry.png (default /output).
"""
import math
import os
import struct
import zlib

W = H = 1024

# Warm, soft palette for a sunny indoor scene.
SKY_TOP = (255, 238, 208)
SKY_BOT = (255, 213, 168)
SUN_GLOW = (255, 244, 214)
RUG = (248, 196, 138)
RUG_EDGE = (232, 170, 110)
BOX = (214, 164, 104)        # kraft cardboard
BOX_SIDE = (196, 144, 88)
BOX_DARK = (172, 122, 70)
BOX_IN = (150, 104, 60)
FUR = (248, 186, 112)        # ginger kitten
FUR_LIGHT = (255, 214, 150)
FUR_DARK = (222, 138, 58)    # ginger stripes
EAR_IN = (250, 176, 168)
CREAM = (255, 244, 224)
EYE = (96, 58, 28)
EYE_AMBER = (176, 110, 40)
NOSE = (226, 110, 122)
BLUSH = (250, 168, 150)
WHISKER = (130, 96, 70)
MOUTH = (150, 96, 72)
YARN = (232, 92, 92)
YARN_DARK = (196, 58, 58)
YARN_LIGHT = (255, 178, 168)
WHITE = (255, 255, 255)
BFLY_WING = (146, 178, 240)
BFLY_WING2 = (178, 200, 248)
BFLY_BODY = (90, 80, 110)
HEART = (240, 128, 128)
SPARK = (255, 250, 235)

# One bytearray per row, 3 bytes per pixel (RGB).
ROWS = [bytearray(W * 3) for _ in range(H)]


def _pack(color):
    return bytes(color)


def fill_row(y, x0, x1, packed):
    """Fill row y, pixels x0..x1 inclusive, with packed color bytes."""
    if y < 0 or y >= H:
        return
    if x0 < 0:
        x0 = 0
    if x1 >= W:
        x1 = W - 1
    if x1 < x0:
        return
    row = ROWS[y]
    row[x0 * 3:(x1 + 1) * 3] = packed * (x1 + 1 - x0)


def fill_rect(x0, y0, x1, y1, color):
    packed = _pack(color)
    for y in range(max(0, y0), min(H, y1)):
        fill_row(y, x0, x1 - 1, packed)


def fill_ellipse(cx, cy, rx, ry, color):
    """Fill an ellipse centred on (cx, cy), one row at a time."""
    packed = _pack(color)
    for y in range(max(0, cy - ry), min(H - 1, cy + ry) + 1):
        dy = (y - cy) / ry
        rest = 1.0 - dy * dy
        if rest <= 0.0:
            continue
        dx = rx * math.sqrt(rest)
        fill_row(y, int(cx - dx), int(cx + dx), packed)


def ellipse_box(x0, y0, x1, y1, color):
    fill_ellipse((x0 + x1) // 2, (y0 + y1) // 2,
                 (x1 - x0) // 2, (y1 - y0) // 2, color)


def fill_circle(cx, cy, r, color):
    fill_ellipse(cx, cy, r, r, color)


def rounded_rect(x0, y0, x1, y1, r, color):
    fill_rect(x0, y0 + r, x1, y1 - r, color)
    fill_rect(x0 + r, y0, x1 - r, y1, color)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        fill_circle(cx, cy, r, color)


def polygon(points, color):
    """Scanline-fill a polygon, one row at a time."""
    packed = _pack(color)
    ys = [p[1] for p in points]
    y0 = max(0, min(ys))
    y1 = min(H - 1, max(ys))
    n = len(points)
    for y in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x0, ya = points[i]
            x1, yb = points[(i + 1) % n]
            if (ya <= y < yb) or (yb <= y < ya):
                xs.append(x0 + (y - ya) * (x1 - x0) / (yb - ya))
        if len(xs) >= 2:
            xs.sort()
            fill_row(y, int(round(xs[0])), int(round(xs[-1])), packed)


def thick_line(x0, y0, x1, y1, width, color):
    steps = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
    r = max(1, width // 2)
    for i in range(steps + 1):
        t = i / steps
        x = int(round(x0 + (x1 - x0) * t))
        y = int(round(y0 + (y1 - y0) * t))
        fill_circle(x, y, r, color)


def arc(cx, cy, rx, ry, a0, a1, width, color):
    """Arc along an ellipse; angles in degrees, 0 = 3 o'clock, going
    clockwise on screen (y grows downwards)."""
    if a1 < a0:
        a1 += 360.0
    r = max(1, width // 2)
    a = a0
    while a <= a1:
        t = math.radians(a)
        x = int(round(cx + rx * math.cos(t)))
        y = int(round(cy + ry * math.sin(t)))
        fill_circle(x, y, r, color)
        a += 3.0


def _chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data +
            struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def encode_png():
    raw = bytearray()
    for row in ROWS:
        raw.append(0)  # filter type 0 (None) per row
        raw += row
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += _chunk(b"IHDR", ihdr)
    png += _chunk(b"IDAT", zlib.compress(bytes(raw), 6))
    png += _chunk(b"IEND", b"")
    return png


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def draw_background():
    # Sunny wall: vertical gradient, one whole row at a time.
    for y in range(H):
        t = y / (H - 1)
        ROWS[y][:] = _pack(_lerp(SKY_TOP, SKY_BOT, t)) * W
    # Soft sun glow behind the kitten.
    ellipse_box(150, 110, 874, 860, SUN_GLOW)
    ellipse_box(210, 170, 814, 800, (255, 247, 224))
    # Round rug on the floor.
    ellipse_box(120, 800, 904, 960, RUG_EDGE)
    ellipse_box(140, 808, 884, 950, RUG)
    # Tiny sparkles floating in the sunlight.
    for cx, cy, r in [(180, 200, 8), (850, 180, 7), (120, 480, 6),
                      (900, 470, 8), (260, 120, 6), (760, 110, 7),
                      (940, 700, 6), (90, 700, 6)]:
        fill_circle(cx, cy, r, SPARK)


def draw_heart(cx, cy, s, color):
    ellipse_box(cx - s, cy - s, cx - 1, cy + s // 3, color)
    ellipse_box(cx + 1, cy - s, cx + s, cy + s // 3, color)
    polygon([(cx - s, cy - 1), (cx + s, cy - 1), (cx, cy + s)], color)


def draw_butterfly():
    # A small blue butterfly drifting above the box, top right.
    bx, by = 762, 236
    polygon([(bx, by), (bx - 58, by - 34), (bx - 52, by + 26)], BFLY_WING)
    polygon([(bx, by), (bx + 58, by - 34), (bx + 52, by + 26)], BFLY_WING)
    polygon([(bx, by), (bx - 34, by + 34), (bx - 8, by + 18)], BFLY_WING2)
    polygon([(bx, by), (bx + 34, by + 34), (bx + 8, by + 18)], BFLY_WING2)
    fill_ellipse(bx, by, 7, 26, BFLY_BODY)
    arc(bx - 4, by - 34, 12, 14, 200.0, 320.0, 4, BFLY_BODY)
    arc(bx + 4, by - 34, 12, 14, 220.0, 340.0, 4, BFLY_BODY)


def draw_box():
    # Open cardboard box the kitten peeks out of, lower centre.
    # Back inside wall (darker, seen above the kitten's head line).
    fill_rect(268, 600, 756, 700, BOX_IN)
    # Open flaps splayed out to the sides.
    polygon([(268, 612), (168, 560), (150, 700), (268, 700)], BOX_SIDE)
    polygon([(756, 612), (856, 560), (874, 700), (756, 700)], BOX_SIDE)
    polygon([(268, 612), (168, 560), (150, 700), (268, 700)], BOX)
    polygon([(756, 612), (856, 560), (874, 700), (756, 700)], BOX)
    # Front face of the box.
    rounded_rect(250, 640, 774, 930, 26, BOX)
    # Side shading and a kraft tape strip down the middle.
    fill_rect(250, 660, 300, 920, BOX_SIDE)
    fill_rect(724, 660, 774, 920, BOX_SIDE)
    fill_rect(486, 640, 538, 930, BOX_DARK)
    # Little heart sticker on the front.
    draw_heart(512, 800, 34, HEART)
    # Top rim highlight.
    fill_rect(250, 640, 774, 656, FUR_LIGHT)


def draw_kitten():
    # --- ears (behind the head) ---
    polygon([(398, 430), (356, 250), (502, 352)], FUR)
    polygon([(410, 398), (386, 292), (472, 352)], EAR_IN)
    polygon([(626, 430), (668, 250), (522, 352)], FUR)
    polygon([(614, 398), (638, 292), (552, 352)], EAR_IN)
    # --- head ---
    ellipse_box(364, 330, 660, 648, FUR)
    # --- forehead stripes ---
    for x0, x1 in [(452, 468), (496, 512), (540, 556)]:
        polygon([(x0, 348), (x1, 348), (x1 - 6, 402), (x0 + 6, 402)],
                FUR_DARK)
    # --- cream muzzle and chest patch ---
    ellipse_box(440, 556, 584, 640, CREAM)
    # --- big amber eyes ---
    for cx in (448, 576):
        ellipse_box(cx - 44, 452 - 50, cx + 44, 452 + 50, EYE_AMBER)
        ellipse_box(cx - 40, 452 - 46, cx + 40, 452 + 46, EYE)
        ellipse_box(cx - 18, 452 - 34, cx + 12, 452 - 4, WHITE)
        ellipse_box(cx + 18, 452 + 16, cx + 30, 452 + 28, WHITE)
    # --- tiny pink nose and mouth ---
    polygon([(498, 566), (526, 566), (512, 584)], NOSE)
    arc(500, 590, 15, 16, 10.0, 170.0, 4, MOUTH)
    arc(524, 590, 15, 16, 10.0, 170.0, 4, MOUTH)
    # --- blush cheeks ---
    ellipse_box(378, 548, 424, 578, BLUSH)
    ellipse_box(600, 548, 646, 578, BLUSH)
    # --- whiskers ---
    for y0, y1 in [(552, 540), (568, 568), (584, 596)]:
        thick_line(396, y0, 312, y1, 3, WHISKER)
        thick_line(628, y0, 712, y1, 3, WHISKER)
    # --- little paws gripping the box rim ---
    for cx in (402, 622):
        rounded_rect(cx - 36, 618, cx + 36, 700, 32, FUR)
        thick_line(cx - 13, 656, cx - 13, 690, 3, FUR_DARK)
        thick_line(cx + 13, 656, cx + 13, 690, 3, FUR_DARK)
    # --- tail curling up over the box edge, left side ---
    arc(300, 640, 66, 66, 90.0, 300.0, 34, FUR)
    arc(300, 640, 66, 66, 150.0, 240.0, 34, FUR_DARK)


def draw_yarn():
    # Ball of red yarn on the rug, right of the box, with a loose strand.
    ellipse_box(786, 822, 884, 920, YARN)
    arc(835, 871, 42, 42, 200.0, 340.0, 5, YARN_DARK)
    arc(835, 871, 42, 42, 20.0, 160.0, 5, YARN_DARK)
    arc(835, 871, 30, 28, 250.0, 380.0, 5, YARN_LIGHT)
    arc(835, 871, 22, 20, 60.0, 190.0, 5, YARN_DARK)
    thick_line(790, 880, 742, 912, 5, YARN_DARK)
    thick_line(742, 912, 700, 896, 5, YARN_DARK)
    # Small floating hearts for extra warmth.
    draw_heart(206, 300, 20, HEART)
    draw_heart(880, 330, 16, HEART)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    draw_background()
    draw_butterfly()
    draw_box()
    draw_kitten()
    draw_yarn()
    png = encode_png()
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(png)
    print("wrote %s (%dx%d, %d bytes)" % (path, W, H, len(png)))


if __name__ == "__main__":
    main()
