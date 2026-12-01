"""Porto Alegre (Brasil, BRL): planilla "Faturamento Líquido Diário" (Dia da Semana | Data | Faturamento Líquido),
con un cuadro aparte por día de la semana y una fila "Total" al pie.

Base: el "Faturamento Líquido" del sistema del franquiciado es el Total de la venta menos la propina (serviço).
Según la conciliación hecha contra la conexión (oct-2026), trae los impuestos INCLUIDOS y la planilla no informa
la alícuota: se toma tal cual (bruto de impuestos) y se avisa."""
from __future__ import annotations

from decimal import Decimal

from ..base import Bloque, Dia, ErrorLectura, Lectura, Perfil
from ..lectores import es_xls, es_xlsx, fecha, leer_hojas, normalizar, numero

FRANQUICIA = 'PORTO_ALEGRE'


def _encabezado(hoja, hasta=10):
    for i, fila in enumerate(hoja.filas[:hasta]):
        enc = [normalizar(v) for v in fila]
        if 'data' in enc and 'faturamento liquido' in enc:
            return i, enc.index('data'), enc.index('faturamento liquido')
    return None


class PortoAlegreFaturamento(Perfil):
    codigo = 'PORTO_ALEGRE_FATURAMENTO'
    descripcion = 'Porto Alegre – Faturamento Líquido Diário (Data | Faturamento Líquido)'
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
            raise ErrorLectura('No se encontraron las columnas Data y Faturamento Líquido')
        i_enc, c_fecha, c_neto = _encabezado(hoja)

        dias, total_planilla = {}, None
        for fila in hoja.filas[i_enc + 1:]:
            if not fila or c_neto >= len(fila):
                continue
            valor, n = fila[c_fecha], numero(fila[c_neto])
            f = fecha(valor)
            if f is None:
                if normalizar(valor) == 'total' and n is not None:
                    total_planilla = n
                continue
            if n is None:
                raise ErrorLectura(f'El día {f:%d/%m/%Y} tiene un Faturamento Líquido ilegible: {fila[c_neto]!r}')
            if f in dias:
                raise ErrorLectura(f'El día {f:%d/%m/%Y} aparece dos veces')
            dias[f] = Dia(f, n)
        if not dias:
            raise ErrorLectura('La planilla no tiene días')

        lectura = Lectura(
            self.codigo, self.descripcion, [hoja.nombre], True, 'BRL',
            [Bloque(FRANQUICIA, dias, detalle=f'{hoja.nombre}: Faturamento Líquido por Data')],
            notas=['Se usa la columna "Faturamento Líquido" tal como viene (ya sin propina/serviço).'],
            advertencias=['El Faturamento Líquido del franquiciado es Total − propina: trae los impuestos '
                          'incluidos y la planilla no informa la alícuota, así que no se pudo llevar a neto sin '
                          'impuestos. Al compararlo con la conexión (Neto Local, sin impuestos y con propina) '
                          'hay que tener en cuenta las dos diferencias de base.'])
        if total_planilla is not None:
            suma = sum((d.neto for d in dias.values()), Decimal('0'))
            if abs(suma - total_planilla) > Decimal('0.05'):
                lectura.advertencias.append(f'La suma de los días ({suma:.2f}) no coincide con la fila Total '
                                            f'({total_planilla:.2f}).')
        return lectura


PERFILES = [PortoAlegreFaturamento()]
