from datetime import datetime

from auditoria.registro import leer_archivo
from ddjj.conftest import xlsx

ENC = ['ID', 'Transaction  # ', None, 'Table ', None, None, 'Time Start ', None, None, 'Time End ', None,
       'Who Started ', 'Who Close', None, None, 'Net ', None, None, 'Final ']


def _tx(ident, tipo, num, inicio, fin, net, final):
    return [ident, tipo, num, '12', None, None, inicio, None, None, fin, None, 'Mozo', 'Caja', None, None, net,
            None, None, final]


def _archivo(grand=2300):
    return xlsx({'Sheet1': [
        ['La Cabrera'], [], ['Transactions Summary'], [],
        ['Transactions', None, None, None, None, None, None, None, None, '    From    : martes, 1 de septiembre'],
        ENC,
        _tx(1, 'PIXE', 10, datetime(2026, 9, 1, 13, 0), datetime(2026, 9, 1, 14, 0), 1000, 1190),
        _tx(2, 'PIXE', 11, datetime(2026, 9, 1, 23, 30), datetime(2026, 9, 2, 1, 10), 500, 595),   # cierra pasada la medianoche
        ['PRINTED: 1/10/2026  8:07:39a.\xa0m.', None, None, None, None, None, None, None, None, None, None, None,
         None, None, 'Page  1 of  2'],
        ENC,
        _tx(3, 'PIXE', 12, datetime(2026, 9, 2, 12, 0), datetime(2026, 9, 2, 13, 0), 0, 0),          # anulada
        _tx(3, 'NCPX', 101, datetime(2026, 9, 2, 12, 0), datetime(2026, 9, 2, 13, 0), 0, 0),
        _tx(4, 'PIXE', 13, datetime(2026, 9, 2, 20, 0), datetime(2026, 9, 2, 21, 0), 800, 952),
        ['Grand Totals[ 5]'] + [None] * 14 + [grand, None, None, 2737],
        [None] * 9 + ['End of Report'],
    ]})


def test_lee_por_dia_de_negocio():
    r = leer_archivo('Cartagena - Resumen de ventas con FE Cartagena - Septiembre 2026.xlsx', _archivo(),
                     'CARTAGENA', 2026, 9)
    assert r['estado'] == 'OK' and r['perfil'] == 'FOODIFY_TRANSACTIONS_SUMMARY'
    assert r['total'] == 2300.0 and r['dias_leidos'] == 2
    assert r['dias'][0] == {'fecha': '2026-09-01', 'neto': 1500.0, 'tickets': 2, 'cubiertos': None}
    assert r['dias'][1]['tickets'] == 1                 # la anulada y su nota crédito no cuentan
    assert r['impuestos_incluidos_origen'] is False and r['moneda'] == 'COP'
    assert any('Grand Totals' in n for n in r['notas'])


def test_local_por_nombre_y_control_grand_totals():
    contenido = _archivo()
    assert leer_archivo('Bogotá - Zona G - 2026-09.xlsx', contenido, 'BOGOTA_COLCABRERA', 2026, 9)['estado'] == 'OK'
    assert leer_archivo('Bogotá - La 85 - 2026-09.xlsx', contenido, 'BOGOTA_FOODIFY', 2026, 9)['estado'] == 'OK'
    assert leer_archivo('Bogotá - La 85 - 2026-09.xlsx', contenido, 'CARTAGENA', 2026, 9)['estado'] == 'OTRA_FRANQUICIA'
    r = leer_archivo('Cartagena.xlsx', _archivo(grand=9999), 'CARTAGENA', 2026, 9)
    assert any('Grand Totals' in a for a in r['advertencias'])


def test_archivos_reales(fixtures_reales):
    # Los nombres traen acentos con distinta normalización: se buscan con glob
    casos = [('sep/Bog*La 85*', 9, 'BOGOTA_FOODIFY', 448502039.0, 30),
             ('sep/Bog*Zona G*', 9, 'BOGOTA_COLCABRERA', 566449406.0, 30),
             ('sep/Cartagena*', 9, 'CARTAGENA', 358021769.55, 30),
             ('ago/Bog*La 85*', 8, 'BOGOTA_FOODIFY', 382796876.59, 31),
             ('ago/Bog*Zona G*', 8, 'BOGOTA_COLCABRERA', 588943263.0, 31),
             ('ago/Cartagena*', 8, 'CARTAGENA', 439343063.0, 31)]
    for patron, mes, franquicia, total, dias in casos:
        ruta = next(fixtures_reales.glob(patron))
        r = leer_archivo(ruta.name, ruta.read_bytes(), franquicia, 2026, mes)
        assert r['estado'] == 'OK', r
        assert r['total'] == total and r['dias_leidos'] == dias
        assert r['impuestos_incluidos_origen'] is False
