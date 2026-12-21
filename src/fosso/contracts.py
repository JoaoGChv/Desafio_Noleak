"""Contrato congelado entre as frentes. Não editar sem combinar com o integrador."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from statistics import median
from typing import Any, Iterable

VIDEO_REL = "Desafio UFG 12-2026/desafio_fosso.mp4"
ROIS_REL = "config/rois.json"
OUT_DIR_REL = "resultados"
INTERMEDIATE_REL = "resultados/intermediario"
VIDEOS_REL = "resultados/videos"

OUT_WIDTH = 1280
OUT_HEIGHT = 720
OUT_FPS = 10.0
OUT_VIDEO_NAME = "analise_fosso.mp4"
OUT_VIDEO_TRUCKS_NAME = "analise_tempo_carretas.mp4"
OUT_VIDEO_OCCUPANCY_NAME = "analise_ocupacao_fosso.mp4"
OUT_VIDEO_CONCHADAS_NAME = "analise_conchadas.mp4"

TRUCKS_FILE = "trucks.json"
OCCUPANCY_COBERTURA_FILE = "ocupacao_cobertura.json"
OCCUPANCY_ALTURA_FILE = "ocupacao_altura.json"
CONCHADAS_FILE = "conchadas.json"

SCHEMA_TRUCKS = "fosso.trucks.v1"
SCHEMA_OCCUPANCY = "fosso.occupancy.v1"
SCHEMA_CONCHADAS = "fosso.conchadas.v1"


@dataclass
class VideoInfo:
    width: int
    height: int
    fps: float
    duration_s: float
    frame_count: int


@dataclass
class TruckEvent:
    id: str
    start_s: float
    end_s: float
    still_present_at_end: bool = False
    confidence: float = 1.0
    visual_signature: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TruckEvent":
        return cls(
            id=str(data["id"]),
            start_s=float(data["start_s"]),
            end_s=float(data["end_s"]),
            still_present_at_end=bool(data.get("still_present_at_end", False)),
            confidence=float(data.get("confidence", 1.0)),
            visual_signature=data.get("visual_signature"),
        )


@dataclass
class OccupancySample:
    t: float
    pct: float

    def to_dict(self) -> dict[str, float]:
        return {"t": float(self.t), "pct": float(self.pct)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OccupancySample":
        return cls(t=float(data["t"]), pct=float(data["pct"]))


@dataclass
class ConchadaEvent:
    t: float
    excavator_id: str
    truck_id: str | None = None
    confidence: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ConchadaEvent":
        return cls(
            t=float(data["t"]),
            excavator_id=str(data["excavator_id"]),
            truck_id=None if data.get("truck_id") is None else str(data["truck_id"]),
            confidence=float(data.get("confidence", 1.0)),
        )


def _as_dict(item: Any) -> dict[str, Any]:
    if hasattr(item, "to_dict"):
        return item.to_dict()
    return dict(item)


def trucks_payload(events: Iterable[TruckEvent | dict[str, Any]], **extra: Any) -> dict[str, Any]:
    return {"schema": SCHEMA_TRUCKS, "events": [_as_dict(e) for e in events], **extra}


def occupancy_payload(
    samples: Iterable[OccupancySample | dict[str, Any]], method: str, **extra: Any
) -> dict[str, Any]:
    items = [_as_dict(s) for s in samples]
    values = [float(s["pct"]) for s in items]
    summary = {
        "min_pct": min(values) if values else 0.0,
        "max_pct": max(values) if values else 0.0,
        "mean_pct": (sum(values) / len(values)) if values else 0.0,
        "p50_pct": median(values) if values else 0.0,
        "n_samples": len(values),
    }
    return {
        "schema": SCHEMA_OCCUPANCY,
        "method": method,
        "samples": items,
        "summary": summary,
        **extra,
    }


def conchadas_payload(events: Iterable[ConchadaEvent | dict[str, Any]], **extra: Any) -> dict[str, Any]:
    items = sorted((_as_dict(e) for e in events), key=lambda e: float(e["t"]))
    counts: dict[tuple[str, str | None], int] = {}
    for event in items:
        key = (str(event["excavator_id"]), event.get("truck_id"))
        counts[key] = counts.get(key, 0) + 1
    counters = [
        {"excavator_id": excavator_id, "truck_id": truck_id, "count": count}
        for (excavator_id, truck_id), count in sorted(
            counts.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")
        )
    ]
    return {"schema": SCHEMA_CONCHADAS, "events": items, "counters": counters, **extra}
