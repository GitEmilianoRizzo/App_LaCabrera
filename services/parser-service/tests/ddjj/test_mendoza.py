from datetime import datetime

from auditoria.registro import leer_archivo
from ddjj.conftest import xlsx


def _archivo(resumen_simphony=1100):
    s = [' Documento', 'Pto Venta', 'N° Factura', 'Fecha de Operacion', 'N° clientes', 'Subtotal', 'Descuentos',
         'Vta Neta Dcto', 'IVA', 'Total Venta']
    o = [' Documento', 'Fecha de Operacion', 'N° clientes', 'Subtotal', 'Descuentos', 'Vta Neta Dcto', 'IVA',
         'Total Venta']
    return xlsx({
        'Resumen': [[], [None, 'VENTA LA CABRERA MENDOZA - 092026'], [None, 'VENTA DEL MES', 'Base Imponible'],
                    [None, 'Vta Simphony', resumen_simphony], [None, 'Vta Opera /Desayuno', 50],
                    [None, 'TOTAL BASE FEE', resumen_simphony + 50], [None, 'FEE 4%', 46]],
        'Simphony': [['VENTA LA CABRERA MENDOZA - 092026'], ['VENTA SISTEMA SIMPHONY'], [], s,
                     ['FACTURA B', '00022', '1', datetime(2026, 9, 1), 2, 600, -100, 500, 105, 605],
                     ['FACTURA A', '00022', '2', datetime(2026, 9, 1), 3, 300, '', 300, 63, 363],
                     ['CREDITO B', '00022', '3', datetime(2026, 9, 1), 0, -50, '', -50, -10.5, -60.5],
                     ['Facturado en Opera', 'Facturado en Opera', 'x', datetime(2026, 9, 2), 1, 250, '', 250,
                      52.5, 302.5],
                     ['Total general', None, None, None, 6, 1100, -100, 1000, 210, 1210],
                     [None, None, None, None, 'FEE 4%', 40]],
        'Opera_Desayuno': [['VENTA LA CABRERA MENDOZA - 092026'], ['VENTA SISTEMA OPERA (DESAYUNOS)'], [], o,
                           ['Facturado en Opera', datetime(2026, 9, 1), 4, 20, 0, 20, 4.2, 24.2],
                           ['Facturado en Opera', datetime(2026, 9, 2), 5, 30, 0, 30, 6.3, 36.3],
                           [None, None, 9, 50, 0, 50, 10.5, 60.5]]})


def test_suma_simphony_y_opera_por_dia():
    r = leer_archivo('Mendoza.xlsx', _archivo(resumen_simphony=1000), 'MENDOZA', 2026, 9)
    assert r['estado'] == 'OK' and r['perfil'] == 'MENDOZA_SIMPHONY_OPERA', r
    assert r['total'] == 1050.0 and r['dias_leidos'] == 2
    assert r['dias'][0] == {'fecha': '2026-09-01', 'neto': 770.0, 'tickets': None, 'cubiertos': 9}
    assert r['hojas'] == ['Simphony', 'Opera_Desayuno'] and not r['advertencias']


def test_avisa_si_el_resumen_usa_subtotal():
    r = leer_archivo('Mendoza.xlsx', _archivo(), 'MENDOZA', 2026, 9)
    assert r['total'] == 1050.0
    assert len(r['advertencias']) == 1 and 'Subtotal antes de descuentos' in r['advertencias'][0]


def test_archivos_reales(fixtures_reales):
    for nombre, mes, dias, total in [
            ('sep/Mendoza - Ventas La Cabrera Mendoza - Septiembre 2026.xlsx', 9, 30, 283854544.89),
            ('ago/Mendoza - Ventas La Cabrera 08-2026.xlsx', 8, 31, 272289483.35)]:
        r = leer_archivo(nombre, (fixtures_reales / nombre).read_bytes(), 'MENDOZA', 2026, mes)
        assert r['estado'] == 'OK', r
        assert r['dias_leidos'] == dias and r['total'] == total
