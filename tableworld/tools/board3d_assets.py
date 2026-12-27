# Fills the library board3d.py builds the board from:
#
#   python tableworld/tools/board3d_assets.py <library>
#
# Models and textures come from Poly Haven (CC0: free for any use), the font from Google Fonts (Cinzel Decorative, OFL),
# and logo.png is cut out of assets/board-final.png. About 0.2 GB, so it stays out of the repository.
import json
import os
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

LIB = sys.argv[1]
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
MODELS = '''gothic_statue large_castle_door lion_head bull_head kite_shield ornate_war_hammer ornate_medieval_mace antique_estoc
treasure_chest wooden_barrels_01 wine_barrel_01 wooden_crate_01 brass_goblets brass_vase_03 brass_pot_01
namaqualand_boulder_03 rock_moss_set_01 rock_moss_set_02 fern_02 picke_dirty_01 wooden_axe brass_candleholders
cross_pein_hammer'''.split()
TEXTURES = '''large_sandstone_blocks_01 medieval_blocks_03 castle_wall_slates rock_boulder_cracked rock_pitted_mossy gravelly_sand
forest_ground_04 rocky_terrain_02 marble_rock_01 dark_rock_02 roof_slates_03 medieval_wood weathered_brown_planks
velour_velvet rough_linen bark_brown_02 worn_rock_natural_01'''.split()
FONT = 'https://raw.githubusercontent.com/google/fonts/main/ofl/cinzeldecorative/CinzelDecorative-Black.ttf'


def grab(url, path=None):
    if path and os.path.exists(path):
        return
    for tries in range(4):
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'board-prototype/1.0'}), timeout=90).read()
            break
        except OSError:
            if tries == 3:
                raise
    if not path:
        return data
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


def model(name):
    kinds = json.loads(grab(f'https://api.polyhaven.com/files/{name}'))['gltf']
    size = '2k' if name in ('gothic_statue', 'large_castle_door') else '1k'
    f = kinds[size]['gltf']
    return [(f['url'], f'{LIB}/m/{name}/{name}.gltf')] + [(v['url'], f'{LIB}/m/{name}/{k}') for k, v in f['include'].items()]


def texture(name):
    kinds = json.loads(grab(f'https://api.polyhaven.com/files/{name}'))
    return [(kinds[k]['2k']['jpg']['url'], f'{LIB}/t/{name}_{short}.jpg') for k, short in (('Diffuse', 'col'), ('Rough', 'rou'), ('Displacement', 'dis'))]


def logo():
    im = Image.open(os.path.join(ROOT, 'assets', 'board-final.png')).convert('RGB').crop((1330, 1730, 2670, 2130))
    a = np.asarray(im).astype(int)
    sand = Image.fromarray((((a[..., 0] - a[..., 2] > 45) & (a[..., 0] > 95)) * 255).astype('uint8')).copy()
    w, h = sand.size
    for p in ((2, 2), (w - 3, 2), (2, h - 3), (w - 3, h - 3), (w // 2, 8), (w // 2, h - 8), (520, 170), (1030, 170), (520, 185), (1020, 185)):
        if sand.getpixel(p) == 255:
            ImageDraw.floodfill(sand, p, 128)
    alpha = Image.fromarray(((np.asarray(sand) != 128) * 255).astype('uint8'))
    im.putalpha(alpha.filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1)))
    im.save(f'{LIB}/logo.png')


os.makedirs(LIB, exist_ok=True)
with ThreadPoolExecutor(12) as pool:
    jobs = [j for r in pool.map(lambda q: q[0](q[1]), [(model, m) for m in MODELS] + [(texture, t) for t in TEXTURES]) for j in r]
    list(pool.map(lambda j: grab(*j), jobs + [(FONT, f'{LIB}/CinzelDecorative-Black.ttf')]))
logo()
print(len(jobs), 'files in', LIB)
