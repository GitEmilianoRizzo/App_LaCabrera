import axios, { type InternalAxiosRequestConfig } from 'axios'
import type {
  HomeDashboard,
  VentasResumenDiario,
  VentasPorFranquicia,
  VentasPorProducto,
  VentasPorMozo,
  VentasPorTipoPlato,
  OcupacionMesas,
  EstadoIntegracion,
  DashboardFilters,
  // v1.2 types
  VentasConsolidadas,
  VentasPorProductoConPeso,
  VentasPorMealPeriod,
  DiaRanking,
  VentasDelDia,
  ComparativoMensual,
  // v1.3 types
  VentasPorHora,
  // Transacciones
  Transaccion,
  TransaccionDetalle,
  FechaMaximaCarga,
} from '@/types/dashboard'
import type {
  NodoConexion,
  NodoConexionCreate,
  NodoDetalle,
  MapeoCategoria,
  MapeoMedioPago,
  FieldMapping,
  Parser,
  ParseBatchResult,
  IngestFileDto,
  IngestBatchResult,
} from '@/types/conexiones'
import type { AuditoriaResultado, AuditoriaResumen } from '@/types/auditoria'
import type {
  AuthResponse,
  LoginRequest,
  GoogleLoginRequest,
  User,
  UserList,
  Rol,
  RegisterRequest,
  UpdateUserRequest,
  ChangePasswordRequest,
} from '@/types/auth'

// Resultado de ejecución
export interface EjecucionResult {
  success: boolean
  message: string
  tickets_procesados: number
  lineas_procesadas: number
  errors_count: number
  ejecucion_id?: number
  batch_id?: number
}

const API_BASE_URL = import.meta.env.VITE_API_URL || '/api/v1'

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
})

// Token management - will be set by AuthContext
let accessToken: string | null = null

export const setAccessToken = (token: string | null) => {
  accessToken = token
}

export const getAccessToken = () => accessToken

// Public auth endpoints that don't need token
const PUBLIC_AUTH_ENDPOINTS = ['/auth/login', '/auth/google', '/auth/refresh']

// Request interceptor for logging and auth
apiClient.interceptors.request.use(
  (config) => {
    console.log(`[API] ${config.method?.toUpperCase()} ${config.url}`)

    // Add auth header if we have a token (except for public auth endpoints)
    const isPublicEndpoint = PUBLIC_AUTH_ENDPOINTS.some(
      (endpoint) => config.url?.startsWith(endpoint)
    )
    if (accessToken && !isPublicEndpoint) {
      config.headers.Authorization = `Bearer ${accessToken}`
    }

    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

// Sesión: el AuthContext registra cómo leer el refresh token y qué hacer al renovar o al vencer
interface SessionHandlers {
  getRefreshToken: () => string | null
  onRefreshed: (response: AuthResponse) => void
  onExpired: () => void
}

let sessionHandlers: SessionHandlers | null = null

export const setSessionHandlers = (handlers: SessionHandlers | null) => {
  sessionHandlers = handlers
}

// Una sola renovación a la vez aunque fallen varios pedidos juntos
let renovacionEnCurso: Promise<string | null> | null = null

function renovarToken(): Promise<string | null> {
  if (!renovacionEnCurso) {
    renovacionEnCurso = (async () => {
      const refreshToken = sessionHandlers?.getRefreshToken()
      if (!refreshToken) return null
      try {
        const response = await authApi.refreshToken(refreshToken)
        setAccessToken(response.access_token)
        sessionHandlers?.onRefreshed(response)
        return response.access_token
      } catch {
        return null
      } finally {
        renovacionEnCurso = null
      }
    })()
  }
  return renovacionEnCurso
}

// Response interceptor: ante un 401 renueva el token y reintenta una vez; si no se puede, cierra la sesión
apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config as (InternalAxiosRequestConfig & { _reintento?: boolean }) | undefined
    const isPublicEndpoint = PUBLIC_AUTH_ENDPOINTS.some((endpoint) => original?.url?.startsWith(endpoint))

    if (error.response?.status === 401 && original && !original._reintento && !isPublicEndpoint && sessionHandlers) {
      original._reintento = true
      const token = await renovarToken()
      if (token) {
        original.headers.Authorization = `Bearer ${token}`
        return apiClient(original)
      }
      sessionHandlers.onExpired()
    }

    console.error('[API Error]', error.response?.data || error.message)
    return Promise.reject(error)
  }
)

