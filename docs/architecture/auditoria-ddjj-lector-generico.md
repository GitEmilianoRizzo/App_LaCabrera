# Auditoría DDJJ: lector genérico + configuración de normalización por franquicia (T-1081)

**Estado:** propuesta de diseño para validar. No hay código todavía.
**Origen:** desprendimiento de T-401. Disparador: Málaga pasó al formato "Declaración de Ventas" de Marbella y hubo que tocar código (hotfix 1bced1f).

## 1. Problema

Hoy cada formato de DDJJ es un **perfil de lectura en código** (18 perfiles en `services/parser-service/auditoria/perfiles`). Cada perfil hace tres cosas mezcladas:

1. **Leer la estructura:** qué hoja o páginas, dónde está el encabezado, qué columnas, cómo se escriben fechas y números.
2. **Identificar la franquicia:** a veces por el contenido del archivo (por ejemplo, "NOMBRE DEL RESTAURANTE"), y si no coincide, rechaza.
3. **Normalizar a la base comparable:**
   - qué columna es la venta;
   - divisor de impuestos (1,21, 1,10, 1,105);
   - qué excluir (nulos, anulaciones) y qué restar (notas de crédito);
   - corte del día de negocio;
   - controles contra los totales impresos.

Cuando una franquicia cambia de formato o otra empieza a usar uno existente, hay que programar y pasar a producción. Además, las reglas de normalización, que definen el número con el que se **facturan regalías**, quedan escondidas en el código: no se ven ni se versionan por fuera.

## 2. Criterios (no negociables)

- **Determinístico y exacto al centavo.** El mismo archivo con la misma configuración da siempre el mismo número, con aritmética decimal y una regla de redondeo explícita.
- **Auditable.** Hay que poder rastrear de dónde sale cada peso: fila u hoja de origen, importe original, transformación aplicada (excluida, restada, dividida por 1,21) e importe final.
- **Reproducible.** Cada auditoría guarda la versión de la configuración, la huella del archivo y la versión del motor. Con eso se puede rehacer el cálculo meses después.
- **La IA no calcula el número.** Como mucho sugiere cómo leer un formato nuevo; el usuario confirma y el cálculo lo hace siempre el motor determinístico.
- **Compatibilidad.** Los 18 perfiles actuales siguen andando durante toda la transición.
- **La franquicia la elige el usuario.** Lo que el archivo dice de sí mismo, como el nombre del restaurante, solo sirve de control: si no coincide, el sistema advierte pero no rechaza.

## 3. Arquitectura propuesta: tres etapas

```
archivo ──► 1. EXTRACCIÓN ──────────► 2. NORMALIZACIÓN ──────────► 3. CONTROLES ──► Lectura (igual que hoy)
           (código genérico o          (configuración por            (configuración:       │
            plugin)                     franquicia, en datos)         totales impresos)     ▼
           tabla canónica de filas     días en la base comparable    advertencias       comparador T-401
           + origen de cada fila       + traza de cada fila                             (sin cambios)
```

### 3.1 Extracción → "tabla canónica"

Convierte el archivo en filas uniformes y no decide nada de negocio. Cada fila trae:

| Campo | Ejemplo |
|---|---|
| `origen` | `hoja "Detalle diario" fila 14` o `página 2 línea 31` |
| `fecha` | 2026-10-03 |
| `hora` (opcional) | 23:41 (para el corte del día de negocio) |
| `importes` | `{ "Total sin IVA": 3820.50, "Total con IVA": 4202.55 }` (todas las columnas numéricas, con su nombre) |
| `atributos` | `{ "Tipo": "61", "Nulo": "N", "Nombre POS": "LCAP01_PA", "Turno": "Cena" }` |

Lectores genéricos (código, se escriben una vez):

| Lector | Para | Configuración que usa |
|---|---|---|
| `tabla` | Planillas con encabezado y una fila por día, transacción o jornada | hoja (nombre o patrón), bloque opcional ("desde el texto X hasta Y"), fila de encabezado (la que contiene ciertos títulos), mapeo de columnas, formato de fecha y número |
| `tabla_meses` | Una hoja por mes (Cariló) | patrón del nombre de hoja (`MM-AAAA`) |
| `pdf_lineas` | PDF con una línea por día (Barcelona, City Bell) | patrón de línea con grupos con nombre (fecha, importe, tickets…), formato de número |
| `resumen_mensual` | Solo total del mes (Lima, Manila) | dónde está el total del mes |

