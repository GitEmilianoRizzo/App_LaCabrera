import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, CircleDashed, Download, FileUp, History, Loader2, Scale, X, XCircle } from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { auditoriaApi } from '@/services/api'
import type { ArchivoLeido, AuditoriaDia, AuditoriaResultado, AuditoriaResumen, EstadoDia } from '@/types/auditoria'

interface Props {
  franquicia: { id: number; nombre: string; codigo: string; moneda: string } | null
}

const MESES = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']
const EXTENSIONES = ['.xlsx', '.xls', '.csv', '.pdf']

const nf = (v: number | null | undefined, d = 2) =>
  v == null ? '—' : new Intl.NumberFormat('es-AR', { minimumFractionDigits: d, maximumFractionDigits: d }).format(v)
const pct = (v: number | null | undefined) => (v == null ? '—' : `${nf(v)} %`)
const fechaCorta = (iso: string) => iso.slice(0, 10).split('-').reverse().join('/')

const ESTADO_DIA: Record<EstadoDia, { etiqueta: string; clase: string }> = {
  OK: { etiqueta: 'OK', clase: 'text-green-800 bg-green-50 border-green-200 dark:text-green-400 dark:bg-green-950/40 dark:border-green-900' },
  DESVIO: { etiqueta: 'Desvío', clase: 'text-red-700 bg-red-50 border-red-200 dark:text-red-400 dark:bg-red-950/40 dark:border-red-900' },
  SIN_DATO_RELEVADO: { etiqueta: 'Sin dato relevado', clase: 'text-amber-800 bg-amber-50 border-amber-200 dark:text-amber-300 dark:bg-amber-950/40 dark:border-amber-900' },
  SIN_DATO_DECLARADO: { etiqueta: 'Sin dato declarado', clase: 'text-amber-800 bg-amber-50 border-amber-200 dark:text-amber-300 dark:bg-amber-950/40 dark:border-amber-900' },
  SIN_DATOS: { etiqueta: '—', clase: 'text-muted-foreground border-transparent' },
}

function ChipDia({ estado }: { estado: EstadoDia }) {
  const e = ESTADO_DIA[estado]
  return <span className={`inline-block rounded-full border px-2 py-0.5 text-xs font-medium whitespace-nowrap ${e.clase}`}>{e.etiqueta}</span>
}

function mesAnterior() {
  const h = new Date()
  const d = new Date(h.getFullYear(), h.getMonth() - 1, 1)
  return { anio: d.getFullYear(), mes: d.getMonth() + 1 }
}

/**
 * Auditoría de la DDJJ de ventas (T-401): el usuario sube lo que declaró el franquiciado para un mes,
 * confirma qué se leyó de cada archivo y ve los desvíos día por día contra lo relevado por la conexión.
 */
