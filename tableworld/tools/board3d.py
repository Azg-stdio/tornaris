# 3D board of Tornaris v4: the Coliseo and three arcs (Trabajo/Descanso, Tienda/Ring, Evento/Evento).
#
#   blender -b --factory-startup -P tableworld/tools/board3d.py -- <library> <out folder> [quality=N] [view ...]
#
# <library> is the folder board3d_assets.py fills with CC0 models and textures from Poly Haven, plus logo.png and the font.
# Views: see CAMS. Without any, only the .blend is written. quality is the number of samples (default 96).
# 10 units are the board's radius (0.4 m on the table). +y is the north of the table, as in the flat board.
import math
import os
import random
import sys
from contextlib import contextmanager

import bpy
from mathutils import Matrix, Vector, noise

ARGS = sys.argv[sys.argv.index('--') + 1:]
LIB, OUT = ARGS[0], ARGS[1]
VIEWS = [a for a in ARGS[2:] if '=' not in a]
OPT = dict(a.split('=') for a in ARGS[2:] if '=' in a)
HERE = os.path.dirname(os.path.abspath(__file__))
random.seed(7)

SAND = 0.14                       # floor of the arena
FLOOR = 0.55                      # floor of the arcs, where the tokens stand
R_IN, R_OUT, R_RIM = 5.55, 10.0, 9.05
ARCS = {'left': (93, 187), 'right': (-7, 87), 'bottom': (193, 347)}
rnd = random.uniform

# --- geometry, gathered per material ------------------------------------------------------------------------------
GEO = {}
STACK = [Matrix.Identity(4)]


def add(verts, faces, mat, bevel=0.0, smooth=False, uv=None):
    """uv: one pair per vertex. Without it every face takes the plane it looks at, from its own place in space."""
    vs, fs, us = GEO.setdefault((mat, bevel, smooth), ([], [], []))
    n, m = len(vs), STACK[-1]
    s = m.to_scale()[0]
    verts = [Vector(v) for v in verts]
    ox, oy = rnd(0, 9), rnd(0, 9)
    vs.extend(m @ v for v in verts)
    for f in faces:
        fs.append(tuple(i + n for i in f))
        if uv:
            us.extend((uv[i][0] + ox, uv[i][1] + oy) if uv[i][0] < 50 else (uv[i][0] - 100, uv[i][1]) for i in f)
            continue
        a, b, c = verts[f[0]], verts[f[1]], verts[f[2]]
        q = (b - a).cross(c - a)
        if len(f) > 3:
            q += (c - a).cross(verts[f[3]] - a)
        ax = max(range(3), key=lambda i: abs(q[i]))
        i, j = ((1, 2), (0, 2), (0, 1))[ax]
        us.extend((verts[k][i] * s + ox, verts[k][j] * s + oy) for k in f)


@contextmanager
def move(x=0, y=0, z=0, rot=0, s=1, tilt=0, roll=0):
    STACK.append(STACK[-1] @ Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(rot), 4, 'Z')
                 @ Matrix.Rotation(math.radians(tilt), 4, 'X') @ Matrix.Rotation(math.radians(roll), 4, 'Y') @ Matrix.Scale(s, 4))
    yield
    STACK.pop()


def at(r, ang, rot=0, s=1, z=FLOOR):
    """A place on the board; there, -y looks at the Coliseo and +x goes against the angles."""
    a = math.radians(ang)
    return move(r * math.cos(a), r * math.sin(a), z, ang - 90 + rot, s)


def polar(r, a, z=0.0):
    return (r * math.cos(math.radians(a)), r * math.sin(math.radians(a)), z)


BOX = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


def box(x, y, z, sx, sy, sz, mat, wob=0.0, **kw):
    a, b = sx / 2, sy / 2
    v = [(x + i * a + rnd(-wob, wob), y + j * b + rnd(-wob, wob), z + h + (rnd(-wob, wob) if h else 0)) for h in (0, sz) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    add(v, BOX, mat, **kw)


def lathe(profile, mat, n=16, flutes=0, turn=0.0, top=None, x=0, y=0, smooth=True, **kw):
    """A turned shape. profile: (radius, z) from the bottom. flutes carve grooves; top bends the last ring (broken stone)."""
    v, uv, f = [], [], []
    run = 0
    for i, (r, z) in enumerate(profile):
        if i:
            run += math.hypot(r - profile[i - 1][0], z - profile[i - 1][1])
        for j in range(n):
            a = 2 * math.pi * j / n + turn
            q = r * (0.9 if flutes and j % 2 else 1.0)
            zz = z + (top(a) if top and i >= len(profile) - 1 else 0)
            v.append((x + q * math.cos(a), y + q * math.sin(a), zz))
            uv.append((a * max(profile, key=lambda p: p[0])[0], run))
    m = len(profile)
    for i in range(m - 1):
        for j in range(n):
            k = (j + 1) % n
            f.append((i * n + j, i * n + k, (i + 1) * n + k, (i + 1) * n + j))
    add(v, f, mat, smooth=smooth, uv=uv, **kw)
    caps = []
    if profile[0][0] > 1e-4:
        caps.append(tuple(range(n - 1, -1, -1)))
    if profile[-1][0] > 1e-4:
        caps.append(tuple(range((m - 1) * n, m * n)))
    if caps:
        used = sorted({i for c in caps for i in c})
        where = {i: k for k, i in enumerate(used)}
        add([v[i] for i in used], [tuple(where[i] for i in c) for c in caps], mat, **kw)


def ball(x, y, z, r, mat, n=8, squash=1.0, jitter=0.0, **kw):
    rings = max(3, n // 2)
    v = [(x, y, z - r * squash)]
    for i in range(1, rings):
        t = math.pi * i / rings
        for j in range(n):
            q = r * (1 + rnd(-jitter, jitter))
            p = 2 * math.pi * (j + 0.5 * (i % 2)) / n
            v.append((x + q * math.sin(t) * math.cos(p), y + q * math.sin(t) * math.sin(p), z - q * squash * math.cos(t)))
    v.append((x, y, z + r * squash))
    f = [(0, 1 + (j + 1) % n, 1 + j) for j in range(n)]
    for i in range(rings - 2):
        a, b = 1 + i * n, 1 + (i + 1) * n
        f += [(a + j, a + (j + 1) % n, b + (j + 1) % n, b + j) for j in range(n)]
    a, t = 1 + (rings - 2) * n, len(v) - 1
    f += [(a + j, a + (j + 1) % n, t) for j in range(n)]
    add(v, f, mat, **kw)


def tube(points, radii, mat, n=8, smooth=True, cap=True, flat=1.0, **kw):
    """A round bar along a path."""
    pts = [Vector(p) for p in points]
    radii = radii if isinstance(radii, (list, tuple)) else [radii] * len(pts)
    v, uv, f = [], [], []
    side, run = None, 0
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        if side is None:
            side = d.cross(Vector((0, 0, 1)))
            side = side if side.length > 0.05 else Vector((1, 0, 0))
        side = (side - d * side.dot(d)).normalized()
        up = d.cross(side)
        run += (p - pts[i - 1]).length if i else 0
        for j in range(n):
            a = 2 * math.pi * j / n
            v.append(p + side * math.cos(a) * radii[i] + up * math.sin(a) * radii[i] * flat)
            uv.append((j / n * 2 * math.pi * max(radii), run))
    for i in range(len(pts) - 1):
        for j in range(n):
            k = (j + 1) % n
            f.append((i * n + j, i * n + k, (i + 1) * n + k, (i + 1) * n + j))
    if cap:
        f += [tuple(range(n - 1, -1, -1)), tuple(range((len(pts) - 1) * n, len(pts) * n))]
    add(v, f, mat, smooth=smooth, uv=uv, **kw)


def beam(p, q, t, mat, w=None, **kw):
    """A square bar from p to q, its grain along it."""
    p, q = Vector(p), Vector(q)
    d = q - p
    side = d.cross(Vector((0, 0, 1)))
    side = (side if side.length > 1e-5 else Vector((1, 0, 0))).normalized()
    up = d.cross(side).normalized()
    w = w or t
    v, uv, f = [], [], []
    ring_ = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    for k in range(4):
        a, b = ring_[k], ring_[(k + 1) % 4]
        i = len(v)
        for c, l in ((p, 0), (q, d.length)):
            for s, u in (a, b):
                v.append(c + side * s * w / 2 + up * u * t / 2)
                uv.append((l, (0 if (s, u) == a else t) + k * t))
        f.append((i + 1, i, i + 2, i + 3))
    i = len(v)
    v += [c + side * s * w / 2 + up * u * t / 2 for c in (p, q) for s, u in ring_]
    uv += [(s * t / 2, u * t / 2) for _ in (0, 1) for s, u in ring_]
    f += [(i, i + 1, i + 2, i + 3), (i + 7, i + 6, i + 5, i + 4)]
    add(v, f, mat, uv=uv, **kw)


def sector(r0, r1, a0, a1, z0, z1, mat, step=3.0, wob=0.0, tip=None, **kw):
    n = max(1, round(abs(a1 - a0) / step))
    v, f = [], []
    w = [rnd(-wob, wob) for _ in range(8)]
    for i in range(n + 1):
        t = i / n
        a = a0 + (a1 - a0) * t
        d0, d1 = w[0] * (1 - t) + w[1] * t, w[2] * (1 - t) + w[3] * t
        h0, h1 = w[4] * (1 - t) + w[5] * t, w[6] * (1 - t) + w[7] * t
        v += [polar(r0 + d0, a, z0), polar(r1 + d1, a, z0), polar(r1 + d1, a, z1 + h1), polar(r0 + d0, a, z1 + h0)]
    for i in range(n):
        p, q = 4 * i, 4 * i + 4
        f += [(p, q, q + 1, p + 1), (p + 1, q + 1, q + 2, p + 2), (p + 2, q + 2, q + 3, p + 3), (p + 3, q + 3, q, p)]
    f += [(0, 1, 2, 3), (4 * n + 3, 4 * n + 2, 4 * n + 1, 4 * n)]
    add(v, f, mat, **kw)


def sheet(grid, mat, smooth=True, double=0.0):
    """A cloth: rows of points."""
    rows, cols = len(grid), len(grid[0])
    v = [Vector(p) for row in grid for p in row]
    uv = [(j / max(1, cols - 1) * 1.2, i / max(1, rows - 1) * 1.2) for i in range(rows) for j in range(cols)]
    f = [(i * cols + j, i * cols + j + 1, (i + 1) * cols + j + 1, (i + 1) * cols + j) for i in range(rows - 1) for j in range(cols - 1)]
    add(v, f, mat, smooth=smooth, uv=uv)


# --- things from the library ---------------------------------------------------------------------------------------
LOADED = {}


def model(name):
    """Loads a model once and returns its meshes, by the end of their name."""
    if name not in LOADED:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=f'{LIB}/m/{name}/{name}.gltf')
        bpy.context.view_layer.update()
        new = [o for o in bpy.data.objects if o not in before]
        parts = {}
        for o in new:
            if o.type == 'MESH':
                me = o.data
                me.transform(o.matrix_world)
                key = o.name.replace(name, '').strip('_').split('.')[0]
                me.transform(Matrix.Translation(-centre(me)))
                parts[key] = me
                for m in me.materials:
                    library_material(m)
        for o in new:
            bpy.data.objects.remove(o)
        LOADED[name] = parts
    return LOADED[name]


def centre(me):
    """The middle of the base (parts of one thing keep their own places: see whole=)."""
    xs, ys, zs = zip(*(v.co for v in me.vertices)) if len(me.vertices) else ((0,), (0,), (0,))
    return Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(zs)))


WHOLE = {}


def whole(name, only=''):
    """All the parts of a model joined, standing on its base."""
    if (name, only) not in WHOLE:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=f'{LIB}/m/{name}/{name}.gltf')
        bpy.context.view_layer.update()
        new = [o for o in bpy.data.objects if o not in before]
        meshes = [o for o in new if o.type == 'MESH' and only in o.name]
        bpy.ops.object.select_all(action='DESELECT')
        for o in meshes:
            o.data.transform(o.matrix_world)
            o.parent = None
            o.matrix_world = Matrix.Identity(4)
            o.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        if len(meshes) > 1:
            bpy.ops.object.join()
        me = meshes[0].data.copy()
        for o in [o for o in bpy.data.objects if o not in before]:
            bpy.data.objects.remove(o)
        me.transform(Matrix.Translation(-centre(me)))
        for m in me.materials:
            library_material(m)
        WHOLE[(name, only)] = me
    return WHOLE[(name, only)]


def put(me, size=1.0, x=0, y=0, z=0, rot=0, tilt=0, roll=0, axis=2, stretch=(1, 1, 1), mat=None):
    """Stands a library mesh in the current place; size is its length along axis."""
    if 'dim' not in me:
        c = list(zip(*(v.co for v in me.vertices)))
        me['dim'] = [max(q) - min(q) for q in c]
    k = size / me['dim'][axis]
    with move(x, y, z, rot, 1, tilt, roll):
        m = STACK[-1] @ Matrix.Diagonal((k * stretch[0], k * stretch[1], k * stretch[2], 1))
    o = bpy.data.objects.new('pieza', me)
    o.matrix_world = m
    bpy.context.collection.objects.link(o)
    if mat:
        o.material_slots[0].link = 'OBJECT'
        o.material_slots[0].material = material(mat)
    return o


def rock(x, y, size, z=-0.05, kind=None, rot=None, tilt=0, stretch=(1, 1, 1), mat=None):
    kind = kind or random.choice(['rock_moss_set_01', 'rock_moss_set_02'])
    parts = model(kind)
    me = parts[random.choice(sorted(parts))]
    return put(me, size, x, y, z, rnd(0, 360) if rot is None else rot, tilt, 0, 0, stretch, mat)


# --- ornaments ------------------------------------------------------------------------------------------------------
RUNES = [  # strokes in a 1 x 2 box
    [(0, 0, 0, 2), (0, 2, 1, 1.4), (0, 1.3, 1, .7)], [(0, 0, 0, 2), (0, 2, 1, 1.2), (1, 1.2, 1, 0)],
    [(0, 0, 0, 2), (0, 1.6, .8, 1.1), (.8, 1.1, 0, .6)], [(.5, 0, .5, 2), (.5, 2, 0, 1.4), (.5, 2, 1, 1.4)],
    [(0, 0, 0, 2), (0, 2, .9, 1.5), (.9, 1.5, 0, 1), (0, 1, .9, 0)], [(1, 2, 0, 1), (0, 1, 1, 0)],
    [(0, 0, 1, 2), (0, 2, 1, 0)], [(0, 0, 0, 2), (1, 0, 1, 2), (0, 1.3, 1, .7)],
    [(.5, 0, .5, 2), (0, 1.3, 1, .7)], [(.5, 2, 0, 1.4), (0, 1.4, .5, .8), (.5, .8, 1, 1.4), (1, 1.4, .5, 2), (.5, .8, 0, 0), (.5, .8, 1, 0)],
    [(.5, 0, .5, 2), (0, 2, .5, 1.3), (1, 2, .5, 1.3)], [(0, 0, 0, 2), (0, 2, 1, 1), (1, 1, 1, 2), (0, 1, 1, 2), (1, 0, 1, 1)],
    [(.5, 2, 1, 1.4), (1, 1.4, .5, .8), (.5, .8, 0, 1.4), (0, 1.4, .5, 2), (.5, 0, .5, .8)], [(0, 2, .6, 1.4), (.6, 1.4, .3, .8), (.3, .8, 1, 0)]]


def rune(size, mat, i=None, thick=0.12, z=0.0, h=0.012):
    """Lies flat: x to the right, y up."""
    for x0, y0, x1, y1 in RUNES[random.randrange(len(RUNES)) if i is None else i % len(RUNES)]:
        beam(((x0 - .5) * size * .5, (y0 - 1) * size * .5, z), ((x1 - .5) * size * .5, (y1 - 1) * size * .5, z), h, mat, w=size * thick)


def runes(r, a0, a1, z, size, n, mat):
    for i in range(n):
        with at(r, a0 + (a1 - a0) * (i + .5) / n, 0, 1, z):
            rune(size, mat, i * 5 + 3)


def flame(x, y, z, h, w=None, mat='fire'):
    """Three tongues; what makes them look like fire is their material."""
    w = w or h * 0.3
    for k, (dx, dy, s) in enumerate(((0, 0, 1), (.38, .1, .72), (-.36, -.12, .64), (.05, -.38, .5), (-.1, .38, .56), (.2, .3, .42), (-.25, .2, .8))):
        n, m = 10, 9
        ph = rnd(0, 6)
        v, uv, f = [], [], []
        for i in range(m + 1):
            t = i / m
            r = w * s * 1.25 * min(1, (t + .02) / .16) ** .55 * (1 - t) ** 1.25
            bx, by = math.sin(ph + t * 5) * w * .6 * t, math.cos(ph * 2 + t * 5) * w * .6 * t
            for j in range(n):
                a = 2 * math.pi * j / n
                q = r * (1 + .3 * math.sin(3 * a + ph + t * 6))
                v.append((x + dx * w * 1.4 + bx + q * math.cos(a), y + dy * w * 1.4 + by + q * math.sin(a), z + t * h * s))
                uv.append((100 + j / n, t))
        for i in range(m):
            f += [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for j in range(n)]
        add(v, f, mat, smooth=True, uv=uv)


LIGHTS = []


def glow(x, y, z, power, color=(1, .48, .15), size=.08):
    LIGHTS.append((STACK[-1] @ Vector((x, y, z)), power, color, size))


FIRE, MOONLIGHT, VIOLET, EMBER = (1, .45, .13), (.3, .75, 1), (.55, .25, 1), (1, .2, .06)


