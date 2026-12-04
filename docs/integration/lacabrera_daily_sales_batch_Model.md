# LA CABRERA – Modelo JSON de ventas diarias (daily-batch)

Formato único con el que cada franquicia envía sus ventas diarias al sistema central, sea cual sea su sistema de caja (POS).

- **Versión de esquema vigente:** `"1.0"`. El endpoint también acepta `"1.1"` y `"1.2"` (mismos campos, con los opcionales de impuestos y turno de este documento). Usar `"1.0"` salvo que se acuerde otra cosa.
- **Ejemplos completos:** `lacabrera_daily_sales_batch_example.json` (genérico) y `lacabrera_daily_sales_batch_example_lima.json` (Lima, PEN).
- Los nombres de los campos son **exactos** (minúsculas y guion bajo). Un campo con otro nombre no da error, pero **se ignora** y el dato se pierde.

## 1. Envío

```
POST https://<servidor>/api/v1/sales/daily-batch
Content-Type: application/json
X-API-KEY: <tu API key>
```

- Un envío (batch) por **local** y por **fecha operativa** (`business_date`).
- La API key es de un local: un batch con el `franchise_code` de otro local se rechaza.
- Para probar la key sin mandar datos: `GET /api/v1/sales/daily-batch/<cualquier-id>/status` con el header `X-API-KEY`. Si responde 404 ("Batch no encontrado"), la key es válida; si responde 401, la key es inválida o no llegó.

```bash
curl -X POST https://<servidor>/api/v1/sales/daily-batch \
  -H "Content-Type: application/json" \
  -H "X-API-KEY: <TU_API_KEY>" \
  --data-binary @LC_LIMA_POLO_2026-12-01.json
```

## 2. Estructura

### 2.1 Nivel superior

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `schema_version` | string | Sí | `"1.0"` |
| `batch_header` | object | Sí | Datos del envío |
| `tickets` | array | Sí | Tickets (comandas) del día |

### 2.2 batch_header

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `batch_id` | string | Sí | Único por local. Formato recomendado: `LC-<franchise_code>-<AAAAMMDD>-<nnn>`, ej. `LC-LIMA_POLO-20261201-001` |
| `business_date` | string | Sí | Fecha operativa `AAAA-MM-DD` |
| `generated_at` | string | Sí | Fecha y hora de generación, ISO 8601 con zona: `2026-12-02T06:00:00-05:00` |
| `upload_type` | string | Sí | `FULL_DAY` (el día completo; es lo que se usa), `INCREMENTAL` o `CORRECTION` |
| `amounts_include_tax` | boolean | Recomendado | `false` si `net_amount` viene **sin** impuestos (lo recomendado); `true` si viene con impuestos |
| `source_system` | object | No | `system_name` (ej. `"InfoRest"`), `system_version`, `exported_by` |
| `franchise` | object | Sí | Ver 2.3 |
| `extraction_window` | object | No | `from`, `to` (ISO 8601) |
| `control_totals` | object | Sí | Ver 2.4 |

### 2.3 franchise

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `franchise_code` | string | Sí | Código del local que te asignamos (ej. `LIMA_POLO`, `LIMA_MIRAFLORES`) |
| `timezone` | string | Sí | Zona IANA, ej. `America/Lima` |
| `currency` | string | Sí | ISO 4217, ej. `PEN` |
| `franchise_name`, `country`, `city`, `economic_group_code`, `economic_group_name` | string | No | Informativos |

### 2.4 control_totals (suma de todos los tickets del batch)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ticket_count` | integer | Sí | Cantidad de tickets |
| `item_line_count` | integer | Sí | Cantidad de líneas |
| `gross_sales_amount` | number | Recomendado | Σ `amounts.gross_amount` |
| `discount_amount` | number | Recomendado | Σ `amounts.discount_amount` |
| `net_sales_amount` | number | Recomendado | Σ `amounts.net_amount` |
| `tax_amount` | number | Recomendado | Σ `amounts.tax_amount` |
| `service_charge_amount` | number | Recomendado | Σ `amounts.service_charge_amount` |
| `tip_amount` | number | Recomendado | Σ `amounts.tip_amount` |
| `covers_total` | integer | Recomendado | Σ `covers` |
| `cancelled_ticket_count` | integer | No | Tickets anulados |

