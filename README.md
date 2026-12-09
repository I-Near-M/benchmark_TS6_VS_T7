# Benchmark Energético y de Rendimiento: TypeScript 6.0 (tsc) vs. TypeScript 7.0 (tsgo)

Paquete de replicación y datos empíricos del proyecto de investigación:
**"Comparación del rendimiento computacional y el consumo energético entre el compilador tradicional de TypeScript basado en Node.js/V8 y el compilador nativo basado en Go en repositorios de software"** (Universidad Tecnológica del Perú — UTP).

**Autores:** Maycol Guillermo Laura & Alexandro Paredes Amaya

---

## Entorno Experimental (Bare-Metal)
* **Hardware:** Intel Core i5-10400F (6 núcleos físicos 0-5, 2.90 GHz fijos, Turbo Boost y Hyper-Threading desactivados), 16 GB RAM DDR4, placa MSI MPG Z490 GAMING PLUS.
* **Sistema Operativo:** Ubuntu Server 24.04 LTS (headless), gobernador `performance`, purga de caché (`vm.drop_caches=3`) y control térmico (< 45 °C).
* **Instrumentación:** `EnergiBridge` (Intel RAPL PKG y DRAM a 10 Hz), `perf stat` (caché L3 `LLC-loads`/`LLC-misses`) y GNU `/usr/bin/time -v` (tiempo y Peak RSS).

## Tratamientos Evaluados
1. **ts6_default:** `tsc` 6.0 sobre Node.js/V8 (`--max-old-space-size=8192`).
2. **ts7_single:** `tsgo` 7.0 nativo en Go restringido a un hilo (`--singleThreaded`).
3. **ts7_c4:** `tsgo` 7.0 nativo en Go concurrente (`--checkers 4`).

## Estructura del Repositorio

    ├── compilers/            # Definiciones exactas (package.json / lockfiles) de TS 6.0 y TS 7.0
    ├── scripts/
    │   ├── experiment_runner.py  # Orquestador de iteraciones, cooldown y captura RAPL/perf/time
    │   ├── run_batch.sh          # Lote completo (N=30 iteraciones)
    │   ├── run_batch_expo.sh     # Lote preliminar validado (N=5 iteraciones)
    │   └── analyze_results.py    # Estadística descriptiva, Mann-Whitney U y gráficos (300 DPI)
    ├── results/
    │   ├── <repo>/<tratamiento>/summary_*.csv  # Datos crudos consolidados por iteración
    │   └── analysis/                           # Tablas finales (CSV) y gráficos (PNG)
    └── repos_manifest.txt    # URLs y commit hashes exactos de los 7 repositorios evaluados

## Resumen de Resultados (ts7_c4 vs. ts6_default)
* **Aceleración (Speedup):** **4.41x** (`tldraw`) a **9.22x** (`sentry`).
* **Reducción de Energía Total (RAPL):** **-69.40 %** (`vscode`) a **-80.18 %** (`sentry`), con significancia estadística (p < 0.01, Mann-Whitney U).
* **Memoria RAM (Peak RSS):** Comportamiento bimodal — ahorro en proyectos medianos (hasta **-36.98 %** en `tldraw`) frente a un incremento en monorepos masivos (**+26.27 %** en `type-fest`, **+31.39 %** en `sentry`, **+47.52 %** en `vscode`).

## Reproducción Rápida
1. Clonar los 7 repositorios en los commits exactos indicados en `repos_manifest.txt`.
2. Configurar permisos de `msr` (`sudo modprobe msr`) y `sudoers` con `SETENV:` para `EnergiBridge`.
3. Ejecutar el lote experimental y el análisis:

    ./scripts/run_batch_expo.sh
    python3 ./scripts/analyze_results.py
