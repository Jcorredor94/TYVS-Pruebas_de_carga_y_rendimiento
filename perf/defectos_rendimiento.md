# Registro de Defectos de Rendimiento

Defectos detectados durante la fase de pruebas de carga y rendimiento del
endpoint `POST /register`. Evidencia derivada de la ejecución real
(`results/statistics.csv`, `evidencias/*.png`).

---

## DEF-PERF-01 — Throughput estancado por escritura serializada

- **Identificador:** DEF-PERF-01
- **Escenario:** Load, Stress, Spike
- **Severidad:** Alta
- **Descripción:** El throughput se mantiene plano en ~170–179 req/s aunque la
  concurrencia crezca de 8 a 160 usuarios (×20). El sistema no aprovecha la
  concurrencia: los hilos compiten por un único candado de escritura
  (equivalente a la conexión única a H2).
- **Evidencia:**
  - `evidencias/02_throughput_por_escenario.png` (throughput constante).
  - Ley de Little: en Spike, N/X = 160/175.6 ≈ 911 ms ≈ latencia medida.
- **Impacto:** Techo de capacidad fijo (~170 req/s) imposible de superar
  agregando usuarios; cualquier crecimiento de tráfico degrada la latencia.
- **Causa probable:** Persistencia serializada (candado global / conexión única,
  sin pool).
- **Propuesta de mejora:** Introducir un pool de conexiones (HikariCP) y permitir
  escrituras concurrentes; migrar a una BD con control de concurrencia por fila.
- **Estado:** Abierto

---

## DEF-PERF-02 — Incumplimiento del SLO de latencia (p95) bajo estrés

- **Identificador:** DEF-PERF-02
- **Escenario:** Stress (120 VUs), Spike (160 VUs)
- **Severidad:** Alta
- **Descripción:** El SLO-1 (p95 < 300 ms) se incumple a partir de Stress:
  p95 = 710 ms en Stress y 909 ms en Spike (hasta 3× el umbral). El SLO-2
  (p99 < 800 ms) también se incumple en Spike (p99 = 934.7 ms).
- **Evidencia:** `evidencias/06_cumplimiento_slo_p95.png`,
  `evidencias/01_latencia_por_escenario.png`, tabla §9 del reporte.
- **Impacto:** Experiencia de usuario degradada (esperas perceptibles) cuando el
  tráfico supera ~50 usuarios concurrentes.
- **Causa probable:** Encolamiento detrás del recurso serializado (consecuencia
  de DEF-PERF-01).
- **Propuesta de mejora:** Resolver DEF-PERF-01; definir y validar la capacidad
  segura (~40–50 VUs) y aplicar autoescalado al superarla.
- **Estado:** Abierto

---

## DEF-PERF-03 — Ausencia de backpressure / degradación no controlada en picos

- **Identificador:** DEF-PERF-03
- **Escenario:** Spike
- **Severidad:** Media
- **Descripción:** Ante una subida súbita de carga (ramp-up casi instantáneo a
  160 VUs), el sistema no rechaza ni encola de forma acotada: acumula latencia
  hasta ~946 ms (cercana al timeout de 5 s configurado). No hay límite de
  concurrencia ni respuesta rápida tipo 429/503.
- **Evidencia:** `evidencias/03_timeline_latencia.png` (salto vertical de la fase
  Spike), `evidencias/04_concurrencia_vs_latencia.png`.
- **Impacto:** Riesgo de superar el timeout y empezar a generar errores si el
  pico es mayor o más prolongado; efecto dominó sobre clientes.
- **Causa probable:** No existe límite de concurrencia ni cola acotada con
  política de descarte.
- **Propuesta de mejora:** Implementar límite de concurrencia + cola acotada
  (backpressure), devolviendo 429/503 antes que acumular latencia; circuit
  breaker en el cliente.
- **Estado:** Abierto

---

## DEF-PERF-04 — Verificación de duplicado no atómica (riesgo de carrera)

- **Identificador:** DEF-PERF-04
- **Escenario:** Stress / Spike (alta concurrencia de escritura)
- **Severidad:** Media (latente)
- **Descripción:** El registro realiza primero `existsById` y luego `save` en dos
  operaciones separadas. Bajo alta concurrencia, dos peticiones con el mismo `id`
  pueden pasar la verificación antes de que cualquiera inserte, produciendo una
  violación de clave primaria (en el proyecto Java esto deriva en una excepción
  → 500). En esta prueba se evitó generando IDs únicos por petición, pero el
  patrón sigue siendo vulnerable en producción.
- **Evidencia:** Lógica `existsById` + `save` no atómica (ver §2 del reporte);
  ausencia de errores en esta corrida por uso de IDs únicos.
- **Impacto:** Posibles errores 5xx intermitentes y registros perdidos bajo
  concurrencia real con IDs repetidos.
- **Causa probable:** Operación compuesta no transaccional/atómica.
- **Propuesta de mejora:** Usar `INSERT … ON CONFLICT DO NOTHING` (o constraint +
  manejo del error) para fusionar comprobación e inserción en una sola operación
  atómica.
- **Estado:** Abierto

---

### Convenciones de estado
- **Abierto** → el defecto aún no se corrige.
- **En progreso** → el defecto está siendo trabajado.
- **Resuelto** → corregido y validado con prueba de regresión de rendimiento.
