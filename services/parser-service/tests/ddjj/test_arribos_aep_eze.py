from datetime import datetime

from auditoria.registro import leer_archivo
from ddjj.conftest import xlsx

ENC = ['cod_comcnt', 'desc_codcomcnt', 'nroasto', 'nro_libro', 'desc_asto', 'fecha', 'cod_cuenta', 'cod_cta',
       ' desc_cta', 'detalle', 'descrip', 'debe', 'haber']


def _asiento(nro, comp, dia, cuenta, debe, haber):
    return ['VTAS', 'Ventas y Créditos', nro, 0, comp, datetime(2026, 9, dia), cuenta, 41110100065,
            'VENTAS PUBLICO Y PERSONAL', 'Ventas netas sin impuesto', 'ACTIVO', debe, haber]


def _archivo(total_aep=1500):
    aep = [ENC,
           _asiento(1, 'FCPDV Z0078', 1, '. . . .', 0, 0),
           _asiento(1, 'FCPDV Z0078', 1, '4.1.1.1.01', 0, 1000),
           _asiento(2, 'FCPDV Z0078', 2, '4.1.1.1.01', 0, 600),
           _asiento(3, 'NCFI  B0078', 2, '4.1.1.1.01', 100, 0),
           [None] * 11 + [100, 1600]]
    eze = [ENC + [''],
           _asiento(4, 'FCPDV Z0059', 1, '4.1.1.1.02', 0, 2000),
           _asiento(5, 'FTL   B0011', 1, '4.1.1.1.02', 0, 500)]
    totales = [['VENTAS POR LOCAL "ARRIBOS"', None, None, '(importes sin IVA)'],
               [None, 'CUENTA', 'P.V.', 'SUBTOTAL', 'TOTAL', 'PUBLICO ', 'PERSONAL ', 'EXQUISITESES', 'NO PAGA CANON',
                'Ctrol', 'Cantidad de tickets', 'Ticket Promedio'],
               ['TOTAL VENTAS AEP septiembre 2026', None, None, total_aep, total_aep, total_aep, 0, 0, 0, 0, 12, 125],
               [None, 'CUENTA', 'P.V.', 'SUBTOTAL', 'TOTAL', 'PUBLICO ', 'PERSONAL ', 'EXQUISITESES', 'NO PAGA CANON',
                'Ctrol', 'Cantidad de tickets', 'Ticket Promedio'],
               ['TOTAL VENTAS EZE septiembre 2026', None, None, 2500, 2500, 2500, 0, 0, 0, 0, 7, 357]]
    return xlsx({'TOTALES': totales, 'Diario PV 78 AEP- 092026': aep, 'Diario PV 59 EZE - 092026': eze,
                 'Diferencias I': [['2019', 'x'], [1, 2]]})


def test_lee_aeroparque_y_ezeiza():
    contenido = _archivo()
    r = leer_archivo('AEP - EZE - 09 2026.xlsx', contenido, 'AEROPARQUE', 2026, 9)
    assert r['estado'] == 'OK' and r['perfil'] == 'ARRIBOS_DIARIO_VENTAS'
    assert r['total'] == 1500.0 and r['dias_leidos'] == 2
    assert [d['neto'] for d in r['dias']] == [1000.0, 500.0]      # la nota de crédito resta
    assert r['impuestos_incluidos_origen'] is False and r['moneda'] == 'ARS'
    assert r['otras_franquicias'] == ['EZEIZA']
    assert any('coincide con la hoja TOTALES' in n for n in r['notas'])
    assert any('12 tickets' in n for n in r['notas'])
    assert 'Diferencias I' not in r['hojas']
    e = leer_archivo('AEP - EZE - 09 2026.xlsx', contenido, 'EZEIZA', 2026, 9)
    assert e['estado'] == 'OK' and e['total'] == 2500.0 and e['dias_leidos'] == 1


def test_avisa_si_no_cuadra_con_totales():
    r = leer_archivo('AEP.xlsx', _archivo(total_aep=1600), 'AEROPARQUE', 2026, 9)
    assert r['estado'] == 'OK'
    assert any('no coincide con el subtotal' in a and '-100,00' in a for a in r['advertencias'])


def test_no_reconoce_otra_planilla():
    r = leer_archivo('x.xlsx', xlsx({'Diario PV 1 AEP': [['a', 'b']]}), 'AEROPARQUE', 2026, 9)
    assert r['estado'] == 'NO_RECONOCIDO'


def test_archivos_reales(fixtures_reales):
    casos = [('sep/AEP - La Cabrera AEP-EZE - Septiembre 2026.xlsx', 9, 'AEROPARQUE', 135920761.02, 30),
             ('sep/AEP - La Cabrera AEP-EZE - Septiembre 2026.xlsx', 9, 'EZEIZA', 251616022.59, 30),
             ('ago/AEP - EZE - 08 2026.xlsx', 8, 'AEROPARQUE', 123770141.35, 30),
             ('ago/AEP - EZE - 08 2026.xlsx', 8, 'EZEIZA', 235855382.06, 31)]
    for nombre, mes, franquicia, total, dias in casos:
        r = leer_archivo(nombre, (fixtures_reales / nombre).read_bytes(), franquicia, 2026, mes)
        assert r['estado'] == 'OK', r
        assert r['total'] == total and r['dias_leidos'] == dias
        assert not [a for a in r['advertencias'] if 'TOTALES' in a]