def brazier(x, y, z=0, h=.5, s=1.0, power=14, mat='fire', color=FIRE):
    """An iron bowl on three legs."""
    with move(x, y, z, rnd(0, 120), s):
        for i in range(3):
            a = 2 * math.pi * i / 3
            c, d = math.cos(a), math.sin(a)
            tube([(.17 * c, .17 * d, 0), (.07 * c, .07 * d, h * .5), (.15 * c, .15 * d, h)], .018, 'iron', n=5)
        lathe([(.03, h - .1), (.13, h - .05), (.2, h + .04), (.215, h + .07), (.19, h + .07), (.12, h + .02)], 'iron', 14)
        for i in range(8):
            a = 2 * math.pi * i / 8
            lathe([(.02, h + .05), (.012, h + .1), (0, h + .15)], 'iron', 4, x=.205 * math.cos(a), y=.205 * math.sin(a), smooth=False)
        ball(0, 0, h + .02, .15, 'coal', n=10, squash=.45, jitter=.12)
        flame(0, 0, h + .05, .42, .12, mat)
        glow(0, 0, h + .3, power * s * s, color)


def chain(p, q, sag=.15, link=.07, mat='iron'):
    p, q = Vector(p), Vector(q)
    n = max(4, round((q - p).length / (link * .72)))
    pts = []
    for i in range(n + 1):
        t = i / n
        c = p.lerp(q, t)
        c.z -= sag * 4 * t * (1 - t)
        pts.append(c)
    for i in range(n):
        a, b = pts[i], pts[i + 1]
        d = (b - a).normalized()
        s = d.cross(Vector((0, 0, 1))).normalized()
        u = d.cross(s)
        s = s if i % 2 else u
        c = (a + b) / 2
        ring_ = [c + d * math.cos(t) * link * .62 + s * math.sin(t) * link * .36 for t in (2 * math.pi * k / 8 for k in range(9))]
        tube(ring_, link * .11, mat, n=5, cap=False)


def banner(w, h, mat, emblem=0, wave=.05, tails=2):
    """Hangs from z=0 downwards, seen from -y."""
    cols, rows = 9, 12
    ph = rnd(0, 6)

    def y(u, t):
        return wave * math.sin(u * 7 + ph + t * 1.5) * (.3 + t) - .02

    def z(u, t):
        edge = abs(((u * tails) % 1) - .5) * 2
        return -h * t * (1 - .22 * (1 - edge if t > .5 else 0) * max(0, (t - .5) * 2))
    grid = [[((u - .5) * w, y(u, t), z(u, t)) for u in (i / (cols - 1) for i in range(cols))] for t in (j / (rows - 1) for j in range(rows))]
    sheet(grid, mat)
    for u0, u1 in ((0.02, .1), (.9, .98)):
        g = [[((u - .5) * w, y(u, t) - .012, z(u, t)) for u in (u0, u1)] for t in (j / (rows - 1) for j in range(rows))]
        sheet(g, 'goldcloth')
    with move(0, y(.5, .42) - .02 - wave * .4, -h * .42, 0, 1, 90):
        rune(w * .62, 'goldcloth', emblem, .13)
        tube([(w * .34 * math.cos(a), w * .34 * math.sin(a), 0) for a in (2 * math.pi * k / 24 for k in range(25))], w * .02, 'goldcloth', n=4)
    tube([(-w * .58, 0, .01), (w * .58, 0, .01)], .022, 'wood', n=6)
    for s in (-1, 1):
        ball(s * w * .6, 0, .01, .035, 'gold')


def pole_banner(x, y, h, w, mat, emblem=0, rot=0, drop=None):
    with move(x, y, 0, rot):
        lathe([(.045, 0), (.03, h)], 'wood', 7)
        lathe([(.04, h), (.055, h + .04), (.02, h + .09), (.035, h + .13), (0, h + .3)], 'gold', 6)
        with move(0, -.06, h - .08):
            banner(w, drop or h * .62, mat, emblem, .06)


def column(h, r=.11, broken=0.0, mat='marble', trim=True):
    """A fluted column standing at the origin. broken: the height at which it snapped."""
    box(0, 0, 0, r * 3, r * 3, r * .55, mat, bevel=.012)
    lathe([(r * 1.4, r * .55), (r * 1.45, r * .8), (r * 1.25, r * 1.05), (r * 1.3, r * 1.25), (r * 1.05, r * 1.5)], mat, 18)
    z0, z1 = r * 1.5, (broken or h - r * 2.6)
    ph = rnd(0, 6)
    cut = (lambda a: .1 * math.sin(a + ph) + .05 * math.sin(3 * a + ph) + rnd(-.03, .03)) if broken else None
    lathe([(r * (1 - .16 * t) * (1 + .05 * math.sin(math.pi * t)), z0 + (z1 - z0) * t) for t in (0, .2, .4, .6, .8, 1)], mat, 28, flutes=14, top=cut)
    if broken:
        return
    if trim:
        lathe([(r * .9, z1 - r * .1), (r * 1.08, z1), (r * .9, z1 + r * .12)], 'gold', 16)
    lathe([(r * .86, z1), (r * .92, z1 + r * .8), (r * 1.25, z1 + r * 1.6), (r * 1.5, z1 + r * 2)], mat, 16)
    for ring_, (lean, up) in enumerate(((1.35, 1.0), (1.62, 1.8))):  # the leaves of the capital
        for i in range(8):
            a = 2 * math.pi * (i + ring_ / 2) / 8
            c, d = math.cos(a), math.sin(a)
            p = [(r * .9, .05), (r * 1.08, up * .6), (r * lean, up), (r * (lean + .12), up * .86)]
            tube([(q * c, q * d, z1 + r * u) for q, u in p], [r * .2, r * .24, r * .16, r * .05], mat, n=5, flat=.4)
    box(0, 0, h - r * .6, r * 3.3, r * 3.3, r * .6, mat, bevel=.012)


def spire(r, h, mat='slate', n=10, z=0, tip=True, flare=.12):
    """A steep witch-hat roof."""
    lathe([(r * (1 + flare), z - .05), (r * .8, z + h * .18), (r * .42, z + h * .5), (r * .16, z + h * .8), (.012, z + h)], mat, n, smooth=False)
    lathe([(r * (1 + flare) + .015, z - .075), (r * (1 + flare) + .015, z - .045)], 'wood', n, smooth=False)
    if tip:
        lathe([(.012, z + h - .06), (.04, z + h), (.012, z + h + .05), (.028, z + h + .1), (0, z + h + .3)], 'gold', 6)


def window(w, h, mat='window'):
    """A pointed window in the x-z plane, looking at -y."""
    n = 7
    pts = [(-w / 2, 0), (w / 2, 0)]
    pts += [(w / 2 * math.cos(t) , h * .62 + h * .38 * math.sin(t)) for t in (math.pi / 2 * i / n for i in range(n + 1))][0:]
    pts += [(-w / 2 * math.cos(t), h * .62 + h * .38 * math.sin(t)) for t in (math.pi / 2 * (1 - i / n) for i in range(1, n + 1))]
    add([(x, -.012, z) for x, z in pts], [tuple(range(len(pts)))], mat)
    path = [(x, -.015, z) for x, z in pts[1:]] + [(-w / 2, -.015, 0)]
    tube(path + [path[0]], w * .1, 'darkstone', n=5)
    beam((0, -.02, 0), (0, -.02, h * .98), w * .07, 'iron')
    beam((-w / 2, -.02, h * .5), (w / 2, -.02, h * .5), w * .07, 'iron')


def tower(r, h, roof, wall='wallstone', mat='slate', crown=True, windows=3, turn=0):
    lathe([(r * 1.22, 0), (r * 1.16, h * .06), (r * 1.02, h * .14), (r * .94, h * .55), (r * .92, h * .86), (r * 1.14, h * .93), (r * 1.14, h)], wall, 20)
    for i in range(14):
        a = 2 * math.pi * i / 14
        with move(0, 0, 0, math.degrees(a)):
            box(r * 1.02, 0, h * .845, r * .2, r * .16, h * .06, wall, bevel=.01)
            if crown:
                box(r * 1.07, 0, h, r * .18, r * .3, .1, wall, bevel=.01, wob=.008)
    for i in range(windows):
        with move(0, 0, 0, turn + i * 115):
            with move(0, -r * .955, h * (.36 + .17 * i)):
                window(r * .3, r * .62)
    if roof:
        lathe([(r * .9, h), (r * .9, h + .13)], wall, 16)
        spire(r * 1.0, roof, mat, 12, h + .12)


# --- plants ---------------------------------------------------------------------------------------------------------
def pine(x, y, s=1.0, mat='needles'):
    with move(x, y, 0, rnd(0, 360), s, rnd(-3, 3)):
        h = 1.55 * rnd(.9, 1.1)
        lathe([(.075, 0), (.05, h * .4), (.012, h)], 'bark', 7)
        tiers = 13
        for i in range(tiers):
            t = i / (tiers - 1)
            z, l = h * (.13 + .84 * t), .47 * (1 - t) ** .85 + .05
            n = round(13 - 6 * t)
            for j in range(n):
                a = 2 * math.pi * (j + rnd(-.25, .25)) / n + i * 1.3
                q, dz = l * rnd(.8, 1.12), rnd(-.02, .02)
                c, d = math.cos(a), math.sin(a)
                v = []
                for u, w, dr in ((0, .015, .05), (.3, .075, .03), (.38, .05, .015), (.62, .062, -.05), (.7, .036, -.065), (1, .003, -.15)):
                    for sgn in (-1, 1):
                        v.append((c * q * u - d * sgn * w * (l / .47 + .35), d * q * u + c * sgn * w * (l / .47 + .35), z + dz + dr * (l / .4)))
                    v.append((c * q * u, d * q * u, z + dz + dr * (l / .4) + .022))
                f = []
                for k in range(5):
                    p, r = 3 * k, 3 * k + 3
                    f += [(p, p + 2, r + 2, r), (p + 2, p + 1, r + 1, r + 2)]
                add(v, f, mat)


def leaves(x, y, z, r, n, mat, size=.07, squash=.75):
    v, f = [], []
    for _ in range(n):
        d = Vector((random.gauss(0, 1), random.gauss(0, 1), random.gauss(0, 1))).normalized()
        c = Vector((x, y, z)) + Vector((d.x, d.y, d.z * squash)) * r * rnd(.55, 1.05) ** .6
        a = (d + Vector((rnd(-.8, .8), rnd(-.8, .8), rnd(-.4, .8)))).normalized()
        b = a.cross(Vector((rnd(-1, 1), rnd(-1, 1), rnd(-1, 1)))).normalized()
        e = a.cross(b)
        k = size * rnd(.7, 1.3)
        i = len(v)
        v += [c - b * k, c + e * k * .5, c + b * k * 1.1, c - e * k * .5]
        f += [(i, i + 1, i + 2, i + 3)]
    add(v, f, mat)


def branch(p, d, l, r, depth, tips, mat='bark'):
    pts, rad = [Vector(p)], [r]
    d = Vector(d).normalized()
    for i in range(5):
        d = (d + Vector((rnd(-.28, .28), rnd(-.28, .28), rnd(-.1, .16)))).normalized()
        pts.append(pts[-1] + d * l / 5)
        rad.append(r * (1 - .42 * (i + 1) / 5))
    tube(pts, rad, mat, n=9 if depth > 1 else 6)
    if depth == 0:
        tips.append(pts[-1])
        return
    for i in range(3 if depth > 1 else 2):
        a = 2 * math.pi * (i + rnd(-.2, .2)) / (3 if depth > 1 else 2) + depth
        s = Vector((math.cos(a), math.sin(a), rnd(.15, .6)))
        branch(pts[-1] if i else pts[-2], d * .55 + s * .8, l * rnd(.62, .8), rad[-1] * .85, depth - 1, tips, mat)


