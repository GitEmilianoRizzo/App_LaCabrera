import { Fragment, useEffect, useMemo, useState } from 'react'
import { ChevronDown, ChevronRight, Loader2 } from 'lucide-react'
import { acumularPorFranquicia, colorSecuencial, esControl, nombreCorto, sumar, NC, U, EQ, KG, USD, ARS, CANT, type AcumZona, type Modelo } from '@/lib/consumo'
import { consumoApi } from '@/services/api'
import type { ConsumoPlato } from '@/types/consumo'

/** Lo que se mide en la matriz. */
export type MetricaMatriz = 'vendidas' | 'cubiertos' | 'usd' | 'usdCub' | 'unidCub'
export const METRICAS_MATRIZ: { key: MetricaMatriz; etiqueta: string; ayuda: string }[] = [
  { key: 'vendidas', etiqueta: 'Cantidad', ayuda: 'Unidades vendidas (cobradas) de cada producto; lo sin cargo no suma' },
  { key: 'cubiertos', etiqueta: 'Cubiertos', ayuda: 'Cubiertos de la fila. En los platos: cubiertos de las mesas que pidieron ese plato' },
  { key: 'usd', etiqueta: 'USD', ayuda: 'Venta neta sin impuestos ni servicio, en USD (misma que Dashboard y Alertas)' },
  { key: 'usdCub', etiqueta: 'USD por cubierto', ayuda: 'Venta en USD dividida por los cubiertos de la fila (en los platos, por los cubiertos del país o del filtro)' },
  { key: 'unidCub', etiqueta: 'Unidades por cubierto', ayuda: 'Unidades vendidas divididas por los cubiertos de la fila (en los platos, por los cubiertos del país o del filtro)' },
]

export interface FiltrosMatriz {
  paises: Set<string> | null      // null = todos
  franquicias: Set<number> | null // ids de franquicia; null = todas
  rubros: Set<string> | null      // null = todos
}

interface Props {
  modelo: Modelo
  metrica: MetricaMatriz
  oscuro: boolean
  /** Índices de fecha [desde, hasta] del período */
  rango: [number, number]
  filtros: FiltrosMatriz
}

type Nivel = 'rubro' | 'producto'
type Agrupador = 'pais' | 'plato'
type Apertura = 'franquicia' | 'plato'
const PLATOS_POR_PAIS = 25
const PLATOS_PASO = 50

const AYUDA_CONTROL: Record<string, string> = {
  'SIN CLASIFICAR': 'Ítems cuyo nombre no se reconoce (p. ej. POS que informan códigos): se muestran para que el total cierre',
  'NO PRODUCTO': 'Propinas, eventos, ajustes e instrucciones de cocina que vienen como ítems del ticket',
  'AJUSTE A TICKETS': 'Diferencia entre las líneas y el neto de los tickets: días sin detalle de productos y redondeos',
}

interface Columna { key: string; titulo: string; prods: number[]; control?: boolean }

/** Una fila de la matriz: un acumulado y, si es un plato, sus cubiertos propios. */
interface FilaDatos { a: AcumZona; denominador: number; cubPlato?: number }

function vacio(n: number): AcumZona {
  return { cubiertos: 0, tickets: 0, ventaUsd: 0, ventaArs: 0, dias: new Set(), franquicias: new Set(), prod: new Float64Array(n * NC) }
}

function unir(as: AcumZona[], n: number): AcumZona {
  const r = vacio(n)
  for (const a of as) {
    r.cubiertos += a.cubiertos; r.tickets += a.tickets; r.ventaUsd += a.ventaUsd; r.ventaArs += a.ventaArs
    a.dias.forEach(d => r.dias.add(d)); a.franquicias.forEach(f => r.franquicias.add(f))
    for (let i = 0; i < r.prod.length; i++) r.prod[i] += a.prod[i]
  }
  return r
}

