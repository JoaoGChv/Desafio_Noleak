import os
import tempfile
import unittest

import cv2
import numpy as np

from fosso.contracts import SCHEMA_TRUCKS
from fosso.trucks import (
    analyze_trucks,
    assign_ids,
    presence_intervals,
    signature_distance,
)

SIG_A = {"blue_excess": 0.004, "blue": 0.017, "red": 0.016, "white": 0.23, "dark": 0.44, "yellow": 0.0}
SIG_A2 = {"blue_excess": 0.005, "blue": 0.020, "red": 0.014, "white": 0.24, "dark": 0.42, "yellow": 0.0}
SIG_B = {"blue_excess": 0.024, "blue": 0.038, "red": 0.001, "white": 0.31, "dark": 0.34, "yellow": 0.0}


def _series(duration_s=20.0, fps=2.0, occupied=((2.0, 6.0),)):
    ts = np.arange(0.0, duration_s + 1e-9, 1.0 / fps)
    scores = np.full(ts.size, 0.05)
    for a, b in occupied:
        scores[(ts >= a) & (ts <= b)] = 0.5
    return ts, scores


class PresenceIntervalsTest(unittest.TestCase):
    def test_events_and_short_gap_merged(self):
        ts, sc = _series(occupied=((2.0, 6.0), (7.0, 10.0), (14.0, 17.0)))
        events, _ = presence_intervals(ts, sc, 20.0, gap_fill_s=3.0, min_duration_s=2.0)
        self.assertEqual(len(events), 2)
        self.assertAlmostEqual(events[0]["start_s"], 1.75, delta=0.6)
        self.assertAlmostEqual(events[0]["end_s"], 10.25, delta=0.6)
        self.assertAlmostEqual(events[1]["start_s"], 13.75, delta=0.6)
        self.assertAlmostEqual(events[1]["end_s"], 17.25, delta=0.6)
        self.assertFalse(events[0]["still_present_at_end"])
        self.assertFalse(events[1]["still_present_at_end"])

    def test_short_blip_dropped_and_present_at_end(self):
        ts, sc = _series(duration_s=16.0, occupied=((0.0, 3.0), (5.0, 5.5), (12.0, 16.0)))
        events, _ = presence_intervals(ts, sc, 16.0)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["start_s"], 0.0)
        self.assertAlmostEqual(events[0]["end_s"], 3.25, delta=0.6)
        self.assertFalse(events[0]["still_present_at_end"])
        self.assertAlmostEqual(events[1]["start_s"], 11.75, delta=0.6)
        self.assertEqual(events[1]["end_s"], 16.0)
        self.assertTrue(events[1]["still_present_at_end"])

    def test_flat_signal_yields_no_events(self):
        ts, _ = _series()
        events, _ = presence_intervals(ts, np.full(ts.size, 0.2), 20.0)
        self.assertEqual(events, [])


class ReIdTest(unittest.TestCase):
    def test_same_truck_keeps_id_different_gets_next(self):
        self.assertLess(signature_distance(SIG_A, SIG_A2), 0.010)
        self.assertGreater(signature_distance(SIG_A, SIG_B), 0.010)
        ids = assign_ids([SIG_A, SIG_B, SIG_A2, SIG_B])
        self.assertEqual([r["id"] for r in ids], ["CARRETA 01", "CARRETA 02", "CARRETA 01", "CARRETA 02"])
        self.assertEqual([r["new"] for r in ids], [True, True, False, False])

    def test_consecutive_entries_same_truck_share_id(self):
        ids = assign_ids([SIG_A, SIG_A2, SIG_A])
        self.assertEqual([r["id"] for r in ids], ["CARRETA 01", "CARRETA 01", "CARRETA 01"])


class SyntheticVideoTest(unittest.TestCase):
    W, H, FPS, DUR = 320, 240, 10.0, 16.0

    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(0)
        cls.bg = np.clip(70 + rng.integers(-8, 9, (cls.H, cls.W, 3)), 0, 255).astype(np.uint8)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.video = os.path.join(cls.tmp.name, "sintetico.mp4")
        writer = cv2.VideoWriter(cls.video, cv2.VideoWriter_fourcc(*"mp4v"), cls.FPS, (cls.W, cls.H))
        # (inicio, fim, tipo): A = carroceria escura, B = carroceria azul
        timeline = [(0.0, 3.0, "A"), (5.0, 9.0, "B"), (11.0, 16.0, "A")]
        for i in range(int(cls.DUR * cls.FPS)):
            t = i / cls.FPS
            frame = cls.bg.copy()
            for a, b, kind in timeline:
                if a <= t < b:
                    cls._draw_truck(frame, kind)
            writer.write(frame)
        writer.release()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @staticmethod
    def _draw_truck(frame, kind):
        body = (30, 30, 30) if kind == "A" else (200, 90, 20)
        cv2.rectangle(frame, (110, 60), (210, 130), body, -1)
        cv2.rectangle(frame, (115, 130), (205, 195), (225, 225, 225), -1)
        cv2.rectangle(frame, (130, 140), (190, 160), (20, 20, 20), -1)
        if kind == "A":
            cv2.rectangle(frame, (150, 100), (170, 118), (30, 30, 200), -1)

    def test_end_to_end_synthetic(self):
        rois = {"poligonos": {"corredor": [[80, 40], [240, 40], [240, 210], [80, 210]]}}
        payload = analyze_trucks(self.video, rois, config={"sample_fps": 2.0})
        self.assertEqual(payload["schema"], SCHEMA_TRUCKS)
        events = payload["events"]
        self.assertEqual(len(events), 3, events)
        self.assertEqual([e["id"] for e in events], ["CARRETA 01", "CARRETA 02", "CARRETA 01"])
        esperado = [(0.0, 3.0, False), (5.0, 9.0, False), (11.0, self.DUR, True)]
        for ev, (ini, fim, still) in zip(events, esperado):
            self.assertAlmostEqual(ev["start_s"], ini, delta=0.7)
            self.assertAlmostEqual(ev["end_s"], fim, delta=0.7)
            self.assertEqual(ev["still_present_at_end"], still)
            self.assertGreater(ev["confidence"], 0.5)
            self.assertTrue(ev["visual_signature"])
        self.assertEqual(events[-1]["end_s"], payload["meta"]["duration_s"])
        starts = [e["start_s"] for e in events]
        ends = [e["end_s"] for e in events]
        self.assertEqual(starts, sorted(starts))
        for a, b in zip(ends, starts[1:]):
            self.assertLessEqual(a, b)

    def test_missing_corridor_raises(self):
        with self.assertRaises(ValueError):
            analyze_trucks(self.video, {"poligonos": {}})

    def test_short_video_raises(self):
        curto = os.path.join(self.tmp.name, "curto.mp4")
        writer = cv2.VideoWriter(curto, cv2.VideoWriter_fourcc(*"mp4v"), 2.0, (320, 240))
        for _ in range(2):
            writer.write(self.bg)
        writer.release()
        rois = {"poligonos": {"corredor": [[80, 40], [240, 40], [240, 210], [80, 210]]}}
        with self.assertRaises(ValueError):
            analyze_trucks(curto, rois, config={"sample_fps": 2.0})


if __name__ == "__main__":
    unittest.main()
