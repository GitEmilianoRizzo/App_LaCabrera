"""Manila (Parilla La Cabrera Manila Inc.): PDF "Consolidated Sales" con una fila por MES (sin detalle diario).

Página 1: consolidado de los dos locales; páginas siguientes: una por local (título SHANGRILA / AYALA).
Columnas: TOTAL COLLECTIONS | SERVICE CHARGE | COLLECTIONS NET OF SERVICE CHARGE | VAT EXEMPT | SENIOR CITIZENS
DISCOUNT | OTHER DISCOUNTS | REFUNDS (vacía si no hubo) | VAT COLLECTED | GROSS SALES | VATABLE SALES |
VAT EXEMPT SALES | 3% Royalty fee (solo en las páginas por local).

GROSS SALES ya viene sin IVA (12 %), sin service charge y neto de descuentos y devoluciones:
GROSS = NET OF SC - VAT EXEMPT - SENIOR - OTHER - REFUNDS - VAT = VATABLE + VAT EXEMPT SALES, y
VAT = 12 % de VATABLE. El perfil comprueba esas cuentas antes de usar el número; si no cierran, no lo usa.
El texto del PDF parte algunos números con espacios ("1 23,456.78"): se vuelven a juntar y las cuentas
de arriba confirman que quedaron bien.
"""
from __future__ import annotations

import re
from decimal import Decimal
from typing import List, Optional

from ..base import Bloque, ErrorLectura, Lectura, Perfil
from ..lectores import es_pdf, normalizar, texto_pdf

MESES = ['JANUARY', 'FEBRUARY', 'MARCH', 'APRIL', 'MAY', 'JUNE', 'JULY', 'AUGUST', 'SEPTEMBER', 'OCTOBER',
         'NOVEMBER', 'DECEMBER']
MESES_ES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
            'noviembre', 'diciembre']
LOCALES = {'SHANGRILA': 'MANILA_SHANGRILA', 'AYALA': 'MANILA_AYALA'}
NUMERO = re.compile(r'\d{1,3}(,\d{3})*\.\d{2}')
TOL = Decimal('0.05')


def numeros_partidos(resto: str) -> Optional[List[Decimal]]:
    """Números de una fila, juntando los pedazos que el PDF separa con espacios. None si algo no cierra."""
    vals, buf = [], ''
    for tok in resto.split():
        if tok == '-':
            if buf:
                return None
            continue
        buf += tok
        if NUMERO.fullmatch(buf):
            vals.append(Decimal(buf.replace(',', '')))
            buf = ''
        elif re.search(r'\.\d{2}$', buf) or not re.fullmatch(r'[\d,.]+', buf):
            return None
    return None if buf else vals


def columnas(vals: List[Decimal]) -> Optional[dict]:
    """Ubica las columnas comprobando las cuentas (la de REFUNDS y la de royalty pueden faltar)."""
    if len(vals) < 10 or abs(vals[0] - vals[1] - vals[2]) > TOL:
        return None
    for con_royalty in (True, False):
        g = len(vals) - (4 if con_royalty else 3)
        if g < 7:
            continue
        gross, vatable, exento, vat = vals[g], vals[g + 1], vals[g + 2], vals[g - 1]
        descuentos = vals[3:g - 1]
        if len(descuentos) not in (3, 4):
            continue
        if abs(gross - vatable - exento) > TOL or abs(vals[2] - sum(descuentos) - vat - gross) > TOL:
            continue
        if abs(vat - vatable * Decimal('0.12')) > Decimal('1'):
            continue
        r = {'total': vals[0], 'service_charge': vals[1], 'neto_sc': vals[2], 'vat': vat, 'gross': gross,
             'refunds': descuentos[3] if len(descuentos) == 4 else Decimal('0')}
        if con_royalty:
            r['royalty'] = vals[-1]
        return r
    return None


def _fila_mes(pagina: str, mes: int) -> Optional[str]:
    nombre = MESES[mes - 1]
    for l in pagina.splitlines():
        l = l.strip()
        if l.startswith(nombre + ' '):
            return l[len(nombre):]
        if l == nombre:
            return ''
    return None


