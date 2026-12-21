"""Carga de ROIs e máscaras de polígonos."""
from __future__ import annotations

import json

import cv2
import numpy as np


def load_rois(path: str = "config/rois.json") -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        rois = json.load(fh)
    if not isinstance(rois, dict) or not isinstance(rois.get("poligonos"), dict):
        raise ValueError(f"rois inválido em {path}: falta objeto 'poligonos'")
    return rois


def get_polygon(rois: dict, nome: str) -> np.ndarray:
    poly = None
    if isinstance(rois.get("poligonos"), dict) and nome in rois["poligonos"]:
        poly = rois["poligonos"][nome]
    elif isinstance(rois.get("extras"), dict) and nome in rois["extras"]:
        extra = rois["extras"][nome]
        if isinstance(extra, dict):
            extra = extra.get("poligono", extra.get("pontos"))
        poly = extra
    if not isinstance(poly, (list, tuple, np.ndarray)):
        raise KeyError(f"polígono '{nome}' não encontrado em rois")
    pts = np.asarray(poly, dtype=np.int32)
    if pts.ndim != 2 or pts.shape[1] != 2 or len(pts) < 3:
        raise ValueError(f"polígono '{nome}' inválido: esperado (N>=3, 2)")
    return pts


def polygon_mask(shape: tuple[int, int], pontos) -> np.ndarray:
    height, width = int(shape[0]), int(shape[1])
    pts = np.asarray(pontos, dtype=np.int32).reshape(-1, 2)
    mask = np.zeros((height, width), dtype=np.uint8)
    if len(pts) >= 3:
        cv2.fillPoly(mask, [pts], 1)
    return mask.astype(bool)
