"""Cliente de la API de datos abiertos de MeteoGalicia.

Única responsabilidad: obtener la lista de estaciones y el histórico
diario de una estación, y dejarlo limpio en un DataFrame/CSV.
"""
from __future__ import annotations

import json
import logging
import time
from datetime import date, timedelta

import pandas as pd
import requests
from fastapi import HTTPException

from app.config import DIAS_HISTORICO, DIR_DATOS, URL_DATOS, URL_ESTACIONES, VARIABLES

log = logging.getLogger("quetempo")

_cache_estaciones: list[dict] | None = None
_CSV_ESTACIONES = DIR_DATOS / "estaciones.json"  # última lista buena, por si MeteoGalicia cae

MENSAJE_CAIDA = ("Ahora mismo MeteoGalicia, la fuente de los datos meteorológicos, no responde. "
                 "No es cosa tuya: inténtalo de nuevo en un rato.")


class FuenteNoDisponible(HTTPException):
    """MeteoGalicia caída, lenta o devolviendo basura: 503 con un mensaje para personas."""

    def __init__(self):
        super().__init__(503, MENSAJE_CAIDA)


def _pedir_json(url: str, params: dict | None = None, lectura_s: int = 30):
    """GET con tiempo límite (5 s para conectar, `lectura_s` para responder).
    Cualquier fallo de red, HTTP o JSON se convierte en FuenteNoDisponible; el
    detalle técnico va al log, no a la cara del usuario."""
    try:
        resp = requests.get(url, params=params, timeout=(5, lectura_s))
        resp.raise_for_status()
        return resp.json()
    except (requests.RequestException, ValueError) as exc:
        log.warning("MeteoGalicia no disponible (%s): %s", url, exc)
        raise FuenteNoDisponible() from exc


def hace(segundos: float) -> str:
    """'hace 3 horas', 'hace 2 días'… para avisar de datos guardados."""
    minutos = int(segundos // 60)
    if minutos < 60:
        return f"hace {max(minutos, 1)} min"
    horas = minutos // 60
    if horas < 48:
        return f"hace {horas} hora{'s' if horas != 1 else ''}"
    return f"hace {horas // 24} días"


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
            lista = _extraer_estaciones(_pedir_json(URL_ESTACIONES))
            if not lista:
                log.error("El formato de la lista de estaciones ha cambiado; revisa _extraer_estaciones")
                raise FuenteNoDisponible()
            _CSV_ESTACIONES.write_text(json.dumps(lista, ensure_ascii=False))
            _cache_estaciones = lista
        except FuenteNoDisponible:
            # Si alguna vez la conseguimos, mejor la lista de ayer que nada.
            if not _CSV_ESTACIONES.exists():
                raise
            return sorted(json.loads(_CSV_ESTACIONES.read_text()), key=lambda e: e["nombre"])
    return sorted(_cache_estaciones, key=lambda e: e["nombre"])


def descargar_historico(id_est: str) -> pd.DataFrame:
    fin = date.today()
    ini = fin - timedelta(days=DIAS_HISTORICO)
    datos = _pedir_json(URL_DATOS, params={
        "idEst": id_est,
        "dataIni": ini.strftime("%d/%m/%Y"),
        "dataFin": fin.strftime("%d/%m/%Y"),
    }, lectura_s=60)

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
        raise HTTPException(502, "MeteoGalicia no tiene datos de esta estación ahora mismo. Prueba con otra.")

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


def historico_con_respaldo(id_est: str) -> tuple[pd.DataFrame, str | None]:
    """Descarga el histórico fresco; si MeteoGalicia no responde pero tenemos
    uno guardado, tira de él y devuelve un aviso con su antigüedad."""
    try:
        return descargar_historico(id_est), None
    except FuenteNoDisponible:
        csv = DIR_DATOS / f"{id_est}.csv"
        if not csv.exists():
            raise
        antiguedad = hace(time.time() - csv.stat().st_mtime)
        aviso = f"MeteoGalicia no responde ahora mismo: uso los datos guardados {antiguedad}."
        return pd.read_csv(csv, parse_dates=["fecha"], index_col="fecha"), aviso


def cargar_historico(id_est: str) -> pd.DataFrame:
    """Histórico desde el CSV cacheado; lo descarga si aún no existe."""
    csv = DIR_DATOS / f"{id_est}.csv"
    if not csv.exists():
        descargar_historico(id_est)
    return pd.read_csv(csv, parse_dates=["fecha"], index_col="fecha")
