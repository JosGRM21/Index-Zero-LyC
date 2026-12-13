#!/usr/bin/env python3
"""
Validador Lexico, Sintactico (Parser Descendente Recursivo LL(1)) y Semantico
para el DSL AERO-L.
Verifica alfabeto, catalogo de tokens, gramatica formal (gramatica_aero_l.ebnf),
coherencia dimensional/de tipos fisicos e invariantes de propulsion.
Grupo Index-Zero - Lenguajes y Compiladores (UNEG 2026-II)
"""

import re
import sys
from dataclasses import dataclass
from pathlib import Path

KEYWORDS = {
    "mision", "fin_mision", "const", "var",
    "si", "entonces", "sino_si", "sino", "fin_si",
    "mientras", "hacer", "fin_mientras",
    "repetir", "hasta", "detener_ciclo",
    "Y", "O", "NO", "verdadero", "falso",
}

NUMERIC_TYPES = {"NUM", "DIST_M", "PCT", "VOLT", "TEMP_C", "VEL_MS", "TIME_S"}

UNIT_TO_TYPE = {
    "m/s": "VEL_MS",
    "m": "DIST_M",
    "%": "PCT",
    "V": "VOLT",
    "C": "TEMP_C",
    "s": "TIME_S",
}

# Firma de cada primitiva: ((tipos_de_parametros...), tipo_de_retorno)
PRIMITIVE_SIGNATURES: dict[str, tuple[tuple[str, ...], str]] = {
    "armar_motores": ((), "VOID"),
    "desarmar_motores": ((), "VOID"),
    "despegar": (("DIST_M",), "VOID"),
    "aterrizar_seguro": ((), "VOID"),
    "mover_a": (("DIST_M", "DIST_M", "DIST_M"), "VOID"),
    "leer_altitud": ((), "DIST_M"),
    "leer_bateria": ((), "PCT"),
    "leer_voltaje": ((), "VOLT"),
    "leer_temperatura": ((), "TEMP_C"),
    "leer_estabilidad": ((), "BOOL"),
    "distancia_obstaculo": ((), "DIST_M"),
    "activar_retorno_base": ((), "VOID"),
    "liberar_carga": ((), "VOID"),
    "evadir_obstaculo": (("DIST_M", "STR"), "VOID"),
    "ir_punto_espera": (("DIST_M", "DIST_M", "DIST_M"), "VOID"),
    "activar_baliza": ((), "VOID"),
    "registrar_evento": (("STR",), "VOID"),
}
PRIMITIVES = set(PRIMITIVE_SIGNATURES)

FLIGHT_PRIMITIVES = {
    "despegar",
    "mover_a",
    "evadir_obstaculo",
    "ir_punto_espera",
    "activar_retorno_base",
    "aterrizar_seguro",
}

TOKEN_SPEC = [
    ("COMMENT_BLOCK",          r"/\*[\s\S]*?\*/"),
    ("COMMENT_BLOCK_UNCLOSED", r"/\*[\s\S]*"),
    ("COMMENT_LINE",           r"//[^\n]*"),
    ("WS",                     r"[ \t\r\n]+"),
    ("ASSIGN",                 r":="),
    ("OP_REL",                 r"==|!=|<=|>=|<|>"),
    ("OP_ARITH",               r"[+\-*/]"),
    ("LPAREN",                 r"\("),
    ("RPAREN",                 r"\)"),
    ("COMMA",                  r","),
    ("SEMI",                   r";"),
    ("STR",                    r'"(?:[^"\\\n]|\\.)*"'),
    ("NUM_UNIT",               r"[0-9]+(?:\.[0-9]+)?(?:m/s|m|%|V|C|s)(?![A-Za-z0-9_])"),
    ("NUM",                    r"[0-9]+(?:\.[0-9]+)?(?![A-Za-z0-9_%])"),
    ("BAD_NUM",                r"[0-9]+(?:\.[0-9]+)?%?[A-Za-z0-9_]+"),
    ("WORD",                   r"[A-Za-z][A-Za-z0-9_]*"),
    ("MISMATCH",               r"."),
]
MASTER_RE = re.compile("|".join(f"(?P<{name}>{pattern})" for name, pattern in TOKEN_SPEC))


@dataclass
class Token:
    kind: str
    value: str
    line: int
    col: int


