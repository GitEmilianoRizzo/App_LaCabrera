import { useState, useCallback } from 'react'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import {
  Upload,
  FileText,
  Loader2,
  CheckCircle2,
  XCircle,
  AlertCircle,
  X,
  Play,
  Database,
  FileSpreadsheet,
} from 'lucide-react'
import { conexionesApi } from '@/services/api'
import type { NodoConexion, ParseBatchResult, ParseFileResult, IngestBatchResult } from '@/types/conexiones'

// Resultado del control HTML vs Sales Summary que hace el parser combinado de Toast
interface ValidacionToast {
  status: 'VALIDATED' | 'MISMATCH'
  html_tickets_count: number
  differences?: { metric: string; html: number; csv: number; difference: number }[]
  orders_warning?: string
  // Devoluciones del Sales Summary cargadas como línea negativa en una orden del día (el usuario las tiene que aceptar)
  refund_adjustments?: { business_date: string; net_amount: number; tax_amount: number; order_number: string }[]
}

const validacionDe = (r: ParseFileResult) =>
  (r.data as { batch_header?: { validation?: ValidacionToast } } | null)?.batch_header?.validation

interface TxtParserUploadModalProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  nodo: NodoConexion
  onComplete?: () => void
}

type ModalState = 'upload' | 'parsing' | 'preview' | 'ingesting' | 'complete'

// Supported file extensions
const ALLOWED_EXTENSIONS = ['.txt', '.html', '.htm', '.csv', '.json', '.zip']

const isAllowedFile = (filename: string): boolean => {
  const lower = filename.toLowerCase()
  return ALLOWED_EXTENSIONS.some(ext => lower.endsWith(ext))
}

// Check if files include an HTML + ZIP pair for combined Toast parsing
const detectToastCombinedPair = (files: File[]): { htmlFile: File; zipFile: File } | null => {
  const htmlFile = files.find(f => f.name.toLowerCase().endsWith('.html') || f.name.toLowerCase().endsWith('.htm'))
  const zipFile = files.find(f => f.name.toLowerCase().endsWith('.zip'))

  if (htmlFile && zipFile) {
    return { htmlFile, zipFile }
  }
  return null
}

