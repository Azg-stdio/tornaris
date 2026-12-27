// Tornaris v4, «La caza» (docs/REGLAS_v4.md): no dungeon; each day one player is secretly the monster and hunts whoever
// shares their space. build.mjs loads this as the variant v4; the rules that need arithmetic are in v4.lua.
//
//   node tableworld/build.mjs --variant v4   ->  tableworld/tornaris_v4.json
//
// Unlike «3 arcos», this one changes the shape of a turn, so besides texts it has two functions that build.mjs calls:
// luaData (the tables the Lua reads) and finish (the finished document).

const DAY = ['trabajo', 'tienda', 'evento_dia'], NIGHT = ['descanso', 'ring', 'evento_noche'];

// fuerza: per rival. Rewards are oro, eq (equipment cards) and mana (maximum); id 9 adds a die of gold and 20 is chosen.
export const MONSTERS = {
  1: { fuerza: 2, efecto: '', rec: '5 de oro', oro: 5 },
  2: { fuerza: 1, efecto: 'Tus rivales repiten su dado más alto.', rec: '1 equipamiento', eq: 1 },
  3: { fuerza: 1, efecto: 'Tras revelar, puedes moverte a cualquier casilla.', rec: '10 de oro', oro: 10 },
  4: { fuerza: 1, efecto: 'Tras revelar, puedes traer a un jugador a tu casilla.', rec: '1 equipamiento', eq: 1 },
  5: { fuerza: 1, efecto: 'La primera vez que te venzan, relanza todos tus dados y quédate con el mejor resultado.', rec: '1 equipamiento', eq: 1 },
  6: { fuerza: 7, efecto: 'No puedes usar equipamiento.', rec: '1 equipamiento y 5 de oro', eq: 1, oro: 5 },
  7: { fuerza: 0, efecto: 'Toma al azar 1 equipamiento de cada rival y úsalo gratis. Devuélvelos al terminar.', rec: '1 equipamiento y 3 de oro', eq: 1, oro: 3 },
  8: { fuerza: 0, efecto: 'Nadie puede usar equipamiento.', rec: '1 equipamiento', eq: 1 },
  9: { fuerza: 2, efecto: 'Los dados pares de tus rivales valen 0.', rec: '1 equipamiento y lo que saques en 1 dado de oro', eq: 1 },
  10: { fuerza: 3, efecto: 'Por cada 6 que saques, lanza otro dado.', rec: '2 equipamientos y 8 de oro', eq: 2, oro: 8 },
  11: { fuerza: 1, efecto: 'Cada rival puede usar máximo 1 equipamiento.', rec: '2 equipamientos y 8 de oro', eq: 2, oro: 8 },
  12: { fuerza: 4, efecto: 'El dado más alto de cada rival vale 0.', rec: '2 equipamientos y 10 de oro', eq: 2, oro: 10 },
  13: { fuerza: 1, efecto: 'Suma +2 por cada equipamiento que usen tus rivales.', rec: '2 equipamientos y 10 de oro', eq: 2, oro: 10 },
  14: { fuerza: 4, efecto: 'Ningún rival puede usar su equipamiento de mayor maná.', rec: '2 equipamientos y 12 de oro', eq: 2, oro: 12 },
  15: { fuerza: 0, efecto: 'Por cada rival, toma 2 equipamientos del descarte y úsalos gratis. Devuélvelos al terminar.', rec: '2 equipamientos y 12 de oro', eq: 2, oro: 12 },
  16: { fuerza: 7, efecto: 'Si tienes más de 1 rival, hipnotiza a uno: no pelea y comparte tu suerte.', rec: '2 equipamientos y 14 de oro', eq: 2, oro: 14 },
  17: { fuerza: 7, efecto: 'Los dados de tus rivales empiezan en 1. Solo cambian con equipamiento.', rec: '3 equipamientos y 15 de oro', eq: 3, oro: 15 },
  18: { fuerza: 2, efecto: 'Lanzas 4 dados por rival, no 2.', rec: '1 de maná máximo', mana: 1 },
  19: { fuerza: 0, efecto: 'Tus rivales no pueden usar equipamiento. Lanzas 1 dado por rival, no 2.', rec: '1 de maná máximo y 10 de oro', mana: 1, oro: 10 },
  20: { fuerza: 9, efecto: 'Peleas contra todos los jugadores, estén donde estén.', rec: 'Elige: 1 de maná máximo, 3 equipamientos o 30 de oro' },
};

