#!/usr/bin/env bash
# Script de preparacion del entorno unificado en Linux x86-64-v3 (GitHub Codespaces / Ubuntu)
# Instala y verifica: GNU R, Python 3, Rust (cargo/rustc), Mojo (via pixi) y GNU time.
# Uso: bash TEMA2/benchmarks/scripts/setup_env_linux.sh

set -euo pipefail

export PATH="$HOME/.cargo/bin:$HOME/.pixi/bin:$PATH"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BENCH_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

echo "================================================================"
echo "  Preparando entorno de benchmarking (R, Python, Rust y Mojo)   "
echo "================================================================"

echo "[1/5] Verificando soporte de CPU AVX2 (requerido por Mojo)..."
if grep -q "avx2" /proc/cpuinfo; then
    echo "  OK: CPU con soporte AVX2 detectado."
else
    echo "  ADVERTENCIA: No se detecto flag avx2 en /proc/cpuinfo. Mojo puede fallar en esta CPU."
fi

echo "[2/5] Instalando paquetes base del sistema (r-base, time, build-essential, python3)..."
sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq r-base time build-essential curl python3

echo "[3/5] Verificando / instalando Rust (rustc y cargo)..."
if ! command -v cargo >/dev/null 2>&1; then
    curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
    export PATH="$HOME/.cargo/bin:$PATH"
fi

echo "[4/5] Verificando / instalando Pixi y Mojo..."
if ! command -v pixi >/dev/null 2>&1; then
    curl -fsSL https://pixi.sh/install.sh | bash
    export PATH="$HOME/.pixi/bin:$PATH"
fi

pushd "${BENCH_DIR}/mojo" >/dev/null
pixi install
popd >/dev/null

echo "[5/5] Resumen de versiones instaladas:"
echo "  R      : $(Rscript --version 2>&1 | awk 'NR==1')"
echo "  Python : $(python3 --version)"
echo "  Rust   : $(rustc --version)"
echo "  Mojo   : $(cd "${BENCH_DIR}/mojo" && pixi run mojo --version 2>/dev/null | awk 'NR==1')"
echo "  Time   : $(/usr/bin/time --version 2>&1 | awk 'NR==1')"
echo ""
echo "Entorno listo. Ahora ejecuta:"
echo "  bash TEMA2/benchmarks/scripts/run_benchmarks.sh"
