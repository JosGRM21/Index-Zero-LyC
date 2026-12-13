# Tema 2: Los Lenguajes de Programación

**Universidad Nacional Experimental de Guayana (UNEG)**  
**Asignatura:** Lenguajes y Compiladores (2026-II)  
**Docente:** Ing. Félix Márquez, Msc.  
**Grupo:** Index-Zero (Albanis Arevalo, Josnaiker Rivas, Erika Gelvez, Nelson Bueno)

---

## Estructura de la Carpeta `TEMA2/`

```text
TEMA2/
├── README.md                              # Esta guía de compilación y reproducción
├── Informe_Tema2_IndexZero.pdf            # Informe final exportado para entrega (APA 7)
├── enlace_video.txt                       # Enlace al video de defensa técnica (Fase II)
├── benchmarks/                            # Actividad II: código fuente en los 4 lenguajes + scripts
│   ├── r/mandelbrot.R
│   ├── python/mandelbrot.py
│   ├── rust/                              # Proyecto Cargo (opt-level=3, LTO)
│   ├── mojo/                              # Proyecto Pixi + Mojo (MLIR + LLVM)
│   ├── scripts/
│   │   ├── setup_env_linux.sh             # Instala R, Python, Rust y Mojo en Ubuntu/Codespaces
│   │   └── run_benchmarks.sh              # Ejecuta warm-up + 5 corridas, valida checksum y mide RSS
│   └── results/
│       └── results.json                   # Resultados medidos del benchmark controlado
└── dsl_aero_l/                            # Actividad III: especificación y programas de AERO-L
    ├── gramatica_aero_l.ebnf
    ├── escenario_a_evasion_bateria.aero
    ├── escenario_b_entrega_entorno.aero
    └── validar_aero_l.py                  # Validador léxico, sintáctico LL(1) y semántico
```

---

## Requisitos del Sistema

- **Sistema operativo:** Ubuntu 24.04 LTS o distribución Linux compatible (`x86_64` con soporte de instrucciones **AVX2** / `x86-64-v3`, obligatorio para el compilador de **Mojo**; en Windows o hardware antiguo sin AVX2 se recomienda ejecutar todo desde **GitHub Codespaces**).
- **Herramientas requeridas:** `Rscript` (GNU R), `python3` (Python 3.10+), `rustc` / `cargo` (Rust), `pixi` + `mojo` (Mojo SDK) y `/usr/bin/time` (GNU time para medición de memoria pico RSS).

---

## Instalación y Configuración de los Entornos

### Opción A: Instalación Automática (Recomendada en Ubuntu / GitHub Codespaces)

1. Abre una terminal en la raíz del repositorio (en GitHub Codespaces: **`<> Code`** -> **`Codespaces`** -> **`Create codespace on master`**).
2. Ejecuta el script de preparación:
```bash
bash TEMA2/benchmarks/scripts/setup_env_linux.sh
```
Este script verifica el soporte AVX2 en `/proc/cpuinfo`, instala `r-base`, `python3`, `time`, `build-essential` y `curl`, configura **Rust** (`rustup`), instala **Pixi** y descarga **Mojo** según `TEMA2/benchmarks/mojo/pixi.toml`.

### Opción B: Instalación Manual Paso a Paso (Ubuntu / Debian)

Si deseas configurar cada entorno manualmente sin usar el script automático:

1. **Verificar soporte AVX2 en el procesador** (necesario para Mojo):
   ```bash
   grep -q "avx2" /proc/cpuinfo && echo "CPU compatible con Mojo" || echo "Sin soporte AVX2"
   ```
2. **Instalar GNU R, Python 3 y utilidades base del sistema** (`time` y `build-essential` para enlazar binarios nativos):
   ```bash
   sudo apt-get update
   sudo apt-get install -y r-base python3 time build-essential curl
   ```
3. **Instalar Rust (`rustc` y `cargo`)** mediante `rustup`:
   ```bash
   curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
   export PATH="$HOME/.cargo/bin:$PATH"
   ```
4. **Instalar Pixi y el entorno de Mojo** (declarado en `TEMA2/benchmarks/mojo/pixi.toml`):
   ```bash
   curl -fsSL https://pixi.sh/install.sh | bash
   export PATH="$HOME/.pixi/bin:$PATH"
   cd TEMA2/benchmarks/mojo && pixi install && cd ../../..
   ```
5. **Comprobar que todos los entornos responden correctamente:**
   ```bash
   Rscript --version
   python3 --version
   rustc --version
   (cd TEMA2/benchmarks/mojo && pixi run mojo --version)
   /usr/bin/time --version
   ```

---

## Reproducción del Escenario de Benchmarking (Actividad II)

Para compilar los binarios nativos y ejecutar el protocolo completo (1 corrida de *warm-up* + 5 corridas medidas por lenguaje sobre la malla `800×800`, `max_iter=300`):
```bash
bash TEMA2/benchmarks/scripts/run_benchmarks.sh
```
El orquestador realiza automáticamente:
- Compilación previa de **Rust** (`cargo build --release` con `opt-level=3` y LTO) y **Mojo** (`pixi run mojo build --fp-mode contract=off` para paridad estricta IEEE-754).
- **1 corrida de *warm-up*** + **5 corridas medidas** para R, Python, Rust y Mojo.
- Validación estricta de que los 4 lenguajes devuelven exactamente el mismo *checksum* (`41851154`, `interior=129337`, `frontera_lenta=6075`, `escape_rapido=504588`).
- Captura de hardware (`CPU`, núcleos, RAM, SO/kernel, versiones), tiempos promedio/desviación estándar en milisegundos y consumo de memoria pico RSS (MB) mediante `/usr/bin/time -v`.
- Exportación de todos los datos en `TEMA2/benchmarks/results/results.json`.

---

## Ejecución Manual Individual (Opcional)

| Lenguaje | Compilación | Ejecución directa (`800×800`, `max_iter=300`) |
| :--- | :--- | :--- |
| **R** | Interpretado | `Rscript TEMA2/benchmarks/r/mandelbrot.R 800 800 300` |
| **Python** | Interpretado | `python3 TEMA2/benchmarks/python/mandelbrot.py 800 800 300` |
| **Rust** | `cargo build --release --manifest-path TEMA2/benchmarks/rust/Cargo.toml` | `./TEMA2/benchmarks/rust/target/release/mandelbrot_rust 800 800 300` |
| **Mojo** | `cd TEMA2/benchmarks/mojo && pixi run mojo build --fp-mode contract=off mandelbrot.mojo -o mandelbrot_mojo` | `LD_LIBRARY_PATH=TEMA2/benchmarks/mojo/.pixi/envs/default/lib ./TEMA2/benchmarks/mojo/mandelbrot_mojo 800 800 300` |

---

## Validación del DSL `AERO-L` (Actividad III)

Para comprobar que los dos escenarios operativos cumplen la gramática formal en `TEMA2/dsl_aero_l/gramatica_aero_l.ebnf`, la coherencia dimensional/de tipos físicos y el invariante de armado/desarmado seguro de motores:
```bash
python3 TEMA2/dsl_aero_l/validar_aero_l.py
```

Para ejecutar también la batería de pruebas negativas del analizador léxico, sintáctico y semántico:
```bash
python3 TEMA2/dsl_aero_l/validar_aero_l.py --self-test
```
