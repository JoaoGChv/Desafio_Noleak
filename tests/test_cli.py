import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

from fosso import cli, pipeline
from fosso.contracts import (
    CONCHADAS_FILE,
    OCCUPANCY_ALTURA_FILE,
    OCCUPANCY_COBERTURA_FILE,
    OUT_VIDEO_CONCHADAS_NAME,
    OUT_VIDEO_NAME,
    OUT_VIDEO_OCCUPANCY_NAME,
    OUT_VIDEO_TRUCKS_NAME,
    TRUCKS_FILE,
)
from fosso.video_io import probe

SMALL_ROIS = {
    "video": {"width": 64, "height": 48, "fps": 10.0},
    "poligonos": {
        "corredor": [[2, 20], [20, 20], [22, 44], [2, 44]],
        "fosso": [[26, 16], [52, 16], [58, 40], [28, 42]],
        "carregamento": [[2, 4], [28, 4], [30, 20], [4, 20]],
    },
    "extras": {},
}

TRUCKS = {
    "schema": "fosso.trucks.v1",
    "events": [{"id": "CARRETA 01", "start_s": 0.0, "end_s": 0.3, "still_present_at_end": False,
                "confidence": 0.9, "visual_signature": None}],
}
OCC_COBERTURA = {
    "schema": "fosso.occupancy.v1", "method": "cobertura",
    "samples": [{"t": 0.0, "pct": 50.0}, {"t": 0.2, "pct": 62.0}],
    "summary": {"min_pct": 50.0, "max_pct": 62.0, "mean_pct": 56.0, "p50_pct": 56.0, "n_samples": 2},
}
OCC_ALTURA = {
    "schema": "fosso.occupancy.v1", "method": "altura",
    "samples": [{"t": 0.0, "pct": 91.0}, {"t": 0.2, "pct": 92.0}],
    "summary": {"min_pct": 91.0, "max_pct": 92.0, "mean_pct": 91.5, "p50_pct": 91.5, "n_samples": 2},
}
CONCHADAS = {
    "schema": "fosso.conchadas.v1",
    "events": [{"t": 0.1, "excavator_id": "ESCAVADEIRA 01", "truck_id": "CARRETA 01", "confidence": 0.8}],
    "counters": [{"excavator_id": "ESCAVADEIRA 01", "truck_id": "CARRETA 01", "count": 1}],
}


