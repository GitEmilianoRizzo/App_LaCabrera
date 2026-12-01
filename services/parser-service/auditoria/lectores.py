"""
Lectura segura de los archivos que mandan las franquicias: se leen como datos y nada más.
- xlsx con openpyxl en modo read_only y data_only (valores guardados; no se evalúan fórmulas ni links,
  no se ejecutan macros).
- xls con xlrd (solo valores).
- pdf con pdfplumber (solo texto y tablas).
Con tope de tamaño y de filas vacías seguidas (hay hojas con 1.048.576 filas "usadas" por formato).
"""
from __future__ import annotations

import io
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Iterator, List, Optional, Sequence

TAMANIO_MAXIMO = 25 * 1024 * 1024
FILAS_VACIAS_CORTE = 500


class ArchivoInvalido(Exception):
    pass


def controlar_tamanio(contenido: bytes) -> None:
    if len(contenido) > TAMANIO_MAXIMO:
        raise ArchivoInvalido(f'El archivo pesa {len(contenido) // (1024 * 1024)} MB; el máximo es 25 MB')


def extension(nombre: str) -> str:
    return nombre.lower().rsplit('.', 1)[-1] if '.' in nombre else ''


def es_xlsx(contenido: bytes) -> bool:
    return contenido[:2] == b'PK'


def es_xls(contenido: bytes) -> bool:
    return contenido[:8] == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'


def es_pdf(contenido: bytes) -> bool:
    return contenido[:5] == b'%PDF-'


class Hoja:
    """Hoja de cálculo como lista de filas (valores), igual para xlsx y xls."""

    def __init__(self, nombre: str, filas: List[List[object]]):
        self.nombre = nombre
        self.filas = filas

    def __iter__(self) -> Iterator[List[object]]:
        return iter(self.filas)


def leer_hojas(contenido: bytes, solo: Optional[Sequence[str]] = None, max_filas: int = 200_000) -> List[Hoja]:
    """Todas las hojas (o las nombradas en `solo`) de un xlsx o xls."""
    controlar_tamanio(contenido)
    if es_xlsx(contenido):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(contenido), read_only=True, data_only=True, keep_links=False)
        hojas = []
        try:
            for ws in wb.worksheets:
                if solo is not None and ws.title not in solo:
                    continue
                filas, vacias = [], 0
                for fila in ws.iter_rows(values_only=True):
                    if all(v is None or (isinstance(v, str) and not v.strip()) for v in fila):
                        vacias += 1
                        if vacias >= FILAS_VACIAS_CORTE:
                            break
                        filas.append([])
                        continue
                    vacias = 0
                    filas.append(list(fila))
                    if len(filas) >= max_filas:
                        break
                while filas and not filas[-1]:
                    filas.pop()
                hojas.append(Hoja(ws.title, filas))
        finally:
            wb.close()
        return hojas
    if es_xls(contenido):
        import xlrd
        wb = xlrd.open_workbook(file_contents=contenido, on_demand=True)
        hojas = []
        for sh in wb.sheets():
            if solo is not None and sh.name not in solo:
                continue
            filas = []
            for i in range(min(sh.nrows, max_filas)):
                fila = []
                for c in sh.row(i):
                    if c.ctype == xlrd.XL_CELL_DATE:
                        try:
                            fila.append(xlrd.xldate.xldate_as_datetime(c.value, wb.datemode))
                        except Exception:
                            fila.append(c.value)
                    elif c.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                        fila.append(None)
                    else:
                        fila.append(c.value)
                filas.append(fila)
            hojas.append(Hoja(sh.name, filas))
        return hojas
    raise ArchivoInvalido('No es una planilla xlsx ni xls')


def texto_pdf(contenido: bytes, max_paginas: int = 200) -> List[str]:
    """Texto de cada página de un PDF."""
    controlar_tamanio(contenido)
    if not es_pdf(contenido):
        raise ArchivoInvalido('No es un PDF')
    import pdfplumber
    with pdfplumber.open(io.BytesIO(contenido)) as pdf:
        return [(p.extract_text() or '') for p in pdf.pages[:max_paginas]]


# ---------------------------------------------------------------- números y fechas

def numero(valor, formato: str = 'auto') -> Optional[Decimal]:
    """
    Número de una celda o de un texto. formato:
      'es'   -> 1.234,56 (punto de miles, coma decimal)
      'en'   -> 1,234.56
      'auto' -> lo deduce (si hay coma y punto, el último es el decimal)
    Devuelve None si no es un número.
    """
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float, Decimal)):
        try:
            return Decimal(str(valor))
        except InvalidOperation:
            return None
    s = str(valor).strip().replace('\xa0', ' ')
    if not s:
        return None
    negativo = s.startswith('(') and s.endswith(')')
    s = re.sub(r'[^\d,.\-]', '', s)
    if not s or s in ('-', '.', ','):
        return None
    if formato == 'auto':
        if ',' in s and '.' in s:
            formato = 'es' if s.rfind(',') > s.rfind('.') else 'en'
        elif ',' in s:
            formato = 'es' if re.search(r',\d{1,2}$', s) else 'en'
        else:
            formato = 'en' if re.search(r'\.\d{1,2}$', s) or s.count('.') == 0 else 'es'
    if formato == 'es':
        s = s.replace('.', '').replace(',', '.')
    else:
        s = s.replace(',', '')
    try:
        n = Decimal(s)
    except InvalidOperation:
        return None
    return -abs(n) if negativo else n


def fecha(valor, dia_primero: bool = True) -> Optional[date]:
    """Fecha de una celda (datetime/date), de un serial de Excel o de un texto dd/mm/aa(aa), aaaa-mm-dd o aaaammdd."""
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, (int, float)) and 20000 < float(valor) < 80000:
        return date(1899, 12, 30) + timedelta(days=int(valor))
    s = str(valor).strip()
    m = re.match(r'^(\d{4})(\d{2})(\d{2})$', s)
    if m:
        return _fecha(int(m[1]), int(m[2]), int(m[3]))
    m = re.match(r'^(\d{4})-(\d{1,2})-(\d{1,2})', s)
    if m:
        return _fecha(int(m[1]), int(m[2]), int(m[3]))
    m = re.match(r'^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})', s)
    if m:
        a = int(m[3])
        a = a + 2000 if a < 100 else a
        d, mm = (int(m[1]), int(m[2])) if dia_primero else (int(m[2]), int(m[1]))
        return _fecha(a, mm, d)
    return None


def _fecha(a: int, m: int, d: int) -> Optional[date]:
    try:
        return date(a, m, d)
    except ValueError:
        return None


def texto(valor) -> str:
    return '' if valor is None else str(valor).strip()


def normalizar(s: str) -> str:
    """Minúsculas y sin acentos, para comparar encabezados y nombres de archivo."""
    import unicodedata
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'\s+', ' ', s).strip().lower()
