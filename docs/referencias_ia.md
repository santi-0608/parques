# Referencia del uso de IA (Nota 4 del enunciado)

La arquitectura, la lógica del juego, el servidor, la sincronización, la base de datos y el despliegue de este proyecto fueron diseñados y desarrollados íntegramente por el equipo de trabajo. Se utilizó **Claude** (modelo de IA de Anthropic, https://claude.ai) únicamente como herramienta de apoyo puntual para el diseño de la interfaz del cliente web y la redacción de casos de prueba.

## En qué ayudó la IA

| Área | Qué hizo la IA | Archivos |
|---|---|---|
| Cliente web | Apoyó en la generación de la interfaz gráfica del cliente (tablero en canvas, controles de dados, visualización de jugadas y chat) | `static/index.html` |
| Pruebas | Colaboró en la redacción de pruebas automáticas para validar el comportamiento del sistema | `tests/` |

## Qué diseñó y desarrolló el equipo

- **Análisis y arquitectura:** El equipo analizó los requisitos del enunciado, definió las reglas del juego junto con el profesor y diseñó la arquitectura cliente-servidor con hilos y WebSocket, así como el protocolo de mensajes JSON (`docs/arquitectura.puml`, documento «Protocolo de mensajes»).
- **Lógica del servidor y reglas del juego:** El equipo implementó por sí mismo todos los módulos del núcleo (`app.py`, `parques/`), incluyendo la gestión del lobby, partidas, turnos, lógica del tablero (según la Figura 1), manejo de desconexiones, recomendaciones y el bot jugador (`bot_parques.py`).
- **Sincronización y persistencia:** El equipo programó la ronda de sincronización estilo Berkeley (`parques/servicios/sincronizador.py`, `parques/lobby.py`), la integración con el reloj externo y el repositorio de persistencia en PostgreSQL (`parques/servicios/repositorio.py`).
- **Despliegue y diagramas:** El equipo elaboró los diagramas en PlantUML (`docs/*.puml`), preparó la configuración de despliegue para Render y Neon (`render.yaml`, `gunicorn.conf.py`, `docs/DESPLIEGUE.md`) y validó el funcionamiento completo de la aplicación en producción.

## Cómo citarlo

Anthropic. *Claude* (modelo de lenguaje). Asistente de apoyo en interfaz web y pruebas. https://claude.ai. Proyecto «Parqués distribuido», 2026.

Integrantes del grupo: Santiago Méndez Rios- Cristian Camilo Aricapa- Emmanuel Henao Guarin   Fecha: 1/12/2026
