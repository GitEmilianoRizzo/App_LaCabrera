// Auditoría DDJJ (T-401): lo declarado por el franquiciado contra lo relevado por su conexión

export type EstadoDia = 'OK' | 'DESVIO' | 'SIN_DATO_RELEVADO' | 'SIN_DATO_DECLARADO' | 'SIN_DATOS'

export interface AuditoriaDia {
  fecha: string
  declarado_local: number | null
  relevado_local: number | null
  diferencia_local: number | null
  dif_pct: number | null
  declarado_usd: number | null
  relevado_usd: number | null
  diferencia_usd: number | null
  tipo_cambio: number | null
  estado: EstadoDia
  observacion: string | null
  tickets_declarados: number | null
  tickets_relevados: number | null
  ticket_promedio_declarado: number | null
  ticket_promedio_relevado: number | null
}

export interface AuditoriaTotales {
  declarado_local: number
  relevado_local: number
  diferencia_local: number
  dif_pct: number | null
  declarado_usd: number | null
  relevado_usd: number | null
  diferencia_usd: number | null
  declarado_local_comparable: number | null
  relevado_local_comparable: number | null
  dias_ok: number
  dias_desvio: number
  dias_sin_relevado: number
  dias_sin_declarado: number
  tickets_declarados: number | null
  tickets_relevados: number | null
}

export interface ArchivoLeido {
  archivo: string
  estado: 'OK' | 'NO_RECONOCIDO' | 'OTRA_FRANQUICIA' | 'OTRO_PERIODO' | 'ERROR'
  mensaje: string | null
  perfil: string | null
  formato: string | null
  hojas: string[]
  impuestos_incluidos_origen: boolean | null
  moneda: string | null
  notas: string[]
  advertencias: string[]
  desde: string | null
  hasta: string | null
  dias_leidos: number
  total: number | null
  solo_mensual: boolean
  detalle: string | null
}

export interface AuditoriaResultado {
  id: number
  franquicia: { id: number; codigo: string; nombre: string; moneda: string | null }
  base_relevado: string
  informe: {
    anio: number
    mes: number
    tolerancia_pct: number
    solo_mensual: boolean
    totales: AuditoriaTotales
    dias: AuditoriaDia[]
    observaciones: string[]
  }
  archivos: ArchivoLeido[]
  usuario: string | null
  fecha_creacion: string
}

export interface AuditoriaResumen {
  id: number
  franquicia_id: number
  franquicia_nombre: string
  anio: number
  mes: number
  moneda: string | null
  total_declarado_local: number | null
  total_relevado_local: number | null
  total_declarado_usd: number | null
  total_relevado_usd: number | null
  dias_desvio: number
  usuario: string | null
  fecha_creacion: string
}
