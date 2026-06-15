#!/usr/bin/env bash
# Arranca el SUT (servicio /register) en un ambiente controlado.
# 1 worker (store y lock compartidos, como una unica instancia H2) con un pool
# limitado de hilos. El pool + el lock de escritura son el cuello de botella
# que revelan los escenarios de Stress/Spike.
set -euo pipefail
cd "$(dirname "$0")"
exec gunicorn --workers "${WORKERS:-1}" \
              --threads "${THREADS:-8}" \
              --worker-class gthread \
              --bind "0.0.0.0:${PORT:-8080}" \
              --timeout 30 \
              --access-logfile - \
              app:app
