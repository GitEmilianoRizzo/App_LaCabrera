from datetime import datetime

from auditoria.registro import leer_archivo
from ddjj.conftest import xlsx


def _archivo(titulo='SANT. AEROP. LA CABRERA', texto=False):
    d1 = '1  Septiembre 2026' if texto else datetime(2026, 9, 1)
    d2 = '2  Septiembre 2026' if texto else datetime(2026, 9, 2)
    return xlsx({'Hoja1': [
        [titulo], ['Día', 'Ventas Netas', 'Iva', 'Ventas Brutas'],
        [d1, 1000, 190, 1190], [d2, 2000.5, 380.1, 2380.6],
        ['Totales', 3000.5, 570.1, 3570.6], [], ['BOLETAS EMITIDAS', 42]]})


def test_lee_ventas_netas():
    for texto in (False, True):
        r = leer_archivo('Chile - Areas.xlsx', _archivo(texto=texto), 'AEROPUERTOS_CHILE', 2026, 9)
        assert r['estado'] == 'OK' and r['perfil'] == 'CHILE_AREAS_LIBRO', r
        assert r['total'] == 3000.5 and r['dias_leidos'] == 2 and r['moneda'] == 'CLP'
        assert r['impuestos_incluidos_origen'] is False and not r['advertencias']


def test_local_sale_del_titulo_no_del_nombre():
    r = leer_archivo('Libro Ventas La Cabrera al Paso.xlsx', _archivo(), 'AL_PASO_CHILE', 2026, 9)
    assert r['estado'] == 'OTRA_FRANQUICIA' and r['otras_franquicias'] == ['AEROPUERTOS_CHILE']
    r = leer_archivo('x.xlsx', _archivo(titulo='LIBRO DE VENTAS'), 'AEROPUERTOS_CHILE', 2026, 9)
    assert r['estado'] == 'ERROR'


def test_archivos_reales(fixtures_reales):
    for nombre, mes, dias, total in [
            ('sep/Chile - Areas de Chile - Libro de Ventas - Septiembre 2026.xlsx', 9, 30, 97393120.37),
            ('ago/Chile - Areas de Chile - Libro Ventas La Cabrera al Paso Agosto 2026.xlsx', 8, 31, 106517973.78)]:
        r = leer_archivo(nombre, (fixtures_reales / nombre).read_bytes(), 'AEROPUERTOS_CHILE', 2026, mes)
        assert r['estado'] == 'OK', r
        assert r['dias_leidos'] == dias and r['total'] == total and not r['advertencias']
