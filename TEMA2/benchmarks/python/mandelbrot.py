#!/usr/bin/env python3
"""
Actividad II - Benchmark en Python (CPython)
Problema: Generacion del Conjunto de Mandelbrot con poda de cardioide/bulbo
          y clasificacion de escape (implementacion escalar pura).
Grupo Index-Zero - Lenguajes y Compiladores (UNEG 2026-II)
"""

import sys
import time

X_MIN: float = -2.0
X_MAX: float = 1.0
Y_MIN: float = -1.25
Y_MAX: float = 1.25


def en_cardioide_o_bulbo(cx: float, cy: float) -> bool:
    """Comprueba analiticamente si el punto pertenece al cardioide o al bulbo de periodo 2."""
    dx = cx - 0.25
    q = dx * dx + cy * cy
    if q * (q + dx) <= 0.25 * cy * cy:
        return True

    bx = cx + 1.0
    if bx * bx + cy * cy <= 0.0625:
        return True

    return False


def calcular_escape(cx: float, cy: float, max_iter: int) -> int:
    """Calcula el numero de iteraciones antes de que |z|^2 supere 4.0."""
    if en_cardioide_o_bulbo(cx, cy):
        return max_iter

    zx = 0.0
    zy = 0.0
    it = 0

    while it < max_iter:
        zx2 = zx * zx
        zy2 = zy * zy
        if zx2 + zy2 > 4.0:
            break
        zy = 2.0 * zx * zy + cy
        zx = zx2 - zy2 + cx
        it += 1

    return it


def ejecutar_mandelbrot(ancho: int, alto: int, max_iter: int) -> tuple[int, int, int, int]:
    """Genera la matriz completa de iteraciones y clasifica cada punto."""
    total_celdas = ancho * alto
    matriz: list[int] = [0] * total_celdas

    rango_x = X_MAX - X_MIN
    rango_y = Y_MAX - Y_MIN
    denom_x = float(ancho - 1)
    denom_y = float(alto - 1)

    idx = 0
    for fila in range(alto):
        cy = Y_MIN + rango_y * float(fila) / denom_y
        for col in range(ancho):
            cx = X_MIN + rango_x * float(col) / denom_x
            matriz[idx] = calcular_escape(cx, cy, max_iter)
            idx += 1

    checksum = 0
    interior = 0
    frontera_lenta = 0
    escape_rapido = 0

    for valor in matriz:
        checksum += valor
        if valor == max_iter:
            interior += 1
        elif valor >= 50:
            frontera_lenta += 1
        else:
            escape_rapido += 1

    return checksum, interior, frontera_lenta, escape_rapido


def main() -> None:
    ancho = int(sys.argv[1]) if len(sys.argv) > 1 else 800
    alto = int(sys.argv[2]) if len(sys.argv) > 2 else 800
    max_iter = int(sys.argv[3]) if len(sys.argv) > 3 else 300

    if ancho < 2 or alto < 2 or max_iter < 1:
        raise ValueError("Parametros invalidos: requiere ancho >= 2, alto >= 2 y max_iter >= 1")

    inicio = time.perf_counter_ns()
    checksum, interior, frontera_lenta, escape_rapido = ejecutar_mandelbrot(
        ancho, alto, max_iter
    )
    fin = time.perf_counter_ns()

    tiempo_ms = (fin - inicio) / 1_000_000.0
    print(
        f"RESULT lang=python width={ancho} height={alto} max_iter={max_iter} "
        f"time_ms={tiempo_ms:.3f} checksum={checksum} interior={interior} "
        f"frontera_lenta={frontera_lenta} escape_rapido={escape_rapido}"
    )


if __name__ == "__main__":
    main()