def tokenize(code: str) -> list[Token]:
    tokens: list[Token] = []
    line = 1
    line_start = 0
    for m in MASTER_RE.finditer(code):
        kind = m.lastgroup
        val = m.group()
        col = m.start() - line_start + 1
        if kind in ("WS", "COMMENT_BLOCK", "COMMENT_LINE"):
            newlines = val.count("\n")
            if newlines:
                line += newlines
                line_start = m.end() - (len(val) - val.rfind("\n") - 1)
            continue
        if kind == "COMMENT_BLOCK_UNCLOSED":
            raise SyntaxError(f"Error lexico en linea {line}, col {col}: comentario de bloque sin cerrar")
        if kind == "BAD_NUM":
            raise SyntaxError(
                f"Error lexico en linea {line}, col {col}: literal numerico o unidad invalida '{val}'"
            )
        if kind == "MISMATCH":
            raise SyntaxError(f"Error lexico en linea {line}, col {col}: caracter ilegal '{val}'")
        if kind == "WORD":
            if val in ("verdadero", "falso"):
                kind = "BOOL"
            elif val in KEYWORDS:
                kind = f"KW_{val}"
            elif val in PRIMITIVES:
                kind = "PRIMITIVE"
            elif re.fullmatch(r"[a-z][a-z0-9_]*", val):
                kind = "IDENT"
            else:
                raise SyntaxError(
                    f"Error lexico en linea {line}, col {col}: identificador invalido '{val}' "
                    f"(los identificadores de usuario deben iniciar en minuscula)"
                )
        tokens.append(Token(kind, val, line, col))
    tokens.append(Token("EOF", "", line, 1))
    return tokens


def unit_type_of_literal(lexeme: str) -> str:
    for suffix, tname in UNIT_TO_TYPE.items():
        if lexeme.endswith(suffix):
            return tname
    raise ValueError(f"Unidad desconocida en literal '{lexeme}'")


class Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.pos = 0
        self.primitives_used: set[str] = set()
        self.idents_declared: set[str] = set()
        self.consts_declared: set[str] = set()
        self.sym_types: dict[str, str] = {}
        self.loop_depth: int = 0
        self.break_states_stack: list[set[bool]] = []

    def peek(self) -> Token:
        return self.tokens[self.pos]

    def expect(self, kind: str) -> Token:
        tok = self.peek()
        if tok.kind != kind:
            raise SyntaxError(
                f"Error sintactico en linea {tok.line}, col {tok.col}: "
                f"se esperaba {kind}, se encontro {tok.kind} ('{tok.value}')"
            )
        self.pos += 1
        return tok

    def parse_programa(self) -> None:
        self.expect("KW_mision")
        self.expect("IDENT")
        end_states = self.parse_bloque({"KW_fin_mision"}, {False})
        fin_tok = self.expect("KW_fin_mision")
        if True in end_states:
            raise SyntaxError(
                f"Error semantico en linea {fin_tok.line}, col {fin_tok.col}: "
                f"existe al menos una ruta que finaliza la mision sin ejecutar 'desarmar_motores()'"
            )
        self.expect("EOF")

    def parse_bloque(self, stop_kinds: set[str], armed_states: set[bool]) -> set[bool]:
        curr = set(armed_states)
        while self.peek().kind not in stop_kinds:
            curr = self.parse_sentencia(curr)
        return curr

    def parse_sentencia(self, armed_states: set[bool]) -> set[bool]:
        k = self.peek().kind
        if k == "KW_const":
            self.expect("KW_const")
            tok = self.expect("IDENT")
            if tok.value in self.idents_declared:
                raise SyntaxError(
                    f"Error semantico en linea {tok.line}, col {tok.col}: "
                    f"identificador '{tok.value}' ya fue declarado"
                )
            self.expect("ASSIGN")
            expr_type = self.parse_expr()
            if expr_type == "VOID":
                raise SyntaxError(
                    f"Error semantico en linea {tok.line}, col {tok.col}: "
                    f"no se puede inicializar la constante '{tok.value}' con una expresion sin valor"
                )
            self.idents_declared.add(tok.value)
            self.consts_declared.add(tok.value)
            self.sym_types[tok.value] = expr_type
            self.expect("SEMI")
            return armed_states
        elif k == "KW_var":
            self.expect("KW_var")
            tok = self.expect("IDENT")
            if tok.value in self.idents_declared:
                raise SyntaxError(
                    f"Error semantico en linea {tok.line}, col {tok.col}: "
                    f"identificador '{tok.value}' ya fue declarado"
                )
            self.expect("ASSIGN")
            expr_type = self.parse_expr()
            if expr_type == "VOID":
                raise SyntaxError(
                    f"Error semantico en linea {tok.line}, col {tok.col}: "
                    f"no se puede inicializar la variable '{tok.value}' con una expresion sin valor"
                )
            self.idents_declared.add(tok.value)
            self.sym_types[tok.value] = expr_type
            self.expect("SEMI")
            return armed_states
        elif k == "IDENT":
            tok = self.expect("IDENT")
            if tok.value not in self.idents_declared:
                raise SyntaxError(
                    f"Error semantico en linea {tok.line}, col {tok.col}: "
                    f"variable '{tok.value}' no declarada"
                )
            if tok.value in self.consts_declared:
                raise SyntaxError(
                    f"Error semantico en linea {tok.line}, col {tok.col}: "
                    f"no se puede reasignar la constante '{tok.value}'"
                )
            self.expect("ASSIGN")
            expr_type = self.parse_expr()
            expected_type = self.sym_types[tok.value]
            if expr_type != expected_type:
                raise SyntaxError(
                    f"Error semantico en linea {tok.line}, col {tok.col}: "
                    f"incompatibilidad de tipos al asignar a '{tok.value}' "
                    f"(esperado {expected_type}, recibido {expr_type})"
                )
            self.expect("SEMI")
            return armed_states
        elif k == "PRIMITIVE":
            prim_tok, _ = self.parse_llamada_primitiva()
            self.expect("SEMI")
            return self.apply_propulsion_transition(prim_tok, armed_states)
        elif k == "KW_si":
            return self.parse_si(armed_states)
        elif k == "KW_mientras":
            return self.parse_mientras(armed_states)
        elif k == "KW_repetir":
            return self.parse_repetir(armed_states)
        elif k == "KW_detener_ciclo":
            tok = self.expect("KW_detener_ciclo")
            if self.loop_depth <= 0:
                raise SyntaxError(
                    f"Error semantico en linea {tok.line}, col {tok.col}: "
                    f"'detener_ciclo' solo puede usarse dentro de un bucle"
                )
            self.break_states_stack[-1].update(armed_states)
            self.expect("SEMI")
            return set()
        else:
            tok = self.peek()
            raise SyntaxError(
                f"Error sintactico en linea {tok.line}, col {tok.col}: "
                f"sentencia inesperada {tok.kind} ('{tok.value}')"
            )

    def apply_propulsion_transition(self, prim_tok: Token, armed_states: set[bool]) -> set[bool]:
        if not armed_states:
            return set()
        name = prim_tok.value
        if name == "armar_motores":
            if True in armed_states:
                raise SyntaxError(
                    f"Error semantico en linea {prim_tok.line}, col {prim_tok.col}: "
                    f"posible doble armado de motores con 'armar_motores()'"
                )
            return {True}
        if name == "desarmar_motores":
            if False in armed_states:
                raise SyntaxError(
                    f"Error semantico en linea {prim_tok.line}, col {prim_tok.col}: "
                    f"no se puede ejecutar 'desarmar_motores()' con motores potencialmente desarmados"
                )
            return {False}
        if name in FLIGHT_PRIMITIVES and False in armed_states:
            raise SyntaxError(
                f"Error semantico en linea {prim_tok.line}, col {prim_tok.col}: "
                f"la primitiva de vuelo '{name}' requiere haber ejecutado 'armar_motores()'"
            )
        return set(armed_states)

    def parse_si(self, armed_states: set[bool]) -> set[bool]:
        si_tok = self.expect("KW_si")
        cond_type = self.parse_expr()
        if cond_type != "BOOL":
            raise SyntaxError(
                f"Error semantico en linea {si_tok.line}, col {si_tok.col}: "
                f"la condicion de 'si' debe ser BOOL (recibido {cond_type})"
            )
        self.expect("KW_entonces")
        out_states = self.parse_bloque({"KW_sino_si", "KW_sino", "KW_fin_si"}, set(armed_states))
        has_else = False
        while self.peek().kind == "KW_sino_si":
            sino_si_tok = self.expect("KW_sino_si")
            cond_type = self.parse_expr()
            if cond_type != "BOOL":
                raise SyntaxError(
                    f"Error semantico en linea {sino_si_tok.line}, col {sino_si_tok.col}: "
                    f"la condicion de 'sino_si' debe ser BOOL (recibido {cond_type})"
                )
            self.expect("KW_entonces")
            branch_out = self.parse_bloque({"KW_sino_si", "KW_sino", "KW_fin_si"}, set(armed_states))
            out_states.update(branch_out)
        if self.peek().kind == "KW_sino":
            has_else = True
            self.expect("KW_sino")
            else_out = self.parse_bloque({"KW_fin_si"}, set(armed_states))
            out_states.update(else_out)
        if not has_else:
            out_states.update(armed_states)
        self.expect("KW_fin_si")
        return out_states

    def _snapshot_state(self) -> tuple[int, set[str], set[str], dict[str, str]]:
        return (
            self.pos,
            set(self.idents_declared),
            set(self.consts_declared),
            dict(self.sym_types),
        )

    def _restore_state(self, snap: tuple[int, set[str], set[str], dict[str, str]]) -> None:
        self.pos, idents, consts, types = snap
        self.idents_declared = set(idents)
        self.consts_declared = set(consts)
        self.sym_types = dict(types)

    def parse_mientras(self, armed_states: set[bool]) -> set[bool]:
        m_tok = self.expect("KW_mientras")
        cond_type = self.parse_expr()
        if cond_type != "BOOL":
            raise SyntaxError(
                f"Error semantico en linea {m_tok.line}, col {m_tok.col}: "
                f"la condicion de 'mientras' debe ser BOOL (recibido {cond_type})"
            )
        self.expect("KW_hacer")
        self.loop_depth += 1
        snap = self._snapshot_state()
        self.break_states_stack.append(set())
        body_in = set(armed_states)
        body_out = self.parse_bloque({"KW_fin_mientras"}, body_in)
        if not body_out.issubset(body_in):
            # Reanalizar cuerpo con union de estados para verificar iteraciones posteriores
            self._restore_state(snap)
            body_in = body_in | body_out
            body_out = self.parse_bloque({"KW_fin_mientras"}, body_in)
        break_out = self.break_states_stack.pop()
        self.loop_depth -= 1
        self.expect("KW_fin_mientras")
        return set(armed_states) | body_out | break_out

    def parse_repetir(self, armed_states: set[bool]) -> set[bool]:
        self.expect("KW_repetir")
        self.loop_depth += 1
        snap = self._snapshot_state()
        self.break_states_stack.append(set())
        body_in = set(armed_states)
        body_out = self.parse_bloque({"KW_hasta"}, body_in)
        if not body_out.issubset(body_in):
            self._restore_state(snap)
            body_in = body_in | body_out
            body_out = self.parse_bloque({"KW_hasta"}, body_in)
        break_out = self.break_states_stack.pop()
        self.loop_depth -= 1
        h_tok = self.expect("KW_hasta")
        self.expect("LPAREN")
        cond_type = self.parse_expr()
        if cond_type != "BOOL":
            raise SyntaxError(
                f"Error semantico en linea {h_tok.line}, col {h_tok.col}: "
                f"la condicion de 'hasta' debe ser BOOL (recibido {cond_type})"
            )
        self.expect("RPAREN")
        self.expect("SEMI")
        return body_out | break_out

    def parse_expr(self) -> str:
        return self.parse_or()

    def parse_or(self) -> str:
        left = self.parse_and()
        while self.peek().kind == "KW_O":
            op = self.expect("KW_O")
            right = self.parse_and()
            if left != "BOOL" or right != "BOOL":
                raise SyntaxError(
                    f"Error semantico en linea {op.line}, col {op.col}: "
                    f"el operador logico 'O' requiere operandos BOOL (recibio {left} y {right})"
                )
            left = "BOOL"
        return left

    def parse_and(self) -> str:
        left = self.parse_not()
        while self.peek().kind == "KW_Y":
            op = self.expect("KW_Y")
            right = self.parse_not()
            if left != "BOOL" or right != "BOOL":
                raise SyntaxError(
                    f"Error semantico en linea {op.line}, col {op.col}: "
                    f"el operador logico 'Y' requiere operandos BOOL (recibio {left} y {right})"
                )
            left = "BOOL"
        return left

    def parse_not(self) -> str:
        if self.peek().kind == "KW_NO":
            op = self.expect("KW_NO")
            t = self.parse_not()
            if t != "BOOL":
                raise SyntaxError(
                    f"Error semantico en linea {op.line}, col {op.col}: "
                    f"el operador logico 'NO' requiere operando BOOL (recibio {t})"
                )
            return "BOOL"
        return self.parse_relacional()

    def parse_relacional(self) -> str:
        left = self.parse_aditiva()
        if self.peek().kind == "OP_REL":
            op = self.expect("OP_REL")
            right = self.parse_aditiva()
            if op.value in ("==", "!="):
                if left == "VOID" or right == "VOID" or left != right:
                    raise SyntaxError(
                        f"Error semantico en linea {op.line}, col {op.col}: "
                        f"comparacion '{op.value}' entre tipos incompatibles ({left} y {right})"
                    )
            else:
                if left not in NUMERIC_TYPES or left != right:
                    raise SyntaxError(
                        f"Error semantico en linea {op.line}, col {op.col}: "
                        f"comparacion relacional '{op.value}' entre unidades/tipos incompatibles ({left} y {right})"
                    )
            return "BOOL"
        return left

    def parse_aditiva(self) -> str:
        left = self.parse_mult()
        while self.peek().kind == "OP_ARITH" and self.peek().value in ("+", "-"):
            op = self.peek()
            self.pos += 1
            right = self.parse_mult()
            if left not in NUMERIC_TYPES or left != right:
                raise SyntaxError(
                    f"Error semantico en linea {op.line}, col {op.col}: "
                    f"operacion '{op.value}' entre unidades/tipos incompatibles ({left} y {right})"
                )
        return left

    def parse_mult(self) -> str:
        left = self.parse_unaria()
        while self.peek().kind == "OP_ARITH" and self.peek().value in ("*", "/"):
            op = self.peek()
            self.pos += 1
            right = self.parse_unaria()
            if left not in NUMERIC_TYPES or right not in NUMERIC_TYPES:
                raise SyntaxError(
                    f"Error semantico en linea {op.line}, col {op.col}: "
                    f"operacion '{op.value}' requiere tipos numericos/fisicos (recibio {left} y {right})"
                )
            if op.value == "*":
                if left == "NUM":
                    left = right
                elif right == "NUM":
                    pass
                elif {left, right} == {"VEL_MS", "TIME_S"}:
                    left = "DIST_M"
                else:
                    raise SyntaxError(
                        f"Error semantico en linea {op.line}, col {op.col}: "
                        f"producto dimensional invalido ({left} * {right})"
                    )
            else:
                if right == "NUM":
                    pass
                elif left == right:
                    left = "NUM"
                elif left == "DIST_M" and right == "TIME_S":
                    left = "VEL_MS"
                elif left == "DIST_M" and right == "VEL_MS":
                    left = "TIME_S"
                else:
                    raise SyntaxError(
                        f"Error semantico en linea {op.line}, col {op.col}: "
                        f"division dimensional invalida ({left} / {right})"
                    )
        return left

    def parse_unaria(self) -> str:
        if self.peek().kind == "OP_ARITH" and self.peek().value in ("+", "-"):
            op = self.peek()
            self.pos += 1
            t = self.parse_unaria()
            if t not in NUMERIC_TYPES:
                raise SyntaxError(
                    f"Error semantico en linea {op.line}, col {op.col}: "
                    f"operador unario '{op.value}' requiere tipo numerico/fisico (recibio {t})"
                )
            return t
        return self.parse_primario()

    def parse_primario(self) -> str:
        tok = self.peek()
        k = tok.kind
        if k == "NUM_UNIT":
            self.pos += 1
            return unit_type_of_literal(tok.value)
        elif k == "NUM":
            self.pos += 1
            return "NUM"
        elif k == "STR":
            self.pos += 1
            return "STR"
        elif k == "BOOL":
            self.pos += 1
            return "BOOL"
        elif k == "IDENT":
            tok = self.expect("IDENT")
            if tok.value not in self.idents_declared:
                raise SyntaxError(
                    f"Error semantico en linea {tok.line}, col {tok.col}: "
                    f"identificador '{tok.value}' no declarado"
                )
            return self.sym_types[tok.value]
        elif k == "PRIMITIVE":
            prim_tok, ret_type = self.parse_llamada_primitiva()
            if ret_type == "VOID":
                raise SyntaxError(
                    f"Error semantico en linea {prim_tok.line}, col {prim_tok.col}: "
                    f"la primitiva '{prim_tok.value}' no retorna valor y no puede usarse en una expresion"
                )
            return ret_type
        elif k == "LPAREN":
            self.expect("LPAREN")
            t = self.parse_expr()
            self.expect("RPAREN")
            return t
        else:
            raise SyntaxError(
                f"Error sintactico en linea {tok.line}, col {tok.col}: "
                f"expresion primaria invalida {tok.kind} ('{tok.value}')"
            )

    def parse_llamada_primitiva(self) -> tuple[Token, str]:
        tok = self.expect("PRIMITIVE")
        self.primitives_used.add(tok.value)
        expected_params, ret_type = PRIMITIVE_SIGNATURES[tok.value]
        self.expect("LPAREN")
        arg_types: list[str] = []
        if self.peek().kind != "RPAREN":
            arg_types.append(self.parse_expr())
            while self.peek().kind == "COMMA":
                self.expect("COMMA")
                arg_types.append(self.parse_expr())
        self.expect("RPAREN")
        if len(arg_types) != len(expected_params):
            raise SyntaxError(
                f"Error semantico en linea {tok.line}, col {tok.col}: "
                f"la primitiva '{tok.value}' espera {len(expected_params)} argumento(s), recibio {len(arg_types)}"
            )
        for idx, (got, exp) in enumerate(zip(arg_types, expected_params), start=1):
            if got != exp:
                raise SyntaxError(
                    f"Error semantico en linea {tok.line}, col {tok.col}: "
                    f"argumento {idx} de '{tok.value}' incompatible (esperado {exp}, recibido {got})"
                )
        return tok, ret_type


