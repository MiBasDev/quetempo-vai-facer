"""Entrenamiento, evaluación contra el baseline y construcción de la respuesta.

Única responsabilidad: dado un id de estación, producir el modelo (con caché
en disco) y los eventos de progreso que consumen los endpoints.

Modelo (v2), en dos capas sobre el CAMBIO de mañana respecto a hoy:
1. Una regresión lineal regularizada (Ridge) da la base. Con dos años de
   datos diarios es lo que mejor generaliza.
2. Un Gradient Boosting pequeño aprende lo que la recta no capta (sus
   residuos). Se entrena por tandas con warm_start y cada tanda se retransmite:
   la curva empieza en el error de la recta (0 árboles) y los árboles la bajan.

Validado en 10 estaciones de MeteoGalicia y en 4 épocas del año: mejora a la
persistencia en todas (≈ +10-13 %), frente a la v1, que perdía siempre (−36 %).
"""
from __future__ import annotations

import time

import joblib
import numpy as np
import pandas as pd
from fastapi import HTTPException
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.metrics import mean_absolute_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.config import CADUCIDAD_MODELO_H, DIR_MODELOS, OBJETIVO, PASO_ARBOLES, TOTAL_ARBOLES
from app.features import con_objetivo, preparar
from app.meteogalicia import cargar_historico, historico_con_respaldo

VERSION_MODELO = 2  # súbelo si cambia el modelo: invalida los paquetes en caché


def predecir_delta(paquete: dict, X: pd.DataFrame) -> np.ndarray:
    return paquete["recta"].predict(X) + paquete["arboles"].predict(X)


def construir_respuesta(id_est: str, paquete: dict, aviso: str | None = None) -> dict:
    """Construye el JSON final (predicción de mañana + métricas del paquete)."""
    df = cargar_historico(id_est)
    listo, _ = preparar(df)
    hoy = listo.iloc[[-1]]  # el último día con datos: desde él se predice mañana
    t_hoy = float(hoy[OBJETIVO].iloc[0])
    pred = t_hoy + float(predecir_delta(paquete, hoy[paquete["features"]])[0])
    return {
        "estacion": id_est,
        "prediccion_manana": round(pred, 1),
        "hoy": round(t_hoy, 1),
        "fecha_base": hoy.index[0].strftime("%Y-%m-%d"),
        "mae_modelo": paquete["mae_modelo"],
        "mae_persistencia": paquete["mae_persistencia"],
        "mejora_pct": round((1 - paquete["mae_modelo"] / paquete["mae_persistencia"]) * 100, 1),
        "importancia": paquete["importancia"],
        "curva_arboles": paquete["curva_arboles"],
        "curva_mae": paquete["curva_mae"],
        "test_fechas": paquete["test_fechas"],
        "test_real": paquete["test_real"],
        "test_pred": paquete["test_pred"],
        "aviso": aviso,  # p. ej. "MeteoGalicia no responde: uso los datos guardados hace 3 horas"
    }


def _importancia(recta, features: list[str]) -> list[dict]:
    """Peso de cada variable en la recta (coeficientes sobre datos estandarizados)."""
    coef = np.abs(recta[-1].coef_)
    total = coef.sum() or 1.0
    top = sorted(zip(features, coef / total), key=lambda t: -t[1])[:6]
    return [{"feature": f, "peso": round(float(p), 3)} for f, p in top]


def entrenar_generador(id_est: str, forzar: bool = False):
    """Entrena por tandas (warm_start) y va emitiendo eventos de progreso.

    El último evento siempre es {"fase": "fin", ...respuesta completa...}."""
    ruta = DIR_MODELOS / f"{id_est}.joblib"
    if forzar:
        ruta.unlink(missing_ok=True)
    if ruta.exists() and time.time() - ruta.stat().st_mtime < CADUCIDAD_MODELO_H * 3600:
        paquete = joblib.load(ruta)
        if paquete.get("version") == VERSION_MODELO:
            yield {"fase": "cache"}
            yield {"fase": "fin", **construir_respuesta(id_est, paquete)}
            return

    yield {"fase": "descarga"}
    df, aviso = historico_con_respaldo(id_est)
    if aviso:
        yield {"fase": "aviso", "detalle": aviso}
    yield {"fase": "features", "dias": int(len(df))}
    listo, features = preparar(df)
    datos = con_objetivo(listo)
    if len(datos) < 120:
        raise HTTPException(422, f"Histórico insuficiente ({len(datos)} días útiles); elige otra estación")

    # Split temporal: se entrena con el pasado y se evalúa con lo más reciente.
    corte = int(len(datos) * 0.8)
    train, test = datos.iloc[:corte], datos.iloc[corte:]
    mae_persistencia = float(mean_absolute_error(test["y"], test[OBJETIVO]))
    yield {
        "fase": "inicio_entrenamiento",
        "dias_train": int(len(train)),
        "dias_test": int(len(test)),
        "mae_persistencia": round(mae_persistencia, 2),
        "total": TOTAL_ARBOLES,
    }

    # 1) La recta
    recta = make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(-2, 3, 30)))
    recta.fit(train[features], train["delta"])
    base_train = recta.predict(train[features])
    base_test = recta.predict(test[features])
    mae_recta = float(mean_absolute_error(test["y"], test[OBJETIVO] + base_test))
    curva_arboles, curva_mae = [0], [round(mae_recta, 3)]
    yield {"fase": "entrenando", "arboles": 0, "total": TOTAL_ARBOLES, "mae": round(mae_recta, 3)}

    # 2) Los árboles, sobre lo que la recta no explica
    arboles = GradientBoostingRegressor(
        n_estimators=PASO_ARBOLES, max_depth=2, learning_rate=0.02, subsample=0.8,
        min_samples_leaf=25, loss="huber", warm_start=True, random_state=0,
    )
    residuo = train["delta"] - base_train
    for n in range(PASO_ARBOLES, TOTAL_ARBOLES + 1, PASO_ARBOLES):
        arboles.n_estimators = n
        arboles.fit(train[features], residuo)  # warm_start: solo añade árboles nuevos
        pred_n = test[OBJETIVO] + base_test + arboles.predict(test[features])
        mae_n = float(mean_absolute_error(test["y"], pred_n))
        curva_arboles.append(n)
        curva_mae.append(round(mae_n, 3))
        yield {"fase": "entrenando", "arboles": n, "total": TOTAL_ARBOLES, "mae": round(mae_n, 3)}

    pred_test = test[OBJETIVO] + base_test + arboles.predict(test[features])
    mae_modelo = float(mean_absolute_error(test["y"], pred_test))

    paquete = {
        "version": VERSION_MODELO,
        "recta": recta,
        "arboles": arboles,
        "features": features,
        "mae_modelo": round(mae_modelo, 2),
        "mae_persistencia": round(mae_persistencia, 2),
        "importancia": _importancia(recta, features),
        "dias_entrenamiento": len(train),
        "dias_test": len(test),
        "curva_arboles": curva_arboles,
        "curva_mae": curva_mae,
        # test reciente para la gráfica predicción vs. real
        "test_fechas": [d.strftime("%Y-%m-%d") for d in test.index[-30:]],
        "test_real": [round(float(v), 1) for v in test["y"].iloc[-30:]],
        "test_pred": [round(float(v), 1) for v in pred_test.iloc[-30:]],
    }
    joblib.dump(paquete, ruta)
    yield {"fase": "fin", **construir_respuesta(id_est, paquete, aviso)}
