from auditoria.registro import leer_archivo
from ddjj.conftest import xlsx


def _archivo():
    return xlsx({'ventas sept 26': [
        ['Totales'],
        ['Empresas', 'Centro', 'Fecha', 'Caja', 'Serie', 'Serie inicio', 'Serie fin', 'Importe Neto', 'Impuestos',
         'Total'],
        ['Datos Empresa', 'LA CABRERA', '01/09/2026 ma.', 'CAJA01', 'FS 01', '1', '30', 1000, 100, 1100],
        ['Datos Empresa', 'LA CABRERA', '01/09/2026 ma.', 'CAJA01', 'FT 01', '1', '1', 50, 5, 55],
        ['Datos Empresa', 'LA CABRERA', '02/09/2026 mi.', 'CAJA01', 'FR 01', '1', '1', -20, -2, -22],
        ['Datos Empresa', 'LA CABRERA', '02/09/2026 mi.', 'CAJA01', 'FS 01', '31', '60', 800, 80, 880],
        [None, None, None, None, None, None, None, 1830, 183, 2013], [],
        [None, None, None, None, 'Alícuota', None, 0.05],
        [None, None, None, None, 'Regalías Brutas', None, None, 91.5, 102]]})


def test_suma_importe_neto_por_dia():
    r = leer_archivo('Málaga - Ventas Septiembre 2026.xlsx', _archivo(), 'MALAGA', 2026, 9)
    assert r['estado'] == 'OK' and r['perfil'] == 'MALAGA_SERIES', r
    assert r['total'] == 1830.0 and r['dias_leidos'] == 2
    assert [d['neto'] for d in r['dias']] == [1050.0, 780.0]
    assert r['impuestos_incluidos_origen'] is False and not r['advertencias']


def test_otra_franquicia():
    assert leer_archivo('x.xlsx', _archivo(), 'MARBELLA_01', 2026, 9)['estado'] == 'OTRA_FRANQUICIA'


def test_archivos_reales(fixtures_reales):
    for nombre, mes, dias, total in [('sep/Málaga - Ventas Septiembre 2026.xlsx', 9, 30, 157999.3),
                                     ('ago/Málaga - Ventas Agosto 2026.xls', 8, 31, 152134.0)]:
        r = leer_archivo(nombre, (fixtures_reales / nombre).read_bytes(), 'MALAGA', 2026, mes)
        assert r['estado'] == 'OK', r
        assert r['dias_leidos'] == dias and r['total'] == total and not r['advertencias']
