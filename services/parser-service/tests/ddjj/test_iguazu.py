from decimal import Decimal

import pytest

from auditoria.base import ErrorLectura
from auditoria.perfiles.iguazu import parsear_libro_iva, parsear_reporte_turnos
from auditoria.registro import leer_archivo

# ------------------------------------------------------------------ Libro IVA (sintético)
ENC = """EMPRESA DE PRUEBA S.A.
LOCALIDAD: IGUAZU C.P.: 0000
Libro I.V.A. Ventas
Desde 01/08/2026 Hasta 31/08/2026 HOJA NRO: 1
CLIENTE CAT. I.V.A. TIPO COMP. NETO MONTO I.V.A. NO IMPORTE
GRAVADO II GRAVADO TOTAL
C.U.I.T. PV.-NUMERO DESDE-HASTA
"""
L1 = ENC + """01/08/2026
CONSUMIDOR FINAL CF 1111111 FB 0001-00000001 1000,00 0,00 210,00 0,00 1210,00
CONSUMIDOR FINAL CF 1111111 FB 0001-00000002 2000,00 0,00 420,00 242,00 2662,00"""
L2 = ENC + """01/08/2026
02/08/2026
EMPRESA SRL RI 30000000007 FA 0001-00000001 500,00 0,00 105,00 0,00 605,00
CONSUMIDOR FINAL CF 1111111 NCB 0001-00000001 -100,00 0,00 -21,00 0,00 -121,00
TOTALES: 3400,00 0,00714,00 242,00 4356,00"""


def test_libro_iva_neto_gravado_sin_no_gravado():
    l = parsear_libro_iva([L1, L2], 2026, 8)
    d = {k.day: v.neto for k, v in l.bloques[0].dias.items()}
    assert d == {1: Decimal('3000.00'), 2: Decimal('400.00')}
    assert l.impuestos_incluidos_origen is True and l.bloques[0].franquicia == 'IGUAZU'
    assert any('NO GRAVADO' in a for a in l.advertencias)
    assert any('Controlado' in n for n in l.notas)


def test_libro_iva_total_distinto():
    l = parsear_libro_iva([L1, L2.replace('TOTALES: 3400,00', 'TOTALES: 3500,00')], 2026, 8)
    assert any('no coincide' in a for a in l.advertencias)


# ------------------------------------------------------------------ Reporte por turno (sintético)
R1 = """Salon La Cabrera
Almuerzo
01/09/2026 10 30 25 5 $ 1.000,00 $ 900,00 $ 33,33 100.00 1.00
02/09/2026 5 10 10 0 $ 500,00 $ 500,00 $ 50,00 100.00 1.00
15 40 35 5 $ 1.500,00 $ 1.400,0$41,67 100,00 1,00
Cena 1er Turno
01/09/2026 20 60 50 10 $ 3.000,00 $ 3.000,00 $ 50,00 100.00 1.00"""
R2 = """20 60 50 10 $ 3.000,00 $ 3.000,00 $50,00 100,00 1,00
35 100 85 15 $ 4.500,00 $ 4.400,0$44,00 100,00 1,00"""


def test_reporte_turnos_suma_turnos():
    l = parsear_reporte_turnos([R1, R2], 2026, 9)
    d = {k.day: (v.neto, v.tickets, v.cubiertos) for k, v in l.bloques[0].dias.items()}
    assert d == {1: (Decimal('3900.00'), 30, 90), 2: (Decimal('500.00'), 5, 10)}
    assert any('Controlado' in n for n in l.notas)
    assert any('dos importes' in a for a in l.advertencias)
    # importes sintéticos que x 1,21 no dan redondos: no se sabe si traen IVA
    assert l.impuestos_incluidos_origen is None


def test_reporte_turnos_texto_desordenado_es_error():
    with pytest.raises(ErrorLectura):
        parsear_reporte_turnos([R1.replace('01/09/2026 10 30 25 5', '01/09/2026 10 30 20 5'), R2], 2026, 9)


def test_reporte_turnos_no_es():
    with pytest.raises(ErrorLectura):
        parsear_reporte_turnos(['Otro reporte\n01/09/2026'], 2026, 9)


def test_archivos_reales(fixtures_reales):
    r = leer_archivo('x.pdf', (fixtures_reales / 'sep/Iguazú - Reporte LC 092026.pdf').read_bytes(), 'IGUAZU', 2026, 9)
    assert r['estado'] == 'OK' and r['perfil'] == 'IGUAZU_REPORTE_TURNOS', r
    assert r['dias_leidos'] == 29 and r['total'] == 299896574.55 and r['impuestos_incluidos_origen'] is False
    assert any('Controlado' in n for n in r['notas'])
    r = leer_archivo('x.pdf', (fixtures_reales / 'ago/Iguazú - Subdiario de Ventas Agosto 2026.pdf').read_bytes(),
                     'IGUAZU', 2026, 8)
    assert r['estado'] == 'OK' and r['perfil'] == 'IGUAZU_LIBRO_IVA', r
    assert r['dias_leidos'] == 31 and r['total'] == 319904529.7
    assert any('Controlado' in n for n in r['notas'])
