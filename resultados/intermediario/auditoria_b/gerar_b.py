"""Gera resultados e auditoria da Frente B (ocupação do fosso).

Uso (a partir da raiz do projeto):
  PYTHONPATH=src .venv/bin/python resultados/intermediario/auditoria_b/gerar_b.py audit
  # depois de preencher validacao_manual.json:
  PYTHONPATH=src .venv/bin/python resultados/intermediario/auditoria_b/gerar_b.py final
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from fosso import occupancy as oc  # noqa: E402

VIDEO = ROOT / "Desafio UFG 12-2026/desafio_fosso.mp4"
ROIS_PATH = ROOT / "config/rois.json"
OUT_DIR = ROOT / "resultados/intermediario"
AUDIT_DIR = OUT_DIR / "auditoria_b"
KEYFRAMES = [0, 240, 480, 720, 960, 1160]
N_COLS, N_ROWS = 7, 5


def _frame_at(cap: cv2.VideoCapture, t_s: float, fps: float) -> np.ndarray:
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t_s * fps)))
    ok, frame = cap.read()
    if not ok or frame is None:
        raise RuntimeError(f"frame em t={t_s} ilegível")
    return frame


def _grid_points(roi_mask: np.ndarray, margin: int = 8) -> list[tuple[int, int]]:
    """Amostra estratificada por células iguais do bbox: pontos aceitos ~ proporcionais à área do ROI."""
    ys, xs = np.where(roi_mask)
    y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
    eroded = cv2.erode(roi_mask.astype(np.uint8), np.ones((2 * margin + 1, 2 * margin + 1), np.uint8)) > 0
    pts = []
    for j in range(N_ROWS):
        for i in range(N_COLS):
            xi = int(round(x0 + (i + 0.5) * (x1 - x0) / N_COLS))
            yi = int(round(y0 + (j + 0.5) * (y1 - y0) / N_ROWS))
            if eroded[yi, xi]:
                pts.append((xi, yi))
    return pts


def _draw_points(frame: np.ndarray, pts: list[tuple[int, int]]) -> np.ndarray:
    out = frame.copy()
    for i, (x, y) in enumerate(pts, start=1):
        cv2.circle(out, (x, y), 7, (0, 255, 255), 2, cv2.LINE_AA)
        cv2.circle(out, (x, y), 2, (0, 0, 255), -1)
        label = str(i)
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 1)
        org = (x + 10, y - 8)
        cv2.rectangle(out, (org[0] - 2, org[1] - th - 3), (org[0] + tw + 2, org[1] + 3), (0, 0, 0), -1)
        cv2.putText(out, label, org, cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    return out


def _overlay_cov(frame: np.ndarray, pts: np.ndarray, mat: np.ndarray, cov: float) -> np.ndarray:
    out = frame.copy()
    out[mat] = (0.35 * out[mat] + 0.65 * np.array([0, 255, 0])).astype(np.uint8)
    cv2.polylines(out, [pts], True, (0, 0, 255), 2, cv2.LINE_AA)
    txt = f"COBERTURA bruta = {cov:.1f}%  (verde = material)"
    cv2.putText(out, txt, (18, 704), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(out, txt, (18, 704), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2, cv2.LINE_AA)
    return out


def _overlay_altura(frame: np.ndarray, pts: np.ndarray, mat: np.ndarray, roi_mask: np.ndarray, h_pct: float, cfg: dict) -> np.ndarray:
    out = frame.copy()
    soft = (0.75 * out + 0.25 * np.array([255, 200, 0])).astype(np.uint8)
    out[mat] = soft[mat]
    min_run = int(cfg["height_min_run"])
    kernel = np.ones(min_run, dtype=np.float32) / min_run
    xs = np.where(roi_mask.any(axis=0))[0]
    contact_pts = []
    for x in xs:
        col_roi = roi_mask[:, x]
        ys = np.where(col_roi)[0]
        if ys.size < 15:
            continue
        y0, y1 = int(ys[0]), int(ys[-1])
        col_mat = (mat[y0 : y1 + 1, x] & col_roi[y0 : y1 + 1]).astype(np.float32)
        if not col_mat.any():
            continue
        run = np.convolve(col_mat, kernel, mode="same") >= 0.6
        hits = np.where(run)[0]
        if hits.size:
            contact_pts.append((int(x), y0 + int(hits[0])))
    for x, y in contact_pts[::3]:
        cv2.circle(out, (x, y), 2, (0, 255, 255), -1)
    cv2.polylines(out, [pts], True, (0, 0, 255), 2, cv2.LINE_AA)
    txt = f"ALTURA bruta = {h_pct:.1f}%  (amarelo = linha de contato material/parede)"
    cv2.putText(out, txt, (18, 704), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(out, txt, (18, 704), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2, cv2.LINE_AA)
    return out


def stage_audit() -> None:
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    rois = json.loads(ROIS_PATH.read_text(encoding="utf-8"))
    pts = oc.roi_polygon(rois)
    cap = cv2.VideoCapture(str(VIDEO))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 10.0)
    manifest = {"quadros": []}
    thumbs = []
    for t in KEYFRAMES:
        frame = _frame_at(cap, t, fps)
        roi_mask = oc.polygon_mask(frame.shape[:2], pts)
        mat = oc.segment_material(frame, roi_mask)
        cov = oc.coverage_pct(mat, roi_mask)
        h = oc.height_pct(mat, roi_mask)
        grid_pts = _grid_points(roi_mask)
        tag = f"t{t:04d}"
        cv2.imwrite(str(AUDIT_DIR / f"cobertura_{tag}.jpg"), _overlay_cov(frame, pts, mat, cov), [cv2.IMWRITE_JPEG_QUALITY, 90])
        cv2.imwrite(str(AUDIT_DIR / f"altura_{tag}.jpg"), _overlay_altura(frame, pts, mat, roi_mask, h, oc.DEFAULTS), [cv2.IMWRITE_JPEG_QUALITY, 90])
        grid_img = _draw_points(frame, grid_pts)
        cv2.putText(grid_img, f"t={t}s  grade manual: marque M (material) ou E (estrutura)", (18, 36),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 4, cv2.LINE_AA)
        cv2.putText(grid_img, f"t={t}s  grade manual: marque M (material) ou E (estrutura)", (18, 36),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
        cv2.imwrite(str(AUDIT_DIR / f"grade_{tag}.jpg"), grid_img, [cv2.IMWRITE_JPEG_QUALITY, 92])
        thumbs.append(cv2.resize(grid_img, (640, 360)))
        manifest["quadros"].append({
            "t": t, "tag": tag,
            "pontos": [{"id": i + 1, "x": x, "y": y} for i, (x, y) in enumerate(grid_pts)],
            "cobertura_bruta_pct": round(cov, 2),
            "altura_bruta_pct": round(h, 2),
            "area_roi_px": int(np.count_nonzero(roi_mask)),
        })
        print(f"t={t:4d}s cov={cov:5.2f}% altura={h:5.2f}% pontos={len(grid_pts)}")
    cap.release()
    (AUDIT_DIR / "manifest_quadros.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    # Folha de contato 2x3 das grades
    rows = [np.hstack(thumbs[i : i + 2]) for i in range(0, 6, 2)]
    cv2.imwrite(str(AUDIT_DIR / "grade_contato.jpg"), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 88])
    # Folha de contato dos overlays de cobertura
    cov_imgs = [cv2.resize(cv2.imread(str(AUDIT_DIR / f"cobertura_t{t:04d}.jpg")), (640, 360)) for t in KEYFRAMES]
    cv2.imwrite(str(AUDIT_DIR / "cobertura_contato.jpg"), np.vstack([np.hstack(cov_imgs[i : i + 2]) for i in range(0, 6, 2)]), [cv2.IMWRITE_JPEG_QUALITY, 88])
    alt_imgs = [cv2.resize(cv2.imread(str(AUDIT_DIR / f"altura_t{t:04d}.jpg")), (640, 360)) for t in KEYFRAMES]
    cv2.imwrite(str(AUDIT_DIR / "altura_contato.jpg"), np.vstack([np.hstack(alt_imgs[i : i + 2]) for i in range(0, 6, 2)]), [cv2.IMWRITE_JPEG_QUALITY, 88])


def _pearson(a: list[float], b: list[float]) -> float:
    x, y = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if x.std() == 0 or y.std() == 0:
        return 0.0
    return float(np.corrcoef(x, y)[0, 1])


def _nearest(samples: list[dict], t: float) -> float:
    return float(min(samples, key=lambda s: abs(s["t"] - t))["pct"])


def _chart(series: dict[str, list[float]], times: list[float], path: Path) -> None:
    w, h, m = 1200, 480, 60
    img = np.full((h, w, 3), 255, dtype=np.uint8)
    def px(t, v):
        return int(m + (w - 2 * m) * t / max(times[-1], 1)), int(h - m - (h - 2 * m) * v / 100.0)
    for v in range(0, 101, 20):
        y = px(0, v)[1]
        cv2.line(img, (m, y), (w - m, y), (220, 220, 220), 1)
        cv2.putText(img, f"{v}%", (8, y + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (60, 60, 60), 1)
    for i in range(0, int(times[-1]) + 1, 200):
        x = px(i, 0)[0]
        cv2.line(img, (x, m), (x, h - m), (235, 235, 235), 1)
        cv2.putText(img, f"{i}s", (x - 15, h - 25), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (60, 60, 60), 1)
    colors = {"cobertura": (40, 140, 40), "altura": (0, 120, 220)}
    for name, vals in series.items():
        pts = np.array([px(t, v) for t, v in zip(times, vals)], dtype=np.int32)
        cv2.polylines(img, [pts], False, colors.get(name, (0, 0, 0)), 2, cv2.LINE_AA)
        cv2.putText(img, name, (w - 220, 30 + 24 * list(series).index(name)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, colors.get(name, (0, 0, 0)), 2)
    cv2.putText(img, "Ocupacao do fosso (%) - series suavizadas", (m, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (20, 20, 20), 2)
    cv2.imwrite(str(path), img)


def stage_final() -> None:
    rois = json.loads(ROIS_PATH.read_text(encoding="utf-8"))
    manifest = json.loads((AUDIT_DIR / "manifest_quadros.json").read_text(encoding="utf-8"))
    manual_path = AUDIT_DIR / "validacao_manual.json"
    manual = json.loads(manual_path.read_text(encoding="utf-8")) if manual_path.exists() else {}

    # 1) Cobertura: erro vs. grade manual
    detalhes = []
    errs_cov, errs_alt = [], []
    for q in manifest["quadros"]:
        bits = manual.get(str(q["t"]))
        if bits is None or len(bits) != len(q["pontos"]):
            continue
        manual_pct = 100.0 * sum(bits) / len(bits)
        ec = q["cobertura_bruta_pct"] - manual_pct
        ea = q["altura_bruta_pct"] - manual_pct
        errs_cov.append(ec)
        errs_alt.append(ea)
        detalhes.append({
            "t": q["t"], "n_pontos": len(bits), "pontos_material": int(sum(bits)),
            "manual_pct": round(manual_pct, 2),
            "cobertura_bruta_pct": q["cobertura_bruta_pct"],
            "altura_bruta_pct": q["altura_bruta_pct"],
            "erro_cobertura_pp": round(ec, 2),
            "erro_altura_vs_grade_area_pp": round(ea, 2),
        })
    n_total = sum(d["n_pontos"] for d in detalhes)
    val_cov = {
        "metodo": "grade de pontos manual (material=1 / estrutura=0) sobre quadros-chave",
        "quadros_auditados": len(detalhes),
        "pontos_por_quadro": sorted({d["n_pontos"] for d in detalhes}),
        "total_pontos": n_total,
        "erro_medio_pp": round(float(np.mean(errs_cov)), 2) if errs_cov else None,
        "erro_medio_absoluto_pp": round(float(np.mean(np.abs(errs_cov))), 2) if errs_cov else None,
        "detalhes": detalhes,
        "observacao": "erro = cobertura bruta do algoritmo - % manual da grade; grade manual aproxima a fração de área de material no ROI.",
    }

    cfg_cov = {"validacao": val_cov}
    payload_cov = oc.analyze_occupancy(str(VIDEO), rois, method="cobertura", config=cfg_cov)
    (OUT_DIR / "ocupacao_cobertura.json").write_text(json.dumps(payload_cov, ensure_ascii=False, indent=2), encoding="utf-8")

    payload_alt = oc.analyze_occupancy(str(VIDEO), rois, method="altura")
    alt_vals = [s["pct"] for s in payload_alt["samples"]]
    cov_vals = [s["pct"] for s in payload_cov["samples"]]
    val_alt = {
        "metodo": "comparação indireta: altura bruta vs. grade manual de área (a grade mede área, não altura)",
        "quadros_auditados": len(detalhes),
        "total_pontos": n_total,
        "erro_medio_vs_grade_area_pp": round(float(np.mean(errs_alt)), 2) if errs_alt else None,
        "erro_medio_absoluto_vs_grade_area_pp": round(float(np.mean(np.abs(errs_alt))), 2) if errs_alt else None,
        "correlacao_pearson_com_cobertura": round(_pearson(cov_vals, alt_vals), 3),
        "referencia": "fração vertical preenchida por coluna do ROI (0%=nenhum material, 100%=material até o topo do ROI); sem referência física vazia/cheia.",
        "detalhes": detalhes,
    }
    payload_alt["validacao"] = val_alt
    (OUT_DIR / "ocupacao_altura.json").write_text(json.dumps(payload_alt, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2) Comparação das séries
    times = [s["t"] for s in payload_cov["samples"]]
    alt_by_t = {s["t"]: s["pct"] for s in payload_alt["samples"]}
    alt_aligned = [alt_by_t.get(t, float("nan")) for t in times]
    diff = [a - c for a, c in zip(alt_aligned, cov_vals)]
    comp = {
        "n_amostras": len(times),
        "cobertura": payload_cov["summary"],
        "altura": payload_alt["summary"],
        "altura_menos_cobertura": {
            "mean_pp": round(float(np.nanmean(diff)), 2),
            "min_pp": round(float(np.nanmin(diff)), 2),
            "max_pp": round(float(np.nanmax(diff)), 2),
        },
        "correlacao_pearson": round(_pearson(cov_vals, alt_aligned), 3),
    }
    (AUDIT_DIR / "comparacao_metodos.json").write_text(json.dumps(comp, ensure_ascii=False, indent=2), encoding="utf-8")
    _chart({"cobertura": cov_vals, "altura": alt_aligned}, times, AUDIT_DIR / "comparativo_series.png")
    print(json.dumps({"cobertura": payload_cov["summary"], "altura": payload_alt["summary"], "comparacao": comp["altura_menos_cobertura"], "r": comp["correlacao_pearson"], "validacao_cov": {k: val_cov[k] for k in ("erro_medio_pp", "erro_medio_absoluto_pp", "total_pontos")}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "audit"
    if stage in ("audit", "all"):
        stage_audit()
    if stage in ("final", "all"):
        stage_final()
