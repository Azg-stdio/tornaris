# Runs inside Blender, called by board3d_game.py: builds the board of board3d.py, makes it light enough for the game and
# bakes its materials and lights into textures. It leaves, per piece, <piece>.npz (triangles, normals, texture places and
# parts) and <piece>_luz.npy / <piece>_brillo.npy (what the light shows, and what glows by itself), still in linear light.
#
#   blender -b --factory-startup -P board3d_bake.py -- <library> <work folder> [tex=4096] [samples=96] [only=izquierdo]
import math
import os
import random
import runpy
import sys
import time

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
ARGS = sys.argv[sys.argv.index('--') + 1:]
WORK = ARGS[1]
OPT = dict(a.split('=') for a in ARGS[2:] if '=' in a)
TEX, SAMPLES = int(OPT.get('tex', 4096)), int(OPT.get('samples', 96))
T0 = time.time()


def say(*a):
    print(f'[{time.time() - T0:6.1f}s]', *a, flush=True)


B = runpy.run_path(os.path.join(HERE, 'board3d.py'))
FLOOR, SAND = B['FLOOR'], B['SAND']
say('board built')
FOLIAGE = {'grass', 'needles', 'leaf', 'leaf_moon', 'leaf_teal'}
# How fine each material's texture is, next to the rest.
FINE = {**{k: .3 for k in FOLIAGE}, 'dark': .25, 'cliff': .6, 'letters': 1.5, 'plaque': 1.2, 'sand': 1.15, 'gold': 1.1}
PIECES = ('coliseo', 'izquierdo', 'derecho', 'inferior')
ARC_OF = dict(zip(PIECES[1:], ('left', 'right', 'bottom')))


# --- everything into arrays, lighter --------------------------------------------------------------------------------
def lighter():
    """Bevels with one step and only where they show; library models down to what their size on the board needs."""
    need = {}
    for o in bpy.data.objects:
        if o.type == 'MESH' and o.name.startswith('pieza'):
            need[o.data] = max(need.get(o.data, 0), max(o.dimensions))
        for m in o.modifiers:
            if m.type == 'BEVEL':
                m.segments = 1
                if m.width < .016:
                    m.show_render = m.show_viewport = False
    for me, d in need.items():
        now = sum(len(p.vertices) - 2 for p in me.polygons)
        want = max(40, min(7500, 2600 * d ** 1.35))
        for o in bpy.data.objects:
            if o.type == 'MESH' and o.data == me and now > want:
                m = o.modifiers.new('menos', 'DECIMATE')
                m.ratio = want / now
                break
        else:
            continue
        dep = bpy.context.evaluated_depsgraph_get()
        new = bpy.data.meshes.new_from_object(o.evaluated_get(dep), preserve_all_data_layers=True, depsgraph=dep)
        o.modifiers.clear()
        for q in [q for q in bpy.data.objects if q.type == 'MESH' and q.data == me]:
            own = [s.material if s.link == 'OBJECT' else None for s in q.material_slots]
            q.data = new
            for s, k in zip(q.material_slots, own):
                if k:
                    s.link, s.material = 'OBJECT', k


