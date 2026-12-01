from decimal import Decimal

import pytest

from auditoria.base import ErrorLectura
from auditoria.perfiles.city_bell_certificacion import parsear_texto
from auditoria.registro import leer_archivo

P1 = """EMPRESA DE PRUEBA S.A.
Por la presente certifico las ventas producidas por el mes de SEPTIEMBRE
del local La Cabrera City Bell a fin de determinar las correspondientes REGALÍAS.
FECHA FACTURACIÓN
01/09/2026 $ 1,210,000.00
02/09/2026 $ 2,420,000.00"""
P2 = """03/09/2026 $ 121.000,00
TOTAL $ 3,751,000.00
Base cálculo para REGALÍAS: $ 3.751.000
-21% = 651.000,00
BASE = $ 3.100.000,00
REGALÍAS 3% = $ 93.000,00"""


def test_pasa_a_neto_con_21():
    l = parsear_texto([P1, P2], 2026, 9)
    b = l.bloques[0]
    assert b.franquicia == 'CITY_BELL' and l.impuestos_incluidos_origen is True and l.moneda == 'ARS'
    assert len(b.dias) == 3 and b.total() == Decimal('3100000.00')
    assert not l.advertencias


def test_mes_del_texto_distinto_y_total_distinto():
    l = parsear_texto([P1.replace('mes de SEPTIEMBRE', 'mes de JULIO'), P2.replace('TOTAL $ 3,751,000.00',
                                                                                   'TOTAL $ 3,751,001.00')], 2026, 9)
    assert any('JULIO' in a for a in l.advertencias) and any('TOTAL' in a for a in l.advertencias)


def test_sin_deduccion_deja_bruto_y_advierte():
    l = parsear_texto([P1, P2.replace('-21% = 651.000,00', '')], 2026, 9)
    assert l.bloques[0].total() == Decimal('3751000.00') and any('21 %' in a for a in l.advertencias)


def test_sin_dias_error():
    with pytest.raises(ErrorLectura):
        parsear_texto(['certifico ... FECHA FACTURACIÓN\nTOTAL $ 0.00'], 2026, 9)


def test_archivos_reales(fixtures_reales):
    for nombre, mes, dias, total in [('sep/City Bell - Declaración de Ventas - Septiembre 2026.pdf', 9, 30, 113968863.62),
                                     ('ago/City Bell - Declaración Ventas - Agosto 2026.pdf', 8, 31, 157447599.17)]:
        r = leer_archivo(nombre, (fixtures_reales / nombre).read_bytes(), 'CITY_BELL', 2026, mes)
        assert r['estado'] == 'OK' and r['perfil'] == 'CITY_BELL_CERTIFICACION', r
        assert r['dias_leidos'] == dias and r['total'] == total
