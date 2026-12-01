"""Marbella (España, EUR). Dos formatos:

1. "Declaración de Ventas" (desde oct-2026): hoja "REGISTRO DE VENTAS" con el nombre del restaurante, resúmenes por
   IVA y por canal y un bloque "Detalle diario" (Fecha | Fuente | Tickets | Ticket medio | Comensales | IVA |
   Total sin IVA | Total con IVA). Se usa "Total sin IVA", tickets y comensales.
2. Exportación por jornada (ago y sep-2026): "Nº Jornada | Fecha Negocio | Base | Cuota | Total", con varias
   jornadas por día (algunas en cero). Se suma Base (sin IVA) por Fecha Negocio. Los importes pueden venir como
   número o como texto "5.249,79 €" (y "-" para cero).
"""
from __future__ import annotations

from decimal import Decimal

from ..base import Bloque, Dia, ErrorLectura, Lectura, Perfil
from ..lectores import es_xlsx, es_xls, fecha, leer_hojas, normalizar, numero, texto

FRANQUICIA = 'MARBELLA_01'
# Nombre del restaurante (celda "NOMBRE DEL RESTAURANTE") -> código de dim.Franquicia
RESTAURANTES = {'marbella': 'MARBELLA_01', 'malaga': 'MALAGA'}


def _importe(valor):
    """Número de una celda; en texto se lee con formato español y un '-' solo (formato contable) es cero."""
    if isinstance(valor, str):
        s = valor.replace('\xa0', ' ').replace('€', '').strip()
        if s in ('-', ''):
            return Decimal('0') if s == '-' else None
        return numero(s, 'es')
    return numero(valor)


def _control_total(dias, declarado, etiqueta, lectura):
    if declarado is None:
        return
    suma = sum((d.neto for d in dias.values()), Decimal('0'))
    if abs(suma - declarado) > Decimal('0.05'):
        lectura.advertencias.append(f'La suma de los días ({suma:.2f}) no coincide con el total de la planilla '
                                    f'({declarado:.2f}) en {etiqueta}.')


class MarbellaDeclaracion(Perfil):
    codigo = 'MARBELLA_DECLARACION'
    descripcion = 'Marbella – Declaración de Ventas (bloque "Detalle diario", Total sin IVA)'
    franquicias = ('MARBELLA_01', 'MALAGA')

    def reconoce(self, nombre, contenido):
        if not es_xlsx(contenido):
            return False
        try:
            hojas = leer_hojas(contenido, max_filas=60)
        except Exception:
            return False
        return any(self._encabezado(h) is not None for h in hojas)

    @staticmethod
    def _encabezado(hoja):
        """Índice de la fila de encabezados del detalle diario (debajo del título "Detalle diario")."""
        visto = False
        for i, fila in enumerate(hoja.filas):
            if fila and normalizar(fila[0]) == 'detalle diario':
                visto = True
                continue
            if visto and fila:
                enc = [normalizar(v) for v in fila]
                if 'fecha' in enc and 'total sin iva' in enc:
                    return i
                return None
        return None

    def leer(self, nombre, contenido, anio, mes):
        hoja = next((h for h in leer_hojas(contenido) if self._encabezado(h) is not None), None)
        if hoja is None:
            raise ErrorLectura('No se encontró el bloque "Detalle diario" con la columna "Total sin IVA"')
        i_enc = self._encabezado(hoja)
        enc = [normalizar(v) for v in hoja.filas[i_enc]]
        c_fecha, c_neto = enc.index('fecha'), enc.index('total sin iva')
        c_tic = enc.index('tickets') if 'tickets' in enc else None
        c_com = enc.index('comensales') if 'comensales' in enc else None

        franquicia = None
        restaurante = ''
        for fila in hoja.filas[:i_enc]:
            if fila and normalizar(fila[0]) == 'nombre del restaurante' and len(fila) > 1:
                restaurante = texto(fila[1])
                franquicia = next((c for k, c in RESTAURANTES.items() if k in normalizar(restaurante)), None)
        if franquicia is None:
            raise ErrorLectura(f'La declaración es del restaurante "{restaurante or "sin nombre"}", que no tiene '
                               f'perfil de lectura con este formato')

        dias, total_planilla = {}, None
        for fila in hoja.filas[i_enc + 1:]:
            if not fila:
                continue
            valor = fila[c_fecha] if c_fecha < len(fila) else None
            n = numero(fila[c_neto]) if c_neto < len(fila) else None
            f = fecha(valor)
            if f is None:
                if valor is None and n is not None:      # fila de totales al pie
                    total_planilla = n
                    break
                continue
            if n is None:
                continue
            tic = numero(fila[c_tic]) if c_tic is not None and c_tic < len(fila) else None
            com = numero(fila[c_com]) if c_com is not None and c_com < len(fila) else None
            dias[f] = Dia(f, n, tickets=int(tic) if tic is not None else None,
                          cubiertos=int(com) if com is not None else None)
        if not dias:
            raise ErrorLectura('El bloque "Detalle diario" no tiene días')

        lectura = Lectura(self.codigo, self.descripcion, [hoja.nombre], False, 'EUR',
                          [Bloque(franquicia, dias, detalle=f'{hoja.nombre}: Detalle diario, Total sin IVA')],
                          notas=['Se usa la columna "Total sin IVA" del detalle diario; "Total con IVA" se ignora.'])
        _control_total(dias, total_planilla, 'el pie del detalle diario', lectura)
        return lectura


