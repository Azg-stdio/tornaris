"""Plays whole games of the v4 table without a window and checks what the table does (run from the repo root).

    python tableworld/tools/playtest_v4.py <players> <seed> [log file] [table=tableworld/tornaris_v4.json]

A simple bot plays until someone is Champion: random spaces (one turn in three with the character tokens), the powers of
the monster, equipment while its side is losing, events, shop, Ring and Torneo Final. As it goes it checks, against the
rules and not against the Lua: one monster each day and none at night, that nothing public names the monster before the
fight, the totals of every hunt, who gets paid and who loses their action, and that no card or die is left behind.
Anything wrong is printed as PROBLEM.
"""
import io
import json
import os
import random
import re
import shutil
import sys

from tw_server import TW

args = [a for a in sys.argv[1:] if '=' not in a]
opt = dict(a.split('=', 1) for a in sys.argv[1:] if '=' in a)
players, seed = int(args[0]), int(args[1])
source = os.path.abspath(opt.get('table', 'tableworld/tornaris_v4.json'))
out = io.open(args[2] if len(args) > 2 else os.devnull, 'w', encoding='utf-8')
rnd = random.Random(seed * 100 + players)
game = os.path.join(os.path.dirname(source), f'_playtest_v4_{players}_{seed}.json')
shutil.copyfile(source, game)
doc = json.load(io.open(game, encoding='utf-8'))
ZONE = {z['id'][8:]: z['transform']['position'] for z in doc['zones'] if z['id'].startswith('casilla_')}
ARC = {'trabajo': 'descanso', 'tienda': 'ring', 'evento_dia': 'evento_noche'}
ARC.update({v: k for k, v in ARC.items()})
POS = {t: i + 1 for i, t in enumerate(['trabajo', 'tienda', 'evento_dia', 'descanso', 'ring', 'evento_noche'])}
MON = {  # name: strength per rival, monster's dice per rival, gold, equipment, maximum mana (docs/REGLAS_v4.md, section 5)
    'Grumo': (2, 2, 5, 0, 0), 'Diablillo': (1, 2, 0, 1, 0), 'Mímico': (1, 2, 10, 0, 0), 'Sirena': (1, 2, 0, 1, 0), 'Esqueleto Guerrero': (1, 2, 0, 1, 0),
    'Troll': (7, 2, 5, 1, 0), 'Sombra Acechante': (0, 2, 3, 1, 0), 'Bruja': (0, 2, 0, 1, 0), 'Hongo Alien': (2, 2, None, 1, 0), 'Horda Zombie': (3, 2, 8, 2, 0),
    'Basilisco de Fuego': (1, 2, 8, 2, 0), 'Cocatriz': (4, 2, 10, 2, 0), 'Musgo Viviente': (1, 2, 10, 2, 0), 'Dullahan': (4, 2, 12, 2, 0), 'Rey Nigromante': (0, 2, 12, 2, 0),
    'Polilla Gigante': (7, 2, 14, 2, 0), 'Gigante de Hielo': (7, 2, 15, 3, 0), 'Balrog "Señor Abisal"': (2, 4, 0, 0, 1), 'Dragón Terrestre': (0, 1, 10, 0, 1), 'Rey de los Cielos': (9, 2, 0, 0, 0)}
tw = TW()
problems, msgs, stats = [], [], {}


def bump(k, n=1):
    stats[k] = stats.get(k, 0) + n


def log(*a):
    out.write(' '.join(str(x) for x in a) + '\n')


def problem(text):
    if text not in problems:
        problems.append(text)
        log('   PROBLEM', text)


