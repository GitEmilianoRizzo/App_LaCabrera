"""
Modelo común de la lectura de una DDJJ (declaración jurada de ventas del franquiciado).

Base comparable: venta neta SIN impuestos, sin propina ni service charge y neta de devoluciones y notas de
crédito. Cada perfil normaliza su formato a esa base; si el archivo traía impuestos, lo informa en
`impuestos_incluidos_origen` y explica en `notas` cómo los sacó.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional, Tuple


@dataclass
class Dia:
    fecha: date
    neto: Decimal                      # venta neta sin impuestos, en moneda local
    tickets: Optional[int] = None      # si la DDJJ los trae
    cubiertos: Optional[int] = None


@dataclass
class Bloque:
    """Lo declarado para UNA franquicia (un archivo puede traer varias: AEP/EZE, libros de Chile)."""
    franquicia: str                    # código de dim.Franquicia (AEROPARQUE, MARBELLA_01...)
    dias: Dict[date, Dia] = field(default_factory=dict)
    total_mensual: Optional[Decimal] = None   # solo para formatos sin detalle diario (Lima)
    detalle: str = ''                  # de dónde salió (hoja, columna, punto de venta)

    def total(self) -> Decimal:
        if self.dias:
            return sum((d.neto for d in self.dias.values()), Decimal('0'))
        return self.total_mensual or Decimal('0')


@dataclass
class Lectura:
    perfil: str                        # código del perfil que lo leyó
    formato: str                       # descripción legible del formato detectado
    hojas: List[str]                   # hojas o páginas usadas
    impuestos_incluidos_origen: Optional[bool]   # si el archivo traía los montos con impuestos
    moneda: Optional[str]
    bloques: List[Bloque]
    notas: List[str] = field(default_factory=list)          # cómo se normalizó
    advertencias: List[str] = field(default_factory=list)   # lo que el usuario tiene que revisar


class ErrorLectura(Exception):
    """El archivo se reconoció pero no se pudo leer bien: se informa y no se inventan números."""


class Perfil:
    """Perfil de lectura de un formato. Cada franquicia manda siempre el mismo formato."""
    codigo: str = ''
    descripcion: str = ''
    franquicias: Tuple[str, ...] = ()  # códigos de dim.Franquicia que cubre

    def reconoce(self, nombre: str, contenido: bytes) -> bool:
        raise NotImplementedError

    def leer(self, nombre: str, contenido: bytes, anio: int, mes: int) -> Lectura:
        raise NotImplementedError
