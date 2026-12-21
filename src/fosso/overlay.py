"""Overlays de vídeo (polígonos, painéis de texto e HUD) com OpenCV + Pillow."""
from __future__ import annotations

import os
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .rois import get_polygon

# Cores em BGR para OpenCV; painéis convertem para RGB.
TRUCK_BGR = (0, 170, 255)      # laranja
OCCUPANCY_BGR = (70, 220, 90)  # verde
CONCHADAS_BGR = (255, 110, 60) # azul
WHITE_RGB = (255, 255, 255)
YELLOW_RGB = (255, 235, 70)

_FONT_CANDIDATES = (
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
)


@lru_cache(maxsize=8)
def _font(size: int):
    for path in _FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _bgr_to_rgb(color) -> tuple[int, int, int]:
    return (int(color[2]), int(color[1]), int(color[0]))


def _fmt_time(seconds: float) -> str:
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _draw_panel(
    frame: np.ndarray,
    xy: tuple[int, int],
    lines: list[tuple[str, tuple[int, int, int]]],
    anchor: str = "tl",
    font_size: int = 22,
    border_rgb: tuple[int, int, int] | None = None,
) -> tuple[int, int, int, int]:
    """Desenha um painel semi-transparente com linhas de texto RGB; retorna a caixa."""
    font = _font(font_size)
    pad_x, pad_y, gap = 12, 9, 4
    widths, heights = [], []
    for text, _ in lines:
        box = font.getbbox(text or " ")
        widths.append(box[2] - box[0])
        heights.append(box[3] - box[1])
    w = max(widths) + 2 * pad_x
    h = sum(heights) + gap * (len(lines) - 1) + 2 * pad_y
    fh, fw = frame.shape[:2]
    x, y = int(xy[0]), int(xy[1])
    if anchor == "bl":
        y -= h
    elif anchor == "tr":
        x -= w
    x = max(0, min(x, max(0, fw - w)))
    y = max(0, min(y, max(0, fh - h)))

    tile = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle(
        (0, 0, w - 1, h - 1), radius=10, fill=(0, 0, 0, 170),
        outline=border_rgb + (230,) if border_rgb else None, width=2,
    )
    cy = pad_y
    for (text, color), th in zip(lines, heights):
        draw.text((pad_x, cy), text, font=font, fill=color + (255,),
                  stroke_width=2, stroke_fill=(0, 0, 0, 255))
        cy += th + gap

    arr = np.asarray(tile, dtype=np.float32)
    cd, rd = min(w, fw - x), min(h, fh - y)
    if cd <= 0 or rd <= 0:
        return x, y, x, y
    arr = arr[:rd, :cd]
    a = arr[..., 3:4] / 255.0
    rgb = arr[..., :3][..., ::-1]  # RGB -> BGR
    region = frame[y:y + rd, x:x + cd].astype(np.float32)
    frame[y:y + rd, x:x + cd] = (region * (1.0 - a) + rgb * a).astype(np.uint8)
    return x, y, x + cd, y + rd


def draw_polygon(frame, pontos, color_bgr, label: str | None = None, alpha: float = 0.25) -> np.ndarray:
    pts = np.asarray(pontos, dtype=np.int32).reshape(-1, 2)
    if len(pts) < 3:
        return frame
    alpha = float(min(max(alpha, 0.0), 1.0))
    h, w = frame.shape[:2]
    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask, [pts], 1)
    sel = mask.astype(bool)
    if sel.any():
        color = np.asarray(color_bgr, dtype=np.float32)
        frame[sel] = (frame[sel].astype(np.float32) * (1.0 - alpha) + color * alpha).astype(np.uint8)
    cv2.polylines(frame, [pts], True, color_bgr, 3, cv2.LINE_AA)
    if label:
        lx = max(0, min(int(pts[:, 0].min()), w - 140))
        ly = max(0, min(int(pts[:, 1].min()) - 32, h - 34))
        _draw_panel(frame, (lx, ly), [(label, _bgr_to_rgb(color_bgr))],
                    font_size=18, border_rgb=_bgr_to_rgb(color_bgr))
    return frame


def _find_active_truck(trucks_payload: dict | None, t: float) -> dict | None:
    if not isinstance(trucks_payload, dict):
        return None
    for ev in trucks_payload.get("events") or []:
        try:
            if float(ev.get("start_s", 0.0)) <= t <= float(ev.get("end_s", -1.0)):
                return ev
        except (TypeError, ValueError):
            continue
    return None


def draw_truck_overlay(frame, rois: dict, trucks_payload: dict | None, t: float) -> np.ndarray:
    poly = get_polygon(rois, "corredor")
    color_rgb = _bgr_to_rgb(TRUCK_BGR)
    draw_polygon(frame, poly, TRUCK_BGR, label="CORREDOR", alpha=0.22)
    active = _find_active_truck(trucks_payload, t)
    if active is not None:
        truck_id = str(active.get("id", "CARRETA"))
        elapsed = _fmt_time(t - float(active.get("start_s", t)))
        text = f"{truck_id} ativa  {elapsed}"
        lines = [("CARRETA NO CORREDOR", color_rgb), (text, WHITE_RGB)]
    else:
        lines = [("CARRETA NO CORREDOR", color_rgb), ("CORREDOR VAZIO", WHITE_RGB)]
    _draw_panel(frame, (14, 80), lines, border_rgb=color_rgb)
    return frame


