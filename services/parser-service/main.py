"""
Parser Service - FastAPI Microservice
Procesa archivos TXT con parsers Python y devuelve JSON para ingesta.
"""
from fastapi import FastAPI, UploadFile, File, HTTPException, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import uvicorn

from parsers.registry import ParserRegistry
from auditoria.registro import leer_archivos as auditoria_leer_archivos, catalogo as auditoria_catalogo


app = FastAPI(
    title="Parser Service",
    description="Microservicio para parsear archivos de diferentes POS systems",
    version="1.1.0"
)

# CORS - Allow backend to call this service
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ParserInfo(BaseModel):
    code: str
    name: str
    extensions: List[str]


class ParsePreview(BaseModel):
    franchise_code: Optional[str] = None
    franchise_name: Optional[str] = None
    business_date: Optional[str] = None
    ticket_count: int = 0
    net_sales_amount: float = 0
    tax_amount: float = 0
    currency: str = "USD"


class ParseFileResult(BaseModel):
    success: bool
    filename: str
    preview: Optional[ParsePreview] = None
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class ParseBatchResult(BaseModel):
    total_files: int
    successful: int
    failed: int
    results: List[ParseFileResult]


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str


@app.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(status="healthy", service="parser-service", version="1.1.0")


@app.get("/parsers", response_model=List[ParserInfo])
async def list_parsers():
    return ParserRegistry.list_all()


@app.post("/parse", response_model=ParseFileResult)
async def parse_file(file: UploadFile = File(...), parser_code: str = Form(...)):
    parser = ParserRegistry.get(parser_code)
    if not parser:
        raise HTTPException(status_code=400, detail=f"Parser not found: {parser_code}")

    filename = file.filename or "unknown.txt"
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in parser.extensions:
        return ParseFileResult(success=False, filename=filename,
            error=f"Invalid file extension. Parser {parser_code} supports: {parser.extensions}")

    try:
        content = await file.read()
        content_str = content.decode("utf-8", errors="ignore")
        result = parser.parse(content_str, filename)
        if result.success:
            preview = ParsePreview(**result.preview) if result.preview else None
            return ParseFileResult(success=True, filename=filename, preview=preview, data=result.data)
        else:
            return ParseFileResult(success=False, filename=filename, error=result.error)
    except Exception as e:
        return ParseFileResult(success=False, filename=filename, error=f"Error: {str(e)}")


@app.post("/parse-batch", response_model=ParseBatchResult)
async def parse_batch(files: List[UploadFile] = File(...), parser_code: str = Form(...)):
    parser = ParserRegistry.get(parser_code)
    if not parser:
        raise HTTPException(status_code=400, detail=f"Parser not found: {parser_code}")

    results = []
    successful = 0
    failed = 0

    for file in files:
        filename = file.filename or "unknown.txt"
        ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if ext not in parser.extensions:
            results.append(ParseFileResult(success=False, filename=filename, error=f"Invalid extension"))
            failed += 1
            continue
        try:
            content = await file.read()
            content_str = content.decode("utf-8", errors="ignore")
            result = parser.parse(content_str, filename)
            if result.success:
                preview = ParsePreview(**result.preview) if result.preview else None
                results.append(ParseFileResult(success=True, filename=filename, preview=preview, data=result.data))
                successful += 1
            else:
                results.append(ParseFileResult(success=False, filename=filename, error=result.error))
                failed += 1
        except Exception as e:
            results.append(ParseFileResult(success=False, filename=filename, error=f"Error: {str(e)}"))
            failed += 1

    return ParseBatchResult(total_files=len(files), successful=successful, failed=failed, results=results)


@app.post("/parse-toast-combined", response_model=ParseFileResult)
async def parse_toast_combined(
    html_file: UploadFile = File(..., description="HTML Order Details file"),
    csv_zip: UploadFile = File(None, description="Optional ZIP with CSV summaries")
):
    """Parse Toast with HTML + CSV validation."""
    from parsers.toast_combined_parser import ToastCombinedParserImpl

    parser = ToastCombinedParserImpl()
    filename = html_file.filename or "unknown.html"

    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in [".html", ".htm"]:
        return ParseFileResult(success=False, filename=filename, error=f"Must be .html or .htm")

    try:
        html_content = await html_file.read()
        html_str = html_content.decode("utf-8", errors="ignore")

        csv_zip_content = None
        if csv_zip and csv_zip.filename:
            csv_zip_content = await csv_zip.read()

        result = parser.parse(html_str, filename, csv_zip_content=csv_zip_content)

        if result.success:
            preview = ParsePreview(**result.preview) if result.preview else None
            return ParseFileResult(success=True, filename=filename, preview=preview, data=result.data)
        else:
            return ParseFileResult(success=False, filename=filename, error=result.error)
    except Exception as e:
        return ParseFileResult(success=False, filename=filename, error=f"Error: {str(e)}")


@app.post("/conciliacion-toast")
async def conciliacion_toast(
    html_file: UploadFile = File(..., description="HTML Order Details file"),
    csv_zip: UploadFile = File(..., description="ZIP del Sales Summary del mismo rango")
):
    """Excel de conciliación Order Details vs Sales Summary (no carga nada)."""
    from fastapi.responses import Response
    from parsers.toast_combined_parser import ToastCombinedParserImpl
    from parsers.toast_conciliacion import armar_excel

    filename = html_file.filename or "toast_order_details.html"
    html_str = (await html_file.read()).decode("utf-8", errors="ignore")
    zip_content = await csv_zip.read()

    result = ToastCombinedParserImpl().parse(html_str, filename, csv_zip_content=zip_content)
    if not result.success:
        return ParseFileResult(success=False, filename=filename, error=result.error)

    nombre = filename.rsplit(".", 1)[0].replace("toast_order_details", "Conciliacion_Toast") + ".xlsx"
    return Response(
        content=armar_excel(result.data, zip_content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )



# ------------------------------------------------------------ Auditoría DDJJ (T-401)

MAX_ARCHIVOS_AUDITORIA = 20


@app.get("/auditoria/perfiles")
async def auditoria_perfiles():
    """Perfiles de lectura de DDJJ disponibles (formato y franquicias que cubre cada uno)."""
    return auditoria_catalogo()


@app.post("/auditoria/leer")
async def auditoria_leer(
    franquicia: str = Form(..., description="Código de dim.Franquicia"),
    anio: int = Form(...),
    mes: int = Form(...),
    archivos: List[UploadFile] = File(...),
):
    """Lee los archivos de la DDJJ de una franquicia y devuelve lo declarado por día (sin impuestos)."""
    if not 1 <= mes <= 12 or not 2000 <= anio <= 2100:
        raise HTTPException(status_code=400, detail="Período inválido")
    if len(archivos) > MAX_ARCHIVOS_AUDITORIA:
        raise HTTPException(status_code=400, detail=f"Como máximo {MAX_ARCHIVOS_AUDITORIA} archivos")
    leidos = [((a.filename or 'archivo'), await a.read()) for a in archivos]
    return auditoria_leer_archivos(leidos, franquicia.strip().upper(), anio, mes)

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
