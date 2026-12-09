import argparse
import csv
import os
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path

BASE_DIR = Path.home() / "benchmark_ts"
REPOS_DIR = BASE_DIR / "repos"
RESULTS_DIR = BASE_DIR / "results"
TS6_BIN = BASE_DIR / "compilers/ts6/node_modules/.bin/tsc"
TS7_BIN = BASE_DIR / "compilers/ts7/node_modules/.bin/tsgo"
ENERGIBRIDGE_BIN = Path.home() / ".cargo/bin/energibridge"


def get_package_temp_c() -> float:
    out = subprocess.check_output(["sensors"], text=True)
    match = re.search(r"Package id 0:\s*\+([\d.]+)°C", out)
    return float(match.group(1)) if match else 0.0


def wait_cooldown(max_temp: float = 45.0, min_sleep: int = 3):
    temp = get_package_temp_c()
    if temp > max_temp:
        print(f"[COOLDOWN] Temp {temp}°C > {max_temp}°C. Esperando enfriamiento...")
        while get_package_temp_c() > max_temp:
            time.sleep(2)
    time.sleep(min_sleep)


def drop_caches():
    subprocess.run(["sync"], check=True)
    subprocess.run(
        ["sudo", "sysctl", "-w", "vm.drop_caches=3"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )


def build_command(compiler: str, project: str | None, checkers: int | None, single_threaded: bool) -> list[str]:
    if compiler == "ts6":
        cmd = [str(TS6_BIN), "--noEmit"]
    elif compiler == "ts7":
        cmd = [str(TS7_BIN), "--noEmit"]
        if single_threaded:
            cmd.append("--singleThreaded")
        elif checkers is not None:
            cmd.extend(["--checkers", str(checkers)])
    else:
        raise ValueError(f"Compilador no soportado: {compiler}")

    if project:
        cmd.extend(["-p", project])
    return cmd


def parse_time_output(stderr_text: str) -> tuple[float, float]:
    elapsed_sec = 0.0
    m_wall = re.search(r"Elapsed \(wall clock\) time.*?:\s*([0-9:.]+)", stderr_text)
    if m_wall:
        parts = [float(x) for x in m_wall.group(1).split(":")]
        if len(parts) == 2:
            elapsed_sec = parts[0] * 60 + parts[1]
        elif len(parts) == 3:
            elapsed_sec = parts[0] * 3600 + parts[1] * 60 + parts[2]
        elif len(parts) == 1:
            elapsed_sec = parts[0]

    m_rss = re.search(r"Maximum resident set size\s*\(kbytes\):\s*(\d+)", stderr_text)
    peak_rss_mb = int(m_rss.group(1)) / 1024.0 if m_rss else 0.0
    return round(elapsed_sec, 4), round(peak_rss_mb, 2)


def parse_perf_output(stderr_text: str) -> tuple[int, int, float]:
    def extract_metric(name: str) -> int:
        m = re.search(rf"^\s*([\d,]+)\s+{re.escape(name)}\b", stderr_text, re.MULTILINE)
        return int(m.group(1).replace(",", "")) if m else 0

    llc_loads = extract_metric("LLC-loads")
    llc_misses = extract_metric("LLC-load-misses")
    miss_rate = (llc_misses / llc_loads * 100.0) if llc_loads > 0 else 0.0
    return llc_loads, llc_misses, round(miss_rate, 4)


def parse_energibridge_csv(csv_path: Path) -> tuple[float, float]:
    pkg_values, dram_values = [], []
    with open(csv_path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            for col, target in [("PACKAGE_ENERGY (J)", pkg_values), ("DRAM_ENERGY (J)", dram_values)]:
                if col in row and row[col]:
                    try:
                        target.append(float(row[col]))
                    except ValueError:
                        pass
    e_pkg = round(max(pkg_values) - min(pkg_values), 4) if len(pkg_values) >= 2 else 0.0
    e_dram = round(max(dram_values) - min(dram_values), 4) if len(dram_values) >= 2 else 0.0
    return e_pkg, e_dram


def run_experiment(repo: str, compiler: str, project: str | None, runs: int, checkers: int | None, single_threaded: bool, heap_mb: int):
    repo_path = REPOS_DIR / repo
    if not repo_path.exists():
        raise FileNotFoundError(f"Repositorio no encontrado: {repo_path}")


    tag = f"{compiler}_{'single' if single_threaded else f'c{checkers}' if checkers else 'default'}"
    run_dir = RESULTS_DIR / repo / tag
    run_dir.mkdir(parents=True, exist_ok=True)
    summary_csv = run_dir / f"summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

    target_cmd = build_command(compiler, project, checkers, single_threaded)
    env = os.environ.copy()
    if compiler == "ts6":
        env["NODE_OPTIONS"] = f"--max-old-space-size={heap_mb}"

    fieldnames = [
        "repo", "compiler", "config_tag", "iteration", "exit_code",
        "t_build_s", "peak_rss_mb", "llc_loads", "llc_misses", "llc_miss_rate_pct",
        "e_pkg_j", "e_dram_j", "temp_before_c"
    ]

    with open(summary_csv, "w", newline="") as f_out:
        writer = csv.DictWriter(f_out, fieldnames=fieldnames)
        writer.writeheader()

        for i in range(1, runs + 1):
            wait_cooldown(max_temp=45.0, min_sleep=3)
            temp_before = get_package_temp_c()
            drop_caches()

            eb_csv = run_dir / f"eb_iter_{i:02d}.csv"
            wrapped_cmd = [
                "sudo", "-E", str(ENERGIBRIDGE_BIN),
                "-i", "100",
                "-o", str(eb_csv),
                "--",
                "taskset", "-c", "0-5",
                "perf", "stat", "-e", "LLC-loads,LLC-load-misses,instructions,cycles",
                "--",
                "/usr/bin/time", "-v",
            ] + target_cmd

            proc = subprocess.run(wrapped_cmd, cwd=repo_path, env=env, text=True, capture_output=True)
            combined_stderr = (proc.stderr or "") + "\n" + (proc.stdout or "")
            t_build, peak_rss = parse_time_output(combined_stderr)
            llc_loads, llc_misses, miss_rate = parse_perf_output(combined_stderr)
            e_pkg, e_dram = parse_energibridge_csv(eb_csv) if eb_csv.exists() else (0.0, 0.0)

            row = {
                "repo": repo,
                "compiler": compiler,
                "config_tag": tag,
                "iteration": i,
                "exit_code": proc.returncode,
                "t_build_s": t_build,
                "peak_rss_mb": peak_rss,
                "llc_loads": llc_loads,
                "llc_misses": llc_misses,
                "llc_miss_rate_pct": miss_rate,
                "e_pkg_j": e_pkg,
                "e_dram_j": e_dram,
                "temp_before_c": temp_before,
            }
            writer.writerow(row)
            f_out.flush()
            print(f"[{repo} | {tag}] Iter {i}/{runs} -> rc={proc.returncode} | t={t_build}s | RSS={peak_rss}MB | PKG={e_pkg}J | DRAM={e_dram}J")

    print(f"\nResumen guardado en: {summary_csv}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Orquestador experimental TSC vs TSGO")
    parser.add_argument("--repo", required=True, help="Nombre del repo en ~/benchmark_ts/repos")
    parser.add_argument("--compiler", required=True, choices=["ts6", "ts7"])
    parser.add_argument("--project", default=None, help="Ruta relativa al tsconfig (ej. src/tsconfig.json)")
    parser.add_argument("--runs", type=int, default=30)
    parser.add_argument("--checkers", type=int, default=None)
    parser.add_argument("--single-threaded", action="store_true")
    parser.add_argument("--heap-mb", type=int, default=8192)
    args = parser.parse_args()

    run_experiment(args.repo, args.compiler, args.project, args.runs, args.checkers, args.single_threaded, args.heap_mb)
