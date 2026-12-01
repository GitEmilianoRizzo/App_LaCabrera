"""Miami (Sunny Isles, Coconut Grove, Midtown): exportación del Sales Summary de Toast en xlsx.
Se usa la hoja "Sales by day" (yyyyMMdd | Net sales | Total orders | Total guests). Net sales ya viene sin
tax, gratuity ni propina y neto de devoluciones."""
from __future__ import annotations

from ..base import Bloque, Dia, ErrorLectura, Lectura, Perfil
from ..lectores import es_xlsx, fecha, leer_hojas, normalizar, numero

# El archivo no dice el local: se reconoce por el nombre (como lo mandan) o queda para la franquicia elegida
NOMBRES = {
    'MIAMI_SUNNY': ('sunny',),
    'MIAMI_COCONUT': ('coconut',),
    'MIAMI_MIDTOWN': ('midtown',),
}


class ToastSalesSummary(Perfil):
    codigo = 'TOAST_SALES_SUMMARY'
    descripcion = 'Toast – Sales Summary (hoja "Sales by day")'
    franquicias = tuple(NOMBRES)

    def reconoce(self, nombre, contenido):
        if not es_xlsx(contenido):
            return False
        try:
            hojas = leer_hojas(contenido, solo=['Sales by day'], max_filas=2)
        except Exception:
            return False
        return bool(hojas) and bool(hojas[0].filas) and normalizar(hojas[0].filas[0][0]) == 'yyyymmdd'

    def leer(self, nombre, contenido, anio, mes):
        hoja = leer_hojas(contenido, solo=['Sales by day'])[0]
        enc = [normalizar(v) for v in hoja.filas[0]]
        try:
            c_fecha, c_neto = enc.index('yyyymmdd'), enc.index('net sales')
        except ValueError:
            raise ErrorLectura('La hoja "Sales by day" no tiene las columnas yyyyMMdd y Net sales')
        c_ord = enc.index('total orders') if 'total orders' in enc else None
        c_gue = enc.index('total guests') if 'total guests' in enc else None

        dias = {}
        for fila in hoja.filas[1:]:
            if not fila:
                continue
            f = fecha(str(fila[c_fecha]).split('.')[0] if fila[c_fecha] is not None else None)
            n = numero(fila[c_neto])
            if f is None or n is None:
                continue
            dias[f] = Dia(f, n,
                          tickets=int(numero(fila[c_ord]) or 0) if c_ord is not None else None,
                          cubiertos=int(numero(fila[c_gue]) or 0) if c_gue is not None else None)
        if not dias:
            raise ErrorLectura('La hoja "Sales by day" no tiene días')

        franquicia = self._franquicia(nombre)
        lectura = Lectura(self.codigo, self.descripcion, ['Sales by day'], False, 'USD', [], 
                          notas=['Net sales de Toast: sin impuestos, gratuity ni propinas y neto de devoluciones.'])
        if franquicia:
            lectura.bloques = [Bloque(franquicia, dias, detalle='Sales by day: Net sales, Total orders')]
        else:
            # Sin el local en el nombre: vale para cualquiera de los tres; el usuario eligió la franquicia
            lectura.bloques = [Bloque(f, dias, detalle='Sales by day: Net sales, Total orders') for f in NOMBRES]
            lectura.advertencias.append('El nombre del archivo no dice el local de Miami: se toma el elegido.')
        return lectura

    @staticmethod
    def _franquicia(nombre):
        n = normalizar(nombre)
        for codigo, claves in NOMBRES.items():
            if any(c in n for c in claves):
                return codigo
        return None


PERFILES = [ToastSalesSummary()]
