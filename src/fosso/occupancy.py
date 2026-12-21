"""Ocupação do fosso (% de 0 a 100) por cobertura de material ou por altura livre.

Schema de saída: fosso.occupancy.v1 (ver fosso.contracts.occupancy_payload).
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from .contracts import OccupancySample, occupancy_payload

COBERTURA = "cobertura"
ALTURA = "altura"
METHODS = (COBERTURA, ALTURA)

DEFAULTS: dict[str, Any] = {
    "sample_interval_s": 1.0,
    # Segmentação material x estrutura (calibrada em quadros-chave do vídeo real).
    "std_ksize": 11,
    "std_thresh": 34.0,
    "chroma_thresh": 10.0,
    "color_min_std": 12.0,
    "open_ksize": 3,
    "close_ksize": 7,
    "min_component_px": 120,
    # Altura: fração vertical preenchida por coluna (borda livre até o topo do material).
    "height_min_run": 5,
    "height_min_col_px": 15,
    # Suavização temporal: mediana (~21 s) seguida de EMA (~10 s).
    "median_window_s": 21.0,
    "ema_alpha": 0.1,
}


def polygon_mask(shape: tuple[int, int], pontos: Any) -> np.ndarray:
    """Máscara booleana (H, W) de um polígono [[x, y], ...]."""
    mask = np.zeros(shape, dtype=np.uint8)
    pts = np.asarray(pontos, dtype=np.int32)
    if pts.ndim != 2 or pts.shape[0] < 3:
        raise ValueError("polígono do fosso inválido (mínimo 3 pontos)")
    cv2.fillPoly(mask, [pts], 1)
    return mask.astype(bool)


def roi_polygon(rois: dict) -> np.ndarray:
    try:
        pontos = rois["poligonos"]["fosso"]
    except (KeyError, TypeError) as exc:
        raise ValueError("rois sem 'poligonos.fosso'") from exc
    return np.asarray(pontos, dtype=np.int32)


def segment_material(frame_bgr: np.ndarray, roi_mask: np.ndarray, config: dict | None = None) -> np.ndarray:
    """Máscara booleana de material (textura/energia de gradiente + cor em Lab) dentro do ROI."""
    p = {**DEFAULTS, **(config or {})}
    if frame_bgr.shape[:2] != roi_mask.shape:
        raise ValueError("frame e máscara do ROI com dimensões diferentes")
    ys, xs = np.where(roi_mask)
    out = np.zeros(roi_mask.shape, dtype=bool)
    if ys.size == 0:
        return out
    y0, y1, x0, x1 = int(ys.min()), int(ys.max()) + 1, int(xs.min()), int(xs.max()) + 1
    crop = frame_bgr[y0:y1, x0:x1]
    sub_mask = roi_mask[y0:y1, x0:x1]

    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).astype(np.float32)
    k = int(p["std_ksize"])
    mean = cv2.boxFilter(gray, -1, (k, k))
    mean_sq = cv2.boxFilter(gray * gray, -1, (k, k))
    local_std = np.sqrt(np.maximum(mean_sq - mean * mean, 0.0))
    lab = cv2.cvtColor(crop.astype(np.float32) / 255.0, cv2.COLOR_BGR2Lab)
    chroma = np.sqrt(lab[..., 1] ** 2 + lab[..., 2] ** 2)

    textured = local_std >= float(p["std_thresh"])
    colored = (chroma >= float(p["chroma_thresh"])) & (local_std >= float(p["color_min_std"]))
    mat = (textured | colored) & sub_mask

    m8 = mat.astype(np.uint8)
    ko = int(p["open_ksize"])
    kc = int(p["close_ksize"])
    if ko > 1:
        m8 = cv2.morphologyEx(m8, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ko, ko)))
    if kc > 1:
        m8 = cv2.morphologyEx(m8, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kc, kc)))

    n, labels, stats, _ = cv2.connectedComponentsWithStats(m8, connectivity=8)
    min_area = int(p["min_component_px"])
    keep = np.zeros(n, dtype=bool)
    if n > 1:
        keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= min_area
    cleaned = keep[labels] & sub_mask
    out[y0:y1, x0:x1] = cleaned
    return out


def coverage_pct(material: np.ndarray, roi_mask: np.ndarray) -> float:
    """% de pixels do ROI cobertos por material (0-100)."""
    area = int(np.count_nonzero(roi_mask))
    if area == 0:
        raise ValueError("ROI do fosso vazio")
    return float(np.clip(100.0 * np.count_nonzero(material & roi_mask) / area, 0.0, 100.0))


def height_pct(material: np.ndarray, roi_mask: np.ndarray, config: dict | None = None) -> float:
    """% médio de altura preenchida por coluna do ROI (borda livre até o topo do material).

    Em cada coluna x do ROI, a altura útil vai do topo ao fundo do polígono; procura-se o
    primeiro trecho vertical contínuo de material e mede-se (fundo - contato) / altura.
    """
    p = {**DEFAULTS, **(config or {})}
    min_run = max(1, int(p["height_min_run"]))
    min_col = max(1, int(p["height_min_col_px"]))
    xs = np.where(roi_mask.any(axis=0))[0]
    if xs.size == 0:
        raise ValueError("ROI do fosso vazio")
    fracs = []
    kernel = np.ones(min_run, dtype=np.float32) / min_run
    for x in xs:
        col_roi = roi_mask[:, x]
        ys = np.where(col_roi)[0]
        if ys.size < min_col:
            continue
        y0, y1 = int(ys[0]), int(ys[-1])
        col_mat = (material[y0 : y1 + 1, x] & col_roi[y0 : y1 + 1]).astype(np.float32)
        if not col_mat.any():
            fracs.append(0.0)
            continue
        # Média móvel vertical: exige um trecho contínuo de material, não um pixel isolado.
        run = np.convolve(col_mat, kernel, mode="same") >= 0.6
        hits = np.where(run)[0]
        if hits.size == 0:
            fracs.append(0.0)
            continue
        contact = int(hits[0])
        fracs.append(float(y1 - y0 + 1 - contact) / float(y1 - y0 + 1))
    if not fracs:
        raise ValueError("ROI do fosso sem colunas utilizáveis")
    return float(np.clip(100.0 * float(np.mean(fracs)), 0.0, 100.0))


def measure_frame(frame_bgr: np.ndarray, roi_mask: np.ndarray, method: str, config: dict | None = None) -> float:
    """Medição bruta (sem suavização) de um quadro."""
    mat = segment_material(frame_bgr, roi_mask, config)
    if method == COBERTURA:
        return coverage_pct(mat, roi_mask)
    if method == ALTURA:
        return height_pct(mat, roi_mask, config)
    raise ValueError(f"método inválido: {method!r} (use 'cobertura' ou 'altura')")


def smooth_pct(values: list[float], interval_s: float, config: dict | None = None) -> list[float]:
    """Suavização temporal: mediana centrada (~median_window_s) + EMA (~ema_alpha) em 0-100."""
    p = {**DEFAULTS, **(config or {})}
    if not values:
        return []
    arr = np.asarray(values, dtype=np.float64)
    win = int(round(float(p["median_window_s"]) / max(interval_s, 1e-6)))
    if win > 1:
        win = win if win % 2 == 1 else win + 1
        half = win // 2
        padded = np.pad(arr, (half, half), mode="edge")
        arr = np.array([np.median(padded[i : i + win]) for i in range(len(values))])
    alpha = float(p["ema_alpha"])
    if 0.0 < alpha < 1.0 and len(arr) > 1:
        out = np.empty_like(arr)
        out[0] = arr[0]
        for i in range(1, len(arr)):
            out[i] = alpha * arr[i] + (1.0 - alpha) * out[i - 1]
        arr = out
    return [float(np.clip(v, 0.0, 100.0)) for v in arr]


def analyze_occupancy(
    video_path: str, rois: dict, method: str = COBERTURA, config: dict | None = None
) -> dict:
    """Analisa a ocupação do fosso no vídeo e devolve payload fosso.occupancy.v1."""
    if method not in METHODS:
        raise ValueError(f"método inválido: {method!r} (use 'cobertura' ou 'altura')")
    p = {**DEFAULTS, **(config or {})}
    pts = roi_polygon(rois)
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise ValueError(f"não foi possível abrir o vídeo: {video_path}")
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        if not np.isfinite(fps) or fps <= 0:
            fps = 10.0
        interval = max(0.1, float(p["sample_interval_s"]))
        step = max(1, int(round(fps * interval)))
        times: list[float] = []
        raw: list[float] = []
        roi_mask = None
        roi_area = 0
        idx = 0
        while True:
            sample_now = idx % step == 0
            if sample_now:
                ok, frame = cap.read()
            else:
                ok = cap.grab()
            if not ok:
                break
            if sample_now:
                if frame is None:
                    break
                if roi_mask is None:
                    roi_mask = polygon_mask(frame.shape[:2], pts)
                    roi_area = int(np.count_nonzero(roi_mask))
                    if roi_area == 0:
                        raise ValueError("polígono do fosso fora do quadro ou vazio")
                times.append(round(idx / fps, 3))
                raw.append(measure_frame(frame, roi_mask, method, p))
            idx += 1
    finally:
        cap.release()

    if not times:
        raise ValueError(f"nenhuma amostra gerada (vídeo sem frames legíveis: {video_path})")
    smoothed = smooth_pct(raw, interval, p)
    samples = [OccupancySample(t=t, pct=v) for t, v in zip(times, smoothed)]
    parametros = {
        k: p[k]
        for k in (
            "sample_interval_s",
            "std_thresh",
            "chroma_thresh",
            "color_min_std",
            "open_ksize",
            "close_ksize",
            "min_component_px",
            "median_window_s",
            "ema_alpha",
        )
    }
    if method == ALTURA:
        parametros["height_min_run"] = p["height_min_run"]
        parametros["height_min_col_px"] = p["height_min_col_px"]
    extra: dict[str, Any] = {
        "roi_area_px": roi_area,
        "fps": fps,
        "step_frames": step,
        "parametros": parametros,
        "validacao": (config or {}).get("validacao", {"status": "nao_incluida_no_config"}),
    }
    return occupancy_payload(samples, method, **extra)
