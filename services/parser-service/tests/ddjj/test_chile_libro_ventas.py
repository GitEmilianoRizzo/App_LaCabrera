from datetime import datetime

from auditoria.registro import leer_archivo
from ddjj.conftest import xlsx

ENC = ['LLAVE', 'Tipo DTE', 'Folio', 'Emisión', 'RUT Emisor', 'Emisor', 'Vencimiento', 'Sucursal', 'RUT Cliente',
       'Cliente', 'Email', 'TimeStamp', 'Descripción', 'Monto Exento', 'Monto Neto', 'IVA', 'Monto Total',
       'Monto No Facturable', 'Autorizado SII', 'Distribuido', 'Recibido', 'Cedido', 'Anulado', 'Aprobado',
       'Eliminado', 'AnuladoContable', 'TrackId', 'Número OC', 'Número Pedido', 'Contrato', 'HES',
       'Fecha Aprobación Comercial', 'Codigo Int Receptor', 'Nombre POS', 'Ref. FE', 'Ref. NC', 'Ref. ND', 'Ref. BOL']


def _doc(tipo, folio, dia, exento, neto, pos, anulado='No', autorizado='Authorized', ref_bol=None, ref_fe=None,
         propina=0):
    fila = [None] * len(ENC)
    valores = {'Tipo DTE': tipo, 'Folio': folio, 'Emisión': datetime(2026, 9, dia), 'Monto Exento': exento,
               'Monto Neto': neto, 'IVA': round(neto * 0.19), 'Monto Total': exento + round(neto * 1.19),
               'Monto No Facturable': propina, 'Autorizado SII': autorizado, 'Anulado': anulado, 'Eliminado': 'No',
               'AnuladoContable': 'No', 'Nombre POS': pos, 'Ref. BOL': ref_bol, 'Ref. FE': ref_fe}
    for k, v in valores.items():
        fila[ENC.index(k)] = v
    return fila


def _td(neto_pa=1000):
    return [[None, 'Tipo DTE', 39, None, None, None, None, 'Tipo DTE', 39],
            [None, 'Nombre POS', 'LCAP01_PA', None, None, None, None, 'Nombre POS', 'LCAP01_PE'],
            [],
            [None, 'Etiquetas de fila', 'Cuenta de Folio', 'Suma de Monto Neto', 'Suma de IVA', 'Suma de Monto Total',
             None, 'Etiquetas de fila', 'Cuenta de Folio', 'Suma de Monto Neto'],
            [None, '01-sept', 1, neto_pa, 190, 1190, None, '01-sept', 2, 800],
            [None, 'Total general', 1, neto_pa, 190, 1190, None, 'Total general', 2, 800]]


def _resumen(total):
    return [[None, 'INVERSIONES BONARDA'], [], [None, 'RESUMEN GENERAL'],
            [None, 'Tipo de Documento', None, 'Cod. SII', 'Cant.', 'Monto Exento', 'Monto Afecto', 'IVA'],
            [None, 'Boleta Electrónica', None, 39, 1, 0, total, 0],
            [None, None, None, None, None, 'TOTALES ', total, 0]]


def _archivo(neto_td_pa=1000):
    base = [ENC,
            _doc(39, 100, 1, 0, 1000, 'LCAP01_PA', propina=100),
            _doc(39, 200, 1, 0, 500, 'LCAP01_PE'),
            _doc(39, 201, 1, 0, 300, 'LCAP01_PE'),
            _doc(33, 50, 2, 50, 400, 'LCAP01_PA'),
            _doc(61, 7, 2, 0, -300, 'LCAP01_PA', ref_bol=201),        # anula una boleta de Egaña desde el POS de Al Paso
            _doc(61, 8, 3, 0, -100, 'LCAP01_PA', ref_bol=999),        # anula una boleta de otro mes
            _doc(33, 51, 2, 0, 900, 'LCAP01_PA', anulado='Sí'),
            _doc(33, 52, 2, 0, 1, 'LCAP01_PA', autorizado='UnAuthorized'),
            _doc(39, 300, 2, 0, 700, 'LCRODEO01')]
    return xlsx({'RESUMEN SEPTIEMBRE 2026': [['x']], 'Resumen Al paso': _resumen(1350),
                 'Resumen Al paso Egaña': _resumen(800), 'TD Al Paso & Egaña': _td(neto_td_pa), 'BASE': base})


