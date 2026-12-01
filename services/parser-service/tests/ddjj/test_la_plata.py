from auditoria.registro import leer_archivo
from ddjj.conftest import xlsx


def _archivo(mes='Septiembre', abrev='SEPT', pie_neto=True):
    pie = [None, None, None, None, 3630] + ([3000] if pie_neto else [])
    return xlsx({'Fac 05-2021': [
        [], [None, None, None, 'La Plata, 10 de Octubre de 2026'],
        [None, 'Señores:\nPor medio de la presente informamos a Uds., en caracter de Declaración Jurada '
               f'correspondiente al local en referencia, las ventas definitivas del mes de {mes} de  2026\n'],
        [], [None, 'DIA', None, None, 'TOTAL'],
        [None, 1, abrev, None, 1210], [None, 2, abrev, None, 2420], [], pie]})


def test_lee_carta_y_saca_iva():
    r = leer_archivo('La Plata.xlsx', _archivo(), 'LA_PLATA', 2026, 9)
    assert r['estado'] == 'OK' and r['perfil'] == 'LA_PLATA_CARTA', r
    assert r['total'] == 3000.0 and r['dias_leidos'] == 2 and r['dias'][0]['fecha'] == '2026-09-01'
    assert r['impuestos_incluidos_origen'] is True


def test_sin_neto_al_pie_no_adivina():
    r = leer_archivo('La Plata.xlsx', _archivo(pie_neto=False), 'LA_PLATA', 2026, 9)
    assert r['total'] == 3630.0 and r['impuestos_incluidos_origen'] is None
    assert any('No se sabe' in a for a in r['advertencias'])


def test_periodo_del_texto():
    assert leer_archivo('x.xlsx', _archivo('Agosto', 'AGOSTO'), 'LA_PLATA', 2026, 9)['estado'] == 'OTRO_PERIODO'


def test_archivos_reales(fixtures_reales):
    for nombre, mes, dias, total in [('sep/La Plata - Declaración de Ventas - Septiembre 2026.xlsx', 9, 30,
                                      50309208.26),
                                     ('ago/LA PLATA - Declaración de ventas - Agosto 2026.xlsx', 8, 31, 54649147.93)]:
        r = leer_archivo(nombre, (fixtures_reales / nombre).read_bytes(), 'LA_PLATA', 2026, mes)
        assert r['estado'] == 'OK', r
        assert r['dias_leidos'] == dias and r['total'] == total
