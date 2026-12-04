# Envío diario de ventas a La Cabrera – Instructivo para Lima (El Polo y Miraflores)

**Para:** Hugo Balarezo (InfoRest – Infomatica SAC)
**Locales:** La Cabrera El Polo (`LIMA_POLO`) y La Cabrera Miraflores (`LIMA_MIRAFLORES`)

Gracias por los archivos de prueba del 22 y 23 de noviembre. La estructura y los totales están bien y la venta del día cierra. Este instructivo explica cómo enviar, qué ajustar y cómo vamos a validar los primeros envíos.

Documentos que acompañan este instructivo:
- `lacabrera_daily_sales_batch_Model.md`: el modelo completo, con todos los campos.
- `lacabrera_daily_sales_batch_example_lima.json`: un día de ejemplo de El Polo que entra sin errores ni advertencias.

---

## 1. Dónde y cómo enviar (ambiente de pruebas)

- **URL:** `https://lacabrera-test.pillow.com.ar/api/v1/sales/daily-batch`
- **Método:** `POST`
- **Encabezados:**
  - `Content-Type: application/json`
  - `X-API-KEY: <la clave del local>`
- **Cuerpo:** el JSON del día.

Cada local tiene **su propia clave**. Se las enviamos por separado, por un canal seguro; por favor no las incluya en archivos, correos ni capturas.

```bash
curl -X POST https://lacabrera-test.pillow.com.ar/api/v1/sales/daily-batch \
  -H "Content-Type: application/json" \
  -H "X-API-KEY: <CLAVE_DE_EL_POLO>" \
  --data-binary @LC_LIMA_POLO_2026-12-01.json
```

## 2. Cómo probar la clave sin enviar ventas

1. **El servicio está en línea:** `GET https://lacabrera-test.pillow.com.ar/health` → responde `Healthy`.
2. **La clave es válida:** consulte el estado de un envío inexistente, con la clave:

   ```bash
   curl -H "X-API-KEY: <CLAVE_DE_EL_POLO>" \
     https://lacabrera-test.pillow.com.ar/api/v1/sales/daily-batch/PRUEBA-DE-CLAVE/status
   ```

   - **404** ("Batch no encontrado"): la clave es **válida**. Es la respuesta esperada.
   - **401**: la clave es inválida o no llegó el encabezado `X-API-KEY`.

## 3. Un envío por local y por día

- Cada día se envía **un archivo por local**, con todas las ventas de la **fecha operativa** (`business_date`).
- **Horario:** todos los días a las **06:00, hora de Lima**, con el **día anterior completo**.
- **batch_id:** `LC-<código del local>-<AAAAMMDD>-001`. Por ejemplo, `LC-LIMA_POLO-20261201-001` y `LC-LIMA_MIRAFLORES-20261201-001`.
- `upload_type`: `"FULL_DAY"`. `schema_version`: `"1.0"`.
- **Por ahora, envíen solo tickets cerrados** (`"status": "CLOSED"`, con `closed_at`). Un ticket enviado abierto no se puede actualizar después (ver punto 8).
- En `franchise`: `"franchise_code": "LIMA_POLO"` (o `"LIMA_MIRAFLORES"`), `"timezone": "America/Lima"`, `"currency": "PEN"`.
- Agregar `"amounts_include_tax": false` en `batch_header`.

## 4. Campos obligatorios y opcionales

El detalle completo está en el modelo (`lacabrera_daily_sales_batch_Model.md`). Lo más importante:

- **Por ticket:** `ticket_id`, `ticket_number`, `status`, `opened_at`, `closed_at`, `business_date`, `currency`, `amounts`, `items`.
- **Muy recomendados:** `table`, `waiter`, `covers` y `payment_methods`. Si faltan, el envío entra igual, pero con advertencias.
- **Los nombres de los campos tienen que ser exactos.** Un campo con otro nombre no da error, pero se ignora y el dato se pierde.

## 5. Reglas de cálculo

| Campo | Qué lleva |
|---|---|
| `gross_amount` (bruto) | Lo consumido **antes del descuento**, con impuestos y recargo al consumo. **Sin propina** |
| `discount_amount` | El descuento |
| `tax_amount` | **Solo los impuestos** (IGV, IPM). El recargo al consumo **no** va acá |
| `service_charge_amount` | El recargo al consumo, si se cobra |
| `net_amount` (neto) | `gross_amount − discount_amount − tax_amount` |
| `tip_amount` | La propina, **aparte de la venta** |

- **En cada línea (`items`), todos los importes son por el total de la línea, no por unidad:** `gross_amount` = cantidad × precio; y el descuento, el impuesto y el neto, de toda la línea.
- **Pagos:** cada medio con su importe **sin propina**. La propina se informa una sola vez, en `amounts.tip_amount`.

**Ejemplo numérico** (tasas ilustrativas: impuestos 10,5 % y recargo al consumo 13 %; por favor confírmenos las que aplican):

| | Importe (S/) |
|---|---|
| Consumo según carta: Bife de chorizo 264,02 + Ensalada 39,56 + 2 Tinto de verano 73,60 | `gross_amount` = 377,18 |
| Descuento 10 % | `discount_amount` = 37,72 |
| Cobrado al cliente (sin propina) | 339,46 |
| Impuestos | `tax_amount` = 28,86 |
| Neto = 377,18 − 37,72 − 28,86 | `net_amount` = **310,60** |
| Recargo al consumo | `service_charge_amount` = 35,73 |
| Pago en efectivo | `payment_methods`: `[{"payment_method": "CASH", "amount": 339.46}]` |

