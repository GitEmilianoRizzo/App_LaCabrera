"""Colombia (Bogotá La 85, Bogotá Zona G y Cartagena): "Transactions Summary" de Foodify exportado a xlsx.

Una fila por transacción (ID, Transaction #, Table, Time Start, Time End, Who Started, Who Close, Net, Final), con
encabezados y pies de página repetidos ("PRINTED: ... Page x of y") y una fila "Grand Totals[ n]" al final.
- Net es la venta sin impuestos: Final = Net × 1,19 (IVA 19 %), así que Net tampoco trae propina ni servicio
  (la propina no lleva IVA y rompería esa proporción). Se controla fila por fila.
- Día de negocio: la fecha de Time Start (apertura de la mesa); si la mesa se abrió antes de las 5:00 va al día
  anterior. Así las mesas que cierran después de medianoche quedan en el día en que se atendieron.
- Las transacciones anuladas aparecen con Net 0 junto a su nota crédito (tipo NC..., también en 0): no suman ni
  cuentan como ticket. Una nota crédito con importe resta.
El archivo no dice el local: se toma del nombre del archivo (La 85, Zona G, Cartagena)."""
from __future__ import annotations

import calendar
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

from ..base import Bloque, Dia, ErrorLectura, Lectura, Perfil
from ..lectores import es_xlsx, leer_hojas, normalizar, numero

NOMBRES = {
    'BOGOTA_FOODIFY': (r'\b85\b',),            # Bogotá La 85 (BOG_LA8501)
    'BOGOTA_COLCABRERA': (r'zona g\b',),       # Bogotá Zona G (BOG_ZG01)
    'CARTAGENA': (r'cartagena',),
}
HORA_CORTE = 5
IVA = Decimal('1.19')
TOLERANCIA = Decimal('1')
COLUMNAS = ('id', 'transaction #', 'time start', 'time end', 'net', 'final')


def _m(n) -> str:
    return f'{n:,.0f}'.replace(',', '.')


def _encabezado(filas):
    for i, fila in enumerate(filas):
        norm = [normalizar(v) for v in fila]
        if all(c in norm for c in COLUMNAS):
            return i, {c: norm.index(c) for c in COLUMNAS}
    return None, None


