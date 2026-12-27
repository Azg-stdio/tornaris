
-- Variante «3 arcos» (docs/VARIANTE_3_ARCOS.md) ------------------------------------
-- build.mjs appends this file after tornaris.lua when it builds the variant, in the same chunk: the helpers above
-- (R, addR, st, save, nombre, orden, ...) are in scope, and the rule functions defined here replace those of the
-- base game. What changes: no Torre, no Trabajo, no roulette; the token holder announces a space in the open and
-- the others choose in secret; in the Ring players pair up and fight once; Nyra takes her bounty from the bank.

local RING = { entrar = 3, ganar = 7, solo = 5 }
local NYRA_BOTIN = 5
-- Bolsa Doble (the night card that stands in for Ingresos Extra) doubles what the Ring pays.
local function ringMult() return V('carta') == 'bolsa_doble' and 2 or 1 end

-- The monster in play, found by its name. The engine names a card that leaves a deck <deck>-<n> and reuses the
-- number; a Lua object read from a zone then keeps answering getGUID() with the first card that had that number, so
-- every monster after the first was taken for the first one (seen in play on 2026-11-05: day three fought Grumo
-- while Horda Zombie lay in the Coliseo). Names are always right. monstruoActivo is the local of tornaris.lua that
-- every dungeon rule calls, so replacing it here fixes them all.
local MON_POR_NOMBRE = {}
for id, m in pairs(MON) do MON_POR_NOMBRE[m.nombre] = id end
local function cartaMonstruo()
  local z = getObjectFromGUID('monstruo_activo')
  if not z then return nil end
  for _, o in ipairs(z.getObjects()) do
    local id = MON_POR_NOMBRE[o.getName()]
    if id then return id, o end
  end
end
monstruoActivo = function() return (cartaMonstruo()) end

local base_revelar_monstruo = revelar_monstruo
function revelar_monstruo(ctx)
  base_revelar_monstruo(ctx)
  local _, carta = cartaMonstruo()
  if carta then carta.setScale({ x = MONSTER_SCALE, y = 1, z = MONSTER_SCALE }) end
end

local function hayEnZona(zona, nombreCarta)
  local z = getObjectFromGUID(zona)
  if not z then return false end
  for _, o in ipairs(z.getObjects()) do if o.getName() == nombreCarta then return true end end
  return false
end

local base_preparar = preparar
function preparar(ctx)
  base_preparar(ctx)
  log('Variante «3 arcos»: sin Torre, sin Trabajo y sin ruleta. Quien tiene el token anuncia su casilla a la vista; los demás eligen en secreto.')
end

-- Each turn the token holder leads: resource 'lider' marks them, 'anuncio' is 1 until they have announced, and
-- 'secretos' is how many secret choices close the round. On Día sin Líder nobody leads.
local base_amanecer = amanecer
function amanecer(ctx)
  base_amanecer(ctx)
  local s = st()
  s.ring_hecho = {}
  save(s)
  local fase, carta = V('fase'), V('carta')
  -- Mercado Nocturno: the shop is one more space tonight.
  if fase == 'noche' and carta == 'mercado_nocturno' then setV('ok_tienda', 1) end
  -- Mazmorra Cerrada and Noche Tranquila close their space: it cannot be announced, chosen or taken with a token.
  -- (Found by playing whole games with a bot on 2026-11-05: the players could still walk in and fight.)
  if carta == 'cerrada' then setV('ok_mazmorra', 0) end
  if carta == 'noche_tranquila' then setV('ok_ring', 0) end
  local quien, sin = Game.getCurrentSeat(), carta == 'sin_lider'
  for _, seat in ipairs(SEATS) do setR(seat, 'lider', (not sin and seat == quien) and 1 or 0) end
  setV('anuncio', sin and 0 or 1)
  setV('secretos', V('jugadores') - (sin and 0 or 1))
  if sin then
    setV('elec_txt', 'Día sin Líder: todos eligen en secreto, también quien tiene el token.')
  elseif carta == 'transparente' then
    setV('elec_txt', nombre(quien) .. ' elige primero, a la vista. Después los demás, en orden de turno.')
  else
    setV('elec_txt', nombre(quien) .. ' anuncia su casilla (ficha o «Anunciar mi casilla»). Los demás esperan.')
  end
