"""Chile – Áreas de Chile (CLP): libro de ventas diario "Día | Ventas Netas | Iva | Ventas Brutas" con el local en el
título (p. ej. "SANT. AEROP. LA CABRERA"), una fila "Totales" y "BOLETAS EMITIDAS" del mes. El día viene como fecha
o como texto "1  Agosto 2026". Se usa Ventas Netas (sin IVA).

El local sale del título, no del nombre del archivo (el de agosto 2026 se llamaba "...La Cabrera al Paso..." pero
el contenido es del aeropuerto)."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

from ..base import Bloque, Dia, ErrorLectura, Lectura, Perfil
from ..lectores import es_xls, es_xlsx, fecha, leer_hojas, normalizar, numero

# Texto del título -> código de dim.Franquicia
LOCALES = (('aerop', 'AEROPUERTOS_CHILE'), ('al paso', 'AL_PASO_CHILE'))
MESES = {'enero': 1, 'febrero': 2, 'marzo': 3, 'abril': 4, 'mayo': 5, 'junio': 6, 'julio': 7, 'agosto': 8,
         'septiembre': 9, 'setiembre': 9, 'octubre': 10, 'noviembre': 11, 'diciembre': 12}


def _encabezado(hoja, hasta=10):
    for i, fila in enumerate(hoja.filas[:hasta]):
        enc = [normalizar(v) for v in fila]
        if 'dia' in enc and 'ventas netas' in enc and 'ventas brutas' in enc:
            return i, enc
    return None


def _dia(valor):
    f = fecha(valor)
    if f is not None or not isinstance(valor, str):
        return f
    m = re.match(r'^(\d{1,2})\s+([a-z]+)\s+(\d{4})$', normalizar(valor))
    if m and m.group(2) in MESES:
        try:
            return date(int(m.group(3)), MESES[m.group(2)], int(m.group(1)))
        except ValueError:
            return None
    return None


class ChileAreasLibro(Perfil):
    codigo = 'CHILE_AREAS_LIBRO'
    descripcion = 'Chile (Áreas de Chile) – libro de ventas diario (Día | Ventas Netas | Iva | Ventas Brutas)'
    franquicias = ('AEROPUERTOS_CHILE',)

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
            raise ErrorLectura('No se encontraron las columnas Día, Ventas Netas y Ventas Brutas')
        i_enc, enc = _encabezado(hoja)
        c_dia, c_neto, c_bruto = enc.index('dia'), enc.index('ventas netas'), enc.index('ventas brutas')
        c_iva = enc.index('iva') if 'iva' in enc else None

        titulo = ' '.join(normalizar(v) for fila in hoja.filas[:i_enc] for v in fila if isinstance(v, str))
        franquicia = next((c for clave, c in LOCALES if clave in titulo), None)
        if franquicia is None:
            raise ErrorLectura(f'El título del libro no dice el local ("{titulo or "sin título"}"): no se puede '
                               f'asignar a una franquicia')

        dias, totales, boletas, descuadres = {}, None, None, []
        for fila in hoja.filas[i_enc + 1:]:
            if not fila:
                continue
            etiqueta = normalizar(fila[c_dia]) if isinstance(fila[c_dia], str) else ''
            if etiqueta == 'totales':
                totales = numero(fila[c_neto])
                continue
            if etiqueta == 'boletas emitidas':
                boletas = numero(fila[1]) if len(fila) > 1 else None
                continue
            f = _dia(fila[c_dia])
            if f is None:
                continue
            n = numero(fila[c_neto])
            if n is None:
                raise ErrorLectura(f'El día {f:%d/%m/%Y} tiene Ventas Netas ilegibles: {fila[c_neto]!r}')
            if f in dias:
                raise ErrorLectura(f'El día {f:%d/%m/%Y} aparece dos veces')
            iva, bruto = (numero(fila[c_iva]) if c_iva is not None else None), numero(fila[c_bruto])
            if iva is not None and bruto is not None and abs(n + iva - bruto) > 1:
                descuadres.append(f'{f:%d/%m}')
            dias[f] = Dia(f, n)
        if not dias:
            raise ErrorLectura('El libro no tiene días')

        lectura = Lectura(self.codigo, self.descripcion, [hoja.nombre], False, 'CLP',
                          [Bloque(franquicia, dias, detalle=f'{hoja.nombre}: Ventas Netas por día')],
                          notas=['Se usa la columna Ventas Netas (sin IVA); Iva y Ventas Brutas solo para control.'])
        if boletas is not None:
            lectura.notas.append(f'Boletas emitidas en el mes: {int(boletas)} (solo total mensual, no por día).')
        suma = sum((d.neto for d in dias.values()), Decimal('0'))
        if totales is not None and abs(suma - totales) > 1:
            lectura.advertencias.append(f'La suma de los días ({suma:.2f}) no coincide con la fila Totales '
                                        f'({totales:.2f}).')
        if descuadres:
            lectura.advertencias.append(f'Netas + Iva no da Brutas en {len(descuadres)} días: '
                                        f'{", ".join(descuadres[:10])}.')
        return lectura


PERFILES = [ChileAreasLibro()]
