"""Entrenamiento, evaluación contra el baseline y construcción de la respuesta.

Única responsabilidad: dado un id de estación, producir el modelo (con caché
en disco) y los eventos de progreso que consumen los endpoints.
"""
from __future__ import annotations

import time

import joblib
import pandas as pd
from fastapi import HTTPException
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error

from app.config import CADUCIDAD_MODELO_H, DIR_MODELOS, OBJETIVO, PASO_ARBOLES, TOTAL_ARBOLES
from app.features import preparar
from app.meteogalicia import cargar_historico, descargar_historico


def construir_respuesta(id_est: str, paquete: dict) -> dict:
    """Construye el JSON final (predicción de mañana + métricas del paquete)."""
    df = cargar_historico(id_est)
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


def entrenar_generador(id_est: str, forzar: bool = False):
    """Entrena por tandas (warm_start) y va emitiendo eventos de progreso.

    El último evento siempre es {"fase": "fin", ...respuesta completa...}.
    La curva de aprendizaje sale del propio entrenamiento incremental."""
    ruta = DIR_MODELOS / f"{id_est}.joblib"
    if forzar:
        ruta.unlink(missing_ok=True)
    if ruta.exists() and time.time() - ruta.stat().st_mtime < CADUCIDAD_MODELO_H * 3600:
        yield {"fase": "cache"}
        yield {"fase": "fin", **construir_respuesta(id_est, joblib.load(ruta))}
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
    yield {"fase": "fin", **construir_respuesta(id_est, paquete)}
