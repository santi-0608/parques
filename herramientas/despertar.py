"""Despierta el servidor de Render (plan gratuito) antes de una demostración.

Uso:  python herramientas/despertar.py https://MI-APP.onrender.com
Pregunta a /salud cada pocos segundos hasta que el servidor responde (puede tardar cerca de un minuto).
"""
import sys
import time
import urllib.request

if len(sys.argv) != 2:
    sys.exit("Uso: python herramientas/despertar.py https://MI-APP.onrender.com")

url = sys.argv[1].rstrip("/") + "/salud"
limite = time.time() + 180
intento = 0
while time.time() < limite:
    intento += 1
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            if r.status == 200 and b'"ok"' in r.read():
                print(f"Servidor despierto (intento {intento}). Ya pueden jugar.")
                sys.exit(0)
    except Exception as e:
        print(f"Intento {intento}: todavía no responde ({type(e).__name__}). Reintentando...")
    time.sleep(5)
sys.exit("El servidor no respondió en 3 minutos: revisen el log del servicio en Render.")