def validate_code(code: str) -> tuple[list[Token], Parser]:
    tokens = tokenize(code)
    parser = Parser(tokens)
    parser.parse_programa()
    return tokens, parser


def validate_file(path: Path) -> None:
    code = path.read_text(encoding="utf-8")
    tokens, parser = validate_code(code)
    print(
        f"[OK] {path.name}: {len(tokens) - 1} tokens validos | "
        f"{len(parser.idents_declared)} identificadores | "
        f"{len(parser.primitives_used)} primitivas distintas ({', '.join(sorted(parser.primitives_used))})"
    )


def run_self_tests() -> None:
    negative_cases = [
        (
            "comparacion_unidades_incompatibles",
            "mision test var d := 3.5m; var b := 18%; si d < b entonces registrar_evento(\"x\"); fin_si fin_mision",
            "unidades/tipos incompatibles",
        ),
        (
            "primitiva_void_en_expresion",
            "mision test var x := armar_motores(); fin_mision",
            "no retorna valor",
        ),
        (
            "despegue_sin_armar",
            "mision test despegar(10.0m); fin_mision",
            "armar_motores",
        ),
        (
            "mision_sin_desarmar",
            "mision test armar_motores(); despegar(10.0m); aterrizar_seguro(); fin_mision",
            "desarmar_motores",
        ),
        (
            "reasignacion_constante",
            "mision test const k := 5.0m; k := 6.0m; fin_mision",
            "constante",
        ),
        (
            "detener_ciclo_fuera_bucle",
            "mision test detener_ciclo; fin_mision",
            "dentro de un bucle",
        ),
        (
            "literal_mal_formado_18pct_x",
            "mision test var x := 18%x; fin_mision",
            "unidad invalida",
        ),
    ]
    for name, src, expected_substr in negative_cases:
        try:
            validate_code(src)
        except SyntaxError as exc:
            msg = str(exc)
            if expected_substr not in msg:
                raise AssertionError(
                    f"[FAIL] Caso '{name}' rechazo con mensaje inesperado: {msg}"
                ) from exc
            print(f"[PASS-NEG] {name}: {msg}")
        else:
            raise AssertionError(f"[FAIL] Caso '{name}' debia fallar pero fue aceptado")
    print(f"[OK] Self-test completado: {len(negative_cases)}/{len(negative_cases)} pruebas negativas rechazadas.")


def main() -> None:
    if len(sys.argv) == 2 and sys.argv[1] == "--self-test":
        run_self_tests()
        return
    base = Path(__file__).resolve().parent
    files = [
        base / "escenario_a_evasion_bateria.aero",
        base / "escenario_b_entrega_entorno.aero",
    ]
    if len(sys.argv) > 1:
        files = [Path(p) for p in sys.argv[1:]]
    for f in files:
        validate_file(f)


if __name__ == "__main__":
    main()
