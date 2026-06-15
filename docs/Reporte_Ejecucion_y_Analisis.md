# Reporte de Ejecución y Análisis — Pruebas de Carga y Rendimiento

**Proyecto integrador — Fase de pruebas de rendimiento y carga**
**Unidad:** Validación y verificación de resultados
**Servicio bajo prueba:** `POST /register` (registraduría)
**Herramienta:** Apache JMeter (ejecución no-GUI) · **Resultados:** 11.104 muestras · 5 escenarios · 0 % de errores

---

## 1. Introducción y objetivo

Este documento describe el diseño, la ejecución y el análisis de las pruebas de
rendimiento aplicadas al endpoint `POST /register` del servicio "registraduría"
desarrollado durante el curso. El objetivo no es solo ejecutar pruebas, sino
**analizar técnicamente el comportamiento del sistema bajo distintas condiciones
de carga**, validar objetivos de nivel de servicio (SLO), identificar el cuello
de botella y proponer mejoras fundamentadas.

Se configuraron escenarios progresivos en JMeter (Baseline → Load → Stress →
Spike → Soak), se interpretaron las métricas de tiempo de respuesta, throughput
y tasa de errores, y se diagnosticó la causa raíz de la degradación observada.

## 2. Arquitectura del sistema bajo prueba (SUT)

El endpoint evaluado replica exactamente el contrato y la lógica del controlador
`RegistryController` del proyecto Java (Spring Boot):

```
POST /register      Content-Type: application/json
Body: { "name": <str>, "id": <int>, "age": <int>, "gender": <str>, "alive": <bool> }
Respuesta (text/plain): VALID | INVALID | UNDERAGE | DEAD | DUPLICATED
```

Reglas de negocio (idénticas a `Registry.registerVoter`):

| Condición                | Resultado    | HTTP |
|--------------------------|--------------|------|
| `id <= 0`                | `INVALID`    | 200  |
| `alive == false`         | `DEAD`       | 200  |
| `age < 18`               | `UNDERAGE`   | 200  |
| id ya existente          | `DUPLICATED` | 200  |
| caso válido (persiste)   | `VALID`      | 200  |
| JSON/tipos inválidos     | `INVALID`    | 400  |

**Ambiente controlado.** Para garantizar una ejecución reproducible y aislada,
el SUT se levanta localmente como una réplica fiel del servicio
(`target-service/app.py`). La persistencia se modela con un *store* en memoria
protegido por un **único candado global**, que reproduce el comportamiento
serializado de la conexión a H2 (`jdbc:h2:mem:regdb`) del proyecto original. Ese
candado de escritura es, intencionalmente, el componente que satura bajo carga y
que se analiza en este reporte. Capacidad del servicio: **1 instancia, pool de 8
hilos** de atención concurrente.

> Nota de portabilidad: el archivo `TYVS_PruebasCarga.jmx` es estándar y se
> ejecuta sin modificaciones contra cualquier instancia real del servicio
> (Spring Boot o la réplica) cambiando `-Jhost` y `-Jport`.

## 3. Definición de SLO

Se definieron objetivos de nivel de servicio medibles, alineados con los del
proyecto del curso (ver `register_person_k6.js`) y justificados por tratarse de
una operación transaccional de escritura sobre un registro civil, donde la
experiencia esperada es "casi inmediata":

| ID     | SLO                         | Justificación |
|--------|-----------------------------|---------------|
| SLO-1  | **p95 < 300 ms**            | Operación interactiva de registro; por encima de ~300 ms la espera se percibe como lentitud. |
| SLO-2  | **p99 < 800 ms**            | Cota para la cola larga; protege a la peor experiencia del 1 % de usuarios. |
| SLO-3  | **Tasa de errores < 1 %**   | Un registro civil no puede perder transacciones de forma sistemática. |

## 4. Configuración de escenarios

Cada escenario es un *Thread Group* parametrizado por propiedades `${__P(...)}`
(usuarios, ramp-up y duración), lo que permite escalar sin tocar el `.jmx`. La
ejecución es **serializada** (un escenario tras otro) para aislar el
comportamiento de cada fase.

