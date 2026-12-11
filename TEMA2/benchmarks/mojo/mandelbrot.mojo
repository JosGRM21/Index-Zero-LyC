# Actividad II - Benchmark en Mojo (MLIR + LLVM)
# Problema: Generacion del Conjunto de Mandelbrot con poda de cardioide/bulbo
#           y clasificacion de escape (implementacion escalar pura).
# Grupo Index-Zero - Lenguajes y Compiladores (UNEG 2026-II)

from std.benchmark import keep
from std.sys import argv
from std.time import perf_counter_ns

comptime X_MIN: Float64 = -2.0
comptime X_MAX: Float64 = 1.0
comptime Y_MIN: Float64 = -1.25
comptime Y_MAX: Float64 = 1.25


def en_cardioide_o_bulbo(cx: Float64, cy: Float64) -> Bool:
    """Comprueba analiticamente si el punto pertenece al cardioide o al bulbo de periodo 2."""
    var dx = cx - 0.25
    var q = dx * dx + cy * cy
    if q * (q + dx) <= 0.25 * cy * cy:
        return True

    var bx = cx + 1.0
    if bx * bx + cy * cy <= 0.0625:
        return True

    return False


def calcular_escape(cx: Float64, cy: Float64, max_iter: UInt32) -> UInt32:
    """Calcula el numero de iteraciones antes de que |z|^2 supere 4.0."""
    if en_cardioide_o_bulbo(cx, cy):
        return max_iter

    var zx: Float64 = 0.0
    var zy: Float64 = 0.0
    var it: UInt32 = 0

    while it < max_iter:
        var zx2 = zx * zx
        var zy2 = zy * zy
        if zx2 + zy2 > 4.0:
            break
        zy = 2.0 * zx * zy + cy
        zx = zx2 - zy2 + cx
        it += 1

    return it


def ejecutar_mandelbrot(
    ancho: Int, alto: Int, max_iter: UInt32
) -> Tuple[Int64, Int64, Int64, Int64]:
    """Genera la matriz completa de iteraciones y clasifica cada punto."""
    var total_celdas = ancho * alto
    var matriz = List[UInt32](length=total_celdas, fill=0)

    var rango_x = X_MAX - X_MIN
    var rango_y = Y_MAX - Y_MIN
    var denom_x = Float64(ancho - 1)
    var denom_y = Float64(alto - 1)

    var idx: Int = 0
    for fila in range(alto):
        var cy = Y_MIN + rango_y * Float64(fila) / denom_y
        for col in range(ancho):
            var cx = X_MIN + rango_x * Float64(col) / denom_x
            matriz[idx] = calcular_escape(cx, cy, max_iter)
            idx += 1

    # Evita que MLIR/LLVM elimine la asignacion en memoria de la matriz completa.
    keep(matriz.unsafe_ptr())

    var checksum: Int64 = 0
    var interior: Int64 = 0
    var frontera_lenta: Int64 = 0
    var escape_rapido: Int64 = 0

    for i in range(len(matriz)):
        var valor = matriz[i]
        checksum += Int64(valor)
        if valor == max_iter:
            interior += 1
        elif valor >= 50:
            frontera_lenta += 1
        else:
            escape_rapido += 1

    return (checksum, interior, frontera_lenta, escape_rapido)


def main() raises:
    var args = argv()
    var ancho: Int = 800
    var alto: Int = 800
    var max_iter_int: Int = 300

    if len(args) > 1:
        ancho = Int(args[1])
    if len(args) > 2:
        alto = Int(args[2])
    if len(args) > 3:
        max_iter_int = Int(args[3])

    if ancho < 2 or alto < 2 or max_iter_int < 1:
        raise Error("Parametros invalidos: requiere ancho >= 2, alto >= 2 y max_iter >= 1")

    var max_iter = UInt32(max_iter_int)

    var inicio = perf_counter_ns()
    var res = ejecutar_mandelbrot(ancho, alto, max_iter)
    var fin = perf_counter_ns()

    var tiempo_ms = Float64(fin - inicio) / 1_000_000.0
    print(
        "RESULT lang=mojo width=", ancho,
        " height=", alto,
        " max_iter=", max_iter,
        " time_ms=", tiempo_ms,
        " checksum=", res[0],
        " interior=", res[1],
        " frontera_lenta=", res[2],
        " escape_rapido=", res[3],
        sep="",
    )
