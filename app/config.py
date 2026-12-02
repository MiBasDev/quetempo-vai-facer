"""Constantes de configuración del proyecto."""
from pathlib import Path

URL_DATOS = "https://servizos.meteogalicia.gal/mgrss/observacion/datosDiariosEstacionsMeteo.action"
URL_ESTACIONES = "https://servizos.meteogalicia.gal/mgrss/observacion/listaEstacionsMeteo.action"

OBJETIVO = "TA_AVG_1.5m"
VARIABLES = ("TA_AVG_1.5m", "TA_MAX_1.5m", "TA_MIN_1.5m",
             "PP_SUM_1.5m", "HR_AVG_1.5m", "VV_AVG_2m")

DIAS_HISTORICO = 730
CADUCIDAD_MODELO_H = 24  # reentrenar si el modelo tiene más de un día

TOTAL_ARBOLES = 150  # árboles que corrigen a la recta (v2)
PASO_ARBOLES = 10  # árboles por tanda: cada tanda emite un evento de progreso

DIR_DATOS = Path("data")
DIR_MODELOS = Path("modelos")
DIR_DATOS.mkdir(exist_ok=True)
DIR_MODELOS.mkdir(exist_ok=True)
