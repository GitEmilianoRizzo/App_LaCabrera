import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Calendar, ChevronDown, Globe2, RefreshCw } from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { LoadingPage } from '@/components/dashboard/LoadingState'
import { ErrorBanner } from '@/components/dashboard/ErrorState'
import { MatrizConsumo, METRICAS_MATRIZ, type FiltrosMatriz, type MetricaMatriz } from '@/components/consumo/MatrizConsumo'
import { InformeConsumo } from '@/components/consumo/InformeConsumo'
import { CuadreAlertas } from '@/components/consumo/CuadreAlertas'
import { ControlRegla } from '@/components/consumo/ControlRegla'
import { consumoApi } from '@/services/api'
import type { ConsumoProductosResponse } from '@/types/consumo'
import { acumular, armarInforme, crearModelo, esControl } from '@/lib/consumo'

function useModoOscuro() {
  const [oscuro, setOscuro] = useState(() => document.documentElement.classList.contains('dark'))
  useEffect(() => {
    const mo = new MutationObserver(() => setOscuro(document.documentElement.classList.contains('dark')))
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] })
    return () => mo.disconnect()
  }, [])
  return oscuro
}

const fechaCorta = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString('es-AR', { day: '2-digit', month: '2-digit', year: 'numeric' })
const titulo = (r: string) => r.charAt(0) + r.slice(1).toLowerCase()