**Plugins de extracción** (código específico, solo donde la estructura no es tabular). Su salida es la misma tabla canónica, así que la normalización sigue en la configuración:
- AEP/EZE: diario contable con debe/haber.
- Pilar: comprobantes agrupados bajo "FECHA:".
- Iguazú por turnos: Crystal Reports sin encabezados.
- Manila: números partidos en el texto del PDF.

### 3.2 Normalización (configuración por franquicia)

Pasa la tabla canónica a **días en la base comparable**:

1. Filtrar por local en archivos con varias franquicias (AEP/EZE, Chile SII).
2. Excluir filas (nulos, anulaciones con importe 0).
3. Restar filas (notas de crédito).
4. Correr al día de negocio (corte horario).
5. Elegir la columna comparable.
6. Aplicar el factor de impuestos si corresponde.
7. Sumar por día.
8. Redondear según la regla.

Cada paso deja traza por fila.

### 3.3 Controles (configuración)

Comparan lo normalizado con lo que el mismo archivo declara. Ejemplos:
- la fila "Total" o "Registros:";
- la hoja TOTALES;
- "Netas + IVA = Brutas";
- tickets contra los del pie de página.

Si no cierran dentro de la tolerancia (por defecto 0,01), sale una advertencia. No se corrige nada.

### 3.4 Salida

La salida es el mismo objeto `Lectura` de hoy, con días, notas y advertencias, así que **el comparador, la API, la pantalla y el Excel de T-401 no cambian**. Se agrega la traza.

## 4. Modelo de la configuración

Es un documento JSON versionado, uno vigente por franquicia y período. Se guarda en la base, no en el repo, porque es dato de negocio.

Ejemplo: Málaga con el formato "Declaración de Ventas".

```json
{
  "franquicia": "MALAGA",
  "version": 2,
  "vigente_desde": "2026-11-01",
  "comentario": "Málaga pasa al formato Declaración de Ventas (igual que Marbella)",
  "extraccion": {
    "lector": "tabla",
    "tipos_archivo": ["xlsx"],
    "hoja": { "patron": ".*" },
    "bloque": { "desde_texto": "Detalle diario", "hasta_texto": "Total" },
    "encabezado": { "contiene": ["Fecha", "Total sin IVA"] },
    "columnas": { "fecha": "Fecha", "tickets": "Tickets", "cubiertos": "Comensales" },
    "formato_fecha": "dd/mm/aaaa",
    "formato_numero": "es"
  },
  "identidad": {
    "buscar_texto_cerca_de": "NOMBRE DEL RESTAURANTE",
    "esperado": ["malaga"],
    "si_no_coincide": "advertir"
  },
  "normalizacion": {
    "importe": { "columna": "Total sin IVA", "base_origen": "sin_impuestos" },
    "incluye_propina": false,
    "incluye_service_charge": false,
    "excluir": [],
    "restar": [],
    "dia_negocio": null,
    "redondeo": "por_dia_2_decimales_half_up"
  },
  "controles": [
    { "tipo": "fila_total", "texto": "Total", "columna": "Total sin IVA", "tolerancia": 0.01 }
  ],
  "relevado": { "base": "VENTA_NETA" }
}
```

Otros casos, solo con lo que cambia:

