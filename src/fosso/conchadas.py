"""Conchadas: ciclos da escavadeira do corredor (Frente C).

Método: energia de movimento (diferença entre frames consecutivos) numa zona
"de despejo" derivada do polígono `carregamento` (metade esquerda/superior,
por onde o braço passa ao despejar sobre a carreta do corredor). Uma máquina de
estados com histerese conta 1 conchada quando o braço chega à zona de despejo
e exige que ele saia dela (rearme) antes do próximo ciclo; a zona direita mede
a escavação no fosso e entra só na confiança do evento.
"""
from __future__ import annotations

import cv2
import numpy as np

from .contracts import ConchadaEvent, conchadas_payload
from .rois import get_polygon
from .video_io import iter_frames, probe

EXCAVATOR_PRINCIPAL = "ESCAVADEIRA 01"

DEFAULTS = {
    "excavator_id": EXCAVATOR_PRINCIPAL,
    "limiar_despejo": 4.5,
    "limiar_baixo": 2.5,
    "suavizacao_s": 0.7,
    "confirmacao_s": 0.4,
    "rearme_s": 1.5,
    "janela_coleta_s": 60.0,
    "limiar_coleta": 4.0,
}


def zonas_por_roi(rois: dict) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]]:
    """Deriva (zona_despejo, zona_coleta) da caixa do polígono `carregamento`."""
    poly = get_polygon(rois, "carregamento")
    x0, y0 = poly.min(axis=0).astype(float)
    x1, y1 = poly.max(axis=0).astype(float)
    w, h = x1 - x0, y1 - y0
    esq = (int(round(x0 + 0.05 * w)), int(round(y0)), int(round(x0 + 0.42 * w)), int(round(y0 + 0.40 * h)))
    direita = (int(round(x0 + 0.50 * w)), int(round(y0)), int(round(x1)), int(round(y0 + 0.55 * h)))
    return esq, direita


def _clip_zona(zona: tuple[int, int, int, int], width: int, height: int) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = zona
    x0, x1 = max(0, min(x0, width)), max(0, min(x1, width))
    y0, y1 = max(0, min(y0, height)), max(0, min(y1, height))
    if x1 <= x0 or y1 <= y0:
        raise ValueError(f"zona de análise fora do quadro {width}x{height}: {zona}")
    return (x0, y0, x1, y1)


def _media_movel(valores, janela: int) -> np.ndarray:
    x = np.asarray(valores, dtype=np.float64)
    janela = int(janela)
    if janela <= 1 or len(x) == 0:
        return x
    pad = janela // 2
    xp = np.pad(x, (pad, janela - 1 - pad), mode="edge")
    return np.convolve(xp, np.ones(janela) / janela, mode="valid")


def detectar_eventos(
    energia_esq,
    energia_dir=None,
    fps: float = 10.0,
    *,
    limiar_despejo: float = DEFAULTS["limiar_despejo"],
    limiar_baixo: float = DEFAULTS["limiar_baixo"],
    suavizacao_s: float = DEFAULTS["suavizacao_s"],
    confirmacao_s: float = DEFAULTS["confirmacao_s"],
    rearme_s: float = DEFAULTS["rearme_s"],
    janela_coleta_s: float = DEFAULTS["janela_coleta_s"],
    limiar_coleta: float = DEFAULTS["limiar_coleta"],
) -> list[dict]:
    """Conta ciclos completos de despejo a partir das séries de energia.

    Retorna eventos [{t, pico, confidence}] ordenados por t.
    """
    fps = float(fps) or 1.0
    esq = _media_movel(energia_esq, int(round(suavizacao_s * fps)))
    dire = None if energia_dir is None else _media_movel(energia_dir, int(round(suavizacao_s * fps)))
    n = len(esq)
    hold = max(1, int(round(confirmacao_s * fps)))
    rearme = max(1, int(round(rearme_s * fps)))
    inicio_pico = max(1, int(round(2.5 * fps)))
    janela_coleta = max(1, int(round(janela_coleta_s * fps)))
    atraso_coleta = max(1, int(round(0.5 * fps)))

    brutos: list[tuple[int, float]] = []
    armado = True
    candidato = None
    baixo = 0
    for i in range(n):
        if armado:
            if esq[i] > limiar_despejo:
                if candidato is None:
                    candidato = i
                if i - candidato + 1 >= hold:
                    inicio = candidato
                    while inicio > 0 and esq[inicio - 1] > limiar_baixo:
                        inicio -= 1
                    pico = float(esq[candidato : min(n, candidato + inicio_pico)].max())
                    brutos.append((inicio, pico))
                    armado = False
                    candidato = None
                    baixo = 0
            else:
                candidato = None
        else:
            baixo = baixo + 1 if esq[i] < limiar_baixo else 0
            if baixo >= rearme:
                armado = True

    eventos = []
    for inicio, pico in brutos:
        forca = min(1.0, max(0.0, (pico - limiar_despejo) / limiar_despejo))
        if dire is None:
            escavou = 1.0
        elif inicio <= 0:
            escavou = 0.0
        else:
            a = max(0, inicio - janela_coleta)
            b = max(a + 1, inicio - atraso_coleta)
            coleta = float(dire[a:b].max()) if b > a else 0.0
            escavou = min(1.0, max(0.0, coleta / limiar_coleta))
        confianca = round(min(0.98, max(0.3, 0.30 + 0.35 * forca + 0.30 * escavou)), 2)
        eventos.append({"t": round(inicio / fps, 2), "pico": round(pico, 2), "confidence": confianca})
    return eventos


