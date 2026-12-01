from datetime import datetime

from auditoria.registro import leer_archivo
from ddjj.conftest import xlsx


def _hoja(mes, montos, neta=True):
    filas = [[], [], ['VENTAS LA CABRERA']]
    filas += [[datetime(2026, mes, i + 1), m] for i, m in enumerate(montos)]
    filas += [[], [None, sum(montos)], []]
    if neta:
        filas += [['FACTURACION NETA'], [None, sum(montos) / 1.21]]
    filas += [[0.03, 3.0, 'FEE'], ['IVA 21%', 0.63]]
    return filas


def _archivo(neta=True):
    return xlsx({'09-2026': _hoja(9, [1210, 2420], neta), '08-2026': _hoja(8, [121], neta),
                 '12-2024': [[], ['VENTAS LA CABRERA'], [datetime(2024, 12, 1)]]})


def test_elige_la_hoja_del_periodo_y_saca_iva():
    r = leer_archivo('Cariló.xlsx', _archivo(), 'CARILO', 2026, 9)
    assert r['estado'] == 'OK' and r['perfil'] == 'CARILO_DECLARACION', r
    assert r['hojas'] == ['09-2026'] and r['total'] == 3000.0 and r['dias_leidos'] == 2
    assert r['impuestos_incluidos_origen'] is True
    r = leer_archivo('Cariló.xlsx', _archivo(), 'CARILO', 2026, 8)
    assert r['hojas'] == ['08-2026'] and r['total'] == 100.0


def test_sin_facturacion_neta_no_adivina():
    r = leer_archivo('Cariló.xlsx', _archivo(neta=False), 'CARILO', 2026, 9)
    assert r['estado'] == 'OK' and r['total'] == 3630.0
    assert r['impuestos_incluidos_origen'] is None
    assert any('No se sabe' in a for a in r['advertencias'])


def test_mes_sin_hoja():
    assert leer_archivo('Cariló.xlsx', _archivo(), 'CARILO', 2026, 10)['estado'] == 'OTRO_PERIODO'


def test_archivos_reales(fixtures_reales):
    for nombre, mes, dias, total in [('sep/Cariló - Declaración de Ventas - Septiembre 2026.xlsx', 9, 30,
                                      110139416.49),
                                     ('ago/Cariló - Declaración de Ventas - Agosto 2026.xlsx', 8, 31, 92587867.36)]:
        r = leer_archivo(nombre, (fixtures_reales / nombre).read_bytes(), 'CARILO', 2026, mes)
        assert r['estado'] == 'OK', r
        assert r['dias_leidos'] == dias and r['total'] == total and r['impuestos_incluidos_origen'] is True
