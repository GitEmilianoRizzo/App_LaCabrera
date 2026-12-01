from datetime import datetime

from auditoria.registro import leer_archivo
from ddjj.conftest import xlsx


def _archivo(total=300.5):
    return xlsx({'Faturamento Out-26': [
        ['Faturamento Líquido Diário - Outubro/2026'], [],
        ['Dia da Semana', 'Data', 'Faturamento Líquido', None, 'Dia da Semana', 'Qtd. dias', 'Total', 'Média'],
        ['QUI', datetime(2026, 10, 1), 100.25, None, 'QUI', 1, 100.25, 100.25],
        ['SEX', datetime(2026, 10, 2), 200.25, None, 'SEX', 1, 200.25, 200.25],
        [None, 'Total', total], [None, 'Média diária', 150.25]]})


def test_lee_faturamento_liquido_con_impuestos():
    r = leer_archivo('faturamento_poa.xlsx', _archivo(), 'PORTO_ALEGRE', 2026, 10)
    assert r['estado'] == 'OK' and r['perfil'] == 'PORTO_ALEGRE_FATURAMENTO', r
    assert r['total'] == 300.5 and r['dias_leidos'] == 2 and r['moneda'] == 'BRL'
    assert r['impuestos_incluidos_origen'] is True
    assert len(r['advertencias']) == 1 and 'impuestos' in r['advertencias'][0]


def test_avisa_si_no_cuadra_el_total():
    r = leer_archivo('faturamento_poa.xlsx', _archivo(total=999), 'PORTO_ALEGRE', 2026, 10)
    assert any('no coincide' in a for a in r['advertencias'])


def test_archivo_real(fixtures_reales):
    r = leer_archivo('faturamento_poa_oct.xlsx', (fixtures_reales / 'faturamento_poa_oct.xlsx').read_bytes(),
                     'PORTO_ALEGRE', 2026, 10)
    assert r['estado'] == 'OK', r
    assert r['dias_leidos'] == 31 and r['total'] == 1454473.33   # total franquiciado de la conciliación
