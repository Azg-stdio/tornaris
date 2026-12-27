"""The monster of the v4 table, one figure for all of them: tableworld/assets/figura_monstruo.glb

    python tableworld/tools/figure3d.py <work folder> [look=1] [res=26] [tex=2048] [samples=128] [out=<folder>]

A horned beast 9 cm tall on a rock 6 cm wide, looking south. Blender sculpts it (a distance field turned into a mesh, plus
horns, fur, claws and chains), paints it and bakes its light into one texture, as the board does; board3d_game.py knows how
the game wants it. look=1 stops after three pictures in the work folder. 1 unit = 1 cm.
"""
import math
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
try:
    import bmesh
    import bpy
except ImportError:
    bpy = None


# --- the body, as a distance field --------------------------------------------------------------------------------------
LO, HI = np.array([-4.4, -3.9, .2]), np.array([4.4, 3.9, 9.0])


class Clay:
    def __init__(self, res):
        self.res = res
        self.n = np.ceil((HI - LO) * res).astype(int)
        self.d = np.full(self.n, .6, 'f')

    def _near(self, lo, hi):
        a = np.clip(((lo - LO) * self.res).astype(int), 0, self.n)
        b = np.clip(((hi - LO) * self.res).astype(int) + 2, 0, self.n)
        cut = tuple(slice(i, j) for i, j in zip(a, b))
        axes = [(np.arange(i, j) / self.res + l).astype('f') for i, j, l in zip(a, b, LO)]
        return cut, np.meshgrid(*axes, indexing='ij', sparse=True)

    def _join(self, cut, d, k):
        old = self.d[cut]
        h = np.maximum(k - np.abs(old - d), 0) / k
        self.d[cut] = np.minimum(old, d) - h * h * k / 4

    def limb(self, p, q, r1, r2, k=.2):
        """From p to q, r1 thick at one end and r2 at the other, melted into what is there over a width of k."""
        p, q = np.array(p, 'f'), np.array(q, 'f')
        m = max(r1, r2) + k + .3
        cut, (x, y, z) = self._near(np.minimum(p, q) - m, np.maximum(p, q) + m)
        v = q - p
        t = np.clip(((x - p[0]) * v[0] + (y - p[1]) * v[1] + (z - p[2]) * v[2]) / (v @ v), 0, 1)
        d = np.sqrt((x - p[0] - t * v[0]) ** 2 + (y - p[1] - t * v[1]) ** 2 + (z - p[2] - t * v[2]) ** 2) - (r1 + (r2 - r1) * t)
        self._join(cut, d, k)

    def lump(self, c, r, k=.2, carve=False):
        c, r = np.array(c, 'f'), np.array(r, 'f')
        m = r + k + .3
        cut, (x, y, z) = self._near(c - m, c + m)
        a, b, e = (x - c[0]) / r[0], (y - c[1]) / r[1], (z - c[2]) / r[2]
        k0 = np.sqrt(a * a + b * b + e * e)
        k1 = np.sqrt((a / r[0]) ** 2 + (b / r[1]) ** 2 + (e / r[2]) ** 2)
        d = k0 * (k0 - 1) / np.maximum(k1, 1e-6)
        if carve:
            old = self.d[cut]
            h = np.maximum(k - np.abs(old + d), 0) / k
            self.d[cut] = np.maximum(old, -d) + h * h * k / 4
        else:
            self._join(cut, d, k)

    def rough(self, size, amount, seed):
        """Skin: smooth noise with lumps of the given size."""
        rng = np.random.default_rng(seed)
        m = (self.n / (size * self.res)).astype(int) + 3
        g = rng.standard_normal(m).astype('f')
        for ax in range(3):
            t = np.arange(self.n[ax]) / (size * self.res)
            i = t.astype(int)
            f = (t - i).astype('f')
            f = f * f * (3 - 2 * f)
            shape = [1, 1, 1]
            shape[ax] = -1
            g = np.take(g, i, ax) * (1 - f.reshape(shape)) + np.take(g, i + 1, ax) * f.reshape(shape)
        self.d += g * amount

    def mesh(self):
        import openvdb
        grid = openvdb.FloatGrid(1.0)
        grid.copyFromArray(self.d)
        v, tri, quad = grid.convertToPolygons(0.0, 0.0)
        return v / self.res + LO, [tuple(f) for f in tri.tolist()] + [tuple(f) for f in quad.tolist()]


