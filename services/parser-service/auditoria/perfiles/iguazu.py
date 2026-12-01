"""Iguazú (YAJOLA S.A.): mandó dos formatos distintos en PDF.

1. "Libro I.V.A. Ventas" (agosto 2026): comprobantes agrupados por una línea con la fecha; columnas
   NETO GRAVADO | II (impuestos internos) | MONTO I.V.A. | NO GRAVADO | IMPORTE TOTAL (1234,56). Venta neta del
   día = neto gravado (las notas de crédito ya vienen negativas). NO GRAVADO no se suma: es la propina
   facturada (10-12 % del ticket en los comprobantes que la tienen).
2. Reporte por turno "Salon La Cabrera" (septiembre 2026, Crystal Reports, sin encabezados de columnas):
   por turno (Almuerzo, Cena 1er Turno, Fuera de Horario...) una fila por día:
   fecha | mesas | comensales | mayores | menores | $ importe | $ importe 2 | $ promedio x comensal | ...
   Se suman los turnos por día y se toma el segundo importe (el que queda después de anulaciones / notas de
   crédito; es igual o menor al primero). Los importes están sin IVA (multiplicados por 1,21 dan montos
   redondos de caja); el perfil lo comprueba y, si no se cumple, lo advierte.
"""
from __future__ import annotations

import re
from decimal import Decimal
from typing import List

from ..base import Bloque, Dia, ErrorLectura, Lectura, Perfil
from ..lectores import es_pdf, fecha, normalizar, numero, texto_pdf

TOL = Decimal('0.05')


def _paginas(paginas: List[str]) -> List[str]:
    return [f'páginas 1-{len(paginas)}' if len(paginas) > 1 else 'página 1']


# ------------------------------------------------------------------ 1. Libro IVA Ventas

_M = r'-?\d[\d.]*,\d{2}'
COMPROBANTE = re.compile(rf'\b(FA|FB|FC|NCA|NCB|NCC|NDA|NDB|NDC)\s+(\d{{4}}-\d{{8}})\s+'
                         rf'({_M})\s*({_M})\s*({_M})\s*({_M})\s*({_M})\s*$')
TIPO = re.compile(r'\b(FA|FB|FC|NCA|NCB|NCC|NDA|NDB|NDC)\s+\d{4}-\d{8}\b')
SOLO_FECHA = re.compile(r'^(\d{2}/\d{2}/\d{4})$')
TOTALES = re.compile(rf'^TOTALES:\s*({_M})\s.*?({_M})\s+({_M})\s*$')


def parsear_libro_iva(paginas: List[str], anio: int, mes: int) -> Lectura:
    if not paginas or 'libro i.v.a. ventas' not in normalizar(paginas[0]):
        raise ErrorLectura('No es el "Libro I.V.A. Ventas" de Iguazú')
    dias, actual, ilegibles, descuadres, cant = {}, None, [], 0, 0
    neto_t = nograv_t = total_t = ii_t = Decimal('0')
    total_impreso = None
    for l in (x.strip() for p in paginas for x in p.splitlines()):
        f = SOLO_FECHA.match(l)
        if f:
            actual = fecha(f[1])
            continue
        if TIPO.search(l):
            c = COMPROBANTE.search(l)
            if not c or actual is None:
                ilegibles.append(l[-60:])
                continue
            neto, ii, iva, nograv, tot = (numero(c[i], 'es') for i in range(3, 8))
            if c[1].startswith('NC'):
                neto, ii, iva, nograv, tot = (-abs(x) for x in (neto, ii, iva, nograv, tot))
            if abs(neto + ii + iva + nograv - tot) > TOL:
                descuadres += 1
            dias[actual] = dias.get(actual, Decimal('0')) + neto
            neto_t += neto
            ii_t += ii
            nograv_t += nograv
            total_t += tot
            cant += 1
            continue
        t = TOTALES.match(l)
        if t and total_impreso is None:  # el primer TOTALES: es el del libro (neto ... no gravado, total)
            total_impreso = (numero(t[1], 'es'), numero(t[2], 'es'), numero(t[3], 'es'))
    if not dias:
        raise ErrorLectura('El Libro I.V.A. Ventas no tiene comprobantes legibles')

    lectura = Lectura('IGUAZU_LIBRO_IVA', 'Iguazú – PDF "Libro I.V.A. Ventas" (subdiario)', _paginas(paginas),
                      True, 'ARS', [],
                      notas=['El libro trae neto gravado, impuestos internos, IVA, no gravado y total por '
                             'comprobante: se toma el NETO GRAVADO (sin IVA), con las notas de crédito restando.',
                             f'{cant} comprobantes leídos. El libro no trae tickets ni cubiertos.'])
    lectura.bloques = [Bloque('IGUAZU', {d: Dia(d, n) for d, n in dias.items()},
                              detalle='Libro I.V.A. Ventas: neto gravado por fecha')]
    if nograv_t:
        lectura.advertencias.append(f'No se sumó el NO GRAVADO ({nograv_t}): en los comprobantes es un 10-12 % '
                                    f'del ticket, o sea la propina facturada.')
    if ii_t:
        lectura.advertencias.append(f'El libro trae {ii_t} de impuestos internos (no se suman).')
    if ilegibles:
        lectura.advertencias.append(f'{len(ilegibles)} comprobantes no se pudieron leer (p. ej. "{ilegibles[0]}"): '
                                    f'no están en el total.')
    if descuadres:
        lectura.advertencias.append(f'En {descuadres} comprobantes neto + II + IVA + no gravado no da el total.')
    if total_impreso is None:
        lectura.advertencias.append('No se encontró la línea TOTALES: del libro para controlar.')
    elif (abs(total_impreso[0] - neto_t) > TOL or abs(total_impreso[1] - nograv_t) > TOL
          or abs(total_impreso[2] - total_t) > TOL):
        lectura.advertencias.append(f'La suma de los comprobantes (neto {neto_t}, no gravado {nograv_t}, total '
                                    f'{total_t}) no coincide con TOTALES: del libro (neto {total_impreso[0]}, no '
                                    f'gravado {total_impreso[1]}, total {total_impreso[2]}).')
    else:
        lectura.notas.append(f'Controlado contra TOTALES: del libro: neto gravado {total_impreso[0]}, total con IVA '
                             f'{total_impreso[2]}.')
    return lectura