class FoodifyTransactionsSummary(Perfil):
    codigo = 'FOODIFY_TRANSACTIONS_SUMMARY'
    descripcion = 'Foodify – Transactions Summary (una fila por transacción, columna Net)'
    franquicias = tuple(NOMBRES)

    def reconoce(self, nombre, contenido):
        if not es_xlsx(contenido):
            return False
        try:
            hojas = leer_hojas(contenido, max_filas=30)
        except Exception:
            return False
        for h in hojas[:1]:
            titulo = any(normalizar(v) == 'transactions summary' for f in h.filas[:10] for v in f)
            return titulo and _encabezado(h.filas)[0] is not None
        return False

    def leer(self, nombre, contenido, anio, mes):
        hoja = leer_hojas(contenido)[0]
        i_enc, c = _encabezado(hoja.filas)
        if i_enc is None:
            raise ErrorLectura('No se encontró el encabezado ID / Time Start / Net / Final del Transactions Summary')

        dias = defaultdict(lambda: [Decimal('0'), 0])
        filas, suma_net, gran_total, gran_cant = 0, Decimal('0'), None, None
        ratios, despues_medianoche, anuladas, notas_credito = Counter(), 0, 0, 0
        for fila in hoja.filas[i_enc + 1:]:
            if not fila:
                continue
            primera = normalizar(fila[0])
            m = re.match(r'grand totals\s*\[\s*(\d+)\s*\]', primera)
            if m:
                gran_cant, gran_total = int(m[1]), numero(fila[c['net']]) if c['net'] < len(fila) else None
                continue
            ident = fila[c['id']] if c['id'] < len(fila) else None
            if isinstance(ident, str) and ident.strip().isdigit():
                ident = int(ident)
            if not isinstance(ident, (int, float)) or isinstance(ident, bool):
                continue   # encabezados repetidos, "PRINTED ... Page x of y", "End of Report"
            inicio, fin = fila[c['time start']], fila[c['time end']]
            net, final = numero(fila[c['net']]), numero(fila[c['final']])
            if not isinstance(inicio, datetime) or net is None:
                raise ErrorLectura(f'Transacción {ident} sin Time Start o Net legibles')
            filas += 1
            suma_net += net
            tipo = normalizar(fila[c['transaction #']])
            es_nc = tipo.startswith('nc')
            if es_nc:
                notas_credito += 1
                net = -abs(net)
            dia = (inicio - timedelta(days=1)).date() if inicio.hour < HORA_CORTE else inicio.date()
            if isinstance(fin, datetime) and fin.date() > dia:
                despues_medianoche += 1
            x = dias[dia]
            x[0] += net
            if net == 0:
                anuladas += not es_nc
                continue
            if not es_nc:
                x[1] += 1
            if final:
                ratios[(final / net).quantize(Decimal('0.01'))] += 1
        if not dias:
            raise ErrorLectura('El Transactions Summary no tiene transacciones')

        con_iva = ratios.get(IVA, 0)
        total_ratios = sum(ratios.values())
        lectura = Lectura(self.codigo, self.descripcion, [hoja.nombre], None, 'COP', [], notas=[
            f'Día de negocio = fecha de Time Start (si la mesa se abrió antes de las {HORA_CORTE}:00, va al día '
            f'anterior); {despues_medianoche} transacciones cerraron pasada la medianoche y quedaron en el día en '
            'que se abrieron.',
            'Tickets = transacciones con importe (sin las anuladas en 0 ni las notas crédito).'])
        if total_ratios and con_iva / total_ratios >= Decimal('0.95'):
            lectura.impuestos_incluidos_origen = False
            lectura.notas.append(f'Se usa Net, que viene sin impuestos: Final = Net × 1,19 (IVA 19 %) en {con_iva} de '
                                 f'{total_ratios} transacciones; por esa proporción Net tampoco incluye propina.')
            if con_iva < total_ratios:
                lectura.advertencias.append(f'{total_ratios - con_iva} transacciones con Final/Net distinto de 1,19.')
        else:
            dominante = ratios.most_common(1)[0][0] if ratios else None
            lectura.advertencias.append(
                f'Final/Net no es 1,19 (IVA) en la mayoría de las transacciones (más frecuente: {dominante}): '
                'no se puede confirmar que Net venga sin impuestos ni propina.')
        if anuladas or notas_credito:
            lectura.notas.append(f'{anuladas} transacciones anuladas (Net 0) y {notas_credito} notas crédito.')
        if gran_total is not None:
            if abs(gran_total - suma_net) > TOLERANCIA or (gran_cant is not None and gran_cant != filas):
                lectura.advertencias.append(
                    f'El "Grand Totals" del reporte ({gran_cant} transacciones, Net {_m(gran_total)}) no coincide '
                    f'con las filas leídas ({filas}, Net {_m(suma_net)}).')
            else:
                lectura.notas.append(f'Coincide con el Grand Totals del reporte ({filas} filas, Net {_m(gran_total)}).')
        else:
            lectura.advertencias.append('El reporte no trae la fila "Grand Totals": no se pudo controlar el total.')

        dias_obj = {d: Dia(d, n, tickets=t) for d, (n, t) in sorted(dias.items())}
        if any((d.year, d.month) == (anio, mes) for d in dias_obj):
            faltan = [date(anio, mes, d) for d in range(1, calendar.monthrange(anio, mes)[1] + 1)
                      if date(anio, mes, d) not in dias_obj]
            if faltan:
                lectura.advertencias.append('Sin transacciones el/los día(s) ' +
                                            ', '.join(f'{d:%d/%m}' for d in faltan) + '.')

        franquicia = self._franquicia(nombre)
        detalle = f'{hoja.nombre}: Net por día de negocio (Time Start, corte {HORA_CORTE}:00)'
        if franquicia:
            lectura.bloques = [Bloque(franquicia, dias_obj, detalle=detalle)]
        else:
            lectura.bloques = [Bloque(f, dias_obj, detalle=detalle) for f in NOMBRES]
            lectura.advertencias.append('El nombre del archivo no dice el local (La 85, Zona G o Cartagena): '
                                        'se toma la franquicia elegida.')
        return lectura

    @staticmethod
    def _franquicia(nombre):
        n = normalizar(nombre)
        for codigo, patrones in NOMBRES.items():
            if any(re.search(p, n) for p in patrones):
                return codigo
        return None


PERFILES = [FoodifyTransactionsSummary()]
