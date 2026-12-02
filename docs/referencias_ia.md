# Referencia del uso de IA (Nota 4 del enunciado)

Parte de este proyecto se desarrolló con la ayuda de **Claude** (modelo de IA de Anthropic, https://claude.ai),
usado como asistente de programación y de diseño a lo largo de varias conversaciones.

## En qué ayudó la IA

| Área | Qué hizo la IA | Archivos |
|---|---|---|
| Análisis del enunciado | Resumió los requisitos, evaluó la dificultad de las notas opcionales y preparó la lista de preguntas para el profesor | (conversación) |
| Arquitectura y protocolo | Propuso la arquitectura (servidor Python con hilos y WebSocket, desplegado en la nube) y redactó el documento del protocolo de mensajes JSON | `docs/arquitectura.puml`, documento «Protocolo de mensajes» |
| Servidor | Generó el código de los módulos del servidor: lobby, partida, turnos, tablero (según la Figura 1), reconexión, servicios y repositorios | `app.py`, `parques/` |
| Sincronización | Implementó la ronda estilo Berkeley que se usa como requisito previo para empezar la partida | `parques/servicios/sincronizador.py`, `parques/lobby.py` |
| Base de datos | Escribió el repositorio para Postgres (Neon) y sus pruebas | `parques/servicios/repositorio.py` |
| Cliente web | Generó el cliente (tablero en canvas con la forma de la Figura 1, dados, jugadas, chat) | `static/index.html` |
| Bot | Generó el bot que juega como un jugador más y conversa por el chat | `bot_parques.py` |
| Despliegue | Preparó la configuración para Render y Neon (blueprint, gunicorn) y la guía paso a paso | `render.yaml`, `gunicorn.conf.py`, `docs/DESPLIEGUE.md` |
| Pruebas | Escribió las pruebas automáticas | `tests/` |
| Diagramas | Generó los diagramas en PlantUML | `docs/*.puml` |

## Qué decidió y revisó el equipo

- Las reglas del juego (pasillo, uso de los dados, tres pares, desconexiones, etc.) las definió el equipo con el profesor;
  la IA las implementó según esas respuestas.
- El equipo debe revisar, entender y ser capaz de explicar todo el código antes de la sustentación.
- Las pruebas automáticas se ejecutaron en el entorno de la IA; el equipo debe correrlas de nuevo en su propio entorno
  y probar el despliegue real en Render y Neon.

## Cómo citarlo

Anthropic. *Claude* (modelo de lenguaje). Asistente de programación y diseño. https://claude.ai. Conversaciones de desarrollo del
proyecto «Parqués distribuido», 2026.

Integrantes del grupo: ______________________   Fecha: ______________