class MarbellaJornadas(Perfil):
    codigo = 'MARBELLA_JORNADAS'
    descripcion = 'Marbella – exportación por jornada (Nº Jornada | Fecha Negocio | Base | Cuota | Total)'
    franquicias = (FRANQUICIA,)

    def reconoce(self, nombre, contenido):
        if not (es_xlsx(contenido) or es_xls(contenido)):
            return False
        try:
            hojas = leer_hojas(contenido, max_filas=3)
        except Exception:
            return False
        return any(self._columnas(h) for h in hojas)

    @staticmethod
    def _columnas(hoja):
        if not hoja.filas or not hoja.filas[0]:
            return None
        enc = [normalizar(v) for v in hoja.filas[0]]
        if not any('jornada' in e for e in enc) or 'fecha negocio' not in enc or 'base' not in enc:
            return None
        return enc.index('fecha negocio'), enc.index('base')

    def leer(self, nombre, contenido, anio, mes):
        hoja = next((h for h in leer_hojas(contenido) if self._columnas(h)), None)
        if hoja is None:
            raise ErrorLectura('No se encontraron las columnas "Fecha Negocio" y "Base"')
        c_fecha, c_base = self._columnas(hoja)

        dias, jornadas, total_planilla = {}, 0, None
        for fila in hoja.filas[1:]:
            if not fila:
                continue
            valor = fila[c_fecha] if c_fecha < len(fila) else None
            n = _importe(fila[c_base]) if c_base < len(fila) else None
            f = fecha(valor)
            if f is None:
                if valor is None and fila[0] is None and n is not None and total_planilla is None:
                    total_planilla = n                      # fila de totales debajo de las jornadas
                continue
            if n is None:
                raise ErrorLectura(f'La jornada del {f:%d/%m/%Y} tiene una Base ilegible: {fila[c_base]!r}')
            jornadas += 1
            if f in dias:
                dias[f].neto += n
            else:
                dias[f] = Dia(f, n)
        if not dias:
            raise ErrorLectura('La exportación no tiene jornadas')

        lectura = Lectura(self.codigo, self.descripcion, [hoja.nombre], False, 'EUR',
                          [Bloque(FRANQUICIA, dias, detalle=f'{hoja.nombre}: Base por Fecha Negocio')],
                          notas=[f'Se sumó la columna Base (sin IVA) de {jornadas} jornadas por Fecha Negocio; '
                                 f'Cuota (IVA) y Total se ignoran.',
                                 'El archivo no trae el nombre del local: este formato es el de Marbella.'])
        _control_total(dias, total_planilla, 'la fila de totales', lectura)
        return lectura


PERFILES = [MarbellaDeclaracion(), MarbellaJornadas()]