Si un total difiere más de 1 % de la suma de los tickets, el batch se acepta con la advertencia `CONTROL_TOTALS_MISMATCH`.

### 2.5 tickets[]

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ticket_id` | string | Sí | Identificador único del ticket en el POS (no se repite entre días) |
| `ticket_number` | string | Sí | Número visible del ticket |
| `status` | string | Sí | Ver 3.1 |
| `opened_at` | string | Sí | Apertura, ISO 8601 con zona |
| `closed_at` | string | Sí, salvo `OPEN` | Cierre, ISO 8601 con zona |
| `business_date` | string | Sí | Fecha operativa del ticket (igual a la del batch) |
| `currency` | string | Sí | Igual a la del local |
| `meal_period` | string | No | `BREAKFAST`, `LUNCH`, `TEA`, `DINNER`, `LATE_NIGHT` |
| `table` | object | Recomendado | Ver 2.6 |
| `waiter` | object | Recomendado | Ver 2.7 |
| `covers` | integer | Recomendado | Cantidad de comensales (cubiertos) |
| `amounts` | object | Sí | Ver 2.8 |
| `payment_methods` | array | Recomendado | Ver 2.9 |
| `discounts` | array | No | Detalle de descuentos: `discount_code`, `discount_name`, `discount_type`, `discount_value`, `discount_amount` |
| `items` | array | Sí | Ver 2.10 |
| `external_order_id` | string | No | Pedido de delivery |
| `fiscal_document` | object | No | `document_type`, `document_number` (boleta, factura) |
| `shift` | object | No | `shift_id`, `shift_name`, `opened_at`, `closed_at` |

Sin `table`, `waiter` o `covers` el ticket se acepta con advertencia (`MISSING_TABLE`, `MISSING_WAITER`, `MISSING_COVERS`).

### 2.6 table (mesa)

| Campo | Tipo | Obligatorio | Ejemplo |
|---|---|---|---|
| `table_number` | string | Sí (si se envía `table`) | `"021"` |
| `table_area` | string | No | `"SALON"`, `"TERRAZA"` |

```json
"table": { "table_number": "021", "table_area": "SALON" }
```

### 2.7 waiter (mozo)

| Campo | Tipo | Obligatorio | Ejemplo |
|---|---|---|---|
| `waiter_id` | string | Sí (si se envía `waiter`) | `"0109"` |
| `waiter_name` | string | Recomendado | `"Juan Pérez"` |

```json
"waiter": { "waiter_id": "0109", "waiter_name": "Juan Pérez" }
```

### 2.8 amounts (importes del ticket)

| Campo | Tipo | Obligatorio | Qué lleva |
|---|---|---|---|
| `gross_amount` | number | Sí | **Bruto**: lo consumido **antes del descuento**, con impuestos y recargo/servicio. Sin propina |
| `discount_amount` | number | Sí | Descuento total del ticket (0 si no hay) |
| `tax_amount` | number | Sí | **Solo impuestos** (IGV, IPM…). El recargo al consumo / servicio **no** va acá |
| `net_amount` | number | Sí | `gross_amount − discount_amount − tax_amount` (con `amounts_include_tax: false`) |
| `service_charge_amount` | number | Si existe | Recargo al consumo / cargo por servicio. **Está incluido en `net_amount`**: la plataforma lo descuenta para calcular la venta |
| `tip_amount` | number | Si existe | Propina. **No es venta** y no está incluida en ningún otro importe |
| `total_paid_amount` | number | Recomendado | Lo cobrado: `gross_amount − discount_amount + tip_amount` |
| `net_amount_excl_tax` | number | No | Solo si se envía `amounts_include_tax: true` |

**Venta neta que muestra la plataforma** = `net_amount − service_charge_amount` (sin impuestos, sin servicio, sin propina).

Ejemplo numérico (ticket con descuento, tasas ilustrativas):

| Concepto | Importe |
|---|---|
| Consumido (precio de carta, con impuestos y recargo) | `gross_amount` = 377,18 |
| Descuento 10 % | `discount_amount` = 37,72 |
| Cobrado | 339,46 |
| Impuestos (10,5 % de la base) | `tax_amount` = 28,86 |
| Neto | `net_amount` = 377,18 − 37,72 − 28,86 = **310,60** |
| Recargo al consumo (13 % de la base) | `service_charge_amount` = 35,73 |
| Venta neta en la plataforma | 310,60 − 35,73 = **274,87** |

### 2.9 payment_methods[] (pagos)

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `payment_method` | string | Sí | Ver 3.3 |
| `payment_brand` | string | No | Marca o billetera: `VISA`, `MASTERCARD`, `AMEX`, `DINERS`, `YAPE`, `PLIN`… |
| `amount` | number | Sí | Importe cobrado con ese medio, **sin propina** |

- Un ticket pagado con dos medios lleva dos elementos (pago dividido).
- La suma de `amount` es lo cobrado sin propina: `gross_amount − discount_amount`.
- La propina se informa una sola vez, en `amounts.tip_amount`. Un campo `tip` dentro del pago **se ignora**.

```json
"payment_methods": [
  { "payment_method": "CREDIT_CARD", "payment_brand": "MASTERCARD", "amount": 500.00 },
  { "payment_method": "QR", "payment_brand": "YAPE", "amount": 273.01 }
]
```

### 2.10 items[] (líneas)

**Todos los importes de la línea son por el TOTAL de la línea** (cantidad × precio), no por unidad.

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `line_id` | string | Sí | Único dentro del ticket |
| `product_code` | string | Sí | Código del producto en el POS |
| `product_name` | string | Sí | Nombre del producto tal como figura en la carta |
| `product_category` | string | Sí | Ver 3.2 |
| `product_family`, `product_subfamily` | string | No | Familia del POS |
| `quantity` | number | Sí | Cantidad |
| `unit_price` | number | Sí | Precio unitario de carta (antes del descuento) |
| `gross_amount` | number | Sí | `quantity × unit_price`, antes del descuento |
| `discount_amount` | number | Sí | Descuento de **toda la línea** |
| `tax_amount` | number | Recomendado | Impuestos de **toda la línea** |
| `net_amount` | number | Sí | `gross_amount − discount_amount − tax_amount` de **toda la línea** |
| `is_discounted` | boolean | No | Tiene descuento |
| `is_voided` | boolean | No | Línea anulada (no suma) |
| `void_reason`, `ordered_at`, `served_at`, `notes` | string | No | Informativos |

Ejemplo, Agua ×2 a 17,00: `quantity` 2, `unit_price` 17,00, `gross_amount` **34,00**, `tax_amount` 2,89 y `net_amount` **31,11**, de la línea completa.

**Cortesías:** un producto sin cargo dentro de un ticket de venta va como línea con `unit_price`, `gross_amount` y `net_amount` en 0. Un ticket interno que no es venta (consumo de personal, pruebas) **no se envía**, o se envía con `"status": "CANCELLED"` (no suma).

## 3. Valores válidos

### 3.1 status (ticket)

| Valor | Uso | Cómo lo toma la plataforma |
|---|---|---|
| `CLOSED` | Ticket cerrado y cobrado | Suma a la venta |
| `OPEN` | Ticket todavía abierto | Se guarda, pero **no se actualiza** si después llega cerrado: por ahora, enviar solo tickets cerrados |
| `CANCELLED` | Cancelado antes de cobrar | Se guarda como anulado: **no suma** |
| `VOIDED` | Anulado | Se guarda como anulado: **no suma** |
| `REFUNDED` | Devuelto | Se guarda como anulado: **no suma** |

### 3.2 product_category

`STARTER` (entrada), `MAIN_COURSE` (plato principal), `SIDE_DISH` (guarnición), `DESSERT` (postre), `COFFEE` (café), `BEVERAGE` (bebida sin alcohol), `WINE` (vino), `COCKTAIL` (coctel y tragos), `OTHER` (otros).

### 3.3 payment_method

`CASH` (efectivo), `DEBIT_CARD` (débito), `CREDIT_CARD` (crédito), `BANK_TRANSFER` (transferencia), `QR` (pago con QR o billetera: Yape, Plin…), `MERCADO_PAGO`, `DELIVERY_APP` (cobrado por la app de delivery), `OTHER`.

## 4. Respuestas de la API

| Código | Cuándo | Qué hacer |
|---|---|---|
| **200** `"status": "ACCEPTED"` | Se cargó completo | Nada |
| **200** `"status": "ACCEPTED_WITH_WARNINGS"` | Se cargó, con avisos (falta mesa, mozo, cubiertos, o los totales de control no cierran) | Revisar `warnings` y corregir en los próximos envíos |
| **400** `"status": "REJECTED"` | Error de formato o de validación (ver `errors`: campo y mensaje) | Corregir y reenviar **el mismo** batch (no se guardó nada) |
| **401** | Falta la key o es inválida | Revisar el header `X-API-KEY` |
| **409** `"status": "DUPLICATE"` | Ese `batch_id` ya se recibió | No reenviar. Ver 5 |

Ejemplo de 200:

```json
{ "success": true, "batch_id": "LC-LIMA_POLO-20261201-001", "status": "ACCEPTED",
  "message": "Batch procesado exitosamente",
  "summary": { "tickets_received": 3, "tickets_processed": 3, "items_processed": 11, "gross_amount": 1401.30, "net_amount": 1247.65 } }
