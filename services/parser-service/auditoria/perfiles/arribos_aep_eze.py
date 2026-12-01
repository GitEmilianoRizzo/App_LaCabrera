"""Aeroparque y Ezeiza (Arribos S.A. / 2006 S.A.): libro diario contable de ventas en xlsx.

Una hoja por punto de venta ("Diario PV 78 AEP- 092026", "Diario PV 59 EZE - 092026": el nombre cambia con el mes)
con una fila por asiento: fecha, cuenta, debe y haber. Las facturas (FCPDV, FTL) van al haber de la cuenta de
ventas 4.1.1.1.xx ("VENTAS PUBLICO Y PERSONAL ...", "Ventas netas sin impuesto") y las notas de crédito (NCFI) al
debe. Venta neta del día = suma(haber - debe) de las filas de esa cuenta. La hoja TOTALES trae el subtotal mensual
sin IVA y la cantidad de tickets del mes: se usa para controlar el total.
Las hojas "Diferencias I/II" son datos viejos (2019) y no se leen."""
from __future__ import annotations

import calendar
import re
from collections import defaultdict
from datetime import date
from decimal import Decimal

from ..base import Bloque, Dia, ErrorLectura, Lectura, Perfil
from ..lectores import es_xlsx, fecha, leer_hojas, normalizar, numero

# Hoja del diario -> franquicia (por la sigla del aeropuerto en el nombre de la hoja)
SIGLAS = {'AEP': 'AEROPARQUE', 'EZE': 'EZEIZA'}
CUENTA_VENTAS = '4.1.1.1'
TOLERANCIA = Decimal('1')


def _hojas_diario(nombres):
    """{franquicia: nombre de hoja} para las hojas "Diario PV ... AEP/EZE ..."."""
    res = {}
    for n in nombres:
        nn = normalizar(n)
        if not nn.startswith('diario pv'):
            continue
        for sigla, franquicia in SIGLAS.items():
            if re.search(rf'\b{sigla.lower()}\b', nn):
                res.setdefault(franquicia, n)
    return res


def _m(n) -> str:
    """Importe con formato argentino: 1.234.567,89."""
    return f'{n:,.2f}'.replace(',', '_').replace('.', ',').replace('_', '.')


def _dias_faltantes(dias, anio, mes):
    return [date(anio, mes, d) for d in range(1, calendar.monthrange(anio, mes)[1] + 1)
            if date(anio, mes, d) not in dias]


def _nombres_hojas(contenido):
    # Con max_filas=1 se lee solo el encabezado de cada hoja (lectores no expone los nombres por separado)
    return [h.nombre for h in leer_hojas(contenido, max_filas=1)]