// --- the board (tools/board3d.py, tools/board3d_game.py) ------------------------------------------------------------
// Four models around the same centre, 0.44 m of radius. The road where the character tokens stand is 0.294 m from the
// centre and 2 cm above the table; each space is half an arc of it. Angles in degrees, 0 = east, 90 = north.
const PIECES = ['coliseo', 'izquierdo', 'derecho', 'inferior'];
const ROAD = 0.294;
const ANGLE = { trabajo: 163.5, descanso: 116.5, tienda: 63.5, ring: 16.5, evento_dia: 231.5, evento_noche: 308.5 };
const TABLE_FRACTION = 0.8;         // build.mjs keeps the spaces as fractions of its 0.8 m board
const polar = (angle, r) => [Math.cos((angle * Math.PI) / 180) * r, Math.sin((angle * Math.PI) / 180) * r];
const r3 = (v) => Math.round(v * 1000) / 1000;

const SHOP = [0.53, 0.075];
const MONSTER_AT = [0.69, 0.16], MONSTER_SCALE = 2;
const FIGURE_HOME = [0.69, -0.1];
const BOX = [0, 0.79];
// The played equipment lies beside each mat, because the arena has walls now; the turn token waits at its other end.
const PLAYED = { 1: [0.072, -0.59], 2: [-0.072, -0.59], 3: [-0.94, -0.4], 4: [-0.072, 0.59], 5: [0.072, 0.59], 6: [0.94, 0.4] };
const TOKEN = { 1: [0.81, -0.59], 2: [-0.81, -0.59], 3: [-0.94, 0.37], 4: [-0.81, 0.59], 5: [0.81, 0.59], 6: [0.94, -0.37] };

// --- cards that read differently ------------------------------------------------------------------------------------
const NO_DUNGEON = /\s*Mazmorra:.*$/;
const withoutDungeon = (e) => ({ text: e.text.replace(NO_DUNGEON, '').replace(', venderse ni usarse en mazmorras', ' ni venderse') });
// Events that stay with whoever draws them.
const KEPT = { evd: [19, 26], evn: [8, 15, 16, 18, 21] };