/**
 * fetch con el token de la sesión (para pantallas que no usan apiClient).
 * Ante un 401 renueva el token y reintenta una vez.
 */
export async function apiFetch(input: string, init: RequestInit = {}): Promise<Response> {
  const pedir = (token: string | null) => {
    const headers = new Headers(init.headers)
    if (token) headers.set('Authorization', `Bearer ${token}`)
    return fetch(input, { ...init, headers })
  }

  const response = await pedir(accessToken)
  if (response.status !== 401 || !sessionHandlers) return response

  const token = await renovarToken()
  if (token) return pedir(token)

  sessionHandlers.onExpired()
  return response
}

function buildQueryString(filters?: DashboardFilters): string {
  if (!filters) return ''

  const params = new URLSearchParams()
  if (filters.fechaDesde) params.append('fechaDesde', filters.fechaDesde)
  if (filters.fechaHasta) params.append('fechaHasta', filters.fechaHasta)
  if (filters.franquiciaId) params.append('franquiciaId', filters.franquiciaId.toString())
  if (filters.grupoEconomicoId) params.append('grupoEconomicoId', filters.grupoEconomicoId.toString())

  const queryString = params.toString()
  return queryString ? `?${queryString}` : ''
}

export const dashboardApi = {
  // Última fecha con ventas cargadas (para cerrar el mes en curso en el último día con datos)
  async getFechaMaximaCarga(filtros: { franquiciaId?: number | null; pais?: string }): Promise<FechaMaximaCarga> {
    const params = new URLSearchParams()
    if (filtros.franquiciaId) params.append('franquiciaId', filtros.franquiciaId.toString())
    if (filtros.pais) params.append('pais', filtros.pais)
    const query = params.toString()
    const response = await apiClient.get<FechaMaximaCarga>(`/dashboard/fecha-maxima-carga${query ? `?${query}` : ''}`)
    return response.data
  },

  // Dashboard Home
  async getHomeDashboard(filters?: DashboardFilters): Promise<HomeDashboard[]> {
    const query = buildQueryString(filters)
    const response = await apiClient.get<HomeDashboard[]>(`/dashboard/home${query}`)
    return response.data
  },

  // Ventas Resumen Diario
  async getVentasResumen(filters?: DashboardFilters): Promise<VentasResumenDiario[]> {
    const query = buildQueryString(filters)
    const response = await apiClient.get<VentasResumenDiario[]>(`/dashboard/ventas/resumen${query}`)
    return response.data
  },

  // Ventas por Franquicia
  async getVentasPorFranquicia(filters?: DashboardFilters): Promise<VentasPorFranquicia[]> {
    const query = buildQueryString(filters)
    const response = await apiClient.get<VentasPorFranquicia[]>(`/dashboard/ventas/por-franquicia${query}`)
    return response.data
  },

  // Ventas por Producto
  async getVentasPorProducto(filters?: DashboardFilters): Promise<VentasPorProducto[]> {
    const query = buildQueryString(filters)
    const response = await apiClient.get<VentasPorProducto[]>(`/dashboard/ventas/por-producto${query}`)
    return response.data
  },

  // Ventas por Mozo
  async getVentasPorMozo(filters?: DashboardFilters): Promise<VentasPorMozo[]> {
    const query = buildQueryString(filters)
    const response = await apiClient.get<VentasPorMozo[]>(`/dashboard/ventas/por-mozo${query}`)
    return response.data
  },

  // Ventas por Tipo de Plato
  async getVentasPorTipoPlato(filters?: DashboardFilters): Promise<VentasPorTipoPlato[]> {
    const query = buildQueryString(filters)
    const response = await apiClient.get<VentasPorTipoPlato[]>(`/dashboard/ventas/por-tipo-plato${query}`)
    return response.data
  },

  // Ocupacion de Mesas
  async getOcupacionMesas(filters?: DashboardFilters): Promise<OcupacionMesas[]> {
    const query = buildQueryString(filters)
    const response = await apiClient.get<OcupacionMesas[]>(`/dashboard/ventas/ocupacion-mesas${query}`)
    return response.data
  },

  // Estado de Integracion
  async getEstadoIntegracion(): Promise<EstadoIntegracion[]> {
    const response = await apiClient.get<EstadoIntegracion[]>('/dashboard/integraciones/estado-franquicias')
    return response.data
  },

  // Health check
  async getHealth(): Promise<{ status: string; timestamp: string }> {
    const response = await apiClient.get('/api/health')
    return response.data
  },

  // Exportar transacciones a Excel
  async exportTransaccionesExcel(params: {
    fechaDesde: string
    fechaHasta: string
    pais?: string
    franquiciaId?: number
  }): Promise<Blob> {
    const query = buildQueryString(params)
    const response = await apiClient.get(`/dashboard/transacciones/export/excel${query}`, {
      responseType: 'blob',
    })
    return response.data
  },

  // Informe Ejecutivo: compara período final vs período inicial y devuelve el PDF
  async generarInformeEjecutivoPdf(params: {
    baseDesde: string
    baseHasta: string
    compDesde: string
    compHasta: string
  }): Promise<{ blob: Blob; filename: string }> {
    const query = new URLSearchParams(params).toString()
    try {
      const response = await apiClient.get(`/dashboard/informe-ejecutivo/pdf?${query}`, {
        responseType: 'blob',
        timeout: 120000,
      })
      const disposition: string = response.headers['content-disposition'] || ''
      const match = disposition.match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i)
      const filename = match
        ? decodeURIComponent(match[1])
        : `Informe_Ejecutivo_${params.compDesde}_vs_${params.baseDesde}.pdf`
      return { blob: response.data, filename }
    } catch (err) {
      // Con responseType 'blob' el error JSON de la API también llega como Blob
      if (axios.isAxiosError(err) && err.response?.data instanceof Blob) {
        try {
          const body = JSON.parse(await err.response.data.text())
          throw new Error(body.message || 'Error al generar el informe')
        } catch (parseErr) {
          if (parseErr instanceof Error && !(parseErr instanceof SyntaxError)) throw parseErr
        }
      }
      throw err
    }
  },
}

