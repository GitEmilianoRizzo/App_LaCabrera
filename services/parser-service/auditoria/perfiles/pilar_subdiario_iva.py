"""Pilar: PDF "SUBDIARIO IVA VENTAS" (EEP S.A.), comprobantes agrupados por "FECHA: dd/mm/aaaa".

Columnas de cada comprobante: NO GRAVADO | NETO GRAVADO | % | IVA | TOTAL (montos 1234.56; las notas de
crédito entre paréntesis). Venta neta del día = neto gravado + no gravado, con las notas de crédito (CRE)
restando. Se controla contra el total final del subdiario (NO GRAVADO, NETO, IVA, TOTAL).
"""
from __future__ import annotations

import re
from decimal import Decimal
from typing import List

from ..base import Bloque, Dia, ErrorLectura, Lectura, Perfil
from ..lectores import es_pdf, fecha, normalizar, numero, texto_pdf

_N = r'\(?-?\d+\.\d{2}\)?'
COMPROBANTE = re.compile(rf'^(FAC|CRE|DEB)\s+([A-Z])(\d{{8,}})\s+(.*?)\s*({_N})\s+({_N})\s+(\d+\.\d{{2}})\s+({_N})\s+({_N})\s*$')
INICIO = re.compile(r'^(FAC|CRE|DEB)\s+[A-Z]\d')
FECHA_GRUPO = re.compile(r'^FECHA:\s*(\d{2}/\d{2}/\d{4})')
TOTALES = re.compile(rf'^({_N})\s+({_N})\s+({_N})\s+({_N})\s*$')
TOL = Decimal('0.05')


def _n(s: str) -> Decimal:
    return numero(s, 'en')


def parsear_texto(paginas: List[str], anio: int, mes: int) -> Lectura:
    if not paginas or 'subdiario iva ventas' not in normalizar(paginas[0]):
        raise ErrorLectura('No es el "SUBDIARIO IVA VENTAS" de Pilar')

    dias, actual, ilegibles, descuadres = {}, None, [], 0
    neto_t = nograv_t = iva_t = total_t = Decimal('0')
    total_impreso = None
    cant = 0
    for l in (x.strip() for p in paginas for x in p.splitlines()):
        g = FECHA_GRUPO.match(l)
        if g:
            actual = fecha(g[1])
            continue
        if INICIO.match(l):
            c = COMPROBANTE.match(l)
            if not c or actual is None:
                ilegibles.append(l[:40])
                continue
            nograv, neto, iva, tot = _n(c[5]), _n(c[6]), _n(c[8]), _n(c[9])
            if c[1] == 'CRE':
                nograv, neto, iva, tot = -abs(nograv), -abs(neto), -abs(iva), -abs(tot)
            if abs(nograv + neto + iva - tot) > TOL:
                descuadres += 1
            dias[actual] = dias.get(actual, Decimal('0')) + neto + nograv
            neto_t += neto
            nograv_t += nograv
            iva_t += iva
            total_t += tot
            cant += 1
            continue
        t = TOTALES.match(l)
        if t:  # la última línea de 4 números sin "TRANSPORTE" es el total del subdiario
            total_impreso = tuple(_n(t[i]) for i in range(1, 5))

    if not dias:
        raise ErrorLectura('El subdiario no tiene comprobantes legibles agrupados por FECHA:')

    lectura = Lectura('PILAR_SUBDIARIO_IVA', 'Pilar – PDF "SUBDIARIO IVA VENTAS"',
                      [f'páginas 1-{len(paginas)}' if len(paginas) > 1 else 'página 1'], True, 'ARS', [],
                      notas=['El subdiario trae neto gravado, no gravado, IVA y total por comprobante: se toma '
                             'neto gravado + no gravado (sin IVA), con las notas de crédito restando.',
                             f'{cant} comprobantes leídos. El subdiario no trae tickets ni cubiertos.'])
    lectura.bloques = [Bloque('PILAR', {d: Dia(d, n) for d, n in dias.items()},
                              detalle='Subdiario IVA Ventas: neto gravado + no gravado por FECHA:')]
    if nograv_t:
        lectura.advertencias.append(f'El subdiario trae {nograv_t} de NO GRAVADO (sumado al neto): revisar que no '
                                    f'sea propina.')
    if ilegibles:
        lectura.advertencias.append(f'{len(ilegibles)} comprobantes no se pudieron leer (p. ej. "{ilegibles[0]}…"): '
                                    f'no están en el total.')
    if descuadres:
        lectura.advertencias.append(f'En {descuadres} comprobantes no gravado + neto + IVA no da el total.')
    if total_impreso is None:
        lectura.advertencias.append('No se encontró el total final del subdiario para controlar.')
    else:
        leido = (nograv_t, neto_t, iva_t, total_t)
        if any(abs(a - b) > TOL for a, b in zip(leido, total_impreso)):
            lectura.advertencias.append(
                f'La suma de los comprobantes (no gravado {nograv_t}, neto {neto_t}, IVA {iva_t}, total {total_t}) '
                f'no coincide con el total del subdiario ({", ".join(str(x) for x in total_impreso)}).')
        else:
            lectura.notas.append(f'Controlado contra el total del subdiario: neto gravado {total_impreso[1]}, '
                                 f'no gravado {total_impreso[0]}, IVA {total_impreso[2]}.')
    if 'eep s.a' not in normalizar(paginas[0]):
        lectura.advertencias.append('El subdiario no nombra a EEP S.A. (Pilar): revisar que sea de Pilar.')
    return lectura


class PilarSubdiarioIva(Perfil):
    codigo = 'PILAR_SUBDIARIO_IVA'
    descripcion = 'Pilar – PDF "SUBDIARIO IVA VENTAS" (neto gravado + no gravado por fecha)'
    franquicias = ('PILAR',)

    def reconoce(self, nombre, contenido):
        if not es_pdf(contenido):
            return False
        try:
            p1 = normalizar(texto_pdf(contenido, max_paginas=1)[0])
        except Exception:
            return False
        return 'subdiario iva ventas' in p1 and 'comprob.' in p1 and 'fecha:' in p1

    def leer(self, nombre, contenido, anio, mes):
        return parsear_texto(texto_pdf(contenido), anio, mes)


PERFILES = [PilarSubdiarioIva()]
