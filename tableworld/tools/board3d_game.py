"""Makes the board of the v4 table ready for the game: tableworld/assets/tablero_{coliseo,izquierdo,derecho,inferior}.glb

    python tableworld/tools/board3d_game.py <library> <work folder> [out=<folder>] [tex=4096] [samples=96] [pack=1]

<library> is the folder that board3d_assets.py fills. Blender builds the board (board3d.py) and bakes it (board3d_bake.py)
into the work folder; pack=1 skips that and only writes the files again from what is there. Each piece is one GLB in metres,
all four around the same centre: one texture with its light, one with what glows, and up to 24 parts, because the game wraps
each part of a model in one solid without hollows (a model with more parts gets a plain box).

What glows (runes, crystals, windows, flames) is drawn without the table's light and brighter than white, so the game's bloom
catches it. Emission would be the usual way, but a built copy of the game does not draw it: only the Unity editor does.
"""
import io
import json
import os
import struct
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
BLENDER = os.environ.get('BLENDER', r'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe')
PIECES = ('coliseo', 'izquierdo', 'derecho', 'inferior')
SCALE, SINK = .044, .0045          # metres per unit of the board; how deep it stands in the table, so the sand is almost level
LIGHT, CONTRAST, SATURATION = .86, 1.22, 1.12   # of the picture the bake gives
GLOW, FIRELIGHT = 1.0, .5
GLOWS = .5                        # from here on a surface is drawn as light
SHINE = 1.9                       # how far above white the glow goes


def srgb(x):
    return np.where(x <= .0031308, x * 12.92, 1.055 * np.power(np.maximum(x, .0031308), 1 / 2.4) - .055)


def shoulder(x, knee=.55):
    """Leaves the darks alone and bends the brightest towards white instead of cutting them."""
    return np.where(x < knee, x, knee + (1 - knee) * (1 - np.exp(-(x - knee) / (1 - knee))))


def jpeg(x, quality, size=None):
    im = Image.fromarray((srgb(np.clip(x, 0, 1)) * 255 + .5).astype(np.uint8)[::-1])
    if size:
        im = im.resize((size, size), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, 'JPEG', quality=quality, subsampling=0 if quality > 90 else 2, optimize=True)
    return b.getvalue()


class Glb:
    """A small glTF writer: whole positions, normals in 4 bytes and texture places in 4 (KHR_mesh_quantization)."""

    def __init__(self):
        self.bin, self.views, self.acc, self.meshes, self.nodes = bytearray(), [], [], [], []
        self.images, self.materials = [], []

    def view(self, data, target=None):
        while len(self.bin) % 4:
            self.bin.append(0)
        v = {'buffer': 0, 'byteOffset': len(self.bin), 'byteLength': len(data)}
        if target:
            v['target'] = target
        self.bin += data
        self.views.append(v)
        return len(self.views) - 1

    def accessor(self, a, kind, comp, normal=False, target=34962, box=False):
        d = {'bufferView': self.view(a.tobytes(), target), 'componentType': comp, 'count': len(a), 'type': kind}
        if normal:
            d['normalized'] = True
        if box:
            d['min'], d['max'] = a.min(0).tolist(), a.max(0).tolist()
        self.acc.append(d)
        return len(self.acc) - 1

    def image(self, data, mime):
        self.images.append({'bufferView': self.view(data), 'mimeType': mime})
        return len(self.images) - 1

    def mesh(self, name, p, n, uv, material, glowing=None):
        """p, n, uv: one row per corner of each triangle; equal corners become one. The triangles marked in glowing get the next material."""
        p = np.stack([-p[:, 0], p[:, 2], p[:, 1]], 1)           # the game turns glTF back to x east, y up, z north
        n = np.stack([-n[:, 0], n[:, 2], n[:, 1]], 1)
        n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        q = np.zeros(len(p), dtype=[('p', '<f4', 3), ('n', 'i1', 4), ('t', '<u2', 2)])
        q['p'] = np.round(p, 6)
        q['n'][:, :3] = np.round(n * 127)
        q['t'] = np.round(np.clip(np.stack([uv[:, 0], 1 - uv[:, 1]], 1), 0, 1) * 65535)
        u, idx = np.unique(q, return_inverse=True)
        tri = idx.reshape(-1, 3)
        real = (tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 0] != tri[:, 2])
        glowing = np.zeros(len(tri), bool) if glowing is None else glowing
        small = len(u) < 65536
        attributes = {'POSITION': self.accessor(u['p'], 'VEC3', 5126, box=True), 'NORMAL': self.accessor(u['n'].copy(), 'VEC3', 5120, True),
                      'TEXCOORD_0': self.accessor(u['t'].copy(), 'VEC2', 5123, True)}
        self.views[self.acc[attributes['NORMAL']]['bufferView']]['byteStride'] = 4
        primitives = []
        for k, those in enumerate((tri[real & ~glowing], tri[real & glowing])):
            if len(those):
                index = self.accessor(those.ravel().astype('<u2' if small else '<u4'), 'SCALAR', 5123 if small else 5125, target=34963)
                primitives.append({'attributes': attributes, 'indices': index, 'material': material + k})
        self.meshes.append({'name': name, 'primitives': primitives})
        self.nodes.append({'name': name, 'mesh': len(self.meshes) - 1})
        return int(real.sum())

    def write(self, path):
        doc = {'asset': {'version': '2.0', 'generator': 'tornaris board3d_game.py'}, 'scene': 0, 'scenes': [{'nodes': list(range(len(self.nodes)))}],
               'extensionsUsed': ['KHR_mesh_quantization', 'KHR_materials_unlit'], 'extensionsRequired': ['KHR_mesh_quantization'],
               'nodes': self.nodes, 'meshes': self.meshes, 'materials': self.materials, 'accessors': self.acc, 'bufferViews': self.views,
               'images': self.images, 'samplers': [{'magFilter': 9729, 'minFilter': 9987, 'wrapS': 33071, 'wrapT': 33071}],
               'textures': [{'source': i, 'sampler': 0} for i in range(len(self.images))]}
        while len(self.bin) % 4:
            self.bin.append(0)
        doc['buffers'] = [{'byteLength': len(self.bin)}]
        j = json.dumps(doc, separators=(',', ':')).encode()
        j += b' ' * (-len(j) % 4)
        with open(path, 'wb') as f:
            f.write(struct.pack('<III', 0x46546C67, 2, 28 + len(j) + len(self.bin)) + struct.pack('<II', len(j), 0x4E4F534A) + j
                    + struct.pack('<II', len(self.bin), 0x004E4942) + self.bin)


