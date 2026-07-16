# ¿Que tempo vai facer? · ML con datos abiertos gallegos

Predicción de la temperatura media de **mañana** en cualquier estación de **MeteoGalicia**, entrenando un modelo bajo demanda con su API de datos abiertos — y retransmitiendo el entrenamiento **en directo** al navegador (Server-Sent Events), árbol a árbol.

**Demo**: https://quetempo-vai-facer.vercel.app (frontend en Vercel, API en Render — el plan gratuito puede tardar ~1 min en despertar).

## Cómo funciona

1. La web pide una estación; la API descarga 2 años de histórico diario (temperatura, lluvia, humedad, viento) de MeteoGalicia.
2. Ingeniería de features: lags de 1/2/7 días, media móvil semanal y estacionalidad anual (seno/coseno).
3. Gradient Boosting entrenado por tandas con `warm_start`: cada tanda emite un evento SSE con el MAE en test, y la web pinta la curva de aprendizaje según crece el bosque.
4. El modelo se compara siempre contra el **baseline de persistencia** ("mañana hará lo mismo que hoy") — en meteorología a 1 día es un baseline durísimo, y la mejora (o no) se muestra honestamente en la UI.
5. Los modelos se cachean 24 h por estación (`joblib`); la primera petición de una estación tarda ~30-60 s, las siguientes son instantáneas.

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