def gather():
    mats, parts, base = [], [], 0
    dep = bpy.context.evaluated_depsgraph_get()
    for o in list(bpy.data.objects):
        if o.type not in ('MESH', 'FONT') or o.hide_render or o.name in ('mesa', 'logo'):
            continue
        if o.type == 'FONT':
            o.data.resolution_u, o.data.bevel_resolution = 4, 0
            dep.update()
        e = o.evaluated_get(dep)
        me = e.to_mesh()
        me.calc_loop_triangles()
        n = len(me.loop_triangles)
        if not n:
            continue
        v = np.empty(len(me.vertices) * 3, 'f')
        me.vertices.foreach_get('co', v)
        tl, tv, tm = np.empty(n * 3, 'i'), np.empty(n * 3, 'i'), np.empty(n, 'i')
        me.loop_triangles.foreach_get('loops', tl)
        me.loop_triangles.foreach_get('vertices', tv)
        me.loop_triangles.foreach_get('material_index', tm)
        cn = np.empty(len(me.loops) * 3, 'f')
        me.corner_normals.foreach_get('vector', cn)
        uv = np.zeros(len(me.loops) * 2, 'f')
        if me.uv_layers:
            me.uv_layers.active.data.foreach_get('uv', uv)
        w = np.array(o.matrix_world, 'f')
        pos = v.reshape(-1, 3) @ w[:3, :3].T + w[:3, 3]
        nor = cn.reshape(-1, 3) @ np.linalg.inv(w[:3, :3])
        nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-9)
        if np.linalg.det(w[:3, :3]) < 0:
            tl, tv = tl.reshape(-1, 3)[:, ::-1].ravel(), tv.reshape(-1, 3)[:, ::-1].ravel()
        names = [s.material.name if s.material else '' for s in o.material_slots] or ['']
        ids = []
        for k in names:
            if k not in mats:
                mats.append(k)
            ids.append(mats.index(k))
        parts.append((pos[tv].reshape(-1, 3, 3), nor[tl].reshape(-1, 3, 3), uv.reshape(-1, 2)[tl].reshape(-1, 3, 2),
                      np.array(ids, 'i')[np.minimum(tm, len(ids) - 1)], tv.reshape(-1, 3) + base))
        base += len(me.vertices)
        e.to_mesh_clear()
    return mats, [np.concatenate(q) for q in zip(*parts)]


def components(n, a, b):
    """The connected groups of n things joined by the pairs a-b: one label each."""
    p = np.arange(n)
    while True:
        x, y = p[a], p[b]
        if (x == y).all():
            return p
        lo, hi = np.minimum(x, y), np.maximum(x, y)
        np.minimum.at(p, hi, lo)
        while True:
            q = p[p]
            if (q == p).all():
                break
            p = q


def seen(P, N, skip):
    """Which triangles somebody around the table can see."""
    flat = P.reshape(-1, 3)
    solid = np.nonzero(~skip)[0]
    tree = BVHTree.FromPolygons(flat.tolist(), (solid[:, None] * 3 + np.arange(3)).tolist(), all_triangles=True)
    dirs = [(0, 0, 1)] + [(math.cos(a + e) * math.cos(e), math.sin(a + e) * math.cos(e), math.sin(e))
                          for e in (math.radians(48), math.radians(18)) for a in [math.pi * k / 4 for k in range(8)]]
    dirs = [Vector(d) for d in dirs]
    D = np.array(dirs)
    face = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    size = np.linalg.norm(face, axis=1)
    face /= np.maximum(size, 1e-12)[:, None]
    long_ = np.linalg.norm(P - np.roll(P, 1, axis=1), axis=2).max(1)
    mid = P.mean(1)
    side = face @ D.T
    ok = np.zeros(len(P), bool)
    cast = tree.ray_cast
    for i in range(len(P)):
        if size[i] < 1e-12:
            continue
        pts = [mid[i]]
        if long_[i] > .1:
            pts += [mid[i] * .25 + P[i, k] * .75 for k in range(3)]
        if long_[i] > .5:
            pts += [mid[i] * .1 + (P[i, k] + P[i, k - 1]) * .45 for k in range(3)]
        n = face[i] * .004
        done = False
        for p in pts:
            up, down = Vector(p + n), Vector(p - n)
            for d, s in zip(dirs, side[i]):
                if cast(up if s > 0 else down, d, 25)[0] is None:
                    done = True
                    break
            if done:
                break
        ok[i] = done
    return ok


