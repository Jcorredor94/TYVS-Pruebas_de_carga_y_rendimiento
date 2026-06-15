"""
Servicio objetivo (SUT) para las pruebas de carga y rendimiento.

Reimplementación FIEL del endpoint POST /register de la "registraduría"
(Spring Boot, repo TYVS-Taller_Pruebas_de_carga). Se usa una réplica ligera
en Python para poder ejecutar las pruebas en un ambiente controlado y
reproducible sin dependencias externas de red.

Equivalencia con edu.unisabana.tyvs.registry.application.usecase.Registry:

    if id <= 0            -> INVALID
    if not alive          -> DEAD
    if age < 18           -> UNDERAGE
    if existsById(id)     -> DUPLICATED
    else save(...)        -> VALID

Persistencia: store en memoria protegido por un Lock global que reproduce el
comportamiento serializado de la conexión H2 (jdbc:h2:mem) del proyecto
original. El Lock + una micro-latencia de escritura son, intencionalmente,
el cuello de botella que se analiza en el reporte (contención de BD).
"""
import json
import os
import threading
import time

from flask import Flask, Response, request

app = Flask(__name__)

# ---- "Base de datos" en memoria (equivalente a H2 jdbc:h2:mem:regdb) --------
_DB = set()                 # ids registrados
_DB_LOCK = threading.Lock() # serializa el acceso, como una única conexión H2

# Latencias simuladas (segundos). Ajustables por variable de entorno para
# distintos perfiles de hardware del ambiente controlado.
CPU_WORK   = float(os.environ.get("CPU_WORK_MS",   "2")) / 1000.0   # validación/parseo
WRITE_WORK = float(os.environ.get("WRITE_WORK_MS", "5")) / 1000.0   # escritura bajo lock


def _busy(seconds: float) -> None:
    """Trabajo de CPU acotado (no solo sleep) para reflejar costo real."""
    if seconds <= 0:
        return
    end = time.perf_counter() + seconds
    x = 0.0
    while time.perf_counter() < end:
        x += 1.0  # quemar CPU de forma controlada
    return None


@app.post("/register")
def register():
    # --- parseo del cuerpo (equivalente a PersonDTO) ---
    try:
        dto = request.get_json(force=True, silent=False)
    except Exception:
        return Response("INVALID", status=400, mimetype="text/plain")

    if dto is None:
        return Response("INVALID", status=400, mimetype="text/plain")

    try:
        pid   = int(dto.get("id"))
        age   = int(dto.get("age"))
        alive = bool(dto.get("alive"))
        # name y gender existen pero no afectan el resultado, igual que en Java
        _ = dto.get("name")
        _ = dto.get("gender")
    except (TypeError, ValueError):
        return Response("INVALID", status=400, mimetype="text/plain")

    # --- reglas de negocio (idénticas a Registry.registerVoter) ---
    _busy(CPU_WORK)

    if pid <= 0:
        return Response("INVALID", status=200, mimetype="text/plain")
    if not alive:
        return Response("DEAD", status=200, mimetype="text/plain")
    if age < 18:
        return Response("UNDERAGE", status=200, mimetype="text/plain")

    # --- persistencia serializada (cuello de botella: única conexión H2) ---
    # El Lock serializa TODA escritura (como una sola conexion H2). La escritura
    # se modela como espera de E/S (time.sleep) para reflejar el costo de
    # INSERT/commit. Esto limita el throughput de escritura a ~1/WRITE_WORK.
    with _DB_LOCK:
        if pid in _DB:
            return Response("DUPLICATED", status=200, mimetype="text/plain")
        time.sleep(WRITE_WORK)     # E/S del INSERT/commit (bajo lock)
        _DB.add(pid)
    return Response("VALID", status=200, mimetype="text/plain")


@app.get("/health")
def health():
    return Response("UP", status=200, mimetype="text/plain")


@app.get("/admin/reset")
def reset():
    """Limpia el store (equivalente a deleteAll) para corridas limpias."""
    with _DB_LOCK:
        _DB.clear()
    return Response("RESET", status=200, mimetype="text/plain")


if __name__ == "__main__":
    # Solo para depuración local; en las pruebas se usa gunicorn (ver run.sh)
    app.run(host="0.0.0.0", port=8080, threaded=True)
