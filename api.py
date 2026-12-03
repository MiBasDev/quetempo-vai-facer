"""
API de ¿Que tempo vai facer? — sirve a la UI web.

Endpoints:
  GET /estaciones           lista de estaciones de MeteoGalicia (cacheada)
  GET /prediccion/{id}      entrena (o carga de caché) el modelo y predice mañana
  GET /entrenar/{id}        lo mismo pero en directo (SSE): emite el progreso árbol a árbol
  GET /historico/{id}       últimos 30 días de temperatura para la gráfica

La lógica vive en app/ (config, meteogalicia, features, entrenamiento);
este archivo solo define las rutas HTTP.

Ejecutar:  uvicorn api:app --reload
"""
from __future__ import annotations

import json
import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from app.config import OBJETIVO
from app.entrenamiento import entrenar_generador
from app.meteogalicia import cargar_historico, obtener_estaciones

app = FastAPI(title="¿Que tempo vai facer?")
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])
log = logging.getLogger("quetempo")

# Lo que llega a la web siempre es una frase para personas; la traza, al log.
ERROR_INESPERADO = "Algo ha fallado de nuestro lado. Inténtalo de nuevo en un momento."


@app.exception_handler(Exception)
async def error_inesperado(_: Request, exc: Exception):
    log.exception("Error no controlado: %s", exc)
    return JSONResponse({"detail": ERROR_INESPERADO}, status_code=500,
                        headers={"Access-Control-Allow-Origin": "*"})


@app.get("/")
def raiz():
    return {
        "proyecto": "¿Que tempo vai facer?",
        "docs": "/docs",
        "autor": "https://miguelbastos.vercel.app",
    }


@app.get("/estaciones")
def estaciones():
    return obtener_estaciones()


@app.get("/prediccion/{id_est}")
def prediccion(id_est: str, forzar: bool = False):
    """Versión clásica (sin streaming): consume el generador y devuelve el final."""
    for evento in entrenar_generador(id_est, forzar):
        if evento["fase"] == "fin":
            return {k: v for k, v in evento.items() if k != "fase"}
    raise HTTPException(500, ERROR_INESPERADO)


@app.get("/entrenar/{id_est}")
def entrenar_en_vivo(id_est: str, forzar: bool = False):
    """Entrenamiento en directo vía Server-Sent Events: la web ve el modelo aprender."""
    def flujo():
        try:
            for evento in entrenar_generador(id_est, forzar):
                yield f"data: {json.dumps(evento)}\n\n"
        except HTTPException as exc:
            yield f"data: {json.dumps({'fase': 'error', 'detalle': exc.detail})}\n\n"
        except Exception as exc:  # noqa: BLE001
            log.exception("Fallo entrenando %s: %s", id_est, exc)
            yield f"data: {json.dumps({'fase': 'error', 'detalle': ERROR_INESPERADO})}\n\n"

    return StreamingResponse(flujo(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


@app.get("/historico/{id_est}")
def historico(id_est: str, dias: int = 30):
    df = cargar_historico(id_est).tail(dias)
    if OBJETIVO not in df.columns:
        raise HTTPException(422, "Esta estación no mide temperatura")
    serie = df[OBJETIVO].dropna()
    return {
        "fechas": [d.strftime("%Y-%m-%d") for d in serie.index],
        "temperaturas": [round(float(v), 1) for v in serie],
    }