```jsonc
// Cariló: una hoja por mes, montos con IVA, divisor que usa el propio franquiciado
"extraccion": { "lector": "tabla_meses", "hoja": { "patron": "{MM}-{AAAA}" }, "columnas": { "fecha": 1, "importe": 2 } },
"normalizacion": { "importe": { "columna": "importe", "base_origen": "con_impuestos", "divisor": 1.21 } },
"controles": [ { "tipo": "celda", "texto_cercano": "FACTURACION NETA", "compara": "total_normalizado" } ]

// Bogotá Zona G (Foodify): transacciones, corte del día de negocio, anulaciones en 0
"extraccion": { "lector": "tabla", "encabezado": { "contiene": ["Time Start", "Net"] }, "saltar_filas_con": ["PRINTED", "Page", "End of Report"] },
"normalizacion": { "importe": { "columna": "Net", "base_origen": "sin_impuestos" },
                   "dia_negocio": { "columna_hora": "Time Start", "corte": "05:00" },
                   "excluir": [ { "columna": "Net", "igual": 0 } ],
                   "tickets": "contar_filas" },
"controles": [ { "tipo": "fila_total", "texto": "Grand Totals", "columna": "Net" } ]

// Chile SII (Bonarda), franquicia EGANA: un libro con varios locales
"extraccion": { "lector": "tabla", "hoja": { "nombre": "BASE" } },
"local": { "columna": "Nombre POS", "valores": ["LCAP01_PE"] },
"normalizacion": { "importe": { "columnas_suma": ["Monto Exento", "Monto Neto"], "base_origen": "sin_impuestos" },
                   "excluir": [ { "columna": "Estado SII", "en": ["ANULADO", "ELIMINADO", "NO AUTORIZADO"] } ],
                   "restar": [ { "columna": "Tipo DTE", "en": ["61"], "ya_viene_negativo": true } ],
                   "asignar_nc_por_referencia": true },
"controles": [ { "tipo": "pivote", "hoja": "TD Al Paso & Egaña", "columna_pos": "LCAP01_PE" } ]

// Porto Alegre: lo declarado trae impuestos y no se puede normalizar; se compara contra total − propina
"normalizacion": { "importe": { "columna": "Faturamento Líquido", "base_origen": "con_impuestos", "divisor": null } },
"relevado": { "base": "TOTAL_MENOS_PROPINA" }
```

**Reglas del modelo:**
- **Validación con un esquema** (JSON Schema). Una configuración que no valida no se puede guardar.
- **`vigente_desde`.** Una franquicia puede cambiar de formato a mitad de año. Cada mes se audita con la versión vigente ese mes, y una auditoría vieja se rehace con su versión.
- **Versiones inmutables.** Una versión usada en una auditoría no se edita: cambiar algo crea una versión nueva.
- **Varias configuraciones por franquicia.** Mendoza (Simphony + Opera) y AEP/EZE (dos puntos de venta) tienen una configuración por archivo o fuente, y el resultado se suma por día como hoy.
- **La base del relevado pasa a la configuración.** Lo de Porto Alegre, que hoy está en código en `AuditoriaDDJJService.BaseRelevado`, queda explícito.

**Tablas nuevas** (migración, re-ejecutable):

| Tabla | Contenido |
|---|---|
| `audit.ConfigLecturaDDJJ` | ConfigId, FranquiciaId, Fuente (Simphony, Opera, PV 78…), Version, VigenteDesde, Json, Comentario, Usuario, Fecha, Activa |
| `audit.AuditoriaDDJJ` (existe) | se agregan ConfigIds usados y versión del motor |
| `audit.ConfigLecturaDDJJMuestra` (opcional, ver §9) | archivo de muestra por versión, para pruebas de regresión |

## 5. Trazabilidad (lo que se gana para regalías)

Cada día declarado guarda la lista de sus filas de origen, con este formato:

| Día | Origen | Importe original | Acción | Importe final |
|---|---|---|---|---|
| 03/10 | hoja BASE fila 1.204 (boleta 39 folio 88.120) | 15.210 | suma | 15.210 |
| 03/10 | hoja BASE fila 1.377 (NC 61 folio 2.031, ref. boleta 87.990) | −4.200 | resta (NC) | −4.200 |
| 03/10 | hoja BASE fila 1.401 (boleta folio 88.131) | 9.900 | excluida: anulada en el SII | 0 |

- El Excel de la auditoría suma una hoja **"Trazabilidad"**.
- La pantalla permite hacer click en un día y ver sus filas.
- Así se puede responder "¿de dónde salen los $X que declaró este día?" sin abrir el archivo.

## 6. Pantalla de administración

Va en Integración › **Lectura de DDJJ**, y solo la pueden editar los ADMIN.

1. **Lista de franquicias:** configuración vigente (versión, desde cuándo, lector), última auditoría, y el estado de cada una:
   - **por configuración**;
   - **por perfil de código** (todavía sin migrar);
   - **sin configuración**.
