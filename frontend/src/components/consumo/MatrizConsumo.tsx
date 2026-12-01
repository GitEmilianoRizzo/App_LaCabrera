import { Fragment, useEffect, useMemo, useState } from 'react'
import { ChevronDown, ChevronRight, Loader2 } from 'lucide-react'
import { acumularPorFranquicia, colorSecuencial, esControl, formatoExacto, valorMetrica, nombreCorto, NC, U, EQ, KG, USD, ARS, CANT, type AcumZona, type Metrica, type Modelo } from '@/lib/consumo'
import { consumoApi } from '@/services/api'
import type { ConsumoPlato } from '@/types/consumo'

interface Props {
  modelo: Modelo
  acum: AcumZona[]
  metrica: Metrica
  oscuro: boolean
  /** Índices de fecha [desde, hasta] que se están mirando (los mismos de `acum`) */
  rango: [number, number]
}

type Nivel = 'rubro' | 'producto'
/** Cómo se abre un país: por franquicia o por plato concreto (nombre del POS) */
type Apertura = 'franquicia' | 'plato'
const PLATOS_VISIBLES = 25

const AYUDA_CONTROL: Record<string, string> = {
  'SIN CLASIFICAR': 'Ítems cuyo nombre no se reconoce (p. ej. POS que informan códigos): se muestran para que el total cierre',
  'NO PRODUCTO': 'Propinas, eventos, ajustes e instrucciones de cocina que vienen como ítems del ticket',
  'AJUSTE A TICKETS': 'Diferencia entre las líneas y el neto de los tickets: días sin detalle de productos y redondeos',
}

interface Columna { key: string; titulo: string; prods: number[]; control?: boolean }

// Une los acumulados de varias zonas (fila de país).
function unir(as: AcumZona[]): AcumZona {
  const prod = new Float64Array(as[0]?.prod.length ?? 0)
  const r: AcumZona = { cubiertos: 0, tickets: 0, ventaUsd: 0, ventaArs: 0, dias: new Set(), franquicias: new Set(), prod }
  for (const a of as) {
    r.cubiertos += a.cubiertos; r.tickets += a.tickets; r.ventaUsd += a.ventaUsd; r.ventaArs += a.ventaArs
    a.dias.forEach(d => r.dias.add(d)); a.franquicias.forEach(f => r.franquicias.add(f))
    for (let i = 0; i < prod.length; i++) prod[i] += a.prod[i]
  }
  return r
}

// Un plato como acumulado: solo tiene valor en su producto canónico. Los cubiertos son los del país, así
// "cada 100 cubiertos" da las porciones de ese plato cada 100 cubiertos del país.
function acumDePlato(p: ConsumoPlato, prodIdx: number, nProd: number, cubiertosPais: number): AcumZona {
  const prod = new Float64Array(nProd * NC)
  const o = prodIdx * NC
  prod[o + U] = p.unidades; prod[o + EQ] = p.equivalentes; prod[o + KG] = p.kg
  prod[o + USD] = p.usd; prod[o + ARS] = p.ars; prod[o + CANT] = p.cantidad
  return { cubiertos: cubiertosPais, tickets: 0, ventaUsd: p.usd, ventaArs: p.ars, dias: new Set(), franquicias: new Set(), prod }
}

