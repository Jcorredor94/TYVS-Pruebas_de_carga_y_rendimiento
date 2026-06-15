#!/usr/bin/env python3
"""Analiza el .jtl de JMeter y genera estadisticas + graficas (evidencia).

Entrada : results/jmeter-results.jtl  (CSV sin cabecera, 12 columnas)
Salidas : results/statistics.json, results/statistics.csv
          evidencias/*.png
Columnas jtl 2.13: timeStamp,elapsed,label,code,msg,thread,dataType,success,bytes,grpThreads,allThreads,Latency
"""
import csv
import json
import os
import statistics as st

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JTL = os.path.join(ROOT, "results", "jmeter-results.jtl")
RES = os.path.join(ROOT, "results")
EVI = os.path.join(ROOT, "evidencias")
os.makedirs(EVI, exist_ok=True)

# Orden y nombres legibles + SLO objetivo
SCEN = [
    ("register-baseline", "Baseline"),
    ("register-load",     "Load"),
    ("register-stress",   "Stress"),
    ("register-spike",    "Spike"),
    ("register-soak",     "Soak"),
]
SLO_P95 = 300.0   # ms
SLO_P99 = 800.0   # ms
SLO_ERR = 1.0     # %

# Paleta sobria
C = {"Baseline": "#2563eb", "Load": "#0d9488", "Stress": "#d97706",
     "Spike": "#dc2626", "Soak": "#7c3aed"}


def pct(sorted_vals, p):
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return float(sorted_vals[f])
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def load():
    rows = {lbl: [] for lbl, _ in SCEN}
    with open(JTL) as f:
        for r in csv.reader(f):
            if len(r) < 12:
                continue
            try:
                ts = int(r[0]); el = int(r[1]); lbl = r[2]
                code = r[3]; success = r[7].strip().lower() == "true"
                allt = int(r[10])
            except (ValueError, IndexError):
                continue
            if lbl in rows:
                rows[lbl].append((ts, el, code, success, allt))
    return rows


def compute(rows):
    out = []
    for lbl, name in SCEN:
        data = rows.get(lbl, [])
        if not data:
            continue
        els = sorted(e for _, e, _, _, _ in data)
        ts0 = min(t for t, _, _, _, _ in data)
        ts1 = max(t + e for t, e, _, _, _ in data)
        dur = max((ts1 - ts0) / 1000.0, 0.001)
        n = len(data)
        errs = sum(1 for _, _, _, ok, _ in data if not ok)
        maxc = max(a for _, _, _, _, a in data)
        out.append({
            "scenario": name, "label": lbl, "samples": n,
            "errors": errs, "error_pct": round(100.0 * errs / n, 2),
            "avg_ms": round(sum(els) / n, 1),
            "min_ms": els[0], "max_ms": els[-1],
            "median_ms": round(pct(els, 50), 1),
            "p90_ms": round(pct(els, 90), 1),
            "p95_ms": round(pct(els, 95), 1),
            "p99_ms": round(pct(els, 99), 1),
            "throughput_rps": round(n / dur, 1),
            "max_concurrency": maxc,
            "duration_s": round(dur, 1),
            "slo_p95_ok": pct(els, 95) < SLO_P95,
            "slo_p99_ok": pct(els, 99) < SLO_P99,
            "slo_err_ok": (100.0 * errs / n) < SLO_ERR,
        })
    return out


