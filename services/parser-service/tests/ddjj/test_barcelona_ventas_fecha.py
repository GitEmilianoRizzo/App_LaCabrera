from decimal import Decimal

import pytest

from auditoria.base import ErrorLectura
from auditoria.perfiles.barcelona_ventas_fecha import parsear_texto
from auditoria.registro import leer_archivo

P1 = """Ventas por fecha
Fechas: 1/9/26 - 30/9/26
Tienda: La Cabrera - Casa de Carnes (Calle Falsa 123 - Barcelona)
Impuestos incluidos: Sí
Fecha Documentos Importe Promedio Comensales Media x
comensal
1/9/26 10 1.100,00 110,00 20 55,00
2/9/26 5 220,00 44,00 8 27,50
1"""
P2 = """Fecha Documentos Importe Promedio Comensales Media x
comensal
3/9/26 1.002 11.000,00 10,98 2.000 5,50
Registros: 1.017 12.320,00 12,11 2.028 6,07
3
2"""


def test_pasa_a_neto_con_iva_10():
    l = parsear_texto([P1, P2], 2026, 9)
    d = l.bloques[0].dias
    assert l.impuestos_incluidos_origen is True and l.moneda == 'EUR' and l.bloques[0].franquicia == 'BARCELONA'
    assert len(d) == 3 and l.bloques[0].total() == Decimal('11200.00')
    dia3 = [x for x in d.values() if x.fecha.day == 3][0]
    assert (dia3.neto, dia3.tickets, dia3.cubiertos) == (Decimal('10000.00'), 1002, 2000)
    assert not l.advertencias and l.hojas == ['páginas 1-2']


def test_total_impreso_distinto_advierte():
    l = parsear_texto([P1, P2.replace('Registros: 1.017 12.320,00', 'Registros: 1.017 12.330,00')], 2026, 9)
    assert any('Registros' in a for a in l.advertencias)


def test_sin_impuestos_incluidos():
    l = parsear_texto([P1.replace('Impuestos incluidos: Sí', 'Impuestos incluidos: No'), P2], 2026, 9)
    assert l.impuestos_incluidos_origen is False and l.bloques[0].total() == Decimal('12320.00')


def test_sin_filas_error():
    with pytest.raises(ErrorLectura):
        parsear_texto(['Ventas por fecha\nImpuestos incluidos: Sí\nnada'], 2026, 9)


def test_archivos_reales(fixtures_reales):
    for nombre, mes, dias, total in [('sep/Barcelona - Ventas Septiembre 2026.pdf', 9, 30, 261859.38),
                                     ('ago/Barcelona - Ventas Agosto 2026.pdf', 8, 31, 233564.05)]:
        r = leer_archivo(nombre, (fixtures_reales / nombre).read_bytes(), 'BARCELONA', 2026, mes)
        assert r['estado'] == 'OK' and r['perfil'] == 'BARCELONA_VENTAS_FECHA', r
        assert r['dias_leidos'] == dias and r['total'] == total and not r['advertencias']
