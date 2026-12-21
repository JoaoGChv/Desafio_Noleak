import os
import tempfile
import unittest

import cv2
import numpy as np

from fosso.conchadas import (
    DEFAULTS,
    analyze_conchadas,
    atribuir_carreta,
    detectar_eventos,
    montar_payload,
    zonas_por_roi,
)
from fosso.contracts import SCHEMA_CONCHADAS, trucks_payload


ROIS_SINT = {
    "video": {"width": 640, "height": 480, "fps": 10.0},
    "poligonos": {
        "corredor": [[0, 0], [10, 0], [10, 10], [0, 10]],
        "fosso": [[300, 300], [600, 300], [600, 450], [300, 450]],
        "carregamento": [[100, 100], [400, 100], [400, 400], [100, 400]],
    },
}


def serie_ciclos(fps=10.0, ciclos=3, dig_s=4.0, despejo_s=5.0, pausa_s=6.0):
    """Série sintética de energia na zona de despejo: baixa escavando, alta despejando."""
    blocos = [np.full(int(2 * fps), 0.6)]
    for _ in range(ciclos):
        blocos.append(np.full(int(dig_s * fps), 0.7))
        despejo = np.full(int(despejo_s * fps), 11.0)
        # solavanco no meio do despejo não pode virar nova conchada
        meio = len(despejo) // 2
        despejo[meio : meio + int(0.8 * fps)] = 0.9
        blocos.append(despejo)
        blocos.append(np.full(int(pausa_s * fps), 0.6))
    return np.concatenate(blocos)


class DeteccaoSinteticaTest(unittest.TestCase):
    def test_conta_um_evento_por_ciclo_com_solavanco(self):
        energia = serie_ciclos()
        eventos = detectar_eventos(energia, fps=10.0)
        self.assertEqual(len(eventos), 3)
        esperados = [2.0 + 4.0, 2.0 + 4.0 + 5.0 + 6.0 + 4.0, 2.0 + 2 * (4.0 + 5.0 + 6.0) + 4.0]
        for ev, esp in zip(eventos, esperados):
            self.assertAlmostEqual(ev["t"], esp, delta=0.4)
            self.assertGreaterEqual(ev["confidence"], 0.3)
            self.assertLessEqual(ev["confidence"], 0.98)

    def test_pulso_curto_nao_conta(self):
        energia = np.full(200, 0.6)
        energia[50:53] = 7.0  # 0.3 s: após suavização não sustenta a confirmação
        self.assertEqual(detectar_eventos(energia, fps=10.0), [])

    def test_histerese_so_rearma_apos_saida_sustentada(self):
        # platô longo (15 s) com oscilações curtas: 1 evento
        energia = np.full(300, 0.6)
        energia[20:170] = 10.0
        for k in (50, 90, 130):
            energia[k : k + 10] = 0.8  # 1 s abaixo do limiar baixo (< rearme 1.5 s)
        self.assertEqual(len(detectar_eventos(energia, fps=10.0)), 1)
        # depois de 2 s baixo, um novo platô conta o 2º evento
        energia[200:260] = 10.0
        eventos = detectar_eventos(energia, fps=10.0)
        self.assertEqual(len(eventos), 2)
        self.assertAlmostEqual(eventos[0]["t"], 2.0, delta=0.3)
        self.assertAlmostEqual(eventos[1]["t"], 20.0, delta=0.3)

    def test_serie_vazia(self):
        self.assertEqual(detectar_eventos([], fps=10.0), [])

    def test_confianca_menor_sem_escavacao_previa(self):
        esq = np.full(200, 0.6)
        esq[100:140] = 10.0
        dir_ = np.zeros(200)
        dir_[40:90] = 8.0
        com_escavacao = detectar_eventos(esq, dir_, fps=10.0)[0]
        sem_escavacao = detectar_eventos(esq, np.zeros(200), fps=10.0)[0]
        self.assertGreater(com_escavacao["confidence"], sem_escavacao["confidence"])

    def test_zonas_derivadas_so_dos_poligonos(self):
        esq, dir_ = zonas_por_roi(ROIS_SINT)
        x0, y0, x1, y1 = esq
        self.assertTrue(100 <= x0 < x1 < 250)
        self.assertTrue(100 <= y0 < y1 < 250)
        dx0, dy0, dx1, dy1 = dir_
        self.assertTrue(250 <= dx0 < dx1 <= 400)
        self.assertEqual((dy0, dy1), (100, 265))


