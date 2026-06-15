#!/usr/bin/env bash
###############################################################################
# run_all.sh - Ejecucion reproducible de las pruebas de carga y rendimiento.
#
#   1. Levanta el servicio objetivo (SUT) /register.
#   2. Espera a que este sano y limpia el store.
#   3. Ejecuta los 5 escenarios JMeter (no-GUI) -> results/jmeter-results.jtl
#   4. Genera estadisticas y graficas -> results/ , evidencias/
#   5. Detiene el SUT.
#
# Uso:
#   ./scripts/run_all.sh            # perfil demo (rapido, ~70s)
#   PROFILE=full ./scripts/run_all.sh   # perfil completo (duraciones de produccion)
#
# Requisitos: Apache JMeter 5.x en PATH, Python 3 (flask, gunicorn, matplotlib,
# numpy) y los modulos del repo. Ver README.md.
###############################################################################
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
PROFILE="${PROFILE:-demo}"
HOST="${HOST:-localhost}"
PORT="${PORT:-8080}"

echo ">> Perfil de ejecucion: ${PROFILE}"

# --- 1. Levantar SUT -------------------------------------------------------
echo ">> Iniciando servicio objetivo (SUT) en ${HOST}:${PORT} ..."
( cd target-service && WORKERS=1 THREADS=8 PORT="${PORT}" ./run.sh ) \
    > "${ROOT}/results/sut.log" 2>&1 &
SUT_PID=$!
cleanup() { kill "${SUT_PID}" 2>/dev/null || true; }
trap cleanup EXIT

# --- 2. Esperar salud ------------------------------------------------------
for _ in $(seq 1 40); do
  if curl -sf "http://${HOST}:${PORT}/health" >/dev/null 2>&1; then break; fi
  sleep 0.5
done
curl -sf "http://${HOST}:${PORT}/health" >/dev/null || { echo "SUT no responde"; exit 1; }
curl -s "http://${HOST}:${PORT}/admin/reset" >/dev/null || true
echo ">> SUT listo."

# --- 3. Parametros por perfil ---------------------------------------------
if [ "${PROFILE}" = "full" ]; then
  P=( -Jbaseline.threads=20  -Jbaseline.rampup=5   -Jbaseline.duration=300
      -Jload.threads=200     -Jload.rampup=120     -Jload.duration=600
      -Jstress.threads=600   -Jstress.rampup=180   -Jstress.duration=480
      -Jspike.threads=300    -Jspike.rampup=10     -Jspike.duration=180
      -Jsoak.threads=100     -Jsoak.rampup=60      -Jsoak.duration=1800 )
else
  P=( -Jbaseline.threads=8   -Jbaseline.rampup=2   -Jbaseline.duration=10
      -Jload.threads=40      -Jload.rampup=5       -Jload.duration=14
      -Jstress.threads=120   -Jstress.rampup=8     -Jstress.duration=14
      -Jspike.threads=160    -Jspike.rampup=2      -Jspike.duration=10
      -Jsoak.threads=16      -Jsoak.rampup=3       -Jsoak.duration=14 )
fi

# --- 4. Ejecutar JMeter ----------------------------------------------------
echo ">> Ejecutando JMeter (no-GUI) ..."
rm -f results/jmeter-results.jtl results/jmeter.log
jmeter -n -t jmeter/TYVS_PruebasCarga.jmx \
       -l results/jmeter-results.jtl -j results/jmeter.log \
       -Jhost="${HOST}" -Jport="${PORT}" "${P[@]}" \
       | tee results/jmeter-console.txt

# --- 5. Analisis y graficas -----------------------------------------------
echo ">> Generando estadisticas y graficas ..."
python3 scripts/analyze.py

echo ">> Listo. Revisa results/ y evidencias/."
