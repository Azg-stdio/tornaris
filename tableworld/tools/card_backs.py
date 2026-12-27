"""Card backs with an icon for each deck (run from repo root).

    python tableworld/tools/card_backs.py   ->  tableworld/assets/back_<deck>.png

One back per pile, so a deck is told apart by its drawing and not only by its colour: a sword for equipment, a
potion for objects, a scroll with a sun or a moon for the events, sun over moon for the day and night deck, and a
skull for the monsters. Colours and names are those of STYLE in build.mjs. Icons: tools/icons, by CoMiGo (CC0).
"""
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(__file__))
from monster_cards import font  # noqa: E402

ICONS = os.path.join(os.path.dirname(__file__), 'icons')
OUT = 'tableworld/assets'
TEXT_CARD = (712, 992)  # 0.089 x 0.124 m, as TEXT_CARD in build.mjs
MONSTER_CARD = (600, 900)  # as monster_back.jpg


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


# paper and ink as backPaper and backInk of STYLE in build.mjs; the monsters are black with the gold of their old back
BACKS = {
    'equipo': {'paper': rgb('#4a2c12'), 'ink': rgb('#f0c66e'), 'icon': 'Sword-1', 'label': 'EQUIPAMIENTO'},
    'objetos': {'paper': rgb('#1f4d36'), 'ink': rgb('#d8f5e4'), 'icon': 'TestTube_03', 'label': 'OBJETO'},
    'evento_dia': {'paper': rgb('#c77d12'), 'ink': rgb('#fff4cf'), 'icon': 'Scroll_Open', 'mark': 'SunnyCloudy', 'label': 'EVENTO DE DÍA'},
    'evento_noche': {'paper': rgb('#121733'), 'ink': rgb('#b9c4ff'), 'icon': 'Scroll_Open', 'mark': 'Crescent', 'label': 'EVENTO DE NOCHE'},
    'monstruo': {'paper': (14, 14, 14), 'ink': (230, 195, 110), 'icon': 'Skull', 'label': 'MONSTRUO', 'size': MONSTER_CARD},
}
# The day and night deck: a day half over a night half.
DAY = {'paper': rgb('#f3c64f'), 'ink': rgb('#3a2a05'), 'icon': 'SunnyCloudy', 'label': 'DÍA'}
NIGHT = {'paper': rgb('#1f2440'), 'ink': rgb('#f3d27a'), 'icon': 'Crescent', 'label': 'NOCHE'}


def icon(name, box, ink):
    """The icon drawn in ink, as large as fits the box (w, h)."""
    mask = Image.open(f'{ICONS}/{name}.png').convert('RGBA').getchannel('A')
    s = min(box[0] / mask.width, box[1] / mask.height)
    mask = mask.resize((round(mask.width * s), round(mask.height * s)), Image.LANCZOS)
    im = Image.new('RGBA', mask.size, ink + (0,))
    im.putalpha(mask)
    return im


def centred(card, im, cx, cy):
    card.alpha_composite(im, (round(cx - im.width / 2), round(cy - im.height / 2)))


def fitted(d, text, width, weight='ExtraBold', size=74):
    f = font(weight, size)
    while d.textlength(text, font=f) > width:
        size -= 2
        f = font(weight, size)
    return f


def frame(d, w, h, ink, inset=30, line=6):
    d.rounded_rectangle((inset, inset, w - inset - 1, h - inset - 1), radius=34, outline=ink, width=line)


def back(spec):
    w, h = spec.get('size', TEXT_CARD)
    card = Image.new('RGBA', (w, h), spec['paper'] + (255,))
    d = ImageDraw.Draw(card)
    frame(d, w, h, spec['ink'])
    centred(card, icon(spec['icon'], (w * 0.60, h * 0.46), spec['ink']), w / 2, h * 0.42)
    if spec.get('mark'):
        # The events' sun or moon, on a disc of the card's own colour at the foot of the scroll.
        r = round(w * 0.135)
        cx, cy = w * 0.70, h * 0.60
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=spec['paper'], outline=spec['ink'], width=6)
        centred(card, icon(spec['mark'], (r * 1.4, r * 1.4), spec['ink']), cx, cy)
    f = fitted(d, spec['label'], w - 130)
    d.text((w / 2, h * 0.81), spec['label'], font=f, fill=spec['ink'], anchor='mm')
    return card.convert('RGB')


def day_night():
    w, h = TEXT_CARD
    card = Image.new('RGBA', (w, h), DAY['paper'] + (255,))
    d = ImageDraw.Draw(card)
    d.rectangle((0, h // 2, w, h), fill=NIGHT['paper'])
    for half, top in ((DAY, 0), (NIGHT, h // 2)):
        centred(card, icon(half['icon'], (w * 0.52, h * 0.25), half['ink']), w / 2, top + h * 0.20)
        f = fitted(d, half['label'], w - 160, size=70)
        d.text((w / 2, top + h * 0.405), half['label'], font=f, fill=half['ink'], anchor='mm')
    frame(d, w, h, NIGHT['ink'])
    d.line((30, h // 2, w - 31, h // 2), fill=NIGHT['ink'], width=6)
    return card.convert('RGB')


def build(out=OUT):
    made = []
    for name, spec in BACKS.items():
        back(spec).save(f'{out}/back_{name}.png', optimize=True)
        made.append(f'back_{name}.png')
    day_night().save(f'{out}/back_dianoche.png', optimize=True)
    return made + ['back_dianoche.png']


if __name__ == '__main__':
    print(build(sys.argv[1] if len(sys.argv) > 1 else OUT))