# --- places in the texture ------------------------------------------------------------------------------------------
def charts(P, ids, fine, cell=2.2):
    """Cuts the surface into flat patches by where it looks, and lays them in one square, all at the same detail."""
    n = len(P)
    f = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    ax = np.abs(f).argmax(1)
    code = ax * 2 + (f[np.arange(n), ax] > 0)
    uax, vax = np.array([1, 0, 0])[ax], np.array([2, 2, 1])[ax]
    t = np.arange(n)
    U, V = P[t[:, None], np.arange(3), uax[:, None]], P[t[:, None], np.arange(3), vax[:, None]]
    cu, cv = np.floor(U.mean(1) / cell).astype(int), np.floor(V.mean(1) / cell).astype(int)
    code = code + 8 * (cu + 64) + 8 * 128 * (cv + 64)
    e = np.sort(np.stack([ids, np.roll(ids, -1, axis=1)], 2).reshape(-1, 2), axis=1)
    key = e[:, 0].astype(np.int64) * (ids.max() + 1) + e[:, 1]
    owner = np.repeat(t, 3)
    order = np.argsort(key, kind='stable')
    k, o = key[order], owner[order]
    same = (k[1:] == k[:-1]) & (code[o[1:]] == code[o[:-1]])
    lab = components(n, o[1:][same], o[:-1][same])
    _, lab = np.unique(lab, return_inverse=True)
    m = lab.max() + 1
    lo, hi = np.full((m, 2), 1e9), np.full((m, 2), -1e9)
    for q, c in ((U, 0), (V, 1)):
        np.minimum.at(lo[:, c], lab, q.min(1))
        np.maximum.at(hi[:, c], lab, q.max(1))
    det = np.zeros(m)
    np.maximum.at(det, lab, fine)
    size = (hi - lo) * det[:, None]
    turn = size[:, 1] > size[:, 0]
    size[turn] = size[turn][:, ::-1]
    pad = 2

    def lay(d):
        w = np.maximum(np.ceil(size * d), 2).astype(int) + 2 * pad
        order = np.lexsort((-w[:, 0], -w[:, 1]))
        at, x, y, row = np.empty((m, 2), int), 0, 0, 0
        for i in order:
            a, b = w[i]
            if x + a > TEX:
                x, y, row = 0, y + row, 0
            if row == 0:
                row = b
            if y + b > TEX or a > TEX:
                return None
            at[i] = x, y
            x += a
        return at, w
    if not lay(1.0):
        raise SystemExit(f'{m} patches do not fit in {TEX} pixels: use a bigger tex=')
    a, b = 1.0, 2000.0
    for _ in range(16):
        d = (a + b) / 2
        a, b = (d, b) if lay(d) else (a, d)
    at, w = lay(a)
    inner = w - 2 * pad
    span = np.maximum(hi - lo, 1e-9)
    x, y = (U - lo[lab, 0][:, None]) / span[lab, 0][:, None], (V - lo[lab, 1][:, None]) / span[lab, 1][:, None]
    r = turn[lab][:, None]
    x, y = np.where(r, y, x), np.where(r, x, y)
    # half a pixel inside, so every triangle's edge still falls on its own colour
    X = at[lab, 0][:, None] + pad + .25 + x * (inner[lab, 0][:, None] - .5)
    Y = at[lab, 1][:, None] + pad + .25 + y * (inner[lab, 1][:, None] - .5)
    say(f'  {n} triangles in {m} patches, {a:.0f} pixels per unit')
    return np.stack([X, Y], 2) / TEX


