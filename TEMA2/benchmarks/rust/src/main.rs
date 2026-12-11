// Actividad II - Benchmark en Rust (LLVM AOT)
// Problema: Generacion del Conjunto de Mandelbrot con poda de cardioide/bulbo
//           y clasificacion de escape (implementacion escalar pura).
// Grupo Index-Zero - Lenguajes y Compiladores (UNEG 2026-II)

use std::env;
use std::hint::black_box;
use std::time::Instant;

const X_MIN: f64 = -2.0;
const X_MAX: f64 = 1.0;
const Y_MIN: f64 = -1.25;
const Y_MAX: f64 = 1.25;

#[inline]
fn en_cardioide_o_bulbo(cx: f64, cy: f64) -> bool {
    let dx = cx - 0.25;
    let q = dx * dx + cy * cy;
    if q * (q + dx) <= 0.25 * cy * cy {
        return true;
    }

    let bx = cx + 1.0;
    if bx * bx + cy * cy <= 0.0625 {
        return true;
    }

    false
}

#[inline]
fn calcular_escape(cx: f64, cy: f64, max_iter: u32) -> u32 {
    if en_cardioide_o_bulbo(cx, cy) {
        return max_iter;
    }

    let mut zx: f64 = 0.0;
    let mut zy: f64 = 0.0;
    let mut it: u32 = 0;

    while it < max_iter {
        let zx2 = zx * zx;
        let zy2 = zy * zy;
        if zx2 + zy2 > 4.0 {
            break;
        }
        zy = 2.0 * zx * zy + cy;
        zx = zx2 - zy2 + cx;
        it += 1;
    }

    it
}

fn ejecutar_mandelbrot(ancho: usize, alto: usize, max_iter: u32) -> (u64, u64, u64, u64) {
    let total_celdas = ancho * alto;
    let mut matriz: Vec<u32> = vec![0; total_celdas];

    let rango_x = X_MAX - X_MIN;
    let rango_y = Y_MAX - Y_MIN;
    let denom_x = (ancho - 1) as f64;
    let denom_y = (alto - 1) as f64;

    let mut idx: usize = 0;
    for fila in 0..alto {
        let cy = Y_MIN + rango_y * (fila as f64) / denom_y;
        for col in 0..ancho {
            let cx = X_MIN + rango_x * (col as f64) / denom_x;
            matriz[idx] = calcular_escape(cx, cy, max_iter);
            idx += 1;
        }
    }

    // Evita que LLVM elimine la asignacion en memoria de la matriz completa.
    let matriz_ref = black_box(&matriz);

    let mut checksum: u64 = 0;
    let mut interior: u64 = 0;
    let mut frontera_lenta: u64 = 0;
    let mut escape_rapido: u64 = 0;

    for &valor in matriz_ref.iter() {
        checksum += valor as u64;
        if valor == max_iter {
            interior += 1;
        } else if valor >= 50 {
            frontera_lenta += 1;
        } else {
            escape_rapido += 1;
        }
    }

    (checksum, interior, frontera_lenta, escape_rapido)
}

fn parse_arg<T: std::str::FromStr>(args: &[String], idx: usize, default: T) -> T {
    match args.get(idx) {
        None => default,
        Some(raw) => raw.parse::<T>().unwrap_or_else(|_| {
            eprintln!("Error: argumento invalido en posicion {}: '{}'", idx, raw);
            std::process::exit(1);
        }),
    }
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let ancho: usize = parse_arg(&args, 1, 800);
    let alto: usize = parse_arg(&args, 2, 800);
    let max_iter: u32 = parse_arg(&args, 3, 300);

    if ancho < 2 || alto < 2 || max_iter < 1 {
        eprintln!("Parametros invalidos: requiere ancho >= 2, alto >= 2 y max_iter >= 1");
        std::process::exit(1);
    }

    let inicio = Instant::now();
    let (checksum, interior, frontera_lenta, escape_rapido) =
        ejecutar_mandelbrot(black_box(ancho), black_box(alto), black_box(max_iter));
    let duracion = inicio.elapsed();

    let tiempo_ms = duracion.as_secs_f64() * 1000.0;
    println!(
        "RESULT lang=rust width={} height={} max_iter={} time_ms={:.3} checksum={} interior={} frontera_lenta={} escape_rapido={}",
        ancho, alto, max_iter, tiempo_ms, checksum, interior, frontera_lenta, escape_rapido
    );
}
