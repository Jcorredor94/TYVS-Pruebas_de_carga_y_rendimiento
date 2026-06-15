# TYVS — Pruebas de Carga y Rendimiento (`POST /register`)

Fase de **pruebas de rendimiento y carga** del proyecto integrador (Unidad:
_Validación y verificación de resultados_). Diseño, ejecución y análisis de
pruebas de carga con **Apache JMeter** sobre el endpoint `POST /register` de la
"registraduría", con definición y validación de **SLO**, identificación del
**cuello de botella** y registro de **defectos de rendimiento**.

> **Resultado de la ejecución incluida:** 11.104 muestras · 5 escenarios ·
> **0 % de errores** · throughput estable ~170–179 req/s · p95 entre 51 ms
> (Baseline) y 909 ms (Spike).

---

## 1. ¿Qué contiene este repositorio?

```
.
├─ jmeter/
│  ├─ TYVS_PruebasCarga.jmx        # Plan JMeter: 5 escenarios parametrizados
│  └─ data/persons.csv             # Dataset (sin cabecera): name,age,gender,alive
├─ target-service/                 # Servicio bajo prueba (SUT) — replica fiel de /register
│  ├─ app.py
│  ├─ requirements.txt
│  └─ run.sh
├─ scripts/
│  ├─ run_all.sh                   # Ejecucion reproducible (SUT + JMeter + analisis)
│  ├─ analyze.py                   # Estadisticas + graficas desde el .jtl
│  └─ generate_jmx.py              # Generador del .jmx (parametrizado)
├─ results/
│  ├─ jmeter-results.jtl           # Resultados crudos de JMeter (reales)
│  ├─ jmeter-console.txt           # Captura de la ejecucion no-GUI
│  ├─ statistics.csv / .json       # Metricas por escenario
│  └─ jmeter.log
├─ evidencias/                     # Graficas (PNG) y captura de consola
├─ docs/
│  └─ Reporte_Ejecucion_y_Analisis.md   # ⭐ Documento principal de analisis
├─ perf/
│  └─ defectos_rendimiento.md      # Registro de defectos de rendimiento
├─ .github/workflows/jmeter-perf.yml    # CI: instala JMeter, ejecuta y publica artefactos
└─ integrantes.txt
```

## 2. Servicio bajo prueba (SUT)

Endpoint `POST /register` (JSON → texto plano) con la **misma lógica** que el
controlador Java del curso:

```
id <= 0 → INVALID | alive=false → DEAD | age<18 → UNDERAGE
id existente → DUPLICATED | valido → VALID
```

Para una ejecución aislada y reproducible se incluye una **réplica fiel** del
servicio (`target-service/app.py`). Su persistencia usa un **único candado de
escritura** que reproduce la conexión serializada a H2 (`jdbc:h2:mem`) del
proyecto original — ese candado es el cuello de botella analizado.
El `.jmx` es estándar y también corre contra el Spring Boot real
(`-Jhost`/`-Jport`).

## 3. Cómo ejecutar (reproducible, desde consola)

**Requisitos:** Apache JMeter 5.x en el `PATH` y Python 3.

```bash
# dependencias
pip install -r target-service/requirements.txt
pip install matplotlib numpy

# ejecucion completa: levanta el SUT, corre los 5 escenarios y genera evidencias
./scripts/run_all.sh                 # perfil demo (~70 s)
PROFILE=full ./scripts/run_all.sh    # perfil de produccion (duraciones largas)

# contra un servicio real ya levantado
HOST=mi-host PORT=8080 ./scripts/run_all.sh
```

Genera `results/*` y `evidencias/*`. Para regenerar solo el análisis desde un
`.jtl` existente: `python3 scripts/analyze.py`.

> El `.jmx` también se abre y ejecuta directamente en la GUI de JMeter 5.x.

## 4. Escenarios (parametrizados por `${__P(...)}`)

| Escenario | Tipo        | Usuarios (demo/full) | Ramp-up | Duración (demo/full) |
| --------- | ----------- | -------------------- | ------- | -------------------- |
| Baseline  | Línea base  | 8 / 20               | 2–5 s   | 10 s / 5 min         |
| Load      | Carga       | 40 / 200             | 5–120 s | 14 s / 10 min        |
| Stress    | Estrés      | 120 / 600            | 8–180 s | 14 s / 8 min         |
| Spike     | Pico        | 160 / 300            | 2–10 s  | 10 s / 3 min         |
| Soak      | Resistencia | 16 / 100             | 3–60 s  | 14 s / 30 min        |

## 5. SLO definidos

- **SLO-1:** p95 < 300 ms
- **SLO-2:** p99 < 800 ms
- **SLO-3:** tasa de errores < 1 %

## 6. Resultados (resumen)

| Escenario | p95 (ms) | p99 (ms) | Throughput (req/s) | Error % | SLO p95 |
| --------- | -------: | -------: | -----------------: | ------: | :-----: |
| Baseline  |       51 |     56.8 |              169.9 |     0.0 |   ✅    |
| Load      |      242 |    262.1 |              175.3 |     0.0 |   ✅    |
| Stress    |      710 |    765.4 |              174.6 |     0.0 |   ❌    |
| Spike     |      909 |    934.7 |              175.6 |     0.0 |   ❌    |
| Soak      |     95.3 |    125.0 |              178.6 |     0.0 |   ✅    |

**Diagnóstico:** el throughput se estanca en ~170 req/s mientras la concurrencia
crece ×20 → **recurso serializado saturado** (candado/conexión única de
escritura). La latencia observada coincide con la **Ley de Little**. Capacidad
segura ≈ **40–50 usuarios** (p95 < 300 ms).

Detalle completo, interpretación, gráficas y mejoras en
**[`docs/Reporte_Ejecucion_y_Analisis.md`](docs/Reporte_Ejecucion_y_Analisis.md)**
y los defectos en **[`perf/defectos_rendimiento.md`](perf/defectos_rendimiento.md)**.

## 7. Mapa con la rúbrica

| Criterio                                                                                                      | Dónde se evidencia                                                         |
| ------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------- |
| Configuración técnica de las pruebas (.jmx, escenarios, listeners, sin errores)                               | `jmeter/TYVS_PruebasCarga.jmx`, `results/jmeter-console.txt` (0 % errores) |
| Análisis e interpretación de métricas (tiempo de respuesta, throughput, errores, cuellos de botella, mejoras) | `docs/Reporte_Ejecucion_y_Analisis.md` §6–§10, `evidencias/`               |
| Calidad del repositorio y documentación (estructura, reporte, evidencia visual, resultados verificables)      | Este README, `docs/`, `evidencias/`, `results/`                            |

---

_Autoría del material base del curso: César Augusto Vega Fernández — Maestría en
Ingeniería de Software, Universidad de La Sabana. Uso académico._