// Conexiones API
export const conexionesApi = {
  // Obtener todos los nodos
  async getAllNodos(): Promise<NodoConexion[]> {
    const response = await apiClient.get<NodoConexion[]>('/conexiones')
    return response.data
  },

  // Obtener nodo por ID
  async getNodoById(id: number): Promise<NodoConexion> {
    const response = await apiClient.get<NodoConexion>(`/conexiones/${id}`)
    return response.data
  },

  // Obtener nodo por codigo
  async getNodoByCodigo(codigo: string): Promise<NodoConexion> {
    const response = await apiClient.get<NodoConexion>(`/conexiones/codigo/${codigo}`)
    return response.data
  },

  // Obtener detalle completo del nodo
  async getNodoDetalle(id: number): Promise<NodoDetalle> {
    const response = await apiClient.get<NodoDetalle>(`/conexiones/${id}/detalle`)
    return response.data
  },

  // Crear nodo
  async createNodo(nodo: NodoConexionCreate): Promise<{ nodo_conexion_id: number }> {
    const response = await apiClient.post<{ nodo_conexion_id: number }>('/conexiones', nodo)
    return response.data
  },

  // Actualizar estado del nodo
  async updateNodoEstado(id: number, estado: string): Promise<void> {
    await apiClient.patch(`/conexiones/${id}/estado`, { estado })
  },

  // Upsert mapeo de categoria
  async upsertMapeoCategoria(nodoId: number, mapeo: Partial<MapeoCategoria>): Promise<{ mapeo_categoria_id: number }> {
    const response = await apiClient.put<{ mapeo_categoria_id: number }>(
      `/conexiones/${nodoId}/mapeos/categoria`,
      mapeo
    )
    return response.data
  },

  // Upsert mapeo de medio de pago
  async upsertMapeoMedioPago(nodoId: number, mapeo: Partial<MapeoMedioPago>): Promise<{ mapeo_medio_pago_id: number }> {
    const response = await apiClient.put<{ mapeo_medio_pago_id: number }>(
      `/conexiones/${nodoId}/mapeos/medio-pago`,
      mapeo
    )
    return response.data
  },

  // Actualizar mapeos de campos
  async updateFieldMappings(nodoId: number, mappings: FieldMapping[]): Promise<{ field_mappings_count: number }> {
    const response = await apiClient.put<{ field_mappings_count: number }>(
      `/conexiones/${nodoId}/field-mappings`,
      mappings
    )
    return response.data
  },

  // Ejecutar extracción manual
  async ejecutarExtraccion(nodoId: number, fechaNegocio?: string): Promise<EjecucionResult> {
    const params = fechaNegocio ? `?fechaNegocio=${fechaNegocio}` : ''
    const response = await apiClient.post<EjecucionResult>(`/conexiones/${nodoId}/ejecutar${params}`)
    return response.data
  },

  // Ejecutar extracción desde último día con datos hasta ayer (evita huecos)
  async ejecutarExtraccionDesdeUltimo(nodoId: number): Promise<EjecucionResult> {
    const response = await apiClient.post<EjecucionResult>(`/conexiones/${nodoId}/ejecutar-desde-ultimo`)
    return response.data
  },

  // Obtener catalogos
  async getCategorias(): Promise<string[]> {
    const response = await apiClient.get<string[]>('/conexiones/catalogos/categorias')
    return response.data
  },

  async getMediosPago(): Promise<string[]> {
    const response = await apiClient.get<string[]>('/conexiones/catalogos/medios-pago')
    return response.data
  },

  // TXT Parser endpoints
  async getParsers(): Promise<Parser[]> {
    const response = await apiClient.get<Parser[]>('/conexiones/parsers')
    return response.data
  },

  async getParserById(parserId: number): Promise<Parser> {
    const response = await apiClient.get<Parser>(`/conexiones/parsers/${parserId}`)
    return response.data
  },

  async parseTxtFiles(nodoId: number, files: File[], parserCode?: string): Promise<ParseBatchResult> {
    const formData = new FormData()
    files.forEach(file => {
      formData.append('files', file)
    })
    if (parserCode) {
      formData.append('parser_code', parserCode)
    }
    const response = await apiClient.post<ParseBatchResult>(
      `/conexiones/${nodoId}/parse-txt`,
      formData,
      {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      }
    )
    return response.data
  },

  async ingestParsedFiles(nodoId: number, files: IngestFileDto[]): Promise<IngestBatchResult> {
    const response = await apiClient.post<IngestBatchResult>(
      `/conexiones/${nodoId}/ingest-parsed`,
      { files }
    )
    return response.data
  },

  // Excel de conciliación Toast: Order Details vs Sales Summary (no carga nada)
  async descargarConciliacionToast(nodoId: number, htmlFile: File, csvZipFile: File): Promise<void> {
    const formData = new FormData()
    formData.append('html_file', htmlFile)
    formData.append('csv_zip', csvZipFile)
    const response = await apiClient.post<Blob>(`/conexiones/${nodoId}/conciliacion-toast`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      responseType: 'blob',
    })
    const disposition = String(response.headers['content-disposition'] ?? '')
    const nombre = /filename="?([^";]+)"?/i.exec(disposition)?.[1] ?? 'Conciliacion_Toast.xlsx'
    const url = URL.createObjectURL(response.data)
    const a = document.createElement('a')
    a.href = url
    a.download = nombre
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
  },

  async parseToastCombined(nodoId: number, htmlFile: File, csvZipFile?: File): Promise<ParseBatchResult> {
    const formData = new FormData()
    formData.append('html_file', htmlFile)
    if (csvZipFile) {
      formData.append('csv_zip', csvZipFile)
    }
    const response = await apiClient.post<ParseBatchResult>(
      `/conexiones/${nodoId}/parse-toast-combined`,
      formData,
      {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      }
    )
    // Wrap single result in batch format for consistency
    const singleResult = response.data as unknown as import('@/types/conexiones').ParseFileResult
    return {
      total_files: 1,
      successful: singleResult.success ? 1 : 0,
      failed: singleResult.success ? 0 : 1,
      results: [singleResult]
    }
  },
}