end

-- The choice of the token holder, in the open. After it the others choose in secret (the rules start the blind
-- round once this returns).
function anunciar(ctx)
  local seat, tile = ctx.actor, ctx.params.casilla
  if V('anuncio') ~= 1 then return 'Hoy no hay anuncio: se elige en secreto.' end
  if R(seat, 'lider') ~= 1 then return 'Solo quien tiene el token anuncia su casilla.' end
  setV('anuncio', 0)
  elegir({ actor = seat, params = { casilla = tile }, quieta = ctx.quieta })
  if V('carta') ~= 'transparente' then
    log(nombre(seat) .. ' anuncia su casilla: ' .. TILE_LABEL[tile] .. '. Los demás eligen en secreto.')
    setV('elec_txt', nombre(seat) .. ' va a ' .. TILE_LABEL[tile] .. '. Los demás: elegid en secreto (ficha o «Elegir casilla»).')
  end
end

-- A character token dropped on a space. Before the announcement only the token of the turn holder counts, and it is
-- the announcement; afterwards every other token is a secret choice and the announcement stands.
function colocar(ctx)
  local ficha, tile = tostring(ctx.it or ''), ctx.args.casilla
  if not ficha:match('^ficha_') or Game.getPhase() ~= 'elegir' then return end
  local dueno
  for seat, pj in pairs(st().pj or {}) do if 'ficha_' .. pj == ficha then dueno = seat end end
  if not dueno then return end
  if V('ok_' .. tile) ~= 1 then
    for _, arco in ipairs(ARCS) do
      if arco[1] == tile then tile = arco[2] elseif arco[2] == tile then tile = arco[1] end
    end
  end
  if V('ok_' .. tile) ~= 1 then
    log(nombre(dueno) .. ' dejó su ficha en una casilla que hoy no se puede elegir.')
    return
  end
  local esLider = R(dueno, 'lider') == 1
  if V('anuncio') == 1 then
    if esLider then
      anunciar({ actor = dueno, params = { casilla = tile }, quieta = true })
    else
      log(nombre(dueno) .. ': espera al anuncio de quien tiene el token y vuelve a colocar tu ficha.')
    end
    return
  end
  if esLider then return end
  elegir({ actor = dueno, params = { casilla = tile }, quieta = true })
end