def tree(x, y, s=1.0, leaf='leaf', n=170):
    with move(x, y, 0, rnd(0, 360), s):
        tips = []
        branch((0, 0, -.05), (rnd(-.15, .15), rnd(-.15, .15), 1), .5, .075, 2, tips)
        for t in tips:
            leaves(t.x, t.y, t.z + .02, .2, n // 3, leaf, .05)


def dead_tree(x, y, s=1.0):
    with move(x, y, 0, rnd(0, 360), s):
        branch((0, 0, -.05), (rnd(-.2, .2), rnd(-.2, .2), 1), .62, .085, 3, [], 'deadwood')
        for i in range(5):
            a = 2 * math.pi * i / 5 + rnd(-.3, .3)
            tube([(0, 0, .12), (.1 * math.cos(a), .1 * math.sin(a), .04), (.26 * math.cos(a), .26 * math.sin(a), -.03)], [.05, .035, .01], 'deadwood', n=6)


def tuft(x, y, z, s, mat):
    v, f = [], []
    for _ in range(random.randint(4, 7)):
        a, l, w = rnd(0, 6.28), s * rnd(.6, 1.25), s * .09
        c, d = math.cos(a), math.sin(a)
        ox, oy = x + rnd(-.3, .3) * s, y + rnd(-.3, .3) * s
        i = len(v)
        v += [(ox - d * w, oy + c * w, z), (ox + d * w, oy - c * w, z), (ox + c * l * .22 + d * w * .6, oy + d * l * .22 - c * w * .6, z + l * .6), (ox + c * l * .22 - d * w * .6, oy + d * l * .22 + c * w * .6, z + l * .6), (ox + c * l * .55, oy + d * l * .55, z + l)]
        f += [(i, i + 1, i + 2, i + 3), (i + 3, i + 2, i + 4)]
    add(v, f, mat)


def mushroom(x, y, s, mat='shroom'):
    with move(x, y, 0, 0, s, rnd(-10, 10)):
        lathe([(.03, 0), (.022, .16), (.028, .2)], 'bone', 7)
        lathe([(.03, .19), (.13, .17), (.12, .22), (.07, .27), (0, .29)], mat, 12)


def crystal(x, y, s, mat, n=5, spread=.5):
    for i in range(n):
        a = 2 * math.pi * i / n + rnd(-.4, .4)
        l = s * (1.0 if i == 0 else rnd(.4, .75))
        d = 0 if i == 0 else .1 * s
        with move(x + d * math.cos(a), y + d * math.sin(a), -.03, math.degrees(a) + 90, 1, 0 if i == 0 else math.degrees(spread) * rnd(.6, 1.2)):
            lathe([(l * .09, 0), (l * .13, l * .3), (l * .12, l * .78), (0, l)], mat, 6, smooth=False)


# --- the Coliseo ----------------------------------------------------------------------------------------------------
CLASS_CLOTH = ['cloth_orange', 'cloth_black', 'cloth_lime', 'cloth_blue', 'cloth_grey', 'cloth_green']
Z1 = .86                           # top of the lower tier
COL_H = 1.1


def ruin(a):
    """How whole the upper tier is: 1 in the north, 0 in the south, where the arena must be seen."""
    d = abs((a - 90 + 180) % 360 - 180)
    return max(0, min(1, (112 - d) / 10))


def coliseo():
    sector(0, 5.3, 0, 360, -.02, .06, 'darkstone', step=4)
    lathe([(4.8, -.02), (4.8, SAND)], 'sand', 120, smooth=False)
    # the inlaid ring and its runes
    for r0, r1, z, m in ((3.16, 3.84, .012, 'slab'), (3.08, 3.16, .02, 'gold'), (3.84, 3.92, .02, 'gold')):
        n = 40 if m == 'slab' else 1
        for i in range(n):
            g = 360 / n
            sector(r0, r1, i * g + (.12 if n > 1 else 0), (i + 1) * g - (.12 if n > 1 else 0), SAND - .02, SAND + z, m, step=3, bevel=.006 if n > 1 else 0)
    runes(3.5, 0, 360, SAND + .014, .36, 40, 'ember')
    lower_tier()
    upper_tier()
    gate()
    for i in range(46):  # rubble and what the last fights left behind
        a = rnd(196, 344) if i < 30 else rnd(0, 360)
        with at(rnd(4.15, 4.4), a, 0, 1, SAND):
            rock(0, 0, rnd(.08, .26), z=-.03, mat='arena_rock')
    for a, kind, l, t in ((222, 'antique_estoc', 1.05, 16), (318, 'ornate_war_hammer', .8, -14), (12, 'antique_estoc', 1.0, -18), (163, 'antique_estoc', .95, 14), (298, 'antique_estoc', .9, 22)):
        with at(4.1, a, rnd(0, 90), 1, SAND):
            put(whole(kind), l, z=l * .92, tilt=180 + t)
    for a, t in ((246, 62), (36, 70), (196, 66)):
        with at(4.15, a, rnd(-40, 40), 1, SAND + .06):
            put(whole('kite_shield'), .62, tilt=-t)
    for a in (208, 262, 330):  # fallen drums
        with at(4.12, a, rnd(-30, 30), 1, SAND + .1):
            with move(0, 0, 0, rnd(0, 180), 1, 90):
                lathe([(.115, -.2), (.115, .16)], 'marble', 28, flutes=14, top=lambda q: .05 * math.sin(q))


def bay(r0, r1, a0, w, z0, h, mat, half=.29):
    """One arch of the wall: two piers and the stone over the arch."""
    spring, n = h * .46, 8
    xs = [.5 - half * math.cos(math.pi * i / n) for i in range(n + 1)]
    rise = h * .34
    arch = [(x, spring + rise * math.sin(math.pi * i / n)) for i, x in enumerate(xs)]
    v, uv, f = [], [], []

    def quad(p, q, s, t):
        for r, flip in ((r1, False), (r0, True)):
            i = len(v)
            for u, z in (p, q, s, t):
                v.append(polar(r, a0 + w * u, z0 + z))
                uv.append((math.radians(w * u) * r, z))
            f.append((i + 3, i + 2, i + 1, i) if flip else (i, i + 1, i + 2, i + 3))

    quad((0, 0), (.5 - half, 0), (.5 - half, h), (0, h))
    quad((.5 + half, 0), (1, 0), (1, h), (.5 + half, h))
    for (x0, y0), (x1, y1) in zip(arch, arch[1:]):
        quad((x0, y0), (x1, y1), (x1, h), (x0, h))
    outline = [(.5 - half, 0)] + arch + [(.5 + half, 0)]
    for (x0, y0), (x1, y1) in zip(outline, outline[1:]):
        i = len(v)
        for r, x, y in ((r1, x0, y0), (r0, x0, y0), (r0, x1, y1), (r1, x1, y1)):
            v.append(polar(r, a0 + w * x, z0 + y))
            uv.append((r - r0, x * 2 + y))
        f.append((i, i + 1, i + 2, i + 3))
    add(v, f, mat, uv=uv)
    for r, out in ((r1, 1), (r0, -1)):  # voussoirs round the arch
        for i in range(7):
            t = math.pi * (i + .5) / 7
            q, zz = .5 - half * 1.13 * math.cos(t), spring + rise * 1.13 * math.sin(t)
            with at(r, a0 + w * q, 0, 1, z0 + zz):
                with move(0, 0, 0, 0, 1, 0, -90 + math.degrees(t) if out > 0 else -90 + math.degrees(t)):
                    big = i == 3
                    box(0, 0, -.045 - .02 * big, .072, .05 + .03 * big, .1 + .04 * big, 'marble', bevel=.008, wob=.003)


def lower_tier():
    bays = 40
    w = 360 / bays
    for b in range(bays):
        a = b * w
        if 78 < a + w / 2 < 102:
            continue
        bay(4.52, 5.2, a, w, 0, Z1 - .1, 'arena')
        for r, k in ((5.23, 1), (4.5, -1)):  # half columns between the arches
            with at(r, a, 0, 1, 0 if k > 0 else SAND):
                h = Z1 - .1 - (0 if k > 0 else SAND)
                lathe([(.1, 0), (.1, .05), (.07, .08), (.062, h - .1), (.08, h - .06), (.1, h)], 'marble', 12)
    sector(4.84, 4.88, 0, 360, .02, Z1 - .1, 'dark', step=5)
    for a in (0, 180, 270):  # iron gates of the fighters
        for s in (-4.5, 4.5):
            for i in range(-2, 3):
                with at(4.6, a + s + i * .75, 0, 1, SAND):
                    beam((0, 0, 0), (0, 0, .46), .016, 'iron')
            with at(4.72, a + s, 0, 1, SAND + .12):
                glow(0, 0, 0, 1.6, FIRE, .05)
    for r0, r1, z0, z1, m in ((4.46, 5.28, Z1 - .1, Z1 - .04, 'marble'), (4.4, 5.34, Z1 - .04, Z1, 'marble')):
        for i in range(60):
            if not 79 < i * 6 + 3 < 101:
                sector(r0, r1, i * 6 + .05, i * 6 + 5.95, z0, z1 + (0 if m != 'marble' else rnd(-.006, .006)), m, step=2, bevel=.01)
    for i in range(180):  # dentils
        if not 79 < i * 2 < 101:
            sector(5.26, 5.31, i * 2, i * 2 + .95, Z1 - .15, Z1 - .1, 'marble', step=2)
    sector(5.285, 5.3, 101, 439, Z1 - .085, Z1 - .055, 'gold', step=3)
    for i in range(44):  # seats
        g = 360 / 44
        if not 76 < i * g + g / 2 < 104:
            sector(4.36, 4.5, i * g + .15, (i + 1) * g - .15, SAND - .02, SAND + .05, 'marble', step=3, bevel=.014, wob=.006)


STATUES = (18, 162, 54, 126)
BOWLS = (216, 324)


def upper_tier():
    n = 50
    broken = {}
    for i in range(n):
        a = (i + .5) * 360 / n
        if 75 < a < 105 or any(abs(a - s) < 6.4 for s in STATUES) or any(abs(a - s) < 6 for s in BOWLS):
            continue
        whole_ = ruin(a)
        with at(4.88, a, 0, 1, Z1):
            if whole_ >= .99:
                column(COL_H, .088)
            else:
                k = random.choice((.3, .38, .46, .55, .68, .86, 0))
                column(COL_H, .088, k)
                broken[i] = k
    spans = [(24, 48), (60, 76), (104, 120), (132, 156), (168, 191), (-11, 12)]
    top = Z1 + COL_H
    for a0, a1 in spans:  # what is left of the entablature
        m = max(1, round((a1 - a0) / 6))
        for i in range(m):
            p, q = a0 + (a1 - a0) * i / m, a0 + (a1 - a0) * (i + 1) / m
            sector(4.77, 5.0, p + .05, q - .05, top, top + .1, 'marble', step=2, bevel=.012, wob=.004)
            sector(4.75, 5.02, p + .05, q - .05, top + .1, top + .13, 'arena', step=2)
            if random.random() < .93:
                sector(4.7, 5.07, p + .1, q - .1, top + .13, top + .2, 'marble', step=2, bevel=.016, wob=.006)
        for i in range(round((a1 - a0) / 1.6)):
            sector(4.72, 4.76, a0 + i * 1.6, a0 + i * 1.6 + .8, top + .09, top + .13, 'marble', step=2)
        sector(4.755, 4.77, a0 + .2, a1 - .2, top + .025, top + .075, 'gold', step=2)
        for i in range(round((a1 - a0) / 3.6)):  # a crown of points on the cornice
            with at(4.88, a0 + 1.8 + i * 3.6, 0, 1, top + .2):
                box(0, 0, 0, .15, .2, .1, 'marble', bevel=.012, wob=.006)
    for a in STATUES:
        with at(4.88, a, 0, 1, Z1):
            box(0, 0, 0, .82, .62, .1, 'marble', bevel=.02)
            box(0, 0, .1, .7, .52, .3, 'arena', bevel=.02)
            box(0, 0, .4, .8, .6, .07, 'marble', bevel=.02)
            box(0, -.265, .16, .46, .02, .18, 'gold', bevel=.008)
            with move(0, -.28, .25, 0, 1, 90):
                rune(.15, 'dark', a)
            put(whole('gothic_statue'), 1.72, z=.45, rot=0, y=.05, mat='statue')
    for a in BOWLS:
        with at(4.88, a, 0, 1, Z1):
            box(0, 0, 0, .7, .6, .1, 'marble', bevel=.02)
            box(0, 0, .1, .58, .48, .22, 'arena', bevel=.02)
            box(0, 0, .32, .68, .56, .06, 'marble', bevel=.02)
            brazier(0, 0, .37, .3, 1.45, 22)
    for i, a in enumerate((162, 126, 54, 18, 324, 216)):  # one banner per class, under each champion
        with at(4.42, a, 0, 1, Z1 + (.4 if a < 180 else .3)):
            banner(.5, .92 if a < 180 else .82, CLASS_CLOTH[i], (0, 9, 3, 6, 12, 10)[i])
    for _ in range(34):
        a = rnd(192, 348)
        with at(rnd(4.6, 5.2), a, 0, 1, Z1):
            rock(0, 0, rnd(.06, .2), z=-.02, mat='arena_rock')


def gate():
    """The great door, between two towers, with a lion's head over it."""
    for a in (79.6, 100.4):
        with at(5.0, a, 0, 1, 0):
            tower(.44, 2.7, 1.45, 'gatestone', 'slate_red', windows=2, turn=8)
    with at(4.98, 90, 0, 1, 0):
        d = .5
        for s in (-1, 1):
            box(s * .56, 0, 0, .34, d, SAND + 1.8, 'gatestone', bevel=.015)
        n, half, spring = 12, .41, SAND + 1.2
        pts = [(-half * math.cos(math.pi * i / n), spring + half * 1.05 * math.sin(math.pi * i / n)) for i in range(n + 1)]
        top = SAND + 1.95
        for y, flip in ((-d / 2, False), (d / 2, True)):
            v, f = [], []
            for (x0, z0), (x1, z1) in zip(pts, pts[1:]):
                i = len(v)
                v += [(x0, y, z0), (x1, y, z1), (x1, y, top), (x0, y, top)]
                f.append((i + 3, i + 2, i + 1, i) if flip else (i, i + 1, i + 2, i + 3))
            add(v, f, 'gatestone')
        for (x0, z0), (x1, z1) in zip(pts, pts[1:]):
            add([(x0, -d / 2, z0), (x0, d / 2, z0), (x1, d / 2, z1), (x1, -d / 2, z1)], [(0, 1, 2, 3)], 'gatestone')
        for i in range(11):
            t = math.pi * (i + .5) / 11
            with move(-half * 1.14 * math.cos(t), -d / 2 - .02, spring + half * 1.2 * math.sin(t), 0, 1, 0, -90 + math.degrees(t)):
                box(0, 0, -.06, .11, .1, .15, 'marble', bevel=.012)
        put(whole('large_castle_door'), 1.62, z=SAND, y=.02)
        box(0, 0, top, 1.55, d + .16, .09, 'marble', bevel=.02)
        box(0, 0, top + .09, 1.4, d + .04, .3, 'gatestone', bevel=.02)
        box(0, 0, top + .39, 1.6, d + .2, .08, 'marble', bevel=.02)
        box(0, -d / 2 - .025, top + .13, 1.1, .02, .22, 'gold', bevel=.01)
        for i in range(7):
            with move(-.45 + .15 * i, -d / 2 - .04, top + .24, 0, 1, 90):
                rune(.15, 'dark', i * 3)
        put(whole('lion_head'), 1.02, z=top + .46, y=-.02, mat='gold')
        for s in (-1, 1):
            lathe([(.1, top + .47), (.07, top + .6), (.09, top + .7), (0, top + 1.1)], 'gold', 8, x=s * .62)
        for i in range(4):  # steps to the sand
            box(0, -d / 2 - .1 - .12 * i, SAND - .02, 1.1 + .16 * i, .16, .17 - .045 * i, 'marble', bevel=.01)
    for s in (-1, 1):
        with at(4.25, 90 + s * 11.5, 0, 1, SAND):
            brazier(0, 0, 0, .55, 1.15, 16)


PLAQUES = []


# --- the arcs -------------------------------------------------------------------------------------------------------
def is_night(ang):
    return ang % 360 < 40 or 93 <= ang % 360 < 140 or ang % 360 >= 270


GROUND = []


def height(r, a):
    """The floor is flat where the tokens stand, and wild behind it."""
    p = Vector(polar(r, a))
    edge = max(0, min(1, (r - 7.75) / .9))
    return FLOOR + edge * (.1 + .2 * noise.fractal(p * 1.3, 1, 2, 4)) + .02 * noise.noise(p * 5)


def arc(a0, a1):
    sector(R_IN + .05, R_OUT - .12, a0 + .3, a1 - .3, 0, .42, 'cliff', step=2)
    n = round((a1 - a0) / 3.4)
    for i in range(n):  # the outer frame, course by course
        p, q = a0 + (a1 - a0) * i / n, a0 + (a1 - a0) * (i + 1) / n
        sector(R_RIM + .1, R_OUT + .1, p + .08, q - .08, -.02, .3 + rnd(-.02, .02), 'cliff', step=2, bevel=.03, wob=.03)
        sector(R_RIM + .02, R_OUT + .02, p + .06, q - .06, .28, .7, 'frame', step=2, bevel=.025, wob=.012)
        sector(R_RIM - .03, R_OUT + .1, p + .05, q - .05, .69, .8 + rnd(-.008, .008), 'frame', step=2, bevel=.02, wob=.01)
        if i % 2:
            with at(R_OUT + .025, (p + q) / 2, 0, 1, .5):
                with move(0, 0, 0, 180, 1, 90):
                    rune(.2, 'rune_night' if is_night((p + q) / 2) else 'rune_day', i, .1)
    sector(R_OUT + .1, R_OUT + .115, a0 + .2, a1 - .2, .725, .765, 'gold', step=2)
    n = round((a1 - a0) / 3.1)
    for i in range(n):  # battlements, but not over the names
        p, q = a0 + (a1 - a0) * i / n, a0 + (a1 - a0) * (i + 1) / n
        m = (p + q) / 2
        if any(lo - 1 < m < hi + 1 for lo, hi in PLAQUES) or m - a0 < 5 or a1 - m < 5:
            continue
        h = rnd(.19, .25) if random.random() < .82 else rnd(.04, .12)
        sector(9.66, 10.04, p + .45, q - .45, .79, .8 + h, 'frame', step=2, bevel=.028, wob=.018)
        if h > .15:
            sector(9.62, 10.08, p + .35, q - .35, .8 + h, .85 + h, 'frame', step=2, bevel=.018, wob=.01)
        sector(9.66, 10.0, q - .5, q + .5, .79, .86 + rnd(-.02, .02), 'frame', step=2, bevel=.02, wob=.01)
    n = round((a1 - a0) / 4.6)
    for i in range(n):  # the inner kerb
        p, q = a0 + (a1 - a0) * i / n, a0 + (a1 - a0) * (i + 1) / n
        sector(R_IN - .02, R_IN + .2, p + .1, q - .1, -.02, .63 + rnd(-.015, .015), 'frame', step=2, bevel=.022, wob=.01)
    for a, s in ((a0, 1), (a1, -1)):  # the two ends, each with a pillar of light
        for j in range(5):
            r0, r1 = R_IN + .2 + j * .67, R_IN + .2 + (j + 1) * .67
            t = math.degrees(.26 / ((r0 + r1) / 2))
            sector(r0 + .015, r1 - .015, *sorted((a, a + s * t)), 0, .66, 'frame', bevel=.025, wob=.012)
        dark = is_night(a + s * 3)
        with at(9.5, a + s * 2.7, 0, 1, .78):
            box(0, 0, 0, .62, .62, .12, 'frame', bevel=.02)
            box(0, 0, .12, .46, .46, .5, 'frame', bevel=.03)
            box(0, 0, .62, .6, .6, .09, 'frame', bevel=.02)
            for k in range(4):
                with move(0, 0, .37, 90 * k):
                    with move(0, -.235, 0, 0, 1, 90):
                        rune(.26, 'rune_night' if dark else 'rune_day', k * 3 + int(a), .1)
            if dark:
                with move(0, 0, .74):
                    crystal(0, 0, .62, 'moonstone', 6)
                    glow(0, 0, .5, 12, MOONLIGHT)
            else:
                brazier(0, 0, .7, .2, 1.15, 14)
    ground(a0, a1)


def ground(a0, a1):
    na, nr = round((a1 - a0) * 2.2), 46
    r0, r1 = R_IN + .15, R_RIM + .1
    v, f = [], []
    for i in range(na + 1):
        for j in range(nr + 1):
            r, a = r0 + (r1 - r0) * j / nr, a0 + (a1 - a0) * i / na
            v.append(polar(r, a, height(r, a) - (.03 if r < 7.6 else 0)))
    for i in range(na):
        for j in range(nr):
            p = i * (nr + 1) + j
            f.append((p, p + 1, p + nr + 2, p + nr + 1))
    add(v, f, 'ground', smooth=True, uv=[(p[0], p[1]) for p in v])
    edges = [5.84, 6.26, 6.68, 7.1, 7.52]
    for k in range(4):  # the road: flat slabs, worn and uneven at the edges
        a = a0 + 2.9 + rnd(0, 2)
        while a < a1 - 3.6:
            b = min(a + rnd(2.5, 4.6), a1 - 2.7)
            if a1 - 2.7 - b < 1.4:
                b = a1 - 2.7
            sector(edges[k] + .02 + (rnd(0, .1) if k == 0 else 0), edges[k + 1] - .02 - (rnd(0, .16) if k == 3 else 0), a + .14, b - .14, FLOOR - .06, FLOOR + .03, 'road', step=1.3, bevel=.02, wob=.014)
            a = b
    for _ in range(round((a1 - a0) * 26)):  # grass between the slabs and behind the road
        r = rnd(7.5, 9.0) if random.random() < .82 else random.choice(edges[1:4]) + rnd(-.03, .03)
        a = rnd(a0 + 2.6, a1 - 2.6)
        if noise.noise(Vector(polar(r, a)) * 1.1) < -.12:
            continue
        x, y, _z = polar(r, a)
        tuft(x, y, height(r, a) - .01, rnd(.05, .11) if r > 7.5 else rnd(.03, .05), 'grass')


def spot(r, a, rot=0, s=1.0, dz=0.0):
    return at(r, a, rot, s, height(r, a) + dz)


def scatter(a0, a1, r0, r1, n, make):
    for _ in range(n):
        with spot(rnd(r0, r1), rnd(a0, a1), rnd(0, 360)):
            make()


def lantern(x, y, h=.62, mat='window', color=FIRE, power=5):
    with move(x, y, 0, rnd(-15, 15)):
        tube([(0, 0, 0), (0, 0, h), (.04, 0, h + .07), (.15, 0, h + .08)], [.03, .022, .02, .012], 'wood', n=6)
        chain((.15, 0, h + .08), (.15, 0, h), 0, .035)
        box(.15, 0, h - .13, .085, .085, .12, mat)
        for sx in (-1, 1):
            for sy in (-1, 1):
                beam((.15 + sx * .045, sy * .045, h - .14), (.15 + sx * .045, sy * .045, h), .012, 'iron')
        lathe([(.085, h - .02), (.02, h + .03), (0, h + .035)], 'iron', 4, turn=math.pi / 4, x=.15, smooth=False)
        box(.15, 0, h - .15, .11, .11, .015, 'iron')
        glow(.15, -.12, h - .08, power, color, .05)


def timber_portal(w=.62, h=.72):
    """The mouth of the mine."""
    for s in (-1, 1):
        beam((s * w / 2 * 1.12, -.02, -.05), (s * w / 2 * .9, -.02, h), .11, 'wood')
        beam((s * w / 2 * 1.12, .2, -.05), (s * w / 2 * .9, .2, h), .1, 'wood')
        beam((s * w / 2 * .92, -.02, h * .72), (s * w * .2, -.02, h), .06, 'wood')
    beam((-w * .72, -.03, h + .04), (w * .72, -.03, h + .04), .13, 'wood')
    beam((-w * .66, .2, h + .04), (w * .66, .2, h + .04), .11, 'wood')
    add([(-w / 2, .26, 0), (w / 2, .26, 0), (w / 2, .26, h), (-w / 2, .26, h)], [(0, 1, 2, 3)], 'mine')


def gold_heap(r, h, n=90):
    lathe([(r, 0), (r * .8, h * .45), (r * .4, h * .85), (0, h)], 'gold', 14)
    for _ in range(n):
        a, q = rnd(0, 6.28), math.sqrt(rnd(0, 1.25))
        z = h * max(0, 1 - q) + .012
        with move(q * r * math.cos(a), q * r * math.sin(a), z, 0, 1, rnd(-40, 40), rnd(-40, 40)):
            lathe([(.032, -.005), (.032, .005)], 'gold', 9, smooth=False)


def trabajo():
    # the mine: a crag with a timbered mouth, veins of gold crystal and a loaded cart
    with spot(8.4, 180.4):
        rock(-.62, .22, 1.25, -.12, 'namaqualand_boulder_03', 20, stretch=(1, 1, 1.1))
        rock(.62, .2, 1.2, -.12, 'namaqualand_boulder_03', 150, stretch=(1, 1, 1.05))
        rock(.0, .42, 1.5, .1, 'namaqualand_boulder_03', 70, stretch=(1, .9, .85))
        with move(0, -.38, .02):
            timber_portal(.6, .6)
            glow(0, .1, .3, 5, FIRE)
        for x, y, z, s in ((-.6, -.3, .62, .4), (.48, -.3, .5, .42), (.66, -.45, .0, .36), (-.72, -.45, .0, .34), (.0, -.12, .95, .46)):
            with move(x, y, z, 0, 1, 35):
                crystal(0, 0, s, 'amber', 5)
        glow(0, -.5, 1.2, 4, (1, .6, .15))
        for s in (-1, 1):
            beam((s * .13, -.4, .035), (s * .13, -1.0, .035), .025, 'iron')
        for i in range(6):
            beam((-.2, -.42 - i * .1, .012), (.2, -.42 - i * .1, .012), .04, 'wood')
        with move(.02, -.78, .06, 0, .8):
            for s in (-1, 1):
                for y in (-.14, .14):
                    with move(s * .16, y, .06, 0, 1, 0, 90):
                        lathe([(.07, -.015), (.07, .015)], 'iron', 12, smooth=False)
            v = [(-.17, -.22, .09), (.17, -.22, .09), (.17, .22, .09), (-.17, .22, .09), (-.23, -.28, .36), (.23, -.28, .36), (.23, .28, .36), (-.23, .28, .36)]
            add(v, BOX, 'wood', bevel=.01)
            for z, k in ((.13, 1.03), (.34, 1.22)):
                q = [(-.17 * k - .012, -.22 * k - .012, z), (.17 * k + .012, -.22 * k - .012, z), (.17 * k + .012, .22 * k + .012, z), (-.17 * k - .012, .22 * k + .012, z)]
                for a, b in zip(q, q[1:] + q[:1]):
                    beam(a, b, .025, 'iron')
            with move(0, 0, .33):
                gold_heap(.2, .16, 50)
                crystal(.05, .05, .26, 'amber', 4)
    with spot(8.62, 187 - 2.9):
        rock(0, 0, .8, -.1)
    for a, r, s in ((170.4, 8.75, .7), (171.4, 8.35, .4), (186, 8.0, .45)):
        with spot(r, a):
            rock(0, 0, s, -.06)
    # the forge: open hall, hearth, chimney, and the wheel that moves the bellows
    with spot(8.3, 147.4, 3):
        w, d, h = 1.5, .95, .95
        box(0, .02, -.1, w + .16, d + .16, .18, 'wallstone', bevel=.02)
        for x in (-w / 2, 0, w / 2):
            for y in (-d / 2, d / 2):
                beam((x, y, .05), (x, y, h), .09, 'wood')
        for y in (-d / 2, d / 2):
            beam((-w / 2 - .1, y, h), (w / 2 + .1, y, h), .1, 'wood')
            for x in (-w / 2, w / 2):
                beam((x, y, h - .25), (x * .68, y, h), .055, 'wood')
        box(0, d / 2 - .05, .05, w, .12, h - .05, 'wallstone')
        gable_roof(w + .34, d + .42, h + .04, .72, 'slate', 'wood')
        box(.38, .2, .05, .62, .5, .52, 'wallstone', bevel=.02)
        lathe([(.36, .57), (.24, .85), (.17, 1.2), (.15, 2.15), (.2, 2.18), (.2, 2.28)], 'wallstone', 12, x=.38, y=.24, smooth=False)
        box(.38, -.06, .16, .38, .03, .26, 'lava')
        flame(.38, -.08, .16, .3, .1)
        glow(.38, -.35, .4, 16, FIRE)
        flame(.38, .24, 2.26, .26, .08)
        glow(.38, .24, 2.45, 5, FIRE)
        with move(-.3, -.35, .08, 25, 1.15):
            anvil()
        with move(-.62, .1, .08):
            put(whole('wooden_barrels_01', 'barrel01'), .36)
    with spot(8.42, 140.4, 0, .92):
        with move(0, 0, -.02):
            lathe([(.62, -.05), (.62, .03)], 'water', 24)
        for i in range(17):
            t = 2 * math.pi * i / 17
            rock(.64 * math.cos(t), .64 * math.sin(t), rnd(.2, .32), -.06)
        with move(0, 0, .56, 90):
            wheel(.6)
        for y in (-.3, .3):
            beam((-.28, y, -.05), (0, y, .64), .07, 'wood')
            beam((.28, y, -.05), (0, y, .64), .07, 'wood')
        tube([(0, -.4, .56), (0, .4, .56)], .04, 'iron', n=8)
    # the yard in front of the name
    with spot(8.2, 163.4, 12):
        logs(3)
    with spot(8.0, 169.0, -15):
        weapon_rack()
    with spot(8.62, 158.6, 0):
        for x, y in ((0, 0), (.3, .02), (.15, .26)):
            put(whole('wine_barrel_01'), .32, x, y)
    with spot(7.95, 158.8, 30):
        put(whole('wooden_crate_01'), .5, axis=0)
        with move(0, 0, .19):
            gold_heap(.11, .07, 24)
    with spot(8.0, 174.0, 0):
        put(whole('picke_dirty_01'), .62, 0, 0, .03, 20, 62)
        rock(.12, .06, .3)
    for r, a, s in ((8.86, 167.4, .6), (8.86, 162.4, .5)):
        with spot(r, a):
            tree(0, 0, s, 'leaf', 120)
    scatter(142, 185, 7.6, 7.85, 9, lambda: rock(0, 0, rnd(.08, .2)))


def gable_roof(w, d, z, h, mat='slate', trim='wood'):
    """Steep, with a sag in the ridge; the ridge runs along x."""
    n = 6

    def ridge(u):
        return z + h - .09 * math.sin(math.pi * u)
    for side in (-1, 1):
        rows = 6
        for k in range(rows):  # overlapping courses
            g = []
            t0, t1 = k / rows, (k + 1.12) / rows
            for t, lift in ((t0, .045), (min(1, t1), .012)):
                g.append([(-w / 2 + w * i / n, side * d / 2 * (1 - t) ** 1.12, z - .14 * (1 - t) * 0 + (ridge(i / n) - z) * t + lift) for i in range(n + 1)])
            v = [p for row in g for p in row]
            v += [(x, y, q - .04) for x, y, q in v]
            m = n + 1
            f = []
            for i in range(n):
                a, b, c, e = i, i + 1, m + i + 1, m + i
                f += [(a, b, c, e) if side < 0 else (e, c, b, a), (a + 2 * m, b + 2 * m, b, a) if side < 0 else (a, b, b + 2 * m, a + 2 * m)]
            uv = [(p[0], math.hypot(p[1], p[2])) for p in v]
            add(v, f, mat, uv=uv)
    for x in (-w / 2, w / 2):
        for side in (-1, 1):
            beam((x, side * d / 2 * 1.02, z - .02), (x, 0, z + h + .02), .06, trim)
        add([(x * .9, -d / 2 * .82, z), (x * .9, d / 2 * .82, z), (x * .9, 0, z + h * .92)], [(0, 1, 2), (2, 1, 0)], 'planks')
        lathe([(.03, z + h), (.035, z + h + .06), (0, z + h + .26)], 'gold', 6, x=x)
    tube([(-w / 2 + w * i / n, 0, ridge(i / n) + .03) for i in range(n + 1)], .035, 'iron', n=6)


def wheel(r=.55):
    """A water wheel in the x-z plane."""
    n = 14
    for y in (-.13, .13):
        for i in range(n):
            a, b = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
            beam((r * math.cos(a), y, r * math.sin(a)), (r * math.cos(b), y, r * math.sin(b)), .075, 'wood', w=.05)
        for i in range(n // 2):
            a = 2 * math.pi * i / n
            beam((-r * math.cos(a), y, -r * math.sin(a)), (r * math.cos(a), y, r * math.sin(a)), .04, 'wood')
    for i in range(n):
        a = 2 * math.pi * (i + .5) / n
        c, s = math.cos(a), math.sin(a)
        add([(r * .84 * c, -.17, r * .84 * s), (r * .84 * c, .17, r * .84 * s), (r * 1.1 * c, .17, r * 1.1 * s), (r * 1.1 * c, -.17, r * 1.1 * s)], [(0, 1, 2, 3), (3, 2, 1, 0)], 'planks')


def logs(n=3):
    for row in range(n):
        for i in range(n - row):
            y = (i - (n - row - 1) / 2) * .2
            l = rnd(.42, .5)
            tube([(-l, y, .1 + row * .17), (l, y, .1 + row * .17)], .097, 'bark', n=12, cap=False)
            with move(0, y, .1 + row * .17, 0, 1, 0, 90):
                lathe([(.094, -l), (.094, l)], 'cutwood', 12, smooth=False)


def anvil():
    lathe([(.17, 0), (.14, .05), (.15, .2)], 'bark', 10)
    box(0, 0, .2, .2, .14, .05, 'iron', bevel=.01)
    box(0, 0, .25, .1, .09, .07, 'iron')
    box(0, 0, .32, .3, .13, .08, 'iron', bevel=.012)
    tube([(.14, 0, .37), (.24, 0, .38), (.33, 0, .395)], [.05, .035, .006], 'iron', n=8, flat=.7)
    with move(-.18, -.02, .405, 0, 1, 0, 90):
        lathe([(.018, 0), (.02, .4), (0, .47)], 'hot', 4, smooth=False)
    glow(0, -.05, .55, 1.6, EMBER, .04)
    put(whole('cross_pein_hammer'), .34, -.02, .16, .24, 40, 70)


def weapon_rack():
    for x in (-.36, .36):
        beam((x, 0, 0), (x, 0, .5), .05, 'wood')
        beam((x, -.14, 0), (x, .14, 0), .05, 'wood')
    beam((-.4, 0, .46), (.4, 0, .46), .045, 'wood')
    beam((-.4, 0, .16), (.4, 0, .16), .045, 'wood')
    for i, (k, l) in enumerate((('antique_estoc', .78), ('ornate_war_hammer', .66), ('wooden_axe', .6), ('ornate_medieval_mace', .6), ('antique_estoc', .72))):
        put(whole(k), l, -.27 + .135 * i, -.08, .02, 0 if k != 'wooden_axe' else 90, -9)


def descanso():
    # the ancient tree
    with spot(8.22, 136.0, 0, .94, -.05):
        tips = []
        pts = [(0, 0, 0), (.05, .02, .35), (-.04, .04, .7), (.04, 0, 1.0)]
        tube(pts, [.34, .24, .2, .19], 'bark', n=14)
        for i in range(9):  # roots
            a = 2 * math.pi * i / 9 + rnd(-.2, .2)
            c, s, l = math.cos(a), math.sin(a), rnd(.55, .95)
            tube([(.12 * c, .12 * s, .5), (.26 * c, .26 * s, .2), (.42 * c, .42 * s, .07), (l * c + rnd(-.1, .1), l * s + rnd(-.1, .1), .02), (l * 1.25 * c, l * 1.25 * s, -.05)], [.12, .12, .085, .05, .015], 'bark', n=8)
        for i in range(6):
            a = 2 * math.pi * i / 6 + .3
            branch((.04, 0, .8 + .08 * (i % 3)), (math.cos(a), math.sin(a), .5 + .5 * (i % 3)), .5, .11, 2, tips)
        for t in tips:
            leaves(t.x, t.y, t.z + .03, .27, 120, 'leaf_moon' if random.random() < .5 else 'leaf_teal', .05, .8)
            if random.random() < .3:
                tube([(t.x, t.y, t.z), (t.x + .01, t.y, t.z - .3)], .004, 'iron', n=4)
                ball(t.x + .01, t.y, t.z - .33, .035, 'spirit', n=8)
        glow(0, -.6, 1.5, 9, MOONLIGHT, .2)
        glow(0, -.55, .5, 4, MOONLIGHT, .1)
    # the moon well
    with spot(8.22, 116.4):
        lathe([(.95, -.06), (.95, .05), (.93, .06)], 'slab', 32, smooth=False)
        lathe([(.76, .05), (.76, .13), (.74, .14)], 'slab', 32, smooth=False)
        for i in range(16):
            sector(.5, .66, i * 22.5 + 1, i * 22.5 + 21.5, .12, .3, 'frame_n', step=8, bevel=.014, wob=.006)
        lathe([(.51, .1), (.51, .25)], 'moonwater', 32, smooth=False)
        for i in range(8):
            with at(.84, i * 45 + 22, 0, 1, .062):
                rune(.17, 'rune_night', i * 2)
        glow(0, 0, .55, 13, MOONLIGHT, .3)
    for a, s in ((108.6, .8), (124.2, .8)):
        with spot(8.3, a, 0, 1, -.05):
            box(0, 0, 0, .26, .17, .62 * s, 'frame_n', bevel=.03, wob=.025)
            with move(0, -.1, .36 * s, 0, 1, 90):
                rune(.24, 'rune_night', int(a))
    # the camp among the ruined arches
    with spot(8.62, 97.0, -3, .95, -.05):
        gothic_ruin()
    with spot(7.98, 101.6, 14):
        tent('canvas_teal')
    with spot(7.85, 95.8):
        campfire(.85)
    for r, a in ((7.85, 111.4), (7.85, 122.0)):
        with spot(r, a):
            lantern(0, 0, .55, color=FIRE, power=4)
    for r, a, s in ((8.8, 138.0, 1.15), (8.3, 139.0, .8), (8.8, 128.4, .55)):
        with spot(r, a):
            pine(0, 0, s, 'needles')
    for _ in range(24):
        with spot(rnd(7.65, 8.7), random.choice((rnd(120, 127), rnd(105, 112), rnd(127, 138)))):
            mushroom(0, 0, rnd(.4, 1.0))
    for _ in range(9):
        with spot(rnd(7.7, 8.8), rnd(104, 138)):
            put(random.choice(list(model('fern_02').values())), rnd(.3, .5), axis=0, rot=rnd(0, 360))
    scatter(94, 139, 7.65, 8.9, 14, lambda: rock(0, 0, rnd(.1, .3)))


def campfire(s=1.0):
    with move(0, 0, 0, 0, s):
        for i in range(9):
            a = 2 * math.pi * i / 9
            rock(.24 * math.cos(a), .24 * math.sin(a), .15, -.02)
        for i in range(6):
            a = 2 * math.pi * i / 6
            tube([(.2 * math.cos(a), .2 * math.sin(a), .02), (0, 0, .2)], .03, 'coal', n=6)
        flame(0, 0, .04, .55, .14)
        glow(0, 0, .4, 14 * s, FIRE, .1)


def gothic_ruin():
    """Two pointed arches of a fallen abbey."""
    for x, h in ((-.62, 1.3), (0, 1.55), (.62, .8)):
        box(x, 0, 0, .24, .26, .16, 'frame_n', bevel=.02)
        z = .16
        while z < h - .06:
            box(x + rnd(-.01, .01), 0, z, .17, .19, .15, 'frame_n', bevel=.016, wob=.008)
            z += .152
    for x0, x1, z, part in ((-.62, 0, 1.28, 1.0), (0, .62, 1.28, .48)):
        w = x1 - x0
        n = 14
        for i in range(round(n * part)):
            t = (i + .5) / n
            u = abs(t - .5) * 2
            hgt = .55 * math.sqrt(max(0, 1 - u ** 1.7))
            slope = (.5 - t) * 2
            with move(x0 + w * t, 0, z + hgt, 0, 1, 0, -math.degrees(math.atan2(slope * 1.6, 1))):
                box(0, 0, -.06, .1, .17, .13, 'frame_n', bevel=.012, wob=.006)
    for _ in range(9):
        box(rnd(-.7, .9), rnd(-.45, -.1), 0, rnd(.1, .2), rnd(.1, .17), rnd(.07, .13), 'frame_n', bevel=.015, wob=.02)


def tent(mat, w=.98, d=1.05, h=.82):
    """Heavy cloth over two crossed poles."""
    n, m = 12, 8
    for side in (-1, 1):
        g = []
        for i in range(m + 1):
            t = i / m
            row = []
            for j in range(n + 1):
                u = j / n
                sag = math.sin(math.pi * t) * .07 + .015 * math.sin(u * 19) * (1 - t)
                row.append((side * (w / 2 * (1 - t) ** 1.0 - sag * .8), -d / 2 + d * u + (.05 if j == 0 else 0) * (1 - t), max(0, h * t - sag * .5 - .05 * math.sin(math.pi * u) * t)))
            g.append(row)
        sheet(g, mat)
        sheet([[(x * .985, y, z - .012) for x, y, z in row] for row in g], 'linen')
    for y in (-d / 2 - .02, d / 2 + .02):
        for s in (-1, 1):
            tube([(s * w / 2 * 1.04, y, -.03), (-s * .08, y, h + .13)], .018, 'wood', n=6)
    add([(-w / 2, d / 2 - .03, 0), (w / 2, d / 2 - .03, 0), (0, d / 2 - .03, h)], [(0, 1, 2), (2, 1, 0)], mat)
    for s in (-1, 1):
        add([(s * w / 2, -d / 2 + .03, 0), (s * w * .24, -d / 2 - .06, 0), (0, -d / 2 + .02, h * .97)], [(0, 1, 2), (2, 1, 0)], mat)
        beam((s * (w / 2 + .2), 0, 0), (s * w * .2, 0, h * .55), .008, 'linen')
    box(0, .05, 0, .34, .7, .07, 'fur', bevel=.02)
    glow(0, 0, .3, 2.5, FIRE, .05)


def tienda():
    # the alchemist's crooked house
    with spot(8.34, 80.2, 0):
        crooked_house()
    # the arms merchant under his canopy
    with spot(8.28, 45.2, 0):
        canopy('velvet', 1.4, .95)
        box(0, -.16, 0, 1.25, .36, .38, 'planks', bevel=.01)
        box(0, -.17, .38, 1.36, .46, .05, 'wood', bevel=.012)
        for i, (k, l) in enumerate((('antique_estoc', .7), ('ornate_war_hammer', .6), ('ornate_medieval_mace', .55), ('antique_estoc', .66))):
            with move(-.45 + .3 * i, -.38, .46, 0, 1, -90):
                put(whole(k), l, rot=rnd(-8, 8), z=0)
        for x in (-.5, 0, .5):
            put(whole('kite_shield'), .5, x, .34, .5, 0, 6)
        with move(.7, -.35, 0):
            put(whole('wooden_barrels_01', 'barrel02'), .36)
        glow(0, 0, .85, 7, FIRE, .1)
    # the goods laid out in front of the name
    with spot(8.18, 66.8, 3):
        rug('velvet', 1.35, .72)
        with move(-.38, .06, .02, 18):
            chest(.56)
        for i, (x, y) in enumerate(((.02, .16), (.16, .02), (.0, -.12))):
            put(model('brass_goblets')[f'brass_goblet_0{i + 1}'.replace('brass_goblet_', 'brass_goblet_')] if f'brass_goblet_0{i + 1}' in model('brass_goblets') else random.choice(list(model('brass_goblets').values())), .18, x, y, .02)
        put(whole('brass_vase_03'), .34, .42, .16, .02)
        put(whole('brass_pot_01'), .2, .42, -.14, .02)
        with move(.24, -.2, .02):
            gold_heap(.09, .05, 22)
    with spot(8.18, 57.6, -3):
        rug('cloth_blue', 1.1, .72)
        for i in range(9):
            potion(-.4 + .1 * i, .08 + .12 * (i % 2), .02, i)
        with move(0, -.2, .05, 0, 1, -88):
            put(whole('antique_estoc'), .8, rot=0, roll=0)
        put(whole('brass_candleholders', '02'), .3, .42, -.14, .02)
        glow(0, -.1, .3, 1.5, (.5, 1, .6), .05)
    for r, a in ((7.82, 72.8), (7.82, 53.2)):
        with spot(r, a):
            lantern(0, 0, .66, power=4)
    with spot(8.3, 73.2, 10):
        put(whole('wooden_crate_01'), .5, 0, .06, axis=0)
        put(whole('wine_barrel_01'), .34, .1, -.24)
    with spot(8.72, 61.8, -8):
        put(whole('wooden_crate_01'), .48, axis=0)
        put(whole('wine_barrel_01'), .3, .4, .02)
        put(whole('wine_barrel_01'), .3, -.38, .04)
    for r, a, s in ((8.86, 85.3, .55), (8.9, 74.6, .5)):
        with spot(r, a):
            tree(0, 0, s, 'leaf', 120)
    with spot(8.6, 39.4):
        rock(0, 0, .5)
    scatter(43, 84, 7.6, 7.8, 9, lambda: rock(0, 0, rnd(.07, .16)))


def potion(x, y, z, i):
    m = ('potion_red', 'potion_green', 'potion_violet', 'potion_blue')[i % 4]
    s = rnd(.85, 1.15)
    if i % 3:
        lathe([(.02, z), (.05 * s, z + .02), (.055 * s, z + .06), (.03, z + .11), (.016, z + .13)], m, 12, x=x, y=y)
        lathe([(.016, z + .13), (.016, z + .18), (.022, z + .185)], 'bottle', 10, x=x, y=y)
        lathe([(.013, z + .18), (.013, z + .21)], 'wood', 8, x=x, y=y)
    else:
        lathe([(.035, z), (.038, z + .13), (.02, z + .16)], m, 10, x=x, y=y)
        lathe([(.02, z + .16), (.02, z + .19)], 'wood', 8, x=x, y=y)


def rug(mat, w, d):
    n = 14
    sheet([[(-w / 2 + w * i / n, y, .022 + .008 * math.sin(i * 1.7 + y * 9)) for i in range(n + 1)] for y in (-d / 2, -d / 6, d / 6, d / 2)], mat)
    for k, q in ((.93, .02), (.8, .008)):
        p = [(-w / 2 * k, -d / 2 * k), (w / 2 * k, -d / 2 * k), (w / 2 * k, d / 2 * k), (-w / 2 * k, d / 2 * k)]
        for a, b in zip(p, p[1:] + p[:1]):
            beam((*a, .034), (*b, .034), .008, 'goldcloth', w=q)
    for s in (-1, 1):
        for i in range(12):
            y = -d / 2 + d * (i + .5) / 12
            beam((s * w / 2, y, .022), (s * (w / 2 + .06), y + rnd(-.01, .01), .01), .008, 'goldcloth')


def chest(l):
    """The library's chest, open, with its treasure."""
    b = whole('treasure_chest', 'bottom')
    lid = whole('treasure_chest', 'lid')
    k = l / .96
    put(b, l, axis=0)
    with move(0, .2 * k, .44 * k, 0, 1, -68):
        put(lid, l * .94, 0, -.26 * k * 0 - .2 * k, -.02, axis=0)
    with move(0, 0, .34 * k):
        gold_heap(.2 * k * 1.6, .22 * k, 70)
        crystal(.12 * k, -.02, .16, 'ruby', 3)
        crystal(-.14 * k, 0, .14, 'moonstone', 3)


def canopy(mat, w, d, h=1.02):
    for x in (-w / 2, w / 2):
        for y, hh in ((-d / 2, h), (d / 2, h + .28)):
            lathe([(.035, 0), (.026, hh)], 'wood', 7, x=x, y=y)
            lathe([(.03, hh), (.045, hh + .03), (0, hh + .16)], 'gold', 6, x=x, y=y)
    n, m = 20, 8
    g = []
    for i in range(m + 1):
        t = i / m
        y = -d / 2 - .16 + (d + .2) * t
        g.append([(-w / 2 - .08 + (w + .16) * j / n, y, h - .1 + .38 * t - .11 * math.sin(math.pi * t) * (1 + .3 * math.sin(math.pi * j / n)) - .05 * math.sin(math.pi * j / n) + .012 * math.sin(j * 2.1)) for j in range(n + 1)])
    sheet(g, mat)
    front = g[0]
    sheet([front, [(x, y - .015, z - (.1 if j % 4 != 2 else .17) - .02) for j, (x, y, z) in enumerate(front)]], mat, smooth=False)
    for (x, y, z), (x1, y1, z1) in zip(front, front[1:]):
        beam((x, y - .012, z), (x1, y1 - .012, z1), .014, 'goldcloth', w=.03)
    for j, (x, y, z) in enumerate(front):
        if j % 4 == 2:
            ball(x, y - .015, z - .21, .02, 'gold')


def crooked_house():
    w, d = 1.05, .78
    box(0, 0, -.12, w + .06, d + .06, .7, 'wallstone', bevel=.015)
    with move(0, -d / 2 - .035, 0):
        box(-.2, 0, -.05, .34, .05, .52, 'wood', bevel=.01)
        for i in range(4):
            beam((-.32 + .08 * i, -.03, -.04), (-.32 + .08 * i, -.03, .43), .02, 'planks', w=.07)
        ball(-.09, -.05, .2, .018, 'gold')
    with move(.24, -d / 2 - .035, .12):
        window(.24, .32)
    z, h, k = .58, .62, 1.16
    for x in (-w / 2, -w / 6, w / 6, w / 2):  # corbels
        beam((x, -d / 2 - .02, z - .16), (x * k, -d / 2 * k * 1.08, z), .055, 'wood')
    box(0, 0, z, w * k, d * k, .08, 'wood', bevel=.01)
    box(0, 0, z + .06, w * k * .96, d * k * .96, h, 'plaster')
    X, Y = w * k / 2, d * k / 2
    for x in (-X, -X / 3, X / 3, X):
        for y in (-Y, Y):
            beam((x, y, z), (x + .02, y, z + h + .06), .065, 'wood')
    for y in (-Y, Y):
        beam((-X, y, z + h + .05), (X, y, z + h + .05), .07, 'wood')
        beam((-X, y, z + .32), (X, y, z + .32), .045, 'wood')
        beam((-X, y, z + .06), (-X / 3, y, z + .32), .04, 'wood')
        beam((X, y, z + .06), (X / 3, y, z + .32), .04, 'wood')
    for x in (-X, X):
        beam((x, -Y, z + h + .05), (x, Y, z + h + .05), .07, 'wood')
        beam((x, -Y, z + .06), (x, Y, z + h), .045, 'wood')
    for x in (-X * .67, 0, X * .67):
        with move(x, -Y - .02, z + .36):
            window(.17, .24)
    glow(0, -Y - .3, z + .45, 4, FIRE, .1)
    gable_roof(w * k + .3, d * k + .34, z + h + .05, .92, 'slate_violet')
    with move(-.3, -.08, z + h + .5):  # a crooked turret
        lathe([(.17, 0), (.19, .42), (.24, .48), (.24, .54)], 'plaster', 8, smooth=False)
        with move(0, -.18, .16):
            window(.12, .2)
        spire(.23, .85, 'slate_violet', 8, .56)
    lathe([(.09, z + h), (.075, z + h + 1.0), (.1, z + h + 1.02), (.1, z + h + 1.1)], 'wallstone', 8, x=.36, y=.18, smooth=False)
    beam((w / 2, -d / 2, .5), (w / 2 + .0, -d / 2 - .36, .52), .03, 'iron')
    with move(w / 2, -d / 2 - .26, .3):
        lathe([(.02, 0), (.07, .02), (.08, .07), (.035, .13), (.03, .19)], 'potion_green', 12)
    with move(-w / 2 - .12, -d / 2 - .12, 0):
        put(whole('wooden_barrels_01', 'barrel01'), .34)


def ring():
    """The pit: a cracked black platform, chains between four spiked pillars, and a circle that burns."""
    with spot(8.16, 19.0, 0, 1.0, -.04):
        n = 8
        for r, z0, z1 in ((1.02, -.06, .12), (.88, .1, .26)):
            for i in range(n * 2):
                a0 = 360 * i / (n * 2)
                sector(.3, r, a0 + .4, a0 + 360 / (n * 2) - .4, z0, z1, 'obsidian', step=30, bevel=.018, wob=.008)
        lathe([(.42, .2), (.42, .268)], 'obsidian', 24, smooth=False)
        for r in (.46, .7):
            tube([(r * math.cos(t), r * math.sin(t), .262) for t in (2 * math.pi * i / 40 for i in range(41))], .012, 'ember', n=5, cap=False)
        for i in range(10):
            with at(.58, i * 36, 0, 1, .262):
                rune(.17, 'ember', i)
        for i in range(3):  # a triangle inside the circle
            p, q = math.radians(90 + 120 * i), math.radians(210 + 120 * i)
            beam((.44 * math.cos(p), .44 * math.sin(p), .27), (.44 * math.cos(q), .44 * math.sin(q), .27), .01, 'ember', w=.02)
        glow(0, 0, .6, 9, EMBER, .4)
        tops = []
        for i in range(4):
            a = math.radians(45 + 90 * i)
            x, y = .98 * math.cos(a), .98 * math.sin(a)
            with move(x, y, 0, 45 + 90 * i):
                box(0, 0, -.05, .24, .24, .3, 'obsidian', bevel=.02)
                lathe([(.1, .25), (.075, .62), (.11, .67), (.11, .73)], 'obsidian', 6, smooth=False)
                lathe([(.07, .73), (.075, .8), (0, 1.1)], 'iron', 4, smooth=False)
                for k in range(4):
                    b = math.pi / 2 * k
                    tube([(.08 * math.cos(b), .08 * math.sin(b), .69), (.2 * math.cos(b), .2 * math.sin(b), .77), (.22 * math.cos(b), .22 * math.sin(b), .87)], [.025, .018, .002], 'iron', n=5)
            tops.append((x, y))
        for i in range(4):
            (x, y), (x1, y1) = tops[i], tops[(i + 1) % 4]
            for z, sag in ((.62, .14), (.42, .11)):
                if i != 3 or z < .6:
                    chain((x * .95, y * .95, z), (x1 * .95, y1 * .95, z), sag, .075)
    for r, a, k in ((8.0, 1.2, 1), (8.0, 33.4, 1)):
        with spot(r, a):
            brazier(0, 0, 0, .55, 1.2, 17)
    for a, w in ((37.0, 1),):
        with spot(8.62, a, -8 if w else 8):
            pole_banner(0, 0, 2.0, .56, 'velvet', 6, 0, 1.25)
    with spot(8.7, 31.0, 20):
        put(whole('bull_head'), .62, z=.32, rot=0)
        box(0, 0, -.1, .42, .42, .44, 'obsidian', bevel=.03)
    with spot(8.72, 4.6, -10):
        weapon_rack()
    for r, a, s, h in ((8.8, 33.2, .7, 2.3), (8.4, 36.2, .55, 1.6), (8.9, 28.2, .4, 1.2), (8.6, -1.6, .5, 1.3)):
        with spot(r, a):  # fangs of black rock
            spike(s * .32, s * h)
    for _ in range(6):
        with spot(rnd(7.65, 7.95), random.choice((rnd(2, 8), rnd(26, 34))), rnd(0, 360)):
            skull_small(rnd(.09, .13))
    scatter(-4, 38, 7.65, 8.9, 14, lambda: rock(0, 0, rnd(.1, .3), mat='obsidian'))


def spike(r, h):
    k, ph = rnd(-.25, .25), rnd(0, 6)
    prof = [(1, 0), (.86, .2), (.6, .5), (.34, .78), (0, 1)]
    v, f, n = [], [], 7
    for i, (q, t) in enumerate(prof):
        for j in range(n):
            a = 2 * math.pi * j / n + ph + t
            c = r * q * rnd(.8, 1.2)
            v.append((c * math.cos(a) + k * t * h * .6, c * math.sin(a) + k * .4 * t * h, -.08 + h * t))
    for i in range(len(prof) - 1):
        f += [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for j in range(n)]
    add(v, f, 'obsidian')


def skull_small(s):
    ball(0, 0, s * .75, s * .62, 'bone', n=12, squash=.9, smooth=True)
    box(0, -s * .42, s * .1, s * .62, s * .5, s * .45, 'bone', bevel=s * .12)
    for x in (-1, 1):
        ball(x * s * .24, -s * .52, s * .72, s * .17, 'dark', n=8)
    ball(0, -s * .66, s * .46, s * .07, 'dark', n=6)


def evento():
    # by day: a dragon's bones by the wizard's tower
    with spot(8.3, 203.0, 0, 1.0, -.1):
        rock(-.1, .1, 1.7, -.2, 'namaqualand_boulder_03', 40, stretch=(1, 1, .9))
        with move(0, 0, .45):
            tower(.42, 1.95, 1.3, 'wallstone', 'slate', turn=20)
            with move(.42, -.1, 1.05):
                lathe([(.03, -.35), (.2, -.05), (.21, .4), (.26, .45), (.26, .5)], 'wallstone', 12)
                with move(0, -.2, .08):
                    window(.13, .24)
                spire(.25, .75, 'slate', 10, .52)
        for i in range(5):
            box(-.05 + .02 * i, -.5 - .11 * i, -.05, .4, .15, .42 - .085 * i, 'wallstone', bevel=.012, wob=.008)
        glow(0, -.75, 1.4, 5, FIRE, .1)
    dragon_bones()
    # in the middle: the bonfire of the adventurers
    with spot(8.05, 271.4):
        campfire(1.3)
    for a, t in ((275.4, 1),):
        with spot(7.98, a, 70 if t else -70):
            tube([(-.32, 0, .09), (.32, 0, .09)], .085, 'bark', n=10)
    with spot(8.62, 266.6, 10):
        chest(.46)
    with spot(8.5, 276.6, 30):
        put(whole('wine_barrel_01'), .32)
        put(whole('wooden_crate_01'), .46, .1, .36, axis=0, rot=20)
    # by night: the portal
    with spot(8.3, 305.5, 0, 1.0, -.03):
        portal()
    for a, s in ((292.6, .95), (297.4, .75), (314.2, .8), (318.8, 1.0)):
        with spot(8.35, a, rnd(-10, 10), 1, -.05):
            box(0, 0, 0, .27, .18, .85 * s, 'frame_n', bevel=.035, wob=.035)
            with move(0, -.11, .5 * s, 0, 1, 90):
                rune(.26, 'rune_violet', int(a))
            with move(0, .11, .5 * s, 180, 1, 90):
                rune(.26, 'rune_violet', int(a))
    graveyard()
    for r, a, s in ((8.85, 210.6, .7), (8.85, 194.8, .55), (8.75, 262.6 - 3.2, .0)):
        if s:
            with spot(r, a):
                tree(0, 0, s, 'leaf', 130)
    for r, a, s in ((8.85, 284.0, .95), (8.5, 287.0, .7), (8.88, 299.8, .6), (8.9, 322.2, 1.05)):
        with spot(r, a):
            pine(0, 0, s, 'needles')
    for r, a in ((7.8, 285.2), (7.8, 299.6 - .4), (7.8, 325.0)):
        with spot(r, a):
            lantern(0, 0, .6, 'spirit', VIOLET, 3)
    scatter(206, 345, 7.65, 8.9, 32, lambda: rock(0, 0, rnd(.08, .3)))


def portal():
    r, cz = .82, 1.12
    n = 18
    for i in range(n):  # the ring of stones
        a = 360 * (i + .5) / n
        with move(r * math.cos(math.radians(a)), 0, cz + r * math.sin(math.radians(a)), 0, 1, 0, 90 - a):
            box(0, 0, -.12, .285, .3, .26, 'frame_n', bevel=.022, wob=.014)
            for s in (-1, 1):
                with move(0, s * .162, .01, 0 if s < 0 else 180, 1, 90):
                    rune(.13, 'rune_violet', i * 3)
    for s in (-1, 1):  # two horns of stone hold it
        pts = [(s * .55, 0, -.05), (s * .98, 0, .35), (s * 1.16, 0, .95), (s * 1.06, 0, 1.6), (s * .74, 0, 2.2)]
        tube(pts, [.26, .2, .16, .1, .008], 'obsidian', n=7, smooth=False)
    m, rings = 48, 14
    v, uv, f = [(0, 0, cz)], [(100, 0)], []
    for k in range(1, rings + 1):
        q = r * .92 * k / rings
        for j in range(m):
            a = 2 * math.pi * j / m
            v.append((q * math.cos(a), .05 * (1 - k / rings) * math.sin(3 * a + k), cz + q * math.sin(a)))
            uv.append((100 + math.cos(a) * k / rings, math.sin(a) * k / rings))
    f += [(0, 1 + j, 1 + (j + 1) % m) for j in range(m)]
    for k in range(rings - 1):
        f += [(1 + k * m + j, 1 + (k + 1) * m + j, 1 + (k + 1) * m + (j + 1) % m, 1 + k * m + (j + 1) % m) for j in range(m)]
    add(v, f, 'vortex', smooth=True, uv=uv)
    for i in range(5):
        for s in (-1, 1):
            box(0, s * (.24 + .13 * i), -.05, 1.15 - .1 * i, .15, .32 - .06 * i, 'frame_n', bevel=.014, wob=.008)
    glow(0, -.7, cz, 24, VIOLET, .3)
    glow(0, .7, cz, 24, VIOLET, .3)
    for _ in range(12):  # stones that no longer fall
        a, q = rnd(0, 6.28), rnd(1.0, 1.4)
        rock(q * math.cos(a) * .9, rnd(-.35, .35), rnd(.07, .17), cz + .2 + q * abs(math.sin(a)) * .9, mat='obsidian')


def graveyard():
    for r, a, k in ((8.0, 329.6, 0), (8.0, 333.4, 1), (8.0, 337.4, 2), (8.55, 331.6, 1), (8.5, 335.6, 0), (8.55, 327.6, 2)):
        with spot(r, a, rnd(-12, 12), 1, -.05):
            with move(0, 0, 0, 0, 1, rnd(-9, 9), rnd(-7, 7)):
                if k == 0:
                    n = 8
                    pts = [(-.13, 0), (.13, 0)] + [(.13 * math.cos(math.pi * i / n), .34 + .13 * math.sin(math.pi * i / n)) for i in range(n + 1)]
                    m = len(pts)
                    v = [(x, y, z) for y in (-.04, .04) for x, z in pts]
                    add(v, [tuple(range(m)), tuple(range(2 * m - 1, m - 1, -1))] + [((i + 1) % m, i, m + i, m + (i + 1) % m) for i in range(m)], 'frame_n', bevel=.012)
                elif k == 1:
                    box(0, 0, 0, .3, .2, .12, 'frame_n', bevel=.015)
                    box(0, 0, .1, .09, .08, .5, 'frame_n', bevel=.012)
                    box(0, 0, .36, .3, .08, .09, 'frame_n', bevel=.012)
                else:
                    box(0, 0, 0, .26, .22, .14, 'frame_n', bevel=.015)
                    lathe([(.1, .14), (.05, .62), (0, .7)], 'frame_n', 4, smooth=False)
    with spot(8.7, 340.0, 0):
        dead_tree(0, 0, 1.25)
    with spot(8.25, 341.6, 0):
        crypt()
    with spot(8.8, 324.6):
        dead_tree(0, 0, .75)
    for _ in range(5):
        with spot(rnd(7.7, 8.2), rnd(327, 338), rnd(0, 360)):
            skull_small(rnd(.08, .11))
    with spot(7.8, 335.4):
        for i in range(3):
            candle(rnd(-.1, .1), rnd(-.06, .06), rnd(.06, .13))
        glow(0, 0, .25, 2, FIRE, .03)


def candle(x, y, h):
    lathe([(.022, 0), (.018, h)], 'bone', 8, x=x, y=y)
    flame(x, y, h, .07, .014)


def crypt():
    box(0, 0, -.05, .8, .7, .14, 'frame_n', bevel=.02)
    box(0, .06, .08, .58, .5, .52, 'frame_n', bevel=.015)
    for x in (-.3, .3):
        with move(x, -.24, .08):
            column(.54, .045, mat='frame_n', trim=False)
    v = [(-.42, -.34, .62), (.42, -.34, .62), (0, -.34, .92), (-.42, .38, .62), (.42, .38, .62), (0, .38, .92)]
    add(v, [(0, 1, 2), (5, 4, 3), (0, 2, 5, 3), (2, 1, 4, 5), (1, 0, 3, 4)], 'frame_n', bevel=.012)
    add([(-.12, -.195, .08), (.12, -.195, .08), (.12, -.195, .46), (-.12, -.195, .46)], [(0, 1, 2, 3)], 'ghost')
    for i in range(4):
        beam((-.09 + .06 * i, -.21, .08), (-.09 + .06 * i, -.21, .46), .014, 'iron')
    glow(0, -.4, .3, 2.5, (.3, 1, .55), .05)


def dragon_bones():
    """Skeleton lying along the arc: tail at 211, skull at 257."""
    def back(t):
        a = 212.5 + 39.5 * t
        r = 8.36 + .1 * math.sin(t * 9)
        z = 1.18 * math.sin(math.pi * min(1, max(0, (t - .05) / .95)) ** .85) ** .8 if .05 < t < 1 else 0
        return r, a, z + .06
    n = 46
    pts = [polar(r, a, FLOOR + z) for r, a, z in (back(i / n) for i in range(n + 1))]
    tube(pts, [.02 + .045 * math.sin(math.pi * i / n) for i in range(n + 1)], 'bone', n=6)
    for i in range(1, n):
        r, a, z = back(i / n)
        s = .35 + .75 * math.sin(math.pi * i / n)
        with at(r, a, 0, 1, FLOOR + z):
            ball(0, 0, 0, .085 * s, 'bone', n=8, squash=.9, jitter=.08, smooth=True)
            tube([(0, 0, .04 * s), (.05 * s, 0, .15 * s), (.12 * s, 0, .26 * s)], [.045 * s, .03 * s, .004], 'bone', n=5)
        t = i / n
        if .2 < t < .8 and i % 2 == 0:
            w = .62 * math.sin(math.pi * (t - .12) / .8) ** .7
            for sd in (-1, 1):
                if random.random() < .1:
                    continue
                cut = 1.0 if random.random() < .8 else rnd(.5, .75)
                with at(r, a, 0, 1, FLOOR):
                    ps = []
                    for k in range(10):
                        u = k / 9 * cut
                        ang = math.pi * (.5 - .62 * u)
                        ps.append((.1 * u, sd * w * math.cos(ang) * (1.1 if u > .5 else 1), z * (.5 + .5 * math.sin(ang)) if ang > -.1 else z * .45 * (1 + ang)))
                    ps = []
                    for k in range(10):
                        th = math.radians(4 + 158 * k / 9 * cut)
                        ps.append((.16 * k / 9 * cut, sd * w * 1.08 * math.sin(th) ** .8, max(-.07, z * .5 + (z * .5 + .02) * math.cos(th))))
                    tube(ps, [.05 * (1 - .55 * k / 9) for k in range(10)], 'bone', n=6, flat=.7)
    # the bones of a wing, still raised
    with spot(8.62, 232.0):
        tube([(0, -.1, .9), (.16, 0, 1.3), (.1, .06, 1.72)], [.06, .045, .04], 'bone', n=7)
        for x, z, l in ((-.75, 2.0, .3), (-1.2, 1.55, .34), (-1.25, 1.0, .3), (-.95, .5, .22)):
            ps = []
            for k in range(9):
                u = k / 8
                ps.append((.1 + (x - .1) * u, .06 + .1 * math.sin(math.pi * u), 1.72 + (z - 1.72) * u + l * math.sin(math.pi * u)))
            tube(ps, [.032 * (1 - .85 * k / 8) for k in range(9)], 'bone', n=6)
    DRAGON.append(spot_matrix(8.12, 256.6, -72))


DRAGON = []


def spot_matrix(r, a, rot=0):
    with spot(r, a, rot):
        return STACK[-1].copy()


def dragon_skull(matrix, s=1.0):
    """Sculpted from ellipsoids and fused; it lies looking at -y."""
    global GEO
    keep, GEO = GEO, {}
    STACK.append(Matrix.Identity(4))

    def egg(x, y, z, a, b, c):
        with move(x, y, z):
            STACK[-1] = STACK[-1] @ Matrix.Diagonal((a, b, c, 1))
            ball(0, 0, 0, 1, 'bone', n=16)
    for y, w, h, z in ((0, .25, .24, .4), (-.15, .3, .26, .42), (-.32, .27, .23, .38), (-.5, .2, .17, .31), (-.68, .165, .14, .27), (-.86, .15, .125, .245), (-1.02, .13, .11, .23)):
        egg(0, y, z, w, .17, h)
    for sd in (-1, 1):
        tube([(sd * .05, -1.0, .33), (sd * .1, -.62, .42), (sd * .23, -.35, .57), (sd * .27, -.08, .6)], [.03, .045, .075, .06], 'bone', n=8)
        tube([(sd * .15, -.75, .2), (sd * .29, -.35, .22), (sd * .34, .02, .28)], [.04, .06, .08], 'bone', n=8)
        tube([(sd * .3, .1, .14), (sd * .27, -.35, .03), (sd * .13, -.85, .0), (sd * .03, -1.0, .03)], [.075, .065, .05, .045], 'bone', n=8)
        tube([(sd * .3, .05, .32), (sd * .3, .1, .1)], [.07, .06], 'bone', n=8)
        tube([(sd * .2, 0, .58), (sd * .3, .22, .78), (sd * .42, .55, .9), (sd * .46, .9, .88), (sd * .4, 1.2, 1.02)], [.095, .085, .06, .035, .004], 'bone', n=10)
        tube([(sd * .3, .02, .42), (sd * .46, .2, .5), (sd * .6, .5, .52)], [.06, .04, .004], 'bone', n=8)
        tube([(sd * .33, .05, .28), (sd * .46, .22, .24), (sd * .54, .42, .2)], [.05, .03, .004], 'bone', n=8)
    verts, faces = [], []
    for (v, f, _u) in GEO.values():
        k = len(verts)
        verts += v
        faces += [tuple(i + k for i in q) for q in f]
    me = bpy.data.meshes.new('craneo')
    me.from_pydata([tuple(p) for p in verts], [], faces)
    o = bpy.data.objects.new('craneo', me)
    bpy.context.collection.objects.link(o)
    GEO = {}
    holes = []
    for sd in (-1, 1):
        for x, y, z, a, b, c in ((sd * .27, -.26, .43, .13, .12, .1), (sd * .085, -1.02, .32, .035, .07, .04), (sd * .26, .02, .42, .06, .08, .07)):
            with move(x, y, z):
                STACK[-1] = STACK[-1] @ Matrix.Diagonal((a, b, c, 1))
                ball(0, 0, 0, 1, 'dark', n=12)
    v, f, _u = next(iter(GEO.values()))
    hm = bpy.data.meshes.new('huecos')
    hm.from_pydata([tuple(p) for p in v], [], f)
    h = bpy.data.objects.new('huecos', hm)
    bpy.context.collection.objects.link(h)
    h.hide_render = True
    m = o.modifiers.new('r', 'REMESH')
    m.mode, m.voxel_size, m.use_smooth_shade = 'VOXEL', .014, True
    m = o.modifiers.new('b', 'BOOLEAN')
    m.object, m.operation = h, 'DIFFERENCE'
    m = o.modifiers.new('s', 'SMOOTH')
    m.iterations, m.factor = 5, .5
    t = bpy.data.textures.new('hueso', 'CLOUDS')
    t.noise_scale = .12
    m = o.modifiers.new('d', 'DISPLACE')
    m.texture, m.strength = t, .03
    me.materials.append(material('bone'))
    o.matrix_world = matrix @ Matrix.Scale(s, 4)
    GEO = {}
    STACK.pop()
    GEO = keep
    STACK.append(matrix @ Matrix.Scale(s, 4))
    for sd in (-1, 1):
        for i in range(9):
            y = -.5 - .06 * i
            l = (.1 if i % 3 else .17) * (1 - .02 * i)
            x = .165 - .012 * i
            with move(sd * x, y, .19, 0, 1, 180):
                lathe([(.02, -.02), (.016, l * .4), (0, l)], 'tooth', 6)
            with move(sd * (x + .0), y - .03, .05):
                lathe([(.017, -.02), (.013, l * .3), (0, l * .7)], 'tooth', 6)
        ball(sd * .2, -.25, .42, .03, 'ember', n=8)
    STACK.pop()


# --- names on the frame ---------------------------------------------------------------------------------------------
LETTERS = []


def sun(r, a):
    with at(r, a, 0, 1, .83):
        lathe([(.17, 0), (.17, .05), (.13, .08), (.0, .1)], 'gold', 24)
        for i in range(12):
            t = 2 * math.pi * i / 12
            l = .36 if i % 2 == 0 else .28
            c, s = math.cos(t), math.sin(t)
            e = (-s * .045, c * .045)
            v = [(.18 * c - e[0], .18 * s - e[1], .0), (.18 * c + e[0], .18 * s + e[1], .0), (l * c, l * s, .01), (.18 * c, .18 * s, .065)]
            add(v, [(0, 2, 3), (2, 1, 3), (1, 0, 3)], 'gold')
        lathe([(.19, .0), (.2, .02), (.19, .035)], 'rune_day', 24)


def moon(r, a):
    with at(r, a, 0, 1, .83):
        n = 16
        out, inn = [], []
        for i in range(n + 1):
            t = math.radians(-128 + 256 * i / n)
            out.append((-.3 * math.cos(t), .3 * math.sin(t)))
            inn.append((.085 - .262 * math.cos(t) * .92, .262 * math.sin(t) * .9))
        v = [(x, y, 0) for x, y in out + inn] + [((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, .08) for p, q in zip(out, inn)]
        m = n + 1
        f = []
        for i in range(n):
            f += [(i + 1, i, 2 * m + i, 2 * m + i + 1), (m + i, m + i + 1, 2 * m + i + 1, 2 * m + i)]
        add(v, f, 'silver')
        add(v, [tuple(reversed(q)) for q in f], 'silver')


def name(text, centre_, inward=False, size=.74, icons=()):
    """Letters round the frame. Their tops point outwards, or inwards on the arc nearest the reader."""
    font = bpy.data.fonts.load(f'{LIB}/CinzelDecorative-Black.ttf', check_existing=True)
    r = 9.53
    objs = []
    for ch in text:
        cu = bpy.data.curves.new('letra', 'FONT')
        cu.body, cu.font, cu.size, cu.extrude, cu.bevel_depth, cu.bevel_resolution = ch, font, size, .03, .012, 1
        cu.align_x = 'CENTER'
        o = bpy.data.objects.new('letra', cu)
        bpy.context.collection.objects.link(o)
        objs.append(o)
    bpy.context.view_layer.update()
    gap = .05
    widths = [o.dimensions.x for o in objs]
    total = sum(widths) + gap * (len(objs) - 1)
    way = 1 if inward else -1
    half = math.degrees(total / 2 / r)
    pad = 2.9
    a = centre_ - way * half
    for o, w in zip(objs, widths):
        mid = a + way * math.degrees(w / 2 / r)
        o.location = polar(r + (.245 if inward else -.245) * size / .74, mid, .885)
        o.rotation_euler = (0, 0, math.radians(mid + (90 if inward else -90)))
        a += way * math.degrees((w + gap) / r)
        LETTERS.append(o)
    ends = [centre_ - way * (half + pad), centre_ + way * (half + pad)]
    for icon, e in zip(icons, ends):
        if icon:
            icon(r, e)
    left, right = (pad + 2.6 if i else 1.4 for i in ((icons[0], icons[1]) if way > 0 else (icons[1], icons[0])))
    lo, hi = centre_ - half - left, centre_ + half + right
    PLAQUES.append((lo, hi))
    sector(r - .41, r + .41, lo, hi, .76, .835, 'plaque', step=1.5, bevel=.015)
    for r0, r1 in ((r - .43, r - .38), (r + .38, r + .43)):
        sector(r0, r1, lo, hi, .78, .86, 'gold', step=1.5, bevel=.008)
    for e in (lo, hi):
        sector(r - .43, r + .43, e - .16, e + .16, .78, .86, 'gold', bevel=.008)


# --- materials ------------------------------------------------------------------------------------------------------
def srgb(hexa):
    c = [int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c) + (1,)


class Nodes:
    """Short names for building a node tree."""
    def __init__(self, m):
        m.use_nodes = True
        self.t = m.node_tree
        self.out = next((n for n in self.t.nodes if n.type == 'BSDF_PRINCIPLED'), None)

    def new(self, kind, **kw):
        n = self.t.nodes.new('ShaderNode' + kind)
        for k, v in kw.items():
            setattr(n, k, v)
        return n

    def link(self, a, b):
        self.t.links.new(a, b)

    def put(self, socket, v):
        if hasattr(v, 'links') or hasattr(v, 'is_output'):
            self.link(v, socket)
        else:
            socket.default_value = v

    def math(self, op, a, b=0.0, clamp=False):
        n = self.new('Math', operation=op, use_clamp=clamp)
        self.put(n.inputs[0], a)
        self.put(n.inputs[1], b)
        return n.outputs[0]

    def ramp(self, v, a, b, c=0.0, d=1.0, smooth=True):
        n = self.new('MapRange', interpolation_type='SMOOTHSTEP' if smooth else 'LINEAR')
        for i, q in enumerate((v, a, b, c, d)):
            self.put(n.inputs[i], q)
        return n.outputs[0]

    def mix(self, f, a, b, mode='MIX'):
        n = self.new('Mix', data_type='RGBA', blend_type=mode)
        s = [i for i in n.inputs if i.type == 'RGBA']
        self.put(n.inputs[0], f)
        self.put(s[0], a)
        self.put(s[1], b)
        return next(o for o in n.outputs if o.type == 'RGBA')

    def noise(self, scale, detail=5, rough=.6, vec=None):
        n = self.new('TexNoise')
        n.inputs['Scale'].default_value, n.inputs['Detail'].default_value, n.inputs['Roughness'].default_value = scale, detail, rough
        self.link(vec or self.new('NewGeometry').outputs['Position'], n.inputs['Vector'])
        return n.outputs[0]


def night_mask(k):
    """1 on the night half of each arc, from the place in the world."""
    p = k.new('SeparateXYZ')
    k.link(k.new('NewGeometry').outputs['Position'], p.inputs[0])
    x, y = p.outputs[0], p.outputs[1]
    a = k.math('MULTIPLY', k.math('ARCTAN2', y, x), 57.29578)
    wob = k.math('MULTIPLY', k.math('SUBTRACT', k.noise(1.1, 3), .5), 9)
    a = k.math('ADD', a, wob)
    one = k.math('MULTIPLY', k.ramp(a, -92.5, -86), k.ramp(a, 37, 43, 1, 0))
    two = k.math('MULTIPLY', k.ramp(a, 89, 91), k.ramp(a, 136.5, 143, 1, 0))
    r = k.math('SQRT', k.math('ADD', k.math('MULTIPLY', x, x), k.math('MULTIPLY', y, y)))
    return k.math('MULTIPLY', k.math('ADD', one, two, True), k.ramp(r, 5.3, 5.45))


def nightfall(k, col):
    return k.mix(night_mask(k), col, k.mix(1.0, col, (.13, .25, .62, 1), 'MULTIPLY'))


def pbr(m, tex, scale=1.0, tint='#ffffff', sat=1.0, val=1.0, bump=.6, rough=0.0, metal=0.0, moss=0.0, wear=0.0, dirt=.75, vary=.18, soft=0.0, sheen=0.0):
    k = Nodes(m)
    uv = k.new('Mapping')
    k.link(k.new('TexCoord').outputs['UV'], uv.inputs[0])
    uv.inputs['Scale'].default_value = (scale,) * 3

    def image(kind):
        n = k.new('TexImage')
        n.image = bpy.data.images.load(f'{LIB}/t/{tex}_{kind}.jpg', check_existing=True)
        if kind != 'col':
            n.image.colorspace_settings.name = 'Non-Color'
        k.link(uv.outputs[0], n.inputs[0])
        return n.outputs[0]
    hsv = k.new('HueSaturation')
    hsv.inputs['Saturation'].default_value, hsv.inputs['Value'].default_value = sat, val
    k.link(image('col'), hsv.inputs['Color'])
    col = k.mix(1.0, hsv.outputs[0], srgb(tint), 'MULTIPLY')
    geo = k.new('NewGeometry')
    if vary:
        v = k.ramp(geo.outputs['Random Per Island'], 0, 1, 1 - vary, 1 + vary, False)
        c = k.new('CombineColor')
        for i in range(3):
            k.link(v, c.inputs[i])
        col = k.mix(1.0, col, c.outputs[0], 'MULTIPLY')
    big = k.noise(.9, 6)
    if dirt:  # stains, and grime where the light does not reach
        col = k.mix(k.math('MULTIPLY', k.ramp(big, .45, .75), .45 * dirt), col, (.09, .065, .045, 1))
        ao = k.new('AmbientOcclusion', samples=6)
        ao.inputs['Distance'].default_value = .16
        col = k.mix(k.math('MULTIPLY', k.ramp(ao.outputs['AO'], .85, .3), dirt), col, (.03, .022, .017, 1))
    bev = None
    if wear:
        bev = k.new('Bevel', samples=4)
        bev.inputs['Radius'].default_value = .022
        d = k.new('VectorMath', operation='DOT_PRODUCT')
        k.link(bev.outputs[0], d.inputs[0])
        k.link(geo.outputs['Normal'], d.inputs[1])
        edge = k.math('MULTIPLY', k.ramp(d.outputs['Value'], .985, .86), k.ramp(k.noise(7, 4), .35, .6))
        col = k.mix(k.math('MULTIPLY', edge, wear), col, k.mix(1.0, col, (2.3, 2.15, 1.9, 1), 'MULTIPLY'))
    if moss:
        s = k.new('SeparateXYZ')
        k.link(geo.outputs['Normal'], s.inputs[0])
        f = k.math('MULTIPLY', k.ramp(s.outputs[2], -.1, .8, .25, 1), k.ramp(k.noise(2.3, 8, .7), .62 - .16 * moss, .72 - .1 * moss))
        green = k.mix(k.noise(26, 3), (.035, .055, .01, 1), (.13, .17, .03, 1))
        col = k.mix(k.math('MULTIPLY', f, .9), col, green)
    col = nightfall(k, col)
    k.link(col, k.out.inputs['Base Color'])
    k.link(k.math('ADD', image('rou'), rough, True), k.out.inputs['Roughness'])
    k.out.inputs['Metallic'].default_value = metal
    if sheen:
        k.out.inputs['Sheen Weight'].default_value = sheen
    b = k.new('Bump')
    b.inputs['Strength'].default_value, b.inputs['Distance'].default_value = bump, .03
    k.link(image('dis'), b.inputs['Height'])
    if bev:
        k.link(bev.outputs[0], b.inputs['Normal'])
    k.link(b.outputs[0], k.out.inputs['Normal'])


def plain(m, col, rough=.5, metal=0.0, emit=0.0, grime=0.0, dark=True, trans=0.0, grain=0.0, sub=0.0):
    k = Nodes(m)
    c = srgb(col)
    if grime:
        ao = k.new('AmbientOcclusion', samples=6)
        ao.inputs['Distance'].default_value = .07
        c = k.mix(k.math('MULTIPLY', k.ramp(ao.outputs['AO'], .9, .35), grime), c, tuple(q * .1 for q in c[:3]) + (1,))
        c = k.mix(k.math('MULTIPLY', k.ramp(k.noise(6, 6), .5, .72), grime * .6), c, tuple(q * .3 for q in srgb(col)[:3]) + (1,))
        k.link(k.ramp(k.noise(9, 5), .3, .75, rough * .7, min(1, rough * 1.7)), k.out.inputs['Roughness'])
    else:
        k.out.inputs['Roughness'].default_value = rough
    if grain:
        v = k.ramp(k.new('NewGeometry').outputs['Random Per Island'], 0, 1, 1 - grain, 1 + grain, False)
        cc = k.new('CombineColor')
        for i in range(3):
            k.link(v, cc.inputs[i])
        c = k.mix(1.0, c, cc.outputs[0], 'MULTIPLY')
    if dark:
        c = nightfall(k, c)
    k.put(k.out.inputs['Base Color'], c)
    k.out.inputs['Metallic'].default_value = metal
    if trans:
        k.out.inputs['Transmission Weight'].default_value = trans
    if sub:
        k.out.inputs['Subsurface Weight'].default_value = sub
        k.out.inputs['Subsurface Scale'].default_value = .05
    if emit:
        k.out.inputs['Emission Color'].default_value = srgb(col)
        k.out.inputs['Emission Strength'].default_value = emit


def fire_mat(m, low='#ffd95a', mid='#ff8a00', high='#ff3a00', power=3.6):
    k = Nodes(m)
    uv = k.new('SeparateXYZ')
    k.link(k.new('TexCoord').outputs['UV'], uv.inputs[0])
    t = uv.outputs[1]
    c = k.mix(k.ramp(t, .05, .45), srgb(low), srgb(mid))
    c = k.mix(k.ramp(t, .4, .95), c, srgb(high))
    e = k.new('Emission')
    k.link(c, e.inputs[0])
    k.link(k.ramp(t, 0, 1, power, power * .35), e.inputs[1])
    w = k.new('LayerWeight')
    w.inputs[0].default_value = .35
    a = k.math('MULTIPLY', k.ramp(w.outputs['Facing'], .95, .25), k.ramp(t, 1.0, .55))
    mix = k.new('MixShader')
    k.link(a, mix.inputs[0])
    k.link(k.new('BsdfTransparent').outputs[0], mix.inputs[1])
    k.link(e.outputs[0], mix.inputs[2])
    k.link(mix.outputs[0], next(n for n in k.t.nodes if n.type == 'OUTPUT_MATERIAL').inputs[0])


def vortex_mat(m):
    k = Nodes(m)
    p = k.new('SeparateXYZ')
    k.link(k.new('TexCoord').outputs['UV'], p.inputs[0])
    x, y = p.outputs[0], p.outputs[1]
    r = k.math('SQRT', k.math('ADD', k.math('MULTIPLY', x, x), k.math('MULTIPLY', y, y)))
    a = k.math('ADD', k.math('ARCTAN2', y, x), k.math('MULTIPLY', k.math('LOGARITHM', k.math('ADD', r, .06), 2.718), 2.6))
    v = k.new('CombineXYZ')
    k.link(k.math('MULTIPLY', k.math('COSINE', a), 1.6), v.inputs[0])
    k.link(k.math('MULTIPLY', k.math('SINE', a), 1.6), v.inputs[1])
    k.link(k.math('MULTIPLY', r, 1.2), v.inputs[2])
    n = k.noise(1.9, 7, .62, v.outputs[0])
    c = k.mix(k.ramp(n, .38, .56), srgb('#12063a'), srgb('#6a1fff'))
    c = k.mix(k.ramp(n, .54, .7), c, srgb('#e3b8ff'))
    c = k.mix(k.ramp(r, .3, .0), c, srgb('#ffffff'))
    k.link(c, k.out.inputs['Emission Color'])
    k.out.inputs['Emission Strength'].default_value = 1.9
    k.out.inputs['Base Color'].default_value = (0, 0, 0, 1)


def moonwater_mat(m):
    k = Nodes(m)
    n = k.noise(3.2, 6, .6)
    c = k.mix(k.ramp(n, .35, .66), srgb('#04276b'), srgb('#1fb6ff'))
    k.link(c, k.out.inputs['Emission Color'])
    k.out.inputs['Emission Strength'].default_value = 1.1
    k.out.inputs['Base Color'].default_value = srgb('#0a3f77')
    k.out.inputs['Roughness'].default_value = .06
    b = k.new('Bump')
    b.inputs['Strength'].default_value, b.inputs['Distance'].default_value = .4, .03
    k.link(k.noise(9, 3), b.inputs['Height'])
    k.link(b.outputs[0], k.out.inputs['Normal'])


def ground_mat(m):
    k = Nodes(m)
    uv = k.new('TexCoord').outputs['UV']

    def image(tex, kind, s):
        mp = k.new('Mapping')
        mp.inputs['Scale'].default_value = (s,) * 3
        k.link(uv, mp.inputs[0])
        n = k.new('TexImage')
        n.image = bpy.data.images.load(f'{LIB}/t/{tex}_{kind}.jpg', check_existing=True)
        if kind != 'col':
            n.image.colorspace_settings.name = 'Non-Color'
        k.link(mp.outputs[0], n.inputs[0])
        return n.outputs[0]
    p = k.new('SeparateXYZ')
    g = k.new('NewGeometry')
    k.link(g.outputs['Position'], p.inputs[0])
    r = k.math('SQRT', k.math('ADD', k.math('MULTIPLY', p.outputs[0], p.outputs[0]), k.math('MULTIPLY', p.outputs[1], p.outputs[1])))
    dirt = k.ramp(k.math('ADD', k.math('MULTIPLY', k.ramp(r, 7.4, 8.1, 1, 0), .32), k.noise(1.6, 7, .65)), .5, .68)
    grass = k.mix(1.0, image('rocky_terrain_02', 'col', .55), (1.15, 1.3, .8, 1), 'MULTIPLY')
    soil = k.mix(1.0, image('forest_ground_04', 'col', .7), (.9, .8, .68, 1), 'MULTIPLY')
    c = k.mix(dirt, grass, soil)
    n = k.new('SeparateXYZ')
    k.link(g.outputs['Normal'], n.inputs[0])
    k.link(nightfall(k, c), k.out.inputs['Base Color'])
    k.out.inputs['Roughness'].default_value = .95
    b = k.new('Bump')
    b.inputs['Strength'].default_value, b.inputs['Distance'].default_value = .9, .04
    k.link(k.mix(dirt, image('rocky_terrain_02', 'dis', .55), image('forest_ground_04', 'dis', .7)), b.inputs['Height'])
    k.link(b.outputs[0], k.out.inputs['Normal'])


def sand_mat(m):
    k = Nodes(m)
    g = k.new('NewGeometry')
    mp = k.new('Mapping')
    mp.inputs['Scale'].default_value = (.32,) * 3
    k.link(g.outputs['Position'], mp.inputs[0])

    def image(tex, kind):
        n = k.new('TexImage')
        n.image = bpy.data.images.load(f'{LIB}/t/{tex}_{kind}.jpg', check_existing=True)
        if kind != 'col':
            n.image.colorspace_settings.name = 'Non-Color'
        k.link(mp.outputs[0], n.inputs[0])
        return n.outputs[0]
    p = k.new('SeparateXYZ')
    k.link(g.outputs['Position'], p.inputs[0])
    r = k.math('SQRT', k.math('ADD', k.math('MULTIPLY', p.outputs[0], p.outputs[0]), k.math('MULTIPLY', p.outputs[1], p.outputs[1])))
    c = k.mix(1.0, image('gravelly_sand', 'col'), (1.75, 1.5, 1.15, 1), 'MULTIPLY')
    c = k.mix(k.math('MULTIPLY', k.ramp(k.noise(.7, 7, .65), .48, .7), .55), c, (.17, .095, .045, 1))
    c = k.mix(k.math('MULTIPLY', k.ramp(r, 2.4, 4.6), .62), c, (.07, .04, .022, 1))
    blood = k.math('MULTIPLY', k.ramp(k.noise(1.25, 4, .7), .64, .7), k.ramp(r, 1.9, 2.6))
    c = k.mix(k.math('MULTIPLY', blood, .7), c, (.075, .008, .005, 1))
    k.link(c, k.out.inputs['Base Color'])
    k.out.inputs['Roughness'].default_value = .92
    b = k.new('Bump')
    b.inputs['Strength'].default_value, b.inputs['Distance'].default_value = .55, .03
    k.link(k.math('ADD', image('gravelly_sand', 'dis'), k.math('MULTIPLY', k.noise(2.2, 6), 1.6)), b.inputs['Height'])
    k.link(b.outputs[0], k.out.inputs['Normal'])


def library_material(m):
    """Night falls on the library's things too."""
    if not m or m.get('noche'):
        return
    m['noche'] = True
    k = Nodes(m)
    if not k.out:
        return
    s = k.out.inputs['Base Color']
    if s.is_linked:
        src = s.links[0].from_socket
        k.link(nightfall(k, src), s)


STONE = dict(wear=.55, moss=.35)
MATS = {
    'arena': lambda m: pbr(m, 'large_sandstone_blocks_01', .55, '#f3d9b2', 1.0, 1.35, .8, moss=.35, wear=.4),
    'marble': lambda m: pbr(m, 'worn_rock_natural_01', .5, '#ffe9cb', .8, 1.5, .5, moss=.2, wear=.6, vary=.12),
    'statue': lambda m: pbr(m, 'worn_rock_natural_01', 2.5, '#ffeed6', .55, 1.55, .35, moss=.45, wear=.5, vary=0, dirt=.95),
    'arena_rock': lambda m: pbr(m, 'worn_rock_natural_01', .8, '#f0d4aa', .8, 1.2, .6, wear=.4),
    'gatestone': lambda m: pbr(m, 'medieval_blocks_03', .7, '#ffe2bd', .8, 1.3, .8, moss=.25, wear=.4, vary=0),
    'wallstone': lambda m: pbr(m, 'castle_wall_slates', .8, '#f2ead9', .8, 1.05, 1.0, moss=.45, wear=.3, vary=.05),
    'frame': lambda m: pbr(m, 'rock_boulder_cracked', .42, '#cfc2ae', .42, .8, .7, moss=.55, wear=.7, vary=.2),
    'frame_n': lambda m: pbr(m, 'marble_rock_01', .6, '#c9ccd6', .5, .95, .7, moss=.4, wear=.8, vary=.2),
    'cliff': lambda m: pbr(m, 'dark_rock_02', .35, '#d6c8b6', .8, 1.6, 1.0, moss=.45, wear=.5),
    'slab': lambda m: pbr(m, 'marble_rock_01', .5, '#8d8379', .5, .55, .6, wear=.7, vary=.16),
    'road': lambda m: pbr(m, 'rock_pitted_mossy', .5, '#f2d9b4', .7, 1.15, .55, moss=.3, wear=.6, vary=.25),
    'darkstone': lambda m: pbr(m, 'dark_rock_02', .6, '#cfc5ba', .8, 1.2, .8, wear=.5),
    'obsidian': lambda m: pbr(m, 'dark_rock_02', .55, '#b9bfd6', .8, 1.7, .8, rough=-.25, wear=1.0, dirt=.5),
    'plaque': lambda m: pbr(m, 'dark_rock_02', .4, '#cdb9a6', .7, .75, .35, wear=.6, vary=0),
    'wood': lambda m: pbr(m, 'weathered_brown_planks', .9, '#a4835f', 1.1, .72, .6, wear=.5, vary=.2),
    'planks': lambda m: pbr(m, 'medieval_wood', .8, '#e8c9a0', 1.0, 1.0, .7, wear=.4, vary=.2),
    'bark': lambda m: pbr(m, 'bark_brown_02', .9, '#d9c2a4', .9, 1.1, 1.0, moss=.4, vary=.1),
    'deadwood': lambda m: pbr(m, 'bark_brown_02', 1.2, '#cfc8c0', .3, 1.0, .9, vary=.1),
    'slate': lambda m: pbr(m, 'roof_slates_03', 1.1, '#8fa9c6', 1.2, 1.0, .9, wear=.4, vary=.1, moss=.25),
    'slate_red': lambda m: pbr(m, 'roof_slates_03', 1.1, '#d8573f', 1.6, 1.15, .9, wear=.4, vary=.1),
    'slate_violet': lambda m: pbr(m, 'roof_slates_03', 1.1, '#8a6cb0', 1.4, 1.1, .9, wear=.4, vary=.1, moss=.3),
    'plaster': lambda m: pbr(m, 'worn_rock_natural_01', .5, '#fff0d2', .6, 1.7, .4, vary=0),
    'velvet': lambda m: pbr(m, 'velour_velvet', 1.2, '#d02a2a', 1.1, 1.0, .3, vary=.06, dirt=.4, sheen=.4),
    'linen': lambda m: pbr(m, 'rough_linen', 1.2, '#d8c39a', .0, 1.2, .5, vary=.05),
    'canvas_teal': lambda m: pbr(m, 'rough_linen', 1.2, '#4aa9a0', .0, 1.35, .5, vary=.05),
    'fur': lambda m: pbr(m, 'forest_ground_04', 1.4, '#c0a37d', .8, 1.2, 1.0),
    'gold': lambda m: plain(m, '#e2a53a', .32, 1.0, grime=.75),
    'silver': lambda m: plain(m, '#e8eefc', .22, 1.0, emit=.25, dark=False),
    'letters': lambda m: plain(m, '#f6c65a', .5, 1.0, emit=.14, dark=False),
    'iron': lambda m: plain(m, '#4a4744', .42, .9, grime=.6),
    'hot': lambda m: plain(m, '#ff7000', .5, emit=4),
    'lava': lambda m: plain(m, '#ff6a00', .5, emit=2.6),
    'coal': lambda m: plain(m, '#1d1614', .9, emit=0),
    'ember': lambda m: plain(m, '#ff6200', .5, emit=1.7, dark=False),
    'dark': lambda m: plain(m, '#0b0908', .9),
    'mine': lambda m: plain(m, '#2a1206', .9, emit=.6),
    'window': lambda m: plain(m, '#ff8a1c', .4, emit=2.6, dark=False),
    'ghost': lambda m: plain(m, '#4dff9a', .4, emit=1.6, dark=False),
    'spirit': lambda m: plain(m, '#7a3dff', .4, emit=3.5, dark=False),
    'amber': lambda m: plain(m, '#ff9d00', .12, emit=.5, dark=False, trans=.3),
    'moonstone': lambda m: plain(m, '#1597ff', .1, emit=.85, dark=False, trans=.3),
    'ruby': lambda m: plain(m, '#ff1f3a', .1, emit=.8, dark=False, trans=.4),
    'rune_day': lambda m: plain(m, '#ff9a10', .4, emit=2.0, dark=False),
    'rune_night': lambda m: plain(m, '#1c9dff', .4, emit=2.3, dark=False),
    'rune_violet': lambda m: plain(m, '#8a35ff', .4, emit=3.0, dark=False),
    'moonwater': moonwater_mat,
    'leaf_teal': lambda m: plain(m, '#1d6f86', .5, grain=.5, dark=False),
    'table': lambda m: pbr(m, 'weathered_brown_planks', .1, '#7a5236', .9, .26, .5, rough=.15, vary=0, dirt=0),
    'water': lambda m: plain(m, '#2d6f86', .04, 0.0),
    'bone': lambda m: pbr(m, 'worn_rock_natural_01', .9, '#fff0d0', .55, 1.75, .5, vary=.06, dirt=.85),
    'tooth': lambda m: plain(m, '#efe3c4', .35),
    'membrane': lambda m: plain(m, '#5a2f24', .8),
    'cutwood': lambda m: plain(m, '#b98d58', .8),
    'needles': lambda m: plain(m, '#3f6b36', .7, grain=.35),
    'leaf': lambda m: plain(m, '#6f8f2e', .6, grain=.45),
    'leaf_moon': lambda m: plain(m, '#3fb4d6', .5, emit=.1, grain=.5, dark=False),
    'grass': lambda m: plain(m, '#6c8a2c', .7, grain=.45),
    'shroom': lambda m: plain(m, '#12b4e6', .4, emit=.75, dark=False),
    'bottle': lambda m: plain(m, '#cfe6df', .08, trans=.8),
    'goldcloth': lambda m: plain(m, '#d9a43c', .42, .75, grime=.2),
    'potion_red': lambda m: plain(m, '#ff2233', .08, emit=1.0, dark=False),
    'potion_green': lambda m: plain(m, '#3dff6a', .08, emit=1.2, dark=False),
    'potion_violet': lambda m: plain(m, '#b14dff', .08, emit=1.4, dark=False),
    'potion_blue': lambda m: plain(m, '#2da8ff', .08, emit=1.2, dark=False),
    'fire': fire_mat,
    'vortex': vortex_mat,
    'ground': ground_mat,
    'sand': sand_mat,
}
for _n, _c in (('orange', '#d9611c'), ('black', '#2b2b33'), ('lime', '#9db324'), ('blue', '#1f6f9c'), ('grey', '#8f949c'), ('green', '#23693a')):
    MATS['cloth_' + _n] = (lambda c: lambda m: pbr(m, 'velour_velvet', 1.2, c, .0, 2.4, .3, vary=.06, dirt=.4, sheen=.4))(_c)


def material(key):
    m = bpy.data.materials.get('b_' + key)
    if not m:
        m = bpy.data.materials.new('b_' + key)
        MATS[key](m)
    return m


# --- blender --------------------------------------------------------------------------------------------------------
def finish():
    tris = 0
    for (mat, bevel, smooth), (v, f, u) in GEO.items():
        me = bpy.data.meshes.new('g')
        me.from_pydata([tuple(p) for p in v], [], f)
        me.uv_layers.new()
        me.uv_layers[0].data.foreach_set('uv', [q for p in u for q in p])
        me.materials.append(material(mat))
        if smooth:
            me.shade_smooth()
        o = bpy.data.objects.new('g_' + mat, me)
        bpy.context.collection.objects.link(o)
        if bevel:
            b = o.modifiers.new('b', 'BEVEL')
            b.width, b.segments, b.limit_method, b.angle_limit = bevel, 2, 'ANGLE', math.radians(40)
        tris += sum(len(q) - 2 for q in f)
    for o in LETTERS:
        o.data.materials.append(material('letters'))
    print('TRIANGLES of our own', tris, 'MATERIALS', len(bpy.data.materials), 'OBJECTS', len(bpy.data.objects))


def logo(w=5.0):
    img = bpy.data.images.load(f'{LIB}/logo.png', check_existing=True)
    h = w * img.size[1] / img.size[0]
    me = bpy.data.meshes.new('logo')
    me.from_pydata([(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[i].uv = c
    m = bpy.data.materials.new('logo')
    k = Nodes(m)
    t = k.new('TexImage')
    t.image = img
    k.link(k.mix(1.0, t.outputs[0], (1.25, 1.25, 1.25, 1), 'MULTIPLY'), k.out.inputs['Base Color'])
    k.link(t.outputs[1], k.out.inputs['Alpha'])
    k.out.inputs['Roughness'].default_value = .45
    me.materials.append(m)
    o = bpy.data.objects.new('logo', me)
    o.location = (0, 0, SAND + .012)
    bpy.context.collection.objects.link(o)


def lamp(kind, loc, energy, color, **kw):
    d = bpy.data.lights.new('l', kind)
    d.energy, d.color = energy, color
    for k, v in kw.items():
        setattr(d, k, v)
    o = bpy.data.objects.new('l', d)
    o.location = loc
    o.rotation_euler = (-Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.collection.objects.link(o)
    return o


def scene():
    sc = bpy.context.scene
    w = bpy.data.worlds.new('w')
    sc.world = w
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs[0].default_value, bg.inputs[1].default_value = (.32, .42, .66, 1), .32
    dark = w.node_tree.nodes.new('ShaderNodeBackground')  # what the camera sees behind the board
    dark.inputs[0].default_value = (.006, .008, .014, 1)
    path, mix = w.node_tree.nodes.new('ShaderNodeLightPath'), w.node_tree.nodes.new('ShaderNodeMixShader')
    for a, b in ((path.outputs['Is Camera Ray'], mix.inputs[0]), (bg.outputs[0], mix.inputs[1]), (dark.outputs[0], mix.inputs[2]),
                 (mix.outputs[0], next(n for n in w.node_tree.nodes if n.type == 'OUTPUT_WORLD').inputs[0])):
        w.node_tree.links.new(a, b)
    lamp('SUN', (-9, 6.5, 8.5), 4.2, (1, .8, .56), angle=math.radians(1.6))
    lamp('AREA', (10, -13, 12), 520, (.62, .74, 1), size=9)
    lamp('AREA', (2, 15, 9), 420, (.45, .6, 1), size=7)
    for r, a, night in ((8.0, 164, 0), (8.0, 64, 0), (8.0, 230, 0), (8.0, 116, 1), (8.0, 16, 1), (8.0, 310, 1)):
        x, y, _z = polar(r, a)
        o = lamp('SPOT', (x, y, 7), 700 if night else 1100, (.25, .5, 1) if night else (1, .84, .6), spot_size=math.radians(56), spot_blend=.9, shadow_soft_size=.6)
        o.rotation_euler = (0, 0, 0)
    for p, power, color, size in LIGHTS:
        lamp('POINT', p, power, color, shadow_soft_size=size)
    me = bpy.data.meshes.new('mesa')
    me.from_pydata([(-60, -60, -.02), (60, -60, -.02), (60, 60, -.02), (-60, 60, -.02)], [], [(0, 1, 2, 3)])
    me.uv_layers.new()
    me.uv_layers[0].data.foreach_set('uv', [c for q in me.polygons[0].vertices for c in me.vertices[q].co[:2]])
    me.materials.append(material('table'))
    bpy.context.collection.objects.link(bpy.data.objects.new('mesa', me))
    sc.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    for kind in ('OPTIX', 'CUDA'):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            for d in prefs.devices:
                d.use = d.type == kind
            sc.cycles.device = 'GPU'
            break
        except TypeError:
            continue
    sc.cycles.samples, sc.cycles.use_denoising = int(OPT.get('quality', 96)), True
    sc.cycles.sample_clamp_indirect = 6
    sc.cycles.transparent_max_bounces = 16
    sc.render.use_persistent_data = True
    for v in ('AgX', 'Filmic', 'Standard'):
        try:
            sc.view_settings.view_transform = v
            break
        except TypeError:
            continue
    for look in ('AgX - Medium High Contrast', 'Medium High Contrast'):
        try:
            sc.view_settings.look = look
            break
        except TypeError:
            continue
    sc.view_settings.exposure = float(OPT.get('exposure', .55))


CAMS = {  # position, target, lens (0 = straight down, whole board), size
    'top': ((0, 0, 40), (0, 0, 0), 0, (1500, 1500)),
    'seat': ((0, -20.5, 16.0), (0, -.7, .2), 40, (1800, 1200)),
    'epic': ((-6.0, -14.6, 7.9), (.1, .4, .3), 34, (1800, 1010)),
    'arena': ((0, -7.2, 5.6), (0, 2.6, .9), 30, (1600, 1000)),
    'trabajo': ((-3.4, -4.4, 6.6), (-7.3, 3.0, .7), 34, (1600, 950)),
    'descanso': ((-.6, 1.6, 5.6), (-3.9, 7.8, .8), 34, (1600, 950)),
    'tienda': ((.9, .6, 5.8), (4.4, 7.2, .7), 34, (1600, 950)),
    'ring': ((2.6, -2.6, 5.4), (8.0, 2.2, .6), 34, (1600, 950)),
    'evento_dia': ((-1.2, -2.0, 5.4), (-4.4, -7.4, .7), 32, (1600, 950)),
    'evento_noche': ((1.0, -2.0, 5.4), (4.8, -7.2, .7), 32, (1600, 950)),
}


def tokens():
    """The characters' tokens on some spaces: only for the pictures, never part of the board."""
    art = os.path.join(HERE, '..', 'assets')
    for who, r, a in (('druida', 6.7, 172), ('mago', 6.7, 158), ('cazadora', 6.7, 64), ('hombre-topo', 6.7, 238), ('escudera', 6.7, 252), ('nigromante', 6.7, 312)):
        m = bpy.data.materials.new(who)
        k = Nodes(m)
        t = k.new('TexImage')
        t.image = bpy.data.images.load(os.path.abspath(os.path.join(art, f'token_{who}.png')))
        k.link(t.outputs['Color'], k.out.inputs['Base Color'])
        k.out.inputs['Roughness'].default_value = .4
        me = bpy.data.meshes.new(who)
        n, q = 40, .56
        ring_ = [(q * math.cos(2 * math.pi * i / n), q * math.sin(2 * math.pi * i / n)) for i in range(n)]
        me.from_pydata([(x, y, z) for z in (0, .12) for x, y in ring_], [], [tuple(range(n, 2 * n)), tuple(range(n - 1, -1, -1))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)])
        uv = me.uv_layers.new()
        for loop in me.loops:
            c = me.vertices[loop.vertex_index].co
            uv.data[loop.index].uv = (.5 + c.x / q * .49, .5 + c.y / q * .49)
        me.materials.append(m)
        o = bpy.data.objects.new(who, me)
        o.location = polar(r, a, FLOOR + .045)
        bpy.context.collection.objects.link(o)


def bloom():
    sc = bpy.context.scene
    try:
        t = bpy.data.node_groups.new('brillo', 'CompositorNodeTree')
        t.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
        a, g, o = t.nodes.new('CompositorNodeRLayers'), t.nodes.new('CompositorNodeGlare'), t.nodes.new('NodeGroupOutput')
        for k, v in (('Type', 'Bloom'), ('Quality', 'High'), ('Threshold', 1.1), ('Strength', .32), ('Size', .45), ('Saturation', 1.0)):
            if k in g.inputs:
                g.inputs[k].default_value = v
        t.links.new(a.outputs['Image'], g.inputs['Image'])
        t.links.new(g.outputs['Image'], o.inputs[0])
        sc.compositing_node_group = t
    except Exception as e:
        print('no bloom:', e)


def shoot(view):
    sc = bpy.context.scene
    loc, target, lens, size = CAMS[view]
    cam = bpy.data.cameras.new(view)
    o = bpy.data.objects.new(view, cam)
    o.location = loc
    bpy.context.collection.objects.link(o)
    if lens:
        cam.lens = lens
        o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    else:
        cam.type, cam.ortho_scale = 'ORTHO', 21.2
    sc.camera = o
    k = float(OPT.get('size', 1))
    sc.render.resolution_x, sc.render.resolution_y = round(size[0] * k), round(size[1] * k)
    sc.render.filepath = os.path.join(OUT, f'tablero_{view}.png')
    bpy.ops.render.render(write_still=True)


bpy.ops.wm.read_factory_settings(use_empty=True)
if 'cycles' not in bpy.context.preferences.addons:
    bpy.ops.preferences.addon_enable(module='cycles')
name('Trabajo', 160.0, size=.66, icons=(sun, None))
name('Descanso', 115.2, size=.66, icons=(None, moon))
name('Tienda', 65.0, icons=(None, sun))
name('Ring', 13.0, icons=(moon, None))
name('Evento', 270, inward=True, icons=(sun, moon))
coliseo()
for a0_, a1_ in ARCS.values():
    arc(a0_, a1_)
trabajo()
descanso()
tienda()
ring()
evento()
for q_ in DRAGON:
    dragon_skull(q_, 1.05)
finish()
logo()
scene()
os.makedirs(OUT, exist_ok=True)
if VIEWS and 'notokens' not in OPT:
    tokens()
bloom()
for view_ in VIEWS:
    shoot(view_)
if 'save' in OPT:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.path.join(OUT, 'tablero.blend')))