// Franquicias API
export interface Franquicia {
  franquicia_id: number
  codigo: string
  nombre: string
  grupo_economico_id: number | null
  grupo_economico_nombre: string | null
  pais: string | null
  ciudad: string | null
  zona_horaria: string | null
  sistema_origen: string | null
  contacto_nombre: string | null
  contacto_email: string | null
  contacto_telefono: string | null
  estado_integracion: string | null
  ultima_sincronizacion: string | null
}

export interface FranquiciaUpdate {
  nombre?: string
  grupo_economico_id?: number
  pais?: string
  ciudad?: string
  sistema_origen?: string
  contacto_nombre?: string
  contacto_email?: string
  contacto_telefono?: string
  zona_horaria?: string
}

export interface GrupoEconomico {
  grupo_economico_id: number
  codigo: string
  nombre: string
  pais: string | null
}

// Preferencias API
export interface PreferenciaColumnas {
  vista_id: string
  columnas_visibles: string[]
  orden_columnas?: string[]
}

export const preferenciasApi = {
  async getColumnPreferences(vistaId: string): Promise<PreferenciaColumnas | null> {
    try {
      const response = await apiClient.get<PreferenciaColumnas>(`/preferencias/columnas/${vistaId}`)
      return response.data
    } catch (error) {
      // Si no hay preferencias guardadas, retornar null
      return null
    }
  },

  async saveColumnPreferences(vistaId: string, columnasVisibles: string[], ordenColumnas?: string[]): Promise<void> {
    await apiClient.put(`/preferencias/columnas/${vistaId}`, {
      columnas_visibles: columnasVisibles,
      orden_columnas: ordenColumnas,
    })
  },
}

