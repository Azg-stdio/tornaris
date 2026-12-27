# Tornaris — Variante «3 arcos»

> **Estado:** variante de prueba. No sustituye a [`REGLAS_v3.md`](REGLAS_v3.md): todo lo que no aparece aquí se juega
> como en la v3. Mesa de Table World: `tableworld/tornaris_3arcos.json` («Tornaris 3 Arcos» en la lista de juegos).

## Qué cambia, en una frase

Sin Torre, sin Trabajo y sin ruleta: quien tiene el token anuncia a dónde va y los demás eligen en secreto.

## 1. El tablero

El tablero tiene **tres arcos** en vez de cuatro. La Torre y el Trabajo no existen, y la Tienda y el Ring comparten arco.

| Arco | Día | Noche |
|---|---|---|
| Izquierdo | **Mazmorra** | **Descanso** |
| Derecho | **Tienda** | **Ring** |
| Inferior | **Evento** | **Evento** |

No hay ruleta: ningún arco se bloquea al azar.

El tablero es `tableworld/assets/board_3arcos.png`, hecho con el arte sin texto de `assets/board-3arcos.png`. Los
nombres van como en el tablero base: letras blancas con un sol (día) o una luna (noche) detrás de la última, y un solo
**Evento** para sus dos casillas, con la luna en el lado de noche y el sol en el de día. La casilla de noche del arco
derecho se rotula **Ring**, su nombre en las reglas.

Cada mazo tiene su dorso con un icono: sol sobre luna (día y noche), espada (equipamiento), poción (objetos),
pergamino con sol o con luna (eventos de día y de noche) y calavera (monstruos).

## 2. Elegir casilla

1. Se revela la carta de día o noche. De día, también la tienda y el monstruo.
2. **Quien tiene el token anuncia su casilla en voz alta** y pone su ficha en ella. No puede cambiarla.
3. **Los demás eligen en secreto** y revelan a la vez.
4. Se resuelve en orden de turno, las mazmorras al final. El token pasa a la derecha.

La mazmorra se juega como en la v3: vida `N × jugadores en mesa` y cada combatiente recibe la recompensa completa.

## 3. El Ring

- Los que llegan al Ring se emparejan **en orden de turno** y cada pareja pelea un duelo. Cuatro jugadores son dos
  duelos; seis, tres.
- Si son impares, **el último en orden de turno se queda sin rival** y roba una carta de evento de noche.
- **Cada jugador pelea una sola vez por noche.**
- Cada uno de los que pelean gana **3 de oro**. El ganador de cada duelo gana **7 más**. Nadie paga ni pierde nada.
- Quien llega **solo** gana **5 de oro**.

## 4. Nyra

Al ganar un duelo contra un jugador gana **5 de oro del banco**. Ya no roba.

## 5. Cartas que cambian

Solo en esta variante. Las cartas físicas son las mismas: se leen así.

| Mazo | Carta v3 | En esta variante |
|---|---|---|
| Día | Torre en Disputa (1) | **Día sin Líder.** Hoy nadie anuncia: quien tiene el token también elige en secreto. |
| Día | Día Transparente (1) | Todos eligen a la vista, en orden de turno, empezando por quien tiene el token. |
| Noche | Ingresos Extra (3) | **Bolsa Doble.** El Ring paga el doble: 6 por pelear, 14 más al ganador, 10 a quien esté solo. |
| Noche | Competencia en el Ring (2) | **Velada Estelar.** Quien gane un duelo en el Ring toma además 1 equipamiento aleatorio. |
| Noche | Mercado Nocturno (1) | La tienda también está abierta esta noche: es una cuarta casilla. |
| Evento de día | Trato con el Mago | Toma 1 objeto de tu elección. |
| Evento de día | Nuevo Gobernante | El jugador con menos oro recibe 5 de oro (todos los empatados). |
| Evento de día | Duelo por la Torre | **Duelo por el Honor.** Reta desde donde estés al jugador con más oro. Si ganas, 7 de oro del banco. |

## 6. Aclaraciones

- **Cristal Vidente:** si lo usa quien tiene el token, anuncia después de ver las elecciones de los demás.
- **Enamoramiento:** si quien sigue a otro tiene el token, anuncia «sigo a ese jugador» y la elección secreta del otro decide.
- **Araña Peculiar:** no hace nada los turnos en que el jugador de tu izquierda tiene el token.
- **Portal de Bolsillo:** igual que en la v3; en la mesa digital mueve la ficha a mano.
- **Día de Tregua:** de día ya casi no hay duelos (solo eventos y Guante del Duelo). Se deja igual para la primera prueba.
- **Mazmorra Cerrada y Noche Tranquila** dejan solo dos casillas ese turno.

## 7. Qué mirar en la prueba

- ¿Entra suficiente oro sin Trabajo ni Torre? Si la tienda se queda parada, subir de 3 a 4 lo que paga pelear en el Ring.
- ¿Tres copias de Bolsa Doble son demasiadas? Si las noches dan bandazos, una de ellas pasa a ser una Bonanza.
- ¿Los turnos con dos casillas se quedan cortos?
- ¿Anunciar primero es una carga o una ventaja? ¿Cambia según el nivel del monstruo?

## 8. En Table World

Como en la mesa base, la mesa hace poco: reparte, pasa el turno, lleva las elecciones, cobra las compras y resuelve
combates y duelos. Lo demás se hace a mano leyendo las cartas.

- **Anunciar:** quien tiene el token arrastra su ficha a una casilla o pulsa **Anunciar mi casilla**. Hasta entonces los
  demás no pueden elegir. Después empieza la ronda a ciegas.
- **Fichas y arcos:** como en la mesa base, una ficha en la mitad de noche de un arco cuenta, de día, como la de día de
  ese arco (y al revés). Con el Mercado Nocturno las dos mitades del arco derecho están abiertas: cuenta la mitad exacta.
- **Elegir:** los demás arrastran su ficha o pulsan **Elegir casilla**. Si todos usan el botón, se revela solo; si no,
  quien tiene el token pulsa **Revelar casillas**.
- **Ring:** al revelar, el registro dice quién pelea con quién y quién roba evento. Cada pareja pulsa **Retar a duelo**
  con motivo «Ring»; al resolver, la mesa paga a los dos y al ganador (el doble con Bolsa Doble, y la carta de Velada
  Estelar). Quien está solo coge sus 5 de oro del banco a mano.
- **Nyra:** la mesa le paga sus 5 de oro al ganar cualquier duelo.
- La imagen de la carta de Nyra sigue mostrando el texto de la v3; el texto al pasar el ratón es el de la variante.
