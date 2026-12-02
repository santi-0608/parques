# Guía de despliegue: Render + Neon (todo gratuito)

Lo que sigue es lo que **ustedes** deben hacer en sus cuentas. Todo el código y la configuración ya están listos
(`render.yaml`, `gunicorn.conf.py`, `requirements.txt`). Se probó en local con el mismo comando de arranque, las mismas
variables de entorno y un Postgres real.

## 1. Base de datos en Neon

1. Crear una cuenta en https://neon.tech y un proyecto (el plan gratuito permite un proyecto).
2. Si les deja elegir región, usen una cercana a la de Render (por defecto Oregón).
3. Copiar la **cadena de conexión** (`postgresql://usuario:clave@host/db?sslmode=require`). Sirve la conexión directa o la
   del pooler: el código desactiva las sentencias preparadas para que funcionen ambas.
4. No hay que crear tablas: el servidor las crea solo la primera vez.

## 2. Subir el proyecto a GitHub

```bash
cd parques
git init
git add .
git commit -m "Parqués distribuido"
git branch -M main
git remote add origin https://github.com/USUARIO/REPO.git
git push -u origin main
```
(`.gitignore` ya excluye `.env` y archivos temporales. **Nunca** suban la cadena de conexión al repositorio.)

## 3. Servicio en Render

1. En https://render.com: **New → Blueprint**, conectar el repositorio. Render lee `render.yaml` y propone el servicio
   `parques-distribuido` (plan Free).
2. Cuando pida `DATABASE_URL`, pegar la cadena de Neon. Crear el servicio.
3. Esperar el primer despliegue (varios minutos). Si prefieren hacerlo a mano: **New → Web Service**, runtime Python,
   plan Free, *Build command* `pip install -r requirements.txt`, *Start command*
   `gunicorn -c gunicorn.conf.py app:app`, *Health check path* `/salud` y las variables `PYTHON_VERSION=3.12.3` y `DATABASE_URL`.
4. Opcional, para la hora externa: añadir la variable `URL_API_HORA`, por ejemplo
   `https://timeapi.io/api/time/current/zone?timeZone=UTC`. Verifiquen que la API responda desde Render; si falla, el
   servidor usa su propio reloj y lo anota en el log. Si usan una API que pide atribución, inclúyanla en el informe.

## 4. Comprobar que funciona

1. Abrir `https://TU-APP.onrender.com/salud`: debe responder `{"estado":"ok"}`.
2. En los **Logs** de Render debe aparecer `Usando Postgres (DATABASE_URL definida)`. Si dice que usa memoria, la variable no llegó.
3. Abrir `https://TU-APP.onrender.com` en dos navegadores, crear dos cuentas y jugar.
4. Probar el bot contra la nube:
   ```bash
   python bot_parques.py --url wss://TU-APP.onrender.com/ws
   ```
   (`wss://` porque Render sirve por HTTPS.)
5. Reiniciar el servicio desde el panel y comprobar que las cuentas y el ranking siguen ahí (están en Neon).

## 5. Qué tener en cuenta del plan gratuito (según la documentación de Render)

- **Se duerme a los 15 minutos** sin tráfico entrante (cuentan las peticiones HTTP y los mensajes de las conexiones
  WebSocket ya abiertas). Al volver, tarda **cerca de un minuto** en despertar.
- **Puede reiniciarse en cualquier momento.** El estado de las partidas vive en memoria: una partida en curso se pierde si
  eso ocurre. Los usuarios y las partidas terminadas no, porque están en Neon.
- El disco es efímero (por eso la base de datos está fuera de Render) y solo hay una instancia (por eso `workers = 1`).
- Hay 750 horas gratuitas al mes por cuenta; un servicio dormido no gasta horas.
- La base de datos gratuita de Render caduca (30 días), por eso se usa Neon.

## 6. Checklist para la sustentación

1. **10 minutos antes:** `python herramientas/despertar.py https://TU-APP.onrender.com` (espera hasta que responda).
2. Revisar el log de Render: «Usando Postgres».
3. Abrir los navegadores de los jugadores y probar un login rápido para despertar también la base de datos de Neon.
4. Tener el bot listo en un computador: `python bot_parques.py --url wss://TU-APP.onrender.com/ws --cantidad 2`.
5. **No hagan push ni redespliegues durante la demostración** (reinicia el servicio y mata las partidas en curso).
6. **Plan B** sin internet o si Render falla: el mismo código sirve para la opción 1 del enunciado. En un computador:
   `python app.py` y los demás abren `http://IP-DEL-COMPUTADOR:5000` en la misma red.

Mantener despierto el servicio los días de la demostración con un ping externo cada ~14 minutos (UptimeRobot o una acción
programada de GitHub) funciona, pero no es una función oficial de Render: úsenlo solo esos días.

## 7. Problemas frecuentes

| Síntoma | Causa probable |
|---|---|
| La página tarda un minuto en cargar | El servicio estaba dormido: es normal |
| «Sin conexión» en el cliente web | El servicio se reinició o se durmió: recargar la página |
| `USUARIO_YA_CONECTADO` al volver a entrar | La sesión anterior aún no se detectó como caída (hasta ~25 s): esperar y reintentar |
| El log dice que usa memoria | Falta o está mal `DATABASE_URL` |
| Error de conexión a la base al arrancar | Neon se estaba despertando (el servidor espera hasta 60 s) o la cadena es incorrecta |
| Fallan los WebSocket desde el bot | Usar `wss://` (no `ws://`) y la URL correcta terminada en `/ws` |