// Un plato como acumulado: solo tiene valor en su producto canónico.
function acumDePlato(p: ConsumoPlato, prodIdx: number, nProd: number): AcumZona {
  const a = vacio(nProd)
  const o = prodIdx * NC
  a.prod[o + U] = p.unidades; a.prod[o + EQ] = p.equivalentes; a.prod[o + KG] = p.kg
  a.prod[o + USD] = p.usd; a.prod[o + ARS] = p.ars; a.prod[o + CANT] = p.cantidad
  a.ventaUsd = p.usd; a.ventaArs = p.ars
  return a
}

function valor(f: FiltroValor): number {
  const { fila, prods, metrica } = f
  const usd = sumar(fila.a, prods, USD), u = sumar(fila.a, prods, U)
  switch (metrica) {
    case 'vendidas': return u
    case 'usd': return usd
    case 'usdCub': return fila.denominador > 0 ? usd / fila.denominador : 0
    case 'unidCub': return fila.denominador > 0 ? u / fila.denominador : 0
    case 'cubiertos':
      // Un plato: sus cubiertos en la columna donde tiene venta. País o franquicia: solo en el total.
      if (fila.cubPlato !== undefined) return u !== 0 || usd !== 0 ? fila.cubPlato : 0
      return f.esTotal ? fila.a.cubiertos : 0
  }
}
interface FiltroValor { fila: FilaDatos; prods: number[]; metrica: MetricaMatriz; esTotal?: boolean }

function formato(v: number, m: MetricaMatriz): string {
  const nf = (d: number) => v.toLocaleString('es-AR', { maximumFractionDigits: d, minimumFractionDigits: 0 })
  if (m === 'usdCub') return nf(2)
  if (m === 'unidCub') return nf(3)
  return nf(0)
}

