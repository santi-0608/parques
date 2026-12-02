# Parqués distribuido – servidor (esqueleto)

Servidor en Python (Flask + Flask-Sock) con un hilo por cliente. Implementa el protocolo del
documento «Protocolo de mensajes». Toda la lógica del juego vive aquí; el cliente solo dibuja.

## Estructura

```
app.py                      Flask: sirve el cliente en / y el WebSocket en /ws (más /salud)
parques/
  protocolo.py              Mensajes JSON, códigos de error
  cliente_handler.py        Un hilo por conexión; despacha mensajes según el estado
  lobby.py                  Cupos, colores únicos, bloqueo durante la partida
  partida.py                Fases, tirada inicial, turnos, dados, movimientos, fin
  gestor_turnos.py          Control de turnos con threading.Condition
  tablero.py                96 casillas, reglas de movimiento y captura (con TODOs)
  modelos.py, dados.py, config.py, contexto.py
  servicios/
    auth.py                 Registro y login (claves con hash)
    estadisticas.py         Ranking y probabilidad de victoria
    recomendador.py         Mejor jugada + justificación (heurísticas)
    proveedor_ia.py         Stub para una API de IA (opcional)
    sincronizador.py        Ronda Berkeley
    reloj_externo.py        Hora de referencia desde una API pública
    repositorio.py          Memoria y Postgres/Neon (mismas pruebas para ambos)
static/index.html           Consola de pruebas (placeholder del cliente web)
herramientas/probar_ws.py   Prueba de humo con 2 clientes; base para el bot
herramientas/despertar.py   Despierta el servidor de Render antes de una demostración
render.yaml, gunicorn.conf.py   Configuración de despliegue
bot_parques.py              Bot jugador (cliente WebSocket)
tests/                      pruebas con pytest (las de Postgres se activan con TEST_DATABASE_URL)
docs/                       diagramas PlantUML y referencia del uso de IA
```

## Ejecutar en local

```bash
pip install -r requirements-dev.txt
python app.py                      # http://localhost:5000  (consola de pruebas)
pytest                             # pruebas
python herramientas/probar_ws.py   # prueba de humo (con el servidor corriendo)
```

## Desplegar en Render (plan gratuito)

Paso a paso en `docs/DESPLIEGUE.md`. Resumen: subir el proyecto a GitHub, en Render **New → Blueprint** (lee `render.yaml`),
pegar `DATABASE_URL` (Neon) y listo. Comando de arranque: `gunicorn -c gunicorn.conf.py app:app`.

Importante: el estado de las partidas vive en memoria, así que **debe haber un solo worker** (`workers = 1` en
`gunicorn.conf.py`); los hilos atienden a los clientes en paralelo. El plan gratuito se duerme tras 15 minutos: antes de
una demostración usen `python herramientas/despertar.py https://TU-APP.onrender.com`.

## Reglas acordadas con el profesor (ya implementadas)

- Tablero exactamente como la Figura 1: circuito de 68 casillas (4 salidas, 8 seguros) en sentido antihorario,
  más 4 pasillos de 7 casillas = 96. La numeración y la geometría están documentadas en `parques/tablero.py`.
- Los dados se suman. Un par saca UNA ficha de la cárcel a la casilla de salida, y mientras salgan pares se repite el turno.
- Con todas las fichas en la cárcel hay 3 intentos para sacar par.
- Tres pares seguidos: se pierde el movimiento, el jugador lleva a la meta la ficha que escoja (esté donde esté) y
  el turno NO pasa.
- Sin límites ni barreras por casilla. Captura solo en casillas normales (no en seguros ni salidas); el pasillo está protegido.
- Desconexión: se le da 1 minuto para volver (inicia sesión de nuevo y recupera su partida). Si no vuelve, la partida
  sigue sin él; si solo eran dos, gana el que queda.
- Berkeley: antes de empezar, el lobby corre una ronda de sincronización; solo juegan quienes responden a tiempo, lo que
  garantiza que todos están conectados al mismo tiempo.
- Recomendador con reglas heurísticas. Bot externo con chat. Tablero gráfico con la forma de la Figura 1.

Supuestos que el profesor no confirmó (cambiarlos es una línea):
- Llegar a la meta NO exige tirada exacta (`META_EXACTA=1` lo exige). 
- El premio de los tres pares puede usar fichas que estén en la cárcel («esté donde esté»): `Tablero.opciones_premio`.

Variables de entorno (ver `.env.example`): `DATABASE_URL`, `URL_API_HORA`, `GRACIA_DESCONEXION_S` (60), `TIMEOUT_SINCRONIZACION_S` (5), `META_EXACTA` (0).

## Qué falta