2. **Asistente para una configuración nueva o una versión nueva**, paso a paso:
   1. Subir un archivo de muestra del mes.
   2. **Estructura detectada:** hojas, primeras filas, encabezado propuesto y columnas de fecha e importes propuestas. Esto lo detecta con heurísticas determinísticas, como hoy: busca una fila con "fecha" y columnas mayormente numéricas.
   3. **Mapeo:** listas para elegir columna de fecha, columna comparable, tickets, cubiertos y local.
   4. **Normalización:**
      - base de origen (con o sin impuestos) y divisor;
      - propina y service charge;
      - reglas de exclusión y resta, armadas con listas (columna, operador, valores);
      - corte del día de negocio.
   5. **Controles:** qué total del archivo usar para controlar.
   6. **Vista previa:** días leídos, total, control contra el total impreso, la traza de dos o tres días y, si hay, la diferencia contra la versión anterior.
   7. **Guardar como versión nueva**, con comentario obligatorio. Queda registrado quién y cuándo.
3. **Historial de versiones:** las diferencias entre versiones y en qué auditorías se usó cada una.

**IA (opcional, fase 3), solo como sugerencia en el paso 2.** Si las heurísticas no encuentran la estructura, se puede pedir a un modelo que **proponga** un borrador de configuración. Reglas:
- se envían **solo los encabezados y unas filas de ejemplo anonimizadas**, nunca el archivo completo, por la confidencialidad de la marca y el acuerdo que se va a firmar;
- el borrador pasa por la misma vista previa y el usuario lo confirma;
- el número final siempre lo calcula el motor.

## 7. Qué queda en código y qué pasa a configuración

| Queda en código (genérico, se prueba una vez) | Pasa a configuración (por franquicia) |
|---|---|
| Lectores seguros (xlsx, xls, pdf, topes, sin fórmulas ni macros) | Hoja, bloque, encabezado, columnas |
| Lectores `tabla`, `tabla_meses`, `pdf_lineas`, `resumen_mensual` | Formatos de fecha y número |
| Plugins de extracción no tabulares (AEP/EZE, Pilar, Iguazú turnos, Manila) | Columna comparable, base de origen, divisor de impuestos |
| Motor de normalización (filtros, resta, corte, suma, redondeo, traza) | Exclusiones, restas, corte del día de negocio, local |
| Asignación de notas de crédito por referencia (Chile) como opción del motor | Identidad esperada (solo advierte) |
| Controles genéricos (fila total, celda, pivote, ecuación) | Qué controles correr y su tolerancia |
| Comparador, cotización USD, guardado, Excel (T-401, sin cambios) | Base del relevado (venta neta o total − propina) |

### Cómo migra cada perfil actual

| Perfil actual | Destino | Notas |
|---|---|---|
| TOAST_SALES_SUMMARY (Miami ×3) | config `tabla` | hoja "Sales by day" |
| MARBELLA_DECLARACION (Marbella, Málaga) | config `tabla` con bloque | el caso del hotfix: una configuración por franquicia, mismo lector |
| MARBELLA_JORNADAS | config `tabla` | varias filas por día; importes como texto ("5.249,79 €") |
| MALAGA_SERIES | config `tabla` | rectificativas negativas: suman como vienen |
| PORTO_ALEGRE_FATURAMENTO | config `tabla` | relevado TOTAL_MENOS_PROPINA |
| CARILO_DECLARACION | config `tabla_meses` | divisor 1,21 y control "FACTURACION NETA" |
| LA_PLATA_CARTA | config `tabla` | mes tomado del texto "ventas del mes de…" (opción del lector) |
| CHILE_AREAS_LIBRO | config `tabla` | control Netas + IVA = Brutas |
| MENDOZA_SIMPHONY_OPERA | 2 configs `tabla` (Simphony, Opera) | se suman por día |
| FOODIFY_TRANSACTIONS_SUMMARY (×3) | config `tabla` | corte 05:00, excluir Net 0, saltar pies de página |
| CHILE_LIBRO_VENTAS_SII (×4) | config `tabla` + opción `asignar_nc_por_referencia` | local por "Nombre POS" |
| INFOREST_VENTA_ANUAL_MESES (Lima ×2) | config `resumen_mensual` | divisor 1,105 y control "Venta neta" |
| BARCELONA_VENTAS_FECHA | config `pdf_lineas` | divisor 1,10 y control "Registros:" |
| CITY_BELL_CERTIFICACION | config `pdf_lineas` | divisor 1,21; acepta los dos formatos de número |
| ARRIBOS_DIARIO_VENTAS (AEP/EZE) | **plugin** + config | haber − debe; control con la hoja TOTALES |
| PILAR_SUBDIARIO_IVA | **plugin** + config | agrupado bajo "FECHA:" |
| IGUAZU_REPORTE_TURNOS / IGUAZU_LIBRO_IVA | **plugin** + config | dudas abiertas de T-401: qué columna tomar y el "no gravado" |
| MANILA_CONSOLIDATED_SALES | **plugin** + config | verificación aritmética del PDF |

