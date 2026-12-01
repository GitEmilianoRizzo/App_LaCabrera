from decimal import Decimal

import pytest

from auditoria.base import ErrorLectura
from auditoria.perfiles.pilar_subdiario_iva import parsear_texto
from auditoria.registro import leer_archivo

ENC = """HOJA : {h}
SUBDIARIO IVA VENTAS SEPTIEMBRE 2026
EEP S.A.
DESDE 01/09/2026 HASTA 30/09/2026
COMPROB. CLIENTE IMPORTE IMPORTE IVA TOTAL
T. NUMERO RAZON SOCIAL CAT. CUIT GRAVADO GRAVADO % IMPORTE COMPROBANTE
"""
P1 = ENC.format(h=1) + """FECHA: 01/09/2026
FAC A0000100000001 empresa de prueba s.a RI 30000000007 0.00 1000.00 21.00 210.00 1210.00
FAC B0000100000001 Ocasional CF 0.00 500.00 21.00 105.00 605.00
TRANSPORTE 0.00 1500.00 315.00 1815.00"""
P2 = ENC.format(h=2) + """TRANSPORTE 0.00 1500.00 315.00 1815.00
FECHA: 02/09/2026
CRE B0000100000001 Ocasional CF 0.00 (100.00) 21.00 (21.00) (121.00)
FAC B0000100000002 Ocasional CF 10.00 2000.00 21.00 420.00 2430.00
10.00 3400.00 714.00 4124.00"""
P3 = ENC.format(h=3) + """TOTALES DE IVA POR TIPO DE COMPROBANTE
FACTURAS : 735.00
CREDITOS : (21.00)"""


def test_neto_por_fecha_con_notas_de_credito():
    l = parsear_texto([P1, P2, P3], 2026, 9)
    d = {k.day: v.neto for k, v in l.bloques[0].dias.items()}
    assert d == {1: Decimal('1500.00'), 2: Decimal('1910.00')}
    assert l.bloques[0].franquicia == 'PILAR' and l.impuestos_incluidos_origen is True
    assert any('Controlado' in n for n in l.notas)
    assert any('NO GRAVADO' in a for a in l.advertencias)  # hay 10.00 de no gravado


def test_total_distinto_advierte():
    l = parsear_texto([P1, P2.replace('10.00 3400.00 714.00 4124.00', '10.00 3500.00 714.00 4124.00'), P3], 2026, 9)
    assert any('no coincide' in a for a in l.advertencias)


def test_comprobante_ilegible_advierte():
    l = parsear_texto([P1.replace('FAC B0000100000001 Ocasional CF 0.00 500.00', 'FAC B0000100000001 Ocasional CF xx'),
                       P2, P3], 2026, 9)
    assert any('no se pudieron leer' in a for a in l.advertencias)


def test_no_es_subdiario():
    with pytest.raises(ErrorLectura):
        parsear_texto(['otra cosa'], 2026, 9)


def test_archivos_reales(fixtures_reales):
    for nombre, mes, dias, total in [('sep/PILAR - IVA VENTAS SEPTIEMBRE 2026.pdf', 9, 30, 108655933.38),
                                     ('ago/PILAR - IVA VENTAS AGOSTO 2026.pdf', 8, 31, 144338835.67)]:
        r = leer_archivo(nombre, (fixtures_reales / nombre).read_bytes(), 'PILAR', 2026, mes)
        assert r['estado'] == 'OK' and r['perfil'] == 'PILAR_SUBDIARIO_IVA', r
        assert r['dias_leidos'] == dias and r['total'] == total and not r['advertencias']
