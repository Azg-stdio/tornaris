"""Plays a whole game of a Tornaris table headless and reports what happened (run from repo root).

    python tableworld/tools/playtest.py tableworld/tornaris_3arcos.json <players> <seed> [log file]

It starts its own Table World server (no game window), loads a COPY of the table so the real file keeps no game in
progress, and plays with a simple bot until someone is Champion: announce and secret picks with the buttons, and
every third turn with the character tokens dropped on the board (half of them on the other half of the arc); shop,
dungeon, Ring duels in the pairs the table announces, and the Torneo Final. It checks as it goes that closed spaces
cannot be picked, that each combat is against the monster of the day, and what every Ring duel pays. Written for the
variant «3 arcos»; anything it could not do or that looked wrong is printed as PROBLEM.
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys

# The Table World MCP server (a dotnet program that speaks MCP over stdin and stdout).
DLL = os.environ.get('TABLE_WORLD_MCP', r'F:\Users\Migue\Desktop\Proyectos Personales\table-world\mcp-server\bin\Release\net9.0\TableWorld.Mcp.dll')


class TW:
    def __init__(self):
        self.p = subprocess.Popen(['dotnet', DLL], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, encoding='utf-8', bufsize=1)
        self.n = 0
        self.rpc('initialize', {'protocolVersion': '2024-11-05', 'capabilities': {},
                                'clientInfo': {'name': 'tornaris-playtest', 'version': '1'}})
        self.send({'jsonrpc': '2.0', 'method': 'notifications/initialized'})

    def send(self, msg):
        self.p.stdin.write(json.dumps(msg) + '\n')
        self.p.stdin.flush()

    def rpc(self, method, params=None):
        self.n += 1
        me = self.n
        self.send({'jsonrpc': '2.0', 'id': me, 'method': method, 'params': params or {}})
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError('server closed')
            line = line.strip()
            if not line.startswith('{'):
                continue
            msg = json.loads(line)
            if msg.get('id') == me:
                if 'error' in msg:
                    raise RuntimeError(json.dumps(msg['error']))
                return msg['result']

    def call(self, tool, **args):
        res = self.rpc('tools/call', {'name': tool, 'arguments': args})
        text = ''.join(c.get('text', '') for c in res.get('content', []))
        try:
            return json.loads(text)
        except ValueError:
            return {'raw': text}

    def close(self):
        try:
            self.p.stdin.close()
            self.p.terminate()
        except Exception:
            pass


source, players, seed = os.path.abspath(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
logfile = sys.argv[4] if len(sys.argv) > 4 else os.devnull
# The engine keeps the game in progress inside the file it loaded: play on a copy beside it (same assets folder).
game = os.path.join(os.path.dirname(source), '_playtest.json')
shutil.copyfile(source, game)
doc = json.load(io.open(game, encoding='utf-8'))
ZONE = {z['id'][8:]: (z['transform']['position'][0], z['transform']['position'][2]) for z in doc['zones'] if z['id'].startswith('casilla_')}
ARC = {'mazmorra': 'descanso', 'descanso': 'mazmorra', 'tienda': 'ring', 'ring': 'tienda', 'evento_dia': 'evento_noche', 'evento_noche': 'evento_dia'}
out = io.open(logfile, 'w', encoding='utf-8')
tw = TW()
problems, notes, stats = [], [], {'combat': 0, 'duel': 0, 'buy': 0, 'equip': 0, 'token_pick': 0, 'button_pick': 0, 'refused': 0, 'days': 0, 'nights': 0}
all_msgs = []


def log(*a):
    out.write(' '.join(str(x) for x in a) + '\n')


def take(res, what):
    """Record a tool result; returns True when it worked."""
    msgs = res.get('messages') or []
    for m in msgs:
        all_msgs.append(m)
        log('   |', m)
        if re.search(r'attempt to|nil value|stack traceback|\[string|rule_failed|error', m, re.I):
            problems.append(f'{what}: {m}')
    ok = res.get('ok', False)
    if not ok:
        log('   REFUSED', what, json.dumps(res, ensure_ascii=False)[:400])
    return ok


def act(seat, action, params=None):
    what = f'{seat} {action} {json.dumps(params or {}, ensure_ascii=False)}'
    log('>', what)
    res = tw.call('perform_action', seat=seat, action=action, paramsJson=json.dumps(params or {}))
    ok = take(res, what)
    return ok, res


def state():
    return tw.call('get_table_state', detail='play')


r = tw.call('load_game', path=game)
assert r.get('ok') and not r.get('problems'), r
r = tw.call('start_game', players=players, seed=seed)
take(r, 'start')
assert r.get('ok'), r
PJ = {}
for m in r['messages']:
    g = re.match(r'(\w+) \(.*\) se sienta en el asiento (\d)', m)
    if g:
        PJ[f'seat_{g.group(2)}'] = g.group(1).lower()
log('PJ', PJ)

turn_seen, picks, tried, fase, carta = None, {}, set(), None, None
monsters, bought = [], set()
steps = 0
while steps < 3000:
    steps += 1
    s = state()
    play = s['play']
    if play.get('over'):
        break
    phase, cur, legal, turn = play['phase'], play['currentSeat'], play.get('legalActions', {}), play['turn']
    seats = [x['id'] for x in s['seats'] if x['resources'].get('en_juego') == 1]
    res = {x['id']: x['resources'] for x in s['seats']}
    has = lambda seat, a: any(x['action'] == a for x in legal.get(seat, []))
    choices = lambda seat, a: next((x.get('choices', []) for x in legal.get(seat, []) if x['action'] == a), [])
    if (turn, phase == 'torneo') != turn_seen:
        turn_seen = (turn, phase == 'torneo')
        picks, tried, bought = {}, set(), set()
        head = [m for m in all_msgs if m.startswith(f'Turno {turn} ')]
        if head:
            fase = 'dia' if '· Día' in head[-1] else 'noche'
            carta = head[-1].split(': ', 1)[-1]
            stats['days' if fase == 'dia' else 'nights'] += 1
        log(f'=== turn {turn} phase {phase} fase {fase} carta {carta} current {cur} oro', {k: int(res[k]['oro']) for k in seats})
    did = False

    if phase == 'elegir':
        token_turn = turn % 3 == 0
        for i, seat in enumerate(seats):
            if seat in picks:
                continue
            a = next((x for x in ('anunciar', 'elegir_visible', 'elegir') if has(seat, x)), None)
            if not a:
                continue
            opts = [c['casilla'] for c in choices(seat, a)]
            if not opts:
                continue
            first = opts[0]
            if first in ('mazmorra',) and (turn + i) % 3 != 1:
                tile = 'mazmorra'
            elif 'ring' in opts and (turn + i) % 4 != 0:
                tile = 'ring'
            else:
                tile = opts[(turn + i) % len(opts)]
            if token_turn and a != 'elegir_visible':
                # Drop the character token on the board; every other time on the other half of the arc.
                drop = ARC[tile] if (turn + i) % 2 == 0 else tile
                x, z = ZONE[drop]
                log('>', seat, 'TOKEN on', drop, 'meaning', tile)
                r = tw.call('table_action', action='move', target=f'ficha_{PJ[seat]}', x=x, z=z, seat=seat)
                ok = take(r, f'{seat} token {drop}')
                stats['token_pick'] += ok
            else:
                ok, r = act(seat, a, {'casilla': tile})
                stats['button_pick'] += ok
            if ok:
                if (tile == 'mazmorra' and carta.startswith('Mazmorra Cerrada')) or (tile == 'ring' and carta.startswith('Noche Tranquila')):
                    problems.append(f'turn {turn}: {tile} could be picked on {carta}')
                picks[seat] = tile
                did = True
                break  # the legal actions change after every pick
            tried.add((seat, a))
        if not did and has(cur, 'revelar_casillas') and ('rev', turn) not in tried:
            tried.add(('rev', turn))
            did, _ = act(cur, 'revelar_casillas')

    elif phase == 'resolver':
        fighters = [x for x in seats if picks.get(x) == 'mazmorra']
        ring = [x for x in seats if picks.get(x) == 'ring']
        duel_on = any(has(x, 'resolver_duelo') for x in seats)
        combat_on = any(has(x, 'resolver_mazmorra') for x in seats)
        if duel_on or combat_on:
            for seat in seats:
                if res[seat].get('lucha') == 1 and has(seat, 'usar_equipo') and (seat, 'eq', len(tried)) not in tried and (seat, 'eqdone') not in tried:
                    tried.add((seat, 'eqdone'))
                    c = choices(seat, 'usar_equipo')
                    if c:
                        ok, _ = act(seat, 'usar_equipo', c[0])
                        stats['equip'] += ok
                        did = True
                        break
        if not did and duel_on:
            seat = next(x for x in seats if has(x, 'resolver_duelo'))
            before = {x: res[x]['oro'] for x in seats}
            mark = len(all_msgs)
            did, _ = act(seat, 'resolver_duelo')
            stats['duel'] += did
            for x in seats:
                tried.discard((x, 'eqdone'))
            after = {x['id']: x['resources']['oro'] for x in state()['seats']}
            new = all_msgs[mark:]
            win = next((re.match(r'(\w+) gana el duelo', m).group(1) for m in new if ' gana el duelo' in m), None)
            fought = [x for x in seats if res[x].get('lucha') == 1]
            if win and len(fought) == 2 and any(m.startswith('Ring: ') for m in new):
                mult = 2 if carta.startswith('Bolsa Doble') else 1
                for x in fought:
                    want = 3 * mult + (7 * mult if PJ[x].capitalize() == win else 0) + (5 if PJ[x] == 'nyra' and win == 'Nyra' else 0)
                    if after[x] - before[x] != want:
                        problems.append(f'turn {turn}: ring payout for {PJ[x]} was {after[x] - before[x]}, expected {want} ({carta})')
                stats['ring_checked'] = stats.get('ring_checked', 0) + 1
        if not did and fase == 'dia':
            for seat in fighters:
                if has(seat, 'combatir') and (seat, 'combatir') not in tried:
                    tried.add((seat, 'combatir'))
                    mark = len(all_msgs)
                    did, _ = act(seat, 'combatir')
                    today = [m for m in all_msgs if re.match(r'Monstruo \d+ de 10', m)]
                    for m in all_msgs[mark:]:
                        g = re.search(r'Combate en la arena contra (.+?)!', m)
                        if g and today and g.group(1) not in today[-1]:
                            problems.append(f'turn {turn}: fought {g.group(1)} but the monster of the day is {today[-1]}')
                    if carta.startswith('Mazmorra Cerrada') and did:
                        problems.append(f'turn {turn}: a combat started on Mazmorra Cerrada')
                    break
        if not did and combat_on:
            seat = next(x for x in seats if has(x, 'resolver_mazmorra'))
            did, r = act(seat, 'resolver_mazmorra', {'resultado': 'auto'})
            if not did and 'a mano' in json.dumps(r, ensure_ascii=False):
                # Some monsters are settled by the players: they tell the table who won.
                did, _ = act(seat, 'resolver_mazmorra', {'resultado': 'victoria' if turn % 2 else 'derrota'})
                stats['by_hand'] = stats.get('by_hand', 0) + did
            stats['combat'] += did
        if not did and fase == 'noche' and len(ring) >= 2:
            start = max(i for i, m in enumerate(all_msgs) if m.startswith(f'Turno {turn} '))
            line = next((m for m in all_msgs[start:] if m.startswith('Ring: ') and ' contra ' in m), '')
            seat_of = {v.capitalize(): k for k, v in PJ.items()}
            pairs = [tuple(seat_of[n] for n in p) for p in re.findall(r'(\w+) contra (\w+)', line)]
            if not pairs:
                notes.append(f'turn {turn}: {len(ring)} in the Ring but no pairs announced ({carta})')
            for a, b in pairs:
                if (a, b) not in tried:
                    tried.add((a, b))
                    did, _ = act(a, 'duelo', {'rival': b, 'motivo': 'ring'})
                    if not did:
                        notes.append(f'turn {turn}: ring duel {a} vs {b} refused ({carta})')
                    break
        if not did:
            for seat in seats:
                if has(seat, 'comprar') and seat not in bought:
                    bought.add(seat)
                    if picks.get(seat) != 'tienda':
                        continue  # the table lets anyone buy (Cuervo Mensajero); the bot only buys from the shop
                    c = choices(seat, 'comprar')
                    if c:
                        ok, _ = act(seat, 'comprar', c[0])
                        stats['buy'] += ok
                        did = True
                        break
        if not did and ('next', turn) not in tried:
            tried.add(('next', turn))
            did, _ = act(cur, 'siguiente_turno')

    elif phase == 'torneo':
        alive = [x for x in seats if res[x].get('vivo') == 1]
        if any(has(x, 'resolver_duelo') for x in seats):
            for seat in seats:
                if res[seat].get('lucha') == 1 and has(seat, 'usar_equipo') and (seat, 'eqdone') not in tried:
                    tried.add((seat, 'eqdone'))
                    c = choices(seat, 'usar_equipo')
                    if c:
                        ok, _ = act(seat, 'usar_equipo', c[0])
                        stats['equip'] += ok
                        did = True
                        break
            if not did:
                seat = next(x for x in seats if has(x, 'resolver_duelo'))
                did, _ = act(seat, 'resolver_duelo')
                stats['duel'] += did
                tried = {t for t in tried if t[-1] != 'eqdone' and t[0] != 'pair'}
        if not did:
            for seat in seats:
                if has(seat, 'convertir_oro') and (seat, 'conv') not in tried:
                    tried.add((seat, 'conv'))
                    c = choices(seat, 'convertir_oro')
                    if c:
                        did, _ = act(seat, 'convertir_oro', c[0])
                        break
        if not did:
            for a in alive:
                for b in alive:
                    if a != b and ('pair', a, b) not in tried and has(a, 'duelo'):
                        tried.add(('pair', a, b))
                        did, _ = act(a, 'duelo', {'rival': b, 'motivo': 'torneo'})
                        if did:
                            break
                if did:
                    break

    if not did:
        problems.append(f'STUCK at turn {turn} phase {phase} fase {fase} carta {carta}: legal {json.dumps(legal, ensure_ascii=False)[:600]}')
        log('STUCK', json.dumps(s, ensure_ascii=False)[:3000])
        break

final = state()
over = final['play'].get('over')
mon = [m for m in all_msgs if re.match(r'Monstruo \d+ de 10', m)]
refused = tw.call('get_log', source='agent', kinds='refused,error,warning', max=200)
cartas = sorted({m.split(': ', 1)[-1] for m in all_msgs if re.match(r'Turno \d+ ', m)})
agent = tw.call('get_log', source='agent', kinds='error,warning', max=50)
bad = [x for x in (agent.get('lines') or agent.get('log') or []) if isinstance(x, dict)]
if bad:
    problems.append('engine errors/warnings: ' + json.dumps(bad, ensure_ascii=False)[:500])
print('CARTAS|' + '|'.join(cartas))
print(f'players {players} seed {seed}: over={over} winner={final["play"].get("winner")} steps={steps} turns={final["play"].get("turn")} stats={stats}')
print('  monsters:', ' / '.join(re.sub(r'^Monstruo (\d+) de 10: ', r'\1 ', m) for m in mon))
print('  last lines:', ' || '.join(all_msgs[-4:]))
print('  final gold:', {k: int(v['resources']['oro']) for k, v in ((x['id'], x) for x in final['seats']) if v['resources'].get('en_juego') == 1})
for n in notes:
    print('  note:', n)
for p in problems:
    print('  PROBLEM:', p)
log('AGENT LOG', json.dumps(refused, ensure_ascii=False)[:6000])
out.close()
tw.close()
os.remove(game)
