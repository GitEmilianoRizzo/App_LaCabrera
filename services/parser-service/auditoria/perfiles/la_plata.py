"""La Plata (Argentina, ARS): carta de Declaración Jurada en xlsx ("...las ventas definitivas del mes de
Septiembre de 2026") con una tabla DIA | (mes abreviado: SEPT, AGOSTO) | TOTAL y una fila de total al pie que trae
al lado el total dividido 1,21.

Base: el TOTAL diario viene con IVA. Cuando el pie de la carta trae total / 1,21, ese 1,21 se usa para llevar cada día
a neto; si no, no se adivina: se deja el importe tal cual y se avisa."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

from ..base import Bloque, Dia, ErrorLectura, Lectura, Perfil
from ..lectores import es_xlsx, leer_hojas, normalizar, numero

FRANQUICIA = 'LA_PLATA'
IVA = Decimal('1.21')
MESES = {'enero': 1, 'febrero': 2, 'marzo': 3, 'abril': 4, 'mayo': 5, 'junio': 6, 'julio': 7, 'agosto': 8,
         'septiembre': 9, 'setiembre': 9, 'octubre': 10, 'noviembre': 11, 'diciembre': 12}


def _encabezado(hoja, hasta=20):
    for i, fila in enumerate(hoja.filas[:hasta]):
        enc = [normalizar(v) for v in fila]
        if 'dia' in enc and 'total' in enc:
            return i, enc.index('dia'), enc.index('total')
    return None


def _es_carta(hoja):
    return any('declaracion jurada' in normalizar(v) for fila in hoja.filas[:10] for v in fila if isinstance(v, str))


def _periodo(hoja):
    for fila in hoja.filas[:10]:
        for v in fila:
            if isinstance(v, str):
                m = re.search(r'ventas definitivas del mes de\s+([a-z]+)\s+de\s+(\d{4})', normalizar(v))
                if m and m.group(1) in MESES:
                    return int(m.group(2)), MESES[m.group(1)]
    return None


class LaPlataCarta(Perfil):
    codigo = 'LA_PLATA_CARTA'
    descripcion = 'La Plata – carta de Declaración Jurada (DIA | mes | TOTAL con IVA)'
    franquicias = (FRANQUICIA,)

    def reconoce(self, nombre, contenido):
        if not es_xlsx(contenido):
            return False
        try:
            hojas = leer_hojas(contenido, max_filas=20)
        except Exception:
            return False
        return any(_es_carta(h) and _encabezado(h) for h in hojas)

    def leer(self, nombre, contenido, anio, mes):
        hoja = next((h for h in leer_hojas(contenido) if _es_carta(h) and _encabezado(h)), None)
        if hoja is None:
            raise ErrorLectura('No se encontró la tabla DIA | TOTAL de la carta')
        periodo = _periodo(hoja)
        if periodo is None:
            raise ErrorLectura('La carta no dice de qué mes son las ventas ("ventas definitivas del mes de ...")')
        a, m = periodo
        i_enc, c_dia, c_total = _encabezado(hoja)

        dias, pie = {}, None
        for fila in hoja.filas[i_enc + 1:]:
            if not fila or c_total >= len(fila):
                continue
            d, n = numero(fila[c_dia]), numero(fila[c_total])
            if d is None:
                if n is not None and pie is None and dias:
                    pie = [numero(v) for v in fila[c_total:] if numero(v) is not None]
                continue
            if n is None:
                continue
            if d != int(d) or not 1 <= d <= 31:
                raise ErrorLectura(f'Día inválido en la tabla: {fila[c_dia]!r}')
            try:
                f = date(a, m, int(d))
            except ValueError:
                raise ErrorLectura(f'El día {int(d)} no existe en {m:02d}/{a}')
            if f in dias:
                raise ErrorLectura(f'El día {int(d)} aparece dos veces')
            dias[f] = Dia(f, n)
        if not dias:
            raise ErrorLectura('La tabla de la carta no tiene días')

        bruto = sum((x.neto for x in dias.values()), Decimal('0'))
        lectura = Lectura(self.codigo, self.descripcion, [hoja.nombre], None, 'ARS', [],
                          notas=[f'Período tomado del texto de la carta: {m:02d}/{a}.'])
        if pie and abs(bruto - pie[0]) > Decimal('0.05'):
            lectura.advertencias.append(f'La suma de los días ({bruto:.2f}) no coincide con el total al pie '
                                        f'({pie[0]:.2f}).')
        neto_pie = pie[1] if pie and len(pie) > 1 else None
        if neto_pie and abs(bruto / neto_pie - IVA) < Decimal('0.0005'):
            for x in dias.values():
                x.neto = x.neto / IVA
            lectura.impuestos_incluidos_origen = True
            lectura.notas.append('El TOTAL diario viene con IVA: la carta trae al pie el total / 1,21, y con ese '
                                 'mismo 1,21 se llevó cada día a neto.')
            lectura.advertencias.append('Neto calculado con IVA 21 % uniforme, como lo calcula el franquiciado al '
                                        'pie; si hubo ventas con otra alícuota o exentas, el neto real difiere.')
            detalle = f'{hoja.nombre}: TOTAL diario / 1,21'
        else:
            lectura.advertencias.append('No se sabe si el TOTAL diario incluye impuestos (la carta no trae el neto '
                                        'al pie): se compara el importe tal cual.')
            detalle = f'{hoja.nombre}: TOTAL diario tal cual'
        lectura.bloques = [Bloque(FRANQUICIA, dias, detalle=detalle)]
        return lectura


PERFILES = [LaPlataCarta()]