def take(res, what):
    for m in res.get('messages') or []:
        msgs.append(m)
        log('   |', m)
        if re.search(r'attempt to|nil value|stack traceback|\[string|rule_failed|error|\{\$|nil\b', m, re.I):
            problem(f'{what}: {m}')
    if not res.get('ok', False):
        log('   REFUSED', what, json.dumps(res, ensure_ascii=False)[:400])
        if re.search(r'attempt to|nil value|\[string|chunk_', json.dumps(res)):
            problem(f'{what}: {json.dumps(res, ensure_ascii=False)[:400]}')
        bump('refused')
    return res.get('ok', False)


def act(seat, action, params=None):
    what = f'{seat} {action} {json.dumps(params or {}, ensure_ascii=False)}'
    log('>', what)
    res = tw.call('perform_action', seat=seat, action=action, paramsJson=json.dumps(params or {}))
    ok = take(res, what)
    bump(action, ok)
    return ok


def lua(code):
    r = tw.call('run_lua', code=code)
    if not r.get('ok'):
        problem(f'run_lua: {json.dumps(r, ensure_ascii=False)[:300]}')
        return None
    return json.loads(r['returned'])


COUNT = '''local n, prest, dados = 0, 0, 0
for _, o in ipairs(getAllObjects()) do
  if o.hasTag('equipo') then n = n + 1 end
  if o.hasTag('prestada') then prest = prest + 1 end
  if o.hasTag('dado_caza') then dados = dados + 1 end
end
for _, d in ipairs({'equipo','equipo_descarte'}) do local x = getObjectFromGUID(d) if x then n = n + #x.getObjects() end end
local roles = {}
for _, s in ipairs(SEATS) do roles[s] = Game.getRole(s) end
local f = getObjectFromGUID('figura_monstruo').getPosition()
return { n = n, prest = prest, dados = dados, roles = roles, fz = f.z, carta = Game.getVariable('carta'), fase = Game.getVariable('fase'), vars = Game.getVariable('st') }'''


def state():
    return tw.call('get_table_state', detail='play')


r = tw.call('load_game', path=game)
if not r.get('ok') or r.get('problems'):
    print('LOAD', json.dumps(r, ensure_ascii=False)[:3000])
    if not r.get('ok'):
        sys.exit(1)
r = tw.call('start_game', players=players, seed=seed)
if not take(r, 'start'):
    print('START', json.dumps(r, ensure_ascii=False)[:3000])
    sys.exit(1)
PJ, SEAT = {}, {}
for m in r['messages']:
    g = re.match(r'(\w+) \(.*\) se sienta en el asiento (\d)', m)
    if g:
        PJ[f'seat_{g.group(2)}'] = g.group(1)
        SEAT[g.group(1)] = f'seat_{g.group(2)}'
log('PJ', PJ)