En total, 14 de 18 pasan a configuración pura y 4 quedan como plugin de extracción, con la normalización igual en configuración.

## 8. Plan por fases

**Fase 0, ya (chico): identidad que advierte y no rechaza.**
- En los perfiles actuales, si la franquicia que dice el archivo no coincide con la elegida, se lee igual y sale una advertencia, en lugar de "es de otra franquicia".
- Con eso se evitan hotfixes como el de Málaga mientras se hace el resto.
- Excepción: los archivos de varias franquicias (AEP/EZE, Chile SII) siguen eligiendo su bloque.
- Esfuerzo: medio día.

**Fase 1: motor y configuración (sin pantalla).** 4 a 5 días.
- Tabla canónica, lectores `tabla` y `tabla_meses`, motor de normalización con traza, controles genéricos, esquema JSON, tablas `audit.ConfigLecturaDDJJ` y migración.
- **Precedencia:** si la franquicia tiene configuración vigente para el período, se usa; si no, el perfil de código de hoy.
- **Modo sombra:** con una configuración cargada, durante la transición se corren las dos lecturas. Si difieren en un solo centavo de un solo día, se usa el perfil, se advierte y se registra.
- Primeras franquicias migradas, configuraciones cargadas por script y revisadas: Miami, Marbella, Málaga, Porto Alegre, Cariló, Chile Áreas y Foodify.
- **Criterio de pase:** idénticas al centavo contra el perfil con los archivos de agosto, septiembre y octubre.

**Fase 2: pantalla de administración y trazabilidad.** 4 a 5 días.
- Lista de franquicias, asistente con detección heurística, vista previa, versiones.
- Hoja "Trazabilidad" en el Excel y detalle por día en pantalla.
- Migración de Mendoza, La Plata, Lima, Chile SII, Barcelona y City Bell (`pdf_lineas`).

**Fase 3: plugins y opcionales.** 3 a 4 días, más la IA si se aprueba.
- AEP/EZE, Pilar, Iguazú y Manila como plugins con normalización en configuración.
- Retiro de los perfiles de código ya migrados, después de dos meses de modo sombra sin diferencias.
- Asistente con IA solo si se aprueba §9.4.

**Pruebas en todas las fases:**
- Los tests actuales (77 del parser y los del comparador) siguen pasando.
- Cada configuración migrada tiene su test de regresión contra los archivos reales, que siguen fuera del repo (`AUDITORIA_FIXTURES`).

## 9. Decisiones para Emiliano / Infra

1. **Archivos de muestra por versión.** Guardarlos (cifrados, con acceso solo de ADMIN) permite re-probar cada cambio de configuración contra el archivo real. **Recomendación:** guardarlos, por la exactitud de regalías. Pero son datos confidenciales de la marca y entran en el acuerdo de confidencialidad. Alternativa: guardar solo la huella y re-probar a mano.
2. **Regla de redondeo.**
   - **Propuesta:** sumar por día los importes tal cual, aplicar el divisor de impuestos una vez por día y redondear a 2 decimales (half-up).
   - Hoy algunos perfiles dividen por día y otros por fila. Hay que fijar una y anotarla en el acuerdo con las franquicias.
3. **Quién edita configuraciones:** ¿solo ADMIN? ¿Se requiere un segundo aprobador para las que se usan en facturación?
4. **IA.** ¿Se usa para sugerir configuraciones? ¿Con qué proveedor? ¿Qué datos salen? (Propuesta: solo encabezados y filas anonimizadas, y nunca para calcular.)
5. **Dudas abiertas de T-401** que pasan a decidirse en la configuración, y quedan registradas con su versión:
   - Iguazú: qué columna tomar y si el "no gravado" cuenta como venta.
   - Chile: facturas a empresas vinculadas.
   - Lima: divisor 1,105.
