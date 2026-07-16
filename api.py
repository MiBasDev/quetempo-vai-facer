"""
API de ¿Que tempo vai facer? — sirve a la UI web.

Endpoints:
  GET /estaciones           lista de estaciones de MeteoGalicia (cacheada)
  GET /prediccion/{id}      entrena (o carga de caché) el modelo y predice mañana
  GET /entrenar/{id}        lo mismo pero en directo (SSE): emite el progreso árbol a árbol
  GET /historico/{id}       últimos 30 días de temperatura para la gráfica

Los modelos se cachean en modelos/{id}.joblib con sus métricas; el histórico
crudo en data/{id}.csv. Primer uso de una estación: ~30-60 s; después, instantáneo.

Ejecutar:  uvicorn api:app --reload
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import requests
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error

URL_DATOS = "https://servizos.meteogalicia.gal/mgrss/observacion/datosDiariosEstacionsMeteo.action"
URL_ESTACIONES = "https://servizos.meteogalicia.gal/mgrss/observacion/listaEstacionsMeteo.action"
OBJETIVO = "TA_AVG_1.5m"
DIAS_HISTORICO = 730
CADUCIDAD_MODELO_H = 24  # reentrenar si el modelo tiene más de un día

Path("data").mkdir(exist_ok=True)
Path("modelos").mkdir(exist_ok=True)

app = FastAPI(title="¿Que tempo vai facer?")
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])


# ---------------- estaciones ----------------
_cache_estaciones: list[dict] | None = None

@app.get("/")
def raiz():
    return {
        "proyecto": "¿Que tempo vai facer?",
        "docs": "/docs",
        "autor": "https://miguelbastos.vercel.app",
    }

def _extraer_estaciones(datos) -> list[dict]:
    """El JSON de MeteoGalicia puede variar de forma; buscamos de forma defensiva
    cualquier lista de dicts con algo que parezca id y nombre de estación."""
    encontradas = []

    def recorrer(nodo):
        if isinstance(nodo, dict):
            claves = {k.lower(): k for k in nodo}
            id_k = next((claves[c] for c in ("idestacion", "idest", "id") if c in claves), None)
            nombre_k = next((claves[c] for c in ("estacion", "nome", "nombre", "name") if c in claves), None)
            if id_k and nombre_k:
                est = {"id": str(nodo[id_k]), "nombre": str(nodo[nombre_k])}
                for extra in ("concello", "provincia", "municipio"):
                    if extra in claves:
                        est[extra] = nodo[claves[extra]]
                encontradas.append(est)
            for v in nodo.values():
                recorrer(v)
        elif isinstance(nodo, list):
            for v in nodo:
                recorrer(v)

    recorrer(datos)
    # deduplicar por id conservando orden
    vistas, unicas = set(), []
    for e in encontradas:
        if e["id"] not in vistas:
            vistas.add(e["id"])
            unicas.append(e)
    return unicas


@app.get("/estaciones")
def estaciones():
    global _cache_estaciones
    if _cache_estaciones is None:
        try:
            resp = requests.get(URL_ESTACIONES, timeout=30)
            resp.raise_for_status()
            _cache_estaciones = _extraer_estaciones(resp.json())
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(502, f"No pude obtener las estaciones de MeteoGalicia: {exc}")
        if not _cache_estaciones:
            raise HTTPException(502, "El formato de la lista de estaciones ha cambiado; revisa _extraer_estaciones")
    return sorted(_cache_estaciones, key=lambda e: e["nombre"])


# ---------------- datos e ingeniería de features ----------------
def descargar_historico(id_est: str) -> pd.DataFrame:
    from datetime import date, timedelta
    fin = date.today()
    ini = fin - timedelta(days=DIAS_HISTORICO)
    resp = requests.get(URL_DATOS, params={
        "idEst": id_est,
        "dataIni": ini.strftime("%d/%m/%Y"),
        "dataFin": fin.strftime("%d/%m/%Y"),
    }, timeout=120)
    resp.raise_for_status()
    datos = resp.json()

    filas = []
    for dia in datos.get("listDatosDiarios", []):
        fila = {"fecha": dia.get("data")}
        for est in dia.get("listaEstacions", []):
            for medida in est.get("listaMedidas", []):
                cod = medida.get("codigoParametro")
                if cod in ("TA_AVG_1.5m", "TA_MAX_1.5m", "TA_MIN_1.5m",
                           "PP_SUM_1.5m", "HR_AVG_1.5m", "VV_AVG_2m"):
                    fila[cod] = medida.get("valor")
        filas.append(fila)
    if not filas:
        raise HTTPException(502, "MeteoGalicia no devolvió datos para esa estación")

    df = pd.DataFrame(filas)
    # MeteoGalicia devuelve fechas ISO (AAAA-MM-DD). ¡Ojo!: dayfirst=True sobre
    # fechas ISO ambiguas las interpreta como año-DÍA-mes (2026-06-12 → 6 dic).
    # Probamos ISO primero y solo caemos a dd/mm si la API cambiara de formato.
    fechas = pd.to_datetime(df["fecha"], format="ISO8601", errors="coerce")
    if fechas.isna().mean() > 0.5:
        fechas = pd.to_datetime(df["fecha"], dayfirst=True, format="mixed", errors="coerce")
    df["fecha"] = fechas
    df = df.dropna(subset=["fecha"]).sort_values("fecha").set_index("fecha")
    df = df.apply(pd.to_numeric, errors="coerce")
    # -9999 es el "sin dato" de MeteoGalicia
    df = df.mask(df < -100).interpolate(limit=3)
    df.to_csv(f"data/{id_est}.csv")
    return df


def preparar(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    if OBJETIVO not in df.columns:
        raise HTTPException(422, "Esta estación no mide temperatura del aire a 1.5m; elige otra")
    dia = df.index.dayofyear
    df = df.copy()
    df["sin_anual"] = np.sin(2 * np.pi * dia / 365.25)
    df["cos_anual"] = np.cos(2 * np.pi * dia / 365.25)
    for col in [c for c in df.columns if c.startswith(("TA_", "PP_", "HR_", "VV_"))]:
        for lag in (1, 2, 7):
            df[f"{col}_lag{lag}"] = df[col].shift(lag)
    df["media_7d"] = df[OBJETIVO].rolling(7).mean()
    df["y"] = df[OBJETIVO].shift(-1)
    features = [c for c in df.columns if "lag" in c or c in ("sin_anual", "cos_anual", "media_7d")]
    return df.dropna(subset=features + ["y"], how="any"), features


TOTAL_ARBOLES = 300
PASO_ARBOLES = 10  # árboles por tanda: cada tanda emite un evento de progreso


def _respuesta(id_est: str, paquete: dict) -> dict:
    """Construye el JSON final (predicción de mañana + métricas del paquete)."""
    csv = Path(f"data/{id_est}.csv")
    if not csv.exists():
        descargar_historico(id_est)
    df = pd.read_csv(csv, parse_dates=["fecha"], index_col="fecha")
    listo, _ = preparar(df)
    ultimo = listo.iloc[[-1]]
    pred = float(paquete["modelo"].predict(ultimo[paquete["features"]])[0])
    return {
        "estacion": id_est,
        "prediccion_manana": round(pred, 1),
        "hoy": round(float(ultimo[OBJETIVO].iloc[0]), 1),
        "fecha_base": ultimo.index[0].strftime("%Y-%m-%d"),
        "mae_modelo": paquete["mae_modelo"],
        "mae_persistencia": paquete["mae_persistencia"],
        "mejora_pct": round((1 - paquete["mae_modelo"] / paquete["mae_persistencia"]) * 100, 1),
        "importancia": paquete["importancia"],
        "curva_arboles": paquete["curva_arboles"],
        "curva_mae": paquete["curva_mae"],
        "test_fechas": paquete["test_fechas"],
        "test_real": paquete["test_real"],
        "test_pred": paquete["test_pred"],
    }


def _entrenar_generador(id_est: str, forzar: bool = False):
    """Entrena por tandas (warm_start) y va emitiendo eventos de progreso.

    El último evento siempre es {"fase": "fin", ...respuesta completa...}.
    La curva de aprendizaje sale del propio entrenamiento incremental."""
    ruta = Path(f"modelos/{id_est}.joblib")
    if forzar:
        ruta.unlink(missing_ok=True)
    if ruta.exists() and time.time() - ruta.stat().st_mtime < CADUCIDAD_MODELO_H * 3600:
        yield {"fase": "cache"}
        yield {"fase": "fin", **_respuesta(id_est, joblib.load(ruta))}
        return

    yield {"fase": "descarga"}
    df = descargar_historico(id_est)
    yield {"fase": "features", "dias": int(len(df))}
    listo, features = preparar(df)
    if len(listo) < 120:
        raise HTTPException(422, f"Histórico insuficiente ({len(listo)} días útiles); elige otra estación")

    corte = int(len(listo) * 0.8)
    train, test = listo.iloc[:corte], listo.iloc[corte:]
    mae_persistencia = float(mean_absolute_error(test["y"], test[OBJETIVO]))
    yield {
        "fase": "inicio_entrenamiento",
        "dias_train": int(len(train)),
        "dias_test": int(len(test)),
        "mae_persistencia": round(mae_persistencia, 2),
        "total": TOTAL_ARBOLES,
    }

    curva_arboles, curva_mae = [], []
    modelo = GradientBoostingRegressor(n_estimators=PASO_ARBOLES, max_depth=3,
                                       learning_rate=0.05, warm_start=True)
    for n in range(PASO_ARBOLES, TOTAL_ARBOLES + 1, PASO_ARBOLES):
        modelo.n_estimators = n
        modelo.fit(train[features], train["y"])  # warm_start: solo añade árboles nuevos
        mae_n = float(mean_absolute_error(test["y"], modelo.predict(test[features])))
        curva_arboles.append(n)
        curva_mae.append(round(mae_n, 3))
        yield {"fase": "entrenando", "arboles": n, "total": TOTAL_ARBOLES, "mae": round(mae_n, 3)}

    pred_test = modelo.predict(test[features])
    mae_modelo = float(mean_absolute_error(test["y"], pred_test))
    importancia = sorted(zip(features, modelo.feature_importances_), key=lambda t: -t[1])[:6]

    paquete = {
        "modelo": modelo,
        "features": features,
        "mae_modelo": round(mae_modelo, 2),
        "mae_persistencia": round(mae_persistencia, 2),
        "importancia": [{"feature": f, "peso": round(float(p), 3)} for f, p in importancia],
        "dias_entrenamiento": len(train),
        "dias_test": len(test),
        "curva_arboles": curva_arboles,
        "curva_mae": curva_mae,
        # test reciente para la gráfica predicción vs. real
        "test_fechas": [d.strftime("%Y-%m-%d") for d in test.index[-30:]],
        "test_real": [round(float(v), 1) for v in test["y"].iloc[-30:]],
        "test_pred": [round(float(v), 1) for v in pred_test[-30:]],
    }
    joblib.dump(paquete, ruta)
    yield {"fase": "fin", **_respuesta(id_est, paquete)}


# ---------------- endpoints principales ----------------
@app.get("/prediccion/{id_est}")
def prediccion(id_est: str, forzar: bool = False):
    """Versión clásica (sin streaming): consume el generador y devuelve el final."""
    for evento in _entrenar_generador(id_est, forzar):
        if evento["fase"] == "fin":
            return {k: v for k, v in evento.items() if k != "fase"}
    raise HTTPException(500, "El entrenamiento no llegó a completarse")


@app.get("/entrenar/{id_est}")
def entrenar_en_vivo(id_est: str, forzar: bool = False):
    """Entrenamiento en directo vía Server-Sent Events: la web ve el modelo aprender."""
    def flujo():
        try:
            for evento in _entrenar_generador(id_est, forzar):
                yield f"data: {json.dumps(evento)}\n\n"
        except HTTPException as exc:
            yield f"data: {json.dumps({'fase': 'error', 'detalle': exc.detail})}\n\n"
        except Exception as exc:  # noqa: BLE001
            yield f"data: {json.dumps({'fase': 'error', 'detalle': str(exc)})}\n\n"

    return StreamingResponse(flujo(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


@app.get("/historico/{id_est}")
def historico(id_est: str, dias: int = 30):
    csv = Path(f"data/{id_est}.csv")
    if not csv.exists():
        descargar_historico(id_est)
    df = pd.read_csv(csv, parse_dates=["fecha"], index_col="fecha").tail(dias)
    if OBJETIVO not in df.columns:
        raise HTTPException(422, "Esta estación no mide temperatura")
    serie = df[OBJETIVO].dropna()
    return {
        "fechas": [d.strftime("%Y-%m-%d") for d in serie.index],
        "temperaturas": [round(float(v), 1) for v in serie],
    }