export function AuditoriaDDJJ({ franquicia }: Props) {
  const inicial = mesAnterior()
  const [anio, setAnio] = useState(inicial.anio)
  const [mes, setMes] = useState(inicial.mes)
  const [tolerancia, setTolerancia] = useState(1)
  const [archivos, setArchivos] = useState<File[]>([])
  const [arrastrando, setArrastrando] = useState(false)
  const [comparando, setComparando] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [resultado, setResultado] = useState<AuditoriaResultado | null>(null)
  const [historial, setHistorial] = useState<AuditoriaResumen[]>([])
  const [descargando, setDescargando] = useState(false)

  const cargarHistorial = useCallback(() => {
    if (!franquicia) return setHistorial([])
    auditoriaApi.listar(franquicia.id).then(setHistorial).catch(() => setHistorial([]))
  }, [franquicia])

  useEffect(() => {
    setResultado(null)
    setArchivos([])
    setError(null)
    cargarHistorial()
  }, [franquicia?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const agregar = (lista: FileList | null) => {
    if (!lista) return
    const nuevos = Array.from(lista).filter(f => EXTENSIONES.some(e => f.name.toLowerCase().endsWith(e)))
    if (nuevos.length < lista.length) setError('Solo se aceptan archivos xlsx, xls, csv y pdf')
    setArchivos(prev => [...prev, ...nuevos.filter(n => !prev.some(p => p.name === n.name && p.size === n.size))])
  }

  const comparar = async () => {
    if (!franquicia || archivos.length === 0) return
    setComparando(true)
    setError(null)
    try {
      setResultado(await auditoriaApi.comparar(franquicia.id, anio, mes, tolerancia, archivos))
      cargarHistorial()
    } catch (e: unknown) {
      const msg = (e as { response?: { data?: { message?: string } } })?.response?.data?.message
      setError(msg ?? (e instanceof Error ? e.message : 'No se pudo comparar'))
    } finally {
      setComparando(false)
    }
  }

  const verGuardada = async (id: number) => {
    setError(null)
    try {
      const r = await auditoriaApi.obtener(id)
      setResultado(r)
      setAnio(r.informe.anio)
      setMes(r.informe.mes)
    } catch {
      setError('No se pudo abrir la auditoría')
    }
  }

  const descargar = async () => {
    if (!resultado) return
    setDescargando(true)
    try {
      await auditoriaApi.descargarExcel(resultado.id)
    } catch {
      setError('No se pudo bajar el Excel')
    } finally {
      setDescargando(false)
    }
  }

  if (!franquicia) {
    return (
      <Card>
        <CardContent className="p-6 text-sm text-muted-foreground">Elegí una franquicia para auditar su DDJJ.</CardContent>
      </Card>
    )
  }

  const anios = Array.from({ length: 4 }, (_, i) => new Date().getFullYear() - i)
  const mon = resultado?.franquicia.moneda ?? franquicia.moneda

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-base flex items-center gap-2">
            <Scale className="h-4 w-4" />Auditar la DDJJ de {franquicia.nombre}
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex flex-wrap items-end gap-4 text-sm">
            <label className="flex flex-col gap-1">
              <span className="font-medium">Período</span>
              <div className="flex gap-2">
                <select value={mes} onChange={e => setMes(Number(e.target.value))} className="border rounded px-2 py-1 bg-white dark:bg-gray-800 dark:border-gray-600">
                  {MESES.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}
                </select>
                <select value={anio} onChange={e => setAnio(Number(e.target.value))} className="border rounded px-2 py-1 bg-white dark:bg-gray-800 dark:border-gray-600">
                  {anios.map(a => <option key={a} value={a}>{a}</option>)}
                </select>
              </div>
            </label>
            <label className="flex flex-col gap-1">
              <span className="font-medium">Tolerancia por día</span>
              <div className="flex items-center gap-1">
                ±<input type="number" min={0} max={50} step={0.5} value={tolerancia}
                  onChange={e => setTolerancia(Math.max(0, Number(e.target.value) || 0))}
                  className="w-20 border rounded px-2 py-1 bg-white dark:bg-gray-800 dark:border-gray-600" /> %
              </div>
            </label>
          </div>

          <div
            onDragOver={e => { e.preventDefault(); setArrastrando(true) }}
            onDragLeave={() => setArrastrando(false)}
            onDrop={e => { e.preventDefault(); setArrastrando(false); agregar(e.dataTransfer.files) }}
            className={`rounded-lg border-2 border-dashed p-5 text-center text-sm ${arrastrando ? 'border-cabrera-burgundy bg-cabrera-burgundy/5' : 'border-gray-300 dark:border-gray-600'}`}
          >
            <FileUp className="mx-auto h-6 w-6 text-muted-foreground mb-1" />
            <p>Arrastrá los archivos de la DDJJ del mes (xlsx, xls, csv o pdf) o{' '}
              <label className="underline cursor-pointer text-cabrera-burgundy dark:text-cabrera-gold">
                elegilos
                <input type="file" multiple accept={EXTENSIONES.join(',')} className="hidden" onChange={e => { agregar(e.target.files); e.target.value = '' }} />
              </label>.
            </p>
            <p className="text-xs text-muted-foreground mt-1">Si la franquicia manda varios archivos (por ejemplo, dos puntos de venta), se suman por día.</p>
          </div>

          {archivos.length > 0 && (
            <ul className="text-sm space-y-1">
              {archivos.map(a => (
                <li key={a.name + a.size} className="flex items-center gap-2">
                  <span className="font-mono text-xs">{a.name}</span>
                  <span className="text-xs text-muted-foreground">{nf(a.size / 1024, 0)} KB</span>
                  <button type="button" onClick={() => setArchivos(p => p.filter(x => x !== a))} className="p-0.5 rounded hover:bg-gray-200 dark:hover:bg-gray-700" aria-label="Quitar">
                    <X className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}

          {error && <p className="text-sm text-red-700 dark:text-red-400">{error}</p>}

          <div className="flex items-center gap-2">
            <button type="button" onClick={comparar} disabled={comparando || archivos.length === 0}
              className="inline-flex items-center gap-2 rounded-md bg-cabrera-burgundy px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
              {comparando ? <Loader2 className="h-4 w-4 animate-spin" /> : <Scale className="h-4 w-4" />}
              Comparar
            </button>
            {resultado && (
              <button type="button" onClick={descargar} disabled={descargando}
                className="inline-flex items-center gap-2 rounded-md border px-4 py-2 text-sm font-medium dark:border-gray-600 disabled:opacity-50">
                {descargando ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />}
                Descargar Excel
              </button>
            )}
          </div>
        </CardContent>
      </Card>

      {resultado && <Resultado r={resultado} moneda={mon} />}

      {historial.length > 0 && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-base flex items-center gap-2"><History className="h-4 w-4" />Auditorías guardadas</CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full text-[13px]">
              <thead className="text-left text-muted-foreground">
                <tr><th className="py-1 pr-3">Período</th><th className="pr-3 text-right">Declarado</th><th className="pr-3 text-right">Relevado</th>
                  <th className="pr-3 text-right">Días con desvío</th><th className="pr-3">Quién</th><th className="pr-3">Cuándo</th><th /></tr>
              </thead>
              <tbody>
                {historial.map(h => (
                  <tr key={h.id} className="border-t dark:border-gray-700">
                    <td className="py-1 pr-3">{MESES[h.mes - 1]} {h.anio}</td>
                    <td className="pr-3 text-right tabular-nums">{nf(h.total_declarado_local)}</td>
                    <td className="pr-3 text-right tabular-nums">{nf(h.total_relevado_local)}</td>
                    <td className="pr-3 text-right tabular-nums">{h.dias_desvio}</td>
                    <td className="pr-3">{h.usuario ?? '—'}</td>
                    <td className="pr-3">{new Date(h.fecha_creacion + (h.fecha_creacion.endsWith('Z') ? '' : 'Z')).toLocaleString('es-AR')}</td>
                    <td><button type="button" onClick={() => verGuardada(h.id)} className="text-xs underline">Ver</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  )
}

function Resultado({ r, moneda }: { r: AuditoriaResultado; moneda: string | null }) {
  const t = r.informe.totales
  const conTickets = r.informe.dias.some(d => d.tickets_declarados != null)
  return (
    <>
      <Card>
        <CardHeader className="pb-2"><CardTitle className="text-base">Qué se leyó de cada archivo</CardTitle></CardHeader>
        <CardContent className="space-y-2">
          {r.archivos.map(a => <ArchivoFila key={a.archivo} a={a} />)}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-base">Informe de desvíos – {MESES[r.informe.mes - 1]} {r.informe.anio}</CardTitle>
          <p className="text-xs text-muted-foreground">Base: {r.base_relevado} Tolerancia ±{nf(r.informe.tolerancia_pct, 1)} % por día.</p>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="overflow-x-auto">
            <table className="text-sm">
              <thead className="text-muted-foreground">
                <tr><th /><th className="px-3 text-right">Declarado</th><th className="px-3 text-right">Relevado</th><th className="px-3 text-right">Diferencia</th><th className="px-3 text-right">%</th></tr>
              </thead>
              <tbody className="tabular-nums">
                <tr><td className="pr-3 font-medium">{moneda}</td><td className="px-3 text-right">{nf(t.declarado_local)}</td><td className="px-3 text-right">{nf(t.relevado_local)}</td>
                  <td className={`px-3 text-right font-semibold ${t.diferencia_local < 0 ? 'text-red-700 dark:text-red-400' : ''}`}>{nf(t.diferencia_local)}</td><td className="px-3 text-right">{pct(t.dif_pct)}</td></tr>
                {moneda !== 'USD' && (
                  <tr><td className="pr-3 font-medium">USD</td><td className="px-3 text-right">{nf(t.declarado_usd)}</td><td className="px-3 text-right">{nf(t.relevado_usd)}</td>
                    <td className="px-3 text-right font-semibold">{nf(t.diferencia_usd)}</td><td /></tr>
                )}
              </tbody>
            </table>
          </div>
          {!r.informe.solo_mensual && (
            <div className="flex flex-wrap gap-4 text-sm">
              <span className="inline-flex items-center gap-1"><CheckCircle2 className="h-4 w-4 text-green-600" />{t.dias_ok} días OK</span>
              <span className="inline-flex items-center gap-1"><XCircle className="h-4 w-4 text-red-600" />{t.dias_desvio} con desvío</span>
              <span className="inline-flex items-center gap-1"><CircleDashed className="h-4 w-4 text-amber-600" />{t.dias_sin_relevado} sin dato relevado · {t.dias_sin_declarado} sin dato declarado</span>
              {t.tickets_declarados != null && <span>Tickets: declarados {nf(t.tickets_declarados, 0)} · relevados {nf(t.tickets_relevados, 0)}</span>}
            </div>
          )}
          {r.informe.observaciones.length > 0 && (
            <ul className="text-sm list-disc pl-5 text-amber-900 dark:text-amber-300">
              {r.informe.observaciones.map(o => <li key={o}>{o}</li>)}
            </ul>
          )}

          {!r.informe.solo_mensual && (
            <div className="overflow-x-auto rounded-lg border dark:border-gray-700">
              <table className="w-full text-[13px]">
                <thead className="bg-muted/50 text-left">
                  <tr>
                    <th className="px-2 py-2">Fecha</th>
                    <th className="px-2 py-2 text-right">Declarado</th><th className="px-2 py-2 text-right">Relevado</th>
                    <th className="px-2 py-2 text-right">Diferencia</th><th className="px-2 py-2 text-right">Dif. %</th>
                    {moneda !== 'USD' && <><th className="px-2 py-2 text-right">Declarado USD</th><th className="px-2 py-2 text-right">Relevado USD</th><th className="px-2 py-2 text-right">Dif. USD</th></>}
                    {conTickets && <><th className="px-2 py-2 text-right">Tickets decl.</th><th className="px-2 py-2 text-right">Tickets rel.</th></>}
                    <th className="px-2 py-2">Estado</th><th className="px-2 py-2">Observación</th>
                  </tr>
                </thead>
                <tbody className="tabular-nums">
                  {r.informe.dias.map(d => <FilaDia key={d.fecha} d={d} usd={moneda !== 'USD'} tickets={conTickets} />)}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </>
  )
}

function FilaDia({ d, usd, tickets }: { d: AuditoriaDia; usd: boolean; tickets: boolean }) {
  return (
    <tr className="border-t dark:border-gray-700 align-top">
      <td className="px-2 py-1 whitespace-nowrap">{fechaCorta(d.fecha)}</td>
      <td className="px-2 py-1 text-right">{nf(d.declarado_local)}</td>
      <td className="px-2 py-1 text-right">{nf(d.relevado_local)}</td>
      <td className={`px-2 py-1 text-right ${d.estado === 'DESVIO' ? 'font-semibold text-red-700 dark:text-red-400' : ''}`}>{nf(d.diferencia_local)}</td>
      <td className="px-2 py-1 text-right">{pct(d.dif_pct)}</td>
      {usd && <><td className="px-2 py-1 text-right">{nf(d.declarado_usd)}</td><td className="px-2 py-1 text-right">{nf(d.relevado_usd)}</td><td className="px-2 py-1 text-right">{nf(d.diferencia_usd)}</td></>}
      {tickets && <><td className="px-2 py-1 text-right">{d.tickets_declarados ?? '—'}</td><td className="px-2 py-1 text-right">{d.tickets_relevados ?? '—'}</td></>}
      <td className="px-2 py-1"><ChipDia estado={d.estado} /></td>
      <td className="px-2 py-1 text-xs">{d.observacion ?? ''}</td>
    </tr>
  )
}

function ArchivoFila({ a }: { a: ArchivoLeido }) {
  const ok = a.estado === 'OK'
  return (
    <div className={`rounded-lg border p-3 text-sm ${ok ? 'dark:border-gray-700' : 'border-red-200 bg-red-50 dark:bg-red-950/30 dark:border-red-900'}`}>
      <div className="flex flex-wrap items-center gap-2">
        {ok ? <CheckCircle2 className="h-4 w-4 text-green-600" /> : <AlertTriangle className="h-4 w-4 text-red-600" />}
        <span className="font-mono text-xs">{a.archivo}</span>
        {a.formato && <span className="text-xs text-muted-foreground">· {a.formato}</span>}
      </div>
      {ok ? (
        <div className="mt-1 grid gap-x-6 gap-y-0.5 text-xs sm:grid-cols-2">
          <span>Hojas / páginas: {a.hojas.join(', ') || '—'}</span>
          <span>{a.solo_mensual ? 'Solo total mensual' : `Del ${fechaCorta(a.desde ?? '')} al ${fechaCorta(a.hasta ?? '')} · ${a.dias_leidos} días`}</span>
          <span>Total leído: <b className="tabular-nums">{nf(a.total)}</b> {a.moneda ?? ''}</span>
          <span>Montos en el archivo: {a.impuestos_incluidos_origen === true ? 'con impuestos' : a.impuestos_incluidos_origen === false ? 'sin impuestos' : 'no se sabe si incluyen impuestos'}</span>
        </div>
      ) : (
        <p className="mt-1 text-xs text-red-800 dark:text-red-300">{a.mensaje}</p>
      )}
      {a.notas.length > 0 && <p className="mt-1 text-xs text-muted-foreground">{a.notas.join(' ')}</p>}
      {a.advertencias.length > 0 && (
        <ul className="mt-1 list-disc pl-5 text-xs text-amber-800 dark:text-amber-300">{a.advertencias.map(x => <li key={x}>{x}</li>)}</ul>
      )}
    </div>
  )
}