export const franquiciasApi = {
  async getAll(): Promise<Franquicia[]> {
    const response = await apiClient.get<Franquicia[]>('/franquicias')
    return response.data
  },

  async getById(id: number): Promise<Franquicia> {
    const response = await apiClient.get<Franquicia>(`/franquicias/${id}`)
    return response.data
  },

  async update(id: number, data: FranquiciaUpdate): Promise<void> {
    await apiClient.put(`/franquicias/${id}`, data)
  },

  async getGruposEconomicos(): Promise<GrupoEconomico[]> {
    const response = await apiClient.get<GrupoEconomico[]>('/grupos-economicos')
    return response.data
  },
}

export default dashboardApi

// v1.2 Extended query builder
function buildQueryStringV2(filters?: DashboardFilters): string {
  if (!filters) return ''

  const params = new URLSearchParams()
  if (filters.fechaDesde) params.append('fechaDesde', filters.fechaDesde)
  if (filters.fechaHasta) params.append('fechaHasta', filters.fechaHasta)
  if (filters.franquiciaId) params.append('franquiciaId', filters.franquiciaId.toString())
  if (filters.grupoEconomicoId) params.append('grupoEconomicoId', filters.grupoEconomicoId.toString())
  if (filters.pais) params.append('pais', filters.pais)
  if (filters.currencyMode) params.append('currencyMode', filters.currencyMode)
  if (filters.taxMode) params.append('taxMode', filters.taxMode)
  if (filters.mealPeriod) params.append('mealPeriod', filters.mealPeriod)
  if (filters.anio) params.append('anio', filters.anio.toString())
  if (filters.mes) params.append('mes', filters.mes.toString())
  // v1.3: Bidirectional filtering
  if (filters.productoId) params.append('productoId', filters.productoId.toString())
  if (filters.hora !== undefined && filters.hora !== null) params.append('hora', filters.hora.toString())

  const queryString = params.toString()
  return queryString ? `?${queryString}` : ''
}