-- At night the reveal also says who meets whom in the Ring: pairs in turn order, the odd one out draws an event.
local base_revelar = revelar
function revelar(ctx)
  base_revelar(ctx)
  if V('fase') ~= 'noche' then return end
  local s, en = st(), {}
  for _, seat in ipairs(orden()) do if s.elec[seat] == 'ring' then en[#en + 1] = seat end end
  if #en == 0 then return end
  if V('carta') == 'noche_tranquila' then log('Noche Tranquila: el Ring está cerrado.') return end
  local m = ringMult()
  if #en == 1 then
    log('Ring: ' .. nombre(en[1]) .. ' está solo y coge ' .. RING.solo * m .. ' de oro del banco.')
    return
  end
  local parejas = {}
  for i = 1, #en - 1, 2 do parejas[#parejas + 1] = nombre(en[i]) .. ' contra ' .. nombre(en[i + 1]) end
  local txt = 'Ring: ' .. table.concat(parejas, ' · ') .. '.'
  if #en % 2 == 1 then txt = txt .. ' ' .. nombre(en[#en]) .. ' se queda sin rival y roba un evento de noche.' end
  log(txt .. ' Cada duelo paga ' .. RING.entrar * m .. ' de oro a cada uno y ' .. RING.ganar * m .. ' más a quien gane.')
end

function duelo(ctx)
  local s, a, b, motivo, carta = st(), ctx.actor, ctx.params.rival, ctx.params.motivo, V('carta')
  if V('combate') == 1 then return 'Termina primero el combate de la mazmorra.' end
  if V('torneo') == 1 then
    if R(a, 'vivo') == 0 or R(b, 'vivo') == 0 then return 'Ese jugador ya fue eliminado del torneo.' end
  else
    if carta == 'tregua' or carta == 'noche_tranquila' then return 'Hoy nadie puede iniciar duelos.' end
    if motivo == 'ring' then
      if V('fase') ~= 'noche' then return 'El Ring abre de noche.' end
      if s.elec[a] ~= 'ring' or s.elec[b] ~= 'ring' then return 'En el Ring pelean dos jugadores que están en el Ring.' end
      local hecho = s.ring_hecho or {}
      if hecho[a] or hecho[b] then return 'En el Ring cada jugador pelea una sola vez por noche.' end
    end
  end
  s.duelo = { a = a, b = b, motivo = motivo }
  s.dados = {}
  for _, seat in ipairs({ a, b }) do
    local d = dadosIniciales(seat, 2)
    bonoRemi(seat, d)
    mostrarDados(seat, d)
    s.dados[seat] = d
    setR(seat, 'total', suma(d))
    setR(seat, 'lucha', 1)
    log(nombre(seat) .. ': ' .. txtDados(d))
  end
  save(s)
  log('¡Duelo en la arena (' .. MOTIVO[motivo] .. ')! Quien va perdiendo puede jugar equipamientos para superar al rival; alternad hasta que nadie responda y pulsad «Resolver el duelo».')
  recalcular()
end

function resolver_duelo(ctx)
  local s = st()
  local du = s.duelo
  local a, b = du.a, du.b
  local ta, tb = R(a, 'total'), R(b, 'total')
  -- Only a Velada Estelar winner takes equipment from a duel; nothing is left over from an earlier combat.
  for _, seat in ipairs(SEATS) do setR(seat, 'premio_eq', 0) end
  if ta == tb and du.motivo == 'torneo' then
    for _, seat in ipairs(s.torneo or {}) do
      if seat == a then tb = tb - 1 log('Empate: ' .. nombre(a) .. ' tiene ventaja en el torneo.') break end
      if seat == b then ta = ta - 1 log('Empate: ' .. nombre(b) .. ' tiene ventaja en el torneo.') break end
    end
  end
  while ta == tb do
    local da, db = tirar(2), tirar(2)
    ta, tb = suma(da), suma(db)
    log('Empate: se lanza de nuevo sin equipamientos. ' .. nombre(a) .. ' ' .. txtDados(da) .. ' · ' .. nombre(b) .. ' ' .. txtDados(db))
  end
  local gana, pierde = a, b
  if tb > ta then gana, pierde = b, a end
  log(nombre(gana) .. ' gana el duelo (' .. math.max(ta, tb) .. ' contra ' .. math.min(ta, tb) .. ').')
  if du.motivo == 'ring' then
    local m = ringMult()
    addR(a, 'oro', RING.entrar * m)
    addR(b, 'oro', RING.entrar * m)
    addR(gana, 'oro', RING.ganar * m)
    log('Ring: ' .. RING.entrar * m .. ' de oro para cada uno y ' .. RING.ganar * m .. ' más para ' .. nombre(gana) .. '.')
    s.ring_hecho = s.ring_hecho or {}
    s.ring_hecho[a], s.ring_hecho[b] = true, true
    if V('carta') == 'velada' then
      setR(gana, 'premio_eq', 1)
      log('Velada Estelar: ' .. nombre(gana) .. ' toma además 1 equipamiento aleatorio.')
    end
  end
  if pjDe(gana) == 'nyra' then
    addR(gana, 'oro', NYRA_BOTIN)
    log('Nyra cobra su botín: +' .. NYRA_BOTIN .. ' de oro del banco.')
  end
  for _, seat in ipairs({ a, b }) do
    if hayEnZona(ARENA_ZONE[seat], EQ[31].nombre) then
      log('La Plaga que jugó ' .. nombre(seat) .. ' pasa a la mano de su rival: dásela con la mano.')
    end
  end
  s.duelo = nil
  save(s)
  setR(a, 'lucha', 0)
  setR(b, 'lucha', 0)
  setV('duelo_txt', '-')
  recogerDados()
  setV('batalla_txt', '')
  if du.motivo == 'torneo' then
    setR(pierde, 'vivo', 0)
    log(nombre(pierde) .. ' queda fuera del torneo.')
    campeon()
  end
end