def parsear_texto(paginas: List[str], anio: int, mes: int) -> Lectura:
    if not paginas or 'consolidated sales' not in normalizar(paginas[0]):
        raise ErrorLectura('No es el "Consolidated Sales" de Manila')
    m = re.search(r'As of\s+([A-Z]+)\s+(\d{4})', paginas[0], re.I)
    if m and int(m[2]) != anio:
        raise ErrorLectura(f'El reporte es del año {m[2]} ("As of {m[1]} {m[2]}"), no de {anio}.')

    bloques, hojas, notas, advertencias, gross_locales = [], [], [], [], Decimal('0')
    consolidado = None
    for i, pag in enumerate(paginas, start=1):
        lineas = [l.strip().upper() for l in pag.splitlines()]
        local = next((LOCALES[l] for l in lineas if l in LOCALES), None)
        fila = _fila_mes(pag, mes)
        if fila is None:
            continue
        vals = numeros_partidos(fila)
        if vals is not None and not vals:
            raise ErrorLectura(f'El reporte no trae ventas de {MESES_ES[mes - 1]} {anio} (fila vacía).')
        col = columnas(vals) if vals else None
        if col is None:
            raise ErrorLectura(f'La fila {MESES[mes - 1]} de la página {i} no se pudo leer con certeza (el texto del '
                               f'PDF parte los números y las cuentas no cierran).')
        if local is None:
            if i == 1:
                consolidado = col
                continue
            raise ErrorLectura(f'La página {i} no dice de qué local es (SHANGRILA / AYALA).')
        hojas.append(f'página {i}')
        bloques.append(Bloque(local, total_mensual=col['gross'],
                              detalle=f'Consolidated Sales, página {i}: GROSS SALES de {MESES[mes - 1]}'))
        gross_locales += col['gross']
        if 'royalty' in col and abs(col['royalty'] - col['gross'] * Decimal('0.03')) > Decimal('1'):
            advertencias.append(f'{local}: el royalty impreso ({col["royalty"]}) no es el 3 % de GROSS SALES.')
        notas.append(f'{local}: total cobrado {col["total"]}, service charge {col["service_charge"]}, IVA '
                     f'{col["vat"]}, devoluciones {col["refunds"]} → GROSS SALES {col["gross"]}.')
    if not bloques:
        raise ErrorLectura(f'El reporte no trae la fila de {MESES_ES[mes - 1]} por local.')

    if consolidado is not None:
        hojas.insert(0, 'página 1')
        if abs(consolidado['gross'] - gross_locales) > TOL:
            advertencias.append(f'El consolidado ({consolidado["gross"]}) no es la suma de los locales '
                                f'({gross_locales}).')
        else:
            notas.append(f'Controlado: la suma de los locales es el GROSS SALES del consolidado ({consolidado["gross"]}).')
    advertencias.append('El reporte es mensual: no trae detalle diario, solo se compara el total del mes.')
    notas.insert(0, 'Se toma GROSS SALES: sin IVA (12 %), sin service charge y neto de descuentos y devoluciones '
                    '(se comprobó NET OF SC - descuentos - refunds - VAT = GROSS = VATABLE + VAT EXEMPT SALES).')
    return Lectura('MANILA_CONSOLIDATED_SALES', 'Manila – PDF "Consolidated Sales" mensual por local', hojas, False,
                   'PHP', bloques, notas=notas, advertencias=advertencias)


class ManilaConsolidatedSales(Perfil):
    codigo = 'MANILA_CONSOLIDATED_SALES'
    descripcion = 'Manila – PDF "Consolidated Sales" (GROSS SALES mensual por local, sin IVA ni service charge)'
    franquicias = tuple(LOCALES.values())

    def reconoce(self, nombre, contenido):
        if not es_pdf(contenido):
            return False
        try:
            p1 = normalizar(texto_pdf(contenido, max_paginas=1)[0])
        except Exception:
            return False
        return 'consolidated sales' in p1 and 'manila' in p1 and 'gross sales' in p1

    def leer(self, nombre, contenido, anio, mes):
        return parsear_texto(texto_pdf(contenido), anio, mes)


PERFILES = [ManilaConsolidatedSales()]