def save_tables(stats):
    with open(os.path.join(RES, "statistics.json"), "w") as f:
        json.dump(stats, f, indent=2, ensure_ascii=False)
    cols = ["scenario", "samples", "errors", "error_pct", "avg_ms", "min_ms",
            "median_ms", "p90_ms", "p95_ms", "p99_ms", "max_ms",
            "throughput_rps", "max_concurrency", "duration_s"]
    with open(os.path.join(RES, "statistics.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for s in stats:
            w.writerow(s)


def md_table(stats):
    h = ("| Escenario | Muestras | Error % | Avg (ms) | p50 | p90 | p95 | "
         "p99 | Max | Throughput (req/s) | Concurrencia |")
    sep = "|" + "---|" * 12
    lines = [h, sep]
    for s in stats:
        lines.append("| {scenario} | {samples} | {error_pct} | {avg_ms} | "
                     "{median_ms} | {p90_ms} | {p95_ms} | {p99_ms} | {max_ms} | "
                     "{throughput_rps} | {max_concurrency} |".format(**s))
    return "\n".join(lines)


# --------- GRAFICAS ---------
def style(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", alpha=0.25, linewidth=0.7)


def chart_latency_bars(stats):
    names = [s["scenario"] for s in stats]
    import numpy as np
    x = np.arange(len(names)); w = 0.27
    fig, ax = plt.subplots(figsize=(9, 4.8))
    ax.bar(x - w, [s["avg_ms"] for s in stats], w, label="Avg", color="#94a3b8")
    ax.bar(x,     [s["p95_ms"] for s in stats], w, label="p95", color="#2563eb")
    ax.bar(x + w, [s["p99_ms"] for s in stats], w, label="p99", color="#dc2626")
    ax.axhline(SLO_P95, color="#2563eb", ls="--", lw=1, alpha=0.7)
    ax.axhline(SLO_P99, color="#dc2626", ls="--", lw=1, alpha=0.7)
    ax.text(len(names) - 0.5, SLO_P95 + 8, "SLO p95 = 300 ms", color="#2563eb",
            ha="right", fontsize=8)
    ax.text(len(names) - 0.5, SLO_P99 + 8, "SLO p99 = 800 ms", color="#dc2626",
            ha="right", fontsize=8)
    ax.set_xticks(x); ax.set_xticklabels(names)
    ax.set_ylabel("Tiempo de respuesta (ms)")
    ax.set_title("Latencia por escenario (Avg / p95 / p99) vs SLO")
    ax.legend(frameon=False)
    style(ax); fig.tight_layout()
    fig.savefig(os.path.join(EVI, "01_latencia_por_escenario.png"), dpi=130)
    plt.close(fig)


def chart_throughput(stats):
    names = [s["scenario"] for s in stats]
    vals = [s["throughput_rps"] for s in stats]
    fig, ax = plt.subplots(figsize=(9, 4.4))
    bars = ax.bar(names, vals, color=[C[n] for n in names])
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 1, f"{v:.0f}",
                ha="center", fontsize=9)
    ax.set_ylabel("Throughput (req/s)")
    ax.set_title("Throughput por escenario (se estanca ~el techo del sistema)")
    style(ax); fig.tight_layout()
    fig.savefig(os.path.join(EVI, "02_throughput_por_escenario.png"), dpi=130)
    plt.close(fig)


def chart_timeline(rows, stats):
    fig, ax = plt.subplots(figsize=(11, 4.8))
    t0_global = min(min(t for t, _, _, _, _ in rows[l]) for l, _ in SCEN if rows.get(l))
    for lbl, name in SCEN:
        data = rows.get(lbl, [])
        if not data:
            continue
        xs = [(t - t0_global) / 1000.0 for t, _, _, _, _ in data]
        ys = [e for _, e, _, _, _ in data]
        ax.scatter(xs, ys, s=4, alpha=0.25, color=C[name], label=name)
    ax.set_xlabel("Tiempo de ejecucion (s)")
    ax.set_ylabel("Tiempo de respuesta (ms)")
    ax.set_title("Linea de tiempo: tiempo de respuesta por fase (ejecucion serializada)")
    ax.axhline(SLO_P95, color="#1e293b", ls="--", lw=1, alpha=0.6)
    ax.text(0, SLO_P95 + 10, "SLO p95 = 300 ms", fontsize=8, color="#1e293b")
    leg = ax.legend(frameon=False, markerscale=3, loc="upper left")
    style(ax); fig.tight_layout()
    fig.savefig(os.path.join(EVI, "03_timeline_latencia.png"), dpi=130)
    plt.close(fig)


def chart_conc_vs_latency(rows):
    fig, ax = plt.subplots(figsize=(9, 4.8))
    for lbl, name in SCEN:
        data = rows.get(lbl, [])
        if not data:
            continue
        xs = [a for _, _, _, _, a in data]
        ys = [e for _, e, _, _, _ in data]
        ax.scatter(xs, ys, s=5, alpha=0.18, color=C[name], label=name)
    ax.set_xlabel("Hilos concurrentes activos")
    ax.set_ylabel("Tiempo de respuesta (ms)")
    ax.set_title("Concurrencia vs Latencia (evidencia de saturacion/cola)")
    ax.legend(frameon=False, markerscale=3)
    style(ax); fig.tight_layout()
    fig.savefig(os.path.join(EVI, "04_concurrencia_vs_latencia.png"), dpi=130)
    plt.close(fig)


def chart_percentile_curve(rows):
    fig, ax = plt.subplots(figsize=(9, 4.8))
    ps = list(range(0, 100, 2)) + [99, 99.9]
    for lbl, name in SCEN:
        data = rows.get(lbl, [])
        if not data:
            continue
        els = sorted(e for _, e, _, _, _ in data)
        ax.plot(ps, [pct(els, p) for p in ps], color=C[name], label=name, lw=1.8)
    ax.set_xlabel("Percentil")
    ax.set_ylabel("Tiempo de respuesta (ms)")
    ax.set_title("Curva de percentiles por escenario")
    ax.legend(frameon=False)
    style(ax); fig.tight_layout()
    fig.savefig(os.path.join(EVI, "05_curva_percentiles.png"), dpi=130)
    plt.close(fig)


def chart_slo(stats):
    names = [s["scenario"] for s in stats]
    p95 = [s["p95_ms"] for s in stats]
    fig, ax = plt.subplots(figsize=(9, 4.4))
    colors = ["#16a34a" if v < SLO_P95 else "#dc2626" for v in p95]
    bars = ax.bar(names, p95, color=colors)
    ax.axhline(SLO_P95, color="#1e293b", ls="--", lw=1.2)
    ax.text(len(names) - 0.5, SLO_P95 + 8, "Umbral SLO p95 = 300 ms",
            ha="right", fontsize=8)
    for b, v in zip(bars, p95):
        ax.text(b.get_x() + b.get_width() / 2, v + 8,
                ("CUMPLE" if v < SLO_P95 else "INCUMPLE"),
                ha="center", fontsize=8,
                color=("#16a34a" if v < SLO_P95 else "#dc2626"))
    ax.set_ylabel("p95 (ms)")
    ax.set_title("Cumplimiento de SLO p95 por escenario")
    style(ax); fig.tight_layout()
    fig.savefig(os.path.join(EVI, "06_cumplimiento_slo_p95.png"), dpi=130)
    plt.close(fig)


def main():
    rows = load()
    stats = compute(rows)
    save_tables(stats)
    chart_latency_bars(stats)
    chart_throughput(stats)
    chart_timeline(rows, stats)
    chart_conc_vs_latency(rows)
    chart_percentile_curve(rows)
    chart_slo(stats)
    print(md_table(stats))
    print("\nGraficas generadas en evidencias/:")
    for fn in sorted(os.listdir(EVI)):
        print("  -", fn)


if __name__ == "__main__":
    main()
