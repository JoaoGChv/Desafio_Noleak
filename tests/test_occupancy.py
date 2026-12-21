import os
import tempfile
import unittest

import cv2
import numpy as np

from fosso.contracts import SCHEMA_OCCUPANCY
from fosso.occupancy import (
    ALTURA,
    COBERTURA,
    analyze_occupancy,
    coverage_pct,
    height_pct,
    measure_frame,
    polygon_mask,
    segment_material,
    smooth_pct,
)


def synth_scene(fill_frac: float, shape=(240, 320), seed=0) -> np.ndarray:
    """Cena sintética: parede lisa (cinza uniforme) e material texturizado à direita."""
    h, w = shape
    rng = np.random.default_rng(seed)
    frame = np.full((h, w, 3), 110, dtype=np.uint8)
    x_split = int(round(w * (1.0 - fill_frac)))
    if x_split < w:
        noise = rng.integers(0, 255, size=(h, w - x_split, 3), dtype=np.uint8)
        frame[:, x_split:] = noise
    return frame


ROIS = {"poligonos": {"fosso": [[10, 10], [310, 10], [310, 230], [10, 230]]}}


class SegmentationTest(unittest.TestCase):
    def setUp(self):
        self.mask = polygon_mask((240, 320), ROIS["poligonos"]["fosso"])

    def test_coverage_half_material(self):
        frame = synth_scene(0.5)
        mat = segment_material(frame, self.mask)
        pct = coverage_pct(mat, self.mask)
        # 160/320 colunas de material dentro do ROI
        self.assertAlmostEqual(pct, 50.0, delta=3.0)

    def test_coverage_all_wall_is_zero_and_all_material_is_100(self):
        wall = synth_scene(0.0)
        mat_wall = segment_material(wall, self.mask)
        self.assertLess(coverage_pct(mat_wall, self.mask), 1.0)
        noisy = synth_scene(1.0)
        mat_noisy = segment_material(noisy, self.mask)
        self.assertGreater(coverage_pct(mat_noisy, self.mask), 99.0)

    def test_small_noise_component_is_removed(self):
        wall = synth_scene(0.0)
        rng = np.random.default_rng(1)
        wall[100:104, 100:104] = rng.integers(0, 255, size=(4, 4, 3), dtype=np.uint8)
        mat = segment_material(wall, self.mask)
        self.assertFalse(mat[95:110, 95:110].any())

    def test_outside_polygon_is_ignored(self):
        frame = synth_scene(1.0)
        mat = segment_material(frame, self.mask)
        self.assertFalse(mat[:8, :].any())
        self.assertFalse(mat[:, :8].any())

    def test_colored_smooth_region_counts_as_material(self):
        frame = synth_scene(0.0)
        # Região azul saturada com textura moderada (ex.: sacola/plástico liso).
        rng = np.random.default_rng(2)
        base = np.zeros((240, 80, 3), dtype=np.float32)
        base[..., 0] = 180  # B
        base[..., 1] = 70
        base[..., 2] = 40
        noise = rng.normal(0, 30, size=(240, 80, 3))
        frame[:, 240:] = np.clip(base + noise, 0, 255).astype(np.uint8)
        mat = segment_material(frame, self.mask)
        self.assertGreater(mat[50:190, 245:305].mean(), 0.8)

    def test_height_half_filled(self):
        # Metade de baixo texturizada, metade de cima lisa -> ~50% de altura por coluna.
        h, w = 240, 320
        frame = synth_scene(0.0)
        frame[120:, :] = synth_scene(1.0)[120:, :]
        mat = segment_material(frame, self.mask)
        self.assertAlmostEqual(height_pct(mat, self.mask), 50.0, delta=3.0)

    def test_height_columns_with_gap_full_height(self):
        # Material só no topo de cada coluna: borda livre no topo -> altura ~100% mesmo com vão.
        h, w = 240, 320
        frame = synth_scene(0.0)
        frame[15:60, :] = synth_scene(1.0)[15:60, :]
        mat = segment_material(frame, self.mask)
        h_pct = height_pct(mat, self.mask)
        cov = coverage_pct(mat, self.mask)
        self.assertGreater(h_pct, 75.0)
        self.assertLess(cov, 30.0)

    def test_invalid_polygon_raises(self):
        with self.assertRaises(ValueError):
            polygon_mask((240, 320), [[1, 1], [2, 2]])

    def test_measure_invalid_method_raises(self):
        with self.assertRaises(ValueError):
            measure_frame(synth_scene(0.5), self.mask, "inexistente")