def unit(v):
    v = np.array(v, float)
    return v / np.linalg.norm(v)


SHAPES = {}         # material -> (vertices, faces) of what is not clay
WRISTS = []


def put(mat, verts, faces):
    vs, fs = SHAPES.setdefault(mat, ([], []))
    n = len(vs)
    vs.extend(tuple(map(float, v)) for v in verts)
    fs.extend(tuple(i + n for i in f) for f in faces)


def curve(points, m):
    """A smooth line through the points (Catmull-Rom)."""
    p = [np.array(q, float) for q in points]
    p = [2 * p[0] - p[1]] + p + [2 * p[-1] - p[-2]]
    out = []
    for i in range(1, len(p) - 2):
        for t in np.arange(m) / m:
            a, b, c, d = p[i - 1:i + 3]
            out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return out + [p[-2]]


def horn(mat, points, r, sides=8, steps=5, rings=0.0, flat=1.0, power=.8, turn=0.0):
    """A pointed tube along the points: horns, claws, teeth, spikes and locks of fur."""
    line = curve(points, steps) if steps > 1 else [np.array(p, float) for p in points]
    n = len(line)
    up = unit(np.cross(line[1] - line[0], (.3, .2, 1)))
    verts, faces = [], []
    for i, c in enumerate(line[:-1]):
        t = unit(line[min(i + 1, n - 1)] - line[max(i - 1, 0)])
        up = unit(up - t * (up @ t))
        side = np.cross(t, up)
        w = r * (1 - i / (n - 1)) ** power * (1 + rings * (i % 2))
        verts += [c + up * math.cos(turn + 2 * math.pi * k / sides) * w + side * math.sin(turn + 2 * math.pi * k / sides) * w * flat for k in range(sides)]
    verts.append(line[-1])
    tip = len(verts) - 1
    for i in range(n - 2):
        faces += [(i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k) for k in range(sides)]
    faces += [((n - 2) * sides + k, (n - 2) * sides + (k + 1) % sides, tip) for k in range(sides)]
    put(mat, verts, faces)


def ring(mat, c, axis, r, t, sides=20, thick=6, stretch=1.0, wide=1.0):
    """A torus: shackles and the links of a chain."""
    axis = unit(axis)
    a = unit(np.cross(axis, (.2, .9, .35)))
    b = np.cross(axis, a)
    verts, faces = [], []
    for i in range(sides):
        u = 2 * math.pi * i / sides
        out = a * math.cos(u) * stretch + b * math.sin(u)
        for k in range(thick):
            w = 2 * math.pi * (k + .5) / thick
            verts.append(np.array(c) + out * r + unit(out) * math.cos(w) * t + axis * math.sin(w) * t * wide)
            faces.append((i * thick + k, i * thick + (k + 1) % thick, ((i + 1) % sides) * thick + (k + 1) % thick, ((i + 1) % sides) * thick + k))
    put(mat, verts, [f[::-1] for f in faces])


def ball(mat, c, r, n=10):
    r = np.broadcast_to(r, 3)
    v = [np.array(c) + r * (math.sin(math.pi * i / n) * math.cos(2 * math.pi * j / n), math.sin(math.pi * i / n) * math.sin(2 * math.pi * j / n), math.cos(math.pi * i / n))
         for i in range(n + 1) for j in range(n)]
    put(mat, v, [(i * n + j, (i + 1) * n + j, (i + 1) * n + (j + 1) % n, i * n + (j + 1) % n) for i in range(n) for j in range(n)])


def hand(c, wrist, ahead, palm, s, spread=1.0):
    """Four fingers and a thumb, each ending in a claw."""
    wrist, ahead, palm = np.array(wrist, float), unit(ahead), unit(palm)
    side = np.cross(ahead, palm) * s
    mid = wrist + ahead * .42
    c.limb(wrist, mid, .3, .36, .15)
    c.lump(mid, (.4, .4, .36), .15)
    for i, o in enumerate((-1.5, -.5, .5, 1.5)):
        a = mid + side * o * .23 + ahead * (.2 - abs(o) * .05)
        b = a + ahead * .5 + side * o * .16 * spread - palm * .1
        e = b + ahead * .34 + side * o * .1 * spread + palm * .12
        c.limb(a, b, .18, .165, .09)
        c.limb(b, e, .165, .13, .07)
        horn('claw', [e - ahead * .1, e + ahead * .34 + side * o * .04 + palm * .08, e + ahead * .62 + side * o * .05 + palm * .36], .14, 7, 3)
    a = mid - side * .34
    b = a - side * .3 + ahead * .16 + palm * .12
    e = b + ahead * .28 + palm * .14
    c.limb(a, b, .2, .16, .1)
    c.limb(b, e, .16, .13, .07)
    horn('claw', [e - ahead * .1, e + ahead * .2 + palm * .1, e + ahead * .32 + palm * .38], .13, 7, 3)