class ArribosDiarioVentas(Perfil):
    codigo = 'ARRIBOS_DIARIO_VENTAS'
    descripcion = 'Aeroparque / Ezeiza – libro diario contable de ventas (hojas "Diario PV" y TOTALES)'
    franquicias = tuple(SIGLAS.values())

    def reconoce(self, nombre, contenido):
        if not es_xlsx(contenido):
            return False
        try:
            primeras = {h.nombre: h.filas for h in leer_hojas(contenido, max_filas=1)}
        except Exception:
            return False
        hojas = _hojas_diario(primeras)
        if not hojas:
            return False
        filas = primeras[next(iter(hojas.values()))]
        enc = [normalizar(v) for v in (filas[0] if filas else [])]
        return all(c in enc for c in ('fecha', 'cod_cuenta', 'debe', 'haber'))

    def leer(self, nombre, contenido, anio, mes):
        nombres = _nombres_hojas(contenido)
        por_franquicia = _hojas_diario(nombres)
        if not por_franquicia:
            raise ErrorLectura('No hay hojas "Diario PV ... AEP/EZE" en el archivo')
        usar = list(por_franquicia.values()) + (['TOTALES'] if 'TOTALES' in nombres else [])
        hojas = {h.nombre: h for h in leer_hojas(contenido, solo=usar)}

        lectura = Lectura(self.codigo, self.descripcion, usar, False, 'ARS', [], notas=[
            'Venta neta diaria = haber - debe de la cuenta de ventas 4.1.1.1 ("Ventas netas sin impuesto"): '
            'facturas al haber, notas de crédito (NCFI) al debe, que restan. Los montos ya vienen sin IVA.',
            'Las hojas "Diferencias I/II" (datos de 2019) no se usan.'])
        totales = self._totales(hojas.get('TOTALES'))

        for franquicia, nombre_hoja in por_franquicia.items():
            dias, notas_credito = self._leer_diario(hojas[nombre_hoja])
            if not dias:
                raise ErrorLectura(f'La hoja "{nombre_hoja}" no tiene asientos en la cuenta de ventas {CUENTA_VENTAS}')
            bloque = Bloque(franquicia, {f: Dia(f, n) for f, n in sorted(dias.items())},
                            detalle=f'{nombre_hoja}: haber - debe de la cuenta {CUENTA_VENTAS}')
            lectura.bloques.append(bloque)
            faltan = _dias_faltantes(bloque.dias, anio, mes)
            if faltan and any((f.year, f.month) == (anio, mes) for f in bloque.dias):
                lectura.advertencias.append(f'{franquicia}: el diario no tiene asientos de venta el/los día(s) '
                                            + ', '.join(f'{f:%d/%m}' for f in faltan) + '.')
            if notas_credito:
                lectura.notas.append(f'{franquicia}: {notas_credito} notas de crédito restadas.')
            sigla = next(s for s, f in SIGLAS.items() if f == franquicia)
            control = totales.get(sigla)
            if control is None:
                lectura.advertencias.append(f'{franquicia}: no se encontró el total de control en la hoja TOTALES.')
                continue
            subtotal, tickets = control
            dif = bloque.total() - subtotal
            if abs(dif) > TOLERANCIA:
                lectura.advertencias.append(
                    f'{franquicia}: la suma diaria del diario ({_m(bloque.total())}) no coincide con el subtotal '
                    f'sin IVA de la hoja TOTALES ({_m(subtotal)}); diferencia {_m(dif)}.')
            else:
                lectura.notas.append(f'{franquicia}: el total coincide con la hoja TOTALES ({_m(subtotal)} sin IVA).')
            if tickets is not None:
                lectura.notas.append(f'{franquicia}: la hoja TOTALES trae {tickets} tickets en el mes '
                                     '(sin detalle diario: no se cargan por día).')
        return lectura

    @staticmethod
    def _leer_diario(hoja):
        enc = [normalizar(v) for v in (hoja.filas[0] if hoja.filas else [])]
        try:
            c_fecha, c_cuenta = enc.index('fecha'), enc.index('cod_cuenta')
            c_debe, c_haber = enc.index('debe'), enc.index('haber')
        except ValueError:
            raise ErrorLectura(f'La hoja "{hoja.nombre}" no tiene las columnas fecha, cod_cuenta, debe y haber')
        c_desc = enc.index('desc_asto') if 'desc_asto' in enc else None
        dias = defaultdict(lambda: Decimal('0'))
        notas_credito = 0
        for fila in hoja.filas[1:]:
            if len(fila) <= max(c_fecha, c_cuenta, c_debe, c_haber):
                continue
            cuenta = str(fila[c_cuenta] or '').strip()
            if not cuenta.startswith(CUENTA_VENTAS):
                continue
            f = fecha(fila[c_fecha])
            if f is None:
                continue
            debe, haber = numero(fila[c_debe]) or Decimal('0'), numero(fila[c_haber]) or Decimal('0')
            dias[f] += haber - debe
            if c_desc is not None and normalizar(fila[c_desc]).startswith('nc'):
                notas_credito += 1
        return dict(dias), notas_credito

    @staticmethod
    def _totales(hoja):
        """{'AEP': (subtotal sin IVA, tickets), 'EZE': ...} de las filas "TOTAL VENTAS AEP/EZE ..."."""
        if hoja is None:
            return {}
        res, enc = {}, None
        for fila in hoja.filas:
            norm = [normalizar(v) for v in fila]
            if 'subtotal' in norm:
                enc = norm
                continue
            if not fila or enc is None:
                continue
            m = re.match(r'total ventas (aep|eze)\b', norm[0])
            if not m:
                continue
            c_sub = enc.index('subtotal')
            c_tic = next((i for i, v in enumerate(enc) if v.startswith('cantidad de tickets')), None)
            subtotal = numero(fila[c_sub]) if c_sub < len(fila) else None
            tickets = numero(fila[c_tic]) if c_tic is not None and c_tic < len(fila) else None
            if subtotal is not None:
                res[m[1].upper()] = (subtotal, int(tickets) if tickets is not None else None)
        return res


PERFILES = [ArribosDiarioVentas()]