def flame_picture():
    """Golden at the bottom, red at the tip, where it fades out."""
    t = np.linspace(0, 1, 128)[:, None]
    stops = np.array([0, .2, .55, 1.0])
    colours = np.array([[1, .66, .24], [1, .42, .07], [1, .16, .012], [.5, .03, .002]])
    c = srgb(np.concatenate([np.interp(t, stops, colours[:, i]) for i in range(3)], 1)) * 255
    alpha = 235 * np.clip((1.0 - t) / .6, 0, 1) * np.clip(t / .08 + .3, 0, 1)
    b = io.BytesIO()
    Image.fromarray(np.repeat(np.concatenate([c, alpha], 1)[:, None, :], 8, 1).astype(np.uint8), 'RGBA').save(b, 'PNG')
    return b.getvalue()


def colours(light, fire, glow, places):
    """From what the bake gives, in linear light, to the two pictures of a model and the triangles that glow."""
    grey = light.mean(2, keepdims=True)
    light = np.maximum(grey + (light - grey) * SATURATION, 0)
    light = shoulder(.3 * (light / .3) ** CONTRAST)
    much = glow.max(2, keepdims=True)
    light = shoulder(light + fire + np.where(much > GLOWS, 0, glow * 1.5))
    glow = glow / np.maximum(much, 1e-6) * shoulder(much * GLOW)        # keeps its colour however strong it is
    glow = np.maximum(glow, 0) ** 1.35
    tex = light.shape[0]
    at = np.clip((places.reshape(-1, 3, 2).mean(1) * tex).astype(int), 0, tex - 1)
    return light, glow, much[at[:, 1], at[:, 0], 0] > GLOWS


UNLIT = {'extensions': {'KHR_materials_unlit': {}}, 'doubleSided': True}


def bare(texture):
    return {'baseColorTexture': {'index': texture}, 'baseColorFactor': [SHINE] * 3 + [1], 'metallicFactor': 0, 'roughnessFactor': 1}


def materials(g, light, glow):
    base, bright = g.image(jpeg(light, 88), 'image/jpeg'), g.image(jpeg(glow, 86, light.shape[0] // 2), 'image/jpeg')
    return [{'name': 'pintura', 'doubleSided': True, 'pbrMetallicRoughness': {'baseColorTexture': {'index': base}, 'metallicFactor': 0, 'roughnessFactor': .92}},
            {'name': 'brillo', 'pbrMetallicRoughness': bare(bright), **UNLIT}]


def pack(work, out, name):
    d = np.load(f'{work}/{name}.npz')
    light, fire, glow = (np.load(f'{work}/{name}_{k}.npy').astype(np.float32) for k in ('luz', 'fuego', 'brillo'))
    light, glow, glowing = colours(light * LIGHT, fire * FIRELIGHT, glow, d['a'])
    g = Glb()
    g.materials = materials(g, light, glow)
    flame = g.image(flame_picture(), 'image/png')
    g.materials.append({'name': 'llamas', 'alphaMode': 'BLEND', 'pbrMetallicRoughness': bare(flame), **UNLIT})

    def place(p):
        q = p.reshape(-1, 3) * SCALE
        q[:, 2] -= SINK
        return q
    n = 0
    for k in np.unique(d['part']):
        s = d['part'] == k
        n += g.mesh(f'parte_{k}', place(d['p'][s]), d['n'][s].reshape(-1, 3), d['a'][s].reshape(-1, 2), 0, glowing[s])
    for k in np.unique(d['fpart']):
        s = d['fpart'] == k
        t = d['ft'][s].reshape(-1)
        p = place(d['fp'][s])
        g.mesh(f'llama_{k}', p, np.tile([0, 0, 1.0], (len(p), 1)), np.stack([np.full(len(t), .5), 1 - np.clip(t, .01, .99)], 1), 2)
    if len(g.meshes) > 24:
        raise SystemExit(f'{name}: {len(g.meshes)} parts, the game takes 24')
    path = f'{out}/tablero_{name}.glb'
    g.write(path)
    return f'{name}: {n} triangles, {len(g.meshes)} parts, {os.path.getsize(path) / 1e6:.1f} MB'


def main():
    library, work = sys.argv[1:3]
    opt = dict(a.split('=', 1) for a in sys.argv[3:])
    out = opt.pop('out', os.path.join(HERE, '..', 'assets'))
    only = opt.pop('pack', None)
    if not only:
        cmd = [BLENDER, '-b', '--factory-startup', '-P', os.path.join(HERE, 'board3d_bake.py'), '--', library, work] + [f'{k}={v}' for k, v in opt.items()]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace')
        for line in p.stdout:
            if line.startswith(('[', 'Trace', '  File')) or 'Error' in line:
                print(line.rstrip(), flush=True)
        if p.wait():
            raise SystemExit('Blender failed')
    for name in PIECES:
        print(pack(work, out, name), flush=True)


if __name__ == '__main__':
    main()