def beast(res):
    c = Clay(res)
    # trunk
    c.lump((0, .45, 3.35), (1.0, .85, .8))
    c.limb((0, .35, 3.6), (0, -.1, 4.8), .8, .98, .3)
    c.lump((0, -.2, 5.35), (1.6, 1.08, 1.12), .35)
    c.lump((0, .5, 5.8), (1.6, 1.0, 1.0), .35)
    for s in (-1, 1):
        c.lump((s * .66, -1.04, 5.36), (.74, .46, .54), .06)                       # chest
        c.lump((s * 1.12, -.3, 4.7), (.4, .7, .75), .14)                          # flank
        for i, (y, z) in enumerate(((-.96, 4.62), (-.82, 4.22), (-.66, 3.84))):    # belly
            c.lump((s * .27, y, z), (.26, .17, .19), .07)
        c.limb((s * .3, -.5, 6.55), (s * 1.6, .05, 6.2), .5, .52, .2)
        c.lump((s * 1.98, -.1, 5.85), (.8, .76, .88), .07)                       # shoulder
        # leg, on its toes
        c.limb((s * .62, .4, 3.3), (s * 1.4, -.45, 2.45), .82, .56, .2)
        c.lump((s * 1.15, -.55, 2.95), (.48, .42, .64), .07)
        c.lump((s * .72, -.42, 2.85), (.3, .34, .5), .07)
        c.limb((s * 1.4, -.45, 2.4), (s * 1.35, .55, 1.6), .48, .29, .12)
        c.lump((s * 1.42, .22, 2.05), (.34, .36, .46), .14)
        foot = np.array((s * 1.5, -.3, .98))
        c.limb((s * 1.35, .55, 1.6), foot, .29, .32, .12)
        for o in (-1, 0, 1):
            tip = foot + (s * .12 + o * .34, -.62 + abs(o) * .14, -.12)
            c.limb(foot + (o * .1, 0, 0), tip, .27, .2, .09)
            horn('claw', [tip + (0, .1, .05), tip + (o * .06, -.24, .04), tip + (o * .1, -.48, -.17)], .17, 7, 3)
        horn('claw', [(s * 1.35, .6, 1.62), (s * 1.38, .95, 1.6), (s * 1.4, 1.15, 1.42)], .14, 7, 3)
    # head: low, ahead of the shoulders, roaring
    c.limb((0, -.1, 6.2), (0, -1.3, 6.45), .8, .62, .3)
    c.lump((0, -1.65, 6.55), (.62, .7, .56), .2)
    c.limb((0, -2.0, 6.36), (0, -2.68, 6.16), .42, .3, .15)
    c.lump((0, -2.86, 6.3), (.22, .16, .14), .1)
    c.limb((0, -1.6, 5.98), (0, -2.52, 5.38), .42, .25, .12)
    for s in (-1, 1):
        c.limb((s * .1, -2.36, 6.66), (s * .62, -1.95, 7.02), .15, .2, .07)       # brow
        c.limb((s * .5, -1.75, 6.3), (s * .28, -2.5, 6.12), .26, .19, .1)         # cheek
        c.limb((s * .42, -1.55, 6.0), (s * .2, -2.4, 5.42), .22, .15, .08)        # jaw
        c.limb((s * .5, -1.5, 6.75), (s * 1.0, -1.05, 6.85), .18, .05, .1)        # ear
    c.lump((0, -2.42, 5.8), (.3, .78, .2), .06, carve=True)
    for s in (-1, 1):
        c.limb((s * .14, -2.5, 6.42), (s * .5, -2.0, 6.42), .12, .16, .08)
        c.lump((s * .33, -2.3, 6.55), (.17, .13, .08), .04, carve=True)
        c.lump((s * .1, -3.0, 6.3), (.06, .09, .05), .03, carve=True)
        ball('eye', (s * .32, -2.22, 6.555), (.13, .1, .075))
        horn('horn', [(s * .4, -1.45, 6.9), (s * 1.0, -1.2, 7.3), (s * 1.62, -1.15, 7.75), (s * 1.75, -1.4, 8.4), (s * 1.42, -1.85, 8.95)], .33, 12, 7, rings=.09, power=.62)
        horn('claw', [(s * .22, -1.95, 7.0), (s * .34, -1.95, 7.35), (s * .36, -2.12, 7.62)], .13, 7, 3)
        for i, (x, y, l) in enumerate(((.13, -2.86, .2), (.27, -2.62, .4), (.31, -2.34, .24), (.33, -2.1, .2))):
            horn('tooth', [(s * x, y, 6.0), (s * x * 1.05, y - .03, 6.0 - l * .6), (s * x * .95, y - .02, 5.98 - l)], .07 + l * .06, 6, 2)
        for i, (x, y, z, l) in enumerate(((.1, -2.68, 5.48, .2), (.21, -2.52, 5.52, .36), (.26, -2.24, 5.64, .2), (.3, -2.0, 5.76, .16))):
            horn('tooth', [(s * x, y, z), (s * x * 1.1, y - .04, z + l * .6), (s * x, y - .03, z + l)], .07 + l * .05, 6, 2)
    ball('mouth', (0, -2.0, 5.85), (.27, .42, .17))
    # arms: one reaches for the prey, the other is about to strike
    for s, elbow, wrist, ahead, palm in ((-1, (-2.95, .3, 4.5), (-2.8, -1.1, 3.6), (.12, -.95, -.3), (.5, -.1, -.85)),
                                         (1, (3.05, .1, 5.7), (3.25, -.8, 6.95), (.05, -.42, .9), (-.15, -.9, -.4))):
        top, elbow, wrist = np.array((s * 1.95, -.1, 5.75)), np.array(elbow), np.array(wrist)
        c.limb(top, elbow, .6, .42, .14)
        c.lump(top * .5 + elbow * .5 + (0, -.24, .06), (.46, .46, .5), .07)
        c.limb(elbow, wrist, .42, .27, .1)
        c.lump(elbow * .68 + wrist * .32, (.5, .48, .5), .08)
        horn('claw', [elbow + (s * .1, .15, 0), elbow + (s * .3, .55, .1), elbow + (s * .38, .8, .35)], .17, 7, 3)
        hand(c, wrist, ahead, palm, s, 1.0 if s < 0 else 1.8)
        WRISTS.append((elbow * .2 + wrist * .8, wrist - elbow))
    tail = curve([(0, 1.0, 3.3), (.1, 1.75, 2.7), (.55, 2.35, 1.85), (1.35, 2.5, 1.25), (2.2, 2.0, 1.1), (2.65, 1.15, 1.25), (2.6, .45, 1.6)], 4)
    for i in range(len(tail) - 1):
        a, b = (1 - i / len(tail)), (1 - (i + 1) / len(tail))
        c.limb(tail[i], tail[i + 1], .08 + .5 * a, .08 + .5 * b, .12)
    horn('claw', [tail[-2], tail[-1] + (0, -.15, .2), tail[-1] + (-.05, -.35, .75)], .2, 8, 3, flat=.6)
    c.rough(.32, .02, 1)
    c.rough(.14, .011, 2)
    # spikes down the back
    back = [((0, -.55, 7.05), .6), ((0, .05, 7.0), .85), ((0, .65, 6.85), 1.0), ((0, 1.15, 6.4), 1.0), ((0, 1.4, 5.75), .85), ((0, 1.2, 5.0), .7), ((0, 1.1, 4.3), .6), ((0, 1.25, 3.65), .5)]
    for p, l in back:
        out = unit((0, p[1] + .3, p[2] - 5.0))
        p = np.array(p) - out * .3
        horn('claw', [p, p + out * l * .7 + (0, .06, -.02), p + out * l * 1.15 + (0, .22, -.2)], .26 * l ** .5, 7, 3, flat=.6)
    for i in range(2, len(tail) - 3, 3):
        t = unit(tail[i + 1] - tail[i])
        out = unit(np.array((0, 0, 1.0)) - t * t[2])
        a = .08 + .5 * (1 - i / len(tail))
        horn('claw', [tail[i] + out * a * .7, tail[i] + out * (a + .25) + t * .06, tail[i] + out * (a + .42) + t * .2], .14, 6, 2, flat=.6)
    for w, axis in WRISTS:
        ring('iron', w, axis, .4, .1, 22, 6, wide=1.7)
        p = w + (0, 0, -.42)
        for i in range(5):
            ring('iron', p + (0, 0, -.27 * i), (1, 0, 0) if i % 2 else (.2, 1, 0), .13, .042, 10, 5, stretch=1.0)
    return c


