"""Chile – Inversiones Bonarda (Al Paso y Egaña) e Inversiones Caladoc (Alonso e Isidora): libro de ventas del SII.

El archivo trae, por sociedad:
- BASE: una fila por documento tributario electrónico (Tipo DTE, Folio, Emisión, Monto Exento, Monto Neto, IVA,
  Monto Total, Monto No Facturable, Anulado, Eliminado, Autorizado SII, Nombre POS, Ref. BOL / Ref. FE...).
- "TD ...": tablas dinámicas de las boletas (DTE 39) por punto de venta y día.
- "Resumen <local>": el libro armado por el franquiciado, con su RESUMEN GENERAL (lo que declara por local).

La venta diaria por local sale de BASE: boletas (39/41), facturas (33/34) y notas de débito (56) suman Monto
Exento + Monto Neto (sin IVA y sin "Monto No Facturable", que es la propina); las notas de crédito (61) restan y se
asignan al local del documento que anulan (Ref. BOL / Ref. FE), porque se emiten todas desde un solo POS. Se excluyen
los documentos anulados, eliminados o no autorizados por el SII. Las TD y los Resumen se usan como control."""
from __future__ import annotations

import calendar
import re
from collections import defaultdict
from datetime import date
from decimal import Decimal

from ..base import Bloque, Dia, ErrorLectura, Lectura, Perfil
from ..lectores import es_xlsx, fecha, leer_hojas, normalizar, numero

# Punto de venta (Nombre POS) -> franquicia. Verificado: las boletas de cada POS en BASE coinciden en cantidad y
# monto neto con su TD y con las del "Resumen <local>" del mismo nombre.
POS = {
    'LCAP01_PA': 'AL_PASO_CHILE',   # Resumen Al paso (Vitacura)
    'LCAP01_PE': 'EGANA',           # Resumen Al paso Egaña
    'LCALONSO01': 'ALONSO',         # Resumen Alonso
    'LCISIDORA01': 'ISIDORA',       # Resumen Isidora
}
# Hoja "Resumen <local>" -> franquicia (para el control con lo que declara el franquiciado)
RESUMENES = {'al paso': 'AL_PASO_CHILE', 'al paso egana': 'EGANA', 'alonso': 'ALONSO', 'isidora': 'ISIDORA'}

VENTAS = {33, 34, 39, 41, 56}      # facturas, facturas exentas, boletas, boletas exentas, notas de débito
NOTA_CREDITO = 61
BOLETAS = {39, 41}
COLUMNAS = ('tipo dte', 'folio', 'emision', 'monto exento', 'monto neto', 'nombre pos')
TOLERANCIA = Decimal('1')


def _m(n) -> str:
    return f'{n:,.0f}'.replace(',', '.')


def _entero(v):
    n = numero(v)
    return int(n) if n is not None else None


def _si(v) -> bool:
    return normalizar(v) in ('si', 's', 'yes', 'true', '1')