export function MatrizConsumo({ modelo, metrica, oscuro, rango, filtros }: Props) {
  const [nivel, setNivel] = useState<Nivel>('rubro')
  const [agrupador, setAgrupador] = useState<Agrupador>('pais')
  const [apertura, setApertura] = useState<Apertura>('franquicia')
  const [pctFila, setPctFila] = useState(false)
  const [abiertos, setAbiertos] = useState<Set<string>>(new Set())
  const [platos, setPlatos] = useState<Record<string, { platos: ConsumoPlato[]; cubiertos: number } | 'cargando' | 'error'>>({})
  const [limitePlatos, setLimitePlatos] = useState(PLATOS_PASO)
  const P = modelo.data.productos
  const nP = modelo.nProd
  const [i0, i1] = rango
  const acumFr = useMemo(() => acumularPorFranquicia(modelo, i0, i1), [modelo, i0, i1])
  const idxProducto = useMemo(() => new Map(P.map((p, i) => [`${p.rubro}|${p.producto}`, i])), [P])
  useEffect(() => { setPlatos({}); setLimitePlatos(PLATOS_PASO) }, [i0, i1])
  const pctPermitido = metrica === 'usd' || metrica === 'vendidas'
  const conPct = pctFila && pctPermitido

  const rubroVisible = (r: string) => (filtros.rubros ? filtros.rubros.has(r) : true)

  // Franquicias dentro del filtro, agrupadas por país
  const paises = useMemo(() => {
    const porPais = new Map<string, { id: number; nombre: string; a: AcumZona }[]>()
    modelo.data.franquicias.forEach((f, fi) => {
      const z = modelo.zonaDeFr[fi]
      if (z < 0) return
      const pais = modelo.zonas[z].pais.nombre
      if (filtros.paises && !filtros.paises.has(pais)) return
      if (filtros.franquicias && !filtros.franquicias.has(f.id)) return
      const a = acumFr[fi]
      if (!a || (a.ventaUsd <= 0 && !a.prod.some(v => v))) return
      porPais.set(pais, [...(porPais.get(pais) ?? []), { id: f.id, nombre: f.nombre, a }])
    })
    return [...porPais].map(([pais, frs]) => ({ pais, frs: frs.sort((x, y) => y.a.ventaUsd - x.a.ventaUsd), a: unir(frs.map(x => x.a), nP) }))
      .sort((x, y) => y.a.ventaUsd - x.a.ventaUsd)
  }, [modelo, acumFr, filtros, nP])
  const total = useMemo(() => unir(paises.map(p => p.a), nP), [paises, nP])
  const idsFiltro = useMemo(() => paises.flatMap(p => p.frs.map(f => f.id)), [paises])

  const columnas: Columna[] = useMemo(() => {
    const peso = (prods: number[]) => sumar(total, prods, USD) || sumar(total, prods, U)
    const titulo = (r: string) => r.charAt(0) + r.slice(1).toLowerCase()
    const porRubro = (r: string) => P.flatMap((p, i) => (p.rubro === r ? [i] : []))
    const control: Columna[] = filtros.rubros ? [] : ['SIN CLASIFICAR', 'NO PRODUCTO', 'AJUSTE A TICKETS']
      .map(r => ({ key: r, titulo: titulo(r), prods: porRubro(r), control: true }))
      .filter(c => c.prods.length > 0 && peso(c.prods) !== 0)
    const ordenar = (cs: Columna[]) => cs.filter(c => peso(c.prods) !== 0).sort((a, b) => peso(b.prods) - peso(a.prods))
    if (nivel === 'rubro') {
      const rubros = [...new Set(P.map(p => p.rubro))].filter(r => !esControl(r) && rubroVisible(r))
      return [...ordenar(rubros.map(r => ({ key: r, titulo: titulo(r), prods: porRubro(r) }))), ...control]
    }
    const prods = ordenar(P.flatMap((p, i) => (esControl(p.rubro) || !rubroVisible(p.rubro) ? [] : [{ key: String(i), titulo: nombreCorto(p.producto), prods: [i] }])))
    const resto = prods.slice(20).flatMap(c => c.prods)
    return [...prods.slice(0, 20), ...(resto.length ? [{ key: 'resto', titulo: `Resto (${resto.length} productos)`, prods: resto }] : []), ...control]
  }, [P, total, nivel, filtros.rubros]) // eslint-disable-line react-hooks/exhaustive-deps

  const todosProds = columnas.flatMap(c => c.prods)

  // ------------------------------------------------------------------ platos (bajo demanda)
  const cargarPlatos = (clave: string, ids: number[]) => {
    if (ids.length === 0) return
    const e = platos[clave]
    if (e && e !== 'error') return
    setPlatos(s => ({ ...s, [clave]: 'cargando' }))
    const f = modelo.data.fechas
    consumoApi.getConsumoPlatos({ fechaDesde: f[Math.max(0, i0)], fechaHasta: f[Math.min(f.length - 1, i1)], franquiciaIds: ids })
      .then(r => setPlatos(s => ({ ...s, [clave]: { platos: r.platos, cubiertos: r.cubiertos_totales } })))
      .catch(() => setPlatos(s => ({ ...s, [clave]: 'error' })))
  }
  const claveIds = (ids: number[]) => [...ids].sort((a, b) => a - b).join(',')
  useEffect(() => {
    if (agrupador === 'plato') cargarPlatos(claveIds(idsFiltro), idsFiltro)
    if (agrupador === 'pais' && apertura === 'plato')
      paises.filter(p => abiertos.has(p.pais)).forEach(p => { const ids = p.frs.map(f => f.id); cargarPlatos(claveIds(ids), ids) })
  }, [agrupador, apertura, abiertos, idsFiltro, i0, i1]) // eslint-disable-line react-hooks/exhaustive-deps

  // Filas de platos de un conjunto de franquicias, con el denominador de "por cubierto" de ese conjunto
  const filasPlatos = (clave: string, denominadorRespaldo: number) => {
    const e = platos[clave]
    if (!e || e === 'cargando' || e === 'error') return e ?? 'cargando'
    const den = e.cubiertos || denominadorRespaldo
    return e.platos.flatMap(p => {
      const pi = idxProducto.get(`${p.rubro}|${p.producto}`)
      if (pi === undefined || !todosProds.includes(pi)) return []
      const fila: FilaDatos = { a: acumDePlato(p, pi, nP), denominador: den, cubPlato: p.cubiertos ?? 0 }
      return [{ p, fila, orden: valor({ fila, prods: todosProds, metrica, esTotal: true }) }]
    }).filter(x => x.orden !== 0).sort((x, y) => Math.abs(y.orden) - Math.abs(x.orden))
  }

  // ------------------------------------------------------------------ celdas y colores
  const celda = (fila: FilaDatos, prods: number[], base?: FilaDatos, esTotal = false) => {
    const v = valor({ fila, prods, metrica, esTotal })
    if (!conPct) return v
    const t = valor({ fila: base ?? fila, prods: todosProds, metrica, esTotal: true })
    return t !== 0 ? (v / t) * 100 : 0
  }
  const filasTop: FilaDatos[] = agrupador === 'pais' ? paises.map(p => ({ a: p.a, denominador: p.a.cubiertos })) : []
  const max = Math.max(1e-9, ...filasTop.flatMap(f => columnas.filter(c => !c.control).map(c => celda(f, c.prods))))
  const fmt = (v: number) => (conPct ? `${v.toLocaleString('es-AR', { maximumFractionDigits: 1 })} %` : formato(v, metrica))
  const escala = (v: number, m: number) => Math.sqrt(Math.max(0, v) / m) * 0.85
  const fondo = (v: number, m = max) => (v > 0 ? colorSecuencial(Math.min(0.85, escala(v, m)), oscuro) : 'transparent')
  const tinta = (v: number, m = max) => (v > 0 ? (escala(v, m) > 0.5 ? '#ffffff' : '#0b0b0b') : undefined)

  const Fila = ({ nombre, fila, nivelFila, onToggle, abierto, base, ayuda, maxColor }: {
    nombre: string; fila: FilaDatos; nivelFila: 0 | 1; onToggle?: () => void; abierto?: boolean; base?: FilaDatos; ayuda?: string; maxColor?: number
  }) => (
    <tr className={nivelFila === 0 ? 'border-t dark:border-gray-700' : 'text-[12px]'}>
      <th scope="row" title={ayuda ?? nombre} className={`sticky left-0 z-[1] bg-card text-left font-medium px-3 py-1.5 whitespace-nowrap max-w-[300px] overflow-hidden text-ellipsis ${nivelFila ? 'pl-8 font-normal text-muted-foreground' : ''}`}>
        {onToggle ? (
          <button onClick={onToggle} className="flex items-center gap-1 hover:text-cabrera-burgundy dark:hover:text-cabrera-gold">
            {abierto ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}{nombre}
          </button>
        ) : nombre}
      </th>
      {columnas.map(c => {
        const v = celda(fila, c.prods, base)
        return (
          <td key={c.key} className="px-2 py-1.5 text-right tabular-nums whitespace-nowrap border-l border-white dark:border-[#1a1a19]"
              style={c.control ? undefined : { background: fondo(v, maxColor), color: tinta(v, maxColor) }} title={`${nombre} · ${c.titulo}: ${fmt(v)}`}>
            {v !== 0 ? fmt(v) : '·'}
          </td>
        )
      })}
      <td className="sticky right-0 z-[1] bg-card px-3 py-1.5 text-right tabular-nums font-semibold whitespace-nowrap border-l-2 dark:border-gray-600 shadow-[-4px_0_6px_-4px_rgba(0,0,0,0.15)]">
        {fmt(celda(fila, todosProds, base, true))}
      </td>
    </tr>
  )

  const mensaje = (texto: string, error = false) => (
    <tr><td colSpan={columnas.length + 2} className={`pl-8 py-2 text-xs ${error ? 'text-red-700 dark:text-red-400' : 'text-muted-foreground'}`}>
      {!error && <Loader2 className="inline h-3.5 w-3.5 animate-spin mr-1" />}{texto}
    </td></tr>
  )

  const PlatosDePais = ({ pais, ids, base }: { pais: string; ids: number[]; base: FilaDatos }) => {
    const r = filasPlatos(claveIds(ids), base.a.cubiertos)
    if (r === 'cargando') return mensaje('Cargando platos…')
    if (r === 'error') return mensaje('No se pudieron cargar los platos. Cerrá y abrí el país para reintentar.', true)
    const visibles = r.slice(0, PLATOS_POR_PAIS), resto = r.slice(PLATOS_POR_PAIS)
    return (
      <>
        {visibles.map(x => <Fila key={`${pais}|${x.p.nombre}|${x.p.producto}`} nombre={x.p.nombre} fila={x.fila} nivelFila={1} base={base}
          ayuda={`${x.p.nombre} → ${x.p.producto} (${x.p.rubro.toLowerCase()}) · en ${x.p.franquicias} de ${ids.length} franquicias`} />)}
        {resto.length > 0 && <Fila nombre={`Resto (${resto.length} platos)`} base={base} nivelFila={1}
          fila={{ a: unir(resto.map(x => x.fila.a), nP), denominador: base.denominador, cubPlato: undefined }}
          ayuda="Tildá un rubro en el filtro o cambiá a Filas: Platos para ver todos" />}
      </>
    )
  }

  const cuerpoPlatos = () => {
    const r = filasPlatos(claveIds(idsFiltro), total.cubiertos)
    if (idsFiltro.length === 0) return mensaje('No hay franquicias con ventas en el filtro.', true)
    if (r === 'cargando') return mensaje('Cargando platos…')
    if (r === 'error') return mensaje('No se pudieron cargar los platos.', true)
    const maxP = Math.max(1e-9, ...r.slice(0, limitePlatos).map(x => celda(x.fila, todosProds, undefined, true)))
    const visibles = r.slice(0, limitePlatos), resto = r.slice(limitePlatos)
    const den = (platos[claveIds(idsFiltro)] as { cubiertos: number }).cubiertos
    return (
      <>
        {visibles.map(x => <Fila key={`${x.p.nombre}|${x.p.producto}`} nombre={x.p.nombre} fila={x.fila} nivelFila={0} maxColor={maxP}
          ayuda={`${x.p.nombre} → ${x.p.producto} (${x.p.rubro.toLowerCase()}) · en ${x.p.franquicias} franquicias · ${(x.p.cubiertos ?? 0).toLocaleString('es-AR')} cubiertos en ${(x.p.tickets ?? 0).toLocaleString('es-AR')} mesas`} />)}
        {resto.length > 0 && (
          <tr><td colSpan={columnas.length + 2} className="px-3 py-2 text-xs">
            <button onClick={() => setLimitePlatos(l => l + PLATOS_PASO)} className="underline hover:text-foreground">
              Mostrar {Math.min(PLATOS_PASO, resto.length)} platos más (quedan {resto.length})
            </button>
          </td></tr>
        )}
        <Fila nombre={`Total (${r.length} platos)`} fila={{ a: unir(r.map(x => x.fila.a), nP), denominador: den, cubPlato: undefined }} nivelFila={0}
          ayuda="Suma de todos los platos del filtro" />
      </>
    )
  }

  const seg = (activo: boolean) => `px-2.5 py-1 ${activo ? 'bg-cabrera-burgundy text-white' : 'hover:bg-gray-100 dark:hover:bg-gray-700'}`

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <div className="flex items-center gap-2">
          <span className="text-xs text-muted-foreground">Filas</span>
          <div className="flex rounded-lg border dark:border-gray-600 overflow-hidden text-xs">
            <button onClick={() => setAgrupador('pais')} className={seg(agrupador === 'pais')}>País › franquicia</button>
            <button onClick={() => setAgrupador('plato')} className={seg(agrupador === 'plato')}>Platos</button>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-muted-foreground">Columnas</span>
          <div className="flex rounded-lg border dark:border-gray-600 overflow-hidden text-xs">
            {(['rubro', 'producto'] as Nivel[]).map(n => (
              <button key={n} onClick={() => setNivel(n)} className={seg(nivel === n)}>{n === 'rubro' ? 'Rubros' : 'Productos (top 20)'}</button>
            ))}
          </div>
        </div>
        {agrupador === 'pais' && (
          <div className="flex items-center gap-2">
            <span className="text-xs text-muted-foreground">Abrir país por</span>
            <div className="flex rounded-lg border dark:border-gray-600 overflow-hidden text-xs">
              <button onClick={() => setApertura('franquicia')} className={seg(apertura === 'franquicia')}>Franquicia</button>
              <button onClick={() => setApertura('plato')} className={seg(apertura === 'plato')}>Plato</button>
            </div>
          </div>
        )}
        {pctPermitido && (
          <label className="flex items-center gap-2 cursor-pointer text-xs">
            <input type="checkbox" checked={pctFila} onChange={e => setPctFila(e.target.checked)} className="accent-cabrera-burgundy" />
            % del {agrupador === 'plato' ? 'plato' : 'país'} (mix)
          </label>
        )}
      </div>
      <p className="text-xs text-muted-foreground">
        {agrupador === 'plato'
          ? 'Cada plato tal cual lo nombra el POS, en la columna de su rubro o producto. “Por cubierto” usa los cubiertos de todo el filtro; “Cubiertos” son los de las mesas que pidieron el plato.'
          : 'Click en un país para abrirlo. “Por cubierto” usa los cubiertos de la fila; en los platos, los del país.'}
      </p>
      <div className="overflow-x-auto rounded-lg border dark:border-gray-700 max-h-[75vh] overflow-y-auto">
        <table className="w-full text-[13px]">
          <thead className="sticky top-0 z-[2]">
            <tr className="bg-muted">
              <th className="sticky left-0 z-[3] bg-muted text-left px-3 py-2 font-semibold">{agrupador === 'plato' ? 'Plato' : `País / ${apertura === 'plato' ? 'plato' : 'franquicia'}`}</th>
              {columnas.map(c => <th key={c.key} title={c.control ? AYUDA_CONTROL[c.key] : undefined} className={`px-2 py-2 font-semibold text-right align-bottom min-w-[84px] leading-tight bg-muted ${c.control ? 'italic text-muted-foreground' : ''}`}>{c.titulo}</th>)}
              <th className="sticky right-0 z-[3] bg-muted px-3 py-2 font-semibold text-right border-l-2 dark:border-gray-600">Total</th>
            </tr>
          </thead>
          <tbody>
            {agrupador === 'plato' ? cuerpoPlatos() : (
              <>
                {paises.map(p => {
                  const filaPais: FilaDatos = { a: p.a, denominador: p.a.cubiertos }
                  const ids = p.frs.map(f => f.id)
                  const abierto = abiertos.has(p.pais)
                  return (
                    <Fragment key={p.pais}>
                      <Fila nombre={p.pais} fila={filaPais} nivelFila={0} abierto={abierto}
                        onToggle={() => setAbiertos(s => { const n = new Set(s); if (n.has(p.pais)) n.delete(p.pais); else n.add(p.pais); return n })} />
                      {abierto && apertura === 'franquicia' && p.frs.map(fr => (
                        <Fila key={fr.id} nombre={fr.nombre} fila={{ a: fr.a, denominador: fr.a.cubiertos }} nivelFila={1} base={filaPais} />
                      ))}
                      {abierto && apertura === 'plato' && <PlatosDePais pais={p.pais} ids={ids} base={filaPais} />}
                    </Fragment>
                  )
                })}
                {paises.length > 1 && <Fila nombre="Total" fila={{ a: total, denominador: total.cubiertos }} nivelFila={0} />}
                {paises.length === 0 && mensaje('No hay franquicias con ventas en el filtro.', true)}
              </>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
