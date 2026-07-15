"""
Predice la temperatura media de MAÑANA en una estación gallega a partir
del histórico diario de MeteoGalicia (obtenido con obtener_datos.py).

Modelo: Gradient Boosting con features de retardo (lags) y estacionalidad.
Baseline honesto: "mañana hará lo mismo que hoy" (persistencia) — si no lo
bates, no tienes modelo. Esa comparación es la parte seria del proyecto.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error

OBJETIVO = "TA_AVG_1.5m"


def preparar(csv: str = "historico.csv") -> pd.DataFrame:
    df = pd.read_csv(csv, parse_dates=["fecha"], dayfirst=True)
    df = df.sort_values("fecha").set_index("fecha")
    df = df.apply(pd.to_numeric, errors="coerce").interpolate(limit=3)

    # estacionalidad anual codificada como seno/coseno
    dia = df.index.dayofyear
    df["sin_anual"] = np.sin(2 * np.pi * dia / 365.25)
    df["cos_anual"] = np.cos(2 * np.pi * dia / 365.25)

    # lags: lo que pasó hoy, ayer y hace una semana
    for col in [c for c in df.columns if c.startswith(("TA_", "PP_", "HR_", "VV_"))]:
        for lag in (1, 2, 7):
            df[f"{col}_lag{lag}"] = df[col].shift(lag)
    df["media_7d"] = df[OBJETIVO].rolling(7).mean()

    # objetivo: temperatura media de mañana
    df["y"] = df[OBJETIVO].shift(-1)
    return df.dropna()


def main() -> None:
    df = preparar()
    features = [c for c in df.columns if "lag" in c or c in ("sin_anual", "cos_anual", "media_7d")]

    # split temporal: nunca aleatorio en series temporales
    corte = int(len(df) * 0.8)
    train, test = df.iloc[:corte], df.iloc[corte:]

    modelo = GradientBoostingRegressor(n_estimators=300, max_depth=3, learning_rate=0.05)
    modelo.fit(train[features], train["y"])
    pred = modelo.predict(test[features])

    mae_modelo = mean_absolute_error(test["y"], pred)
    mae_persistencia = mean_absolute_error(test["y"], test[OBJETIVO])  # "mañana = hoy"

    print(f"MAE modelo:       {mae_modelo:.2f} °C")
    print(f"MAE persistencia: {mae_persistencia:.2f} °C")
    mejora = (1 - mae_modelo / mae_persistencia) * 100
    print(f"mejora sobre el baseline: {mejora:.1f}%")

    importancia = sorted(zip(features, modelo.feature_importances_),
                         key=lambda t: -t[1])[:8]
    print("\nfeatures más importantes:")
    for nombre, peso in importancia:
        print(f"  {peso:.3f}  {nombre}")

    # predicción para mañana con el último día disponible
    ultimo = df.iloc[[-1]][features]
    print(f"\npredicción para mañana: {modelo.predict(ultimo)[0]:.1f} °C")


if __name__ == "__main__":
    main()
