#!/usr/bin/env Rscript
# Actividad II - Benchmark en R (GNU R)
# Problema: Generacion del Conjunto de Mandelbrot con poda de cardioide/bulbo
#           y clasificacion de escape (implementacion escalar pura).
# Grupo Index-Zero - Lenguajes y Compiladores (UNEG 2026-II)

X_MIN <- -2.0
X_MAX <- 1.0
Y_MIN <- -1.25
Y_MAX <- 1.25

en_cardioide_o_bulbo <- function(cx, cy) {
  dx <- cx - 0.25
  q <- dx * dx + cy * cy
  if (q * (q + dx) <= 0.25 * cy * cy) {
    return(TRUE)
  }

  bx <- cx + 1.0
  if (bx * bx + cy * cy <= 0.0625) {
    return(TRUE)
  }

  return(FALSE)
}

calcular_escape <- function(cx, cy, max_iter) {
  if (en_cardioide_o_bulbo(cx, cy)) {
    return(max_iter)
  }

  zx <- 0.0
  zy <- 0.0
  it <- 0L

  while (it < max_iter) {
    zx2 <- zx * zx
    zy2 <- zy * zy
    if (zx2 + zy2 > 4.0) {
      break
    }
    zy <- 2.0 * zx * zy + cy
    zx <- zx2 - zy2 + cx
    it <- it + 1L
  }

  return(it)
}

ejecutar_mandelbrot <- function(ancho, alto, max_iter) {
  total_celdas <- ancho * alto
  matriz <- integer(total_celdas)

  rango_x <- X_MAX - X_MIN
  rango_y <- Y_MAX - Y_MIN
  denom_x <- as.numeric(ancho - 1L)
  denom_y <- as.numeric(alto - 1L)

  idx <- 1L
  for (fila in 0L:(alto - 1L)) {
    cy <- Y_MIN + rango_y * as.numeric(fila) / denom_y
    for (col in 0L:(ancho - 1L)) {
      cx <- X_MIN + rango_x * as.numeric(col) / denom_x
      matriz[idx] <- calcular_escape(cx, cy, max_iter)
      idx <- idx + 1L
    }
  }

  # Usamos numeric (doble precision IEEE-754, exacta hasta 2^53) para evitar
  # desbordamiento de enteros de 32 bits en R al acumular el checksum.
  checksum <- 0.0
  interior <- 0L
  frontera_lenta <- 0L
  escape_rapido <- 0L

  for (valor in matriz) {
    checksum <- checksum + valor
    if (valor == max_iter) {
      interior <- interior + 1L
    } else if (valor >= 50L) {
      frontera_lenta <- frontera_lenta + 1L
    } else {
      escape_rapido <- escape_rapido + 1L
    }
  }

  list(
    checksum = checksum,
    interior = interior,
    frontera_lenta = frontera_lenta,
    escape_rapido = escape_rapido
  )
}

main <- function() {
  args <- commandArgs(trailingOnly = TRUE)
  ancho <- if (length(args) >= 1L) suppressWarnings(as.integer(args[1])) else 800L
  alto <- if (length(args) >= 2L) suppressWarnings(as.integer(args[2])) else 800L
  max_iter <- if (length(args) >= 3L) suppressWarnings(as.integer(args[3])) else 300L

  if (is.na(ancho) || is.na(alto) || is.na(max_iter) || ancho < 2L || alto < 2L || max_iter < 1L) {
    stop("Parametros invalidos: requiere ancho >= 2, alto >= 2 y max_iter >= 1")
  }

  inicio <- proc.time()[["elapsed"]]
  res <- ejecutar_mandelbrot(ancho, alto, max_iter)
  fin <- proc.time()[["elapsed"]]

  tiempo_ms <- (fin - inicio) * 1000.0
  cat(sprintf(
    "RESULT lang=r width=%d height=%d max_iter=%d time_ms=%.3f checksum=%.0f interior=%d frontera_lenta=%d escape_rapido=%d\n",
    ancho, alto, max_iter, tiempo_ms,
    res$checksum, res$interior, res$frontera_lenta, res$escape_rapido
  ))
}

main()
