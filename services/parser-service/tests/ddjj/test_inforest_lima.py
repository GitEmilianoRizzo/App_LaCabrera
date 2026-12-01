from datetime import datetime

from auditoria.registro import leer_archivo
from ddjj.conftest import xlsx

MESES = ['Enero ', 'Febrero ', 'Marzo ', 'Abril ', 'Mayo ', 'Junio ', 'Julio ', 'Agosto ', 'Setiembre ', 'Octubre ',
         'Noviembre ', 'Diciembre', 'Total']


def _archivo(local='La Cabrera El Polo', emitido=datetime(2026, 10, 2), venta_neta=2000.0):
    def fila(etiqueta, ago, sep):
        valores = [0] * 7 + [ago, sep, 0, 0, 0, ago + sep]
        return [etiqueta, None, None, None, None] + valores
    return xlsx({'Sheet1': [
        ['INFOREST'],
        [None, 'Venta Anual por Meses', None, 'Fecha : ', emitido],
        [],
        ['La Cabrera Miraflores SAC'],
        [None, 'Año 2026 con Precios de Venta'],
        [local],
        ['Descripción', None, None, None, None] + MESES,
        ['Local Principal'],
        fila('Carta alimento - Platos', 1000, 2000),
        fila('Vinos tintos - Malbec', 105, 100),
        [None, 'Sub Total:', None, None, None] + [0] * 7 + [1105, 2100, 0, 0, 0, 3205],
        [None, None, 'Promo Bancos', None, None] + [0] * 7 + [0, 110, 0, 0, 0, 0],
        [None, 'Total:', None, None, None] + [0] * 7 + [1105, 2210, 0, 0, 0, 3205],
        [None, None, None, 'Venta neta', None, venta_neta, 1900.4],
    ]})


def test_lee_total_mensual_sin_igv():
    r = leer_archivo('Lima - Venta Polo Septiembre 2026.xlsx', _archivo(), 'LIMA_POLO', 2026, 9)
    assert r['estado'] == 'OK' and r['perfil'] == 'INFOREST_VENTA_ANUAL_MESES'
    assert r['solo_mensual'] is True and r['dias_leidos'] == 0
    assert r['total'] == 2000.0                       # 2210 / 1,105
    assert r['impuestos_incluidos_origen'] is True and r['moneda'] == 'PEN'
    assert any('Solo se puede comparar el total del mes' in n for n in r['notas'])
    assert any('Promo bancos' in n for n in r['notas'])
    assert any('Coincide con la "Venta neta"' in n for n in r['notas'])


def test_local_por_contenido_y_controles():
    assert leer_archivo('x.xlsx', _archivo(), 'LIMA_MIRAFLORES', 2026, 9)['estado'] == 'OTRA_FRANQUICIA'
    m = leer_archivo('x.xlsx', _archivo(local='La Cabrera Miraflore'), 'LIMA_MIRAFLORES', 2026, 9)
    assert m['estado'] == 'OK'
    distinta = leer_archivo('x.xlsx', _archivo(venta_neta=2500.0), 'LIMA_POLO', 2026, 9)
    assert any('no coincide' in a for a in distinta['advertencias'])


def test_mes_incompleto_o_sin_ventas():
    r = leer_archivo('x.xlsx', _archivo(emitido=datetime(2026, 9, 4)), 'LIMA_POLO', 2026, 9)
    assert r['estado'] == 'ERROR' and 'incompleto' in r['mensaje']
    r = leer_archivo('x.xlsx', _archivo(emitido=datetime(2026, 11, 5)), 'LIMA_POLO', 2026, 10)
    assert r['estado'] == 'ERROR' and 'no trae ventas' in r['mensaje']


def test_archivos_reales(fixtures_reales):
    casos = [('sep/Lima - Venta Miraflores Septiembre 2026.xls', 9, 'LIMA_MIRAFLORES', 498452.5),
             ('sep/Lima - Venta Polo Septiembre 2026.xls', 9, 'LIMA_POLO', 207315.88),
             ('ago/Lima - Venta Miraflores Agosto 2026.xlsx', 8, 'LIMA_MIRAFLORES', 454583.22),
             ('ago/Lima - Venta Polo Agosto 2026.xlsx', 8, 'LIMA_POLO', 172011.45)]
    for nombre, mes, franquicia, total in casos:
        r = leer_archivo(nombre, (fixtures_reales / nombre).read_bytes(), franquicia, 2026, mes)
        assert r['estado'] == 'OK', r
        assert r['solo_mensual'] and r['total'] == total and not r['advertencias']
