"""Orquestração das frentes: analyze (A, B, C), render e all."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .contracts import (
    CONCHADAS_FILE,
    OCCUPANCY_ALTURA_FILE,
    OCCUPANCY_COBERTURA_FILE,
    OUT_VIDEO_CONCHADAS_NAME,
    OUT_VIDEO_NAME,
    OUT_VIDEO_OCCUPANCY_NAME,
    OUT_VIDEO_TRUCKS_NAME,
    ROIS_REL,
    TRUCKS_FILE,
)
from .overlay import _active_truck_at, render_frame
from .rois import load_rois
from .video_io import VideoEncoder, iter_frames, probe

_ANALYSIS_OUTPUT = {
    "all": OUT_VIDEO_NAME,
    "trucks": OUT_VIDEO_TRUCKS_NAME,
    "occupancy": OUT_VIDEO_OCCUPANCY_NAME,
    "conchadas": OUT_VIDEO_CONCHADAS_NAME,
}


def _log(msg: str) -> None:
    print(msg, flush=True)


def _err(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)


def _read_json(path: Path) -> dict | None:
    if not path.exists():
        _err(f"[render] aviso: arquivo ausente, seguindo sem ele: {path}")
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("JSON raiz não é objeto")
        return data
    except (OSError, ValueError) as exc:
        _err(f"[render] aviso: não foi possível ler {path}: {exc}")
        return None


def _validacao_existente(path: Path) -> dict | None:
    """Reaproveita a validação manual de um JSON anterior (ex.: auditoria da frente B)."""
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    val = data.get("validacao") if isinstance(data, dict) else None
    if isinstance(val, dict) and val and set(val) != {"status"}:
        return val
    return None


def _remover(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def _fps_saida(fps: float) -> float:
    """Arredonda fps quase inteiros (ex.: 10,00056 do OpenCV -> 10) para o encoder."""
    return float(round(fps)) if abs(fps - round(fps)) < 0.01 else float(fps)


def run_analyze(video_path: str, out_dir: str, rois_path: str = ROIS_REL) -> int:
    """Roda A (trucks), B (cobertura/altura) e C (conchadas). Retorna 0 ou 1 se houve falha."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    audit_b_script = out / "auditoria_b" / "gerar_b.py"
    if audit_b_script.exists():
        _err(
            "[analyze] aviso: a validação manual de B é preservada se já existir nos JSONs; "
            f"se ausente, restaure com: PYTHONPATH=src .venv/bin/python {audit_b_script} final"
        )
    try:
        rois = load_rois(rois_path)
    except Exception as exc:  # noqa: BLE001
        _err(f"[analyze] ERRO ao carregar ROIs ({rois_path}): {exc}")
        return 1

    errors: list[str] = []
    trucks_payload: dict | None = None

    _log("[analyze] A: tempo de carretas (trucks)...")
    try:
        from .trucks import analyze_trucks  # import preguiçoso (frente A)
        _remover(out / TRUCKS_FILE)
        trucks_payload = analyze_trucks(video_path, rois)
        _write_json(out / TRUCKS_FILE, trucks_payload)
        _log(f"[analyze] A: ok ({len(trucks_payload.get('events') or [])} eventos) -> {out / TRUCKS_FILE}")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"A/trucks: {exc}")
        _err(f"[analyze] A/trucks FALHOU: {exc!r}")

    _log("[analyze] B: ocupação do fosso (cobertura e altura)...")
    try:
        from .occupancy import analyze_occupancy  # import preguiçoso (frente B)
        for method, filename in (
            ("cobertura", OCCUPANCY_COBERTURA_FILE),
            ("altura", OCCUPANCY_ALTURA_FILE),
        ):
            try:
                dest = out / filename
                cfg_b = _validacao_existente(dest)
                _remover(dest)
                payload = analyze_occupancy(
                    video_path, rois, method=method,
                    config={"validacao": cfg_b} if cfg_b else None,
                )
                _write_json(dest, payload)
                _log(f"[analyze] B/{method}: ok ({len(payload.get('samples') or [])} amostras) -> {out / filename}")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"B/occupancy/{method}: {exc}")
                _err(f"[analyze] B/{method} FALHOU: {exc!r}")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"B/occupancy: {exc}")
        _err(f"[analyze] B/occupancy FALHOU: {exc!r}")

    _log("[analyze] C: conchadas...")
    try:
        from .conchadas import analyze_conchadas  # import preguiçoso (frente C)
        _remover(out / CONCHADAS_FILE)
        payload = analyze_conchadas(video_path, rois, trucks=trucks_payload)
        _write_json(out / CONCHADAS_FILE, payload)
        _log(f"[analyze] C: ok ({len(payload.get('events') or [])} eventos) -> {out / CONCHADAS_FILE}")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"C/conchadas: {exc}")
        _err(f"[analyze] C/conchadas FALHOU: {exc!r}")

    if errors:
        _err("[analyze] concluído com falhas: " + "; ".join(errors))
        return 1
    _log("[analyze] concluído com sucesso")
    return 0


