"""
Elige el perfil de lectura según la franquicia y el archivo, lee y controla período y franquicia.

Sumar una franquicia o un formato nuevo = agregar un módulo en auditoria/perfiles con PERFILES = [...].
"""
from __future__ import annotations

import importlib
import pkgutil
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Tuple

from . import perfiles as _paquete
from .base import ErrorLectura, Lectura, Perfil
from .lectores import ArchivoInvalido, controlar_tamanio


def todos_los_perfiles() -> List[Perfil]:
    lista: List[Perfil] = []
    for mod in sorted(pkgutil.iter_modules(_paquete.__path__), key=lambda m: m.name):
        modulo = importlib.import_module(f'{_paquete.__name__}.{mod.name}')
        lista.extend(getattr(modulo, 'PERFILES', []))
    return lista


def _redondear(n: Decimal) -> float:
    return float(Decimal(n).quantize(Decimal('0.01')))


def leer_archivo(nombre: str, contenido: bytes, franquicia: str, anio: int, mes: int) -> Dict[str, Any]:
    """Lee un archivo de la DDJJ de `franquicia` para el período anio/mes. Nunca inventa números."""
    base: Dict[str, Any] = {'archivo': nombre, 'estado': 'ERROR', 'perfil': None, 'formato': None, 'hojas': [],
                            'impuestos_incluidos_origen': None, 'moneda': None, 'notas': [], 'advertencias': [],
                            'desde': None, 'hasta': None, 'dias_leidos': 0, 'total': None,
                            'solo_mensual': False, 'dias': [], 'otras_franquicias': []}
    try:
        controlar_tamanio(contenido)
    except ArchivoInvalido as e:
        base['mensaje'] = str(e)
        return base

    candidatos = [p for p in todos_los_perfiles() if p.reconoce(nombre, contenido)]
    # Primero los perfiles de la franquicia elegida; si ninguno, el archivo puede ser de otra franquicia
    propios = [p for p in candidatos if franquicia in p.franquicias]
    if not candidatos:
        base['estado'] = 'NO_RECONOCIDO'
        base['mensaje'] = 'No se reconoce el formato del archivo: no se compara.'
        return base

    perfil = (propios or candidatos)[0]
    try:
        lectura: Lectura = perfil.leer(nombre, contenido, anio, mes)
    except (ErrorLectura, ArchivoInvalido) as e:
        base.update(perfil=perfil.codigo, formato=perfil.descripcion, mensaje=f'No se pudo leer: {e}')
        return base
    except Exception as e:  # formato reconocido pero con algo inesperado: se informa, no se cae el resto
        base.update(perfil=perfil.codigo, formato=perfil.descripcion,
                    mensaje=f'No se pudo leer ({type(e).__name__}): {e}')
        return base

    base.update(perfil=lectura.perfil, formato=lectura.formato, hojas=lectura.hojas,
                impuestos_incluidos_origen=lectura.impuestos_incluidos_origen, moneda=lectura.moneda,
                notas=lectura.notas, advertencias=list(lectura.advertencias))
    base['otras_franquicias'] = sorted({b.franquicia for b in lectura.bloques if b.franquicia != franquicia})

    bloques = [b for b in lectura.bloques if b.franquicia == franquicia]
    if not bloques:
        base['estado'] = 'OTRA_FRANQUICIA'
        base['mensaje'] = (f'El archivo es de {", ".join(base["otras_franquicias"]) or "otra franquicia"}, '
                           f'no de {franquicia}: no se compara.')
        return base

    # Un archivo puede traer la misma franquicia en varios bloques (dos puntos de venta): se suman por día
    dias: Dict[date, Dict[str, Any]] = {}
    total_mensual = None
    for b in bloques:
        if b.total_mensual is not None and not b.dias:
            total_mensual = (total_mensual or Decimal('0')) + b.total_mensual
        for d in b.dias.values():
            x = dias.setdefault(d.fecha, {'neto': Decimal('0'), 'tickets': None, 'cubiertos': None})
            x['neto'] += d.neto
            if d.tickets is not None:
                x['tickets'] = (x['tickets'] or 0) + d.tickets
            if d.cubiertos is not None:
                x['cubiertos'] = (x['cubiertos'] or 0) + d.cubiertos

    fuera = sorted(f for f in dias if (f.year, f.month) != (anio, mes))
    if dias and len(fuera) == len(dias):
        base['estado'] = 'OTRO_PERIODO'
        base['desde'], base['hasta'] = min(dias).isoformat(), max(dias).isoformat()
        base['mensaje'] = f'El archivo es de {min(dias):%m/%Y}, no de {mes:02d}/{anio}: no se compara.'
        return base
    if fuera:
        base['advertencias'].append(f'Se descartaron {len(fuera)} días fuera de {mes:02d}/{anio} '
                                    f'({fuera[0]:%d/%m/%Y} a {fuera[-1]:%d/%m/%Y}).')
        for f in fuera:
            dias.pop(f)

    base['estado'] = 'OK'
    if dias:
        base['desde'], base['hasta'] = min(dias).isoformat(), max(dias).isoformat()
        base['dias_leidos'] = len(dias)
        base['total'] = _redondear(sum((d['neto'] for d in dias.values()), Decimal('0')))
        base['dias'] = [{'fecha': f.isoformat(), 'neto': _redondear(d['neto']), 'tickets': d['tickets'],
                         'cubiertos': d['cubiertos']} for f, d in sorted(dias.items())]
    else:
        base['solo_mensual'] = True
        base['total'] = _redondear(total_mensual) if total_mensual is not None else None
        if total_mensual is None:
            base['estado'] = 'ERROR'
            base['mensaje'] = 'El archivo no trae ventas legibles para esta franquicia.'
    base['detalle'] = '; '.join(b.detalle for b in bloques if b.detalle)
    return base


def leer_archivos(archivos: List[Tuple[str, bytes]], franquicia: str, anio: int, mes: int) -> Dict[str, Any]:
    return {'franquicia': franquicia, 'anio': anio, 'mes': mes,
            'archivos': [leer_archivo(n, c, franquicia, anio, mes) for n, c in archivos]}


def catalogo() -> List[Dict[str, Any]]:
    return [{'codigo': p.codigo, 'descripcion': p.descripcion, 'franquicias': list(p.franquicias)}
            for p in todos_los_perfiles()]
