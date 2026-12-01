"""City Bell: certificación de ventas del contador en PDF (FECHA | FACTURACIÓN por día, TOTAL y cálculo de regalías).

FACTURACIÓN trae IVA: la propia certificación arma la base de regalías restando el 21 % ("-21% = ...",
"BASE = TOTAL / 1,21"). Se pasa cada día a neto con IVA 21 % solo si la certificación muestra esa deducción;
si no la muestra, se deja el importe con IVA y se advierte. Los montos vienen a veces con separadores en
inglés ($ 1,234,567.00) y a veces en castellano ($ 1.234.567,00).
"""
from __future__ import annotations

import re
from decimal import Decimal
from typing import List

from ..base import Bloque, Dia, ErrorLectura, Lectura, Perfil
from ..lectores import es_pdf, fecha, normalizar, numero, texto_pdf

IVA = Decimal('0.21')
CENT = Decimal('0.01')
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
         'noviembre', 'diciembre']

FILA = re.compile(r'^(\d{2}/\d{2}/\d{4})\s+\$\s*([\d.,]+)\s*$')
TOTAL = re.compile(r'^TOTAL\s+\$\s*([\d.,]+)\s*$', re.I)
BASE = re.compile(r'^BASE\s*=\s*\$\s*([\d.,]+)', re.I | re.M)


def _monto(s: str):
    s = s.strip()
    # 1,234,567.00 o 1.234.567,00 (siempre con 2 decimales); sin decimales es ambiguo: no se adivina
    if not re.search(r'[.,]\d{2}$', s):
        return None
    return numero(s, 'auto')


def parsear_texto(paginas: List[str], anio: int, mes: int) -> Lectura:
    texto = '\n'.join(paginas)
    norm = normalizar(texto)
    if 'facturacion' not in norm or 'certifico' not in norm:
        raise ErrorLectura('No es la certificación de ventas de City Bell (FECHA | FACTURACIÓN)')

    dias, total, ilegibles = {}, None, 0
    for l in (x.strip() for x in texto.splitlines()):
        f = FILA.match(l)
        if f:
            d, n = fecha(f[1]), _monto(f[2])
            if d is None or n is None:
                ilegibles += 1
                continue
            if d in dias:
                raise ErrorLectura(f'La certificación repite el día {d:%d/%m/%Y}')
            dias[d] = n
            continue
        t = TOTAL.match(l)
        if t:
            total = _monto(t[1])
    if not dias:
        raise ErrorLectura('La certificación no tiene días legibles (FECHA | FACTURACIÓN)')

    bruto = sum(dias.values(), Decimal('0'))
    m = BASE.search(texto)
    base_impresa = numero(m[1], 'auto') if m else None
    deduce_21 = bool(re.search(r'-\s*21\s*%', texto))

    lectura = Lectura('CITY_BELL_CERTIFICACION', 'City Bell – certificación contable de ventas (PDF)',
                      [f'páginas 1-{len(paginas)}' if len(paginas) > 1 else 'página 1'], True, 'ARS', [])
    if deduce_21:
        lectura.notas.append('FACTURACIÓN trae IVA: la certificación calcula la base de regalías restando el 21 %. '
                             'Cada día se pasa a neto con IVA 21 %: neto = FACTURACIÓN / 1,21.')
        divisor = 1 + IVA
    else:
        divisor = Decimal('1')
        lectura.advertencias.append('La certificación no muestra la deducción del 21 %: se toma FACTURACIÓN tal cual, '
                                    'que probablemente incluye IVA.')
    lectura.notas.append('La certificación no trae tickets ni cubiertos.')
    lectura.bloques = [Bloque('CITY_BELL', {d: Dia(d, (n / divisor).quantize(CENT)) for d, n in dias.items()},
                              detalle='Certificación: FACTURACIÓN' + (' / 1,21' if divisor != 1 else ''))]

    if ilegibles:
        lectura.advertencias.append(f'{ilegibles} filas de la certificación tienen un monto que no se pudo leer.')
    if total is None:
        lectura.advertencias.append('No se encontró el TOTAL de la certificación para controlar.')
    elif total != bruto:
        lectura.advertencias.append(f'La suma de los días ({bruto}) no coincide con el TOTAL de la certificación '
                                    f'({total}).')
    else:
        lectura.notas.append(f'Controlado contra el TOTAL de la certificación: {total} con IVA.')
    if deduce_21 and base_impresa is not None and abs(base_impresa - bruto / divisor) > Decimal('1'):
        lectura.advertencias.append(f'La BASE impresa ({base_impresa}) no es el total / 1,21 '
                                    f'({(bruto / divisor).quantize(CENT)}).')

    # La carta nombra el mes con letras: si no es el de los días, se avisa (es un error de tipeo del contador)
    mm = re.search(r'ventas producidas por el mes de\s+(\w+)', norm)
    meses_dias = {d.month for d in dias}
    if mm and mm[1] in MESES and len(meses_dias) == 1 and MESES.index(mm[1]) + 1 not in meses_dias:
        lectura.advertencias.append(f'El texto de la certificación dice "mes de {mm[1].upper()}" pero los días son de '
                                    f'{MESES[meses_dias.pop() - 1]}.')
    return lectura


class CityBellCertificacion(Perfil):
    codigo = 'CITY_BELL_CERTIFICACION'
    descripcion = 'City Bell – certificación contable FECHA | FACTURACIÓN (con IVA 21 %)'
    franquicias = ('CITY_BELL',)

    def reconoce(self, nombre, contenido):
        if not es_pdf(contenido):
            return False
        try:
            p1 = normalizar(texto_pdf(contenido, max_paginas=1)[0])
        except Exception:
            return False
        return 'certifico las ventas' in p1 and 'facturacion' in p1 and 'city bell' in p1

    def leer(self, nombre, contenido, anio, mes):
        return parsear_texto(texto_pdf(contenido), anio, mes)


PERFILES = [CityBellCertificacion()]