class AtribuicaoECountersTest(unittest.TestCase):
    TRUCKS = trucks_payload(
        [
            {"id": "CARRETA 01", "start_s": 0.0, "end_s": 30.0},
            {"id": "CARRETA 02", "start_s": 30.0, "end_s": 120.0},
        ]
    )

    def test_atribuicao_por_intervalo_inclusivo(self):
        self.assertEqual(atribuir_carreta(0.0, self.TRUCKS), "CARRETA 01")
        self.assertEqual(atribuir_carreta(29.9, self.TRUCKS), "CARRETA 01")
        self.assertEqual(atribuir_carreta(30.0, self.TRUCKS), "CARRETA 02")
        self.assertEqual(atribuir_carreta(120.0, self.TRUCKS), "CARRETA 02")
        self.assertIsNone(atribuir_carreta(120.1, self.TRUCKS))

    def test_atribuicao_sem_trucks(self):
        self.assertIsNone(atribuir_carreta(10.0, None))
        self.assertIsNone(atribuir_carreta(10.0, {"schema": "fosso.trucks.v1", "events": []}))

    def test_payload_schema_e_counters(self):
        energia = serie_ciclos(ciclos=3)
        trucks = trucks_payload(
            [
                {"id": "CARRETA 01", "start_s": 0.0, "end_s": 30.0},
                {"id": "CARRETA 02", "start_s": 30.0, "end_s": 120.0},
            ]
        )
        payload = montar_payload(energia, None, 10.0, ROIS_SINT, trucks=trucks)
        self.assertEqual(payload["schema"], SCHEMA_CONCHADAS)
        self.assertEqual([e["t"] for e in payload["events"]], sorted(e["t"] for e in payload["events"]))
        self.assertEqual(len(payload["events"]), 3)
        for ev in payload["events"]:
            self.assertEqual(ev["excavator_id"], "ESCAVADEIRA 01")
            self.assertIn(ev["truck_id"], ("CARRETA 01", "CARRETA 02"))
            self.assertGreaterEqual(ev["confidence"], 0.0)
            self.assertLessEqual(ev["confidence"], 1.0)
        por_id = {e["id"] for e in trucks["events"]}
        self.assertTrue(all(e["truck_id"] in por_id for e in payload["events"]))
        total = sum(c["count"] for c in payload["counters"])
        self.assertEqual(total, len(payload["events"]))
        self.assertEqual(
            payload["counters"],
            [
                {"excavator_id": "ESCAVADEIRA 01", "truck_id": "CARRETA 01", "count": 2},
                {"excavator_id": "ESCAVADEIRA 01", "truck_id": "CARRETA 02", "count": 1},
            ],
        )

    def test_payload_sem_trucks_fica_com_truck_id_null(self):
        payload = montar_payload(serie_ciclos(ciclos=2), None, 10.0, ROIS_SINT, trucks=None)
        self.assertTrue(all(e["truck_id"] is None for e in payload["events"]))
        self.assertEqual(payload["counters"], [{"excavator_id": "ESCAVADEIRA 01", "truck_id": None, "count": 2}])


class VideoSinteticoTest(unittest.TestCase):
    def test_analyze_conchadas_ponta_a_ponta(self):
        fps = 10.0
        largura, altura = 480, 360
        rois = {
            "video": {"width": largura, "height": altura, "fps": fps},
            "poligonos": {
                "corredor": [[20, 20], [40, 20], [40, 40], [20, 40]],
                "fosso": [[280, 220], [460, 220], [460, 340], [280, 340]],
                "carregamento": [[40, 40], [440, 40], [440, 320], [40, 320]],
            },
        }
        # zonas derivadas: esq = (60,40)-(208,152); dir = (240,40)-(440,194)
        rng = np.random.default_rng(7)
        fundo = rng.integers(70, 110, size=(altura, largura, 3), dtype=np.uint8)
        bloco = rng.integers(170, 240, size=(70, 70, 3), dtype=np.uint8)
        # (início, fim, zona) em segundos
        fases = [(8.0, 11.0, "esq"), (15.0, 18.0, "dir"), (19.0, 22.0, "esq")]
        tmp = tempfile.mkdtemp()
        caminho = os.path.join(tmp, "sintetico.avi")
        writer = cv2.VideoWriter(caminho, cv2.VideoWriter_fourcc(*"MJPG"), fps, (largura, altura))
        self.assertTrue(writer.isOpened())
        for i in range(int(30 * fps)):
            t = i / fps
            frame = fundo.copy()
            for inicio, fim, zona in fases:
                if inicio <= t < fim:
                    passo = int((t - inicio) * fps)
                    if zona == "esq":
                        x = 62 + (passo * 6) % 60
                        y = 60
                    else:
                        x = 250 + (passo * 6) % 100
                        y = 80
                    frame[y : y + 70, x : x + 70] = bloco
            writer.write(frame)
        writer.release()

        trucks = trucks_payload(
            [
                {"id": "CARRETA 01", "start_s": 0.0, "end_s": 18.5},
                {"id": "CARRETA 02", "start_s": 18.5, "end_s": 30.0},
            ]
        )
        payload = analyze_conchadas(caminho, rois, trucks=trucks)
        self.assertEqual(payload["schema"], SCHEMA_CONCHADAS)
        self.assertEqual(len(payload["events"]), 2)
        self.assertAlmostEqual(payload["events"][0]["t"], 8.0, delta=0.6)
        self.assertAlmostEqual(payload["events"][1]["t"], 19.0, delta=0.6)
        self.assertEqual([e["truck_id"] for e in payload["events"]], ["CARRETA 01", "CARRETA 02"])
        self.assertEqual(
            payload["counters"],
            [
                {"excavator_id": "ESCAVADEIRA 01", "truck_id": "CARRETA 01", "count": 1},
                {"excavator_id": "ESCAVADEIRA 01", "truck_id": "CARRETA 02", "count": 1},
            ],
        )
        # sem trucks: eventos continuam, truck_id fica None
        sem = analyze_conchadas(caminho, rois, trucks=None)
        self.assertEqual(len(sem["events"]), 2)
        self.assertTrue(all(e["truck_id"] is None for e in sem["events"]))
        # limiares padrão documentados
        self.assertLess(DEFAULTS["limiar_baixo"], DEFAULTS["limiar_despejo"])

    def test_zona_fora_do_quadro_levanta_erro(self):
        tmp = tempfile.mkdtemp()
        caminho = os.path.join(tmp, "curto.avi")
        writer = cv2.VideoWriter(caminho, cv2.VideoWriter_fourcc(*"MJPG"), 5.0, (64, 48))
        for _ in range(3):
            writer.write(np.zeros((48, 64, 3), dtype=np.uint8))
        writer.release()
        rois = {"poligonos": {"carregamento": [[100, 100], [300, 100], [300, 300], [100, 300]]}}
        with self.assertRaises(ValueError):
            analyze_conchadas(caminho, rois)


if __name__ == "__main__":
    unittest.main()
