from auditoria.registro import leer_archivo
from ddjj.conftest import xlsx


def _archivo():
    return xlsx({'Revenue summary': [['Net sales'], [100]],
                 'Sales by day': [['yyyyMMdd', 'Net sales', 'Total orders', 'Total guests'],
                                  [20260901, 6309, 12, 70], [20260902, '3083.5', 16, 44]]})


def test_lee_sales_by_day():
    r = leer_archivo('Midtown - Ventas Septiembre 2026.xlsx', _archivo(), 'MIAMI_MIDTOWN', 2026, 9)
    assert r['estado'] == 'OK' and r['perfil'] == 'TOAST_SALES_SUMMARY'
    assert r['total'] == 9392.5 and r['dias_leidos'] == 2
    assert r['dias'][0] == {'fecha': '2026-09-01', 'neto': 6309.0, 'tickets': 12, 'cubiertos': 70}
    assert r['impuestos_incluidos_origen'] is False


def test_otra_franquicia_y_otro_mes():
    assert leer_archivo('Midtown.xlsx', _archivo(), 'MIAMI_SUNNY', 2026, 9)['estado'] == 'OTRA_FRANQUICIA'
    assert leer_archivo('Midtown.xlsx', _archivo(), 'MIAMI_MIDTOWN', 2026, 10)['estado'] == 'OTRO_PERIODO'


def test_no_reconocido():
    assert leer_archivo('x.xlsx', xlsx({'Hoja1': [['a', 'b']]}), 'MIAMI_MIDTOWN', 2026, 9)['estado'] == 'NO_RECONOCIDO'


def test_archivos_reales(fixtures_reales):
    for nombre, codigo, total in [('sep/Midtown - Ventas Septiembre 2026.xlsx', 'MIAMI_MIDTOWN', None),
                                  ('sep/Coconut Grove - Ventas Septiembre 2026.xlsx', 'MIAMI_COCONUT', 141503.2)]:
        r = leer_archivo(nombre, (fixtures_reales / nombre).read_bytes(), codigo, 2026, 9)
        assert r['estado'] == 'OK', r
        assert r['dias_leidos'] == 30
        if total:
            assert r['total'] == total
