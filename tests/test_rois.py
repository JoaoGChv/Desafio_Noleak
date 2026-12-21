import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from fosso.contracts import ROIS_REL
from fosso.rois import get_polygon, load_rois, polygon_mask

ROOT = Path(__file__).resolve().parents[1]


class RoisTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="fosso_rois_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write(self, data) -> str:
        path = os.path.join(self.tmp, "rois.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        return path

    def test_config_real_rois(self):
        rois = load_rois(str(ROOT / ROIS_REL))
        self.assertEqual(rois["video"]["width"], 1280)
        self.assertEqual(rois["video"]["height"], 720)
        for nome in ("corredor", "fosso", "carregamento"):
            pts = get_polygon(rois, nome)
            self.assertEqual(pts.dtype, np.int32)
            self.assertEqual(pts.ndim, 2)
            self.assertEqual(pts.shape[1], 2)
            self.assertGreaterEqual(len(pts), 3)
            self.assertTrue((pts[:, 0] >= 0).all() and (pts[:, 0] < 1280).all())
            self.assertTrue((pts[:, 1] >= 0).all() and (pts[:, 1] < 720).all())
            mask = polygon_mask((720, 1280), pts)
            self.assertEqual(mask.dtype, bool)
            self.assertGreater(int(mask.sum()), 10_000)
        for extra in ("zona_coleta", "zona_despejo", "zona_cabine"):
            pts = get_polygon(rois, extra)
            self.assertGreaterEqual(len(pts), 3)

    def test_load_rois_default_path(self):
        cwd = os.getcwd()
        try:
            os.chdir(ROOT)
            rois = load_rois()
        finally:
            os.chdir(cwd)
        self.assertIn("fosso", rois["poligonos"])

    def test_load_rois_invalido(self):
        with self.assertRaises(ValueError):
            load_rois(self._write({"video": {}}))
        with self.assertRaises(FileNotFoundError):
            load_rois(os.path.join(self.tmp, "nao_existe.json"))
        # estrutura mínima carrega; polígono ausente falha ao ser pedido
        parcial = load_rois(self._write({"poligonos": {"corredor": [[0, 0], [1, 0], [1, 1]]}}))
        with self.assertRaises(KeyError):
            get_polygon(parcial, "fosso")
        # extras também podem fornecer polígonos
        extra = {"poligonos": {}, "extras": {"fosso": {"pontos": [[0, 0], [5, 0], [5, 5]]}}}
        self.assertEqual(get_polygon(extra, "fosso").shape, (3, 2))

    def test_get_polygon_erros(self):
        rois = {"poligonos": {"corredor": [[0, 0], [10, 0], [10, 10]]}}
        with self.assertRaises(KeyError):
            get_polygon(rois, "fosso")
        with self.assertRaises(ValueError):
            get_polygon({"poligonos": {"fosso": [[0, 0], [1, 1]]}}, "fosso")

    def test_polygon_mask(self):
        quadrado = [[10, 10], [50, 10], [50, 50], [10, 50]]
        mask = polygon_mask((100, 100), quadrado)
        self.assertEqual(mask.shape, (100, 100))
        self.assertEqual(mask.dtype, bool)
        self.assertTrue(mask[30, 30])
        self.assertTrue(mask[10, 10])
        self.assertFalse(mask[5, 5])
        self.assertFalse(mask[70, 30])
        self.assertTrue(mask[10:51, 10:51].sum() >= 1600)
        self.assertEqual(int(mask.sum()), int(mask[10:51, 10:51].sum()))
        # triângulo
        tri = polygon_mask((100, 100), [[0, 0], [60, 0], [0, 60]])
        self.assertTrue(tri[5, 5])
        self.assertFalse(tri[50, 50])
        self.assertFalse(tri.sum() == 0)
        fora = polygon_mask((100, 100), [[180, 180], [190, 180], [190, 190]])
        self.assertEqual(int(fora.sum()), 0)


if __name__ == "__main__":
    unittest.main()