def _occupancy_at(occupancy_payload: dict | None, t: float) -> float | None:
    if not isinstance(occupancy_payload, dict):
        return None
    samples = []
    for s in occupancy_payload.get("samples") or []:
        try:
            samples.append((float(s["t"]), float(s["pct"])))
        except (KeyError, TypeError, ValueError):
            continue
    if not samples:
        return None
    samples.sort(key=lambda item: item[0])
    chosen = None
    for st, pct in samples:
        if st <= t:
            chosen = pct
        else:
            break
    if chosen is None:
        chosen = samples[0][1]
    return float(min(max(chosen, 0.0), 100.0))


def draw_occupancy_overlay(frame, rois: dict, occupancy_payload: dict | None, t: float) -> np.ndarray:
    poly = get_polygon(rois, "fosso")
    color_rgb = _bgr_to_rgb(OCCUPANCY_BGR)
    draw_polygon(frame, poly, OCCUPANCY_BGR, label="FOSSO", alpha=0.20)
    pct = _occupancy_at(occupancy_payload, t)
    if pct is None:
        text = "OCUPAÇÃO DO FOSSO: --"
    else:
        text = f"OCUPAÇÃO DO FOSSO: {pct:.0f}%"
    box = _draw_panel(frame, (14, 172), [(text, WHITE_RGB)], border_rgb=color_rgb)
    bar_x, bar_y, bar_w, bar_h = box[0] + 10, box[3] + 4, box[2] - box[0] - 20, 10
    if bar_y + bar_h < frame.shape[0]:
        cv2.rectangle(frame, (bar_x, bar_y), (bar_x + bar_w, bar_y + bar_h), (40, 40, 40), -1)
        if pct is not None and pct > 0:
            fill_w = max(1, int(round(bar_w * pct / 100.0)))
            cv2.rectangle(frame, (bar_x, bar_y), (bar_x + fill_w, bar_y + bar_h),
                          OCCUPANCY_BGR, -1)
        cv2.rectangle(frame, (bar_x, bar_y), (bar_x + bar_w, bar_y + bar_h), color_rgb[::-1], 1)
    return frame


def _active_truck_at(trucks_payload: dict | None, t: float) -> str | None:
    if not isinstance(trucks_payload, dict):
        return None
    for ev in trucks_payload.get("events") or []:
        try:
            if float(ev["start_s"]) <= t <= float(ev["end_s"]):
                return str(ev["id"])
        except (KeyError, TypeError, ValueError):
            continue
    return None


def draw_conchadas_overlay(frame, rois: dict, conchadas_payload: dict | None, t: float,
                           active_truck: str | None = None) -> np.ndarray:
    poly = get_polygon(rois, "carregamento")
    color_rgb = _bgr_to_rgb(CONCHADAS_BGR)
    draw_polygon(frame, poly, CONCHADAS_BGR, label="CARREGAMENTO", alpha=0.20)

    events = []
    if isinstance(conchadas_payload, dict):
        for ev in conchadas_payload.get("events") or []:
            try:
                et = float(ev["t"])
            except (KeyError, TypeError, ValueError):
                continue
            if et <= t:
                events.append((et, ev))
    events.sort(key=lambda item: item[0])

    lines = [("CONCHADAS", color_rgb)]
    if not events:
        lines.append(("0 conchadas", WHITE_RGB))
    else:
        counts: dict[tuple[str, str | None], int] = {}
        for _, ev in events:
            key = (str(ev.get("excavator_id", "ESCAVADEIRA")), ev.get("truck_id"))
            counts[key] = counts.get(key, 0) + 1
        for (exc, truck), count in sorted(counts.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")):
            label_truck = str(truck) if truck else "sem carreta"
            is_active = active_truck is not None and truck == active_truck
            color = YELLOW_RGB if is_active else WHITE_RGB
            lines.append((f"{exc} → {label_truck}: {count}", color))
    _draw_panel(frame, (14, 706), lines, anchor="bl", border_rgb=color_rgb)
    return frame


def render_frame(frame, t: float, rois: dict, trucks_payload=None,
                 occupancy_payload=None, conchadas_payload=None,
                 active_truck: str | None = None) -> np.ndarray:
    if trucks_payload is not None:
        draw_truck_overlay(frame, rois, trucks_payload, t)
    if occupancy_payload is not None:
        draw_occupancy_overlay(frame, rois, occupancy_payload, t)
    if conchadas_payload is not None:
        active = _active_truck_at(trucks_payload, t) if trucks_payload is not None else active_truck
        draw_conchadas_overlay(frame, rois, conchadas_payload, t, active_truck=active)
    if any(p is not None for p in (trucks_payload, occupancy_payload, conchadas_payload)):
        h, w = frame.shape[:2]
        _draw_panel(frame, (w - 14, 76), [(f"t = {_fmt_time(t)}", WHITE_RGB)],
                    anchor="tr", font_size=18)
    return frame