```

Estado de un batch ya enviado: `GET /api/v1/sales/daily-batch/<batch_id>/status` (con la key).

## 5. Reenvíos y correcciones (cómo funciona hoy)

- Un `batch_id` que ya se recibió se rechaza con **409**.
- Los tickets que ya se recibieron **no se actualizan** si llegan de nuevo, aunque sea en otro batch.
- Por eso, **las correcciones de un día ya enviado se coordinan con La Cabrera**: no alcanza con reenviar.
- Un batch rechazado con **400** no se guardó y se puede reenviar igual una vez corregido.

## 6. Validaciones

**Rechazan el batch (400):** `schema_version` no admitida; faltan `batch_id`, `business_date`, `generated_at`, `franchise_code`, `timezone` o `currency`; `upload_type` inválido; un ticket sin `ticket_id`, `ticket_number`, `status` válido, `opened_at`, `business_date`, `currency`, `amounts` o `items`; importes negativos en `gross_amount` o `discount_amount`; una línea sin `line_id`, `product_code`, `product_name` o con `product_category` inválida; `quantity` o `unit_price` negativos.

**Aceptan con advertencia (200):** totales de control con diferencia mayor a 1 %; tickets sin mesa, mozo o cubiertos.

## 7. Correspondencia con la base (referencia interna)

| Campo JSON | Tabla | Columna |
|---|---|---|
| `batch_header.batch_id` | `stg.IngestionBatch` | `BatchId` |
| `ticket.ticket_id` | `fact.VentaTicket` | `ExternalTicketId` |
| `ticket.status` | `fact.VentaTicket` | `Estado` |
| `ticket.table.table_number` / `table_area` | `fact.VentaTicket` | `NumeroMesa` / `AreaMesa` |
| `ticket.waiter.waiter_id` / `waiter_name` | `dim.Mozo` / `fact.VentaTicket` | `NombreMozo` |
| `ticket.covers` | `fact.VentaTicket` | `CantidadCubiertos` |
| `amounts.gross_amount` / `discount_amount` / `net_amount` | `fact.VentaTicket` | `ImporteBruto` / `ImporteDescuento` / `ImporteNeto` |
| `amounts.tax_amount` / `service_charge_amount` / `tip_amount` | `fact.VentaTicket` | `ImporteImpuesto` / `ImporteServicio` / `ImportePropina` |
| `payment_methods[].payment_method` / `amount` | `fact.VentaTicketMedioPago` | `CodigoMedioPago` / `Importe` |
| `item.line_id` / `product_code` / `product_category` | `fact.VentaTicketDetalle` | `ExternalLineId` / `CodigoProducto` / `CategoriaProducto` |

## Soporte

Consultas sobre la integración: emiliano@pillow.com.ar