class IguazuLibroIva(Perfil):
    codigo = 'IGUAZU_LIBRO_IVA'
    descripcion = 'Iguazú – PDF "Libro I.V.A. Ventas" (neto gravado por fecha)'
    franquicias = ('IGUAZU',)

    def reconoce(self, nombre, contenido):
        if not es_pdf(contenido):
            return False
        try:
            p1 = normalizar(texto_pdf(contenido, max_paginas=1)[0])
        except Exception:
            return False
        return 'libro i.v.a. ventas' in p1 and 'iguazu' in p1 and 'neto' in p1

    def leer(self, nombre, contenido, anio, mes):
        return parsear_libro_iva(texto_pdf(contenido), anio, mes)


# ------------------------------------------------------------------ 2. Reporte por turno (Crystal Reports)

_P = r'\$\s*(\d[\d.]*,\d{2})'
FILA_TURNO = re.compile(rf'^(\d{{2}}/\d{{2}}/\d{{4}})\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+{_P}\s+{_P}\s+{_P}\s+\S+\s+\S+\s*$')
# Totales de turno y general: el segundo importe a veces viene pegado y cortado a un decimal ("$ 1.234.567,8$12.345,6")
FILA_TOTAL = re.compile(r'^(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+\$\s*(\d[\d.]*,\d{2})\s+\$\s*(\d[\d.]*,\d{1,2})')


