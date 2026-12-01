"""
Fixtures de la auditoría DDJJ.

Los archivos reales de las franquicias NO van al repositorio (son datos confidenciales de la marca).
Las pruebas con archivos reales leen la carpeta de la variable AUDITORIA_FIXTURES (con subcarpetas ago/,
sep/ y los de octubre) y se saltean si no está. Las pruebas del repo usan archivos sintéticos chicos.
"""
import io
import os
from pathlib import Path

import openpyxl
import pytest


@pytest.fixture
def fixtures_reales():
    ruta = os.environ.get('AUDITORIA_FIXTURES')
    if not ruta or not Path(ruta).is_dir():
        pytest.skip('Sin AUDITORIA_FIXTURES: se saltean las pruebas con archivos reales')
    return Path(ruta)


def xlsx(hojas):
    """xlsx en memoria: {'Hoja': [[fila], ...]}"""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for nombre, filas in hojas.items():
        ws = wb.create_sheet(nombre)
        for f in filas:
            ws.append(f)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