// v1.2 Dashboard API with USD and tax axis support
export const dashboardApiV2 = {
  // Ventas consolidadas con USD y separación de impuestos
  async getVentasConsolidadas(filters?: DashboardFilters): Promise<VentasConsolidadas[]> {
    const query = buildQueryStringV2(filters)
    const response = await apiClient.get<VentasConsolidadas[]>(`/dashboard/v2/ventas/consolidadas${query}`)
    return response.data
  },

  // Ventas por producto con peso relativo
  async getVentasPorProductoConPeso(filters?: DashboardFilters): Promise<VentasPorProductoConPeso[]> {
    const query = buildQueryStringV2(filters)
    const response = await apiClient.get<VentasPorProductoConPeso[]>(`/dashboard/v2/ventas/por-producto${query}`)
    return response.data
  },

  // Ventas por turno/período de comida
  async getVentasPorMealPeriod(filters?: DashboardFilters): Promise<VentasPorMealPeriod[]> {
    const query = buildQueryStringV2(filters)
    const response = await apiClient.get<VentasPorMealPeriod[]>(`/dashboard/v2/ventas/por-turno${query}`)
    return response.data
  },

  // Ranking de días (mejores/peores)
  async getDiaRanking(filters?: DashboardFilters, mejores = true, top = 10): Promise<DiaRanking[]> {
    const query = buildQueryStringV2(filters)
    const separator = query ? '&' : '?'
    const response = await apiClient.get<DiaRanking[]>(`/dashboard/v2/ventas/ranking-dias${query}${separator}mejores=${mejores}&top=${top}`)
    return response.data
  },

  // Ventas del día actual con comparativos
  async getVentasDelDia(filters?: DashboardFilters): Promise<VentasDelDia[]> {
    const query = buildQueryStringV2(filters)
    const response = await apiClient.get<VentasDelDia[]>(`/dashboard/v2/ventas/hoy${query}`)
    return response.data
  },

  // Comparativo mensual
  async getComparativoMensual(filters?: DashboardFilters): Promise<ComparativoMensual[]> {
    const query = buildQueryStringV2(filters)
    const response = await apiClient.get<ComparativoMensual[]>(`/dashboard/v2/ventas/comparativo-mensual${query}`)
    return response.data
  },

  // v1.3: Ventas por hora (ClockChart)
  async getVentasPorHora(filters?: DashboardFilters): Promise<VentasPorHora[]> {
    const query = buildQueryStringV2(filters)
    const response = await apiClient.get<VentasPorHora[]>(`/dashboard/v2/ventas/por-hora${query}`)
    return response.data
  },
}

// Transacciones API
export const transaccionesApi = {
  // Obtener transacciones de una franquicia en un rango de fechas
  async getTransaccionesByFranquicia(
    franquiciaId: number,
    fechaDesde: string,
    fechaHasta: string
  ): Promise<Transaccion[]> {
    const params = new URLSearchParams({
      franquiciaId: franquiciaId.toString(),
      fechaDesde,
      fechaHasta,
    })
    const response = await apiClient.get<Transaccion[]>(`/dashboard/transacciones?${params}`)
    return response.data
  },

  // Obtener el detalle de líneas de una transacción
  async getTransaccionDetalle(ticketId: number): Promise<TransaccionDetalle[]> {
    const response = await apiClient.get<TransaccionDetalle[]>(`/dashboard/transacciones/${ticketId}/detalle`)
    return response.data
  },
}