/** Selector con casillas. `seleccion` null = todos. */
function MultiSelect({ etiqueta, opciones, seleccion, onChange, ancho = 'min-w-[200px]' }: {
  etiqueta: string
  opciones: { valor: string; texto: string; grupo?: string }[]
  seleccion: Set<string> | null
  onChange: (s: Set<string> | null) => void
  ancho?: string
}) {
  const [abierto, setAbierto] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const cerrar = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setAbierto(false) }
    document.addEventListener('mousedown', cerrar)
    return () => document.removeEventListener('mousedown', cerrar)
  }, [])
  const texto = seleccion === null ? 'Todos' : seleccion.size === 0 ? 'Ninguno'
    : seleccion.size === 1 ? opciones.find(o => o.valor === [...seleccion][0])?.texto ?? '1' : `${seleccion.size} elegidos`
  const alternar = (v: string) => {
    const base = seleccion ?? new Set(opciones.map(o => o.valor))
    const n = new Set(base)
    if (n.has(v)) n.delete(v); else n.add(v)
    onChange(n.size === opciones.length ? null : n)
  }
  let grupoAnterior: string | undefined
  return (
    <div className="relative flex items-center gap-2 text-sm" ref={ref}>
      <span className="font-medium">{etiqueta}:</span>
      <button type="button" onClick={() => setAbierto(a => !a)}
        className={`${ancho} flex items-center justify-between gap-2 px-2 py-1 border rounded-md bg-white dark:bg-gray-800 dark:border-gray-600`}>
        <span className="truncate max-w-[180px]">{texto}</span><ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
      </button>
      {abierto && (
        <div className="absolute left-0 top-full z-50 mt-1 w-72 max-h-80 overflow-y-auto rounded-lg border bg-white dark:bg-gray-800 dark:border-gray-600 shadow-lg p-2 text-sm">
          <div className="flex gap-3 pb-2 mb-1 border-b dark:border-gray-600 text-xs">
            <button type="button" className="underline" onClick={() => onChange(null)}>Todos</button>
            <button type="button" className="underline" onClick={() => onChange(new Set())}>Ninguno</button>
          </div>
          {opciones.map(o => {
            const cabecera = o.grupo && o.grupo !== grupoAnterior ? o.grupo : null
            grupoAnterior = o.grupo
            return (
              <div key={o.valor}>
                {cabecera && <p className="mt-2 mb-0.5 text-[11px] uppercase tracking-wide text-muted-foreground">{cabecera}</p>}
                <label className="flex items-center gap-2 py-0.5 cursor-pointer">
                  <input type="checkbox" className="accent-cabrera-burgundy" checked={seleccion === null || seleccion.has(o.valor)} onChange={() => alternar(o.valor)} />
                  <span className="truncate">{o.texto}</span>
                </label>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

export function MapaConsumo() {
  const oscuro = useModoOscuro()
  const [data, setData] = useState<ConsumoProductosResponse | null>(null)
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [desde, setDesde] = useState('')
  const [hasta, setHasta] = useState('')
  const [metrica, setMetrica] = useState<MetricaMatriz>('usd')
  const [paises, setPaises] = useState<Set<string> | null>(null)
  const [franquicias, setFranquicias] = useState<Set<string> | null>(null)
  const [rubros, setRubros] = useState<Set<string> | null>(null)

  const cargar = useCallback(async (d?: string, h?: string) => {
    setCargando(true); setError(null)
    try {
      const r = await consumoApi.getConsumoProductos({ fechaDesde: d || undefined, fechaHasta: h || undefined })
      setData(r); setDesde(r.desde); setHasta(r.hasta)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo cargar el consumo por producto')
    } finally {
      setCargando(false)
    }
  }, [])
  useEffect(() => { cargar() }, [cargar])

  const modelo = useMemo(() => (data ? crearModelo(data) : null), [data])
  const n = data?.fechas.length ?? 0
  const acumTotal = useMemo(() => (modelo ? acumular(modelo, 0, n - 1) : []), [modelo, n])

  // Opciones de los filtros (país de cada franquicia según el mapa de zonas)
  const opcionesPais = useMemo(() => (modelo ? [...new Set(modelo.zonas.map(z => z.pais.nombre))].sort((a, b) => a.localeCompare(b, 'es')).map(p => ({ valor: p, texto: p })) : []), [modelo])
  const opcionesFr = useMemo(() => {
    if (!modelo) return []
    return modelo.data.franquicias.flatMap((f, fi) => {
      const z = modelo.zonaDeFr[fi]
      if (z < 0) return []
      const pais = modelo.zonas[z].pais.nombre
      if (paises && !paises.has(pais)) return []
      return [{ valor: String(f.id), texto: f.nombre || f.codigo, grupo: pais }]
    }).sort((a, b) => a.grupo.localeCompare(b.grupo, 'es') || a.texto.localeCompare(b.texto, 'es'))
  }, [modelo, paises])
  const opcionesRubro = useMemo(() => (data ? [...new Set(data.productos.map(p => p.rubro))].filter(r => !esControl(r)).sort((a, b) => a.localeCompare(b, 'es')).map(r => ({ valor: r, texto: titulo(r) })) : []), [data])

  const filtros: FiltrosMatriz = useMemo(() => ({
    paises,
    franquicias: franquicias ? new Set([...franquicias].map(Number)) : null,
    rubros,
  }), [paises, franquicias, rubros])

  const informe = useMemo(() => (modelo ? armarInforme(modelo, acumTotal) : null), [modelo, acumTotal])
  const avisos = useMemo(() => {
    if (!data) return []
    const a: string[] = []
    const ex = data.franquicias.filter(f => f.sin_nombres)
    if (ex.length) a.push(`${ex.map(f => f.nombre || f.codigo).join(', ')}: el POS informa códigos en lugar de nombres de producto; su venta está incluida en los totales, en "Sin clasificar".`)
    const c = data.cobertura
    const pctDe = (x: number) => `${(c.usd_total ? (x / c.usd_total) * 100 : 0).toLocaleString('es-AR', { maximumFractionDigits: 1 })} %`
    if (c.usd_total > 0) a.push(`De la venta total (USD ${Math.round(c.usd_total).toLocaleString('es-AR')}): clasificada ${pctDe(c.usd_clasificado)}, sin clasificar ${pctDe(c.usd_sin_clasificar)}, no producto (propinas, ajustes) ${pctDe(c.usd_no_producto)}, ajuste a tickets ${pctDe(c.usd_ajuste)}.`)
    return a
  }, [data])

  if (cargando && !data) return <LoadingPage />
  if (error && !data) return <ErrorBanner message={error} onRetry={() => cargar(desde, hasta)} />
  if (!data || !modelo) return null

  const periodo = `${fechaCorta(data.desde)} al ${fechaCorta(data.hasta)}`
  const metricaSel = METRICAS_MATRIZ.find(x => x.key === metrica)!
  const sel = 'px-2 py-1 text-sm border rounded-md focus:outline-none focus:ring-2 focus:ring-cabrera-burgundy/50 bg-white dark:bg-gray-800 dark:border-gray-600 dark:text-white'
  const seg = (activo: boolean) => `px-3 py-1 text-sm ${activo ? 'bg-cabrera-burgundy text-white' : 'hover:bg-gray-100 dark:hover:bg-gray-700'}`

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
          <Globe2 className="h-6 w-6 text-cabrera-gold" /> Mapa de Consumo
        </h1>
        <p className="text-muted-foreground">Qué se come y se toma en cada país, franquicia y plato de La Cabrera: productos unificados entre franquicias.</p>
      </div>

      {/* Filtros */}
      <Card>
        <CardContent className="p-4 flex flex-wrap items-center gap-x-5 gap-y-3">
          <div className="flex items-center gap-2">
            <Calendar className="h-4 w-4 text-muted-foreground" />
            <span className="text-sm font-medium">Período:</span>
            <input type="date" className={sel} value={desde} onChange={e => setDesde(e.target.value)} max={hasta || undefined} />
            <span className="text-sm text-muted-foreground">a</span>
            <input type="date" className={sel} value={hasta} onChange={e => setHasta(e.target.value)} min={desde || undefined} />
            <Button size="sm" variant="outline" onClick={() => cargar(desde, hasta)} disabled={cargando} className="gap-1">
              <RefreshCw className={`h-3.5 w-3.5 ${cargando ? 'animate-spin' : ''}`} /> Aplicar
            </Button>
          </div>
          <MultiSelect etiqueta="País" opciones={opcionesPais} seleccion={paises} onChange={s => { setPaises(s); setFranquicias(null) }} ancho="min-w-[140px]" />
          <MultiSelect etiqueta="Franquicias" opciones={opcionesFr} seleccion={franquicias} onChange={setFranquicias} />
          <MultiSelect etiqueta="Rubros" opciones={opcionesRubro} seleccion={rubros} onChange={setRubros} />
          <div className="flex items-center gap-2">
            <span className="text-sm font-medium">Medir en:</span>
            <div className="flex rounded-lg border dark:border-gray-600 overflow-hidden">
              {METRICAS_MATRIZ.map(m => <button key={m.key} title={m.ayuda} className={seg(metrica === m.key)} onClick={() => setMetrica(m.key)}>{m.etiqueta}</button>)}
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Matriz */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-lg">Matriz por país y producto · {metricaSel.etiqueta}</CardTitle>
          <p className="text-sm text-muted-foreground">{periodo} · {metricaSel.ayuda}</p>
        </CardHeader>
        <CardContent>
          <MatrizConsumo modelo={modelo} metrica={metrica} oscuro={oscuro} rango={[0, n - 1]} filtros={filtros} />
        </CardContent>
      </Card>

      {/* Informe */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-lg">Informe: qué nos dice el consumo por zona</CardTitle>
          <p className="text-sm text-muted-foreground">Calculado sobre el rango completo ({periodo}). Click en una zona para ver sus rubros y platos.</p>
        </CardHeader>
        <CardContent>
          {informe && <InformeConsumo informe={informe} avisos={avisos} periodo={periodo} modelo={modelo} acum={acumTotal} />}
        </CardContent>
      </Card>

      {/* Cuadre */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-lg">Cuadre con Alertas</CardTitle>
          <p className="text-sm text-muted-foreground">Rango completo ({periodo}): lo que muestra esta sección contra lo que muestra Alertas, por franquicia.</p>
        </CardHeader>
        <CardContent>
          <CuadreAlertas data={data} />
        </CardContent>
      </Card>

      {/* Regla del sistema */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-lg">Regla del mapa: control de franquicias</CardTitle>
          <p className="text-sm text-muted-foreground">Toda franquicia que entra al sistema tiene que acomodarse al mapa y a la clasificación de productos. Se controla todos los días.</p>
        </CardHeader>
        <CardContent>
          <ControlRegla />
        </CardContent>
      </Card>
    </div>
  )
}