def test_lee_por_local():
    contenido = _archivo()
    r = leer_archivo('Chile - Inversiones Bonarda - Libro de Ventas - Septiembre 2026.xlsx', contenido,
                     'AL_PASO_CHILE', 2026, 9)
    assert r['estado'] == 'OK' and r['perfil'] == 'CHILE_LIBRO_VENTAS_SII'
    # 1000 boleta + (50 exento + 400) factura - 100 NC sin documento en el libro; sin la anulada ni la no autorizada
    assert r['total'] == 1350.0
    assert r['dias'][0] == {'fecha': '2026-09-01', 'neto': 1000.0, 'tickets': 1, 'cubiertos': None}
    assert r['impuestos_incluidos_origen'] is False and r['moneda'] == 'CLP'
    assert sorted(r['otras_franquicias']) == ['EGANA']
    assert any('coinciden con la tabla' in n for n in r['notas'])
    assert any('LCRODEO01' in a for a in r['advertencias'])
    assert any('1 notas de crédito' in a for a in r['advertencias'])
    e = leer_archivo('Chile.xlsx', contenido, 'EGANA', 2026, 9)
    assert e['estado'] == 'OK' and e['total'] == 500.0          # 800 en boletas - la NC que anula la 201
    assert any(n.startswith('AL_PASO_CHILE: coincide con lo declarado') for n in r['notas'])


def test_controles_td_y_resumen():
    r = leer_archivo('Chile.xlsx', _archivo(neto_td_pa=900), 'AL_PASO_CHILE', 2026, 9)
    assert any('no cuadra con la tabla dinámica' in a for a in r['advertencias'])
    # Egaña declara 800 en su Resumen, pero la nota de crédito emitida en Al Paso anula una boleta suya
    e = leer_archivo('Chile.xlsx', _archivo(), 'EGANA', 2026, 9)
    assert any(a.startswith('EGANA: el franquiciado declara 800') and 'diferencia 300' in a
               for a in e['advertencias'])
    assert not any(a.startswith('AL_PASO_CHILE: el franquiciado declara') for a in e['advertencias'])


def test_no_reconoce_sin_base():
    r = leer_archivo('Chile.xlsx', xlsx({'Resumen Al paso': [['x']], 'BASE': [['a', 'b']]}), 'EGANA', 2026, 9)
    assert r['estado'] == 'NO_RECONOCIDO'


def test_archivos_reales(fixtures_reales):
    bonarda_sep = 'sep/Chile - Inversiones Bonarda - Libro de Ventas - Septiembre 2026.xlsx'
    caladoc_sep = 'sep/Chile - Inversiones Caladoc - Libro de Ventas - Septiembre 2026.xlsx'
    bonarda_ago = 'ago/Chile - Inversiones Bonarda - Agosto 2026.xlsx'
    caladoc_ago = 'ago/Chile - Inversiones Caladoc - Agosto 2026.xlsx'
    casos = [(bonarda_sep, 9, {'AL_PASO_CHILE': (208546398.0, 29), 'EGANA': (191666359.0, 28)}),
             (caladoc_sep, 9, {'ALONSO': (318992771.0, 30), 'ISIDORA': (401496470.0, 30)}),
             (bonarda_ago, 8, {'AL_PASO_CHILE': (290061632.0, 31), 'EGANA': (251196610.0, 31)}),
             (caladoc_ago, 8, {'ALONSO': (470669963.0, 31), 'ISIDORA': (507670212.0, 31)})]
    for nombre, mes, esperado in casos:
        contenido = (fixtures_reales / nombre).read_bytes()
        for franquicia, (total, dias) in esperado.items():
            r = leer_archivo(nombre, contenido, franquicia, 2026, mes)
            assert r['estado'] == 'OK', r
            assert r['total'] == total and r['dias_leidos'] == dias
            assert any('coinciden con la tabla' in n and franquicia in n for n in r['notas'])