def parsear_reporte_turnos(paginas: List[str], anio: int, mes: int) -> Lectura:
    lineas = [x.strip() for p in paginas for x in p.splitlines() if x.strip()]
    if not lineas or normalizar(lineas[0]) != 'salon la cabrera':
        raise ErrorLectura('No es el reporte por turno "Salon La Cabrera" de Iguazú')

    turnos = []          # [nombre, {fecha: (mesas, comensales, imp1, imp2)}]
    totales = []         # (mesas, comensales, imp1, imp2_texto)
    for l in lineas[1:]:
        f = FILA_TURNO.match(l)
        if f:
            if not turnos:
                raise ErrorLectura('El reporte tiene filas de días antes del nombre del turno')
            d = fecha(f[1])
            if d is None or d in turnos[-1][1]:
                raise ErrorLectura(f'Fila de día inválida o repetida en el turno {turnos[-1][0]}: {f[1]}')
            turnos[-1][1][d] = (int(f[2]), int(f[3]), numero(f[6], 'es'), numero(f[7], 'es'))
            if int(f[3]) != int(f[4]) + int(f[5]):
                raise ErrorLectura(f'En {f[1]} ({turnos[-1][0]}) comensales no es mayores + menores: el texto del '
                                   f'PDF no tiene el orden esperado')
            continue
        t = FILA_TOTAL.match(l)
        if t:
            totales.append((int(t[1]), int(t[2]), numero(t[5], 'es'), t[6]))
            continue
        if re.search(r'\d{2}/\d{2}/\d{4}', l) or '$' in l:
            raise ErrorLectura(f'Fila del reporte que no se pudo leer: "{l[:60]}"')
        turnos.append([l, {}])
    turnos = [t for t in turnos if t[1]]
    if not turnos:
        raise ErrorLectura('El reporte por turno no tiene filas de días legibles')

    dias = {}
    for _, filas in turnos:
        for d, (mesas, com, _i1, i2) in filas.items():
            x = dias.setdefault(d, [Decimal('0'), 0, 0])
            x[0] += i2
            x[1] += mesas
            x[2] += com

    imp1 = sum((v[2] for _, fs in turnos for v in fs.values()), Decimal('0'))
    imp2 = sum((v[3] for _, fs in turnos for v in fs.values()), Decimal('0'))
    mesas_t = sum(v[1] for v in dias.values())
    com_t = sum(v[2] for v in dias.values())

    # ¿Sin IVA? importe x 1,21 da un monto redondo de caja (múltiplo de 10) salvo centavos de redondeo
    filas = [v for _, fs in turnos for v in fs.values() if v[3] >= 100]
    redondos = sum(1 for v in filas if abs(v[3] * Decimal('1.21') - round(v[3] * Decimal('1.21'), -1)) < Decimal('2'))
    sin_iva = bool(filas) and redondos >= 0.8 * len(filas)

    lectura = Lectura('IGUAZU_REPORTE_TURNOS', 'Iguazú – PDF reporte por turno "Salon La Cabrera"',
                      _paginas(paginas), False if sin_iva else None, 'ARS', [])
    lectura.notas.append(f'Se suman los turnos por día ({", ".join(t[0] for t in turnos)}). Mesas = tickets; '
                         f'comensales = cubiertos.')
    lectura.notas.append('El reporte no tiene encabezados de columnas: se toma el segundo importe de cada fila '
                         '(neto de anulaciones / notas de crédito; el primero es igual o mayor).')
    if imp1 != imp2:
        lectura.advertencias.append(f'El reporte trae dos importes por fila sin encabezado: se tomó el segundo '
                                    f'({imp2}); el primero suma {imp1} (diferencia {imp1 - imp2}). Confirmar con '
                                    f'la franquicia qué es cada columna.')
    if sin_iva:
        lectura.notas.append(f'Importes sin IVA: en {redondos} de {len(filas)} filas el importe x 1,21 da un monto '
                             f'redondo de caja.')
    else:
        lectura.advertencias.append('No se pudo determinar si los importes del reporte incluyen IVA.')
    lectura.advertencias.append('El reporte no nombra el local: se toma como Iguazú.')
    lectura.bloques = [Bloque('IGUAZU', {d: Dia(d, v[0], tickets=v[1], cubiertos=v[2]) for d, v in dias.items()},
                              detalle='Reporte por turno: segundo importe, suma de turnos')]

    # Controles: un total por turno (en orden) y el total general al final
    if not totales:
        lectura.advertencias.append('No se encontraron los totales del reporte para controlar.')
    else:
        # Crystal suma los importes sin redondear: se tolera un centavo por fila (y 0,1 si vino cortado)
        general = totales[-1]
        n_filas = sum(len(fs) for _, fs in turnos)
        tol1 = max(TOL, Decimal('0.01') * n_filas)
        imp2_impreso = numero(general[3], 'es')
        tol2 = tol1 + (Decimal('0.1') if len(general[3].split(',')[1]) == 1 else 0)
        if ((general[0], general[1]) != (mesas_t, com_t) or abs(general[2] - imp1) > tol1
                or abs(imp2_impreso - imp2) > tol2):
            lectura.advertencias.append(f'La suma de los días ({mesas_t} mesas, {com_t} comensales, importes {imp1} / '
                                        f'{imp2}) no coincide con el total del reporte ({general[0]} mesas, '
                                        f'{general[1]} comensales, importes {general[2]} / {general[3]}).')
        else:
            lectura.notas.append(f'Controlado contra el total del reporte: {general[1]} comensales, importes '
                                 f'{general[2]} / {general[3]}.')
        por_turno = totales[:-1]
        if len(por_turno) == len(turnos):
            for (nombre, fs), tt in zip(turnos, por_turno):
                s1 = sum((v[2] for v in fs.values()), Decimal('0'))
                if abs(tt[2] - s1) > max(TOL, Decimal('0.01') * len(fs)) or tt[1] != sum(v[1] for v in fs.values()):
                    lectura.advertencias.append(f'El total del turno {nombre} ({tt[2]}) no coincide con sus días '
                                                f'({s1}).')
    return lectura


class IguazuReporteTurnos(Perfil):
    codigo = 'IGUAZU_REPORTE_TURNOS'
    descripcion = 'Iguazú – PDF reporte por turno "Salon La Cabrera" (Almuerzo / Cena)'
    franquicias = ('IGUAZU',)

    def reconoce(self, nombre, contenido):
        if not es_pdf(contenido):
            return False
        try:
            p1 = texto_pdf(contenido, max_paginas=1)[0]
        except Exception:
            return False
        lineas = [l.strip() for l in p1.splitlines() if l.strip()]
        return (len(lineas) > 2 and normalizar(lineas[0]) == 'salon la cabrera'
                and any(FILA_TURNO.match(l) for l in lineas[1:6]))

    def leer(self, nombre, contenido, anio, mes):
        return parsear_reporte_turnos(texto_pdf(contenido), anio, mes)


PERFILES = [IguazuLibroIva(), IguazuReporteTurnos()]