export function MatrizConsumo({ modelo, acum, metrica, oscuro, rango }: Props) {
  const [nivel, setNivel] = useState<Nivel>('rubro')
  const [pctFila, setPctFila] = useState(false)
  const [abiertos, setAbiertos] = useState<Set<string>>(new Set())
  const [apertura, setApertura] = useState<Apertura>('franquicia')
  const [platos, setPlatos] = useState<Record<string, ConsumoPlato[] | 'cargando' | 'error'>>({})
  const P = modelo.data.productos
  const [i0, i1] = rango
  const acumFr = useMemo(() => acumularPorFranquicia(modelo, i0, i1), [modelo, i0, i1])
  const idxProducto = useMemo(() => new Map(P.map((p, i) => [`${p.rubro}|${p.producto}`, i])), [P])
  // Al cambiar el período, los platos ya bajados dejan de valer
  useEffect(() => setPlatos({}), [i0, i1])

  const columnas: Columna[] = useMemo(() => {
    const total = unir(acum)
    // Peso para ordenar: si la métrica es por cubierto, se ordena por porciones; si las columnas no tienen USD, por cantidad.
    const peso = (prods: number[]) => valorMetrica(total, prods, metrica === 'por100' ? 'unidades' : metrica) || valorMetrica(total, prods, 'cantidad')
    const titulo = (r: string) => r.charAt(0) + r.slice(1).toLowerCase()
    const porRubro = (r: string) => P.flatMap((p, i) => (p.rubro === r ? [i] : []))
    // Rubros de control al final y siempre visibles: así la suma de columnas da el total (auditable).
    const control: Columna[] = ['SIN CLASIFICAR', 'NO PRODUCTO', 'AJUSTE A TICKETS']
      .map(r => ({ key: r, titulo: titulo(r), prods: porRubro(r), control: true }))
      .filter(c => c.prods.length > 0 && peso(c.prods) !== 0)
    const ordenar = (cs: Columna[]) => cs.filter(c => peso(c.prods) !== 0).sort((a, b) => peso(b.prods) - peso(a.prods))
    if (nivel === 'rubro') {
      const rubros = [...new Set(P.map(p => p.rubro))].filter(r => !esControl(r))
      return [...ordenar(rubros.map(r => ({ key: r, titulo: titulo(r), prods: porRubro(r) }))), ...control]
    }
    const prods = ordenar(P.flatMap((p, i) => (esControl(p.rubro) ? [] : [{ key: String(i), titulo: nombreCorto(p.producto), prods: [i] }])))
    const resto = prods.slice(20).flatMap(c => c.prods)
    return [...prods.slice(0, 20), ...(resto.length ? [{ key: 'resto', titulo: `Resto (${resto.length} productos)`, prods: resto }] : []), ...control]
  }, [P, acum, metrica, nivel])

  const filas = useMemo(() => {
    const porPais = new Map<string, number[]>()
    modelo.zonas.forEach((z, i) => { if (acum[i] && (acum[i].ventaUsd > 0 || acum[i].prod.some(v => v))) porPais.set(z.pais.nombre, [...(porPais.get(z.pais.nombre) ?? []), i]) })
    return [...porPais].map(([pais, zs]) => {
      const zonasSet = new Set(zs)
      const frs = modelo.data.franquicias.flatMap((f, fi) => (zonasSet.has(modelo.zonaDeFr[fi]) && acumFr[fi] && (acumFr[fi].ventaUsd > 0 || acumFr[fi].prod.some(v => v))
        ? [{ id: f.id, nombre: f.nombre, a: acumFr[fi] }] : []))
        .sort((x, y) => y.a.ventaUsd - x.a.ventaUsd)
      return { pais, a: unir(zs.map(i => acum[i])), frs }
    }).sort((x, y) => y.a.ventaUsd - x.a.ventaUsd)
  }, [modelo, acum, acumFr])

  const clavePlatos = (pais: string) => `${pais}|${i0}|${i1}`
  const cargarPlatos = (pais: string, ids: number[]) => {
    const k = clavePlatos(pais)
    if (platos[k] && platos[k] !== 'error') return
    setPlatos(s => ({ ...s, [k]: 'cargando' }))
    const f = modelo.data.fechas
    consumoApi.getConsumoPlatos({ fechaDesde: f[Math.max(0, i0)], fechaHasta: f[Math.min(f.length - 1, i1)], franquiciaIds: ids })
      .then(r => setPlatos(s => ({ ...s, [k]: r.platos })))
      .catch(() => setPlatos(s => ({ ...s, [k]: 'error' })))
  }
  const abrir = (pais: string, ids: number[]) => {
    const abierto = abiertos.has(pais)
    setAbiertos(s => { const n = new Set(s); if (abierto) n.delete(pais); else n.add(pais); return n })
    if (!abierto && apertura === 'plato') cargarPlatos(pais, ids)
  }
  // Si se cambia a "Plato" con países ya abiertos, se bajan sus platos
  useEffect(() => {
    if (apertura !== 'plato') return
    filas.filter(f => abiertos.has(f.pais)).forEach(f => cargarPlatos(f.pais, f.frs.map(x => x.id)))
  }, [apertura, abiertos, i0, i1]) // eslint-disable-line react-hooks/exhaustive-deps

  const todosProds = columnas.flatMap(c => c.prods)
  const celda = (a: AcumZona, prods: number[], base?: AcumZona) => {
    const v = valorMetrica(a, prods, metrica)
    if (!pctFila || metrica === 'por100') return v
    const t = valorMetrica(base ?? a, todosProds, metrica)
    return t > 0 ? (v / t) * 100 : 0
  }
  const max = Math.max(1e-9, ...filas.flatMap(f => columnas.filter(c => !c.control).map(c => celda(f.a, c.prods))))
  const fmt = (v: number) => (pctFila && metrica !== 'por100' ? `${v.toLocaleString('es-AR', { maximumFractionDigits: 1 })} %` : formatoExacto(v, metrica))
  const fondo = (v: number) => (v > 0 ? colorSecuencial(Math.sqrt(v / max) * 0.85, oscuro) : 'transparent')
  const tinta = (v: number) => (v > 0 ? (Math.sqrt(v / max) * 0.85 > 0.5 ? '#ffffff' : '#0b0b0b') : undefined)

  const Fila = ({ nombre, a, nivelFila, onToggle, abierto, base, ayuda }: { nombre: string; a: AcumZona; nivelFila: 0 | 1; onToggle?: () => void; abierto?: boolean; base?: AcumZona; ayuda?: string }) => (
    <tr className={nivelFila === 0 ? 'border-t dark:border-gray-700' : 'text-[12px]'}>
      <th scope="row" title={ayuda} className={`sticky left-0 z-[1] bg-card text-left font-medium px-3 py-1.5 whitespace-nowrap ${nivelFila ? 'pl-8 font-normal text-muted-foreground max-w-[280px] overflow-hidden text-ellipsis' : ''}`}>
        {onToggle ? (
          <button onClick={onToggle} className="flex items-center gap-1 hover:text-cabrera-burgundy dark:hover:text-cabrera-gold">
            {abierto ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}{nombre}
          </button>
        ) : nombre}
      </th>
      {columnas.map(c => {
        const v = celda(a, c.prods, base)
        return (
          <td key={c.key} className="px-2 py-1.5 text-right tabular-nums whitespace-nowrap border-l border-white dark:border-[#1a1a19]"
              style={c.control ? undefined : { background: fondo(v), color: tinta(v) }} title={`${nombre} · ${c.titulo}: ${fmt(v)}`}>
            {v !== 0 ? fmt(v) : '·'}
          </td>
        )
      })}
      <td className="sticky right-0 z-[1] bg-card px-3 py-1.5 text-right tabular-nums font-semibold whitespace-nowrap border-l-2 dark:border-gray-600 shadow-[-4px_0_6px_-4px_rgba(0,0,0,0.15)]">
        {pctFila && metrica !== 'por100' ? fmt(celda(a, todosProds, base)) : formatoExacto(valorMetrica(a, todosProds, metrica), metrica)}
      </td>
    </tr>
  )

  const FilasPlatos = ({ pais, a, nFr }: { pais: string; a: AcumZona; nFr: number }) => {
    const estado = platos[clavePlatos(pais)]
    const columnasCount = columnas.length + 2
    if (estado === undefined || estado === 'cargando')
      return <tr><td colSpan={columnasCount} className="pl-8 py-2 text-xs text-muted-foreground"><Loader2 className="inline h-3.5 w-3.5 animate-spin mr-1" />Cargando platos…</td></tr>
    if (estado === 'error')
      return <tr><td colSpan={columnasCount} className="pl-8 py-2 text-xs text-red-700 dark:text-red-400">No se pudieron cargar los platos. Cerrá y abrí el país para reintentar.</td></tr>
    const filasP = estado.flatMap(p => {
      const pi = idxProducto.get(`${p.rubro}|${p.producto}`)
      return pi === undefined ? [] : [{ p, a: acumDePlato(p, pi, modelo.nProd, a.cubiertos) }]
    }).map(x => ({ ...x, v: valorMetrica(x.a, todosProds, metrica) }))
      .filter(x => x.v !== 0)
      .sort((x, y) => Math.abs(y.v) - Math.abs(x.v))
    const visibles = filasP.slice(0, PLATOS_VISIBLES)
    const resto = filasP.slice(PLATOS_VISIBLES)
    return (
      <>
        {visibles.map(x => (
          <Fila key={`${x.p.nombre}|${x.p.producto}`} nombre={x.p.nombre} a={x.a} nivelFila={1} base={a}
                ayuda={`${x.p.nombre} → ${x.p.producto} (${x.p.rubro.toLowerCase()})${nFr > 1 ? ` · en ${x.p.franquicias} de ${nFr} franquicias` : ''}`} />
        ))}
        {resto.length > 0 && (
          <Fila nombre={`Resto (${resto.length} platos)`} a={{ ...unir(resto.map(x => x.a)), cubiertos: a.cubiertos }} nivelFila={1} base={a}
                ayuda="Platos con menos valor en la métrica elegida, sumados" />
        )}
      </>
    )
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <div className="flex rounded-lg border dark:border-gray-600 overflow-hidden">
          {(['rubro', 'producto'] as Nivel[]).map(n => (
            <button key={n} onClick={() => setNivel(n)}
                    className={`px-3 py-1 ${nivel === n ? 'bg-cabrera-burgundy text-white' : 'hover:bg-gray-100 dark:hover:bg-gray-700'}`}>
              {n === 'rubro' ? 'Rubros' : 'Productos (top 20)'}
            </button>
          ))}
        </div>
        {metrica !== 'por100' && (
          <label className="flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={pctFila} onChange={e => setPctFila(e.target.checked)} className="accent-cabrera-burgundy" />
            % del país (mix)
          </label>
        )}
        <div className="flex items-center gap-2">
          <span className="text-xs text-muted-foreground">Abrir país por</span>
          <div className="flex rounded-lg border dark:border-gray-600 overflow-hidden text-xs">
            {(['franquicia', 'plato'] as Apertura[]).map(x => (
              <button key={x} onClick={() => setApertura(x)}
                      className={`px-2.5 py-1 ${apertura === x ? 'bg-cabrera-burgundy text-white' : 'hover:bg-gray-100 dark:hover:bg-gray-700'}`}>
                {x === 'franquicia' ? 'Franquicia' : 'Plato'}
              </button>
            ))}
          </div>
          <span className="text-xs text-muted-foreground">
            {apertura === 'plato' ? 'Click en un país: platos tal cual los nombra el POS, en la columna de su producto.' : 'Click en un país para ver sus franquicias.'}
          </span>
        </div>
      </div>
      <div className="overflow-x-auto rounded-lg border dark:border-gray-700">
        <table className="w-full text-[13px]">
          <thead>
            <tr className="bg-muted/50">
              <th className="sticky left-0 z-[1] bg-muted text-left px-3 py-2 font-semibold">País / {apertura === 'plato' ? 'plato' : 'franquicia'}</th>
              {columnas.map(c => <th key={c.key} title={c.control ? AYUDA_CONTROL[c.key] : undefined} className={`px-2 py-2 font-semibold text-right align-bottom min-w-[84px] leading-tight ${c.control ? 'italic text-muted-foreground' : ''}`}>{c.titulo}</th>)}
              <th className="sticky right-0 z-[1] bg-muted px-3 py-2 font-semibold text-right border-l-2 dark:border-gray-600">Total</th>
            </tr>
          </thead>
          <tbody>
            {filas.map(f => (
              <Fragment key={f.pais}>
                <Fila nombre={f.pais} a={f.a} nivelFila={0} abierto={abiertos.has(f.pais)}
                      onToggle={f.frs.length > 0 ? () => abrir(f.pais, f.frs.map(x => x.id)) : undefined} />
                {abiertos.has(f.pais) && apertura === 'franquicia' && f.frs.map(fr => <Fila key={fr.id} nombre={fr.nombre} a={fr.a} nivelFila={1} base={f.a} />)}
                {abiertos.has(f.pais) && apertura === 'plato' && <FilasPlatos pais={f.pais} a={f.a} nFr={f.frs.length} />}
              </Fragment>
            ))}
            {filas.length > 1 && <Fila nombre="Total red" a={unir(filas.map(f => f.a))} nivelFila={0} />}
          </tbody>
        </table>
      </div>
    </div>
  )
}
