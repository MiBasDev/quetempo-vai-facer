"""Cliente de la API de datos abiertos de MeteoGalicia.

Única responsabilidad: obtener la lista de estaciones y el histórico
diario de una estación, y dejarlo limpio en un DataFrame/CSV.
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import requests
from fastapi import HTTPException

from app.config import DIAS_HISTORICO, DIR_DATOS, URL_DATOS, URL_ESTACIONES, VARIABLES

_cache_estaciones: list[dict] | None = None


def _extraer_estaciones(datos) -> list[dict]:
    """El JSON de MeteoGalicia puede variar de forma; buscamos de forma defensiva
    cualquier lista de dicts con algo que parezca id y nombre de estación."""
    encontradas = []

    def recorrer(nodo):
        if isinstance(nodo, dict):
            claves = {k.lower(): k for k in nodo}
            id_k = next((claves[c] for c in ("idestacion", "idest", "id") if c in claves), None)
            nombre_k = next((claves[c] for c in ("estacion", "nome", "nombre", "name") if c in claves), None)
            if id_k and nombre_k:
                est = {"id": str(nodo[id_k]), "nombre": str(nodo[nombre_k])}
                for extra in ("concello", "provincia", "municipio"):
                    if extra in claves:
                        est[extra] = nodo[claves[extra]]
                encontradas.append(est)
            for v in nodo.values():
                recorrer(v)
        elif isinstance(nodo, list):
            for v in nodo:
                recorrer(v)

    recorrer(datos)
    # deduplicar por id conservando orden
    vistas, unicas = set(), []
    for e in encontradas:
        if e["id"] not in vistas:
            vistas.add(e["id"])
            unicas.append(e)
    return unicas


def obtener_estaciones() -> list[dict]:
    """Lista de estaciones, cacheada en memoria durante la vida del proceso."""
    global _cache_estaciones
    if _cache_estaciones is None:
        try:
            resp = requests.get(URL_ESTACIONES, timeout=30)
            resp.raise_for_status()
            _cache_estaciones = _extraer_estaciones(resp.json())
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(502, f"No pude obtener las estaciones de MeteoGalicia: {exc}")
        if not _cache_estaciones:
            raise HTTPException(502, "El formato de la lista de estaciones ha cambiado; revisa _extraer_estaciones")
    return sorted(_cache_estaciones, key=lambda e: e["nombre"])


def descargar_historico(id_est: str) -> pd.DataFrame:
    fin = date.today()
    ini = fin - timedelta(days=DIAS_HISTORICO)
    resp = requests.get(URL_DATOS, params={
        "idEst": id_est,
        "dataIni": ini.strftime("%d/%m/%Y"),
        "dataFin": fin.strftime("%d/%m/%Y"),
    }, timeout=120)
    resp.raise_for_status()
    datos = resp.json()

    filas = []
    for dia in datos.get("listDatosDiarios", []):
        fila = {"fecha": dia.get("data")}
        for est in dia.get("listaEstacions", []):
            for medida in est.get("listaMedidas", []):
                cod = medida.get("codigoParametro")
                if cod in VARIABLES:
                    fila[cod] = medida.get("valor")
        filas.append(fila)
    if not filas:
        raise HTTPException(502, "MeteoGalicia no devolvió datos para esa estación")

    df = pd.DataFrame(filas)
    # MeteoGalicia devuelve fechas ISO (AAAA-MM-DD). ¡Ojo!: dayfirst=True sobre
    # fechas ISO ambiguas las interpreta como año-DÍA-mes (2026-06-12 → 6 dic).
    # Probamos ISO primero y solo caemos a dd/mm si la API cambiara de formato.
    fechas = pd.to_datetime(df["fecha"], format="ISO8601", errors="coerce")
    if fechas.isna().mean() > 0.5:
        fechas = pd.to_datetime(df["fecha"], dayfirst=True, format="mixed", errors="coerce")
    df["fecha"] = fechas
    df = df.dropna(subset=["fecha"]).sort_values("fecha").set_index("fecha")
    df = df.apply(pd.to_numeric, errors="coerce")
    # -9999 es el "sin dato" de MeteoGalicia
    df = df.mask(df < -100).interpolate(limit=3)
    df.to_csv(DIR_DATOS / f"{id_est}.csv")
    return df


def cargar_historico(id_est: str) -> pd.DataFrame:
    """Histórico desde el CSV cacheado; lo descarga si aún no existe."""
    csv = DIR_DATOS / f"{id_est}.csv"
    if not csv.exists():
        descargar_historico(id_est)
    return pd.read_csv(csv, parse_dates=["fecha"], index_col="fecha")
