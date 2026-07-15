"""
Descarga histórico diario de una estación de MeteoGalicia (datos abiertos)
y lo guarda en CSV para entrenar el modelo.

API pública de observación de MeteoGalicia:
https://servizos.meteogalicia.gal/mgrss/observacion/datosDiariosEstacionsMeteo.action

Parámetros útiles:
  idEst    → id de estación (p. ej. 10124 = Vigo-Campus; consulta la lista en la web)
  dataIni  → dd/mm/aaaa
  dataFin  → dd/mm/aaaa

NOTA: verifica el id de tu estación más cercana en
https://www.meteogalicia.gal (Observación → Rede de estacións).
"""
import argparse
import csv
from datetime import date, timedelta

import requests

URL = "https://servizos.meteogalicia.gal/mgrss/observacion/datosDiariosEstacionsMeteo.action"


def descargar(id_estacion: str, dias: int, salida: str) -> None:
    fin = date.today()
    ini = fin - timedelta(days=dias)
    resp = requests.get(URL, params={
        "idEst": id_estacion,
        "dataIni": ini.strftime("%d/%m/%Y"),
        "dataFin": fin.strftime("%d/%m/%Y"),
    }, timeout=60)
    resp.raise_for_status()
    datos = resp.json()

    filas = []
    for dia in datos.get("listDatosDiarios", []):
        fila = {"fecha": dia.get("data")}
        for est in dia.get("listaEstacions", []):
            for medida in est.get("listaMedidas", []):
                codigo = medida.get("codigoParametro")
                if codigo in ("TA_AVG_1.5m", "TA_MAX_1.5m", "TA_MIN_1.5m",
                              "PP_SUM_1.5m", "HR_AVG_1.5m", "VV_AVG_2m"):
                    fila[codigo] = medida.get("valor")
        filas.append(fila)

    if not filas:
        raise SystemExit("La API no devolvió datos: revisa el id de estación.")

    campos = sorted({k for f in filas for k in f}, key=lambda c: (c != "fecha", c))
    with open(salida, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=campos)
        w.writeheader()
        w.writerows(filas)
    print(f"{len(filas)} días guardados en {salida}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--estacion", default="10124", help="id de estación MeteoGalicia")
    p.add_argument("--dias", type=int, default=730, help="días de histórico")
    p.add_argument("--salida", default="historico.csv")
    args = p.parse_args()
    descargar(args.estacion, args.dias, args.salida)