def run_render(
    video_path: str,
    data_dir: str,
    out_path: str,
    analysis: str = "all",
    rois_path: str = ROIS_REL,
) -> str:
    if analysis not in _ANALYSIS_OUTPUT:
        raise ValueError(f"--analysis inválido: {analysis}")
    rois = load_rois(rois_path)
    data = Path(data_dir)

    trucks_payload = occupancy_payload = conchadas_payload = None
    if analysis in ("all", "trucks"):
        trucks_payload = _read_json(data / TRUCKS_FILE)
        if analysis == "trucks" and trucks_payload is None:
            raise FileNotFoundError(f"payload obrigatório ausente/ilegível: {data / TRUCKS_FILE}")
    if analysis in ("all", "occupancy"):
        occupancy_payload = _read_json(data / OCCUPANCY_COBERTURA_FILE)
        if analysis == "occupancy" and occupancy_payload is None:
            raise FileNotFoundError(f"payload obrigatório ausente/ilegível: {data / OCCUPANCY_COBERTURA_FILE}")
    trucks_context = None
    if analysis in ("all", "conchadas"):
        conchadas_payload = _read_json(data / CONCHADAS_FILE)
        if analysis == "conchadas" and conchadas_payload is None:
            raise FileNotFoundError(f"payload obrigatório ausente/ilegível: {data / CONCHADAS_FILE}")
        if analysis == "conchadas":
            trucks_context = _read_json(data / TRUCKS_FILE)  # opcional: só para destacar a carreta ativa
    if analysis == "all" and trucks_payload is None and occupancy_payload is None and conchadas_payload is None:
        _err("[render] aviso: nenhum payload disponível; vídeo será gerado sem overlay")

    info = probe(video_path)
    out_file = Path(out_path)
    if out_file.is_dir() or str(out_path).endswith(("/", "\\")):
        out_file = out_file / _ANALYSIS_OUTPUT[analysis]
    out_file.parent.mkdir(parents=True, exist_ok=True)
    fps_out = _fps_saida(info.fps)
    _log(f"[render] {video_path} -> {out_file} (analysis={analysis}, {info.width}x{info.height}@{fps_out:g}fps)")
    count = 0
    with VideoEncoder(str(out_file), info.width, info.height, fps_out) as enc:
        for t, frame in iter_frames(video_path):
            if analysis == "all":
                rendered = render_frame(
                    frame, t, rois,
                    trucks_payload=trucks_payload,
                    occupancy_payload=occupancy_payload,
                    conchadas_payload=conchadas_payload,
                )
            elif analysis == "trucks":
                rendered = render_frame(frame, t, rois, trucks_payload=trucks_payload)
            elif analysis == "occupancy":
                rendered = render_frame(frame, t, rois, occupancy_payload=occupancy_payload)
            else:
                rendered = render_frame(
                    frame, t, rois, conchadas_payload=conchadas_payload,
                    active_truck=_active_truck_at(trucks_context, t),
                )
            enc.write(rendered)
            count += 1
            if count % 600 == 0:
                _log(f"[render] {count} frames ({t:.1f}s)")
    _log(f"[render] concluído: {count} frames -> {out_file}")
    return str(out_file)


def run_all(video_path: str, out_dir: str, rois_path: str = ROIS_REL) -> int:
    out = Path(out_dir)
    inter = out / "intermediario"
    rc = run_analyze(video_path, str(inter), rois_path=rois_path)
    try:
        run_render(video_path, str(inter), str(out / "videos" / OUT_VIDEO_NAME),
                   analysis="all", rois_path=rois_path)
    except Exception as exc:  # noqa: BLE001
        _err(f"[all] render FALHOU: {exc!r}")
        return 1
    return rc
