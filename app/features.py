"""Ingeniería de features sobre el histórico diario.

Única responsabilidad: convertir el DataFrame crudo en la matriz que
consume el modelo y el objetivo.

Claves (v2):
- Las variables del DÍA DE HOY entran como features. La v1 solo veía días
  anteriores, así que jugaba con un día de retraso frente a la persistencia
  ("mañana = hoy") y perdía siempre.
- El objetivo es el CAMBIO de mañana respecto a hoy (`delta`), no la
  temperatura absoluta: la persistencia queda dentro del modelo y este solo
  tiene que aprender cuánto sube o baja.
- Se devuelven también las filas sin objetivo (la de hoy): son las que se
  usan para predecir mañana.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from fastapi import HTTPException

from app.config import OBJETIVO


def preparar(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    if OBJETIVO not in df.columns:
        raise HTTPException(422, "Esta estación no mide temperatura del aire a 1.5m; elige otra")
    df = df.copy()
    t = df[OBJETIVO]
    dia = df.index.dayofyear
    df["sin_anual"] = np.sin(2 * np.pi * dia / 365.25)
    df["cos_anual"] = np.cos(2 * np.pi * dia / 365.25)

    base = [c for c in df.columns if c.startswith(("TA_", "PP_", "HR_", "VV_"))]
    features = ["sin_anual", "cos_anual", *base]  # ← las de hoy
    for col in base:
        for lag in (1, 2, 3):
            df[f"{col}_lag{lag}"] = df[col].shift(lag)
            features.append(f"{col}_lag{lag}")
    for ventana in (3, 7, 14, 30):
        df[f"media_{ventana}d"] = t.rolling(ventana).mean()
        features.append(f"media_{ventana}d")
    df["tend_1d"] = t - t.shift(1)
    df["tend_3d"] = t - t.shift(3)
    df["anomalia_30d"] = t - df["media_30d"]
    if "TA_MAX_1.5m" in df.columns and "TA_MIN_1.5m" in df.columns:
        df["amplitud"] = df["TA_MAX_1.5m"] - df["TA_MIN_1.5m"]
        features.append("amplitud")
    features += ["tend_1d", "tend_3d", "anomalia_30d"]

    df["y"] = t.shift(-1)          # temperatura media de mañana
    df["delta"] = df["y"] - t      # lo que aprende el modelo: el cambio
    return df.dropna(subset=features), features


def con_objetivo(listo: pd.DataFrame) -> pd.DataFrame:
    """Filas válidas para entrenar/evaluar (las que ya saben qué pasó mañana)."""
    return listo.dropna(subset=["y"])