seen, picks, tried, fase, carta, monster, mon, mark = None, {}, set(), None, None, None, None, 0
been, hunts, steps, checked = {}, [], 0, set()
SKIP = {'usar_equipo', 'resolver_caza', 'resolver_duelo', 'siguiente_turno', 'duelo'}
while steps < 4000 and len(problems) < 12:
    steps += 1
    s = state()
    play = s['play']
    if play.get('over'):
        break
    phase, cur, legal, turn = play['phase'], play['currentSeat'], play.get('legalActions', {}), play['turn']
    res = {x['id']: x['resources'] for x in s['seats']}
    seats = [x for x in res if res[x].get('en_juego') == 1]
    can = lambda seat, a: next((x for x in legal.get(seat, []) if x['action'] == a), None)
    options = lambda seat, a: (can(seat, a) or {}).get('choices') or [{}]
    did = False

    if (turn, phase == 'torneo') != seen:
        seen, picks, tried, mark = (turn, phase == 'torneo'), {}, set(), len(msgs)
        head = [m for m in msgs if m.startswith(f'Turno {turn} ')]
        if head:
            fase, carta = 'dia' if '· Día' in head[-1] else 'noche', head[-1].split(': ', 1)[-1].rstrip('.')
        mon = next((re.match(r'Monstruo \d+ de 10: (.+?) · ', m).group(1) for m in reversed(msgs) if re.match(r'Monstruo \d+ de 10: ', m)), None)
        monster = None
        log(f'=== turn {turn} {phase} {fase} {carta} monstruo {mon} token {cur} oro', {k: int(res[k]['oro']) for k in seats})

    # Once per turn and phase: who is the monster, and that nothing is lost or left behind.
    if (turn, phase) not in checked and phase in ('elegir', 'cambios', 'resolver', 'torneo'):
        checked.add((turn, phase))
        c = lua(COUNT)
        if c:
            ms = [x for x in seats if c['roles'].get(x) == 'monstruo']
            want = 1 if fase == 'dia' and carta != 'Día en Calma' and phase != 'torneo' and not (carta == 'Día Sangriento' and phase == 'elegir') else 0
            if len(ms) != want:
                problem(f'turn {turn} {phase} {carta}: {len(ms)} monsters, expected {want}')
            if ms and monster is None:
                monster = ms[0]
                been[monster] = been.get(monster, 0) + 1
            fighting = any(res[x].get('lucha') == 1 for x in seats)
            if c['n'] != 89:
                problem(f'turn {turn} {phase}: {c["n"]} equipment cards on the table, expected 89')
            if not fighting and (c['prest'] or c['dados'] or c['fz'] > -2):
                problem(f'turn {turn} {phase}: left behind after a fight: {c["prest"]} borrowed, {c["dados"]} dice, figure z {c["fz"]}')
            if ms and phase in ('elegir', 'cambios'):
                public = json.dumps(c['vars'], ensure_ascii=False)
                if '"caza"' in public and 'null' not in public:
                    problem(f'turn {turn} {phase}: the public state already holds a hunt')
                forced = any('todos lo saben' in m for m in msgs[mark:])
                for m in msgs[mark:]:
                    if not m.startswith('[only') and PJ[monster] in m and 'monstruo' in m.lower() and not forced and 'acusa' not in m and 'Hechicero' not in m and 'próximo día' not in m:
                        problem(f'turn {turn}: a public line names the monster: {m}')

    if phase == 'elegir':
        for i, seat in enumerate(seats):
            if can(seat, 'mirar_rol') and (seat, 'mirar') not in tried:
                tried.add((seat, 'mirar'))
                did = act(seat, 'mirar_rol', rnd.choice(options(seat, 'mirar_rol')))
                break
            a = next((x for x in ('elegir_visible', 'elegir') if can(seat, x)), None)
            if seat in picks or not a:
                continue
            tile = rnd.choice(options(seat, a))['casilla']
            if rnd.random() < .45 and picks:
                tile = next((t for t in picks.values() if {'casilla': t} in options(seat, a)), tile)
            if turn % 3 == 0 and a == 'elegir':
                x, _, z = ZONE[ARC[tile] if rnd.random() < .5 else tile]
                ok = take(tw.call('table_action', action='move', target=f'ficha_{ {"Baltazar": "baltazar"}.get(PJ[seat], PJ[seat].lower()) }', x=x, z=z, seat=seat), f'{seat} token {tile}')
                bump('token', ok)
            else:
                ok = act(seat, a, {'casilla': tile})
            if ok:
                picks[seat] = tile
                did = True
                break
        if not did and can(cur, 'revelar_casillas') and ('rev', turn) not in tried:
            tried.add(('rev', turn))
            did = act(cur, 'revelar_casillas')

    elif phase in ('cambios', 'resolver', 'torneo'):
        fighters = [x for x in seats if res[x].get('lucha') == 1]
        # Everything the table offers, in any order: powers, objects, events, prizes, shopping.
        if phase != 'torneo':
            for seat in rnd.sample(seats, len(seats)):
                for x in legal.get(seat, []):
                    a = x['action']
                    n = sum(1 for t in tried if t[:2] == (seat, a))
                    if a in SKIP or a == 'empezar_caza' or n >= {'robar_evento': 3, 'elegir_premio': 3, 'hipnotizar': 40}.get(a, 1) or (a in ('familiar', 'comprar_cuervo') and rnd.random() < .5):
                        continue
                    tried.add((seat, a, n))
                    before = len(msgs)
                    did = act(seat, a, rnd.choice(x.get('choices') or [{}]))
                    if did and a in ('mimico', 'sirena', 'hipnotizar') and seat != monster:
                        problem(f'turn {turn}: {seat} used {a} without being the monster')
                    break
                if did:
                    break
        if not did and phase == 'cambios':
            where = {x: res[x]['pos'] for x in seats}
            before = len(msgs)
            did = act(cur, 'empezar_caza')
            new = msgs[before:]
            if monster:
                riv = [x for x in seats if x != monster and (mon == 'Rey de los Cielos' or where[x] == where[monster])]
                found = any('es el monstruo!' in m for m in new)
                if found != bool(riv):
                    problem(f'turn {turn}: hunt {"started" if found else "did not start"} with rivals {riv}')
                if not riv and any(PJ[monster] in m and 'monstruo' in m for m in new):
                    problem(f'turn {turn}: the lonely monster was named')
                bump('hunt' if riv else 'alone')
        elif not did and fighters:
            total = {x: int(res[x]['total']) for x in fighters}
            hunt = any(can(x, 'resolver_caza') for x in seats)
            if hunt:
                side = {x: x == monster for x in fighters}
                n = len(fighters) - 1
                if ('dice', turn) not in tried and not any(t[1:2] == ('usar_equipo',) for t in tried):
                    tried.add(('dice', turn))
                    line = next(m for m in reversed(msgs) if m.startswith(f'{mon} ({PJ[monster]}): '))
                    rolled = [int(v) for v in re.search(r': ([\d +]+) =', line).group(1).split('+')]
                    f, per = MON[mon][0] + (3 if carta == 'Monstruo Legendario' else 0), MON[mon][1]
                    extra = len(rolled) - per * n
                    if mon != 'Horda Zombie' and extra not in (-1, 0, 1):
                        problem(f'turn {turn}: {mon} threw {len(rolled)} dice against {n}')
                    if f and f'+{f * n} de Fuerza: {sum(rolled) + f * n}' not in line:
                        problem(f'turn {turn}: strength wrong in: {line} (expected +{f * n})')
                losing = [x for x in fighters if side[x] == (total[monster] < sum(total[x] for x in fighters if x != monster))]
            else:
                a, b = fighters
                losing = [a] if total[a] < total[b] else [b] if total[b] < total[a] else [a, b]
            for seat in losing:
                c = [x for x in options(seat, 'usar_equipo') if x and (seat, 'usar_equipo', json.dumps(x)) not in tried]
                if can(seat, 'usar_equipo') and c and rnd.random() < .85:
                    x = rnd.choice(c)
                    tried.add((seat, 'usar_equipo', json.dumps(x)))
                    did = act(seat, 'usar_equipo', x) or True
                    break
            if not did:
                a = 'resolver_caza' if hunt else 'resolver_duelo'
                gold = {x: (int(res[x]['oro']), int(res[x]['mana_max'])) for x in seats}
                before = len(msgs)
                did = act(next(x for x in seats if can(x, a)), a)
                after = {x['id']: x['resources'] for x in state()['seats']}
                over = not any(after[x].get('lucha') == 1 for x in seats)
                if hunt and over:
                    won = any('¡Gana el monstruo' in m for m in msgs[before:])
                    hyp = [SEAT[g.group(1)] for m in msgs[mark:] for g in [re.match(r'La Polilla hipnotiza a (\w+):', m)] if g]
                    team = [monster] + hyp
                    winners = team if won else [x for x in fighters if x != monster]
                    losers = [x for x in fighters if x != monster] if won else team
                    mult = 2 if carta in ('Monstruo Legendario', 'Día de Caza') else 1
                    _, _, oro, eq, mana = MON[mon]
                    for x in seats:
                        dg, dm = int(after[x]['oro']) - gold[x][0], int(after[x]['mana_max']) - gold[x][1]
                        want = (oro or 0) * mult + (5 if PJ[x] == 'Nyra' and x not in hyp else 0) if x in winners else 0
                        if oro is None and x in winners:
                            dg -= next(int(re.search(r'saca (\d+)', m).group(1)) for m in msgs[before:] if m.startswith(f'Hongo Alien: {PJ[x]} saca'))
                            if PJ[x] == 'Remi':
                                want = dg
                        if PJ[x] == 'Remi' and any('Remi saca un 6' in m for m in msgs[before:]):
                            want = dg
                        if dg != want or dm != (mana * mult if x in winners else 0):
                            problem(f'turn {turn}: {mon} paid {PJ[x]} {dg} gold {dm} mana, expected {want} and {mana * mult if x in winners else 0}')
                        if (after[x]['accion'] == 0) != (x in losers):
                            problem(f'turn {turn}: action of {PJ[x]} is {after[x]["accion"]} (losers {losers})')
                    hunts.append((mon, len(fighters) - 1, won))
                    bump('monster_won' if won else 'rivals_won')
                tried = {t for t in tried if t[1:2] != ('usar_equipo',)}
        elif not did and phase == 'resolver':
            if fase == 'noche':
                line = next((m for m in msgs[mark:] if m.startswith('Ring: ') and ' contra ' in m), '')
                for a, b in [tuple(SEAT[n] for n in p) for p in re.findall(r'(\w+) contra (\w+)', line.split('.')[0])]:
                    if (a, b) not in tried:
                        tried.add((a, b))
                        did = act(a, 'duelo', {'rival': b, 'motivo': 'ring'})
                        break
            if not did and can(cur, 'siguiente_turno') and ('next', turn) not in tried:
                tried.add(('next', turn))
                did = act(cur, 'siguiente_turno')
        elif not did and phase == 'torneo':
            alive = [x for x in seats if res[x].get('vivo') == 1]
            for seat in seats:
                if can(seat, 'convertir_oro') and (seat, 'conv') not in tried:
                    tried.add((seat, 'conv'))
                    did = act(seat, 'convertir_oro', rnd.choice(options(seat, 'convertir_oro'))) or True
                    break
            pairs = [(a, b) for a in alive for b in alive if a != b and can(a, 'duelo') and (a, b) not in tried]
            if not did and pairs:
                tried.add(pairs[0])
                did = act(pairs[0][0], 'duelo', {'rival': pairs[0][1], 'motivo': 'torneo'})

    if not did:
        if any(t[-1:] == (steps - 1,) for t in tried):
            problem(f'STUCK at turn {turn} phase {phase} {fase} {carta}: legal {json.dumps(legal, ensure_ascii=False)[:900]}')
            break
        tried.add(('retry', steps))

final = state()
agent = tw.call('get_log', source='agent', kinds='error,warning', max=50)
bad = [x for x in (agent.get('lines') or agent.get('log') or []) if isinstance(x, dict)]
if bad:
    problem('engine errors: ' + json.dumps(bad, ensure_ascii=False)[:600])
print(f'players {players} seed {seed}: over={final["play"].get("over")} winner={final["play"].get("winner")} steps={steps} turns={final["play"].get("turn")}')
print('  ', stats)
print('   monster', {PJ[k]: v for k, v in been.items()}, 'hunts', ' '.join(f'{m}/{n}{"M" if w else "R"}' for m, n, w in hunts))
print('   cartas', '|'.join(sorted({m.split(': ', 1)[-1] for m in msgs if re.match(r'Turno \d+ ', m)})))
for p in problems:
    print('  PROBLEM:', p)
out.close()
tw.close()
os.remove(game)
