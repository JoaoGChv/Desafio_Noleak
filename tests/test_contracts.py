import unittest

from fosso.contracts import (
    ConchadaEvent,
    OccupancySample,
    SCHEMA_CONCHADAS,
    SCHEMA_OCCUPANCY,
    SCHEMA_TRUCKS,
    TruckEvent,
    conchadas_payload,
    occupancy_payload,
    trucks_payload,
)


class ContractsTest(unittest.TestCase):
    def test_trucks_payload(self):
        payload = trucks_payload([TruckEvent(id="CARRETA 01", start_s=0.0, end_s=12.5)])
        self.assertEqual(payload["schema"], SCHEMA_TRUCKS)
        self.assertEqual(payload["events"][0]["id"], "CARRETA 01")
        self.assertTrue(TruckEvent.from_dict(payload["events"][0]).still_present_at_end is False)

    def test_occupancy_payload_summary(self):
        payload = occupancy_payload(
            [OccupancySample(t=0.0, pct=10.0), OccupancySample(t=1.0, pct=30.0)],
            method="cobertura",
        )
        self.assertEqual(payload["schema"], SCHEMA_OCCUPANCY)
        self.assertEqual(payload["method"], "cobertura")
        self.assertEqual(payload["summary"], {"min_pct": 10.0, "max_pct": 30.0, "mean_pct": 20.0, "p50_pct": 20.0, "n_samples": 2})

    def test_conchadas_payload_counts(self):
        payload = conchadas_payload(
            [
                ConchadaEvent(t=5.0, excavator_id="ESCAVADEIRA 01", truck_id="CARRETA 01"),
                ConchadaEvent(t=20.0, excavator_id="ESCAVADEIRA 01", truck_id="CARRETA 01"),
                ConchadaEvent(t=10.0, excavator_id="ESCAVADEIRA 01", truck_id="CARRETA 02"),
            ]
        )
        self.assertEqual(payload["schema"], SCHEMA_CONCHADAS)
        self.assertEqual([e["t"] for e in payload["events"]], [5.0, 10.0, 20.0])
        self.assertEqual(
            payload["counters"],
            [
                {"excavator_id": "ESCAVADEIRA 01", "truck_id": "CARRETA 01", "count": 2},
                {"excavator_id": "ESCAVADEIRA 01", "truck_id": "CARRETA 02", "count": 1},
            ],
        )


if __name__ == "__main__":
    unittest.main()
