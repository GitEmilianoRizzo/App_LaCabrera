"""Lima (Miraflores y El Polo): reporte "Venta Anual por Meses" de Inforest (xls o xlsx).

Una fila por categoría y una columna por mes, "con Precios de Venta" (con IGV), más una línea manual "Promo
banco(s)" que el franquiciado suma al Total del mes. Solo trae totales mensuales: no hay detalle diario.
Venta neta del mes = Total del mes / 1,105: los restaurantes pagan IGV + IPM con la tasa especial de 10,5 % y es la
misma cuenta que hace el franquiciado en su línea "Venta neta" (se usa como control). El reporte no tiene una
categoría de servicio ni propina."""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal

from ..base import Bloque, ErrorLectura, Lectura, Perfil
from ..lectores import es_xls, es_xlsx, fecha, leer_hojas, normalizar, numero

LOCALES = {'LIMA_MIRAFLORES': 'miraflore', 'LIMA_POLO': 'polo'}
MESES = {1: ('enero',), 2: ('febrero',), 3: ('marzo',), 4: ('abril',), 5: ('mayo',), 6: ('junio',), 7: ('julio',),
         8: ('agosto',), 9: ('setiembre', 'septiembre'), 10: ('octubre',), 11: ('noviembre',), 12: ('diciembre',)}
TASA = Decimal('1.105')
TOLERANCIA = Decimal('1')


def _m(n) -> str:
    return f'{n:,.2f}'.replace(',', '_').replace('.', ',').replace('_', '.')


def _texto_filas(filas, hasta=12):
    return [normalizar(v) for f in filas[:hasta] for v in f if isinstance(v, str)]


class InforestVentaAnual(Perfil):
    codigo = 'INFOREST_VENTA_ANUAL_MESES'
    descripcion = 'Inforest – Venta Anual por Meses (solo total mensual)'
    franquicias = tuple(LOCALES)

    def reconoce(self, nombre, contenido):
        if not (es_xlsx(contenido) or es_xls(contenido)):
            return False
        try:
            hojas = leer_hojas(contenido, max_filas=12)
        except Exception:
            return False
        textos = _texto_filas(hojas[0].filas) if hojas else []
        return 'inforest' in textos and 'venta anual por meses' in textos

    def leer(self, nombre, contenido, anio, mes):
        hoja = leer_hojas(contenido)[0]
        filas = hoja.filas
        textos = _texto_filas(filas)

        # El local va en su propia línea ("La Cabrera El Polo"); la razón social ("La Cabrera Miraflores SAC") se
        # repite en los dos reportes y no sirve para distinguirlos
        locales = [t for t in textos if t.startswith('la cabrera') and not re.search(r'\bs\.?a\.?c\.?$', t)]
        encontradas = {fr for fr, clave in LOCALES.items() for t in locales if clave in t}
        if len(encontradas) > 1:
            raise ErrorLectura('El reporte nombra más de un local: ' + ', '.join(sorted(encontradas)))
        franquicia = next(iter(encontradas), None)
        if franquicia is None:
            raise ErrorLectura('El reporte no dice el local (La Cabrera Miraflores o El Polo)')
        m_anio = next((re.search(r'ano (\d{4})', t) for t in textos if re.search(r'ano (\d{4})', t)), None)
        if m_anio is None:
            raise ErrorLectura('El reporte no dice el año ("Año aaaa con Precios de Venta")')
        if int(m_anio[1]) != anio:
            raise ErrorLectura(f'El reporte es del año {m_anio[1]}, no de {anio}')

        # Fecha de emisión: si el reporte se sacó antes de terminar el mes pedido, ese mes está incompleto
        emitido = None
        for f in filas[:6]:
            for i, v in enumerate(f):
                if normalizar(v).startswith('fecha'):
                    emitido = next((fecha(x) for x in f[i + 1:] if isinstance(x, (date, datetime))), None)
        fin_mes = date(anio + (mes == 12), mes % 12 + 1, 1)
        if emitido is not None and emitido < fin_mes:
            raise ErrorLectura(f'El reporte se emitió el {emitido:%d/%m/%Y}, antes de terminar {mes:02d}/{anio}: '
                               'el mes está incompleto.')

        i_enc = next((i for i, f in enumerate(filas) if f and normalizar(f[0]) == 'descripcion'), None)
        if i_enc is None:
            raise ErrorLectura('No se encontró la fila de meses ("Descripción | Enero | Febrero ...")')
        col = next((j for j, v in enumerate(filas[i_enc]) if normalizar(v) in MESES[mes]), None)
        if col is None:
            raise ErrorLectura(f'El reporte no tiene la columna de {MESES[mes][0]}')

        def fila_con(etiqueta):
            return next((f for f in filas[i_enc + 1:] if any(normalizar(v).rstrip(':') == etiqueta for v in f[:3])),
                        None)

        total_fila, sub_fila = fila_con('total'), fila_con('sub total')
        if total_fila is None or col >= len(total_fila):
            raise ErrorLectura('No se encontró la fila "Total:" del reporte')
        total = numero(total_fila[col])
        if not total:
            raise ErrorLectura(f'El reporte no trae ventas de {MESES[mes][0]} {anio}')
        subtotal = numero(sub_fila[col]) if sub_fila is not None and col < len(sub_fila) else None
        neto = (total / TASA).quantize(Decimal('0.01'))

        lectura = Lectura(self.codigo, self.descripcion, [hoja.nombre], True, 'PEN', [], notas=[
            'Solo se puede comparar el total del mes: el reporte de Inforest no trae ventas por día.',
            f'Total de {MESES[mes][0]} con IGV ({_m(total)}) / 1,105 (IGV + IPM 10,5 % de restaurantes) = '
            f'{_m(neto)} sin impuestos.',
            'El reporte no tiene categoría de servicio ni propina.'])
        if subtotal is not None and abs(total - subtotal) > TOLERANCIA:
            lectura.notas.append(f'El Total incluye {_m(total - subtotal)} de "Promo bancos" (lo que reintegra el '
                                 'banco por promociones), que el franquiciado suma a la venta.')

        # Control con la "Venta neta" que calcula el franquiciado (en la misma hoja, celdas sueltas)
        venta_neta = next((f for f in filas if any(normalizar(v) == 'venta neta' for v in f)), None)
        if venta_neta is not None:
            valores = [numero(v) for v in venta_neta if isinstance(v, (int, float))]
            if any(v is not None and abs(v - neto) <= TOLERANCIA for v in valores):
                lectura.notas.append('Coincide con la "Venta neta" que calculó el franquiciado.')
            else:
                lectura.advertencias.append(
                    'La "Venta neta" del franquiciado (' + ', '.join(_m(v) for v in valores if v is not None) +
                    f') no coincide con {_m(neto)}: revisar la tasa o la promo bancaria.')
        else:
            lectura.advertencias.append('El reporte no trae la "Venta neta" del franquiciado: no se pudo controlar '
                                        'la tasa de IGV aplicada.')

        lectura.bloques = [Bloque(franquicia, total_mensual=neto,
                                  detalle=f'{hoja.nombre}: Total {MESES[mes][0]} / 1,105')]
        return lectura


PERFILES = [InforestVentaAnual()]
