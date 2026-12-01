"""Málaga (España, EUR): listado de series de facturación por día ("Empresas | Centro | Fecha | [Caja] | Serie |
Serie inicio | Serie fin | Importe Neto | Impuestos | Total"). La fecha viene como texto "01/09/2026 ma.".
Puede haber varias filas por día (series FS, FT, FR rectificativas en negativo): se suma Importe Neto (sin IVA)
por fecha. Llega en .xls (agosto) o .xlsx (septiembre)."""
from __future__ import annotations

from decimal import Decimal

from ..base import Bloque, Dia, ErrorLectura, Lectura, Perfil
from ..lectores import es_xls, es_xlsx, fecha, leer_hojas, normalizar, numero

FRANQUICIA = 'MALAGA'


def _encabezado(hoja, hasta=10):
    for i, fila in enumerate(hoja.filas[:hasta]):
        enc = [normalizar(v) for v in fila]
        if 'fecha' in enc and 'importe neto' in enc and 'serie' in enc and 'impuestos' in enc:
            return i, enc
    return None


class MalagaSeries(Perfil):
    codigo = 'MALAGA_SERIES'
    descripcion = 'Málaga – ventas por serie y día (Fecha | Serie | Importe Neto | Impuestos | Total)'
    franquicias = (FRANQUICIA,)

    def reconoce(self, nombre, contenido):
        if not (es_xlsx(contenido) or es_xls(contenido)):
            return False
        try:
            hojas = leer_hojas(contenido, max_filas=10)
        except Exception:
            return False
        return any(_encabezado(h) for h in hojas)

    def leer(self, nombre, contenido, anio, mes):
        hoja = next((h for h in leer_hojas(contenido) if _encabezado(h)), None)
        if hoja is None:
            raise ErrorLectura('No se encontraron las columnas Fecha, Serie e Importe Neto')
        i_enc, enc = _encabezado(hoja)
        c_fecha, c_neto = enc.index('fecha'), enc.index('importe neto')

        dias, filas, total_planilla = {}, 0, None
        for fila in hoja.filas[i_enc + 1:]:
            if not fila:
                continue
            valor = fila[c_fecha] if c_fecha < len(fila) else None
            n = numero(fila[c_neto]) if c_neto < len(fila) else None
            f = fecha(valor)
            if f is None:
                if all(v is None for v in fila[:c_fecha + 1]) and n is not None and total_planilla is None:
                    total_planilla = n                      # fila de totales al pie
                continue
            if n is None:
                raise ErrorLectura(f'La fila del {f:%d/%m/%Y} tiene un Importe Neto ilegible: {fila[c_neto]!r}')
            filas += 1
            if f in dias:
                dias[f].neto += n
            else:
                dias[f] = Dia(f, n)
        if not dias:
            raise ErrorLectura('El listado no tiene días')

        lectura = Lectura(self.codigo, self.descripcion, [hoja.nombre], False, 'EUR',
                          [Bloque(FRANQUICIA, dias, detalle=f'{hoja.nombre}: Importe Neto por Fecha')],
                          notas=[f'Se sumó Importe Neto (sin IVA) de {filas} filas por fecha, incluidas las series '
                                 f'rectificativas en negativo; Impuestos y Total se ignoran.',
                                 'El archivo no trae el nombre de la ciudad: este formato es el de Málaga.'])
        if total_planilla is not None:
            suma = sum((d.neto for d in dias.values()), Decimal('0'))
            if abs(suma - total_planilla) > Decimal('0.05'):
                lectura.advertencias.append(f'La suma de los días ({suma:.2f}) no coincide con el total de la '
                                            f'planilla ({total_planilla:.2f}).')
        return lectura


PERFILES = [MalagaSeries()]
