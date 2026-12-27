"""Board of the variant «3 arcos» (run from repo root).

    python tableworld/tools/board_variant.py   ->  tableworld/assets/board_3arcos.png

Source art: assets/board-3arcos.png, three arcs around the Coliseo painted without text on a black background
(left: Mazmorra by day and Descanso by night; right: Tienda and Ring; bottom: Evento by day and by night). This
script cuts the black away, centres the board on the Coliseo at the size of the base board, and writes the names
the way the base board does: white letters with a sun or a moon behind the last one. The base board is never touched.

Prints the centre of each space as a fraction of the board, for `tiles` of the variant in build.mjs.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
from monster_cards import font  # noqa: E402

SRC = 'assets/board-3arcos.png'
OUT = 'tableworld/assets/board_3arcos.png'
SIZE = 2048

# Measured on the source (1254 px): the outer wall of the Coliseo is a circle of this centre and radius.
COLISEO = {'cx': 627.8, 'cy': 613.1, 'r': 353.9}
# On the base board that wall is 0.2817 of the board from the centre; the same here, so the arena, the monster and
# everything else the table lays on the Coliseo keep their place and size.
COLISEO_FRAC = 0.2817
BLACK = 18  # background: pixels darker than this that connect to the corner of the image
# The logo in the middle of the sand comes from the art of the base board (4000 px), inside this box.
LOGO_SRC = 'assets/board-final.png'
LOGO_BOX = (1250, 1640, 2750, 2220)

# Angles in degrees: 0 = east, 90 = north (top of the art), counterclockwise. Radii are fractions of the board.
# Names are written as on the base board: white with a soft shadow, the top of the letters towards the rim, a sun
# (day) or a moon (night) behind the last letter. Evento is one name for its two spaces, moon behind its first letter
# and sun behind its last, so each falls on its own half of the arc.
LABEL_R = 0.415
LABELS = [
    {'text': 'Mazmorra', 'at': 172, 'end': 'sun'},
    {'text': 'Descanso', 'at': 116, 'end': 'moon'},
    {'text': 'Tienda', 'at': 62, 'end': 'sun'},
    {'text': 'Ring', 'at': 12, 'end': 'moon'},
    # Nearer the centre than the others: at the rim it would cover the campfire.
    {'text': 'Evento', 'at': 270, 'r': 0.33, 'start': 'moon', 'end': 'sun'},
]
# Where a token stands on each space.
TOKEN_R = 0.37
TOKENS = {'mazmorra': 172, 'descanso': 114, 'tienda': 62, 'ring': 7, 'evento_dia': 232, 'evento_noche': 306}
FONT_PX = 80
# The lettering of the base board is close to Bookman Old Style; Bitter stands in where that font is not installed.
BOOKMAN = 'C:/Windows/Fonts/BOOKOSB.TTF'
DISC_R = 50  # px on the finished board
SS = 4  # the sun and the moon are drawn this many times larger and reduced


def cut_out(src):
    """The art with the black around the pieces made transparent, on the canvas of the finished board."""
    n = src.width
    dark = np.asarray(src.convert('RGB')).max(axis=2) < BLACK
    seed = Image.new('L', (n, n))
    seed.putdata(np.where(dark, 0, 255).astype(np.uint8).ravel().tolist())
    ImageDraw.floodfill(seed, (0, 0), 128)
    alpha = Image.fromarray(np.where(np.asarray(seed) == 128, 0, 255).astype(np.uint8), 'L')
    alpha = alpha.filter(ImageFilter.GaussianBlur(0.7))
    art = src.convert('RGB')
    art.putalpha(alpha)
    k = COLISEO_FRAC * SIZE / COLISEO['r']
    half = SIZE / 2
    # Output pixel -> source pixel; premultiplied so the edges carry no fringe.
    return art.convert('RGBa').transform(
        (SIZE, SIZE), Image.AFFINE, (1 / k, 0, COLISEO['cx'] - half / k, 0, 1 / k, COLISEO['cy'] - half / k),
        resample=Image.BICUBIC).convert('RGBA')


def logo():
    """The TORNARIS logo, lifted off the sand of the base board at the size it has there."""
    a = np.asarray(Image.open(LOGO_SRC).convert('RGB').crop(LOGO_BOX)).astype(np.float32)
    # The sand is far redder than blue and never dark; everything else in the box is logo. The colour of the sand
    # under the logo is then the blurred sand around it, and a pixel is logo as far as it differs from that.
    rough = ((a[..., 0] - a[..., 2]) < 55) | (a[..., 0] < 120)
    grown = Image.fromarray((rough * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(31))
    sand = 1 - np.asarray(grown).astype(np.float32) / 255
    blur = ImageFilter.GaussianBlur(60)
    num = np.asarray(Image.fromarray((a * sand[..., None]).astype(np.uint8), 'RGB').filter(blur)).astype(np.float32)
    den = np.asarray(Image.fromarray((sand * 255).astype(np.uint8), 'L').filter(blur)).astype(np.float32) / 255
    under = num / np.maximum(den, 1e-3)[..., None]
    t = np.clip((np.sqrt(((a - under) ** 2).sum(axis=2)) - 24) / 38, 0, 1)
    alpha = t * t * (3 - 2 * t)
    cut = Image.fromarray(np.dstack([a, alpha * 255]).astype(np.uint8), 'RGBA')
    cut = cut.crop(cut.getchannel('A').point(lambda v: 255 if v > 128 else 0).getbbox())
    k = SIZE / Image.open(LOGO_SRC).width
    return cut.resize((round(cut.width * k), round(cut.height * k)), Image.LANCZOS)


def stamp(layer, tile, deg, r):
    """Paste a square tile whose centre sits at (deg, r), turned so that its top points to the rim."""
    turned = tile.rotate(deg - 90, resample=Image.BICUBIC)
    x = SIZE / 2 + r * math.cos(math.radians(deg))
    y = SIZE / 2 - r * math.sin(math.radians(deg))
    layer.alpha_composite(turned, (round(x - tile.width / 2), round(y - tile.height / 2)))


def sun():
    """A pale disc with twelve short rays, as on the base board."""
    box = 4 * DISC_R * SS
    c, r = box / 2, DISC_R * SS
    tile = Image.new('RGBA', (box, box), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    # Each ray is a petal, narrow towards the disc and round at the far end; a darker copy below gives it an edge.
    for shade, dy in (((176, 158, 104, 235), 0.05 * r), ((246, 236, 186, 255), 0)):
        for k in range(12):
            a = math.radians(15 + 30 * k)
            ux, uy = math.cos(a), math.sin(a)
            pts = []
            for t in range(0, 361, 12):
                e = math.radians(t)
                along = 1.43 * r + 0.19 * r * math.cos(e)
                across = 0.075 * r * math.sin(e) * (1.25 + 0.55 * math.cos(e))
                pts.append((c + along * ux - across * uy, c + dy + along * uy + across * ux))
            d.polygon(pts, fill=shade)
    d.ellipse((c - r, c - r + 0.04 * r, c + r, c + r + 0.04 * r), fill=(176, 158, 104, 235))
    d.ellipse((c - r, c - r, c + r, c + r), fill=(243, 232, 178, 255))
    # A lighter half, split on a slant.
    light = Image.new('RGBA', (box, box), (0, 0, 0, 0))
    ImageDraw.Draw(light).pieslice((c - r, c - r, c + r, c + r), 125, 305, fill=(250, 243, 205, 255))
    tile.alpha_composite(light)
    return tile.resize((4 * DISC_R, 4 * DISC_R), Image.LANCZOS)


def moon():
    """A pale grey disc with craters, as on the base board."""
    box = 4 * DISC_R * SS
    c, r = box / 2, DISC_R * SS
    tile = Image.new('RGBA', (box, box), (0, 0, 0, 0))
    ImageDraw.Draw(tile).ellipse((c - r, c - r, c + r, c + r), fill=(196, 199, 178, 255))
    # The lit face, a little off centre, leaves a darker limb.
    face = Image.new('RGBA', (box, box), (0, 0, 0, 0))
    fd = ImageDraw.Draw(face)
    fd.ellipse((c - 1.02 * r, c - 1.04 * r, c + 0.86 * r, c + 0.9 * r), fill=(229, 231, 212, 255))
    for cx, cy, cr in ((-0.18, -0.42, 0.26), (0.36, 0.02, 0.13), (-0.48, 0.3, 0.3), (0.2, 0.5, 0.2), (0.52, -0.42, 0.09)):
        fd.ellipse((c + (cx - cr) * r, c + (cy - cr) * r, c + (cx + cr) * r, c + (cy + cr) * r), fill=(205, 212, 182, 255))
    disc = Image.new('L', (box, box), 0)
    ImageDraw.Draw(disc).ellipse((c - r, c - r, c + r, c + r), fill=255)
    tile.paste(face, (0, 0), ImageChops.multiply(face.getchannel('A'), disc))
    return tile.resize((4 * DISC_R, 4 * DISC_R), Image.LANCZOS)


def label(discs, names, sp):
    """A name along its arc, centred on sp['at'], read clockwise with the top of the letters towards the rim."""
    f = ImageFont.truetype(BOOKMAN, FONT_PX) if os.path.exists(BOOKMAN) else font('Bold', FONT_PX)
    text = sp['text']
    xheight = f.getbbox('x')[3] - f.getbbox('x')[1]
    r = sp.get('r', LABEL_R) * SIZE  # the middle of the lowercase letters
    base = r - xheight / 2
    start = sp['at'] + math.degrees(f.getlength(text) / 2 / r)
    box = 3 * FONT_PX
    middle = []
    for i, ch in enumerate(text):
        before, after = f.getlength(text[:i]), f.getlength(text[:i + 1])
        deg = start - math.degrees((before + after) / 2 / r)
        middle.append(deg)
        tile = Image.new('RGBA', (box, box), (0, 0, 0, 0))
        # The baseline of the glyph passes through the centre of the tile.
        ImageDraw.Draw(tile).text((box / 2, box / 2), ch, font=f, fill=(255, 255, 255, 255), anchor='ms')
        stamp(names, tile, deg, base)
    for where, deg in (('start', middle[0]), ('end', middle[-1])):
        if sp.get(where):
            stamp(discs, sun() if sp[where] == 'sun' else moon(), deg, r + 0.1 * DISC_R)


def build(out=OUT):
    board = cut_out(Image.open(SRC))
    discs = Image.new('RGBA', (SIZE, SIZE), (0, 0, 0, 0))
    names = Image.new('RGBA', (SIZE, SIZE), (0, 0, 0, 0))
    for sp in LABELS:
        label(discs, names, sp)
    # A soft shadow under the letters, falling down and to the right of the board.
    cast = ImageChops.offset(names.getchannel('A'), 5, 7).filter(ImageFilter.GaussianBlur(6))
    shadow = Image.new('RGBA', (SIZE, SIZE), (12, 9, 6, 0))
    shadow.putalpha(cast.point(lambda v: min(255, round(v * 0.95))))
    alpha = board.getchannel('A')
    mark = logo()
    board.alpha_composite(mark, ((SIZE - mark.width) // 2, (SIZE - mark.height) // 2))
    for layer in (discs, shadow, names):
        board.alpha_composite(layer)
    board.putalpha(alpha)
    board.save(out, optimize=True)


def tiles():
    """Centre of each space (x to the right, z to the top of the art), as fractions of the board."""
    return {k: (round(TOKEN_R * math.cos(math.radians(a)), 3), round(TOKEN_R * math.sin(math.radians(a)), 3))
            for k, a in TOKENS.items()}


if __name__ == '__main__':
    build(sys.argv[1] if len(sys.argv) > 1 else OUT)
    print('tiles: { ' + ', '.join(f'{k}: [{x}, {z}]' for k, (x, z) in tiles().items()) + ' },')