class SmoothingTest(unittest.TestCase):
    def test_smoothing_removes_spike_and_clamps(self):
        raw = [50.0] * 10 + [100.0] + [50.0] * 10
        out = smooth_pct(raw, interval_s=1.0, config={"median_window_s": 5, "ema_alpha": 0.2})
        self.assertEqual(len(out), len(raw))
        self.assertTrue(all(0.0 <= v <= 100.0 for v in out))
        self.assertLess(out[10], 55.0)
        self.assertAlmostEqual(out[0], 50.0, delta=3.0)

    def test_ema_reacts_to_step_without_overshoot(self):
        raw = [0.0] * 5 + [100.0] * 15
        out = smooth_pct(raw, interval_s=1.0, config={"median_window_s": 1, "ema_alpha": 0.5})
        self.assertEqual(out[4], 0.0)
        self.assertGreater(out[-1], 90.0)
        self.assertLessEqual(max(out), 100.0)
        # monotônico na subida
        self.assertTrue(all(out[i] <= out[i + 1] + 1e-9 for i in range(4, len(out) - 1)))

    def test_clamps_out_of_range_input(self):
        out = smooth_pct([-10.0, 150.0, 50.0], interval_s=1.0, config={"median_window_s": 1, "ema_alpha": 0.5})
        self.assertTrue(all(0.0 <= v <= 100.0 for v in out))

    def test_empty(self):
        self.assertEqual(smooth_pct([], 1.0), [])


class AnalyzeOccupancyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.video = os.path.join(cls.tmp.name, "synth.avi")
        fourcc = cv2.VideoWriter_fourcc(*"MJPG")
        writer = cv2.VideoWriter(cls.video, fourcc, 5.0, (320, 240))
        # 48 s: 0-16 s parede lisa, 16-32 s material texturizado, 32-48 s parede lisa
        for i in range(240):
            frac = 1.0 if 80 <= i < 160 else 0.0
            writer.write(synth_scene(frac, seed=i))
        writer.release()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_cobertura_payload_and_step_response(self):
        payload = analyze_occupancy(self.video, ROIS, method=COBERTURA)
        self.assertEqual(payload["schema"], SCHEMA_OCCUPANCY)
        self.assertEqual(payload["method"], "cobertura")
        self.assertEqual(payload["roi_area_px"], int(polygon_mask((240, 320), ROIS["poligonos"]["fosso"]).sum()))
        samples = payload["samples"]
        self.assertEqual(len(samples), 48)
        ts = [s["t"] for s in samples]
        self.assertEqual(ts, sorted(ts))
        self.assertLessEqual(max(b - a for a, b in zip(ts, ts[1:])), 2.0)
        self.assertTrue(all(0.0 <= s["pct"] <= 100.0 for s in samples))
        self.assertLess(samples[0]["pct"], 2.0)
        self.assertGreater(payload["summary"]["max_pct"], 65.0)
        self.assertLess(payload["summary"]["max_pct"], 100.0)
        self.assertLess(samples[-1]["pct"], 25.0)
        summary = payload["summary"]
        values = [s["pct"] for s in samples]
        self.assertEqual(summary["n_samples"], len(values))
        self.assertAlmostEqual(summary["min_pct"], min(values), places=6)
        self.assertAlmostEqual(summary["max_pct"], max(values), places=6)
        self.assertAlmostEqual(summary["mean_pct"], sum(values) / len(values), places=6)

    def test_altura_payload(self):
        payload = analyze_occupancy(self.video, ROIS, method=ALTURA)
        self.assertEqual(payload["schema"], SCHEMA_OCCUPANCY)
        self.assertEqual(payload["method"], "altura")
        self.assertLess(payload["samples"][0]["pct"], 2.0)
        self.assertGreater(payload["summary"]["max_pct"], 60.0)
        self.assertLess(payload["summary"]["max_pct"], 100.0)
        self.assertIn("height_min_run", payload["parametros"])

    def test_config_and_validacao_passthrough(self):
        cfg = {"sample_interval_s": 0.5, "ema_alpha": 0.5, "median_window_s": 3, "validacao": {"erro_medio_pp": 1.2}}
        payload = analyze_occupancy(self.video, ROIS, method=COBERTURA, config=cfg)
        self.assertEqual(payload["validacao"], {"erro_medio_pp": 1.2})
        self.assertGreaterEqual(len(payload["samples"]), 95)
        self.assertEqual(payload["samples"][0]["t"], 0.0)

    def test_amostra_t0_mede_frame_0(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "frame0.mp4")
            writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 5.0, (320, 240))
            writer.write(synth_scene(1.0, seed=1))  # frame 0 = material (100%)
            for i in range(1, 4):
                writer.write(synth_scene(0.0, seed=i))  # frames 1..3 = parede lisa (0%)
            writer.release()
            cfg = {"sample_interval_s": 0.2, "median_window_s": 1, "ema_alpha": 1.0}
            payload = analyze_occupancy(path, ROIS, method=COBERTURA, config=cfg)
            samples = payload["samples"]
            self.assertEqual(samples[0]["t"], 0.0)
            self.assertGreater(samples[0]["pct"], 65.0)
            self.assertLess(samples[1]["pct"], 2.0)

    def test_invalid_method_raises(self):
        with self.assertRaises(ValueError):
            analyze_occupancy(self.video, ROIS, method="volume")

    def test_missing_roi_raises(self):
        with self.assertRaises(ValueError):
            analyze_occupancy(self.video, {"poligonos": {}}, method=COBERTURA)

    def test_missing_video_raises(self):
        with self.assertRaises(ValueError):
            analyze_occupancy(os.path.join(self.tmp.name, "nao_existe.avi"), ROIS)


if __name__ == "__main__":
    unittest.main()