def atribuir_carreta(t: float, trucks: dict | None) -> str | None:
    """ID da carreta ativa no instante t (start_s <= t <= end_s), ou None."""
    if not isinstance(trucks, dict):
        return None
    ativa = None
    for ev in trucks.get("events") or []:
        try:
            inicio, fim = float(ev["start_s"]), float(ev["end_s"])
        except (KeyError, TypeError, ValueError):
            continue
        if inicio <= t <= fim and (ativa is None or inicio >= ativa[0]):
            ativa = (inicio, fim, str(ev["id"]))
    return None if ativa is None else ativa[2]


def montar_payload(
    energia_esq,
    energia_dir,
    fps: float,
    rois: dict,
    trucks: dict | None = None,
    config: dict | None = None,
) -> dict:
    cfg = {**DEFAULTS, **(config or {})}
    eventos = detectar_eventos(
        energia_esq,
        energia_dir,
        fps,
        limiar_despejo=float(cfg["limiar_despejo"]),
        limiar_baixo=float(cfg["limiar_baixo"]),
        suavizacao_s=float(cfg["suavizacao_s"]),
        confirmacao_s=float(cfg["confirmacao_s"]),
        rearme_s=float(cfg["rearme_s"]),
        janela_coleta_s=float(cfg["janela_coleta_s"]),
        limiar_coleta=float(cfg["limiar_coleta"]),
    )
    conchadas = [
        ConchadaEvent(
            t=ev["t"],
            excavator_id=str(cfg["excavator_id"]),
            truck_id=atribuir_carreta(ev["t"], trucks),
            confidence=ev["confidence"],
        )
        for ev in eventos
    ]
    return conchadas_payload(conchadas)


def analyze_conchadas(
    video_path: str,
    rois: dict,
    trucks: dict | None = None,
    config: dict | None = None,
) -> dict:
    """Conta conchadas por escavadeira × carreta no vídeo (schema fosso.conchadas.v1)."""
    info = probe(video_path)
    zona_esq, zona_dir = zonas_por_roi(rois)
    ex0, ey0, ex1, ey1 = _clip_zona(zona_esq, info.width, info.height)
    dx0, dy0, dx1, dy1 = _clip_zona(zona_dir, info.width, info.height)
    energia_esq: list[float] = []
    energia_dir: list[float] = []
    prev_esq = prev_dir = None
    for _t, frame in iter_frames(video_path):
        atual_esq = cv2.cvtColor(frame[ey0:ey1, ex0:ex1], cv2.COLOR_BGR2GRAY)
        atual_dir = cv2.cvtColor(frame[dy0:dy1, dx0:dx1], cv2.COLOR_BGR2GRAY)
        if prev_esq is None:
            energia_esq.append(0.0)
            energia_dir.append(0.0)
        else:
            energia_esq.append(float(cv2.absdiff(atual_esq, prev_esq).mean()))
            energia_dir.append(float(cv2.absdiff(atual_dir, prev_dir).mean()))
        prev_esq, prev_dir = atual_esq, atual_dir
    return montar_payload(energia_esq, energia_dir, info.fps, rois, trucks=trucks, config=config)
