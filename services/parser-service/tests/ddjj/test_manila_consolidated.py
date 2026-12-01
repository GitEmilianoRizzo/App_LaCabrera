from decimal import Decimal

import pytest

from auditoria.base import ErrorLectura
from auditoria.perfiles.manila_consolidated import columnas, numeros_partidos, parsear_texto
from auditoria.registro import leer_archivo

# Números sintéticos: NET OF SC 1,000.00 - 10 - 20 - 30 - (refunds 5) - VAT 96.00 = GROSS 839.00 = 800 + 39
P1 = """Parilla La Cabrera Manila Inc.
Consolidated Sales Summary Report
As of AUGUST 2026
MONTH ...
AUGUST 2,200.00 2 00.00 2,000.00 20.00 40.00 60.00 5.00 192.00 1,683.00 1,600.00 83.00
SEPTEMBER - -"""
P2 = """Parilla La Cabrera Manila Inc.
Consolidated Sales
As of AUGUST 2026
SHANGRILA
AUGUST 1,100.00 1 00.00 1,000.00 10.00 20.00 30.00 5.00 96.00 839.00 800.00 39.00 2 5.17
SEPTEMBER - - -"""
P3 = """Parilla La Cabrera Manila Inc.
Consolidated Sales
As of AUGUST 2026
AYALA
AUGUST 1 ,100.00 100.00 1 ,000.00 10.00 20.00 30.00 96.00 844.00 800.00 44.00 25.32
SEPTEMBER - - -"""


def test_numeros_partidos():
    assert numeros_partidos('2 99,842.94 - 1 ,000.00') == [Decimal('299842.94'), Decimal('1000.00')]
    assert numeros_partidos('12.3') is None


def test_gross_sales_por_local():
    l = parsear_texto([P1, P2, P3], 2026, 8)
    tot = {b.franquicia: b.total_mensual for b in l.bloques}
    assert tot == {'MANILA_SHANGRILA': Decimal('839.00'), 'MANILA_AYALA': Decimal('844.00')}
    assert l.impuestos_incluidos_origen is False and l.moneda == 'PHP'
    assert any('consolidado' in n for n in l.notas)


def test_cuentas_que_no_cierran_es_error():
    with pytest.raises(ErrorLectura):
        parsear_texto([P1, P2.replace('839.00 800.00', '838.00 800.00'), P3], 2026, 8)


def test_mes_vacio_y_otro_anio():
    with pytest.raises(ErrorLectura, match='septiembre'):
        parsear_texto([P1, P2, P3], 2026, 9)
    with pytest.raises(ErrorLectura, match='2026'):
        parsear_texto([P1, P2, P3], 2025, 8)


def test_columnas_sin_datos():
    assert columnas([Decimal('1')] * 5) is None


def test_archivo_real(fixtures_reales):
    nombre = 'ago/Manila - Parilla Consolidated Sales AUGUST 2026.pdf'
    contenido = (fixtures_reales / nombre).read_bytes()
    for codigo, total in [('MANILA_SHANGRILA', 3785272.5), ('MANILA_AYALA', 3991257.13)]:
        r = leer_archivo(nombre, contenido, codigo, 2026, 8)
        assert r['estado'] == 'OK' and r['perfil'] == 'MANILA_CONSOLIDATED_SALES', r
        assert r['solo_mensual'] and r['total'] == total
