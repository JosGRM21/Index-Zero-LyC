#!/usr/bin/env bash
# Orquestador reproducible de benchmarking para Actividad II (R, Python, Rust y Mojo)
# Ejecuta warm-up + N corridas por lenguaje, valida checksum identico, mide tiempo
# interno de ejecucion (ms) y memoria pico RSS (MB) via /usr/bin/time -v.
# Guarda el resultado consolidado en TEMA2/benchmarks/results/results.json
#
# Uso: bash TEMA2/benchmarks/scripts/run_benchmarks.sh [WIDTH] [HEIGHT] [MAX_ITER] [RUNS]

set -euo pipefail

export PATH="$HOME/.cargo/bin:$HOME/.pixi/bin:$PATH"

WIDTH="${1:-800}"
HEIGHT="${2:-800}"
MAX_ITER="${3:-300}"
RUNS="${4:-5}"

if ! [[ "${WIDTH}" =~ ^[0-9]+$ && "${HEIGHT}" =~ ^[0-9]+$ && "${MAX_ITER}" =~ ^[0-9]+$ && "${RUNS}" =~ ^[0-9]+$ ]] \
   || (( WIDTH < 2 || HEIGHT < 2 || MAX_ITER < 1 || RUNS < 1 )); then
    echo "ERROR: Parametros invalidos. Uso: bash run_benchmarks.sh [WIDTH>=2] [HEIGHT>=2] [MAX_ITER>=1] [RUNS>=1]" >&2
    exit 1
fi

for cmd in Rscript python3 cargo rustc pixi; do
    if ! command -v "${cmd}" >/dev/null 2>&1; then
        echo "ERROR: Falta '${cmd}'. Ejecuta primero: bash TEMA2/benchmarks/scripts/setup_env_linux.sh" >&2
        exit 1
    fi
done

if [[ ! -x /usr/bin/time ]]; then
    echo "ERROR: Falta '/usr/bin/time'. Ejecuta primero: bash TEMA2/benchmarks/scripts/setup_env_linux.sh" >&2
    exit 1
fi

TMP_TIME=""
cleanup() {
    if [[ -n "${TMP_TIME}" && -f "${TMP_TIME}" ]]; then
        rm -f "${TMP_TIME}"
    fi
}
trap cleanup EXIT

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BENCH_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
RESULTS_DIR="${BENCH_DIR}/results"
mkdir -p "${RESULTS_DIR}"

echo "================================================================"
echo "  Benchmark Actividad II - Mandelbrot (${WIDTH}x${HEIGHT}, max=${MAX_ITER}, corridas=${RUNS})"
echo "================================================================"

echo "[1/4] Compilando Rust en modo release (opt-level=3, LTO)..."
pushd "${BENCH_DIR}/rust" >/dev/null
cargo build --release --quiet
RUST_BIN="${BENCH_DIR}/rust/target/release/mandelbrot_rust"
popd >/dev/null

echo "[2/4] Compilando Mojo a binario nativo (MLIR + LLVM, IEEE-754 estricto)..."
pushd "${BENCH_DIR}/mojo" >/dev/null
MOJO_BIN="${BENCH_DIR}/mojo/mandelbrot_mojo"
pixi run mojo build --fp-mode contract=off mandelbrot.mojo -o "${MOJO_BIN}"
popd >/dev/null

echo "[3/4] Ejecutando warm-up y ${RUNS} corridas medidas por lenguaje..."

RAW_LOG="${RESULTS_DIR}/raw_runs.jsonl"
: > "${RAW_LOG}"

run_suite() {
    local lang="$1"
    shift
    echo ""
    echo ">>> Evaluando ${lang}..."

    # 1 corrida de warm-up (no contabilizada)
    local warm_out
    warm_out=$("$@" "${WIDTH}" "${HEIGHT}" "${MAX_ITER}")
    echo "    [warm-up] ${warm_out}"

    for r in $(seq 1 "${RUNS}"); do
        TMP_TIME="$(mktemp)"
        local out
        out=$(/usr/bin/time -v -o "${TMP_TIME}" "$@" "${WIDTH}" "${HEIGHT}" "${MAX_ITER}")
        local max_rss_kb
        max_rss_kb=$(awk -F': ' '/Maximum resident set size/ {print $2}' "${TMP_TIME}" | tr -d '[:space:]')
        rm -f "${TMP_TIME}"
        TMP_TIME=""

        echo "    [run ${r}/${RUNS}] ${out} | rss_kb=${max_rss_kb}"
        python3 - "${lang}" "${r}" "${out}" "${max_rss_kb}" >> "${RAW_LOG}" <<'PYEOF'
import json, sys
lang, run_idx, raw_out, rss_raw = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4].strip()
result_lines = [ln.strip() for ln in raw_out.splitlines() if ln.strip().startswith("RESULT ")]
if not result_lines:
    print(f"ERROR: No se encontro linea RESULT en salida de {lang}: {raw_out!r}", file=sys.stderr)
    sys.exit(1)
if not rss_raw.isdigit():
    print(f"ERROR: No se pudo leer Maximum resident set size para {lang}: {rss_raw!r}", file=sys.stderr)
    sys.exit(1)
rss_kb = int(rss_raw)
fields = {}
for tok in result_lines[-1].split():
    if "=" in tok:
        k, v = tok.split("=", 1)
        fields[k] = v
rec = {
    "lang": lang,
    "run": run_idx,
    "width": int(fields["width"]),
    "height": int(fields["height"]),
    "max_iter": int(fields["max_iter"]),
    "time_ms": float(fields["time_ms"]),
    "rss_mb": round(rss_kb / 1024.0, 3),
    "checksum": int(fields["checksum"]),
    "interior": int(fields["interior"]),
    "frontera_lenta": int(fields["frontera_lenta"]),
    "escape_rapido": int(fields["escape_rapido"]),
}
print(json.dumps(rec))
PYEOF
    done
}

