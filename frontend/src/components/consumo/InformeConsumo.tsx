import { Fragment, useEffect, useState } from 'react'
import { ChevronDown, ChevronRight, Lightbulb, Loader2 } from 'lucide-react'
import { esControl, iconoProducto, nombreCorto, sumar, U, USD, type AcumZona, type Informe, type Modelo } from '@/lib/consumo'
import { consumoApi } from '@/services/api'
import type { ConsumoPlato } from '@/types/consumo'

const nf = (d = 0) => new Intl.NumberFormat('es-AR', { maximumFractionDigits: d, minimumFractionDigits: d })
const pct = (x: number) => `${nf(0).format(x * 100)} %`

interface Props {
  informe: Informe
  avisos: string[]
  periodo: string
  modelo: Modelo
  acum: AcumZona[] // por zona, rango completo
}

/** Detalle de una zona: venta por rubro y los platos más vendidos (se bajan al abrir). */
function DetalleZona({ modelo, a, ids }: { modelo: Modelo; a: AcumZona; ids: number[] }) {
  const [platos, setPlatos] = useState<ConsumoPlato[] | 'cargando' | 'error' | null>(null)
  const P = modelo.data.productos
  const porRubro = new Map<string, number[]>()
  P.forEach((p, i) => { if (!esControl(p.rubro)) porRubro.set(p.rubro, [...(porRubro.get(p.rubro) ?? []), i]) })
  const ventaClasif = [...porRubro.values()].reduce((s, ps) => s + sumar(a, ps, USD), 0)
  const rubros = [...porRubro].map(([r, ps]) => ({ r, usd: sumar(a, ps, USD), u: sumar(a, ps, U) }))
    .filter(x => x.usd > 0).sort((x, y) => y.usd - x.usd)
  const claveIds = ids.join(',')
  useEffect(() => {
    if (!ids.length) return
    let vigente = true
    setPlatos('cargando')
    const f = modelo.data.fechas
    consumoApi.getConsumoPlatos({ fechaDesde: f[0], fechaHasta: f[f.length - 1], franquiciaIds: ids })
      .then(r => { if (vigente) setPlatos(r.platos.filter(p => !esControl(p.rubro)).slice(0, 15)) })
      .catch(() => { if (vigente) setPlatos('error') })
    return () => { vigente = false }
  }, [claveIds, modelo]) // eslint-disable-line react-hooks/exhaustive-deps
  const cub = a.cubiertos
  return (
    <div className="grid gap-4 lg:grid-cols-2 p-3 bg-muted/30">
      <div>
        <p className="text-xs font-semibold mb-1">Venta por rubro</p>
        <table className="w-full text-xs tabular-nums">
          <thead className="text-muted-foreground"><tr>
            <th className="text-left py-0.5">Rubro</th><th className="text-right">USD</th><th className="text-right">% clasif.</th>
            <th className="text-right">USD/cub.</th><th className="text-right">Unidades</th><th className="text-right">Unid./cub.</th>
          </tr></thead>
          <tbody>
            {rubros.map(x => (
              <tr key={x.r} className="border-t dark:border-gray-700">
                <td className="py-0.5">{x.r.charAt(0) + x.r.slice(1).toLowerCase()}</td>
                <td className="text-right">{nf(0).format(x.usd)}</td>
                <td className="text-right">{ventaClasif > 0 ? pct(x.usd / ventaClasif) : '—'}</td>
                <td className="text-right">{cub > 0 ? nf(2).format(x.usd / cub) : '—'}</td>
                <td className="text-right">{nf(0).format(x.u)}</td>
                <td className="text-right">{cub > 0 ? nf(3).format(x.u / cub) : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div>
        <p className="text-xs font-semibold mb-1">Platos más vendidos (USD)</p>
        {platos === 'cargando' || platos === null ? <p className="text-xs text-muted-foreground"><Loader2 className="inline h-3.5 w-3.5 animate-spin mr-1" />Cargando platos…</p>
          : platos === 'error' ? <p className="text-xs text-red-700 dark:text-red-400">No se pudieron cargar los platos.</p>
          : (
            <table className="w-full text-xs tabular-nums">
              <thead className="text-muted-foreground"><tr>
                <th className="text-left py-0.5">Plato (POS)</th><th className="text-left">Producto</th><th className="text-right">USD</th>
                <th className="text-right">Unidades</th><th className="text-right">c/100 cub.</th><th className="text-right" title="Cubiertos de las mesas que lo pidieron">Cub. mesas</th>
              </tr></thead>
              <tbody>
                {platos.map(p => (
                  <tr key={`${p.nombre}|${p.producto}`} className="border-t dark:border-gray-700">
                    <td className="py-0.5 max-w-[200px] truncate" title={p.nombre}>{p.nombre}</td>
                    <td className="text-muted-foreground max-w-[140px] truncate" title={p.producto}>{nombreCorto(p.producto)}</td>
                    <td className="text-right">{nf(0).format(p.usd)}</td>
                    <td className="text-right">{nf(0).format(p.unidades)}</td>
                    <td className="text-right">{cub > 0 ? nf(1).format((p.equivalentes / cub) * 100) : '—'}</td>
                    <td className="text-right">{p.cubiertos != null ? nf(0).format(p.cubiertos) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
      </div>
    </div>
  )
}

export function InformeConsumo({ informe, avisos, periodo, modelo, acum }: Props) {
  const [abierta, setAbierta] = useState<string | null>(null)
  const idxZona = new Map(modelo.zonas.map((z, i) => [z.key, i]))
  if (!informe.filas.length) return <p className="text-sm text-muted-foreground">No hay ventas con productos en el rango elegido.</p>
  return (
    <div className="space-y-5">
      <div className="rounded-lg border-l-4 border-cabrera-gold bg-cabrera-cream/60 dark:bg-white/5 p-4">
        <div className="flex items-center gap-2 mb-2">
          <Lightbulb className="h-4 w-4 text-cabrera-gold" />
          <h3 className="font-semibold">Conclusiones · {periodo}</h3>
        </div>
        <ul className="space-y-1.5 text-sm list-disc pl-5">
          {informe.conclusiones.map((c, i) => <li key={i}>{c}</li>)}
        </ul>
      </div>

      <div className="overflow-x-auto rounded-lg border dark:border-gray-700">
        <table className="w-full text-sm">
          <thead className="bg-muted/50">
            <tr>
              <th className="text-left px-3 py-2 font-semibold">Zona</th>
              <th className="text-right px-3 py-2 font-semibold">Gasto por cubierto</th>
              <th className="text-right px-3 py-2 font-semibold">Venta (USD)</th>
              <th className="text-right px-3 py-2 font-semibold" title="Parte de la venta asignada a un producto">Clasificado</th>
              <th className="text-right px-3 py-2 font-semibold" title="Sobre la venta clasificada">Carne vacuna</th>
              <th className="text-left px-3 py-2 font-semibold">Más vendido</th>
              <th className="text-left px-3 py-2 font-semibold">Lo distintivo (cada 100 cubiertos)</th>
            </tr>
          </thead>
          <tbody>
            {informe.filas.map(f => {
              const zi = idxZona.get(f.zona.key) ?? -1
              const ids = modelo.data.franquicias.flatMap((fr, fi) => (modelo.zonaDeFr[fi] === zi ? [fr.id] : []))
              const abiertaEsta = abierta === f.zona.key
              return (
              <Fragment key={f.zona.key}>
              <tr className="border-t dark:border-gray-700 align-top cursor-pointer hover:bg-muted/40" onClick={() => setAbierta(abiertaEsta ? null : f.zona.key)}>
                <td className="px-3 py-2">
                  <p className="font-medium flex items-center gap-1">{abiertaEsta ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}{f.zona.ciudad}</p>
                  <p className="text-xs text-muted-foreground">{f.zona.pais.nombre} · {f.franquicias} {f.franquicias === 1 ? 'local' : 'locales'} · {f.dias} días</p>
                </td>
                <td className="px-3 py-2 text-right tabular-nums font-semibold">{f.gastoPorCubierto > 0 ? `USD ${nf(0).format(f.gastoPorCubierto)}` : '—'}</td>
                <td className="px-3 py-2 text-right tabular-nums">{nf(0).format(f.ventaUsd)}</td>
                <td className={`px-3 py-2 text-right tabular-nums ${f.ventaUsd > 0 && f.ventaClasificada / f.ventaUsd < 0.9 ? 'text-amber-700 dark:text-amber-400 font-semibold' : ''}`}>{f.ventaUsd > 0 ? pct(f.ventaClasificada / f.ventaUsd) : '—'}</td>
                <td className="px-3 py-2 text-right tabular-nums">{pct(f.shareCarnes)}</td>
                <td className="px-3 py-2 whitespace-nowrap">
                  {f.lider ? <><span className="mr-1">{iconoProducto(f.lider.producto, f.lider.rubro)}</span>{nombreCorto(f.lider.producto)} <span className="text-muted-foreground">({pct(f.lider.share)})</span></> : '—'}
                </td>
                <td className="px-3 py-2">
                  {f.distintivos.length ? f.distintivos.map(d => (
                    <span key={d.producto} className="inline-block mr-3">
                      {nombreCorto(d.producto)} <span className="tabular-nums">{nf(1).format(d.por100)}</span>
                      <span className="text-muted-foreground"> (×{nf(1).format(d.indice)} la red)</span>
                    </span>
                  )) : '—'}
                </td>
              </tr>
              {abiertaEsta && zi >= 0 && (
                <tr><td colSpan={7} className="p-0"><DetalleZona modelo={modelo} a={acum[zi]} ids={ids} /></td></tr>
              )}
              </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {informe.top.map((t, i) => (
          <div key={t.producto} className="rounded-lg border dark:border-gray-700 p-3">
            <p className="text-xs text-muted-foreground">#{i + 1} de la red</p>
            <p className="font-semibold truncate" title={t.producto}>{iconoProducto(t.producto, t.rubro)} {nombreCorto(t.producto)}</p>
            <p className="text-2xl font-bold tabular-nums">{pct(t.share)}</p>
            <p className="text-xs text-muted-foreground">de la venta clasificada · USD {nf(0).format(t.usdPorUnidad)} por unidad</p>
          </div>
        ))}
      </div>

      <div className="text-xs text-muted-foreground space-y-1">
        <p>
          Venta neta sin impuestos ni servicio, convertida a USD con la cotización de cada día (misma definición que el Dashboard).
          Las unidades cuentan solo lo cobrado: media porción = 0,5 y empanadas por unidad. Lo sin cargo (menús, cortesías) no suma.
          “Lo distintivo” compara cada zona con el promedio de la red, cada 100 cubiertos. Los porcentajes de producto se calculan sobre la venta clasificada; la venta y el gasto por cubierto, sobre el total de los tickets (igual que Alertas).
        </p>
        {avisos.map((a, i) => <p key={i}>⚠ {a}</p>)}
      </div>
    </div>
  )
}
