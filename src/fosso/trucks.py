"""Tempo de permanência das carretas no corredor (Frente A).

Detecção por subtração de fundo na ROI fixa do corredor, com fundo estimado
automaticamente por agrupamento dos quadros amostrados (o cluster "vazio" é o
mais distante dos demais). O ID vem de uma assinatura visual de cor comparada
com uma galeria das carretas já vistas.
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np
from scipy.cluster.vq import kmeans2

from fosso.contracts import TruckEvent, trucks_payload

DEFAULTS: dict[str, Any] = {
    "sample_fps": 2.0,
    "diff_thresh": 30,
    "cluster_k": 4,
    "min_cluster_frac": 0.03,
    "gap_fill_s": 1.5,
    "min_duration_s": 2.0,
    "hi_frac": 0.65,
    "lo_frac": 0.35,
    "min_score_gap": 0.05,
    "reid_threshold": 0.010,
    "signature_frames": 9,
}

SIG_KEYS = ("blue_excess", "blue", "red", "white", "dark", "yellow")
SIG_WEIGHTS = np.array([4.0, 1.0, 1.0, 0.5, 0.5, 1.0])


def corridor_polygon(rois: dict) -> np.ndarray:
    pontos = (rois.get("poligonos") or {}).get("corredor")
    if not pontos or len(pontos) < 3:
        raise ValueError("rois['poligonos']['corredor'] ausente ou com menos de 3 pontos")
    return np.asarray(pontos, dtype=np.int32).reshape(-1, 2)


def _two_means_1d(values: np.ndarray, min_frac: float = 0.03) -> tuple[float, float] | None:
    """Separação binária determinística por menor variância intra-classe."""
    v = np.sort(np.asarray(values, dtype=np.float64).ravel())
    n = v.size
    min_count = max(1, int(n * min_frac))
    if n < 2 * min_count:
        return None
    s = np.concatenate([[0.0], np.cumsum(v)])
    s2 = np.concatenate([[0.0], np.cumsum(v * v)])
    k = np.arange(min_count, n - min_count + 1)
    left_mean = s[k] / k
    right_mean = (s[n] - s[k]) / (n - k)
    sse = (s2[k] - k * left_mean**2) + ((s2[n] - s2[k]) - (n - k) * right_mean**2)
    best = int(np.argmin(sse))
    return float(left_mean[best]), float(right_mean[best])


def _runs(flags: np.ndarray) -> list[tuple[int, int]]:
    runs: list[tuple[int, int]] = []
    start = None
    for i, flag in enumerate(flags):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            runs.append((start, i - 1))
            start = None
    if start is not None:
        runs.append((start, len(flags) - 1))
    return runs


def presence_intervals(
    times: np.ndarray | list[float],
    scores: np.ndarray | list[float],
    duration_s: float,
    *,
    gap_fill_s: float = 3.0,
    min_duration_s: float = 2.0,
    hi_frac: float = 0.65,
    lo_frac: float = 0.35,
    min_score_gap: float = 0.05,
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    """Converte a série de presença em intervalos com histerese."""
    ts = np.asarray(times, dtype=np.float64)
    sc = np.asarray(scores, dtype=np.float64)
    if ts.size == 0 or ts.size != sc.size:
        return [], {}
    means = _two_means_1d(sc[::2] if sc.size > 20 else sc)
    if means is None or means[1] - means[0] < min_score_gap:
        return [], {"gap_ok": False}
    c_lo, c_hi = means
    lo = c_lo + lo_frac * (c_hi - c_lo)
    hi = c_lo + hi_frac * (c_hi - c_lo)
    info = {"c_lo": c_lo, "c_hi": c_hi, "lo": lo, "hi": hi}

    strong = sc > hi
    weak = sc > lo
    dt = float(np.median(np.diff(ts))) if ts.size > 1 else 0.5

    filled = np.zeros_like(strong)
    for a, b in _runs(strong):
        if ts[b] - ts[a] + dt >= min_duration_s:
            filled[a : b + 1] = True
    long_runs = _runs(filled)
    for (_, b), (a2, _) in zip(long_runs, long_runs[1:]):
        if ts[a2] - ts[b] <= gap_fill_s + 1e-9:
            filled[b + 1 : a2] = True

    spans: list[list[int]] = []
    for a, b in _runs(filled):
        while a > 0 and weak[a - 1]:
            a -= 1
        while b < ts.size - 1 and weak[b + 1]:
            b += 1
        if spans and a <= spans[-1][1] + 1:
            spans[-1][1] = max(spans[-1][1], b)
        else:
            spans.append([a, b])

    intervals = []
    for a, b in spans:
        still = b == ts.size - 1
        start_s = 0.0 if a == 0 else max(0.0, float(ts[a]) - dt / 2.0)
        end_s = float(duration_s) if still else min(float(duration_s), float(ts[b]) + dt / 2.0)
        intervals.append({"start_s": start_s, "end_s": end_s, "still_present_at_end": still, "a": a, "b": b})
    return intervals, info


def signature_distance(a: dict[str, float], b: dict[str, float]) -> float:
    diff = np.array([abs(float(a.get(k, 0.0)) - float(b.get(k, 0.0))) for k in SIG_KEYS])
    return float((diff * SIG_WEIGHTS).sum() / SIG_WEIGHTS.sum())


def assign_ids(signatures: list[dict[str, float]], threshold: float = 0.010) -> list[dict[str, Any]]:
    """Mesma assinatura visual mantém o ID; carreta diferente recebe o próximo."""
    gallery: list[tuple[str, dict[str, float]]] = []
    results = []
    for sig in signatures:
        best_id, best_d = None, float("inf")
        for truck_id, ref in gallery:
            d = signature_distance(sig, ref)
            if d < best_d:
                best_id, best_d = truck_id, d
        if best_id is not None and best_d <= threshold:
            results.append({"id": best_id, "match_distance": best_d, "new": False})
        else:
            new_id = f"CARRETA {len(gallery) + 1:02d}"
            gallery.append((new_id, sig))
            results.append({"id": new_id, "match_distance": best_d if best_id else None, "new": True})
    return results


def describe_signature(sig: dict[str, float]) -> str:
    parts = ["cabine clara" if sig.get("white", 0.0) >= 0.15 else "cabine escura"]
    if sig.get("blue_excess", 0.0) >= 0.017:
        parts.append("carroceria azul")
    elif sig.get("dark", 0.0) >= 0.4:
        parts.append("carroceria escura")
    else:
        parts.append("carroceria mista")
    if sig.get("red", 0.0) >= 0.015:
        parts.append("detalhe vermelho")
    return (
        "; ".join(parts)
        + f" (azul={sig.get('blue_excess', 0.0):.3f}, claro={sig.get('white', 0.0):.3f}, escuro={sig.get('dark', 0.0):.3f})"
    )


def _polygon_mask(shape: tuple[int, int], polygon: np.ndarray) -> np.ndarray:
    mask = np.zeros(shape, dtype=np.uint8)
    cv2.fillPoly(mask, [polygon.astype(np.int32).reshape(-1, 1, 2)], 1)
    return mask


def _empty_cluster_background(crops: np.ndarray, cfg: dict[str, Any]) -> tuple[np.ndarray, float, np.ndarray]:
    """Fundo = mediana temporal do cluster mais distante dos outros (corredor vazio)."""
    n = crops.shape[0]
    small = np.stack([cv2.resize(c, (20, 24), interpolation=cv2.INTER_AREA) for c in crops]).astype(np.float32)
    features = small.reshape(n, -1)
    features -= features.mean(axis=1, keepdims=True)
    k = min(int(cfg["cluster_k"]), max(1, n // 10))
    if k >= 2:
        try:
            cent, lab = kmeans2(features[::2], k, minit="++", seed=1)
            labels = np.argmin(((features[:, None, :] - cent[None, :, :]) ** 2).sum(-1), axis=1)
            keep = [c for c in range(k) if float((labels == c).mean()) >= cfg["min_cluster_frac"]]
            if len(keep) >= 2:
                dist = np.array(
                    [[np.sqrt(((cent[a] - cent[b]) ** 2).mean()) for b in keep] for a in keep]
                )
                empty = keep[int(np.argmax(dist.mean(axis=1)))]
                sel = labels == empty
                return (
                    np.median(crops[sel], axis=0).astype(np.uint8),
                    float(sel.mean()),
                    np.where(sel)[0],
                )
        except Exception:
            pass
    return np.median(crops, axis=0).astype(np.uint8), 0.0, np.arange(crops.shape[0])


def _foreground_component(
    crop: np.ndarray, bg: np.ndarray, mask: np.ndarray, diff_thresh: int
) -> tuple[np.ndarray | None, int]:
    diff = np.abs(crop.astype(np.int16) - bg.astype(np.int16)).max(axis=2)
    binary = ((diff > diff_thresh) & (mask > 0)).astype(np.uint8)
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
    if n <= 1:
        return None, 0
    j = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return labels == j, int(stats[j, cv2.CC_STAT_AREA])


def _score_crops(crops: np.ndarray, bg: np.ndarray, mask: np.ndarray, diff_thresh: int) -> np.ndarray:
    area = max(1, int(mask.sum()))
    scores = np.zeros(crops.shape[0], dtype=np.float64)
    for i in range(crops.shape[0]):
        comp, big = _foreground_component(crops[i], bg, mask, diff_thresh)
        scores[i] = big / area if comp is not None else 0.0
    return scores


def _color_signature(crop: np.ndarray, comp: np.ndarray) -> dict[str, float] | None:
    if comp is None or int(comp.sum()) < 50:
        return None
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[..., i].astype(np.int16) for i in range(3))
    b, g, r = (crop[..., i].astype(np.int16) for i in range(3))
    total = max(1, int(comp.sum()))
    blue_excess = comp & ((b - np.maximum(r, g)) > 30)
    blue = comp & (h >= 95) & (h <= 135) & (s > 60) & (v > 40)
    red = comp & ((h <= 15) | (h >= 170)) & (s > 90) & (v > 80)
    white = comp & (v > 140) & (s < 80)
    dark = comp & (v < 70)
    yellow = comp & (h >= 18) & (h <= 40) & (s > 90) & (v > 100)
    return {
        "blue_excess": float(blue_excess.sum()) / total,
        "blue": float(blue.sum()) / total,
        "red": float(red.sum()) / total,
        "white": float(white.sum()) / total,
        "dark": float(dark.sum()) / total,
        "yellow": float(yellow.sum()) / total,
    }


def analyze_trucks(video_path: str, rois: dict, config: dict | None = None) -> dict:
    cfg = {**DEFAULTS, **(config or {})}
    polygon = corridor_polygon(rois)

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise ValueError(f"não foi possível abrir o vídeo: {video_path}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    if fps <= 0:
        fps = 10.0
    n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    x0 = int(np.clip(polygon[:, 0].min(), 0, width - 1))
    x1 = int(np.clip(polygon[:, 0].max(), 0, width - 1))
    y0 = int(np.clip(polygon[:, 1].min(), 0, height - 1))
    y1 = int(np.clip(polygon[:, 1].max(), 0, height - 1))
    bw, bh = x1 - x0 + 1, y1 - y0 + 1
    poly_crop = polygon - np.array([x0, y0], dtype=np.int32)
    full_mask = _polygon_mask((bh, bw), poly_crop)
    poly_area = max(1, int(full_mask.sum()))

    scale = min(1.0, 160.0 / max(bw, bh))
    sw, sh = max(8, int(round(bw * scale))), max(8, int(round(bh * scale)))
    small_mask = _polygon_mask(
        (sh, sw), np.round(poly_crop * np.array([sw / bw, sh / bh])).astype(np.int32)
    )

    step = max(1, int(round(fps / float(cfg["sample_fps"]))))
    crops: list[np.ndarray] = []
    times: list[float] = []
    i = 0
    while cap.grab():
        if i % step == 0:
            ok, frame = cap.retrieve()
            if not ok:
                break
            crops.append(cv2.resize(frame[y0 : y1 + 1, x0 : x1 + 1], (sw, sh), interpolation=cv2.INTER_AREA))
            times.append(i / fps)
        i += 1
    frames_read = i
    duration_s = float(max(n_frames, frames_read)) / fps
    meta: dict[str, Any] = {
        "duration_s": round(duration_s, 3),
        "sample_fps": round(fps / step, 3),
        "samples": len(crops),
    }
    if len(crops) < 4:
        cap.release()
        raise ValueError(
            f"vídeo curto demais para análise de carretas: {len(crops)} amostra(s) em {duration_s:.2f}s"
        )

    crops_np = np.stack(crops)
    ts = np.asarray(times, dtype=np.float64)
    bg_small, empty_frac, empty_idx = _empty_cluster_background(crops_np, cfg)
    scores = _score_crops(crops_np, bg_small, small_mask, int(cfg["diff_thresh"]))
    intervals, info = presence_intervals(
        ts,
        scores,
        duration_s,
        gap_fill_s=float(cfg["gap_fill_s"]),
        min_duration_s=float(cfg["min_duration_s"]),
        hi_frac=float(cfg["hi_frac"]),
        lo_frac=float(cfg["lo_frac"]),
        min_score_gap=float(cfg["min_score_gap"]),
    )
    meta.update(
        {
            "diff_thresh": int(cfg["diff_thresh"]),
            "empty_cluster_frac": round(empty_frac, 3),
            "thresholds": {k: round(float(v), 4) for k, v in info.items() if k != "gap_ok"},
        }
    )

    # Fundo em resolução original (mediana de até 25 quadros do cluster vazio) para a assinatura.
    ref_frames = []
    for j in np.linspace(0, len(empty_idx) - 1, min(25, len(empty_idx))).astype(int):
        k = int(empty_idx[j])
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(int(round(ts[k] * fps)), max(0, frames_read - 1)))
        ok, frame = cap.read()
        if ok:
            ref_frames.append(frame[y0 : y1 + 1, x0 : x1 + 1])
    if ref_frames:
        ref_bg = np.median(np.stack(ref_frames), axis=0).astype(np.uint8)
    else:
        ref_bg = cv2.resize(bg_small, (bw, bh), interpolation=cv2.INTER_LINEAR)

    # Assinatura visual em resolução original nos quadros estáveis de cada evento.
    signatures: list[dict[str, float]] = []
    event_debug: list[dict[str, Any]] = []
    for ev in intervals:
        margin = min(5.0, 0.1 * (ev["end_s"] - ev["start_s"]))
        idx = [
            k
            for k in range(ev["a"], ev["b"] + 1)
            if ev["start_s"] + margin <= ts[k] <= ev["end_s"] - margin and scores[k] > info["hi"]
        ]
        if not idx:
            idx = list(range(ev["a"], ev["b"] + 1))
        picks = [idx[int(round(j))] for j in np.linspace(0, len(idx) - 1, min(int(cfg["signature_frames"]), len(idx)))]
        # A interseção dos máscaras remove resíduo móvel (lixo, braço da escavadeira).
        comps: list[np.ndarray] = []
        sig_crops: list[np.ndarray] = []
        for k in picks:
            frame_idx = int(round(ts[k] * fps))
            cap.set(cv2.CAP_PROP_POS_FRAMES, min(frame_idx, max(0, frames_read - 1)))
            ok, frame = cap.read()
            if not ok:
                continue
            crop = frame[y0 : y1 + 1, x0 : x1 + 1]
            comp, _ = _foreground_component(crop, ref_bg, full_mask, int(cfg["diff_thresh"]))
            if comp is not None:
                comps.append(comp)
                sig_crops.append(crop)
        stable = np.logical_and.reduce(comps) if comps else None
        if stable is not None and int(stable.sum()) < 100:
            stable = np.logical_or.reduce(comps)
        feats = []
        if stable is not None:
            for crop in sig_crops:
                f = _color_signature(crop, stable)
                if f is not None:
                    feats.append(f)
        if feats:
            sig = {key: float(np.median([f[key] for f in feats])) for key in SIG_KEYS}
        else:
            sig = {key: 0.0 for key in SIG_KEYS}
        signatures.append(sig)
        interior = scores[ev["a"] : ev["b"] + 1]
        conf = 0.5 + 0.5 * float(
            np.clip((np.median(interior) - info["lo"]) / max(info["c_hi"] - info["lo"], 1e-6), 0.0, 1.0)
        )
        ev["confidence"] = round(min(1.0, max(0.0, conf)), 3)
        ev["signature"] = sig
        ev["n_sig_frames"] = len(feats)
        ev["score_median"] = round(float(np.median(interior)), 3)
        event_debug.append(ev)
    cap.release()

    ids = assign_ids(signatures, threshold=float(cfg["reid_threshold"]))
    events = []
    for ev, ident in zip(event_debug, ids):
        events.append(
            TruckEvent(
                id=ident["id"],
                start_s=round(float(ev["start_s"]), 2),
                end_s=round(float(ev["end_s"]), 2),
                still_present_at_end=bool(ev["still_present_at_end"]),
                confidence=ev["confidence"],
                visual_signature=describe_signature(ev["signature"]),
            )
        )
    meta["eventos"] = [
        {
            "id": ident["id"],
            "novo_id": ident["new"],
            "match_distance": None if ident["match_distance"] is None else round(float(ident["match_distance"]), 4),
            "score_median": ev["score_median"],
            "assinatura": {k: round(float(v), 4) for k, v in ev["signature"].items()},
            "quadros_assinatura": ev["n_sig_frames"],
        }
        for ev, ident in zip(event_debug, ids)
    ]
    meta["reid_threshold"] = float(cfg["reid_threshold"])
    return trucks_payload(events, meta=meta)
