import unittest

import numpy as np

from fosso.contracts import (
    ConchadaEvent,
    OccupancySample,
    TruckEvent,
    conchadas_payload,
    occupancy_payload,
    trucks_payload,
)
from fosso.overlay import (
    draw_conchadas_overlay,
    draw_occupancy_overlay,
    draw_polygon,
    draw_truck_overlay,
    render_frame,
)

H, W = 720, 1280
ROIS = {
    "poligonos": {
        "corredor": [[40, 300], [200, 300], [220, 600], [40, 600]],
        "fosso": [[300, 300], [800, 300], [860, 600], [320, 620]],
        "carregamento": [[40, 250], [400, 250], [440, 420], [60, 440]],
    },
    "extras": {},
}


def frame0() -> np.ndarray:
    return np.full((H, W, 3), 30, dtype=np.uint8)


def trucks():
    return trucks_payload([
        TruckEvent(id="CARRETA 01", start_s=0.0, end_s=100.0),
        TruckEvent(id="CARRETA 02", start_s=200.0, end_s=400.0),
        TruckEvent(id="CARRETA 03", start_s=3700.0, end_s=3800.0),
    ])


def occupancy():
    return occupancy_payload(
        [OccupancySample(t=10.0, pct=40.0), OccupancySample(t=20.0, pct=62.3), OccupancySample(t=30.0, pct=80.0)],
        method="cobertura",
    )


def conchadas():
    return conchadas_payload([
        ConchadaEvent(t=5.0, excavator_id="ESCAVADEIRA 01", truck_id="CARRETA 01"),
        ConchadaEvent(t=15.0, excavator_id="ESCAVADEIRA 01", truck_id="CARRETA 01"),
        ConchadaEvent(t=25.0, excavator_id="ESCAVADEIRA 01", truck_id="CARRETA 02"),
        ConchadaEvent(t=35.0, excavator_id="ESCAVADEIRA 02", truck_id=None),
    ])


class OverlayTest(unittest.TestCase):
    def test_draw_polygon_altera_frame(self):
        frame = frame0()
        out = draw_polygon(frame, ROIS["poligonos"]["corredor"], (0, 170, 255), label="CORREDOR", alpha=0.3)
        self.assertIs(out, frame)
        self.assertEqual(out.shape, (H, W, 3))
        self.assertEqual(out.dtype, np.uint8)
        self.assertTrue((out != 30).any())
        # poucos pontos não deve quebrar
        self.assertIsNotNone(draw_polygon(frame0(), [[1, 1], [2, 2]], (0, 0, 255)))

    def test_draw_truck_overlay(self):
        act = draw_truck_overlay(frame0(), ROIS, trucks(), 50.0)
        self.assertTrue((act != frame0()).any())
        empty = draw_truck_overlay(frame0(), ROIS, trucks(), 150.0)
        self.assertTrue((empty != frame0()).any())
        none = draw_truck_overlay(frame0(), ROIS, None, 50.0)
        self.assertTrue((none != frame0()).any())
        vazio = draw_truck_overlay(frame0(), ROIS, {"schema": "fosso.trucks.v1", "events": []}, 50.0)
        self.assertTrue((vazio != frame0()).any())
        # > 1h usa hh:mm:ss
        self.assertTrue((draw_truck_overlay(frame0(), ROIS, trucks(), 3750.0) != frame0()).any())
        # limite end_s inclusivo
        self.assertTrue((draw_truck_overlay(frame0(), ROIS, trucks(), 100.0) != frame0()).any())

    def test_draw_occupancy_overlay(self):
        out = draw_occupancy_overlay(frame0(), ROIS, occupancy(), 25.0)
        self.assertTrue((out != frame0()).any())
        for payload in (None, {}, {"samples": []}):
            out = draw_occupancy_overlay(frame0(), ROIS, payload, 25.0)
            self.assertTrue((out != frame0()).any())
        # antes da primeira amostra usa a primeira
        out = draw_occupancy_overlay(frame0(), ROIS, occupancy(), 0.0)
        self.assertTrue((out != frame0()).any())

    def test_occupancy_percentual_escolhido(self):
        # t=25 → deve usar 62.3% (amostra de t=20), não 80% (t=30)
        a = draw_occupancy_overlay(frame0(), ROIS, occupancy(), 25.0)
        b = draw_occupancy_overlay(frame0(), ROIS, occupancy(), 20.0)
        c = draw_occupancy_overlay(frame0(), ROIS, occupancy(), 30.0)
        self.assertTrue(np.array_equal(a, b))
        self.assertFalse(np.array_equal(a, c))

    def test_draw_conchadas_overlay(self):
        out = draw_conchadas_overlay(frame0(), ROIS, conchadas(), 20.0)
        self.assertTrue((out != frame0()).any())
        for payload in (None, {}, {"events": []}, {"events": [], "counters": []}):
            out = draw_conchadas_overlay(frame0(), ROIS, payload, 20.0)
            self.assertTrue((out != frame0()).any())
        # antes do primeiro evento: 0 conchadas
        self.assertTrue((draw_conchadas_overlay(frame0(), ROIS, conchadas(), 0.0) != frame0()).any())
        # destaque só para a carreta ativa informada (sem heurística pelo último evento)
        sem = draw_conchadas_overlay(frame0(), ROIS, conchadas(), 20.0)
        ativa = draw_conchadas_overlay(frame0(), ROIS, conchadas(), 20.0, active_truck="CARRETA 01")
        outra = draw_conchadas_overlay(frame0(), ROIS, conchadas(), 20.0, active_truck="CARRETA 02")
        self.assertTrue(np.array_equal(sem, outra))
        self.assertFalse(np.array_equal(sem, ativa))

    def test_render_frame_combinado_e_none(self):
        base = frame0()
        sem = render_frame(frame0(), 12.0, ROIS)
        self.assertTrue(np.array_equal(sem, base))
        sem = render_frame(frame0(), 12.0, ROIS, trucks_payload=None,
                           occupancy_payload=None, conchadas_payload=None)
        self.assertTrue(np.array_equal(sem, base))

        full = render_frame(frame0(), 12.0, ROIS, trucks(), occupancy(), conchadas())
        self.assertTrue((full != base).any())
        # cada payload isolado desenha só a sua análise
        only_t = render_frame(frame0(), 12.0, ROIS, trucks_payload=trucks())
        only_o = render_frame(frame0(), 12.0, ROIS, occupancy_payload=occupancy())
        only_c = render_frame(frame0(), 12.0, ROIS, conchadas_payload=conchadas())
        self.assertTrue((only_t != base).any() and (only_o != base).any() and (only_c != base).any())
        self.assertFalse(np.array_equal(only_t, only_o))
        self.assertFalse(np.array_equal(only_o, only_c))

    def test_acentos_e_frame_pequeno(self):
        rois = {"poligonos": {"corredor": [[1, 1], [30, 1], [30, 30]], "fosso": [[10, 10], [50, 10], [50, 40]],
                              "carregamento": [[0, 0], [40, 0], [40, 30]]}, "extras": {}}
        small = np.zeros((40, 60, 3), dtype=np.uint8)
        out = render_frame(small, 3.0, rois, trucks(), occupancy(), conchadas())
        self.assertEqual(out.shape, (40, 60, 3))
        self.assertTrue((out != 0).any())


if __name__ == "__main__":
    unittest.main()