class LibroVentasChile(Perfil):
    codigo = 'CHILE_LIBRO_VENTAS_SII'
    descripcion = 'Chile – libro de ventas SII (hoja BASE por documento, TD y Resumen por local)'
    franquicias = tuple(POS.values())

    def reconoce(self, nombre, contenido):
        if not es_xlsx(contenido):
            return False
        try:
            primeras = {h.nombre: h.filas for h in leer_hojas(contenido, max_filas=1)}
        except Exception:
            return False
        base = primeras.get('BASE')
        if not base:
            return False
        enc = [normalizar(v) for v in base[0]]
        return all(c in enc for c in COLUMNAS) and any(normalizar(n).startswith('resumen') for n in primeras)

    def leer(self, nombre, contenido, anio, mes):
        nombres = [h.nombre for h in leer_hojas(contenido, max_filas=1)]
        td = [n for n in nombres if normalizar(n).startswith('td ')]
        resumenes = [n for n in nombres if normalizar(n).startswith('resumen ')]
        hojas = {h.nombre: h for h in leer_hojas(contenido, solo=['BASE'] + td + resumenes)}
        base = hojas['BASE']
        enc = [normalizar(v) for v in base.filas[0]]
        if not all(c in enc for c in COLUMNAS):
            raise ErrorLectura('La hoja BASE no tiene las columnas Tipo DTE, Folio, Emisión, Monto Exento, '
                               'Monto Neto y Nombre POS')
        c = {k: enc.index(k) for k in COLUMNAS}
        opc = {k: (enc.index(k) if k in enc else None)
               for k in ('anulado', 'eliminado', 'autorizado sii', 'ref. bol', 'ref. fe')}

        def val(fila, k):
            i = c.get(k, opc.get(k))
            return fila[i] if i is not None and i < len(fila) else None

        docs = [f for f in base.filas[1:] if f and _entero(val(f, 'tipo dte')) is not None]
        if not docs:
            raise ErrorLectura('La hoja BASE no tiene documentos')

        # POS de cada documento, para asignar las notas de crédito al local del documento que anulan
        pos_doc = {(_entero(val(f, 'tipo dte')), _entero(val(f, 'folio'))): str(val(f, 'nombre pos') or '').strip()
                   for f in docs}

        dias = defaultdict(lambda: defaultdict(lambda: [Decimal('0'), 0]))   # franquicia -> fecha -> [neto, docs]
        boletas_pos = defaultdict(lambda: [0, Decimal('0')])                  # control con las TD
        excluidos, sin_ref, pos_desconocido, otros_tipos = [], [Decimal('0'), 0], defaultdict(Decimal), defaultdict(int)
        nc_reasignadas = 0
        for f in docs:
            tipo, folio = _entero(val(f, 'tipo dte')), _entero(val(f, 'folio'))
            pos = str(val(f, 'nombre pos') or '').strip()
            neto = (numero(val(f, 'monto exento')) or Decimal('0')) + (numero(val(f, 'monto neto')) or Decimal('0'))
            if tipo in BOLETAS:
                boletas_pos[pos][0] += 1
                boletas_pos[pos][1] += numero(val(f, 'monto neto')) or Decimal('0')
            if tipo not in VENTAS and tipo != NOTA_CREDITO:
                otros_tipos[tipo] += 1
                continue
            aut = normalizar(val(f, 'autorizado sii'))
            if _si(val(f, 'anulado')) or _si(val(f, 'eliminado')) or aut.startswith(('unauth', 'reject', 'rechaz')):
                excluidos.append((tipo, folio, neto))
                continue
            dia = fecha(val(f, 'emision'))
            if dia is None:
                raise ErrorLectura(f'Documento {tipo}-{folio} sin fecha de emisión legible')
            if tipo == NOTA_CREDITO:
                neto = -abs(neto)
                ref_bol, ref_fe = _entero(val(f, 'ref. bol')), _entero(val(f, 'ref. fe'))
                ref = (pos_doc.get((39, ref_bol)) or pos_doc.get((41, ref_bol)) if ref_bol else
                       pos_doc.get((33, ref_fe)) or pos_doc.get((34, ref_fe)) if ref_fe else None)
                if ref:
                    nc_reasignadas += ref != pos
                    pos = ref
                else:
                    sin_ref[0] += neto
                    sin_ref[1] += 1
            franquicia = POS.get(pos)
            if franquicia is None:
                pos_desconocido[pos or '(sin POS)'] += neto
                continue
            x = dias[franquicia][dia]
            x[0] += neto
            if tipo != NOTA_CREDITO:
                x[1] += 1

        lectura = Lectura(self.codigo, self.descripcion, ['BASE'] + td + resumenes, False, 'CLP', [], notas=[
            'Venta neta = Monto Exento + Monto Neto de BASE (sin IVA y sin "Monto No Facturable", la propina): '
            'boletas 39/41, facturas 33/34 y notas de débito 56 suman; notas de crédito 61 restan el día en que se '
            'emiten. Tickets = documentos de venta emitidos en el día (boletas + facturas).',
            'Locales por Nombre POS: ' + ', '.join(f'{p} → {fr}' for p, fr in POS.items()) + '.'])
        for franquicia in [fr for fr in POS.values() if fr in dias]:
            lectura.bloques.append(Bloque(
                franquicia, {d: Dia(d, n, tickets=t) for d, (n, t) in sorted(dias[franquicia].items())},
                detalle='BASE: ' + ', '.join(p for p, fr in POS.items() if fr == franquicia)))
        if not lectura.bloques:
            raise ErrorLectura('BASE no tiene documentos de los puntos de venta conocidos (' + ', '.join(POS) + ')')

        for b in lectura.bloques:
            if not any((d.year, d.month) == (anio, mes) for d in b.dias):
                continue
            faltan = [date(anio, mes, d) for d in range(1, calendar.monthrange(anio, mes)[1] + 1)
                      if date(anio, mes, d) not in b.dias]
            if faltan:
                lectura.advertencias.append(f'{b.franquicia}: sin documentos el/los día(s) '
                                            + ', '.join(f'{d:%d/%m}' for d in faltan) + ' (¿local cerrado?).')
        if nc_reasignadas:
            lectura.notas.append(f'{nc_reasignadas} notas de crédito emitidas desde otro POS se asignaron al local '
                                 'de la boleta o factura que anulan (Ref. BOL / Ref. FE).')
        if sin_ref[1]:
            lectura.advertencias.append(
                f'{sin_ref[1]} notas de crédito ({_m(sin_ref[0])}) anulan documentos que no están en este libro '
                '(de meses anteriores): se restaron en el local del POS que las emitió.')
        if excluidos:
            lectura.notas.append(f'Se excluyeron {len(excluidos)} documentos anulados, eliminados o no autorizados '
                                 f'por el SII (neto {_m(sum(e[2] for e in excluidos))}).')
        for pos, monto in pos_desconocido.items():
            lectura.advertencias.append(f'Punto de venta {pos} sin franquicia asignada: {_m(monto)} no se cargaron '
                                        '(¿local nuevo, por ejemplo El Rodeo?).')
        for tipo, n in otros_tipos.items():
            lectura.advertencias.append(f'{n} documentos de tipo DTE {tipo} no se consideran venta y no se sumaron.')

        self._control_td(lectura, [hojas[n] for n in td], boletas_pos)
        self._control_resumen(lectura, [hojas[n] for n in resumenes])
        return lectura

    @staticmethod
    def _control_td(lectura, hojas, boletas_pos):
        """Compara las boletas de BASE con el 'Total general' de cada tabla dinámica por POS."""
        vistos = set()
        for hoja in hojas:
            filas = hoja.filas
            for i, fila in enumerate(filas):
                for j, v in enumerate(fila):
                    if normalizar(v) != 'nombre pos' or j + 1 >= len(fila):
                        continue
                    pos = str(fila[j + 1] or '').strip()
                    if pos not in POS:
                        continue
                    total = next((f for f in filas[i + 1:] if len(f) > j + 2 and normalizar(f[j]) == 'total general'),
                                 None)
                    if total is None:
                        continue
                    cant, neto = _entero(total[j + 1]), numero(total[j + 2])
                    vistos.add(pos)
                    b_cant, b_neto = boletas_pos.get(pos, [0, Decimal('0')])
                    if cant != b_cant or neto is None or abs(neto - b_neto) > TOLERANCIA:
                        lectura.advertencias.append(
                            f'{POS[pos]}: la tabla "{hoja.nombre}" ({pos}) suma {cant} boletas por {_m(neto or 0)} '
                            f'y BASE {b_cant} por {_m(b_neto)}: el detalle no cuadra con la tabla dinámica.')
                    else:
                        lectura.notas.append(f'{POS[pos]}: las boletas de BASE coinciden con la tabla "{hoja.nombre}" '
                                             f'({cant} boletas, neto {_m(neto)}).')
        faltan = [p for p in boletas_pos if p in POS and p not in vistos]
        if hojas and faltan:
            lectura.advertencias.append('No se encontró tabla dinámica de control para ' + ', '.join(faltan) + '.')

    @staticmethod
    def _control_resumen(lectura, hojas):
        """Lo que el franquiciado declara por local (TOTALES del RESUMEN GENERAL) contra lo leído de BASE."""
        bloques = {b.franquicia: b for b in lectura.bloques}
        for hoja in hojas:
            franquicia = RESUMENES.get(re.sub(r'^resumen ', '', normalizar(hoja.nombre)))
            if franquicia not in bloques:
                continue
            en_resumen, c_afecto, declarado, lineas = False, None, None, []
            for fila in hoja.filas:
                norm = [normalizar(v) for v in fila]
                if 'resumen general' in norm:
                    en_resumen = True
                    continue
                if not en_resumen:
                    continue
                if 'monto afecto' in norm:
                    c_afecto = norm.index('monto afecto')
                    continue
                if c_afecto is None or c_afecto >= len(fila):
                    continue
                if 'totales' in norm:
                    declarado = numero(fila[c_afecto])
                    break
                etiqueta = next((v for v in fila if isinstance(v, str) and v.strip()), None)
                monto = numero(fila[c_afecto])
                if etiqueta and monto:
                    lineas.append(f'{etiqueta.strip()} {_m(monto)}')
            if declarado is None:
                continue
            leido = bloques[franquicia].total()
            dif = declarado - leido
            if abs(dif) > TOLERANCIA:
                lectura.advertencias.append(
                    f'{franquicia}: el franquiciado declara {_m(declarado)} en "{hoja.nombre}" (TOTALES, monto afecto) '
                    f'y el libro (BASE) da {_m(leido)}: diferencia {_m(dif)}. Su resumen: ' + '; '.join(lineas) + '.')
            else:
                lectura.notas.append(f'{franquicia}: coincide con lo declarado en "{hoja.nombre}" ({_m(declarado)}).')


PERFILES = [LibroVentasChile()]
