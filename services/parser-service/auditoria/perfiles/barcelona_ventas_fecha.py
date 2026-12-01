"""Barcelona: PDF "Ventas por fecha" del POS (Fecha | Documentos | Importe | Promedio | Comensales | Media x comensal).

El reporte dice "Impuestos incluidos: Sí": Importe trae IVA. En España la hostelería (comida y bebida servidas
en el local) tributa IVA reducido del 10 %, así que la venta neta es Importe / 1,10. Documentos = tickets y
Comensales = cubiertos. La fila "Registros:" trae los totales del período y se usa para controlar.
"""
from __future__ import annotations

import re
from decimal import Decimal
from typing import List

from ..base import Bloque, Dia, ErrorLectura, Lectura, Perfil
from ..lectores import es_pdf, fecha, normalizar, numero, texto_pdf

IVA_HOSTELERIA = Decimal('0.10')
CENT = Decimal('0.01')

_NUM = r'-?[\d.]+,\d{2}'
FILA = re.compile(rf'^(\d{{1,2}}/\d{{1,2}}/\d{{2,4}})\s+(\d[\d.]*)\s+({_NUM})\s+({_NUM})\s+(\d[\d.]*)\s+({_NUM})\s*$')
TOTAL = re.compile(rf'^Registros:\s+(\d[\d.]*)\s+({_NUM})\s+({_NUM})\s+(\d[\d.]*)\s+({_NUM})\s*$')


def _entero(s: str) -> int:
    return int(s.replace('.', ''))


def parsear_texto(paginas: List[str], anio: int, mes: int) -> Lectura:
    texto = '\n'.join(paginas)
    lineas = [l.strip() for l in texto.splitlines()]
    norm = normalizar(texto)
    if 'ventas por fecha' not in norm:
        raise ErrorLectura('No es el reporte "Ventas por fecha" de Barcelona')

    m = re.search(r'impuestos incluidos:\s*(\S+)', norm)
    incluidos = None if not m else (True if m[1].startswith('si') else False if m[1].startswith('no') else None)

    dias, total = {}, None
    for l in lineas:
        f = FILA.match(l)
        if f:
            d = fecha(f[1])
            if d is None:
                continue
            importe = numero(f[3], 'es')
            dias[d] = (importe, _entero(f[2]), _entero(f[5]))
            continue
        t = TOTAL.match(l)
        if t:
            total = (_entero(t[1]), numero(t[2], 'es'), _entero(t[4]))
    if not dias:
        raise ErrorLectura('El reporte "Ventas por fecha" no tiene filas de días legibles')

    lectura = Lectura('BARCELONA_VENTAS_FECHA', 'Barcelona – PDF "Ventas por fecha" del POS',
                      [f'páginas 1-{len(paginas)}' if len(paginas) > 1 else 'página 1'], incluidos, 'EUR', [])
    bruto = sum((v[0] for v in dias.values()), Decimal('0'))

    if incluidos is True:
        divisor = 1 + IVA_HOSTELERIA
        lectura.notas.append('El reporte trae Importe con IVA ("Impuestos incluidos: Sí"); se pasa a neto con el '
                             'IVA de hostelería de España (10 %): neto = Importe / 1,10.')
    else:
        divisor = Decimal('1')
        if incluidos is None:
            lectura.advertencias.append('No se pudo leer "Impuestos incluidos" en el reporte: se toma Importe '
                                        'tal cual y no se sabe si trae IVA.')
        else:
            lectura.notas.append('El reporte dice "Impuestos incluidos: No": Importe se toma como neto.')
    lectura.notas.append('Documentos = tickets; Comensales = cubiertos. El reporte no separa propinas: '
                         'se asume que Importe no las incluye.')

    lectura.bloques = [Bloque('BARCELONA', {d: Dia(d, (v[0] / divisor).quantize(CENT), tickets=v[1], cubiertos=v[2])
                                            for d, v in dias.items()},
                              detalle='Ventas por fecha: Importe' + (' / 1,10' if divisor != 1 else ''))]

    if 'barcelona' not in norm:
        lectura.advertencias.append('El reporte no nombra la tienda de Barcelona: se toma como Barcelona.')
    if total is None:
        lectura.advertencias.append('No se encontró la fila "Registros:" con el total del reporte para controlar.')
    else:
        docs = sum(v[1] for v in dias.values())
        com = sum(v[2] for v in dias.values())
        if total[1] != bruto or total[0] != docs or total[2] != com:
            lectura.advertencias.append(
                f'La suma de los días (Importe {bruto}, {docs} documentos, {com} comensales) no coincide con la '
                f'fila "Registros:" del reporte (Importe {total[1]}, {total[0]} documentos, {total[2]} comensales).')
        else:
            lectura.notas.append(f'Controlado contra la fila "Registros:" del reporte: Importe {total[1]} con IVA.')
    return lectura


class BarcelonaVentasPorFecha(Perfil):
    codigo = 'BARCELONA_VENTAS_FECHA'
    descripcion = 'Barcelona – PDF "Ventas por fecha" (Importe con IVA 10 %)'
    franquicias = ('BARCELONA',)

    def reconoce(self, nombre, contenido):
        if not es_pdf(contenido):
            return False
        try:
            p1 = normalizar(texto_pdf(contenido, max_paginas=1)[0])
        except Exception:
            return False
        return p1.startswith('ventas por fecha') and 'impuestos incluidos' in p1 and 'comensales' in p1

    def leer(self, nombre, contenido, anio, mes):
        return parsear_texto(texto_pdf(contenido), anio, mes)


PERFILES = [BarcelonaVentasPorFecha()]
