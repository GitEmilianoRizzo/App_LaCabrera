from auditoria.registro import leer_archivo
from ddjj.conftest import xlsx


def _declaracion(nombre='La Cabrera Marbella'):
    return xlsx({'REGISTRO DE VENTAS': [
        [], ['REGISTRO DE VENTAS'], ['NOMBRE DEL RESTAURANTE', nombre], ['FECHA INICIAL', '2026-10-01'], [],
        ['(a) Resumen de ventas por tipo de IVA'], ['Base imponible', '% IVA', 'Cuota IVA', 'Total'],
        [300, 0.1, 30, 330], [],
        ['Detalle diario'],
        ['Fecha', 'Fuente', 'Tickets', 'Ticket medio', 'Comensales', 'IVA', 'Total sin IVA', 'Total con IVA'],
        ['2026-10-01', 'Agora', 10, 11, 25, 0.1, 100, 110],
        ['2026-10-02', 'Agora', 12, 18.33, 30, 0.1, 200, 220],
        [None, None, None, None, None, None, 300, 330]]})


def _jornadas(texto=False):
    def imp(v):
        return v if not texto else ('\xa0\xa0-\xa0€' if v == 0 else f'\xa0{v:,.2f} €'.replace(',', 'X')
                                     .replace('.', ',').replace('X', '.'))
    return xlsx({'Hoja1': [
        ['Nº Jornada', 'Fecha Negocio', 'Base', 'Cuota', 'Total'],
        [97, '2026-09-01', imp(0), imp(0), imp(0)],
        [98, '2026-09-01', imp(1234.5), imp(123.45), imp(1357.95)],
        [99, '2026-09-02', imp(500), imp(50), imp(550)],
        [None, None, 1734.5, 173.45, 1907.95], [],
        ['Alícuota', 0.03],
        ['Tipo de cambio', None, 1.12]]})


def test_declaracion_total_sin_iva():
    r = leer_archivo('marbella_oct.xlsx', _declaracion(), 'MARBELLA_01', 2026, 10)
    assert r['estado'] == 'OK' and r['perfil'] == 'MARBELLA_DECLARACION', r
    assert r['total'] == 300.0 and r['dias_leidos'] == 2
    assert r['dias'][1] == {'fecha': '2026-10-02', 'neto': 200.0, 'tickets': 12, 'cubiertos': 30}
    assert r['impuestos_incluidos_origen'] is False and not r['advertencias']


def test_declaracion_de_otro_restaurante_no_se_lee():
    r = leer_archivo('x.xlsx', _declaracion('Otro Restaurante'), 'MARBELLA_01', 2026, 10)
    assert r['estado'] == 'ERROR' and 'Otro Restaurante' in r['mensaje']


def test_jornadas_suma_base_por_dia():
    for texto in (False, True):
        r = leer_archivo('Marbella - Ventas Septiembre 2026.xlsx', _jornadas(texto), 'MARBELLA_01', 2026, 9)
        assert r['estado'] == 'OK' and r['perfil'] == 'MARBELLA_JORNADAS', r
        assert r['total'] == 1734.5 and r['dias_leidos'] == 2
        assert r['dias'][0]['neto'] == 1234.5
        assert not r['advertencias']


def test_jornadas_otro_periodo():
    assert leer_archivo('m.xlsx', _jornadas(), 'MARBELLA_01', 2026, 10)['estado'] == 'OTRO_PERIODO'


def test_archivos_reales(fixtures_reales):
    for nombre, mes, dias, total in [('marbella_oct.xlsx', 10, 31, 118701.86),
                                     ('sep/Marbella - Ventas Septiembre 2026.xlsx', 9, 30, 114559.97),
                                     ('ago/Marbella - Ventas Agosto 2026.xlsx', 8, 31, 129021.6)]:
        r = leer_archivo(nombre, (fixtures_reales / nombre).read_bytes(), 'MARBELLA_01', 2026, mes)
        assert r['estado'] == 'OK', r
        assert r['dias_leidos'] == dias and r['total'] == total and not r['advertencias']