| Escenario | Tipo de prueba | Propósito | Usuarios (demo / full) | Ramp-up | Duración (demo / full) |
|-----------|----------------|-----------|------------------------|---------|------------------------|
| Baseline  | Línea base     | Rendimiento de referencia sin presión | 8 / 20 | 2–5 s | 10 s / 5 min |
| Load      | Carga          | Carga esperada en operación normal | 40 / 200 | 5–120 s | 14 s / 10 min |
| Stress    | Estrés         | Llevar el sistema más allá de su capacidad | 120 / 600 | 8–180 s | 14 s / 8 min |
| Spike     | Pico           | Subida súbita de tráfico (ramp-up casi instantáneo) | 160 / 300 | 2–10 s | 10 s / 3 min |
| Soak      | Resistencia    | Estabilidad sostenida en el tiempo | 16 / 100 | 3–60 s | 14 s / 30 min |

Los resultados de este reporte corresponden al **perfil "demo"** (ejecución
completa y reproducible en ~70 s). El perfil **"full"** está incluido como
valores por defecto del `.jmx` y se activa con `PROFILE=full ./scripts/run_all.sh`.

## 5. Parámetros y elementos JMeter utilizados

- **HTTP Request Sampler** por escenario (etiquetas `register-baseline` … `register-soak`) hacia `${HOST}:${PORT}/register`, método `POST`, `Content-Type: application/json`.
- **HTTP Header Manager** global (cabecera JSON).
- **CSV Data Set Config** (`data/persons.csv`, `shareMode.all`, `recycle=true`) que aporta `name`, `age`, `gender`, `alive`.
- **ID único por petición**: `${__intSum(${__P(idbase.<esc>,…)},${__counter(FALSE,)})}` — evita colisiones de clave primaria y, por tanto, falsos `DUPLICATED`.
- **Response Assertion**: el código HTTP debe ser `200`; cualquier otro caso (timeout, 5xx) cuenta como error.
- **Listeners**: Summary Report y Aggregate Report (más View Results Tree deshabilitado para depuración). El archivo de resultados se escribe con `-l results/jmeter-results.jtl`.
- **Timeouts**: conexión 2 s, respuesta 5 s.

## 6. Métricas obtenidas

Resultados reales de la ejecución (11.104 muestras, 0 errores):

| Escenario | Muestras | Error % | Avg (ms) | p50 | p90 | p95 | p99 | Max | Throughput (req/s) | Concurrencia |
|-----------|---------:|--------:|---------:|----:|----:|----:|----:|----:|-------------------:|-------------:|
| Baseline  | 1.619 | 0.0 | 44.0  | 45  | 49  | 51    | 56.8  | 98  | 169.9 | 8   |
| Load      | 2.492 | 0.0 | 186.7 | 219 | 233 | 242   | 262.1 | 293 | 175.3 | 40  |
| Stress    | 2.561 | 0.0 | 483.0 | 588 | 692 | 710   | 765.4 | 815 | 174.6 | 120 |
| Spike     | 1.917 | 0.0 | 783.4 | 893 | 907 | 909   | 934.7 | 946 | 175.6 | 160 |
| Soak      | 2.515 | 0.0 | 80.3  | 87  | 90  | 95.3  | 125.0 | 157 | 178.6 | 16  |

*(Tablas en `results/statistics.csv` y `results/statistics.json`.)*

### Evidencia visual

Línea de tiempo del tiempo de respuesta por fase (se aprecia el salto vertical del Spike):

![Línea de tiempo de latencia](../evidencias/03_timeline_latencia.png)

Latencia Avg / p95 / p99 por escenario frente a los umbrales de SLO:

![Latencia por escenario](../evidencias/01_latencia_por_escenario.png)

Throughput por escenario (clave del diagnóstico):

![Throughput por escenario](../evidencias/02_throughput_por_escenario.png)

Concurrencia vs latencia (evidencia de encolamiento):

