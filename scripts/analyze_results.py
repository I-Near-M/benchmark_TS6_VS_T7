import math
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu

RESULTS_DIR = Path.home() / "benchmark_ts" / "results"
OUT_DIR = RESULTS_DIR / "analysis"
OUT_DIR.mkdir(parents=True, exist_ok=True)

CONFIG_ORDER = ["ts6_default", "ts7_single", "ts7_c4"]
CONFIG_LABELS = {
    "ts6_default": "TS 6.0 (tsc / V8)",
    "ts7_single": "TS 7.0 (tsgo 1 hilo)",
    "ts7_c4": "TS 7.0 (tsgo 4 checkers)",
}
COLORS = {
    "ts6_default": "#4C72B0",
    "ts7_single": "#DD8452",
    "ts7_c4": "#55A868",
}


def load_latest_csvs() -> pd.DataFrame:
    frames = []
    for repo_dir in sorted(RESULTS_DIR.iterdir()):
        if not repo_dir.is_dir() or repo_dir.name == "analysis":
            continue
        for cfg_dir in sorted(repo_dir.iterdir()):
            if not cfg_dir.is_dir():
                continue
            csvs = sorted(cfg_dir.glob("summary_*.csv"))
            if not csvs:
                continue
            # Tomar el archivo más reciente de cada tratamiento
            latest_csv = csvs[-1]
            df = pd.read_csv(latest_csv)
            # Filtrar corridas inválidas con tiempo 0
            df = df[df["t_build_s"] > 0].copy()
            if df.empty:
                continue
            df["e_total_j"] = df["e_pkg_j"] + df["e_dram_j"]
            df["avg_power_w"] = df["e_total_j"] / df["t_build_s"]
            df["edp_js"] = df["e_total_j"] * df["t_build_s"]
            frames.append(df)

    if not frames:
        raise RuntimeError("No se encontraron archivos summary_*.csv válidos.")
    return pd.concat(frames, ignore_index=True)


def iqr(series: pd.Series) -> float:
    return float(series.quantile(0.75) - series.quantile(0.25))


def build_summary(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (repo, cfg), g in df.groupby(["repo", "config_tag"], sort=False):
        rows.append({
            "repo": repo,
            "config_tag": cfg,
            "n": len(g),
            "t_median_s": round(g["t_build_s"].median(), 3),
            "t_iqr_s": round(iqr(g["t_build_s"]), 3),
            "e_pkg_median_j": round(g["e_pkg_j"].median(), 2),
            "e_dram_median_j": round(g["e_dram_j"].median(), 2),
            "e_total_median_j": round(g["e_total_j"].median(), 2),
            "e_total_iqr_j": round(iqr(g["e_total_j"]), 2),
            "power_median_w": round(g["avg_power_w"].median(), 2),
            "edp_median_js": round(g["edp_js"].median(), 2),
            "rss_median_mb": round(g["peak_rss_mb"].median(), 2),
            "llc_miss_median_pct": round(g["llc_miss_rate_pct"].median(), 2),
        })
    summary = pd.DataFrame(rows)
    summary["cfg_rank"] = summary["config_tag"].map({c: i for i, c in enumerate(CONFIG_ORDER)}).fillna(99)
    return summary.sort_values(["repo", "cfg_rank"]).drop(columns=["cfg_rank"])


def build_comparisons(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for repo, g_repo in df.groupby("repo"):
        base = g_repo[g_repo["config_tag"] == "ts6_default"]
        if base.empty:
            continue
        for cfg in ["ts7_single", "ts7_c4"]:
            comp = g_repo[g_repo["config_tag"] == cfg]
            if comp.empty:
                continue

            t_base, t_comp = base["t_build_s"].median(), comp["t_build_s"].median()
            e_base, e_comp = base["e_total_j"].median(), comp["e_total_j"].median()
            r_base, r_comp = base["peak_rss_mb"].median(), comp["peak_rss_mb"].median()

            _, p_time = mannwhitneyu(base["t_build_s"], comp["t_build_s"], alternative="two-sided")
            _, p_energy = mannwhitneyu(base["e_total_j"], comp["e_total_j"], alternative="two-sided")

            rows.append({
                "repo": repo,
                "treatment": cfg,
                "n_ts6": len(base),
                "n_ts7": len(comp),
                "speedup_x": round(t_base / t_comp, 2),
                "energy_reduction_pct": round((1 - e_comp / e_base) * 100, 2),
                "ram_change_pct": round((r_comp / r_base - 1) * 100, 2),
                "p_value_time": f"{p_time:.4e}",
                "p_value_energy": f"{p_energy:.4e}",
            })
    return pd.DataFrame(rows)


def plot_grouped_bar(summary: pd.DataFrame, col: str, ylabel: str, title: str, filename: str, log_scale: bool = False):
    repos = list(summary["repo"].unique())
    configs = [c for c in CONFIG_ORDER if c in summary["config_tag"].values]
    x = np.arange(len(repos))
    width = 0.25 if len(configs) == 3 else 0.35

    fig, ax = plt.subplots(figsize=(max(8, len(repos) * 1.4), 5))
    for idx, cfg in enumerate(configs):
        vals = []
        for r in repos:
            sub = summary[(summary["repo"] == r) & (summary["config_tag"] == cfg)]
            vals.append(sub[col].values[0] if not sub.empty else 0)
        offset = (idx - (len(configs) - 1) / 2) * width
        bars = ax.bar(x + offset, vals, width, label=CONFIG_LABELS.get(cfg, cfg), color=COLORS.get(cfg))
        for bar, v in zip(bars, vals):
            if v > 0:
                ax.annotate(
                    f"{v:.1f}",
                    xy=(bar.get_x() + bar.get_width() / 2, v),
                    xytext=(0, 3),
                    textcoords="offset points",
                    ha="center", va="bottom", fontsize=8,
                )

    ax.set_xticks(x)
    ax.set_xticklabels(repos, rotation=15, ha="right")
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontweight="bold")
    if log_scale:
        ax.set_yscale("log")
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend()
    plt.tight_layout()
    plt.savefig(OUT_DIR / filename, dpi=300)
    plt.close()


def main():
    df = load_latest_csvs()
    df.to_csv(OUT_DIR / "consolidated_raw.csv", index=False)

    summary = build_summary(df)
    summary.to_csv(OUT_DIR / "summary_table.csv", index=False)

    comp = build_comparisons(df)
    comp.to_csv(OUT_DIR / "comparison_vs_ts6.csv", index=False)

    plot_grouped_bar(summary, "t_median_s", "Tiempo de compilación (s)", "Tiempo de Type-Checking (Mediana)", "fig1_tiempo.png")
    plot_grouped_bar(summary, "e_total_median_j", "Energía Total PKG + DRAM (J)", "Consumo Energético por Compilación (Mediana)", "fig2_energia.png")
    plot_grouped_bar(summary, "rss_median_mb", "Pico de Memoria RSS (MB)", "Uso de Memoria RAM (Pico RSS Mediana)", "fig3_memoria.png")
    plot_grouped_bar(summary, "edp_median_js", "EDP (J·s, escala log)", "Energy-Delay Product (Menor es mejor)", "fig4_edp.png", log_scale=True)

    print("\n=== TABLA RESUMEN (MEDIANAS) ===")
    print(summary.to_string(index=False))
    if not comp.empty:
        print("\n=== COMPARATIVA VS TS 6.0 (BASELINE) ===")
        print(comp.to_string(index=False))
    print(f"\nArchivos y gráficos guardados en: {OUT_DIR}")


if __name__ == "__main__":
    main()