def fur(v, nor, rng):
    """Locks where the beast has a mane: neck, shoulders and back, the loins, and above the feet."""
    x, y, z = v.T
    ax = np.abs(x)
    mane = (z > 4.9) & (z < 7.5) & (y > -1.5) & (ax < 1.7) & ((y > .15) | (z > 6.45)) & (nor[:, 2] > -.45) & (ax < 1.9 - .5 * np.clip(5.9 - z, 0, 2))
    beard = (z < 5.75) & (z > 5.2) & (y < -1.5) & (ax < .35) & (nor[:, 2] < -.2)
    loins = (z > 3.0) & (z < 3.75) & (ax < 1.15) & (y < 1.2)
    hocks = (z > 1.35) & (z < 1.9) & (ax > 1.0) & (y > .2) & (ax < 1.8) & (np.hypot(ax - 1.37, y - .55) < .55)
    fore = np.zeros(len(v), bool)
    for w, axis in WRISTS:
        a = unit(axis)
        t = (v - w) @ a
        fore |= (t > -.95) & (t < -.2) & (np.linalg.norm(v - w - t[:, None] * a, axis=1) < .75) & (nor[:, 1] > -.1)
    for where, n, way, l0, l1, r in ((mane, 1000, (0, .8, -.5), .55, 1.0, .15), (beard, 45, (0, -.1, -1), .3, .6, .08), (loins, 260, (0, .05, -1), .6, 1.0, .12),
                                     (hocks, 90, (0, .5, -.9), .3, .5, .08), (fore, 120, (0, .6, -.8), .3, .5, .08)):
        i = np.nonzero(where)[0]
        for k in rng.choice(i, min(n, len(i)), replace=False):
            l, p, m = rng.uniform(l0, l1), v[k], nor[k]
            w = np.array(way) + rng.normal(0, .22, 3)
            w = unit(w - m * min(w @ m, 0) * 1.0)           # along the skin, never into it
            a = unit(m * .55 + w)
            horn('fur', [p - m * .08, p + a * l * .5, p + a * l * .62 + unit(w + (0, 0, -.35)) * l * .55], r * rng.uniform(.7, 1.15), 4, 1, power=.75, turn=rng.uniform(0, 1.5))