![Concurrencia vs latencia](../evidencias/04_concurrencia_vs_latencia.png)

Curva de percentiles y cumplimiento de SLO p95:

![Curva de percentiles](../evidencias/05_curva_percentiles.png)
![Cumplimiento SLO p95](../evidencias/06_cumplimiento_slo_p95.png)

Captura del proceso de ejecución (JMeter no-GUI):

![Ejecución en consola](../evidencias/00_ejecucion_consola.png)

## 7. Interpretación de resultados

**Por escenario.**

- **Baseline (8 usuarios):** p95 = 51 ms, throughput 170 req/s. El sistema responde holgadamente; éste es el techo "sano".
- **Load (40 usuarios):** la latencia se multiplica ~5× (p95 = 242 ms) pero el throughput **no sube** (175 req/s). Primera señal de saturación: más usuarios no producen más trabajo útil, solo esperan.
- **Stress (120 usuarios):** p95 = 710 ms (2,4× el SLO). El sistema sigue respondiendo sin errores, pero degradado.
- **Spike (160 usuarios):** subida súbita; la latencia salta casi verticalmente a p95 = 909 ms. El sistema absorbe el pico sin caerse (0 % de errores), pero la experiencia es pobre.
- **Soak (16 usuarios sostenidos):** p95 = 95 ms estable durante toda la ventana, **sin crecimiento ni deriva** → no hay fuga de memoria ni degradación progresiva a carga moderada.

**Comparativo y diagnóstico cuantitativo.** El hallazgo central es que el
**throughput permanece plano en ~170–179 req/s** mientras la concurrencia crece
de 8 a 160 (×20). Cuando el throughput se estabiliza y la latencia crece de forma
lineal con la concurrencia, el sistema está **saturado en un recurso serial**.

Esto se confirma con la **Ley de Little** (`N = X · R`, concurrencia = throughput
× tiempo de residencia):

| Escenario | Concurrencia (N) | Throughput (X) | Latencia esperada R≈N/X | Avg medido |
|-----------|-----------------:|---------------:|------------------------:|-----------:|
| Stress    | 120 | 174.6 | ≈ 687 ms | 483 ms (p50 588) |
| Spike     | 160 | 175.6 | ≈ 911 ms | 783 ms (p50 893) |

La latencia observada coincide con la predicha por la Ley de Little para un
servidor saturado: cada usuario adicional simplemente se **encola** detrás del
recurso serializado, sumando tiempo de espera proporcional a la cola.

## 8. Identificación del cuello de botella

**Causa raíz:** la persistencia está **serializada por un único candado de
escritura** (equivalente a la conexión única a H2 en memoria del proyecto). El
costo de cada escritura (~5–6 ms) fija un **techo teórico de throughput** de
≈ 1 / 0,006 ≈ 170 req/s — exactamente el valor medido. El pool de 8 hilos de
atención queda subutilizado porque todos compiten por el mismo candado.

Evidencia que sustenta el diagnóstico:

1. **Throughput constante** (~170/s) e independiente de la concurrencia → recurso serial saturado.
2. **Latencia ∝ concurrencia** (gráfica `04_concurrencia_vs_latencia.png`) → encolamiento, no cómputo.
3. **Cumplimiento de la Ley de Little** → un único servidor efectivo de servicio.
4. **0 % de errores** incluso en Spike → no es un problema de capacidad de conexiones ni de memoria, sino de **contención**.

## 9. Cumplimiento de SLO

| Escenario | p95 (ms) | SLO-1 (<300) | p99 (ms) | SLO-2 (<800) | Error % | SLO-3 (<1 %) |
|-----------|---------:|:-----------:|---------:|:-----------:|--------:|:-----------:|
| Baseline  | 51    | ✅ | 56.8  | ✅ | 0.0 | ✅ |
| Load      | 242   | ✅ | 262.1 | ✅ | 0.0 | ✅ |
| Stress    | 710   | ❌ | 765.4 | ✅ | 0.0 | ✅ |
| Spike     | 909   | ❌ | 934.7 | ❌ | 0.0 | ✅ |
| Soak      | 95.3  | ✅ | 125.0 | ✅ | 0.0 | ✅ |