Una línea con cantidad 2, por ejemplo Agua Munay ×2 a 17,00:

```json
{ "line_id": "002", "product_code": "0000105", "product_name": "Agua Munay c/g", "product_category": "BEVERAGE",
  "quantity": 2, "unit_price": 17.00, "gross_amount": 34.00, "discount_amount": 0, "tax_amount": 2.89, "net_amount": 31.11 }
```

## 6. Ajustes sobre sus archivos del 22 y 23 de noviembre

1. **Líneas con cantidad mayor a 1:** el neto y el descuento vienen por **una unidad**.
   - Ticket 18328, Agua ×2: bruto 34,00, impuesto 6,47, neto 13,77. El neto tiene que ser el de las dos unidades.
   - Por eso, en el ticket 00004204 las líneas suman 849,18 y el ticket dice 930,36.
2. **Bruto antes del descuento:**
   - Hoy `gross_amount` y `unit_price` ya vienen con el descuento aplicado.
   - Ticket 00004204: bruto 1.149, descuento 100, impuesto 218,64, neto 930,36. Así, bruto − descuento − impuesto da 830,36 y no el neto.
   - El bruto tiene que ser el importe antes del descuento (en ese ticket, 1.249), y `unit_price` el precio de carta.
3. **Impuestos y recargo:**
   - `tax_amount` hoy es el 23,5 % del neto en todos los tickets. Nos parece que incluye el recargo al consumo; por favor confírmenos qué incluye.
   - Si incluye el recargo, enviar solo IGV e IPM en `tax_amount` y el recargo en `service_charge_amount` (ver punto 5).
4. **Nombres de campos:**

   | Hoy envían | Tiene que ser |
   |---|---|
   | Mesa: `"table": {"code": "021"}` | `"table": {"table_number": "021", "table_area": "SALON"}` |
   | Mozo: `"waiter": {"code": "0109"}` | `"waiter": {"waiter_id": "0109", "waiter_name": "<nombre>"}` |
   | Pagos: `"method": "CREDIT_CARD"` | `"payment_method": "CREDIT_CARD"`, más opcional `"payment_brand": "VISA"` |
   | `"source_system": {"name": ...}` | `"source_system": {"system_name": "InfoRest"}` |

   Con los nombres de hoy, la mesa, el mozo y el medio de pago se pierden.
5. **Ticket de cortesía "Lupa":**
   - Todos los días llega un ticket con 25 líneas "Lupa" a 0,10, sin mesa, sin cubiertos y sin pago: el 00004790 el 22/11 y el 00004791 el 23/11.
   - ¿Qué es? Si no es una venta, no lo envíen, o envíenlo con `"status": "CANCELLED"` (así no suma a la venta ni a los tickets).
   - Las cortesías dentro de un ticket de venta van como líneas con importe 0. El campo `is_complimentary` no forma parte del modelo.
6. **Medios de pago:**
   - Todos los pagos llegan como tarjeta de crédito. ¿No hubo efectivo, débito ni Yape/Plin?
   - Valores válidos: `CASH`, `DEBIT_CARD`, `CREDIT_CARD`, `QR` (Yape, Plin y otras billeteras; la billetera va en `payment_brand`), `BANK_TRANSFER`, `DELIVERY_APP`, `OTHER`.
7. **Cubiertos:** el ticket 00018330 (23/11, S/ 300) no tiene cubiertos. Revisar si fue un error de carga en caja.
8. **Miraflores:** necesitamos un día de prueba de `LIMA_MIRAFLORES`.

## 7. Respuestas y qué hacer

| Respuesta | Significa | Qué hacer |
|---|---|---|
| **200** con `"status": "ACCEPTED"` | Se cargó completo | Nada |
| **200** con `"status": "ACCEPTED_WITH_WARNINGS"` | Se cargó, con avisos en `warnings` (falta mesa, mozo o cubiertos, o los totales de control no cierran) | Revisar los avisos y corregir en los próximos envíos. No reenviar el día |
| **400** `"status": "REJECTED"` | El archivo tiene un error; `errors` indica el campo y el motivo. No se guardó nada | Corregir y volver a enviar el mismo día |
| **401** | Clave inválida o faltante | Revisar el encabezado `X-API-KEY` y que sea la clave de ese local |
| **409** `"status": "DUPLICATE"` | Ese `batch_id` ya se había recibido | No reenviar. Si hay que corregir, ver el punto 8 |

## 8. Reenvíos y correcciones

Así funciona hoy:
- Un `batch_id` repetido se rechaza con **409**.
- Los tickets que ya recibimos **no se actualizan** si se envían de nuevo.
- Por eso, **por ahora se envían solo tickets cerrados**: un ticket que llega abierto quedaría así aunque después se cierre.

Si un día ya enviado tiene un error, **escríbanos antes de reenviar** y lo coordinamos.

## 9. Cómo vamos a validar los primeros envíos

Durante las primeras semanas vamos a comparar cada día recibido contra el **cierre del local**:
- venta del día;
- cantidad de tickets y cubiertos;
- medios de pago.

Si algo no coincide, le escribimos con el ticket concreto.

## Contacto

Emiliano Rizzo – emiliano@pillow.com.ar