def rock(res):
    c = Clay(res)
    rng = np.random.default_rng(5)
    LOW = .0
    cut, (x, y, z) = c._near(LO, HI)
    a = np.arctan2(y, x)
    edge = 2.92 + .1 * np.sin(a * 3 + 1) + .07 * np.sin(a * 7) + .05 * np.sin(a * 13 + 2)
    top = .62 + .05 * np.sin(x * 2.1 + 1) * np.cos(y * 1.7)
    side = np.sqrt(x * x + y * y) - edge + np.maximum(z - .3, 0) * .45
    c.d = np.maximum(side, z - top).astype('f')
    for _ in range(16):
        g, r = rng.uniform(0, 6.28), rng.uniform(2.1, 2.75)
        w = rng.uniform(.18, .42)
        c.lump((r * math.cos(g), r * math.sin(g), .55), (w, w * rng.uniform(.6, 1), w * rng.uniform(.5, 1.1)), .05)
    c.rough(.5, .05, 11)
    c.rough(.2, .025, 12)
    return c


# --- paint -----------------------------------------------------------------------------------------------------------------
def rgb(h):
    v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in v) + (1,)


def material(name, dark, mid, light, scale=3.0, bump=.35, cracks=None, height=None, emit=None, mottle=.55):
    """Three tones by how much each point sticks out (as a brush paints a miniature), broken up by noise."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    new, link = t.nodes.new, t.links.new
    b = next(n for n in t.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Roughness'].default_value = .85
    b.inputs['Specular IOR Level'].default_value = .2
    if emit:
        b.inputs['Base Color'].default_value = (0, 0, 0, 1)
        b.inputs['Emission Color'].default_value = rgb(emit[0])
        b.inputs['Emission Strength'].default_value = emit[1]
        return m
    geo, noise = new('ShaderNodeNewGeometry'), new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value, noise.inputs['Detail'].default_value = scale, 8
    link(geo.outputs['Position'], noise.inputs['Vector'])

    def maths(op, a, k):
        n = new('ShaderNodeMath')
        n.operation = op
        for s, v in zip(n.inputs, (a, k)):
            if isinstance(v, (int, float)):
                s.default_value = v
            else:
                link(v, s)
        return n.outputs[0]
    level = maths('ADD', maths('ADD', maths('MULTIPLY', maths('SUBTRACT', geo.outputs['Pointiness'], .5), 5.5), maths('MULTIPLY', noise.outputs[0], mottle)), .5 - .5 * mottle)
    if height:      # lighter towards the top of the figure, darker below
        s = new('ShaderNodeSeparateXYZ')
        link(geo.outputs['Position'], s.inputs[0])
        level = maths('ADD', level, maths('MULTIPLY', maths('SUBTRACT', s.outputs[2], height[0]), height[1]))
    ramp = new('ShaderNodeValToRGB')
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = .28, rgb(dark)
    e[1].position, e[1].color = .82, rgb(light)
    q = e.new(.52)
    q.color = rgb(mid)
    link(level, ramp.inputs[0])
    link(ramp.outputs[0], b.inputs['Base Color'])
    bp, fine = new('ShaderNodeBump'), new('ShaderNodeTexNoise')
    fine.inputs['Scale'].default_value, fine.inputs['Detail'].default_value = scale * 4, 6
    link(geo.outputs['Position'], fine.inputs['Vector'])
    link(fine.outputs[0], bp.inputs['Height'])
    bp.inputs['Strength'].default_value, bp.inputs['Distance'].default_value = bump, .05
    link(bp.outputs[0], b.inputs['Normal'])
    if cracks:      # fire under the skin, only where the noise lets it out
        size, width, power, z0, z1 = cracks
        v, warp, mix = new('ShaderNodeTexVoronoi'), new('ShaderNodeTexNoise'), new('ShaderNodeVectorMath')
        warp.inputs['Scale'].default_value = 2.2
        link(geo.outputs['Position'], warp.inputs['Vector'])
        mix.operation = 'MULTIPLY_ADD'
        link(warp.outputs[1], mix.inputs[0])
        mix.inputs[1].default_value = (.5, .5, .5)
        link(geo.outputs['Position'], mix.inputs[2])
        v.feature = 'DISTANCE_TO_EDGE'
        v.inputs['Scale'].default_value = size
        link(mix.outputs[0], v.inputs['Vector'])
        line = maths('MAXIMUM', maths('SUBTRACT', 1, maths('DIVIDE', v.outputs[0], width)), 0)
        where, s = new('ShaderNodeTexNoise'), new('ShaderNodeSeparateXYZ')
        where.inputs['Scale'].default_value = .75
        link(geo.outputs['Position'], where.inputs['Vector'])
        link(geo.outputs['Position'], s.inputs[0])
        out = maths('MINIMUM', maths('MAXIMUM', maths('MULTIPLY', maths('SUBTRACT', where.outputs[0], .5), 9), 0), 1)
        band = maths('MULTIPLY', maths('GREATER_THAN', s.outputs[2], z0), maths('LESS_THAN', s.outputs[2], z1))
        hot = maths('MULTIPLY', maths('MULTIPLY', line, out), band)
        fire = new('ShaderNodeValToRGB')
        fire.color_ramp.elements[0].color, fire.color_ramp.elements[1].color = rgb('#c21a02'), rgb('#ffb13a')
        link(hot, fire.inputs[0])
        link(fire.outputs[0], b.inputs['Emission Color'])
        link(maths('MULTIPLY', hot, power), b.inputs['Emission Strength'])
    return m


def solid(name, verts, faces, mat, target=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in verts], [], faces)
    b = bmesh.new()
    b.from_mesh(me)
    bmesh.ops.recalc_face_normals(b, faces=b.faces)
    b.to_mesh(me)
    b.free()
    me.materials.append(mat)
    me.polygons.foreach_set('use_smooth', np.ones(len(me.polygons), bool))
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    if target:
        n = sum(len(p.vertices) - 2 for p in me.polygons)
        if n > target:
            d = o.modifiers.new('menos', 'DECIMATE')
            d.ratio = target / n
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.modifier_apply(modifier=d.name)
    return o


def lamp(kind, loc, energy, color, size=2.0):
    d = bpy.data.lights.new('l', kind)
    d.energy, d.color = energy, color
    if kind == 'AREA':
        d.size = size
    from mathutils import Vector
    o = bpy.data.objects.new('l', d)
    o.location = loc
    o.rotation_euler = (Vector((0, 0, 4.5)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.collection.objects.link(o)


def inside():
    """What Blender runs."""
    import time
    args = sys.argv[sys.argv.index('--') + 1:]
    work, opt = args[0], dict(a.split('=', 1) for a in args[1:])
    t0 = time.time()

    def say(*a):
        print(f'[{time.time() - t0:6.1f}s]', *a, flush=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'OPTIX'
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type == 'OPTIX'
    sc.cycles.device = 'GPU'
    sc.world = bpy.data.worlds.new('w')
    sc.world.use_nodes = True
    bg = next(n for n in sc.world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs[0].default_value, bg.inputs[1].default_value = (.62, .72, 1, 1), .55
    lamp('AREA', (-5, -9, 15), 1500, (1, .86, .68), 5)
    lamp('AREA', (7, 8, 11), 900, (.42, .58, 1), 4)

    res = float(opt.get('res', 26))
    mats = {
        'skin': material('skin', '#0d0505', '#3d100e', '#a83e2a', 2.6, .5, (1.35, .045, 7, 3.5, 6.3), (4.0, .06)),
        'horn': material('horn', '#120c09', '#6f5236', '#e6d3a6', 4, .5, None, (7.75, .24), mottle=.3),
        'claw': material('claw', '#1c130d', '#8a6b48', '#efe0b8', 4, .3, mottle=.4),
        'tooth': material('tooth', '#6b5532', '#e0cf9f', '#fff6dc', 5, .1),
        'fur': material('fur', '#060505', '#1d1413', '#7d5a45', 3, .2, None, (4.6, .06), mottle=.9),
        'iron': material('iron', '#0c0d10', '#2b2d33', '#8d929c', 6, .3),
        'rock': material('rock', '#17161a', '#4a474c', '#a39d98', 2.5, .8, (1.1, .05, 8, .3, .85)),
        'eye': material('eye', '', '', '', emit=('#ffb52a', 6)),
        'mouth': material('mouth', '', '', '', emit=('#ff5a10', 3)),
    }
    body = beast(res)
    v, f = body.mesh()
    say('sculpted', len(f), 'faces')
    o = solid('cuerpo', v, f, mats['skin'], 34000)
    n = np.empty(len(o.data.vertices) * 3, 'f')
    o.data.vertices.foreach_get('normal', n)
    p = np.empty(len(o.data.vertices) * 3, 'f')
    o.data.vertices.foreach_get('co', p)
    fur(p.reshape(-1, 3).astype(float), n.reshape(-1, 3).astype(float), np.random.default_rng(4))
    v, f = rock(res * .7).mesh()
    solid('roca', v, f, mats['rock'], 7000)
    for k, (v, f) in SHAPES.items():
        solid(k, v, f, mats[k])
    parts = [o for o in bpy.data.objects if o.type == 'MESH']
    say({o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in parts})
    if 'look' in opt:
        from mathutils import Vector
        sc.cycles.samples, sc.cycles.use_denoising = 48, True
        sc.render.resolution_x, sc.render.resolution_y = 760, 860
        sc.view_settings.view_transform = 'Standard'
        cam = bpy.data.objects.new('c', bpy.data.cameras.new('c'))
        cam.data.lens = 70
        bpy.context.collection.objects.link(cam)
        sc.camera = cam
        for name, loc in (('frente', (-5, -23, 10)), ('lado', (19, -13, 13)), ('detras', (-14, 18, 15))):
            cam.location = loc
            cam.rotation_euler = (Vector((0, 0, 4.5)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
            sc.render.filepath = f'{work}/monstruo_{name}.png'
            bpy.ops.render.render(write_still=True)
        say('pictures')
        return

    # one mesh, one texture
    bpy.ops.object.select_all(action='DESELECT')
    for q in parts:
        q.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.quads_convert_to_tris()
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=.0012)
    bpy.ops.object.mode_set(mode='OBJECT')
    tex = int(opt.get('tex', 2048))
    img = bpy.data.images.new('horno', tex, tex, alpha=False, float_buffer=True)
    img.colorspace_settings.name = 'Non-Color'
    for m in o.data.materials:
        t = m.node_tree.nodes.new('ShaderNodeTexImage')
        t.image = img
        m.node_tree.nodes.active = t
    out = {}
    sc.cycles.use_denoising = False
    for name, kind, samples, kw in (('luz', 'DIFFUSE', int(opt.get('samples', 128)), {'pass_filter': {'COLOR', 'DIRECT', 'INDIRECT'}}), ('brillo', 'EMIT', 8, {})):
        sc.cycles.samples = samples
        bpy.ops.object.bake(type=kind, margin=4, margin_type='EXTEND', use_clear=True, **kw)
        a = np.empty(tex * tex * 4, 'f')
        img.pixels.foreach_get(a)
        out[name] = a.reshape(tex, tex, 4)[:, :, :3].astype(np.float16)
        say(name)
    me = o.data
    me.calc_loop_triangles()
    m = len(me.loop_triangles)
    loops, vert = np.empty(m * 3, 'i'), np.empty(m * 3, 'i')
    me.loop_triangles.foreach_get('loops', loops)
    me.loop_triangles.foreach_get('vertices', vert)
    co, cn, uv = np.empty(len(me.vertices) * 3, 'f'), np.empty(len(me.loops) * 3, 'f'), np.empty(len(me.loops) * 2, 'f')
    me.vertices.foreach_get('co', co)
    me.corner_normals.foreach_get('vector', cn)
    me.uv_layers.active.data.foreach_get('uv', uv)
    slot = np.empty(m, 'i')
    me.loop_triangles.foreach_get('material_index', slot)
    lit = np.isin(slot, [i for i, k in enumerate(me.materials) if k.name in ('eye', 'mouth')])
    np.savez(f'{work}/monstruo.npz', lit=lit, p=co.reshape(-1, 3)[vert], n=cn.reshape(-1, 3)[loops], a=uv.reshape(-1, 2)[loops], **out)


def main():
    from board3d_game import BLENDER, SATURATION, Glb, materials, shoulder
    work, opt = sys.argv[1], dict(a.split('=', 1) for a in sys.argv[2:])
    os.makedirs(work, exist_ok=True)
    out = opt.pop('out', os.path.join(HERE, '..', 'assets'))
    if not opt.pop('pack', None):
        p = subprocess.Popen([BLENDER, '-b', '--factory-startup', '-P', os.path.abspath(__file__), '--', work] + [f'{k}={v}' for k, v in opt.items()],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace')
        for line in p.stdout:
            if line.startswith(('[', 'Trace', '  File')) or 'Error' in line:
                print(line.rstrip(), flush=True)
        if p.wait():
            raise SystemExit('Blender failed')
    if 'look' in opt:
        return
    d = np.load(f'{work}/monstruo.npz')
    light, glow = d['luz'].astype('f') * .62, d['brillo'].astype('f')
    grey, much = light.mean(2, keepdims=True), glow.max(2, keepdims=True)
    light = np.maximum(grey + (light - grey) * SATURATION, 0) ** 1.12
    bright = glow / np.maximum(much, 1e-6) * shoulder(much)
    # Only the eyes and the mouth are drawn as light. The cracks are finer than the triangles, so they are painted on.
    light = light * (1 - np.clip(much, 0, 1)) + bright * np.clip(much, 0, 1)
    glowing = d['lit'] > 0
    g = Glb()
    g.materials = materials(g, light, bright)
    p = d['p'] * .01
    p[:, 2] -= p[:, 2].min()
    n = g.mesh('monstruo', p, d['n'], d['a'], 0, glowing)
    path = f'{out}/figura_monstruo.glb'
    g.write(path)
    print(f'{n} triangles, {os.path.getsize(path) / 1e6:.1f} MB')


if __name__ == '__main__':
    inside() if bpy else main()