1. Probar el cliente web en el navegador (el dibujo de la cruz se verificó por construcción, no a la vista).
2. Crear las cuentas de Neon y Render y desplegar siguiendo `docs/DESPLIEGUE.md` (todo el código y la configuración ya están listos).
3. Elegir la API de hora y definir `URL_API_HORA` (`reloj_externo.py` entiende `unixtime` y fechas ISO 8601; si la API
   falla usa el reloj del servidor).
4. Mejorar el recomendador si se quiere (hoy: heurísticas simples).

## Documentación (`docs/`)

Diagramas en PlantUML (con su PNG): `arquitectura`, `clases_nucleo`, `clases_red_servicios`, `secuencia_inicio_partida`,
`secuencia_turno`. Se regeneran con `plantuml -tpng docs/*.puml`. Referencia del uso de IA: `docs/referencias_ia.md`.

## Cambios respecto al documento del protocolo (actualizarlo)

- Errores nuevos: `COLOR_INVALIDO`, `COLOR_REQUERIDO`, `USUARIO_YA_CONECTADO`, `FASE_INVALIDA`, `INTERNO`.
- Mensajes nuevos del servidor: `jugador_ausente`, `jugador_reconectado`, `jugador_eliminado`, `sync_fallida`.
- `partida_iniciada` trae `reconexion: true` cuando el jugador vuelve a su partida; su `tablero` ahora describe la Figura 1
  (`num_casillas` 68, `orden_colores`, `salidas`, `entradas`, `seguros`, `longitud_pasillo`).
- Cada opción de `opciones.lista` incluye `pasillo` (índice dentro del pasillo, o null), `captura` y `seguro`.
- `movimiento` incluye `estado` (`EN_JUEGO`, `PASILLO` o `META`).
- `turno_de` incluye `tirada_inicial: true` durante la tirada que decide quién empieza.
- La ronda `sync_solicitud` / `sync_respuesta` / `sync_ajuste` ocurre ANTES de `partida_iniciada`.

## Cliente web

`static/index.html` es el cliente real (un solo archivo, sin librerías): acceso, menú con ranking y
probabilidad, lobby con colores, tablero en canvas, dados, jugadas por clic o por lista, recomendación,
chat y respuesta a la ronda Berkeley. La consola de mensajes crudos quedó en `static/consola.html`.
Para probar contra otro servidor: `?ws=ws://host:puerto/ws` al final de la URL.

## Bot (Nota 2)

`bot_parques.py` es un cliente WebSocket que juega como un jugador más: se registra, entra al lobby,
elige un color libre, se pone listo, responde la ronda Berkeley y en cada turno lanza los dados y
juega la opción que le recomienda el servidor (el mismo módulo de recomendación que ven los humanos).
Si esa petición falla, usa una regla local (capturar > salir de la cárcel > casilla segura).
Además conversa por el chat: saluda al empezar, comenta capturas y responde si lo mencionan por nombre.

```bash
python bot_parques.py                                   # contra ws://localhost:5000/ws
python bot_parques.py --url wss://MI-APP.onrender.com/ws   # contra el servidor en Render
python bot_parques.py --cantidad 3 --repetir            # 3 bots, partida tras partida
python bot_parques.py --pausa 0                         # sin pausas (para pruebas)
```

Para la sustentación: un humano + 1 a 3 bots. El bot se ejecuta en cualquier computador con Python
(solo necesita `simple-websocket`, que ya se instala con Flask-Sock) apuntando a la URL de Render.

## Base de datos (Neon)

Sin `DATABASE_URL` el servidor guarda todo en memoria (se pierde al reiniciar, y en Render gratis se
reinicia seguido). Con `DATABASE_URL` usa Postgres y crea las tablas solo la primera vez
(`usuarios`, `partidas`, `participantes`).

1. Crear un proyecto en Neon (plan gratuito) y copiar la cadena de conexión
   (`postgresql://usuario:clave@host/db?sslmode=require`).
2. En Render: Environment, variable `DATABASE_URL` con esa cadena.
3. Al arrancar, el servidor registra en el log «Usando Postgres». Si ves el aviso de memoria, la variable no llegó.

Detalles: el pool de conexiones descarta las conexiones inactivas y comprueba cada una antes de usarla,
porque Neon suspende el servidor tras unos minutos sin actividad; la primera conexión tras una pausa puede tardar
un poco y el servidor espera hasta 60 segundos. Si la base no responde al arrancar, el servidor falla con un
error claro en lugar de caer en silencio a memoria (así no se pierden estadísticas sin darse cuenta).

Pruebas contra Postgres real (usen una rama o proyecto DE PRUEBA; cada prueba usa un esquema propio y lo borra):

```bash
TEST_DATABASE_URL="postgresql://usuario:clave@host/db?sslmode=require" pytest tests/test_repositorio.py
```

Verificado en local con Postgres 16 (pruebas de contrato y reinicio del servidor sin perder datos).
Todavía no se ha probado contra un proyecto real de Neon: háganlo antes de depender de él.
