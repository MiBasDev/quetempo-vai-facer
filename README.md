# ¿Que tempo vai facer? · ML con datos abiertos gallegos

Predicción de la temperatura media de **mañana** en cualquier estación de **MeteoGalicia**, entrenando un modelo bajo demanda con su API de datos abiertos — y retransmitiendo el entrenamiento **en directo** al navegador (Server-Sent Events), árbol a árbol.

**Demo**: https://quetempo-vai-facer.vercel.app (frontend en Vercel, API en Render — el plan gratuito puede tardar ~1 min en despertar).

## Cómo funciona

1. La web pide una estación; la API descarga 2 años de histórico diario (temperatura, lluvia, humedad, viento) de MeteoGalicia.
2. Ingeniería de features: las variables **de hoy**, sus valores de los 3 días anteriores, medias móviles (3, 7, 14 y 30 días), tendencias, amplitud térmica, anomalía sobre el mes y estacionalidad anual (seno/coseno).
3. El modelo predice **cuánto cambiará la temperatura mañana respecto a hoy**, en dos capas: una regresión lineal regularizada (Ridge) da la base y un Gradient Boosting pequeño aprende lo que la recta no capta. Los árboles se entrenan por tandas con `warm_start` y cada tanda emite un evento SSE: la web ve la curva empezar en el error de la recta y bajar con cada tanda.
4. El modelo se compara siempre contra el **baseline de persistencia** ("mañana hará lo mismo que hoy"), que a 1 día es durísimo de batir.
5. Los modelos se cachean 24 h por estación (`joblib`).

## Resultados

Validado en 10 estaciones de MeteoGalicia (costa e interior) con split temporal y, además, en 4 bloques de 90 días consecutivos (walk-forward):

| | MAE medio | mejora sobre persistencia | gana en |
|---|---|---|---|
| Persistencia ("mañana = hoy") | 1,35 °C | — | — |
| v1 (Gradient Boosting sobre la temperatura) | 1,83 °C | −36 % | 0 / 10 |
| **v2 (Ridge + boosting sobre el cambio)** | **1,18 °C** | **+12,8 %** | **10 / 10** |

En los 4 bloques walk-forward la v2 mejora un +9,7 % de media y gana en 40 de 40.

**Qué fallaba en la v1** (y es buena lección): el modelo solo veía días *anteriores* a hoy, mientras que la persistencia usa el dato de hoy, así que jugaba con un día de retraso; y además la predicción de "mañana" se calculaba desde ayer, porque al preparar los datos se descartaba la última fila (la de hoy no tiene "mañana" conocido todavía).

## Estructura

```
api.py                 rutas HTTP (FastAPI) — solo endpoints
app/
├── config.py          constantes: URLs, objetivo, hiperparámetros, caducidad
├── meteogalicia.py    cliente de la API de datos abiertos (estaciones e histórico)
├── features.py        ingeniería de features sobre el histórico
└── entrenamiento.py   entrenar, evaluar contra el baseline y construir la respuesta
web/
├── index.html         estructura de la página
├── css/estilos.css    estilos
└── js/                base, estaciones, gráficas SVG, resultado, predicción (SSE), arranque
entrenar.py            experimento original (v1) por terminal, con historico.csv de muestra
obtener_datos.py       descarga el histórico de cualquier estación a CSV
render.yaml            despliegue de la API en Render
```

## Ejecutar

```bash
python3 -m venv .venv
source .venv/bin/activate      # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn api:app --reload       # API en http://localhost:8000
npx serve web                  # web en http://localhost:3000
```

El experimento original por terminal (sin API ni web):

```bash
python obtener_datos.py --estacion 10124 --dias 730
python entrenar.py
```

## Decisiones técnicas

- **Split temporal, nunca aleatorio**: en series temporales, validar con datos del futuro es hacerse trampas.
- **Fechas ISO con cuidado**: `dayfirst=True` sobre fechas ISO ambiguas las corrompe (2026-06-12 → 6 de diciembre); se parsea ISO primero con fallback a dd/mm.
- **-9999 es el "sin dato" de MeteoGalicia**: se enmascara e interpola (máx. 3 días seguidos).
- **SSE en vez de WebSockets**: para progreso unidireccional servidor→navegador es más simple y pasa por cualquier proxy.

## Posibles mejoras

- Otras variables gallegas: caudal de ríos (Augas de Galicia), calidad del aire, mareas.
- Comparar con la predicción numérica oficial de MeteoGalicia (WRF).
- Predicción a varios días vista con incertidumbre por cuantiles.