def stub_modules(calls=None, fail=None):
    fail = fail or set()
    calls = calls if calls is not None else []

    mods = {}
    trucks_mod = types.ModuleType("fosso.trucks")

    def analyze_trucks(video_path, rois, config=None):
        calls.append(("trucks", video_path, None, config))
        if "trucks" in fail:
            raise RuntimeError("falha simulada em trucks")
        return TRUCKS

    trucks_mod.analyze_trucks = analyze_trucks

    occ_mod = types.ModuleType("fosso.occupancy")

    def analyze_occupancy(video_path, rois, method="cobertura", config=None):
        calls.append(("occupancy", video_path, method, config))
        if "occupancy" in fail or f"occupancy/{method}" in fail:
            raise RuntimeError(f"falha simulada em occupancy/{method}")
        return OCC_COBERTURA if method == "cobertura" else OCC_ALTURA

    occ_mod.analyze_occupancy = analyze_occupancy

    conch_mod = types.ModuleType("fosso.conchadas")

    def analyze_conchadas(video_path, rois, trucks=None, config=None):
        calls.append(("conchadas", video_path, trucks, config))
        if "conchadas" in fail:
            raise RuntimeError("falha simulada em conchadas")
        return CONCHADAS

    conch_mod.analyze_conchadas = analyze_conchadas
    mods["fosso.trucks"] = trucks_mod
    mods["fosso.occupancy"] = occ_mod
    mods["fosso.conchadas"] = conch_mod
    return mods


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="fosso_cli_")
        self.video = os.path.join(self.tmp, "video.mp4")
        writer = cv2.VideoWriter(self.video, cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (64, 48))
        if not writer.isOpened():
            raise RuntimeError("VideoWriter mp4v indisponível")
        for i in range(6):
            frame = np.full((48, 64, 3), 20 * i, dtype=np.uint8)
            writer.write(frame)
        writer.release()
        self.rois = os.path.join(self.tmp, "rois.json")
        with open(self.rois, "w", encoding="utf-8") as fh:
            json.dump(SMALL_ROIS, fh)
        self.inter = os.path.join(self.tmp, "intermediario")
        os.makedirs(self.inter)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_payloads(self, names=("trucks", "cobertura", "altura", "conchadas")):
        mapping = {
            "trucks": (TRUCKS_FILE, TRUCKS),
            "cobertura": (OCCUPANCY_COBERTURA_FILE, OCC_COBERTURA),
            "altura": (OCCUPANCY_ALTURA_FILE, OCC_ALTURA),
            "conchadas": (CONCHADAS_FILE, CONCHADAS),
        }
        for name in names:
            filename, payload = mapping[name]
            with open(os.path.join(self.inter, filename), "w", encoding="utf-8") as fh:
                json.dump(payload, fh)

    def _run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = cli.main(argv)
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def test_help(self):
        for argv in (["--help"], ["analyze", "--help"], ["render", "--help"], ["all", "--help"]):
            with self.assertRaises(SystemExit) as ctx:
                with redirect_stdout(io.StringIO()):
                    cli.main(argv)
            self.assertEqual(ctx.exception.code, 0)

    def test_analysis_filenames(self):
        self.assertEqual(pipeline._ANALYSIS_OUTPUT, {
            "all": OUT_VIDEO_NAME,
            "trucks": OUT_VIDEO_TRUCKS_NAME,
            "occupancy": OUT_VIDEO_OCCUPANCY_NAME,
            "conchadas": OUT_VIDEO_CONCHADAS_NAME,
        })

    def test_analyze_grava_todos_os_json(self):
        calls = []
        with mock.patch.dict(sys.modules, stub_modules(calls)):
            rc, out, err = self._run_cli(
                ["analyze", "--video", "v.mp4", "--out-dir", self.inter, "--rois", self.rois]
            )
        self.assertEqual(rc, 0, err)
        for name in (TRUCKS_FILE, OCCUPANCY_COBERTURA_FILE, OCCUPANCY_ALTURA_FILE, CONCHADAS_FILE):
            self.assertTrue(os.path.exists(os.path.join(self.inter, name)), name)
        with open(os.path.join(self.inter, OCCUPANCY_ALTURA_FILE), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["method"], "altura")
        self.assertEqual([c[0] for c in calls], ["trucks", "occupancy", "occupancy", "conchadas"])
        self.assertEqual(calls[1][2], "cobertura")
        self.assertEqual(calls[2][2], "altura")
        self.assertEqual(calls[3][2], TRUCKS)  # C recebe o payload de A

    def test_analyze_tolera_falha_parcial(self):
        calls = []
        with mock.patch.dict(sys.modules, stub_modules(calls, fail={"occupancy/altura"})):
            rc, out, err = self._run_cli(
                ["analyze", "--video", "v.mp4", "--out-dir", self.inter, "--rois", self.rois]
            )
        self.assertNotEqual(rc, 0)
        self.assertIn("altura", err)
        for name in (TRUCKS_FILE, OCCUPANCY_COBERTURA_FILE, CONCHADAS_FILE):
            self.assertTrue(os.path.exists(os.path.join(self.inter, name)), name)
        self.assertFalse(os.path.exists(os.path.join(self.inter, OCCUPANCY_ALTURA_FILE)))

    def test_analyze_sem_modulos_das_frentes(self):
        blocked = {"fosso.trucks": None, "fosso.occupancy": None, "fosso.conchadas": None}
        with mock.patch.dict(sys.modules, blocked):
            rc, out, err = self._run_cli(
                ["analyze", "--video", "v.mp4", "--out-dir", self.inter, "--rois", self.rois]
            )
        self.assertNotEqual(rc, 0)
        self.assertIn("FALHOU", err)

    def test_analyze_sem_rois(self):
        rc, out, err = self._run_cli(
            ["analyze", "--video", "v.mp4", "--out-dir", self.inter,
             "--rois", os.path.join(self.tmp, "nao_existe.json")]
        )
        self.assertNotEqual(rc, 0)
        self.assertIn("ROIs", err)

    def _render(self, analysis, out_name="out.mp4"):
        out_path = os.path.join(self.tmp, out_name)
        rc, out, err = self._run_cli([
            "render", "--video", self.video, "--data-dir", self.inter,
            "--out", out_path, "--analysis", analysis, "--rois", self.rois,
        ])
        return rc, out_path, err

    def test_render_all(self):
        self._write_payloads()
        rc, out_path, err = self._render("all")
        self.assertEqual(rc, 0, err)
        info = probe(out_path)
        self.assertEqual((info.width, info.height), (64, 48))
        self.assertEqual(info.frame_count, 6)
        self.assertAlmostEqual(info.fps, 10.0, places=5)

    def test_render_saida_em_diretorio_usa_nome_do_contrato(self):
        self._write_payloads()
        out_dir = os.path.join(self.tmp, "videos")
        os.makedirs(out_dir)
        rc, _, err = self._run_cli([
            "render", "--video", self.video, "--data-dir", self.inter,
            "--out", out_dir, "--analysis", "trucks", "--rois", self.rois,
        ])
        self.assertEqual(rc, 0, err)
        self.assertTrue(os.path.exists(os.path.join(out_dir, OUT_VIDEO_TRUCKS_NAME)))

    def test_analyze_preserva_validacao_e_remove_json_antigo_em_falha(self):
        val = {"erro_medio_pp": 1.27}
        self._write_payloads(["cobertura", "altura"])
        with open(os.path.join(self.inter, OCCUPANCY_COBERTURA_FILE), "w", encoding="utf-8") as fh:
            json.dump({**OCC_COBERTURA, "validacao": val}, fh)
        calls = []
        with mock.patch.dict(sys.modules, stub_modules(calls, fail={"occupancy/altura"})):
            rc, out, err = self._run_cli(
                ["analyze", "--video", "v.mp4", "--out-dir", self.inter, "--rois", self.rois]
            )
        self.assertNotEqual(rc, 0)
        self.assertEqual(calls[1][3], {"validacao": val})
        self.assertIsNone(calls[2][3])
        # etapa que falhou não deixa JSON antigo para trás
        self.assertFalse(os.path.exists(os.path.join(self.inter, OCCUPANCY_ALTURA_FILE)))
        self.assertTrue(os.path.exists(os.path.join(self.inter, OCCUPANCY_COBERTURA_FILE)))

    def test_render_analises_individuais(self):
        self._write_payloads()
        for analysis in ("trucks", "occupancy", "conchadas"):
            rc, out_path, err = self._render(analysis, f"{analysis}.mp4")
            self.assertEqual(rc, 0, f"{analysis}: {err}")
            self.assertEqual(probe(out_path).frame_count, 6)
            self.assertGreater(os.path.getsize(out_path), 0)

    def test_render_occupancy_usa_cobertura(self):
        self._write_payloads()
        rc_a, out_a, err_a = self._render("occupancy", "com_altura.mp4")
        self.assertEqual(rc_a, 0, err_a)
        os.remove(os.path.join(self.inter, OCCUPANCY_ALTURA_FILE))
        rc_b, out_b, err_b = self._render("occupancy", "sem_altura.mp4")
        self.assertEqual(rc_b, 0, err_b)
        frames_a = [f for _, f in _read_frames(out_a)]
        frames_b = [f for _, f in _read_frames(out_b)]
        self.assertEqual(len(frames_a), len(frames_b))
        for fa, fb in zip(frames_a, frames_b):
            self.assertTrue(np.array_equal(fa, fb))

    def test_render_tolera_ausencia_de_alguns_json(self):
        self._write_payloads(["trucks"])
        rc, out_path, err = self._render("all", "parcial.mp4")
        self.assertEqual(rc, 0, err)
        self.assertEqual(probe(out_path).frame_count, 6)
        self.assertIn("ausente", err)

    def test_render_analysis_especifico_sem_payload_falha(self):
        self._write_payloads(["trucks"])
        rc, out_path, err = self._render("occupancy", "falha.mp4")
        self.assertNotEqual(rc, 0)
        self.assertIn("ocupacao_cobertura.json", err)
        self.assertFalse(os.path.exists(out_path))

    def test_render_analysis_invalido(self):
        with self.assertRaises(ValueError):
            pipeline.run_render(self.video, self.inter, os.path.join(self.tmp, "x.mp4"),
                                analysis="outro", rois_path=self.rois)

    def test_all_gera_intermediario_e_video(self):
        out_dir = os.path.join(self.tmp, "resultados")
        with mock.patch.dict(sys.modules, stub_modules()):
            rc, out, err = self._run_cli(
                ["all", "--video", self.video, "--out-dir", out_dir, "--rois", self.rois]
            )
        self.assertEqual(rc, 0, err)
        for name in (TRUCKS_FILE, OCCUPANCY_COBERTURA_FILE, OCCUPANCY_ALTURA_FILE, CONCHADAS_FILE):
            self.assertTrue(os.path.exists(os.path.join(out_dir, "intermediario", name)), name)
        video_out = os.path.join(out_dir, "videos", OUT_VIDEO_NAME)
        self.assertTrue(os.path.exists(video_out))
        self.assertEqual(probe(video_out).frame_count, 6)

    def test_all_com_falha_no_analyze_ainda_renderiza(self):
        out_dir = os.path.join(self.tmp, "resultados2")
        with mock.patch.dict(sys.modules, stub_modules(fail={"conchadas"})):
            rc, out, err = self._run_cli(
                ["all", "--video", self.video, "--out-dir", out_dir, "--rois", self.rois]
            )
        self.assertNotEqual(rc, 0)
        self.assertTrue(os.path.exists(os.path.join(out_dir, "videos", OUT_VIDEO_NAME)))


def _read_frames(path):
    from fosso.video_io import iter_frames
    return list(iter_frames(path))


if __name__ == "__main__":
    unittest.main()
