-- Tornaris v4, «La caza» (docs/REGLAS_v4.md) -----------------------------------------
-- build.mjs appends this file after tornaris.lua when it builds the variant, in the same chunk: the helpers above
-- (R, addR, st, save, nombre, orden, ...) are in scope, and what is defined here replaces the base game's.
--
-- Each day one player is secretly the monster. Who it is lives only in the hidden roles (Game.getRole) and in the
-- secret variable 'oculto': the variable 'st' travels to every player's machine, so nothing that would give the monster
-- away is ever written there before the fight has shown it.

local RING = { entrar = 3, ganar = 7, solo = 5 }
local NYRA_BOTIN = 5
local LEGENDARIO = 3        -- extra Fuerza per rival
local ACUSACION, OFERTA_MIGAJAS = 8, 5
local function ringMult() return V('carta') == 'bolsa_doble' and 2 or 1 end

-- Small tools --------------------------------------------------------------------

local function azar(n) return n <= 1 and 1 or Game.roll(1, n)[1] end
local function oculto() return limpiar(V('oculto')) or {} end
local function ocultar(o) setV('oculto', o) end
local function susurrar(texto) setV('susurro', texto) end  -- the action then tells it to its player alone

-- Cards are known by their names: an id read from a zone can belong to an earlier card (see variants/3arcos.lua).
local MON_POR_NOMBRE, EQ_POR_NOMBRE = {}, {}
for id, m in pairs(MON) do MON_POR_NOMBRE[m.nombre] = id end
for n, e in pairs(EQ) do EQ_POR_NOMBRE[e.nombre] = n end
local function enZona(zona)
  local z = getObjectFromGUID(zona)
  return z and z.getObjects() or {}
end
local function cartaMonstruo()
  for _, o in ipairs(enZona('monstruo_activo')) do
    local id = MON_POR_NOMBRE[o.getName()]
    if id then return id, o end
  end
