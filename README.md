# ¿Que tempo vai facer? · ML con datos abiertos gallegos

Predicción de la temperatura media de mañana en una estación de **MeteoGalicia** usando su API de datos abiertos. Datos locales = proyecto diferencial: nadie más en la pila de CVs tiene este.

## Pipeline
1. `obtener_datos.py` — descarga N días de histórico diario de una estación (temperatura, lluvia, humedad, viento).
2. `entrenar.py` — features de retardo (lags 1/2/7 días), media móvil y estacionalidad anual (seno/coseno) → Gradient Boosting.

## La parte que te hace parecer senior
El script compara siempre contra el **baseline de persistencia** ("mañana hará lo mismo que hoy"). En meteorología a 1 día ese baseline es durísimo de batir; documentar honestamente cuánto lo mejoras (o no) vale más en una entrevista que un MAE bonito sin contexto.

## Ejecutar

```bash
pip install -r requirements.txt
python obtener_datos.py --estacion 10124 --dias 730   # verifica el id en meteogalicia.gal
python entrenar.py
```

> Nota: comprueba el id de tu estación más cercana y el formato exacto de la respuesta en la web de MeteoGalicia — las APIs públicas cambian de vez en cuando.

## Mejoras
- Web con Astro/React en el portfolio: gráfica de predicción vs. real de los últimos 30 días.
- Otras variables gallegas: caudal de ríos (Augas de Galicia), calidad del aire, mareas.
- Comparar con la propia predicción numérica de MeteoGalicia: ¿cuánto pierde un modelo "de juguete" frente al WRF?