// Auth API
export const authApi = {
  // Login con email/password
  async login(request: LoginRequest): Promise<AuthResponse> {
    const response = await apiClient.post<AuthResponse>('/auth/login', request)
    return response.data
  },

  // Login con Google
  async googleLogin(request: GoogleLoginRequest): Promise<AuthResponse> {
    const response = await apiClient.post<AuthResponse>('/auth/google', request)
    return response.data
  },

  // Refrescar token
  async refreshToken(refreshToken: string): Promise<AuthResponse> {
    const response = await apiClient.post<AuthResponse>('/auth/refresh', { refresh_token: refreshToken })
    return response.data
  },

  // Logout (revocar token)
  async logout(refreshToken: string): Promise<void> {
    await apiClient.post('/auth/logout', { refresh_token: refreshToken })
  },

  // Obtener usuario actual
  async getCurrentUser(): Promise<User> {
    const response = await apiClient.get<User>('/auth/me')
    return response.data
  },

  // Cambiar contraseña
  async changePassword(request: ChangePasswordRequest): Promise<void> {
    await apiClient.post('/auth/change-password', request)
  },

  // --- Admin endpoints ---

  // Listar todos los usuarios (Admin)
  async getAllUsers(): Promise<UserList[]> {
    const response = await apiClient.get<UserList[]>('/auth/users')
    return response.data
  },

  // Crear usuario (Admin)
  async createUser(request: RegisterRequest): Promise<User> {
    const response = await apiClient.post<User>('/auth/users', request)
    return response.data
  },

  // Actualizar usuario (Admin)
  async updateUser(userId: number, request: UpdateUserRequest): Promise<void> {
    await apiClient.put(`/auth/users/${userId}`, request)
  },

  // Desactivar usuario (Admin)
  async deleteUser(userId: number): Promise<void> {
    await apiClient.delete(`/auth/users/${userId}`)
  },

  // Listar roles
  async getRoles(): Promise<Rol[]> {
    const response = await apiClient.get<Rol[]>('/auth/roles')
    return response.data
  },
}

// Mapa de consumo: productos canónicos por día, franquicia y producto
export const consumoApi = {
  async getConsumoPlatos(params: { fechaDesde: string; fechaHasta: string; franquiciaIds: number[] }): Promise<import('@/types/consumo').ConsumoPlatosResponse> {
    const response = await apiClient.get('/dashboard/consumo-productos/platos', {
      params: { fechaDesde: params.fechaDesde, fechaHasta: params.fechaHasta, franquiciaIds: params.franquiciaIds.join(',') },
      timeout: 180000,
    })
    return response.data
  },

  async getConsumoProductos(params: { fechaDesde?: string; fechaHasta?: string; franquiciaId?: number }): Promise<import('@/types/consumo').ConsumoProductosResponse> {
    const response = await apiClient.get('/dashboard/consumo-productos', { params, timeout: 180000 })
    return response.data
  },
  async getControlMapa(dias = 30): Promise<import('@/types/consumo').ControlMapaConsumo> {
    const response = await apiClient.get('/dashboard/consumo-productos/control', { params: { dias }, timeout: 180000 })
    return response.data
  },
}

// ------------------------------------------------------------ Auditoría DDJJ (T-401)
export const auditoriaApi = {
  async comparar(franquiciaId: number, anio: number, mes: number, toleranciaPct: number, archivos: File[]): Promise<AuditoriaResultado> {
    const formData = new FormData()
    formData.append('franquiciaId', String(franquiciaId))
    formData.append('anio', String(anio))
    formData.append('mes', String(mes))
    formData.append('toleranciaPct', String(toleranciaPct))
    archivos.forEach(a => formData.append('archivos', a))
    const response = await apiClient.post<AuditoriaResultado>('/auditoria-ddjj/comparar', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 300000,
    })
    return response.data
  },

  async listar(franquiciaId?: number): Promise<AuditoriaResumen[]> {
    const response = await apiClient.get<AuditoriaResumen[]>('/auditoria-ddjj', { params: franquiciaId ? { franquiciaId } : {} })
    return response.data
  },

  async obtener(id: number): Promise<AuditoriaResultado> {
    const response = await apiClient.get<AuditoriaResultado>(`/auditoria-ddjj/${id}`)
    return response.data
  },

  async descargarExcel(id: number): Promise<void> {
    const response = await apiClient.get<Blob>(`/auditoria-ddjj/${id}/excel`, { responseType: 'blob' })
    const disposition = String(response.headers['content-disposition'] ?? '')
    const nombre = /filename="?([^";]+)"?/i.exec(disposition)?.[1] ?? `Auditoria_DDJJ_${id}.xlsx`
    const url = URL.createObjectURL(response.data)
    const a = document.createElement('a')
    a.href = url
    a.download = nombre
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
  },
}