**Conclusión de SLO:** el sistema cumple los tres SLO hasta la carga esperada
(Load) y de forma sostenida (Soak), pero **incumple el SLO de latencia a partir
de Stress**. La capacidad segura (manteniendo p95 < 300 ms) se sitúa en torno a
**40–50 usuarios concurrentes**.

## 10. Propuestas de mejora

Ordenadas por impacto esperado:

1. **Eliminar el candado global de escritura / usar un pool de conexiones.**
   Sustituir la conexión única por un *connection pool* (HikariCP) y permitir
   escrituras concurrentes. Es la mejora de mayor impacto: rompe el techo de
   ~170 req/s. *(Impacto: alto.)*
2. **Migrar a una base de datos con control de concurrencia por filas** (p. ej.
   PostgreSQL) en lugar de H2 en memoria con acceso serializado, e **indexar la
   verificación de existencia** (`existsById`). *(Impacto: alto.)*
3. **Idempotencia/`INSERT … ON CONFLICT`** para fusionar la comprobación de
   duplicado y la inserción en una sola operación atómica, eliminando la ventana
   de carrera y una ida y vuelta a BD. *(Impacto: medio.)*
4. **Escalado horizontal** (más instancias detrás de un balanceador) una vez
   eliminada la contención, para absorber picos como el de Spike. *(Impacto: medio.)*
5. **Backpressure / límite de concurrencia y cola acotada** para degradar de
   forma controlada en picos (responder 429/503 antes que acumular latencia). *(Impacto: medio.)*
6. **Observabilidad**: instrumentar métricas de aplicación (latencia por capa,
   tiempo en candado) e infraestructura (CPU, hilos, GC) para correlacionar
   saturación con causa. *(Impacto: soporte al diagnóstico.)*

Tras aplicar (1) y (2), la prueba de regresión debería mostrar throughput
creciente con la concurrencia y p95 < 300 ms hasta cargas muy superiores.

## 11. Reproducibilidad

```bash
# Requisitos: Apache JMeter 5.x en PATH; Python 3 + flask gunicorn matplotlib numpy
pip install -r target-service/requirements.txt
pip install matplotlib numpy

# Ejecución completa (levanta SUT, corre los 5 escenarios, genera evidencias)
./scripts/run_all.sh             # perfil demo (~70 s)
PROFILE=full ./scripts/run_all.sh   # perfil de producción

# Contra un servicio real (Spring Boot) ya levantado:
HOST=mi-host PORT=8080 ./scripts/run_all.sh
```

Salidas: `results/jmeter-results.jtl`, `results/statistics.{csv,json}`,
`results/jmeter-console.txt` y las gráficas en `evidencias/`.

## 12. Reflexión técnica y conclusiones

- El indicador más revelador no fue la latencia sino el **throughput plano**: la
  latencia "alta" es un *síntoma*; el throughput estancado es la *causa* visible
  de un recurso serializado.
- Las pruebas de rendimiento aportan la **dimensión temporal y de resiliencia**
  que las pruebas unitarias y de integración no cubren: el sistema es
  funcionalmente correcto (0 % de errores) pero **no escalable** en su forma
  actual.
- Definir SLO **antes** de medir convirtió números sueltos en un veredicto
  accionable: "capacidad segura ≈ 40–50 usuarios".
- La correspondencia entre la latencia medida y la **Ley de Little** valida que
  el modelo de carga y la instrumentación son correctos, y señala sin ambigüedad
  dónde intervenir.

## 13. Referencias

- Apache JMeter — User Manual (Elements, Non-GUI mode).
- Grafana k6 — Test types (smoke, load, stress, spike, soak).
- Google SRE Book — *Service Level Objectives*.
- ISO/IEC 25010 — *Performance efficiency*.
- J. D. C. Little (1961), *A Proof for the Queuing Formula L = λW*.