export default {
  id: 'tornaris_v4', name: 'Tornaris v4 · La caza', folder: 'Tornaris v4', lua: 'variants/v4.lua',
  description: 'Tornaris v4: cada día uno de los jugadores es el monstruo en secreto y caza a quien encuentre en su casilla. De día se elige entre Trabajo, Tienda y Evento; de noche, entre Descanso, Ring y Evento. Por cada rival, el monstruo lanza 2 dados, puede usar 1 equipamiento y suma su Fuerza. Tras el décimo monstruo, el Torneo Final decide al Campeón. De 3 a 6 jugadores: cada uno se sienta con el + sobre un asiento y, con 3 o más, se pulsa Empezar. Reglas: docs/REGLAS_v4.md.',
  dayTiles: DAY, nightTiles: NIGHT,
  arcs: [['trabajo', 'descanso'], ['tienda', 'ring'], ['evento_dia', 'evento_noche']],
  tiles: Object.fromEntries(Object.entries(ANGLE).map(([t, a]) => [t, polar(a, ROAD).map((v) => v / TABLE_FRACTION)])),
  backs: { dianoche: 'back_dianoche', equipo: 'back_equipo', objetos: 'back_objetos', eventos_dia: 'back_evento_dia', eventos_noche: 'back_evento_noche', monstruos: 'back_monstruo' },
  motivos: ['ring', 'guante', 'evento', 'torneo'],
  sinRuleta: true, sinTorre: true,
  variables: { oculto: {}, susurro: '', espera: '', monstruo_txt: '', ofertas: 0, mision: '', ev: '', ev_guarda: 0 },

  day: {
    4: { text: 'El monstruo de hoy tiene +3 de Fuerza por rival y su recompensa es doble.' },
    6: { slug: 'calma', name: 'Día en Calma', text: 'Hoy nadie es monstruo. La carta de monstruo se descarta.' },
    9: { text: 'El monstruo de hoy da el doble de recompensa.' },
    10: { slug: 'sangriento', name: 'Día Sangriento', text: 'Las fichas de rol se reparten después de que todos hayan elegido casilla.' },
    12: { text: 'Hoy se elige casilla a la vista, en orden de turno. Los roles siguen en secreto.' },
  },
  night: {
    2: { slug: 'bolsa_doble', name: 'Bolsa Doble', text: 'El Ring paga el doble esta noche: 6 de oro por pelear, 14 más al ganador de cada duelo y 10 a quien esté solo.' },
    3: { slug: 'velada', name: 'Velada Estelar', text: 'Esta noche, quien gane un duelo en el Ring toma además 1 equipamiento al azar.' },
    5: { text: 'La Tienda también está abierta esta noche: es una casilla más para elegir.' },
    11: { text: 'Se revela la próxima carta de monstruo.' },
  },
  dayEvents: {
    1: { text: 'El maestro del Gremio sospecha de alguien y te pide que lo vigiles. El próximo día, antes de elegir casilla, mira la ficha de rol de un jugador.' },
    3: { text: 'Un hechicero te presta su libro de invocaciones. El próximo día repartes tú las fichas de rol: elige en secreto quién es el monstruo. Puedes elegirte a ti.' },
    6: { text: 'Haces un trato con un mago muy poderoso. Toma 1 objeto de tu elección de la baraja de objetos.' },
    7: { text: '¡Te han disparado una flecha envenenada! En tu próximo combate lanzas 1 dado menos.' },
    10: { text: 'El maestro del Gremio paga por información. Acusa a un jugador: si el próximo día es el monstruo, debe confesarlo al final del turno y tú ganas 8 de oro.' },
    17: { text: 'Un nuevo gobernante se apodera del reino y reparte el tesoro. El jugador con menos oro recibe 5 de oro. En caso de empate, lo reciben todos los empatados.' },
    18: { text: 'Encuentras un curioso rastro de migajas en el suelo. Lanza un dado: con 4 o más encuentras 5 de oro al final del camino. Con 3 o menos, algo te muerde: el próximo día el monstruo serás tú, y todos lo saben.' },
    19: { text: 'Contratas mercenarios en el gremio. Conserva esta carta: si peleas solo contra el monstruo, puedes pagar 5 de oro por cada dado adicional que quieras lanzar.' },
    21: { name: 'Duelo por el Honor', text: 'Un mensajero llega con noticias: el aventurero más rico del reino ha insultado el honor de tu clan. Reta a un duelo, desde donde estés, al jugador con más oro (si eres tú, al siguiente). Si ganas, recibes 7 de oro del banco.' },
    24: { text: 'Un borracho en la taberna te susurra los secretos de tus rivales. Mira en secreto la mano de equipamiento de un jugador.' },
  },
  nightEvents: {
    1: { text: '¡Vas a tomar cerveza con tus amigos! Todos lanzan 1 dado más en la próxima caza, también el monstruo.' },
    14: { text: 'El gremio convoca a todo su personal para una peligrosa misión. Elige una casilla de día: el próximo día todos deben ir a ella.' },
    21: { text: 'Encuentras una cueva abandonada. En el centro un anciano te advierte que es peligroso andar solo. Conserva esta carta: un día, tras revelar, trae a un jugador a tu casilla.' },
  },
  objects: {
    1: { text: 'Úsalo en la caza para lanzar 1 dado más.' },
    2: { text: 'Úsalo después de revelar las casillas para cambiar de casilla.' },
    3: { text: 'Úsalo después de revelar las casillas para comprar 1 equipamiento sin estar en la Tienda.' },
    4: { text: 'Úsalo antes de revelar: todos los demás muestran su casilla antes que tú. No muestran su rol.' },
  },
  equipment: withoutDungeon,
  passive: {
    nyra: 'Al ganar cualquier combate recibe 5 de oro del banco. También si gana siendo el monstruo.',
    skull: 'En cada combate toma 1 equipamiento al azar del descarte y luego lo devuelve. Cada noche recupera 2 de maná.',
  },

  luaData(data, { D, SEAT_GEO }) {
    data.MON = Object.fromEntries(D.MONSTERS.map((m) => [m.id, { nombre: m.name, tier: m.tier, oro: 0, eq: 0, mana: 0, ...MONSTERS[m.id] }]));
    data.MONSTER_SCALE = MONSTER_SCALE;
    data.FIGURE_HOME = FIGURE_HOME;
    data.ROAD = ROAD;
    data.TILE_ANGLE = ANGLE;
    data.INICIAL = { celeste: 'pocion', skull: 'portal', remi: 'cuervo', baltazar: 'cristal', braulia: 'familiar', nyra: 'guante' };
    for (const g of SEAT_GEO) {
      const m = data.MAT[`seat_${g.n}`];
      m.token = TOKEN[g.n];
      m.arena = g.arena;
    }
    for (const k of ['BANNER_REST']) data[k] = undefined;
  },

  finish(doc, k) {
    const { lua, refresh, ifc, varIs, count, move, actorRes, drawOne, forPlayers, choice, tileChoice, tileAllowed, handCard, giveEquipment, returnArenaCards, TILE_CODE, TILE_LABEL, MOTIVO, CONVERTIR, STYLE, layout, seats } = k;
    const say = [ifc({ variable: { name: 'susurro', op: '!=', value: '' } }, [{ message: { text: '{$var.susurro}', to: '$actor' } }, { setVariable: { name: 'susurro', value: '' } }])];

    // --- objects
    const drop = new Set(['tablero', 'token_turno']);
    const turnToken = doc.objects.find((o) => o.id === 'token_turno');
    turnToken.transform.position = [0, 0, -0.79];
    doc.objects = [
      ...PIECES.map((p) => ({ id: `tablero_${p}`, type: 'Model', name: 'Tablero de Tornaris', asset: `tablero_${p}`, kind: 'board', locked: true, transform: { position: [0, 0, 0] } })),
      ...doc.objects.filter((o) => !drop.has(o.id)), turnToken,
      // One figure for every monster: it guards the card of the day and steps into the arena when the hunt starts.
      { id: 'figura_monstruo', type: 'Model', name: 'El monstruo', asset: 'figura_monstruo', kind: 'figurine', transform: { position: [FIGURE_HOME[0], 0, FIGURE_HOME[1]] } },
      // The monster can roll twenty dice: they come out of an endless bag in the hidden box and disappear after the hunt.
      { id: 'dados_caza', type: 'InfiniteBag', name: 'Dados del monstruo', tint: [0.35, 0.03, 0.04], transform: { position: [BOX[0], 0, BOX[1]] } },
      { id: 'dado_caza', type: 'Die', name: 'Dado de la caza', faces: 6, tint: [0.35, 0.03, 0.04], tags: ['dado_caza'], container: 'dados_caza', transform: { position: [BOX[0], 0, BOX[1]] } },
    ];
    const old = { caja: [0, 0.465] };
    for (const o of doc.objects) {
      const p = o.transform.position;
      if (Math.abs(p[2] - old.caja[1]) < 1e-6 && Math.abs(p[0]) < 0.02) o.transform.position = [r3(p[0]), p[1], BOX[1]];
      if (o.id.startsWith('ficha_')) o.transform.scale = [1.55, 1, 1.55];
      for (const c of o.cards ?? []) {
        const ev = /^(evd|evn)_(\d+)_/.exec(c.id);
        if (ev) c.meta = { ev: `${ev[1]}_${ev[2]}`, guarda: KEPT[ev[1]].includes(+ev[2]) ? 1 : 0 };
        if (c.id.startsWith('evd_19_')) c.tags = [...c.tags, 'mercenario'];
        if (c.id.startsWith('ob_')) c.tags = [...c.tags, c.meta.objeto];
        const m = /^m_(\d+)$/.exec(c.id);
        if (m) {
          const v = MONSTERS[m[1]];
          c.description = `Fuerza por rival: ${v.fuerza ? `+${v.fuerza}` : '0'}\n${v.efecto ? `${v.efecto}\n` : ''}Recompensa: ${v.rec}.`;
        }
      }
    }

    // --- zones
    const zone = (id) => doc.zones.find((z) => z.id === id);
    for (const [t, a] of Object.entries(ANGLE)) {
      const z = zone(`casilla_${t}`), [x, y] = polar(a, 0.345);
      z.transform = { position: [r3(x), 0.05, r3(y)], rotation: [0, r3(((90 - a) % 360 + 360) % 360), 0] };
      z.size = [0.2, 0.1, 0.21];
    }
    for (const s of seats) {
      const z = zone(`arena_${s.id}`), [x, y] = PLAYED[s.n];
      z.name = 'Equipamiento jugado';
      z.transform.position = [x, 0.05, y];
      z.size = [0.13, 0.1, 0.13];
    }
    zone('caja').transform.position = [BOX[0], 0.05, BOX[1]];
    zone('tienda').transform.position = [SHOP[0], 0.05, SHOP[1]];
    Object.assign(zone('monstruo_activo'), { name: 'Monstruo del día', transform: { position: [MONSTER_AT[0], 0.05, MONSTER_AT[1]] }, size: [0.14, 0.1, 0.21] });
    const arena = zone('arena');
    arena.size = [0.3, 0.1, 0.3];
    delete arena.diceTotal;         // the panel keeps the score: one number for all the dice would mix both sides

    // --- roles. Nobody starts as the monster: v4.lua deals the roles again every day.
    doc.roles = {
      teams: [{ id: 'aventureros', name: 'Aventureros' }, { id: 'monstruos', name: 'Monstruo', color: '#e0483a' }],
      list: [
        { id: 'monstruo', name: 'EL MONSTRUO', team: 'monstruos', count: 0, color: '#e0483a' },
        { id: 'aventurero', name: 'un aventurero', team: 'aventureros', count: 'fill' },
      ],
      knows: [],
    };
    doc.secretVariables = ['oculto', 'susurro'];
    Object.assign(doc.game.messages, { youAre: 'Eres {role}.', nowRole: 'Hoy eres {role}.' });
    doc.resources.push(
      { id: 'accion', name: 'Juega su casilla', initial: 0, min: 0, max: 1 },
      { id: 'eventos', name: 'Eventos por robar', initial: 0, min: 0 },
      { id: 'repite', name: 'Dados que puede repetir', initial: 0, min: 0 },
      { id: 'premio_rey', name: 'Premios por elegir', initial: 0, min: 0 },
      // What an event lets a player do later; each one turns on a button for that player alone.
      ...[['maestro', 'Mirar un rol'], ['convoca', 'Elegir al monstruo'], ['acusa', 'Acusar'], ['chisme', 'Mirar una mano'], ['mision', 'Elegir la misión']]
        .map(([id, name]) => ({ id, name, initial: 0, min: 0, max: 1 })),
    );

    // --- the turn
    const day = varIs('fase', 'dia'), night = varIs('fase', 'noche');
    const is = (card) => varIs('carta', card);
    const peace = [varIs('combate', 0), varIs('duelo_txt', '-'), varIs('espera', '')];
    const monster = { compare: { left: '$actor.role', op: '==', right: 'monstruo' } };
    const showMonster = ifc(varIs('hay_monstruo', 1), [{ show: { object: '$obj.monstruo_activo.top', to: 'role:monstruo' } }]);
    doc.variables.hay_monstruo = 0;
    doc.turn.phases = ['comienzo', 'amanecer', 'elegir', 'cambios', 'resolver'];
    const phase = (id) => doc.phases.find((p) => p.id === id);
    phase('amanecer').onEnter = [
      ifc(count('carta_hoy', '>', 0), [move('carta_hoy', 'dianoche_descarte', { take: 'all' })]),
      ...drawOne('dianoche', 'dianoche_descarte', 'carta_hoy'),
      { setVariable: { name: 'fase', value: '$obj.carta_hoy.top.meta.fase' } },
      { setVariable: { name: 'carta', value: '$obj.carta_hoy.top.meta.carta' } },
      lua('amanecer'),
      ifc({ or: [day, is('mercado_nocturno')] }, [
        forPlayers(drawOne('equipo', 'equipo_descarte', 'tienda')),
        ifc(is('feria'), [forPlayers(drawOne('equipo', 'equipo_descarte', 'tienda'))]),
        lua('ordenar', { zona: 'tienda' }),
      ]),
      ifc(count('monstruo_activo', '>', 0), [move('monstruo_activo', 'monstruos_descarte', { take: 'all' })]),
      ifc(day, [
        ifc(count('monstruos', '>', 0), [move('monstruos', 'monstruo_activo', { faceUp: true }), { setVariable: { name: 'monstruos_revelados', delta: 1 } }]),
        lua('revelar_monstruo'),
        ifc(is('calma'), [move('monstruo_activo', 'monstruos_descarte', { take: 'all' })]),
        ifc({ and: [{ not: is('sangriento') }, { not: is('calma') }] }, [lua('repartir_roles'), showMonster]),
      ]),
      refresh,
    ];
    const choosing = phase('elegir');
    choosing.actions = ['elegir', 'elegir_visible', 'mirar_rol', 'revelar_casillas'];
    choosing.onExit = [
      { blindRound: { on: false } }, { setVariable: { name: 'a_ciegas', value: 0 } }, { reveal: { action: 'elegir' } },
      lua('revelar'),
      ifc({ and: [day, is('sangriento')] }, [lua('repartir_roles'), showMonster]),
      refresh,
    ];
    doc.phases.splice(doc.phases.indexOf(choosing) + 1, 0, {
      // By day, the objects and powers that say «tras revelar»; the token holder starts the hunt.
      id: 'cambios', name: 'Tras revelar', actions: ['empezar_caza', 'mimico', 'sirena', 'comprar_cuervo'],
      onEnter: [ifc(night, [{ endPhase: {} }])], onExit: [lua('caza'), refresh],
    });
    phase('resolver').actions = ['hipnotizar', 'usar_equipo', 'familiar', 'mercenario', 'repetir_dado', 'resolver_caza', 'elegir_premio', 'robar_evento',
      'convocar', 'acusar', 'chisme', 'mision', 'comprar', 'duelo', 'resolver_duelo', 'siguiente_turno'];
    phase('torneo').actions = ['convertir_oro', 'duelo', 'usar_equipo', 'repetir_dado', 'resolver_duelo'];

    // --- actions
    const action = (id) => doc.actions.find((a) => a.id === id);
    const card = (name, tag) => ({ name, type: 'object', filter: { inZone: '$actor.hand', type: 'Card', hasTag: tag } });
    const shopCard = action('comprar').params[0];
    const seat = (name) => ({ name, type: 'seat' });
    const notMe = (name) => ({ compare: { left: `$param.${name}`, op: '!=', right: '$actor.id' } });
    const fighting = actorRes('lucha', 1);
    const buy = (extra = []) => [lua('comprar'), { move: { object: '$param.carta', to: '$actor.hand', faceUp: true } }, ...extra, lua('ordenar', { zona: 'tienda' }), refresh];
    const endFight = [lua('devolver'), returnArenaCards];
    const drawEvent = (deck) => [
      ifc(count(deck, '==', 0), [move(`${deck}_descarte`, deck, { take: 'all' }), { shuffle: { object: deck } }]),
      { setVariable: { name: 'ev', value: `$obj.${deck}.top.meta.ev` } }, { setVariable: { name: 'ev_guarda', value: `$obj.${deck}.top.meta.guarda` } },
      ifc(varIs('ev_guarda', 1), [move(deck, '$actor.hand', { faceUp: true })], [move(deck, `${deck}_descarte`, { faceUp: true }), { show: { object: `${deck}_descarte` } }]),
    ];
    const later = (id, name, params, preconditions) => ({ id, name, actor: 'any', params, preconditions, effects: [lua(id), ...say, refresh] });
    doc.actions = [
      action('elegir'), action('elegir_visible'), action('revelar_casillas'),
      { id: 'mirar_rol', name: 'Mirar el rol de un jugador', actor: 'any', params: [seat('jugador')], preconditions: [actorRes('maestro', 1), varIs('hay_monstruo', 1), notMe('jugador')],
        effects: [lua('mirar_rol'), ...say] },

      { id: 'empezar_caza', name: 'Empezar la caza', actor: 'current', effects: [{ endPhase: {} }] },
      { id: 'mimico', name: 'Mímico: moverme a otra casilla', actor: 'any', limitPerPhase: 1, params: [tileChoice], preconditions: [monster, varIs('monstruo_id', 3), tileAllowed], effects: [lua('mimico'), refresh] },
      { id: 'sirena', name: 'Sirena: traer a un jugador', actor: 'any', limitPerPhase: 1, params: [seat('jugador')], preconditions: [monster, varIs('monstruo_id', 4), notMe('jugador')], effects: [lua('sirena'), refresh] },
      { id: 'comprar_cuervo', name: 'Comprar con Cuervo Mensajero', actor: 'any', params: [card('cuervo', 'cuervo'), shopCard],
        effects: buy([{ move: { object: '$param.cuervo', to: 'objetos_descarte', faceUp: true } }]) },

      { id: 'hipnotizar', name: 'Polilla: hipnotizar a un rival', actor: 'any', params: [seat('jugador')], preconditions: [monster, varIs('espera', 'polilla'), notMe('jugador'), { compare: { left: '$param.jugador.res.pos', op: '==', right: '$actor.res.pos' } }], effects: [lua('hipnotizar'), refresh] },
      { ...action('usar_equipo') },
      { id: 'familiar', name: 'Invocación de Familiar: 1 dado más', actor: 'any', params: [card('objeto', 'familiar')], preconditions: [fighting, varIs('combate', 1)],
        effects: [lua('dado_extra', { por: 'Invocación de Familiar' }), { move: { object: '$param.objeto', to: 'objetos_descarte', faceUp: true } }, refresh] },
      { id: 'mercenario', name: 'Capitán Mercenario: 5 de oro por 1 dado', actor: 'any', params: [card('evento', 'mercenario')], preconditions: [fighting, varIs('combate', 1)],
        effects: [lua('dado_extra', { por: 'Capitán Mercenario', oro: 5, solo: true }), refresh] },
      { id: 'repetir_dado', name: 'Repetir uno de mis dados', actor: 'any', params: [choice('dado', Object.fromEntries([1, 2, 3, 4, 5, 6].map((v) => [v, `El que muestra ${v}`])))],
        preconditions: [fighting, actorRes('repite', 1, '>=')], effects: [lua('repetir_dado'), refresh] },
      { id: 'resolver_caza', name: 'Terminar la pelea', actor: 'any', preconditions: [varIs('combate', 1)],
        effects: [lua('resolver_caza'), ifc(varIs('combate', 0), [giveEquipment, ...endFight]), refresh] },
      { id: 'elegir_premio', name: 'Elegir mi recompensa', actor: 'any', params: [choice('premio', { mana: '1 de maná máximo', equipo: '3 equipamientos', oro: '30 de oro' })],
        preconditions: [actorRes('premio_rey', 1, '>=')], effects: [lua('elegir_premio'), giveEquipment, refresh] },

      { id: 'robar_evento', name: 'Robar evento', actor: 'any', preconditions: [actorRes('eventos', 1, '>='), ...peace],
        effects: [ifc(day, drawEvent('eventos_dia'), drawEvent('eventos_noche')), lua('evento'), refresh] },
      later('convocar', 'Elegir en secreto al próximo monstruo', [seat('jugador')], [actorRes('convoca', 1)]),
      later('acusar', 'Acusar a un jugador', [seat('jugador')], [actorRes('acusa', 1), notMe('jugador')]),
      later('chisme', 'Mirar la mano de un jugador', [seat('jugador')], [actorRes('chisme', 1), notMe('jugador')]),
      later('mision', 'Elegir la casilla de la misión', [choice('casilla', Object.fromEntries(DAY.map((t) => [t, TILE_LABEL[t]])))], [actorRes('mision', 1)]),

      { ...action('comprar'), preconditions: [actorRes('pos', TILE_CODE.tienda), actorRes('accion', 1), ...peace], effects: buy() },
      { ...action('duelo'), preconditions: [...action('duelo').preconditions, varIs('combate', 0), varIs('espera', '')] },
      { ...action('resolver_duelo'), effects: [lua('resolver_duelo'), giveEquipment, ...endFight, refresh] },
      { ...action('siguiente_turno'), preconditions: peace, effects: [
        { move: { from: 'tienda', take: 'all', to: 'equipo_descarte', faceUp: true } },
        ifc(count('monstruo_activo', '>', 0), [move('monstruo_activo', 'monstruos_descarte', { take: 'all' })]),
        lua('fin_turno'), refresh, { endTurn: {} }] },
      action('convertir_oro'),
    ];
    doc.variables.monstruo_id = 0;

    // The first day card and each player's starting objects are dealt by preparar() in v4.lua. Rules must not name a card:
    // its id changes once decks are shuffled, and Table World then refuses a saved game ("No object or zone 'ob_portal_1'").
    const namesACard = (e) => /^(dn|ob)_/.test(e.move?.object ?? '') || [...(e.forEach?.do ?? []), ...(e.if?.then ?? [])].some(namesACard);
    doc.events.onGameStart = doc.events.onGameStart.filter((e) => !namesACard(e));

    doc.ui.panels[0].elements.splice(2, 0, { type: 'label', text: '{$var.monstruo_txt}' });

    // --- the room and the files
// The keep (stone, banners, stained glass). Not the tavern: seen from above, the middle beam of its ceiling covers the
    // board of a table this wide.
    doc.environment = {
      room: 'gameNight', theme: 'parchment',
      table: { size: doc.environment.table.size, feltColor: [0.13, 0.05, 0.05], woodColor: [0.2, 0.12, 0.07] },
      look: { bloom: 0.65 },
    };
    doc.assets = [
      ...doc.assets.filter((a) => a.id !== 'board').map((a) => ({ monsters: { ...a, path: 'assets/monsters_v4.jpg' }, characters: { ...a, path: 'assets/characters_v4.jpg' } }[a.id] ?? a)),
      ...[...PIECES.map((p) => `tablero_${p}`), 'figura_monstruo'].map((id) => ({ id, type: 'model', path: `assets/${id}.glb` })),
    ];
    return doc;
  },
};