export function TxtParserUploadModal({ open, onOpenChange, nodo, onComplete }: TxtParserUploadModalProps) {
  const [state, setState] = useState<ModalState>('upload')
  const [files, setFiles] = useState<File[]>([])
  const [parseResult, setParseResult] = useState<ParseBatchResult | null>(null)
  const [ingestResult, setIngestResult] = useState<IngestBatchResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isDragging, setIsDragging] = useState(false)
  const [descargandoConciliacion, setDescargandoConciliacion] = useState(false)
  const [aceptaDevoluciones, setAceptaDevoluciones] = useState(false)

  const handleReset = useCallback(() => {
    setState('upload')
    setFiles([])
    setParseResult(null)
    setIngestResult(null)
    setError(null)
    setAceptaDevoluciones(false)
  }, [])

  const handleClose = useCallback(() => {
    handleReset()
    onOpenChange(false)
    if (state === 'complete' && onComplete) {
      onComplete()
    }
  }, [handleReset, onOpenChange, state, onComplete])

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(true)
  }, [])

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(false)
  }, [])

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(false)
    const droppedFiles = Array.from(e.dataTransfer.files).filter(
      file => isAllowedFile(file.name)
    )
    setFiles(prev => [...prev, ...droppedFiles])
  }, [])

  const handleFileSelect = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      const selectedFiles = Array.from(e.target.files).filter(
        file => isAllowedFile(file.name)
      )
      setFiles(prev => [...prev, ...selectedFiles])
    }
  }, [])

  const removeFile = useCallback((index: number) => {
    setFiles(prev => prev.filter((_, i) => i !== index))
  }, [])

  const handleParse = useCallback(async () => {
    if (files.length === 0) return

    setState('parsing')
    setError(null)

    try {
      // Check if we have an HTML + ZIP pair for combined Toast parsing
      const combinedPair = detectToastCombinedPair(files)

      if (combinedPair) {
        // Use combined Toast parser for HTML + CSV ZIP
        console.log('Detected HTML + ZIP pair, using combined parser')
        const result = await conexionesApi.parseToastCombined(
          nodo.nodo_conexion_id,
          combinedPair.htmlFile,
          combinedPair.zipFile
        )
        setParseResult(result)
      } else {
        // Standard parsing for other files
        const result = await conexionesApi.parseTxtFiles(nodo.nodo_conexion_id, files)
        setParseResult(result)
      }
      setAceptaDevoluciones(false)
      setState('preview')
    } catch (err) {
      console.error('Parse error:', err)
      setError(err instanceof Error ? err.message : 'Error al procesar archivos')
      setState('upload')
    }
  }, [files, nodo.nodo_conexion_id])

  // Par HTML + ZIP de Toast: permite bajar el Excel de conciliación antes de confirmar la carga
  const toastPair = detectToastCombinedPair(files)

  // Devoluciones de Toast que el parser agregó para cerrar contra el Sales Summary: sin el tilde no se carga
  const devoluciones = (parseResult?.results ?? []).flatMap(r => (r.success && validacionDe(r)?.refund_adjustments) || [])
  const faltaAceptarDevoluciones = devoluciones.length > 0 && !aceptaDevoluciones

  const handleDescargarConciliacion = useCallback(async () => {
    const par = detectToastCombinedPair(files)
    if (!par) return
    setDescargandoConciliacion(true)
    setError(null)
    try {
      await conexionesApi.descargarConciliacionToast(nodo.nodo_conexion_id, par.htmlFile, par.zipFile)
    } catch (err) {
      console.error('Conciliación error:', err)
      setError('No se pudo armar el Excel de conciliación')
    } finally {
      setDescargandoConciliacion(false)
    }
  }, [files, nodo.nodo_conexion_id])

  const handleIngest = useCallback(async () => {
    if (!parseResult) return

    const successfulFiles = parseResult.results.filter(r => r.success)
    if (successfulFiles.length === 0) return

    setState('ingesting')
    setError(null)

    try {
      const filesToIngest = successfulFiles.map(r => ({
        filename: r.filename,
        data: r.data,
      }))

      const result = await conexionesApi.ingestParsedFiles(nodo.nodo_conexion_id, filesToIngest)
      setIngestResult(result)
      setState('complete')
    } catch (err) {
      console.error('Ingest error:', err)
      setError(err instanceof Error ? err.message : 'Error al ingestar datos')
      setState('preview')
    }
  }, [parseResult, nodo.nodo_conexion_id])

  const formatCurrency = (amount: number, currency: string) => {
    return new Intl.NumberFormat('es-AR', {
      style: 'currency',
      currency: currency || 'USD',
      minimumFractionDigits: 2,
    }).format(amount)
  }

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="sm:max-w-2xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <FileText className="h-5 w-5" />
            Subir Archivos - {nodo.nombre}
          </DialogTitle>
          <DialogDescription>
            Suba archivos para parsear e ingestar datos de ventas. Para Toast, suba HTML + ZIP de CSV para validación cruzada.
          </DialogDescription>
        </DialogHeader>

        {/* Error message */}
        {error && (
          <div className="bg-red-50 text-red-800 p-3 rounded-lg flex items-center gap-2">
            <AlertCircle className="h-5 w-5 flex-shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* State: Upload */}
        {state === 'upload' && (
          <div className="space-y-4">
            {/* Drop zone */}
            <div
              className={`border-2 border-dashed rounded-lg p-8 text-center transition-colors ${
                isDragging
                  ? 'border-blue-500 bg-blue-50'
                  : 'border-gray-300 hover:border-gray-400'
              }`}
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onDrop={handleDrop}
            >
              <Upload className="h-12 w-12 mx-auto text-gray-400 mb-4" />
              <p className="text-gray-600 mb-2">
                Arrastre archivos aqui o
              </p>
              <label className="cursor-pointer">
                <span className="text-blue-600 hover:text-blue-800 font-medium">
                  seleccione archivos
                </span>
                <input
                  type="file"
                  className="hidden"
                  accept=".txt,.html,.htm,.csv,.json,.zip"
                  multiple
                  onChange={handleFileSelect}
                />
              </label>
              <p className="text-xs text-gray-400 mt-2">
                Formatos soportados: HTML, CSV, TXT, JSON, ZIP
              </p>
            </div>

            {/* File list */}
            {files.length > 0 && (
              <div className="space-y-2">
                <h4 className="font-medium text-sm text-gray-700">
                  Archivos seleccionados ({files.length})
                </h4>
                {/* Combined parser indicator */}
                {detectToastCombinedPair(files) && (
                  <div className="bg-blue-50 text-blue-800 p-2 rounded flex items-center gap-2 text-sm">
                    <CheckCircle2 className="h-4 w-4" />
                    <span>Se usara parser combinado Toast (HTML + CSV ZIP) con validación cruzada</span>
                  </div>
                )}
                <div className="max-h-40 overflow-y-auto space-y-1">
                  {files.map((file, index) => (
                    <div
                      key={`${file.name}-${index}`}
                      className="flex items-center justify-between p-2 bg-gray-50 rounded"
                    >
                      <div className="flex items-center gap-2">
                        <FileText className="h-4 w-4 text-gray-500" />
                        <span className="text-sm truncate max-w-[300px]">{file.name}</span>
                        <span className="text-xs text-gray-400">
                          ({(file.size / 1024).toFixed(1)} KB)
                        </span>
                      </div>
                      <button
                        onClick={() => removeFile(index)}
                        className="text-gray-400 hover:text-red-500"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* State: Parsing */}
        {state === 'parsing' && (
          <div className="py-12 text-center">
            <Loader2 className="h-12 w-12 mx-auto text-blue-500 animate-spin mb-4" />
            <p className="text-gray-600">Procesando archivos...</p>
            <p className="text-sm text-gray-400">{files.length} archivo(s)</p>
          </div>
        )}

        {/* State: Preview */}
        {state === 'preview' && parseResult && (
          <div className="space-y-4">
            {parseResult.results.map(r => {
              const validacion = validacionDe(r)
              if (!validacion) return null
              const ok = validacion.status === 'VALIDATED'
              return (
                <div
                  key={r.filename}
                  className={`p-3 rounded-lg text-sm border ${ok ? 'bg-green-50 border-green-200 text-green-800' : 'bg-red-50 border-red-200 text-red-800'}`}
                >
                  <div className="font-medium">
                    {ok
                      ? `Cierra contra el Sales Summary: ${validacion.html_tickets_count} órdenes, neto, servicio, impuestos y propinas${validacion.refund_adjustments?.length ? ', con las devoluciones de abajo' : ''}.`
                      : 'No cierra contra el Sales Summary. Revisá el Excel de conciliación antes de cargar.'}
                  </div>
                  {!ok && (
                    <ul className="mt-1 list-disc pl-5 text-xs">
                      {validacion.differences?.map(d => (
                        <li key={d.metric}>
                          {d.metric}: HTML {d.html.toLocaleString('es-AR')} vs Toast {d.csv.toLocaleString('es-AR')} (dif. {d.difference.toLocaleString('es-AR')})
                        </li>
                      ))}
                      {validacion.orders_warning && <li>{validacion.orders_warning}</li>}
                    </ul>
                  )}
                </div>
              )
            })}
            {devoluciones.length > 0 && (
              <div className="p-3 rounded-lg text-sm border bg-amber-50 border-amber-300 text-amber-900">
                <div className="font-medium">Toast tiene devoluciones que el Order Details no trae</div>
                <p className="mt-1 text-xs">
                  Toast las resta de la venta el día en que se hicieron. Para que cada día cierre contra el Sales Summary,
                  se cargan como una línea negativa "Devoluciones Toast" en la orden de mayor venta de ese día
                  (no suma tickets ni cubiertos):
                </p>
                <ul className="mt-1 list-disc pl-5 text-xs">
                  {devoluciones.map(d => (
                    <li key={d.business_date}>
                      {d.business_date.split('-').reverse().join('/')}: {d.net_amount.toLocaleString('es-AR', { minimumFractionDigits: 2 })} de venta neta
                      {' '}({d.tax_amount.toLocaleString('es-AR', { minimumFractionDigits: 2 })} de impuesto) en la orden {d.order_number}
                    </li>
                  ))}
                </ul>
                <label className="mt-2 flex items-center gap-2 font-medium cursor-pointer">
                  <input
                    type="checkbox"
                    className="h-4 w-4"
                    checked={aceptaDevoluciones}
                    onChange={e => setAceptaDevoluciones(e.target.checked)}
                  />
                  Acepto cargar estas devoluciones
                </label>
              </div>
            )}
            {/* Summary */}
            <div className="flex gap-4 p-4 bg-gray-50 rounded-lg">
              <div className="flex-1 text-center">
                <div className="text-2xl font-bold">{parseResult.total_files}</div>
                <div className="text-xs text-gray-500">Total</div>
              </div>
              <div className="flex-1 text-center">
                <div className="text-2xl font-bold text-green-600">{parseResult.successful}</div>
                <div className="text-xs text-gray-500">Exitosos</div>
              </div>
              <div className="flex-1 text-center">
                <div className="text-2xl font-bold text-red-600">{parseResult.failed}</div>
                <div className="text-xs text-gray-500">Fallidos</div>
              </div>
            </div>

            {/* Results list */}
            <div className="max-h-60 overflow-y-auto space-y-2">
              {parseResult.results.map((result, index) => (
                <ParseResultRow key={index} result={result} formatCurrency={formatCurrency} />
              ))}
            </div>

            {parseResult.successful === 0 && (
              <div className="bg-yellow-50 text-yellow-800 p-3 rounded-lg flex items-center gap-2">
                <AlertCircle className="h-5 w-5 flex-shrink-0" />
                <span>No hay archivos exitosos para ingestar</span>
              </div>
            )}
          </div>
        )}

        {/* State: Ingesting */}
        {state === 'ingesting' && (
          <div className="py-12 text-center">
            <Loader2 className="h-12 w-12 mx-auto text-green-500 animate-spin mb-4" />
            <p className="text-gray-600">Ingresando datos a la base...</p>
            <p className="text-sm text-gray-400">
              {parseResult?.successful} archivo(s)
            </p>
          </div>
        )}

        {/* State: Complete */}
        {state === 'complete' && ingestResult && (
          <div className="space-y-4">
            <div className="text-center py-4">
              {ingestResult.failed === 0 ? (
                <CheckCircle2 className="h-16 w-16 mx-auto text-green-500 mb-4" />
              ) : (
                <AlertCircle className="h-16 w-16 mx-auto text-yellow-500 mb-4" />
              )}
              <h3 className="text-lg font-semibold">
                {ingestResult.failed === 0 ? 'Ingesta completada' : 'Ingesta con errores'}
              </h3>
            </div>

            {/* Summary */}
            <div className="flex gap-4 p-4 bg-gray-50 rounded-lg">
              <div className="flex-1 text-center">
                <div className="text-2xl font-bold">{ingestResult.total_files}</div>
                <div className="text-xs text-gray-500">Total</div>
              </div>
              <div className="flex-1 text-center">
                <div className="text-2xl font-bold text-green-600">{ingestResult.successful}</div>
                <div className="text-xs text-gray-500">Exitosos</div>
              </div>
              <div className="flex-1 text-center">
                <div className="text-2xl font-bold text-red-600">{ingestResult.failed}</div>
                <div className="text-xs text-gray-500">Fallidos</div>
              </div>
            </div>

            {/* Results */}
            <div className="max-h-48 overflow-y-auto space-y-2">
              {ingestResult.results.map((result, index) => (
                <div
                  key={index}
                  className={`flex items-center justify-between p-3 rounded-lg ${
                    result.success ? 'bg-green-50' : 'bg-red-50'
                  }`}
                >
                  <div className="flex items-center gap-2">
                    {result.success ? (
                      <CheckCircle2 className="h-5 w-5 text-green-500" />
                    ) : (
                      <XCircle className="h-5 w-5 text-red-500" />
                    )}
                    <span className="font-medium truncate max-w-[200px]">{result.filename}</span>
                  </div>
                  <div className="text-right">
                    {result.success ? (
                      <div className="text-sm">
                        <Badge variant="outline" className="text-green-700">
                          {result.tickets_processed} tickets
                        </Badge>
                      </div>
                    ) : (
                      <span className="text-sm text-red-600 truncate max-w-[200px]">
                        {result.error}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        <DialogFooter>
          {state === 'upload' && (
            <>
              <Button variant="outline" onClick={handleClose}>
                Cancelar
              </Button>
              <Button
                onClick={handleParse}
                disabled={files.length === 0}
                className="gap-2"
              >
                <Play className="h-4 w-4" />
                Procesar ({files.length})
              </Button>
            </>
          )}

          {state === 'preview' && (
            <>
              <Button variant="outline" onClick={handleReset}>
                Volver
              </Button>
              {toastPair && (
                <Button variant="outline" onClick={handleDescargarConciliacion} disabled={descargandoConciliacion} className="gap-2">
                  {descargandoConciliacion ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileSpreadsheet className="h-4 w-4" />}
                  Excel de conciliación
                </Button>
              )}
              <Button
                onClick={handleIngest}
                disabled={parseResult?.successful === 0 || faltaAceptarDevoluciones}
                title={faltaAceptarDevoluciones ? 'Tildá "Acepto cargar estas devoluciones" para confirmar' : undefined}
                className="gap-2"
              >
                <Database className="h-4 w-4" />
                Confirmar Ingesta ({parseResult?.successful})
              </Button>
            </>
          )}

          {state === 'complete' && (
            <>
              <Button variant="outline" onClick={handleReset}>
                Subir mas archivos
              </Button>
              <Button onClick={handleClose}>
                Cerrar
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

// Subcomponent for parse result row
function ParseResultRow({
  result,
  formatCurrency,
}: {
  result: ParseFileResult
  formatCurrency: (amount: number, currency: string) => string
}) {
  return (
    <div
      className={`p-3 rounded-lg ${
        result.success ? 'bg-green-50' : 'bg-red-50'
      }`}
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          {result.success ? (
            <CheckCircle2 className="h-5 w-5 text-green-500" />
          ) : (
            <XCircle className="h-5 w-5 text-red-500" />
          )}
          <span className="font-medium truncate max-w-[200px]">{result.filename}</span>
        </div>
        {result.success && result.preview && (
          <Badge variant="outline">
            {result.preview.ticket_count} tickets
          </Badge>
        )}
      </div>

      {result.success && result.preview && (
        <div className="mt-2 pl-7 grid grid-cols-3 gap-2 text-sm text-gray-600">
          <div>
            <span className="text-gray-400">Franquicia: </span>
            {result.preview.franchise_code}
          </div>
          <div>
            <span className="text-gray-400">Fecha: </span>
            {result.preview.business_date}
          </div>
          <div>
            <span className="text-gray-400">Ventas: </span>
            {formatCurrency(result.preview.net_sales_amount, result.preview.currency)}
          </div>
        </div>
      )}

      {!result.success && result.error && (
        <div className="mt-1 pl-7 text-sm text-red-600">
          {result.error}
        </div>
      )}
    </div>
  )
}

export default TxtParserUploadModal
