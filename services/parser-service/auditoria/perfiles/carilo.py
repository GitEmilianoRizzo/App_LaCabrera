"""Cariló (Argentina, ARS): "Declaración de Ventas" con una hoja por mes ("09-2026", "08-2026"... y meses viejos,
a veces repetidos como "02-2025 (2)"). Cada hoja: título "VENTAS LA CABRERA", dos columnas fecha | venta, una fila
con el total, "FACTURACION NETA" y el cálculo del fee.

Base: las ventas diarias vienen con IVA. La propia hoja lo dice al calcular "FACTURACION NETA" como total / 1,21;
cuando ese cociente da 1,21 se usa para llevar cada día a neto. Si la hoja no trae la facturación neta (o el cociente
no es 1,21) no se adivina: se deja el importe tal cual y se avisa."""
from __future__ import annotations

import re
from decimal import Decimal

from ..base import Bloque, Dia, ErrorLectura, Lectura, Perfil
from ..lectores import es_xlsx, fecha, leer_hojas, normalizar, numero

FRANQUICIA = 'CARILO'
IVA = Decimal('1.21')
PATRON_HOJA = re.compile(r'^(\d{2})-(\d{4})')


def _es_declaracion(hoja):
    return any(fila and normalizar(fila[0]) == 'ventas la cabrera' for fila in hoja.filas[:10])


class CariloDeclaracion(Perfil):
    codigo = 'CARILO_DECLARACION'
    descripcion = 'Cariló – Declaración de Ventas (una hoja por mes "MM-AAAA": fecha | venta con IVA)'
    franquicias = (FRANQUICIA,)

    def reconoce(self, nombre, contenido):
        if not es_xlsx(contenido):
            return False
        try:
            hojas = leer_hojas(contenido, max_filas=10)
        except Exception:
            return False
        return any(PATRON_HOJA.match(h.nombre.strip()) and _es_declaracion(h) for h in hojas)

    def leer(self, nombre, contenido, anio, mes):
        hojas = [h for h in leer_hojas(contenido) if PATRON_HOJA.match(h.nombre.strip())]
        if not hojas:
            raise ErrorLectura('No hay hojas con nombre "MM-AAAA"')
        buscada = f'{mes:02d}-{anio}'
        del_periodo = [h for h in hojas if PATRON_HOJA.match(h.nombre.strip()).group(0) == buscada]
        if not del_periodo:
            # Sin la hoja del período: se lee la más nueva para que el control de período lo informe
            hoja = max(hojas, key=lambda h: tuple(reversed(PATRON_HOJA.match(h.nombre.strip()).groups())))
        else:
            hoja = del_periodo[0]

        dias, total_planilla, neta, i = {}, None, None, 0
        filas = hoja.filas
        while i < len(filas):
            fila = filas[i]
            if fila:
                f = fecha(fila[0])
                n = numero(fila[1]) if len(fila) > 1 else None
                if f is not None and n is not None:
                    if f in dias:
                        raise ErrorLectura(f'El día {f:%d/%m/%Y} aparece dos veces en la hoja {hoja.nombre}')
                    dias[f] = Dia(f, n)
                elif f is None and fila[0] is None and n is not None and total_planilla is None and dias:
                    total_planilla = n
                elif normalizar(fila[0]) == 'facturacion neta':
                    siguiente = filas[i + 1] if i + 1 < len(filas) else []
                    neta = next((numero(v) for v in siguiente if numero(v) is not None), None)
            i += 1
        if not dias:
            raise ErrorLectura(f'La hoja {hoja.nombre} no tiene días con venta')

        bruto = sum((d.neto for d in dias.values()), Decimal('0'))
        lectura = Lectura(self.codigo, self.descripcion, [hoja.nombre], None, 'ARS', [],
                          notas=[f'Se leyó la hoja {hoja.nombre} (una por mes); columnas fecha | venta.'])
        if len(del_periodo) > 1:
            lectura.advertencias.append(f'Hay {len(del_periodo)} hojas para {buscada}: se usó "{hoja.nombre}".')
        if total_planilla is not None and abs(bruto - total_planilla) > Decimal('0.05'):
            lectura.advertencias.append(f'La suma de los días ({bruto:.2f}) no coincide con el total de la hoja '
                                        f'({total_planilla:.2f}).')

        if neta and abs(bruto / neta - IVA) < Decimal('0.0005'):
            for d in dias.values():
                d.neto = d.neto / IVA
            lectura.impuestos_incluidos_origen = True
            lectura.notas.append('Las ventas diarias vienen con IVA: la hoja calcula FACTURACION NETA = total / 1,21, '
                                 'y con ese mismo 1,21 se llevó cada día a neto.')
            lectura.advertencias.append('Neto calculado con IVA 21 % uniforme, como lo calcula el franquiciado en la '
                                        'hoja; si hubo ventas con otra alícuota o exentas, el neto real difiere.')
            detalle = f'{hoja.nombre}: venta diaria / 1,21'
        else:
            lectura.advertencias.append('No se sabe si la venta diaria incluye impuestos (la hoja no trae una '
                                        'FACTURACION NETA que lo confirme): se compara el importe tal cual.')
            detalle = f'{hoja.nombre}: venta diaria tal cual'
        lectura.bloques = [Bloque(FRANQUICIA, dias, detalle=detalle)]
        return lectura


PERFILES = [CariloDeclaracion()]