run_suite "r" Rscript "${BENCH_DIR}/r/mandelbrot.R"
run_suite "python" python3 "${BENCH_DIR}/python/mandelbrot.py"
run_suite "rust" "${RUST_BIN}"
(
    trap cleanup EXIT
    export LD_LIBRARY_PATH="${BENCH_DIR}/mojo/.pixi/envs/default/lib:${LD_LIBRARY_PATH:-}"
    run_suite "mojo" "${MOJO_BIN}"
)

echo ""
echo "[4/4] Consolidando resultados, validando checksums y capturando hardware..."

python3 - "${RAW_LOG}" "${RESULTS_DIR}/results.json" "${BENCH_DIR}/mojo" "${WIDTH}" "${HEIGHT}" "${MAX_ITER}" "${RUNS}" <<'PYEOF'
import datetime, json, os, platform, statistics, subprocess, sys

raw_path, out_path, mojo_dir, width, height, max_iter, runs = sys.argv[1:8]

def cmd_out(cmd, cwd=None, merge_stderr=True):
    try:
        err = subprocess.STDOUT if merge_stderr else subprocess.DEVNULL
        out = subprocess.check_output(cmd, stderr=err, text=True, cwd=cwd).strip()
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        return lines[0] if lines else "N/D"
    except Exception as exc:
        return f"N/D ({exc})"

cpu_model = "Desconocido"
cpu_cores = os.cpu_count() or 0
try:
    with open("/proc/cpuinfo", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break
except OSError:
    pass

ram_gb = 0.0
try:
    with open("/proc/meminfo", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("MemTotal:"):
                kb = int(line.split()[1])
                ram_gb = round(kb / (1024 * 1024), 2)
                break
except OSError:
    pass

os_pretty = platform.platform()
try:
    with open("/etc/os-release", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("PRETTY_NAME="):
                os_pretty = line.split("=", 1)[1].strip().strip('"')
                break
except OSError:
    pass

records = []
with open(raw_path, encoding="utf-8") as fh:
    for line in fh:
        if line.strip():
            records.append(json.loads(line))

checksums = {(r["checksum"], r["interior"], r["frontera_lenta"], r["escape_rapido"]) for r in records}
if len(checksums) != 1:
    print("ERROR CRITICO: Los checksums no coinciden entre los lenguajes:", checksums, file=sys.stderr)
    sys.exit(1)

checksum_tuple = next(iter(checksums))

by_lang = {}
for r in records:
    by_lang.setdefault(r["lang"], []).append(r)

summary = {}
for lang in ["r", "python", "rust", "mojo"]:
    items = by_lang[lang]
    times = [x["time_ms"] for x in items]
    rss_vals = [x["rss_mb"] for x in items]
    summary[lang] = {
        "mean_ms": round(statistics.mean(times), 3),
        "median_ms": round(statistics.median(times), 3),
        "stdev_ms": round(statistics.stdev(times), 3) if len(times) > 1 else 0.0,
        "min_ms": round(min(times), 3),
        "max_ms": round(max(times), 3),
        "peak_rss_mb": round(max(rss_vals), 2),
        "mean_rss_mb": round(statistics.mean(rss_vals), 2),
        "runs_ms": times,
        "runs_rss_mb": rss_vals,
    }

baseline_r = summary["r"]["mean_ms"]
for lang in ["r", "python", "rust", "mojo"]:
    mean_val = summary[lang]["mean_ms"]
    summary[lang]["speedup_vs_r"] = round(baseline_r / mean_val, 2) if mean_val > 0 else None

payload = {
    "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "parameters": {
        "width": int(width),
        "height": int(height),
        "max_iter": int(max_iter),
        "runs": int(runs),
        "warmup_runs": 1,
    },
    "verification": {
        "all_match": True,
        "checksum": checksum_tuple[0],
        "interior": checksum_tuple[1],
        "frontera_lenta": checksum_tuple[2],
        "escape_rapido": checksum_tuple[3],
    },
    "environment": {
        "cpu_model": cpu_model,
        "logical_cores": cpu_cores,
        "ram_gb": ram_gb,
        "os": os_pretty,
        "kernel": platform.release(),
        "architecture": platform.machine(),
        "versions": {
            "r": cmd_out(["Rscript", "--version"]),
            "python": cmd_out(["python3", "--version"]),
            "rust": cmd_out(["rustc", "--version"]),
            "mojo": cmd_out(["pixi", "run", "mojo", "--version"], cwd=mojo_dir, merge_stderr=False),
        },
    },
    "summary": summary,
}

with open(out_path, "w", encoding="utf-8") as fh:
    json.dump(payload, fh, indent=2, ensure_ascii=False)

print("\n=== VALIDACION EXITOSA: CHECKSUM IDENTICO EN LOS 4 LENGUAJES ===")
print(f"Checksum={checksum_tuple[0]} | Interior={checksum_tuple[1]} | Frontera={checksum_tuple[2]} | Rapido={checksum_tuple[3]}")
print("\nResumen:")
for lang in ["r", "python", "rust", "mojo"]:
    s = summary[lang]
    print(f"  {lang.upper():6s} -> {s['mean_ms']:10.3f} ms (± {s['stdev_ms']:.3f} ms) | RSS pico: {s['peak_rss_mb']:6.2f} MB | Speedup vs R: {s['speedup_vs_r']}x")
print(f"\nArchivo guardado en: {out_path}")
PYEOF

echo ""
echo "Resultados guardados en: ${RESULTS_DIR}/results.json"
