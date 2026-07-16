"""Ingeniería de features sobre el histórico diario.

Única responsabilidad: convertir el DataFrame crudo en la matriz que
consume el modelo (lags, media móvil, estacionalidad) y el objetivo y.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from fastapi import HTTPException

from app.config import OBJETIVO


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
