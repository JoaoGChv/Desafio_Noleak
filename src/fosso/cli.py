"""CLI do Desafio Noleak: analyze, render e all."""
from __future__ import annotations

import argparse
import sys

from .contracts import INTERMEDIATE_REL, OUT_DIR_REL, OUT_VIDEO_NAME, ROIS_REL, VIDEOS_REL


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m fosso.cli",
        description="Análise do fosso de resíduos: carretas, ocupação e conchadas.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_analyze = sub.add_parser("analyze", help="Gera os JSONs intermediários (A, B e C).")
    p_analyze.add_argument("--video", required=True)
    p_analyze.add_argument("--out-dir", default=INTERMEDIATE_REL)
    p_analyze.add_argument("--rois", default=ROIS_REL)

    p_render = sub.add_parser("render", help="Renderiza o vídeo anotado a partir dos JSONs.")
    p_render.add_argument("--video", required=True)
    p_render.add_argument("--data-dir", default=INTERMEDIATE_REL)
    p_render.add_argument("--out", required=True)
    p_render.add_argument("--analysis", choices=["all", "trucks", "occupancy", "conchadas"], default="all")
    p_render.add_argument("--rois", default=ROIS_REL)

    p_all = sub.add_parser("all", help="analyze + render (intermediários e vídeo em --out-dir).")
    p_all.add_argument("--video", required=True)
    p_all.add_argument("--out-dir", default=OUT_DIR_REL)
    p_all.add_argument("--rois", default=ROIS_REL)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    from .pipeline import run_all, run_analyze, run_render  # import preguiçoso

    if args.command == "analyze":
        return run_analyze(args.video, args.out_dir, rois_path=args.rois)
    if args.command == "render":
        try:
            run_render(args.video, args.data_dir, args.out, analysis=args.analysis, rois_path=args.rois)
        except Exception as exc:  # noqa: BLE001
            print(f"[render] ERRO: {exc}", file=sys.stderr)
            return 1
        return 0
    if args.command == "all":
        return run_all(args.video, args.out_dir, rois_path=args.rois)
    return 2


if __name__ == "__main__":
    sys.exit(main())