end
monstruoActivo = function() return (cartaMonstruo()) end
local function equipoEnMano(seat)
  local out = {}
  for _, o in ipairs(enZona(HAND[seat])) do out[#out + 1] = EQ_POR_NOMBRE[o.getName()] end
  return out
end

local function esMonstruo(seat) return Game.getRole(seat) == 'monstruo' end
local function monstruoDeHoy()
  if V('hay_monstruo') ~= 1 then return nil end
  for _, seat in ipairs(jugadores()) do if esMonstruo(seat) then return seat end end
end

-- Where things stand ---------------------------------------------------------------

-- Heights are in the script's units (3 cm), a little above where each thing rests: the road is 2 cm high.
local ALTO_CAMINO, ALTO_ARENA = 1.8, 1.35

moverFicha = function(seat, tile)
  local pj = pjDe(seat)
  local f = pj and getObjectFromGUID('ficha_' .. pj)
  if not f then return end
  if not tile then
    f.setPosition(pos(MAT[seat].ficha[1], MAT[seat].ficha[2]))
    return
  end
  -- Up to six tokens in a row along the road, each player always in the same place of it.
  local a = math.rad(TILE_ANGLE[tile] + (3.5 - SEAT_N[seat]) * 7.4)
  f.setPosition(pos(math.cos(a) * ROAD, math.sin(a) * ROAD, ALTO_CAMINO))
end

local function figura(enLaArena)
  local f = getObjectFromGUID('figura_monstruo')
  if not f then return end
  if enLaArena then f.setPosition(pos(0, 0.062, ALTO_ARENA)) else f.setPosition(pos(FIGURE_HOME[1], FIGURE_HOME[2], 1.05)) end
  f.setRotation({ x = 0, y = 0, z = 0 })
end

-- A player's dice in the arena, in a row on their side of it.
local function ladoArena(seat, k, n)
  local a = math.rad(MAT[seat].arena)
  local fuera, lado = 0.135, (k - (n + 1) / 2) * 0.021
  return math.cos(a) * fuera - math.sin(a) * lado, math.sin(a) * fuera + math.cos(a) * lado
end
mostrarDados = function(seat, d)
  for k = 1, 3 do
    local o = dado(seat, k)
    if o then
      if d[k] then
        local x, z = ladoArena(seat, k, #d)
        o.setPosition(pos(x, z, ALTO_ARENA))
        o.setRotation({ x = 0, y = 0, z = 0 })
        o.setValue(d[k])
      else
        o.setPosition(pos(MAT[seat].dados[k][1], MAT[seat].dados[k][2], 1.02))
        o.setRotation({ x = 0, y = 0, z = 0 })
      end
    end
  end
end

-- The loose dice: the monster's, and a rival's from the fourth on. Taken from an endless bag and destroyed after.
local function sueltos(n)
  local lista = {}
  for _, o in ipairs(getObjectsWithTag('dado_caza')) do lista[#lista + 1] = o end
  while #lista > n do table.remove(lista).destruct() end
  local bolsa = getObjectFromGUID('dados_caza')
  while #lista < n do lista[#lista + 1] = bolsa.takeObject({ position = pos(0, 0, ALTO_ARENA + 1) }) end
  return lista
end

-- The fight ------------------------------------------------------------------------
-- One table for a hunt and for a duel, inside st: s.dados (each fighter's dice), s.pelea (what has been played) and
-- s.caza (monster, rivals) or s.duelo (a, b). Totals live on the counters of the mats: a card changes them by the
-- difference it makes, so anything the players correct by hand is respected.

local function combatientes(s)
  if s.duelo then return { s.duelo.a, s.duelo.b } end
  local o = { s.caza.m }
  for _, seat in ipairs(s.caza.riv) do o[#o + 1] = seat end
  return o
end
local function enfrente(s, seat)
  if s.duelo then return { seat == s.duelo.a and s.duelo.b or s.duelo.a } end
  return seat == s.caza.m and s.caza.riv or { s.caza.m }
end
local function aliados(s, seat)
  if s.duelo or seat == s.caza.m then return { seat } end
  return s.caza.riv
end
local function totalDe(lista) local t = 0 for _, seat in ipairs(lista) do t = t + R(seat, 'total') end return t end

-- What a set of dice is worth to its owner, with the monster's effect on them.
local function valor(s, seat, d)
  local c = s.caza
  if c and seat ~= c.m then
    if c.mon == 9 then
      local t = 0
      for _, v in ipairs(d) do if v % 2 == 1 then t = t + v end end
      return t
    end
    if c.mon == 12 then return suma(d) - math.max(0, unpack(d)) end
  end
  return suma(d)
end

local function mostrarPelea(s)
  local fuera = {}
  for _, seat in ipairs(combatientes(s)) do
    local d = s.dados[seat] or {}
    if s.caza and seat == s.caza.m then
      local filas = math.ceil(#d / 5)
      for i, v in ipairs(d) do
        local fila = math.floor((i - 1) / 5)
        local enFila = math.min(5, #d - fila * 5)
        fuera[#fuera + 1] = { ((i - 1) % 5 - (enFila - 1) / 2) * 0.022, (filas > 2 and 0 or -0.022) - fila * 0.022, v }
      end
    else
      mostrarDados(seat, d)
      for i = 4, #d do
        local x, z = ladoArena(seat, i, #d)
        fuera[#fuera + 1] = { x, z, d[i], MAT[seat].color }
      end
    end
  end
  for i, o in ipairs(sueltos(#fuera)) do
    local f = fuera[i]
    local c = f[4] or { 0.35, 0.03, 0.04 }
    o.setPosition(pos(f[1], f[2], ALTO_ARENA))
    o.setRotation({ x = 0, y = 0, z = 0 })
    o.setColorTint({ r = c[1], g = c[2], b = c[3] })
    o.setValue(f[3])
  end
end

recalcular = function()
  local s = st()
  if s.duelo then
    local a, b = s.duelo.a, s.duelo.b
    local ta, tb = R(a, 'total'), R(b, 'total')
    setV('duelo_txt', nombre(a) .. ' ' .. ta .. ' contra ' .. tb .. ' ' .. nombre(b) .. '. ' .. (ta == tb and 'Van empatados.' or 'Va perdiendo ' .. nombre(ta < tb and a or b) .. '.'))
    setV('batalla_txt', 'Duelo: ' .. V('duelo_txt'))
  elseif V('combate') == 1 and s.caza then
    local tm, tr, partes = R(s.caza.m, 'total'), totalDe(s.caza.riv), {}
    for _, seat in ipairs(s.caza.riv) do partes[#partes + 1] = nombre(seat) .. ' ' .. R(seat, 'total') end
    setV('combate_total', tr)
    setV('batalla_txt', 'Caza: ' .. MON[s.caza.mon].nombre .. ' (' .. nombre(s.caza.m) .. ') ' .. tm .. ' contra ' .. tr .. (#partes > 1 and ' (' .. table.concat(partes, ' + ') .. ')' or ' de ' .. nombre(s.caza.riv[1]))
      .. '. Pierde por ahora: ' .. (tm >= tr and (#partes > 1 and 'los rivales' or nombre(s.caza.riv[1])) or 'el monstruo') .. '.')
  else setV('batalla_txt', '') end
end

-- Changes a player's dice; the total moves by what the change is worth.
local function cambiarDados(s, seat, d)
  addR(seat, 'total', valor(s, seat, d) - valor(s, seat, s.dados[seat]))
  s.dados[seat] = d
  s.pelea.cambio = true
end
-- What a played card changed for a player. Kept as text: MoonSharp cannot read a negative number back from a variable.
local function movio(j, seat) return tonumber(j.dif[seat] or 0) end
local function copia(d) local o = {} for i, v in ipairs(d) do o[i] = v end return o end
local function tirarPara(seat, n)
  local d = tirar(n)
  bonoRemi(seat, d)
  return d
end
-- Of several ways to change dice (each a list of {seat, dice}), does the one that helps the player's side most.
local function mejorCambio(s, seat, opciones)
  local mejor, gana = nil, 0
  for _, op in ipairs(opciones) do
    local neto = 0
    for _, c in ipairs(op) do
      local dif = valor(s, c[1], c[2]) - valor(s, c[1], s.dados[c[1]])
      neto = neto + (contiene(aliados(s, seat), c[1]) and dif or -dif)
    end
    if neto > gana then mejor, gana = op, neto end
  end
  if not mejor then return 'no mejora ningún dado' end
  local txt = {}
  for _, c in ipairs(mejor) do
    txt[#txt + 1] = nombre(c[1]) .. ' queda con ' .. table.concat(c[2], ', ')
    cambiarDados(s, c[1], c[2])
  end
  return table.concat(txt, ' y ')
end
local function masDados(s, lista)
  local quien
  for _, seat in ipairs(lista) do if not quien or valor(s, seat, s.dados[seat]) > valor(s, quien, s.dados[quien]) then quien = seat end end
  return quien
end
local function relanzar(s, seat)
  local d = tirarPara(seat, #s.dados[seat])
  cambiarDados(s, seat, d)
  return nombre(seat) .. ' relanza y saca ' .. table.concat(d, ', ')
end
local function bloquear(s, seat, n)
  s.pelea.bloq[seat] = s.pelea.bloq[seat] or {}
  local k = 'c' .. n
  s.pelea.bloq[seat][k] = (s.pelea.bloq[seat][k] or 0) + 1
end
-- How many copies of a card the player could still play: those in hand that nothing has blocked.
local function libres(s, seat, n)
  local en = 0
  for _, x in ipairs(equipoEnMano(seat)) do if x == n then en = en + 1 end end
  return en - ((s.pelea.bloq[seat] or {})['c' .. n] or 0)
end
local function alAzarDeMano(s, seat)
  local op = {}
  for _, n in ipairs(equipoEnMano(seat)) do if n ~= 31 and libres(s, seat, n) > 0 then op[#op + 1] = n end end
  return op[1] and op[azar(#op)]
end
local function alAzarDeMazo(mazo)
  local d, op = getObjectFromGUID(mazo), {}
  for _, c in ipairs(d and d.getObjects() or {}) do
    local n = EQ_POR_NOMBRE[c.name]
    if n and n ~= 31 then op[#op + 1] = { n, c.guid } end
  end
  if op[1] then local c = op[azar(#op)] return c[1], c[2] end
end

-- What a card does. Returns what to say about it; false when the players must finish it by hand. Cards that leave a
-- choice about dice take the best one: the table says what it did, and the counters can be corrected.
local aplicar
local EFECTO = {
  [1] = function(s, seat, mas) -- Escudo Pesado: a die of another player
    local alto = 0
    for _, o in ipairs(combatientes(s)) do if o ~= seat then alto = math.max(alto, 0, unpack(s.dados[o])) end end
    mas(alto)
  end,
  [2] = function(s, seat, mas) -- Ruleta Maligna: every die in play
    local t = 0
    for _, o in ipairs(combatientes(s)) do for _, v in ipairs(s.dados[o]) do t = t + (v % 2 == 1 and 3 or 1) end end
    mas(t)
  end,
  [3] = function(s, seat) -- Comodín
    local d, nuevo = copia(s.dados[seat]), tirarPara(seat, 1)[1]
    d[#d + 1] = nuevo
    cambiarDados(s, seat, d)
    return 'su dado adicional muestra ' .. nuevo
  end,
  [4] = function(s, seat, mas) mas(math.max(0, unpack(s.dados[seat]))) end, -- Doble Espada
  [5] = function(s, seat) return relanzar(s, masDados(s, enfrente(s, seat))) end, -- Sello Maligno
  [6] = function(s, seat, mas) -- Corona de Arturo
    local falta = totalDe(enfrente(s, seat)) - totalDe(aliados(s, seat))
    mas(falta > 0 and falta + 1 or 0)
  end,
  [7] = function(s, seat) -- Escudo Mágico
    s.pelea.anula = seat
    return 'anula la próxima carta del rival'
  end,
  [11] = function(s, seat) -- Doble Filo
    local op = {}
    for i, mio in ipairs(s.dados[seat]) do
      for _, o in ipairs(enfrente(s, seat)) do
        for j, suyo in ipairs(s.dados[o]) do
          local a, b = copia(s.dados[seat]), copia(s.dados[o])
          a[i], b[j] = suyo, mio
          op[#op + 1] = { { seat, a }, { o, b } }
        end
      end
    end
    return mejorCambio(s, seat, op)
  end,
  [12] = function(s, seat) -- Hacha de Batalla
    local op = {}
    for i in ipairs(s.dados[seat]) do
      for j, v in ipairs(s.dados[seat]) do
        if i ~= j then local a = copia(s.dados[seat]) a[i] = v op[#op + 1] = { { seat, a } } end
      end
    end
    return mejorCambio(s, seat, op)
  end,
  [13] = function(s, seat) addR(seat, 'repite', 2) return 'puede repetir 2 dados' end, -- Resorte
  [14] = function(s, seat) -- Afilador
    local op = {}
    for i, v in ipairs(s.dados[seat]) do local a = copia(s.dados[seat]) a[i] = math.min(6, v + 3) op[#op + 1] = { { seat, a } } end
    return mejorCambio(s, seat, op)
  end,
  [15] = function(s, seat, mas, nivel) -- Pergamino Oscuro
    local n = nivel < 3 and alAzarDeMazo('equipo')
    return n and 'saca ' .. EQ[n].nombre .. ' del mazo: ' .. aplicar(s, seat, n, nivel + 1) or 'el mazo está vacío'
  end,
  [16] = function(s, seat, mas) -- Varita Mágica
    local mio, hay = R(seat, 'mana'), false
    for _, o in ipairs(enfrente(s, seat)) do if R(o, 'mana') > mio then hay = true end end
    mas(hay and 3 or 0)
  end,
  [17] = function(s, seat, mas, nivel) -- Espejo de Bolsillo
    local mejor
    for _, j in ipairs(s.pelea.jugadas) do if j.n ~= 17 and (not mejor or movio(j, j.seat) > movio(mejor, mejor.seat)) then mejor = j end end
    if not mejor or nivel >= 3 then return 'no hay nada que copiar' end
    return 'copia ' .. EQ[mejor.n].nombre .. ': ' .. aplicar(s, seat, mejor.n, nivel + 1)
  end,
  [18] = function(s, seat, mas) -- Botas Ligeras
    local t = 0
    for _, o in ipairs(combatientes(s)) do if o ~= seat then t = t + #s.dados[o] end end
    mas(t)
  end,
  [19] = function(s, seat, mas) -- Daga Hechizada
    local t = 0
    for _, o in ipairs(combatientes(s)) do for _, v in ipairs(s.dados[o]) do t = t + v % 2 end end
    mas(t)
  end,
  [21] = function(s) -- Reloj de Arena
    local t = {}
    for _, o in ipairs(combatientes(s)) do t[#t + 1] = relanzar(s, o) end
    return table.concat(t, '; ')
  end,
  [23] = function(s, seat) -- Normalizador
    local op = {}
    for i in ipairs(s.dados[seat]) do
      for _, o in ipairs(enfrente(s, seat)) do
        for j in ipairs(s.dados[o]) do
          local a, b = copia(s.dados[seat]), copia(s.dados[o])
          a[i], b[j] = 3, 3
          op[#op + 1] = { { seat, a }, { o, b } }
        end
      end
    end
    return mejorCambio(s, seat, op)
  end,
  [24] = function(s, seat) addR(seat, 'repite', 2) return 'puede repetir 1 dado hasta 2 veces' end, -- Caja Sorpresa
  [26] = function(s, seat, mas) mas(s.pelea.usadas[seat] or 0) end, -- Daga
  [27] = function(s, seat, mas, nivel) -- Capa del Rey Demonio
    for _, o in ipairs(enfrente(s, seat)) do
      local n = nivel < 3 and alAzarDeMano(s, o)
      if n then
        bloquear(s, o, n)
        return 'le quita ' .. EQ[n].nombre .. ' a ' .. nombre(o) .. ' por este combate: ' .. aplicar(s, seat, n, nivel + 1)
      end
    end
    return 'no hay nada que tomar'
  end,
  [28] = function(s, seat, mas) -- Escudo de Cuero
    local t = 0
    for _, o in ipairs(enfrente(s, seat)) do t = math.max(t, s.pelea.usadas[o] or 0) end
    mas(t)
  end,
  [29] = function(s, seat) -- Caña de Pescar
    local mejor
    for _, j in ipairs(s.pelea.jugadas) do
      if not j.nula and contiene(enfrente(s, seat), j.seat) and (not mejor or movio(j, j.seat) > movio(mejor, mejor.seat)) then mejor = j end
    end
    if not mejor then return 'no hay nada que anular' end
    for o in pairs(mejor.dif) do addR(o, 'total', -movio(mejor, o)) end
    mejor.nula = true
    return 'anula ' .. EQ[mejor.n].nombre .. ' de ' .. nombre(mejor.seat)
  end,
  [31] = function(s, seat, mas) mas(-2) end, -- Plaga
  [32] = function(s, seat) -- Armadura de Arturo
    for _, j in ipairs(s.pelea.jugadas) do
      if not j.nula then
        for o in pairs(j.dif) do addR(o, 'total', -movio(j, o)) end
        j.nula = true
      end
    end
    return 'anula todos los equipamientos jugados; ' .. relanzar(s, masDados(s, enfrente(s, seat)))
  end,
  [34] = function(s, seat, mas) mas(#s.pelea.jugadas) end, -- Espada de Sigurd
  [35] = function(s, seat, mas) mas(s.pelea.cambio and 3 or 0) end, -- Trampa para Osos
  [36] = function(s, seat) -- Daga Envenenada
    s.pelea.daga[seat] = (s.pelea.daga[seat] or 0) + 1
    return '+1 por cada equipamiento que juegue el rival desde ahora'
  end,
  [38] = function(s, seat, mas) -- Escama Antigua
    local hay = false
    for _, o in ipairs(enfrente(s, seat)) do if contiene(s.dados[o], 6) then hay = true end end
    mas(hay and 3 or 0)
  end,
  [40] = function() return false end, -- Ojo del Dragón: looking and choosing is for the players
  [41] = function(s, seat) -- Candado Rúnico
    for _, o in ipairs(enfrente(s, seat)) do
      local n = alAzarDeMano(s, o)
      if n then bloquear(s, o, n) return nombre(o) .. ' no puede usar ' .. EQ[n].nombre .. ' en este combate' end
    end
    return 'no hay nada que bloquear'
  end,
  [42] = function(s, seat, mas) s.pelea.rota[seat] = true mas(4) end, -- Armadura Rota
}

aplicar = function(s, seat, n, nivel)
  local antes, dado = {}, nil
  for _, o in ipairs(combatientes(s)) do antes[o] = R(o, 'total') end
  local function mas(v) dado = v addR(seat, 'total', v) end
  local dicho
  local anula = s.pelea.anula
  if anula and contiene(enfrente(s, seat), anula) then
    s.pelea.anula = nil
    dicho = 'el Escudo Mágico de ' .. nombre(anula) .. ' la anula'
  elseif FIJO[n] and n ~= 42 then mas(FIJO[n])
  elseif EFECTO[n] then dicho = EFECTO[n](s, seat, mas, nivel or 1)
  else mas(bonoPorDados(n, s.dados[seat]) or 0) end
  if dado then dicho = (dado >= 0 and '+' or '') .. dado end
  if dicho == false then dicho = EQ[n].texto .. ' Hacedlo a mano.' end
  local dif = {}
  for _, o in ipairs(combatientes(s)) do local d = R(o, 'total') - antes[o] if d ~= 0 then dif[o] = tostring(d) end end
  s.pelea.jugadas[#s.pelea.jugadas + 1] = { seat = seat, n = n, dif = dif }
  return dicho or ''
end

local function empezarPelea(s)
  s.dados = {}
  s.pelea = { jugadas = {}, usadas = {}, bloq = {}, daga = {}, rota = {} }
end
-- How many dice a player throws, with what the events left them: beer for everyone (hunt), a poisoned arrow.
local function cuantos(s, seat, n, caza)
  if caza and s.cerveza then n = n + 1 end
  if s.flecha and s.flecha[seat] then
    n = math.max(1, n - 1)
    s.flecha[seat] = nil
    log('Flecha Envenenada: ' .. nombre(seat) .. ' lanza 1 dado menos.')
  end
  return n
end

-- Skull borrows a random card from the discard pile; devolver() takes it back at the end.
local function prestarASkull(seat)
  if pjDe(seat) ~= 'skull' then return end
  local n, id = alAzarDeMazo('equipo_descarte')
  if not n then return end
  local p = getObjectFromGUID(HAND[seat]).getPosition()
  local o = getObjectFromGUID('equipo_descarte').takeObject({ guid = id, position = { x = p.x, y = 1.1, z = p.z } })
  if o then
    o.addTag('prestada')
    log('Skull toma ' .. EQ[n].nombre .. ' del descarte para este combate.')
  end
end
function devolver(ctx)
  for _, o in ipairs(getObjectsWithTag('prestada')) do
    o.removeTag('prestada')
    getObjectFromGUID('equipo_descarte').putObject(o)
  end
end

function usar_equipo(ctx)
  local s, seat, n = st(), ctx.actor, eqNum(ctx.params.carta)
  if not s.pelea then return 'Los equipamientos se juegan durante un combate.' end
  local e, c, usadas = EQ[n], s.caza, s.pelea.usadas[seat] or 0
  if c then
    local soy = seat == c.m
    if c.mon == 8 then return 'La Bruja: nadie puede usar equipamiento.' end
    if soy and c.mon == 6 then return 'El Troll no puede usar equipamiento.' end
    if not soy and c.mon == 19 then return 'El Dragón Terrestre: sus rivales no pueden usar equipamiento.' end
    if soy and usadas >= #c.riv then return 'El monstruo puede usar 1 equipamiento por rival: ya no te quedan.' end
    if not soy and c.mon == 11 and usadas >= 1 then return 'Basilisco de Fuego: cada rival puede usar máximo 1 equipamiento.' end
  end
  if s.pelea.rota[seat] then return 'La Armadura Rota no te deja usar más cartas en este combate.' end
  if n == 42 and usadas > 0 then return 'La Armadura Rota solo sirve si no has usado otra carta en este combate.' end
  if libres(s, seat, n) <= 0 then
    if c and c.mon == 14 then return 'El Dullahan no deja usar tu equipamiento de mayor maná.' end
    return 'Esa carta está bloqueada en este combate.'
  end
  local mio, suyo = totalDe(aliados(s, seat)), totalDe(enfrente(s, seat))
  if mio > suyo or (c and seat == c.m and mio == suyo) then return 'Vas ganando: espera a que responda el otro bando.' end
  if R(seat, 'mana') < e.mana then return 'No tienes maná suficiente: necesitas ' .. e.mana .. ' y tienes ' .. R(seat, 'mana') .. '.' end
  addR(seat, 'mana', -e.mana)
  local dicho = aplicar(s, seat, n, 1)
  s.pelea.usadas[seat] = usadas + 1
  log(nombre(seat) .. ' juega ' .. e.nombre .. (e.mana > 0 and ' (' .. e.mana .. ' de maná)' or '') .. ': ' .. dicho .. '.')
  for _, o in ipairs(enfrente(s, seat)) do
    if s.pelea.daga[o] then addR(o, 'total', s.pelea.daga[o]) log('Daga Envenenada: +' .. s.pelea.daga[o] .. ' para ' .. nombre(o) .. '.') end
  end
  if c and c.mon == 13 and seat ~= c.m then addR(c.m, 'total', 2) log('Musgo Viviente: +2 para el monstruo.') end
  save(s)
  mostrarPelea(s)
  recalcular()
end

-- Baltazar once per fight, Resorte and Caja Sorpresa: the resource 'repite' counts what is left.
function repetir_dado(ctx)
  local s, seat, v = st(), ctx.actor, numero(ctx.params.dado)
  local d = copia(s.dados[seat] or {})
  for i, x in ipairs(d) do
    if x == v then
      d[i] = tirarPara(seat, 1)[1]
      cambiarDados(s, seat, d)
      addR(seat, 'repite', -1)
      save(s)
      log(nombre(seat) .. ' repite un ' .. v .. ' y saca ' .. d[i] .. ' (total ' .. R(seat, 'total') .. ').')
      mostrarPelea(s)
      recalcular()
      return
    end
  end
  return 'Ninguno de tus dados muestra ' .. v .. '.'
end

function dado_extra(ctx)
  local s, seat, a = st(), ctx.actor, ctx.args
  if not s.caza then return 'Solo sirve en la caza.' end
  if a.solo and (seat == s.caza.m or #s.caza.riv > 1) then return a.por .. ' solo sirve si peleas solo contra el monstruo.' end
  if a.oro then
    if R(seat, 'oro') < a.oro then return 'Cuesta ' .. a.oro .. ' de oro.' end
    addR(seat, 'oro', -a.oro)
  end
  local d = copia(s.dados[seat])
  -- Against the Gigante de Hielo every die a rival adds starts at 1 as well.
  d[#d + 1] = (s.caza.mon == 17 and seat ~= s.caza.m) and 1 or tirarPara(seat, 1)[1]
  cambiarDados(s, seat, d)
  save(s)
  log(a.por .. ': ' .. nombre(seat) .. ' lanza 1 dado más y saca ' .. d[#d] .. '.')
  mostrarPelea(s)
  recalcular()
end

-- Setup and the start of a turn -----------------------------------------------------

function preparar(ctx)
  local s, usados, js = { pj = {}, elec = {}, dados = {} }, {}, jugadores()
  setV('jugadores', #js)
  for _, seat in ipairs(js) do
    for _, id in ipairs(idsEnZona(PJZONE[seat], '^pj_')) do s.pj[seat] = id:match('^pj_(.+)$') end
    local pj = s.pj[seat]
    if pj then
      usados[pj] = true
      setR(seat, 'mana_max', PJ[pj].mana)
      setR(seat, 'espacios', PJ[pj].espacios)
      setR(seat, 'oro', 8)
      setR(seat, 'total', 0)
    end
  end
  save(s)
  for _, seat in ipairs(js) do
    local pj = s.pj[seat]
    if pj then
      moverFicha(seat)
      log(nombre(seat) .. ' (' .. PJ[pj].clase .. ') se sienta en el asiento ' .. SEAT_N[seat] .. ': ' .. PJ[pj].pasiva)
    end
  end
  -- Always a plain day first, and each character's 2 starting objects.
  local dias = getObjectFromGUID('dianoche')
  local normal = dias.takeObject({ guid = 'dn_dia_normal_1', position = { x = 0, y = 1.4, z = 0 } })
  if normal then dias.putObject(normal) end
  for _, seat in ipairs(js) do
    local p = getObjectFromGUID(HAND[seat]).getPosition()
    for k = 1, 2 do
      if s.pj[seat] then
        local o = getObjectFromGUID('objetos').takeObject({ guid = 'ob_' .. INICIAL[s.pj[seat]] .. '_' .. k, position = { x = p.x + (k - 1.5) * 0.1, y = 1.1, z = p.z } })
        if o and o.is_face_down then o.flip() end
      end
    end
  end
  for pj in pairs(PJ) do
    local f = not usados[pj] and getObjectFromGUID('ficha_' .. pj)
    if f then f.destruct() end
  end
  moverToken()
  figura(false)
  log('Empieza la partida con ' .. #js .. ' jugadores. Cada uno tiene 8 de oro y sus 2 objetos iniciales. El token es para ' .. nombre(Game.getCurrentSeat()) .. '.')
  log('Cada día uno de vosotros será el monstruo en secreto. Solo tú lees tu ficha de rol: no la enseñes.')
end

local base_amanecer = amanecer
function amanecer(ctx)
  base_amanecer(ctx)
  local s, dia, carta = st(), V('fase') == 'dia', V('carta')
  s.caza, s.pelea, s.ring_hecho = nil, nil, {}
  for _, seat in ipairs(SEATS) do
    setR(seat, 'accion', 1)
    setR(seat, 'eventos', 0)
    setR(seat, 'repite', 0)
  end
  setV('espera', '')
  setV('hay_monstruo', 0)
  setV('monstruo_id', 0)
  setV('monstruo_txt', '')
  setV('ofertas', 0)
  for _, seat in ipairs(jugadores()) do Game.setRole(seat, 'aventurero', false) end
  if dia then
    if s.maestro then setR(s.maestro, 'maestro', 1) s.maestro = nil end
    if s.acusa then s.acusa.hoy = true end
    if V('mision') ~= '' then
      for _, t in ipairs(DAY_TILES) do setV('ok_' .. t, t == V('mision') and 1 or 0) end
      log('Misión del Gremio: hoy todos deben ir a ' .. TILE_LABEL[V('mision')] .. '.')
      setV('mision', '')
    end
  else
    if carta == 'mercado_nocturno' then setV('ok_tienda', 1) end
    if carta == 'noche_tranquila' then setV('ok_ring', 0) end
    for _, seat in ipairs(jugadores()) do
      if pjDe(seat) == 'skull' then recuperarMana(seat, 2) log('Skull recupera 2 de maná.') end
    end
  end
  save(s)
end

function revelar_monstruo(ctx)
  local id, carta = cartaMonstruo()
  if not id then return end
  local m, s = MON[id], st()
  carta.setScale({ x = MONSTER_SCALE, y = 1, z = MONSTER_SCALE })
  if s.ultimo_tier and s.ultimo_tier ~= m.tier then
    log('Llegan los monstruos de categoría ' .. TIER_LABEL[m.tier] .. ': todos cogen 1 gema de maná del banco (+1 de maná máximo).')
  end
  s.ultimo_tier = m.tier
  save(s)
  local f = m.fuerza + (V('carta') == 'legendario' and LEGENDARIO or 0)
  local doble = V('carta') == 'legendario' or V('carta') == 'caza'
  local txt = m.nombre .. ' · Fuerza +' .. f .. ' por rival' .. (m.efecto ~= '' and ' · ' .. m.efecto or '') .. ' Recompensa: ' .. m.rec .. (doble and ' (¡doble!)' or '') .. '.'
  log('Monstruo ' .. V('monstruos_revelados') .. ' de 10: ' .. txt)
  if V('carta') == 'calma' then
    setV('monstruo_txt', 'Hoy nadie es monstruo.')
    log('Día en Calma: hoy nadie es monstruo y la carta se descarta.')
    local o = oculto()
    o.forzado = nil
    ocultar(o)
    return
  end
  setV('monstruo_id', id)
  setV('monstruo_txt', txt)
  if s.migajas then
    log('Rastro de Migajas: hoy el monstruo es ' .. nombre(s.migajas) .. ', y todos lo saben.')
    s.migajas = nil
    save(s)
  end
end

-- One monster, at random, three times likelier for whoever has not been it yet; an event can choose it beforehand.
-- Everybody is told their role, so nobody can tell anything from who got a message.
function repartir_roles(ctx)
  local o, js = oculto(), jugadores()
  local fue, elegido = o.fue or {}, o.forzado
  if not elegido then
    local bolsa = {}
    for _, seat in ipairs(js) do for _ = 1, fue[seat] and 1 or 3 do bolsa[#bolsa + 1] = seat end end
    elegido = bolsa[azar(#bolsa)]
  end
  fue[elegido] = true
  ocultar({ fue = fue })
  for _, seat in ipairs(js) do Game.setRole(seat, seat == elegido and 'monstruo' or 'aventurero', true) end
  setV('hay_monstruo', 1)
  log('Las fichas de rol están repartidas. Mira la tuya en secreto.')
end

-- Choosing a space --------------------------------------------------------------------

local function irA(seat, tile, quieta)
  local s = st()
  s.elec[seat] = tile
  save(s)
  setR(seat, 'pos', TILE_CODE[tile])
  if not quieta then moverFicha(seat, tile) end
end
-- What a player may do in their space: only the events need counting, the rest is read from where they stand.
local function abrir(seat)
  local t = st().elec[seat]
  local evento = R(seat, 'accion') == 1 and (t == 'evento_dia' or t == 'evento_noche')
  setR(seat, 'eventos', evento and (V('carta') == 'doble_evento' and 2 or 1) or 0)
end

-- A token dropped on a space: a choice while choosing; after the reveal, a move (Portal de Bolsillo, Cueva del Anciano).
function colocar(ctx)
  local ficha, tile, fase = tostring(ctx.it or ''), ctx.args.casilla, Game.getPhase()
  if not ficha:match('^ficha_') then return end
  local dueno
  for seat, pj in pairs(st().pj or {}) do if 'ficha_' .. pj == ficha then dueno = seat end end
  if not dueno then return end
  if V('ok_' .. tile) ~= 1 then
    for _, arco in ipairs(ARCS) do
      if arco[1] == tile then tile = arco[2] elseif arco[2] == tile then tile = arco[1] end
    end
  end
  local deNoche = fase == 'resolver' and V('fase') == 'noche' and V('duelo_txt') == '-'
  if fase ~= 'elegir' and fase ~= 'cambios' and not deNoche then return end
  if V('ok_' .. tile) ~= 1 then
    log(nombre(dueno) .. ' dejó su ficha en una casilla que hoy no se puede elegir.')
    return
  end
  if fase == 'elegir' then return elegir({ actor = dueno, params = { casilla = tile }, quieta = true }) end
  if st().elec[dueno] == tile then return end
  irA(dueno, tile, true)
  if deNoche then abrir(dueno) end
  log(nombre(dueno) .. ' pasa a ' .. TILE_LABEL[tile] .. '.')
end

local QUE_HACE = { trabajo = 'coge 5 de oro', descanso = 'recupera todo su maná', tienda = 'compra', evento_dia = 'roba un evento', evento_noche = 'roba un evento', ring = 'pelea' }
local function abrirCasillas()
  local s, partes = st(), {}
  for _, seat in ipairs(orden()) do
    abrir(seat)
    local t = s.elec[seat]
    partes[#partes + 1] = nombre(seat) .. ': ' .. (R(seat, 'accion') == 0 and 'pierde su acción' or t and TILE_LABEL[t] .. ' (' .. QUE_HACE[t] .. ')' or 'sin casilla')
  end
  log('En orden de turno · ' .. table.concat(partes, ' · ') .. '.')
end

function revelar(ctx)
  local s, partes = st(), {}
  for _, seat in ipairs(orden()) do partes[#partes + 1] = nombre(seat) .. ': ' .. (s.elec[seat] and TILE_LABEL[s.elec[seat]] or 'sin casilla') end
  log('Casillas · ' .. table.concat(partes, ' · ') .. '.')
  setV('elec_txt', '')
  if V('fase') == 'dia' then
    setV('elec_txt', 'Tras revelar: usad ahora Portal, Cuervo y los poderes del monstruo. Después, «Empezar la caza».')
    return
  end
  abrirCasillas()
  local en, m = {}, ringMult()
  for _, seat in ipairs(orden()) do if s.elec[seat] == 'ring' then en[#en + 1] = seat end end
  if #en == 1 then log('Ring: ' .. nombre(en[1]) .. ' está solo y coge ' .. RING.solo * m .. ' de oro del banco.') end
  if #en < 2 then return end
  local parejas = {}
  for i = 1, #en - 1, 2 do parejas[#parejas + 1] = nombre(en[i]) .. ' contra ' .. nombre(en[i + 1]) end
  local txt = 'Ring: ' .. table.concat(parejas, ' · ') .. '.'
  if #en % 2 == 1 then
    setR(en[#en], 'eventos', 1)
    txt = txt .. ' ' .. nombre(en[#en]) .. ' se queda sin rival y roba un evento de noche.'
  end
  log(txt .. ' Cada duelo paga ' .. RING.entrar * m .. ' de oro a cada uno y ' .. RING.ganar * m .. ' más a quien gane.')
end

function mimico(ctx)
  local seat, tile = ctx.actor, ctx.params.casilla
  if st().elec[seat] == tile then return 'Ya estás en esa casilla.' end
  irA(seat, tile)
  log('El Mímico se mueve: ' .. nombre(seat) .. ' pasa a ' .. TILE_LABEL[tile] .. '.')
end
function sirena(ctx)
  local tile, quien = st().elec[ctx.actor], ctx.params.jugador
  if not tile then return 'No tienes casilla.' end
  if not activo(quien) then return 'Ese asiento no juega.' end
  if st().elec[quien] == tile then return 'Ya está en tu casilla.' end
  irA(quien, tile)
  log('El canto de la Sirena arrastra a ' .. nombre(quien) .. ' a ' .. TILE_LABEL[tile] .. '.')
end

-- The hunt ----------------------------------------------------------------------------

local function lanzarCaza(s)
  local c = s.caza
  local m, n = c.mon, #c.riv
  empezarPelea(s)
  setV('espera', '')
  setV('combate', 1)
  for _, seat in ipairs(combatientes(s)) do setR(seat, 'lucha', 1) setR(seat, 'repite', pjDe(seat) == 'baltazar' and 1 or 0) end

  local d = tirarPara(c.m, cuantos(s, c.m, n * (m == 18 and 4 or m == 19 and 1 or 2), true))
  if m == 10 then
    local i = 1
    while i <= #d and #d < 30 do
      if d[i] == 6 then d[#d + 1] = tirarPara(c.m, 1)[1] end
      i = i + 1
    end
  end
  s.dados[c.m] = d
  local fuerza = (MON[m].fuerza + (V('carta') == 'legendario' and LEGENDARIO or 0)) * n
  setR(c.m, 'total', suma(d) + fuerza)
  log(MON[m].nombre .. ' (' .. nombre(c.m) .. '): ' .. txtDados(d) .. (fuerza > 0 and ', y +' .. fuerza .. ' de Fuerza: ' .. suma(d) + fuerza or '') .. '.')

  for _, seat in ipairs(c.riv) do
    local cuantosDados = cuantos(s, seat, 2, true)
    if m == 17 then
      d = {}
      for i = 1, cuantosDados do d[i] = 1 end
    else d = tirarPara(seat, cuantosDados) end
    if m == 2 then
      local alto = 1
      for i, v in ipairs(d) do if v > d[alto] then alto = i end end
      local antes = d[alto]
      d[alto] = tirarPara(seat, 1)[1]
      log('Diablillo: ' .. nombre(seat) .. ' repite su ' .. antes .. ' y saca ' .. d[alto] .. '.')
    end
    s.dados[seat] = d
    setR(seat, 'total', valor(s, seat, d))
    log(nombre(seat) .. ': ' .. table.concat(d, ' + ') .. ' = ' .. valor(s, seat, d) .. (valor(s, seat, d) ~= suma(d) and ' (' .. MON[m].nombre .. ')' or '') .. '.')
  end
  s.cerveza = nil

  -- Skull's loan comes first, so the Sombra and the Dullahan see it too.
  for _, seat in ipairs(combatientes(s)) do
    if not (m == 8 or (m == 6 and seat == c.m) or (m == 19 and seat ~= c.m)) then prestarASkull(seat) end
  end
  if m == 14 then
    for _, seat in ipairs(c.riv) do
      local alto, max = nil, -1
      for _, n2 in ipairs(equipoEnMano(seat)) do if EQ[n2].mana > max then alto, max = n2, EQ[n2].mana end end
      if alto then bloquear(s, seat, alto) end
    end
    log('Dullahan: nadie puede usar su equipamiento de mayor maná.')
  end
  if m == 7 then
    for _, seat in ipairs(c.riv) do
      local x = alAzarDeMano(s, seat)
      if x then
        bloquear(s, seat, x)
        log('La Sombra usa ' .. EQ[x].nombre .. ', de ' .. nombre(seat) .. ': ' .. aplicar(s, c.m, x, 1) .. '.')
      end
    end
  end
  if m == 15 then
    for _ = 1, 2 * n do
      local x = alAzarDeMazo('equipo_descarte')
      if x then log('El Rey Nigromante usa ' .. EQ[x].nombre .. ', del descarte: ' .. aplicar(s, c.m, x, 1) .. '.') end
    end
  end
  save(s)
  figura(true)
  mostrarPelea(s)
  playSound('drum')
  recalcular()
  log('El bando que va perdiendo puede jugar equipamiento; alternad hasta que nadie siga y pulsad «Terminar la pelea». El monstruo gana los empates.')
end

-- Runs when the token holder starts the hunt. If the monster met nobody, nobody learns who it was.
function caza(ctx)
  if V('fase') ~= 'dia' then return end
  setV('elec_txt', '')
  local s, id, m = st(), monstruoActivo(), monstruoDeHoy()
  if not m or not id then return abrirCasillas() end
  local riv = {}
  for _, seat in ipairs(orden()) do
    if seat ~= m and (id == 20 or (s.elec[seat] and s.elec[seat] == s.elec[m])) then riv[#riv + 1] = seat end
  end
  if #riv == 0 then
    log('El monstruo no encontró a nadie. Nadie sabe quién era.')
    return abrirCasillas()
  end
  s.caza = { m = m, mon = id, riv = riv }
  save(s)
  playSound('sting')
  log('¡' .. nombre(m) .. ' es el monstruo! ' .. MON[id].nombre .. ' caza a ' .. nombres(riv) .. (id == 20 and ', estén donde estén' or ' en ' .. TILE_LABEL[s.elec[m]]) .. '.')
  if id == 16 and #riv > 1 then
    setV('espera', 'polilla')
    setV('batalla_txt', 'La Polilla Gigante (' .. nombre(m) .. ') elige a quién hipnotiza.')
    return
  end
  lanzarCaza(s)
end

function hipnotizar(ctx)
  local s, quien = st(), ctx.params.jugador
  if not contiene(s.caza.riv, quien) then return 'Solo puedes hipnotizar a uno de tus rivales.' end
  local riv = {}
  for _, seat in ipairs(s.caza.riv) do if seat ~= quien then riv[#riv + 1] = seat end end
  s.caza.riv, s.caza.hip = riv, quien
  log('La Polilla hipnotiza a ' .. nombre(quien) .. ': no pelea y comparte su suerte.')
  lanzarCaza(s)
end

function resolver_caza(ctx)
  local s = st()
  local c = s.caza
  local tm, tr = R(c.m, 'total'), totalDe(c.riv)
  if tm < tr and c.mon == 5 and not c.relanzo then
    c.relanzo = true
    local d = tirarPara(c.m, #s.dados[c.m])
    log('El Esqueleto Guerrero se levanta y relanza: ' .. txtDados(d) .. (suma(d) > suma(s.dados[c.m]) and '.' or '. Se queda con los dados de antes.'))
    if suma(d) > suma(s.dados[c.m]) then cambiarDados(s, c.m, d) end
    save(s)
    mostrarPelea(s)
    recalcular()
    if R(c.m, 'total') >= tr then
      log('Ahora van perdiendo los rivales: pueden seguir jugando equipamiento.')
      return
    end
    tm = R(c.m, 'total')
  end

  local mon, ganaM = MON[c.mon], tm >= tr
  local conM = { c.m }
  if c.hip then conM[2] = c.hip end
  local ganan, pierden = ganaM and conM or c.riv, ganaM and c.riv or conM
  log((ganaM and '¡Gana el monstruo' or '¡Ganan los rivales') .. ', ' .. math.max(tm, tr) .. ' contra ' .. math.min(tm, tr) .. '! ' .. nombres(ganan) .. ': ' .. mon.rec
    .. ((V('carta') == 'legendario' or V('carta') == 'caza') and ' (¡doble!)' or '') .. '.')
  local mult = (V('carta') == 'legendario' or V('carta') == 'caza') and 2 or 1
  for _, seat in ipairs(SEATS) do setR(seat, 'premio_eq', 0) end
  for _, seat in ipairs(ganan) do
    if mon.oro > 0 then addR(seat, 'oro', mon.oro * mult) end
    if mon.mana > 0 then addR(seat, 'mana_max', mon.mana * mult) end
    setR(seat, 'premio_eq', math.min(6, mon.eq * mult))
    if c.mon == 9 then
      local x = suma(tirarPara(seat, mult))
      addR(seat, 'oro', x)
      log('Hongo Alien: ' .. nombre(seat) .. ' saca ' .. x .. ' de oro.')
    end
    if c.mon == 20 then addR(seat, 'premio_rey', mult) end
    if pjDe(seat) == 'nyra' and seat ~= c.hip then
      addR(seat, 'oro', NYRA_BOTIN)
      log('Nyra cobra su botín: +' .. NYRA_BOTIN .. ' de oro del banco.')
    end
  end
  for _, seat in ipairs(pierden) do setR(seat, 'accion', 0) end
  for _, seat in ipairs(combatientes(s)) do
    for _, o in ipairs(enZona(ARENA_ZONE[seat])) do
      if o.getName() == EQ[31].nombre then
        log('La Plaga de ' .. nombre(seat) .. ' pasa ' .. (seat == c.m and 'al rival que elija' or 'al monstruo') .. ': dásela con la mano.')
      end
    end
  end
  s.caza, s.pelea = nil, nil
  save(s)
  for _, seat in ipairs(SEATS) do setR(seat, 'lucha', 0) setR(seat, 'repite', 0) end
  setV('combate', 0)
  sueltos(0)
  recogerDados()
  figura(false)
  setV('batalla_txt', '')
  abrirCasillas()
end

function elegir_premio(ctx)
  local seat, p = ctx.actor, ctx.params.premio
  for _, o in ipairs(SEATS) do setR(o, 'premio_eq', 0) end
  addR(seat, 'premio_rey', -1)
  if p == 'mana' then addR(seat, 'mana_max', 1) elseif p == 'oro' then addR(seat, 'oro', 30) else setR(seat, 'premio_eq', 3) end
  log('Rey de los Cielos: ' .. nombre(seat) .. ' elige ' .. ({ mana = '1 de maná máximo', equipo = '3 equipamientos', oro = '30 de oro' })[p] .. '.')
end

-- Shop ----------------------------------------------------------------------------------

function comprar(ctx)
  local seat, e = ctx.actor, EQ[eqNum(ctx.params.carta)]
  local precio = e.precio
  if V('carta') == 'mercado_negro' then precio = math.floor(precio / 2) end
  if V('ofertas') == 1 then precio = math.floor(precio / 2) end
  if pjDe(seat) == 'remi' then precio = math.max(0, precio - 2) end
  if R(seat, 'oro') < precio then return 'No tienes oro suficiente: cuesta ' .. precio .. '.' end
  if contarEquipo(seat) >= R(seat, 'espacios') then return 'Inventario lleno: vende o descarta un equipamiento antes de comprar.' end
  addR(seat, 'oro', -precio)
  log(nombre(seat) .. ' compra ' .. e.nombre .. ' por ' .. precio .. ' de oro.')
end

-- Events ----------------------------------------------------------------------------------
-- The table shows the card and the players read it out and do it. It only takes part where they could not do it
-- themselves: what touches the hidden roles, the dice of a later fight or a price.

local EVENTO = {
  evd_1 = function(s, seat) s.maestro = seat end,
  evd_3 = function(s, seat) setR(seat, 'convoca', 1) end,
  evd_7 = function(s, seat) s.flecha = s.flecha or {} s.flecha[seat] = true end,
  evd_10 = function(s, seat) setR(seat, 'acusa', 1) end,
  evd_16 = function() setV('ofertas', 1) end,
  evd_18 = function(s, seat)
    local d = tirarPara(seat, 1)[1]
    if d >= 4 then
      addR(seat, 'oro', OFERTA_MIGAJAS)
      log('Rastro de Migajas: ' .. nombre(seat) .. ' saca ' .. d .. ' y encuentra ' .. OFERTA_MIGAJAS .. ' de oro.')
    else
      s.migajas = seat
      local o = oculto()
      o.forzado = seat
      ocultar(o)
      log('Rastro de Migajas: ' .. nombre(seat) .. ' saca ' .. d .. '. El próximo día será el monstruo, y todos lo saben.')
    end
  end,
  evd_24 = function(s, seat) setR(seat, 'chisme', 1) end,
  evn_1 = function(s) s.cerveza = true end,
  evn_14 = function(s, seat) setR(seat, 'mision', 1) end,
  evn_23 = function(s, seat) s.revancha = seat end,
}
function evento(ctx)
  local s, seat = st(), ctx.actor
  addR(seat, 'eventos', -1)
  if V('ev_guarda') == 1 then log(nombre(seat) .. ' roba un evento y lo conserva: léelo en voz alta desde tu mano.') else log(nombre(seat) .. ' roba un evento: léelo en voz alta.') end
  if EVENTO[V('ev')] then EVENTO[V('ev')](s, seat) end
  save(s)
end

function mirar_rol(ctx)
  local quien = ctx.params.jugador
  if not activo(quien) then return 'Ese asiento no juega.' end
  setR(ctx.actor, 'maestro', 0)
  log('Presión del Maestro: ' .. nombre(ctx.actor) .. ' mira en secreto el rol de ' .. nombre(quien) .. '.')
  susurrar(nombre(quien) .. (esMonstruo(quien) and ' ES EL MONSTRUO de hoy.' or ' no es el monstruo de hoy.'))
end
function convocar(ctx)
  if not activo(ctx.params.jugador) then return 'Ese asiento no juega.' end
  setR(ctx.actor, 'convoca', 0)
  local o = oculto()
  o.forzado = ctx.params.jugador
  ocultar(o)
  -- A choice made in secret replaces a monster that everybody knew about.
  local s = st()
  s.migajas = nil
  save(s)
  log('Hechicero Convoca: ' .. nombre(ctx.actor) .. ' ya eligió en secreto al monstruo del próximo día.')
  susurrar('El próximo día el monstruo será ' .. nombre(ctx.params.jugador) .. '.')
end
function acusar(ctx)
  if not activo(ctx.params.jugador) then return 'Ese asiento no juega.' end
  setR(ctx.actor, 'acusa', 0)
  local s = st()
  s.acusa = { quien = ctx.actor, a = ctx.params.jugador }
  save(s)
  log('Visita al Gremio: ' .. nombre(ctx.actor) .. ' acusa a ' .. nombre(ctx.params.jugador) .. '. Si el próximo día es el monstruo, ' .. nombre(ctx.actor) .. ' gana ' .. ACUSACION .. ' de oro.')
end
function chisme(ctx)
  local quien = ctx.params.jugador
  if not activo(quien) then return 'Ese asiento no juega.' end
  setR(ctx.actor, 'chisme', 0)
  local lista = {}
  for _, n in ipairs(equipoEnMano(quien)) do lista[#lista + 1] = EQ[n].nombre end
  log('Chisme del Gremio: ' .. nombre(ctx.actor) .. ' mira en secreto la mano de ' .. nombre(quien) .. '.')
  susurrar(nombre(quien) .. ' tiene: ' .. (#lista > 0 and table.concat(lista, ', ') or 'nada de equipamiento') .. '.')
end
function mision(ctx)
  setR(ctx.actor, 'mision', 0)
  setV('mision', ctx.params.casilla)
  log('Misión del Gremio: el próximo día todos irán a ' .. TILE_LABEL[ctx.params.casilla] .. '.')
end

-- Duels -----------------------------------------------------------------------------------

function duelo(ctx)
  local s, a, b, motivo, carta = st(), ctx.actor, ctx.params.rival, ctx.params.motivo, V('carta')
  if not activo(b) then return 'Ese asiento no juega.' end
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
  empezarPelea(s)
  for _, seat in ipairs({ a, b }) do
    local n = cuantos(s, seat, 2, false)
    if s.revancha == seat then
      n = n + 1
      s.revancha = nil
      log('Revancha: ' .. nombre(seat) .. ' lanza 1 dado más.')
    end
    local d = dadosIniciales(seat, n)
    bonoRemi(seat, d)
    s.dados[seat] = d
    setR(seat, 'total', suma(d))
    setR(seat, 'lucha', 1)
    setR(seat, 'repite', pjDe(seat) == 'baltazar' and 1 or 0)
    log(nombre(seat) .. ': ' .. txtDados(d))
  end
  for _, seat in ipairs({ a, b }) do prestarASkull(seat) end
  save(s)
  mostrarPelea(s)
  log('¡Duelo en la arena (' .. MOTIVO[motivo] .. ')! Quien va perdiendo puede jugar equipamiento; alternad hasta que nadie responda y pulsad «Resolver el duelo».')
  recalcular()
end

function resolver_duelo(ctx)
  local s = st()
  local du = s.duelo
  local a, b = du.a, du.b
  local ta, tb = R(a, 'total'), R(b, 'total')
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
      log('Velada Estelar: ' .. nombre(gana) .. ' toma además 1 equipamiento al azar.')
    end
  end
  if pjDe(gana) == 'nyra' then
    addR(gana, 'oro', NYRA_BOTIN)
    log('Nyra cobra su botín: +' .. NYRA_BOTIN .. ' de oro del banco.')
  end
  for _, seat in ipairs({ a, b }) do
    for _, o in ipairs(enZona(ARENA_ZONE[seat])) do
      if o.getName() == EQ[31].nombre then log('La Plaga que jugó ' .. nombre(seat) .. ' pasa a la mano de su rival: dásela con la mano.') end
    end
  end
  s.duelo, s.pelea = nil, nil
  save(s)
  for _, seat in ipairs({ a, b }) do setR(seat, 'lucha', 0) setR(seat, 'repite', 0) end
  setV('duelo_txt', '-')
  setV('batalla_txt', '')
  sueltos(0)
  recogerDados()
  if du.motivo == 'torneo' then
    setR(pierde, 'vivo', 0)
    log(nombre(pierde) .. ' queda fuera del torneo.')
    campeon()
  end
end

-- End of the turn ----------------------------------------------------------------------------

local base_fin_turno = fin_turno
function fin_turno(ctx)
  local s = st()
  if s.acusa and s.acusa.hoy then
    local quien, a = s.acusa.quien, s.acusa.a
    if V('hay_monstruo') == 1 and esMonstruo(a) then
      addR(quien, 'oro', ACUSACION)
      log(nombre(a) .. ' confiesa: era el monstruo. ' .. nombre(quien) .. ' gana ' .. ACUSACION .. ' de oro.')
    else log(nombre(a) .. ' no era el monstruo: la acusación de ' .. nombre(quien) .. ' no vale nada.') end
    s.acusa = nil
    save(s)
  end
  for _, seat in ipairs(jugadores()) do setR(seat, 'premio_rey', 0) end
  base_fin_turno(ctx)
end

local base_inicio_torneo = inicio_torneo
function inicio_torneo(ctx)
  for _, seat in ipairs(jugadores()) do Game.setRole(seat, 'aventurero', false) end
  setV('hay_monstruo', 0)
  setV('monstruo_txt', '')
  base_inicio_torneo(ctx)
end
