"""The printed cards of the v4 table that read differently (run from the repo root):

    python tableworld/tools/cards_v4.py            ->  tableworld/assets/monsters_v4.jpg and characters_v4.jpg

Texts come from tableworld/variants/v4.mjs (docs/REGLAS_v4.md). The monsters keep the layout of monster_cards.py; of the
characters only Skull and Nyra change, so only their paragraph is written again, over the same parchment.
"""
import json
import os
import re
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(__file__))
import monster_cards as mc  # noqa: E402

OUT = 'tableworld/assets'
CLASSES = ['druida', 'nigromante', 'hombre-topo', 'mago', 'escudera', 'cazadora']
GOLD = (245, 200, 105)
ITEMS = {'nigromante': ('skull', '2x Portal de Bolsillo', (18, 18, 18)), 'cazadora': ('nyra', '2x Guante del Duelo', (31, 83, 35))}


def variant():
    js = ("import('./tableworld/variants/v4.mjs').then(v => console.log(JSON.stringify("
          "{ monsters: v.MONSTERS, passive: v.default.passive })))")
    return json.loads(subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True, encoding='utf-8').stdout)


def tidy(text):
    """Keeps a short last word («valen 0.», «otro dado.») from being left alone on a line."""
    return re.sub(r' (\w{1,4}\.)$', '\u00a0\\1', text)


def strength_row(m):
    """The number everybody asks for, large: what the monster adds for each rival."""
    def foot(im, d):
        y = 1019
        d.line((42, 980, mc.W - 42, 980), fill=(255, 255, 255, 90), width=2)
        d.text((42, y), 'Fuerza por rival', font=mc.font('Bold', 40), fill=mc.WHITE, anchor='lm')
        d.text((mc.W - 42, y), f"+{m['fuerza']}" if m['fuerza'] else '0', font=mc.font('ExtraBold', 68), fill=GOLD, anchor='rm')
    return foot


def monsters(texts):
    cards = [mc.card(m, 'Efecto:', tidy(texts[str(m['id'])]['efecto']), [('Recompensa:', texts[str(m['id'])]['rec'])],
                     strength_row(texts[str(m['id'])]), sizes=(38, 36, 34, 32, 30)) for m in mc.monsters()]
    mc.save_sheet(cards, f'{OUT}/monsters_v4.jpg')


def characters(passive):
    cells = [Image.open(f'assets/classes/{slug}.png').convert('RGB') for slug in CLASSES]
    # Every card has the same parchment behind its text: the brightest of the six at each point is the paper.
    # Only «Pasiva» is printed on all six: there goes a piece of paper from lower down, with soft edges.
    paper = Image.fromarray(np.max([np.asarray(c) for c in cells], axis=0))
    soft = Image.new('L', (100, 34), 0)
    ImageDraw.Draw(soft).rectangle((6, 6, 93, 27), fill=255)
    paper.paste(paper.crop((226, 336, 326, 370)), (226, 175), soft.filter(ImageFilter.GaussianBlur(3)))
    box = (228, 168, 586, 384)
    sheet = Image.new('RGB', (1800, 800))
    for i, (slug, im) in enumerate(zip(CLASSES, cells)):
        if slug in ITEMS:
            pj, items, color = ITEMS[slug]
            im = im.copy()
            im.paste(paper.crop(box), box[:2])
            d = ImageDraw.Draw(im)
            y, text, bold = 178, mc.font('Regular', 22), mc.font('Bold', 22)
            for label, body in (('Pasiva:', passive[pj]), ('Objetos:', items)):
                for k, line in enumerate(mc.wrap(d, f'{label} {body}', text, 342)):
                    x = 233
                    if k == 0:
                        d.text((x, y), label, font=bold, fill=color)
                        x, line = x + d.textlength(label + ' ', font=bold), line[len(label) + 1:]
                    d.text((x, y), line, font=text, fill=color)
                    y += 26
                y += 26
        sheet.paste(im, ((i % 3) * 600, (i // 3) * 400))
    sheet.save(f'{OUT}/characters_v4.jpg', quality=90)


if __name__ == '__main__':
    v = variant()
    monsters(v['monsters'])
    characters(v['passive'])
