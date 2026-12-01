"""Mendoza (Argentina, ARS): planilla con hojas "Resumen", "Simphony" (una fila por comprobante: Documento | Pto Venta |
N° Factura | Fecha de Operacion | N° clientes | Subtotal | Descuentos | Vta Neta Dcto | IVA | Total Venta) y
"Opera_Desayuno" (una fila por día con las mismas columnas de importes).

Base: "Vta Neta Dcto" (sin IVA y neta de descuentos; las notas de crédito vienen en negativo), sumada por Fecha de
Operacion entre Simphony y Opera_Desayuno. Los comensales salen de "N° clientes". Se controla contra la fila
"Total general" de cada hoja y contra el Resumen (que suele tomar el Subtotal antes de descuentos)."""
from __future__ import annotations

from decimal import Decimal

from ..base import Bloque, Dia, ErrorLectura, Lectura, Perfil
from ..lectores import es_xls, es_xlsx, fecha, leer_hojas, normalizar, numero

FRANQUICIA = 'MENDOZA'
HOJAS = ('Simphony', 'Opera_Desayuno')


def _encabezado(hoja, hasta=10):
    for i, fila in enumerate(hoja.filas[:hasta]):
        enc = [normalizar(v) for v in fila]
        if 'fecha de operacion' in enc and 'vta neta dcto' in enc:
            return i, enc
    return None


def _hojas(contenido, max_filas=200_000):
    return {normalizar(h.nombre): h for h in leer_hojas(contenido, max_filas=max_filas)}


class MendozaSimphonyOpera(Perfil):
    codigo = 'MENDOZA_SIMPHONY_OPERA'
    descripcion = 'Mendoza – Simphony + Opera_Desayuno (Vta Neta Dcto por Fecha de Operacion)'
    franquicias = (FRANQUICIA,)

    def reconoce(self, nombre, contenido):
        if not (es_xlsx(contenido) or es_xls(contenido)):
            return False
        try:
            hojas = _hojas(contenido, max_filas=10)
        except Exception:
            return False
        h = hojas.get('simphony')
        return h is not None and _encabezado(h) is not None

    def leer(self, nombre, contenido, anio, mes):
        hojas = _hojas(contenido)
        dias, usadas, lectura_notas, advertencias, por_hoja = {}, [], [], [], {}
        for nombre_hoja in HOJAS:
            hoja = hojas.get(normalizar(nombre_hoja))
            if hoja is None:
                if nombre_hoja == 'Simphony':
                    raise ErrorLectura('Falta la hoja Simphony')
                advertencias.append(f'No vino la hoja {nombre_hoja}: se lee solo lo que hay.')
                continue
            enc_ = _encabezado(hoja)
            if enc_ is None:
                raise ErrorLectura(f'La hoja {hoja.nombre} no tiene las columnas Fecha de Operacion y Vta Neta Dcto')
            i_enc, enc = enc_
            c_fecha, c_neto = enc.index('fecha de operacion'), enc.index('vta neta dcto')
            c_sub = enc.index('subtotal') if 'subtotal' in enc else None
            c_cli = next((j for j, e in enumerate(enc) if 'clientes' in e), None)

            suma, subtotal, filas, total_general = Decimal('0'), Decimal('0'), 0, None
            for fila in hoja.filas[i_enc + 1:]:
                if not fila or c_neto >= len(fila):
                    continue
                f = fecha(fila[c_fecha])
                n = numero(fila[c_neto])
                if f is None:
                    if normalizar(fila[0]) == 'total general' or (fila[0] is None and n is not None
                                                                 and total_general is None and filas):
                        total_general = n
                    continue
                if n is None:
                    raise ErrorLectura(f'Hoja {hoja.nombre}: fila del {f:%d/%m/%Y} con Vta Neta Dcto ilegible: '
                                       f'{fila[c_neto]!r}')
                filas += 1
                suma += n
                if c_sub is not None:
                    subtotal += numero(fila[c_sub]) or Decimal('0')
                cli = numero(fila[c_cli]) if c_cli is not None else None
                d = dias.setdefault(f, Dia(f, Decimal('0'), cubiertos=0 if c_cli is not None else None))
                d.neto += n
                if cli is not None:
                    d.cubiertos = (d.cubiertos or 0) + int(cli)
            if not filas:
                advertencias.append(f'La hoja {hoja.nombre} no tiene filas con fecha.')
                continue
            usadas.append(hoja.nombre)
            por_hoja[nombre_hoja] = (suma, subtotal)
            lectura_notas.append(f'{hoja.nombre}: {filas} filas, Vta Neta Dcto {suma:.2f}.')
            if total_general is not None and abs(suma - total_general) > 1:
                advertencias.append(f'Hoja {hoja.nombre}: la suma de las filas ({suma:.2f}) no coincide con el '
                                    f'Total general ({total_general:.2f}).')
        if not dias:
            raise ErrorLectura('Simphony y Opera_Desayuno no tienen ventas')

        total = sum((d.neto for d in dias.values()), Decimal('0'))
        advertencias.extend(self._control_resumen(hojas.get('resumen'), por_hoja, total))
        return Lectura(self.codigo, self.descripcion, usadas, False, 'ARS',
                       [Bloque(FRANQUICIA, dias, detalle='Simphony + Opera_Desayuno: Vta Neta Dcto por Fecha de '
                                                         'Operacion')],
                       notas=['Se usa "Vta Neta Dcto" (sin IVA y neta de descuentos; notas de crédito en negativo), '
                              'sumada por día entre Simphony y Opera_Desayuno.'] + lectura_notas,
                       advertencias=advertencias)

    @staticmethod
    def _control_resumen(hoja, por_hoja, total):
        if hoja is None:
            return ['No vino la hoja Resumen: no se pudo controlar contra el total declarado.']
        valores = {}
        for fila in hoja.filas:
            etiquetas = [normalizar(v) for v in fila if isinstance(v, str)]
            numeros = [numero(v) for v in fila if not isinstance(v, str) and numero(v) is not None]
            if etiquetas and numeros:
                valores[etiquetas[0]] = numeros[0]
        base = next((v for k, v in valores.items() if 'total base' in k), None)
        if base is None:
            return ['La hoja Resumen no trae "TOTAL BASE FEE": no se pudo controlar contra el total declarado.']
        if abs(base - total) <= 1:
            return []
        msg = (f'El Resumen declara una base de {base:.2f} y la suma de Vta Neta Dcto da {total:.2f} '
               f'(diferencia {base - total:.2f}).')
        simph = next((v for k, v in valores.items() if 'simphony' in k), None)
        if simph is not None and 'Simphony' in por_hoja:
            neta, subtotal = por_hoja['Simphony']
            if abs(simph - subtotal) <= 1 and abs(simph - neta) > 1:
                msg += (f' El Resumen toma de Simphony el Subtotal antes de descuentos ({subtotal:.2f}) en lugar '
                        f'de Vta Neta Dcto ({neta:.2f}).')
        return [msg]


PERFILES = [MendozaSimphonyOpera()]