# --- pieces and parts -------------------------------------------------------------------------------------------------
def split(P, M, mats):
    """Piece and part of each triangle. A part is what the game wraps in one solid: flat floors apart from what stands."""
    c = P.mean(1)
    r, a = np.hypot(c[:, 0], c[:, 1]), np.degrees(np.arctan2(c[:, 1], c[:, 0])) % 360
    sand = np.isin(M, [i for i, k in enumerate(mats) if k == 'b_sand'])
    rock = (np.abs(P[:, :, 2] - .13).max(1) < .0001) & (r > 5)
    piece, part = np.zeros(len(P), int), np.zeros(len(P), int)
    col = (r < 5.45) | sand | rock
    part[col] = np.where((((r < 3.95) & (c[:, 2] < SAND + .1)) | sand)[col], 0, 1 + np.minimum(a[col] // 24, 14).astype(int))
    part[rock] = 40
    for i, k in enumerate(PIECES[1:], 1):
        a0, a1 = B['ARCS'][ARC_OF[k]]
        b = (a - (a0 - 6)) % 360 + a0 - 6
        here = ~col & (b > a0 - 3) & (b < a1 + 3)
        piece[here] = i
        n0, n1 = round((a1 - a0) / 31), round((a1 - a0) / 20)
        t = np.clip((b - a0) / (a1 - a0), 0, .9999)
        road = (r < 7.62) & (P[:, :, 2].max(1) < FLOOR + .16)
        g = np.where(road, (t * n0).astype(int), 10 + (t * n1).astype(int))
        g = np.where(b < a0 + 2.75, 30, np.where(b > a1 - 2.75, 31, g))
        part[here] = g[here]
    return piece, part


def build(name, P, N, UV, A, M, ids, mats):
    u, idx = np.unique(ids, return_inverse=True)
    idx = idx.reshape(-1, 3)
    co = np.empty((len(u), 3), 'f')
    co[idx.ravel()] = P.reshape(-1, 3)
    me = bpy.data.meshes.new(name)
    me.from_pydata(co.tolist(), [], idx.tolist())
    used, slot = np.unique(M, return_inverse=True)
    for k in used:
        me.materials.append(bpy.data.materials[mats[k]])
    me.polygons.foreach_set('material_index', slot.astype('i'))
    me.polygons.foreach_set('use_smooth', np.ones(len(P), bool))
    for k, q in (('dibujo', UV), ('atlas', A)):
        me.uv_layers.new(name=k).data.foreach_set('uv', q.reshape(-1).astype('f'))
    me.uv_layers['dibujo'].active_render = True
    me.uv_layers.active = me.uv_layers['atlas']
    if len(me.polygons) == len(P):
        me.normals_split_custom_set(N.reshape(-1, 3).tolist())
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return o


# --- baking -------------------------------------------------------------------------------------------------------------
def logo_on_sand():
    m = bpy.data.materials['b_sand']
    k = B['Nodes'](m)
    img = bpy.data.images.load(f'{ARGS[0]}/logo.png', check_existing=True)
    w = 5.0
    h = w * img.size[1] / img.size[0]
    mp = k.new('Mapping')
    k.link(k.new('NewGeometry').outputs['Position'], mp.inputs[0])
    mp.inputs['Location'].default_value, mp.inputs['Scale'].default_value = (.5, .5, 0), (1 / w, 1 / h, 1)
    t = k.new('TexImage', extension='CLIP')
    t.image = img
    k.link(mp.outputs[0], t.inputs[0])
    s = k.out.inputs['Base Color']
    k.link(k.mix(t.outputs[1], s.links[0].from_socket, k.mix(1.0, t.outputs[0], (1.25, 1.25, 1.25, 1), 'MULTIPLY')), s)


def every_bsdf():
    for m in bpy.data.materials:
        if m.node_tree:
            for n in m.node_tree.nodes:
                if n.type == 'BSDF_PRINCIPLED':
                    yield m, n


def bake(o, kind, **kw):
    img = bpy.data.images.new('horno', TEX, TEX, alpha=False, float_buffer=True)
    img.colorspace_settings.name = 'Non-Color'
    for m in o.data.materials:
        t = m.node_tree.nodes.get('horno') or m.node_tree.nodes.new('ShaderNodeTexImage')
        t.name, t.image = 'horno', img
        m.node_tree.nodes.active = t
    bpy.ops.object.select_all(action='DESELECT')
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.bake(type=kind, uv_layer='atlas', margin=6, margin_type='EXTEND', use_clear=True, **kw)
    a = np.empty(TEX * TEX * 4, 'f')
    img.pixels.foreach_get(a)
    bpy.data.images.remove(img)
    return a.reshape(TEX, TEX, 4)[:, :, :3].astype(np.float16)


def base():
    """The rock all of it stands on: it fills the cracks between the arcs and the Coliseo."""
    n, rs = 180, (5.0, 6.0, 7.0, 8.0, 9.0, 9.93)
    v = [B['polar'](r, 360 * i / n, .13) for r in rs for i in range(n)]
    f = [(k * n + i, (k + 1) * n + i, (k + 1) * n + (i + 1) % n, k * n + (i + 1) % n) for k in range(len(rs) - 1) for i in range(n)]
    me = bpy.data.meshes.new('base')
    me.from_pydata(v, [], f)
    me.uv_layers.new().data.foreach_set('uv', [c for q in f for i in q for c in v[i][:2]])
    me.materials.append(B['material']('darkstone'))
    bpy.context.collection.objects.link(bpy.data.objects.new('base', me))


base()
lighter()
say('library models made lighter')
MATS_, (P, N, UV, M, ID) = gather()
say(len(P), 'triangles in all')
fire = np.isin(M, [i for i, k in enumerate(MATS_) if k == 'b_fire'])
grass = np.isin(M, [i for i, k in enumerate(MATS_) if k == 'b_grass'])
lab = components(int(ID.max()) + 1, np.concatenate([ID[grass][:, 0]] * 2), np.concatenate([ID[grass][:, 1], ID[grass][:, 2]]))[ID[:, 0]]
keep = ~grass | (np.random.default_rng(3).random(int(ID.max()) + 1)[lab] < .45)
P, N, UV, M, ID, fire = P[keep], N[keep], UV[keep], M[keep], ID[keep], fire[keep]
known = f'{WORK}/visto.npy'  # reuse=1 keeps what the last run found (same board, same library)
if 'reuse' in OPT and os.path.exists(known) and len(np.load(known)) == len(P):
    ok = np.load(known)
else:
    ok = seen(P, N, fire) | fire
    os.makedirs(WORK, exist_ok=True)
    np.save(known, ok)
P, N, UV, M, ID, fire = P[ok], N[ok], UV[ok], M[ok], ID[ok], fire[ok]
say(len(P), 'triangles somebody can see')
piece, part = split(P, M, MATS_)
os.makedirs(WORK, exist_ok=True)
for o_ in [o for o in bpy.data.objects if o.type in ('MESH', 'FONT') and o.name != 'mesa']:
    bpy.data.objects.remove(o_)
logo_on_sand()
fine = np.array([FINE.get(k.replace('b_', ''), 1.0) for k in MATS_])
built = {}
for i_, name_ in enumerate(PIECES):
    q = (piece == i_) & ~fire
    say(name_, int(q.sum()), 'triangles,', len(np.unique(part[q])), 'parts')
    A = charts(P[q], ID[q], fine[M[q]])
    built[name_] = build(name_, P[q], N[q], UV[q], A, M[q], ID[q], MATS_)
    f = (piece == i_) & fire
    np.savez_compressed(f'{WORK}/{name_}.npz', p=P[q], n=N[q], a=A, part=part[q], fp=P[f], ft=UV[f][:, :, 1], fpart=part[f])
f = fire
if f.any():
    build('llamas', P[f], N[f], UV[f], UV[f], M[f], ID[f], MATS_)
if 'geo' in OPT:
    sys.exit()

sc = bpy.context.scene
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = False
for m_, n_ in every_bsdf():  # the light of the bake must fall on plain colour; metal, without its shine, is a deeper one
    s_ = n_.inputs['Base Color']
    if n_.inputs['Metallic'].default_value > .5 and not n_.inputs['Metallic'].is_linked:
        k_ = B['Nodes'](m_)
        old_ = s_.links[0].from_socket if s_.is_linked else tuple(s_.default_value)
        k_.put(s_, k_.mix(1.0, old_, (.62, .5, .4, 1), 'MULTIPLY'))
    for k_ in ('Metallic', 'Transmission Weight', 'Subsurface Weight', 'Sheen Weight', 'Coat Weight'):
        if k_ in n_.inputs:
            for l_ in list(n_.inputs[k_].links):
                m_.node_tree.links.remove(l_)
            n_.inputs[k_].default_value = 0
lamps = [o for o in bpy.data.objects if o.type == 'LIGHT']
background = next(n for n in sc.world.node_tree.nodes if n.type == 'BACKGROUND' and n.inputs[1].default_value < .9 and n.inputs[1].default_value > .1)
for name_ in PIECES:
    if OPT.get('only', name_) != name_:
        continue
    o_ = built[name_]
    for l_ in lamps:
        l_.hide_render = l_.data.type == 'POINT'
        if l_.data.type == 'SUN':
            l_.data.angle = math.radians(9)
    background.inputs[1].default_value = .75
    np.save(f'{WORK}/{name_}_luz.npy', bake(o_, 'DIFFUSE', pass_filter={'COLOR', 'DIRECT', 'INDIRECT'}))
    say(name_, 'light')
    for l_ in lamps:
        l_.hide_render = l_.data.type != 'POINT'
    background.inputs[1].default_value = 0
    g = bake(o_, 'DIFFUSE', pass_filter={'COLOR', 'DIRECT', 'INDIRECT'})
    np.save(f'{WORK}/{name_}_fuego.npy', g)
    sc.cycles.samples = 8
    np.save(f'{WORK}/{name_}_brillo.npy', bake(o_, 'EMIT'))
    sc.cycles.samples = SAMPLES
    say(name_, 'glow')
