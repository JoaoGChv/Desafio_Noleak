import os
import shutil
import tempfile
import unittest

import cv2
import numpy as np

from fosso.video_io import VideoEncoder, iter_frames, probe, sample_frame

W, H, FPS, N = 64, 48, 10.0, 4
COLORS = [(0, 0, 255), (0, 255, 0), (255, 0, 0), (0, 255, 255)]


def make_video(path: str, n: int = N) -> None:
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    if not writer.isOpened():
        raise RuntimeError("VideoWriter mp4v indisponível")
    for i in range(n):
        frame = np.zeros((H, W, 3), dtype=np.uint8)
        frame[:] = COLORS[i % len(COLORS)]
        writer.write(frame)
    writer.release()


class VideoIoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="fosso_video_")
        self.video = os.path.join(self.tmp, "sintetico.mp4")
        make_video(self.video)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_probe(self):
        info = probe(self.video)
        self.assertEqual((info.width, info.height), (W, H))
        self.assertAlmostEqual(info.fps, FPS, places=1)
        self.assertEqual(info.frame_count, N)
        self.assertAlmostEqual(info.duration_s, N / info.fps, places=2)

    def test_probe_arquivo_ausente(self):
        with self.assertRaises(FileNotFoundError):
            probe(os.path.join(self.tmp, "nao_existe.mp4"))

    def test_iter_frames_e_step(self):
        frames = list(iter_frames(self.video))
        self.assertEqual(len(frames), N)
        self.assertAlmostEqual(frames[0][0], 0.0, places=3)
        self.assertGreater(frames[1][0], 0.0)
        for _, frame in frames:
            self.assertEqual(frame.shape, (H, W, 3))
            self.assertEqual(frame.dtype, np.uint8)
        stepped = list(iter_frames(self.video, step=2))
        self.assertEqual(len(stepped), 2)
        # frame 0 e frame 2 têm cores predominantes diferentes
        d0 = stepped[0][1].reshape(-1, 3).mean(axis=0)
        d1 = stepped[1][1].reshape(-1, 3).mean(axis=0)
        self.assertGreater(float(d0.max()), 150)
        self.assertGreater(float(d1.max()), 150)
        self.assertNotEqual(int(d0.argmax()), int(d1.argmax()))
        with self.assertRaises(ValueError):
            list(iter_frames(self.video, step=0))

    def test_sample_frame(self):
        f0 = sample_frame(self.video, 0.0)
        f2 = sample_frame(self.video, 0.2)
        d0 = f0.reshape(-1, 3).mean(axis=0)
        d2 = f2.reshape(-1, 3).mean(axis=0)
        self.assertGreater(float(d0.max()), 150)
        self.assertGreater(float(d2.max()), 150)
        self.assertNotEqual(int(d0.argmax()), int(d2.argmax()))
        with self.assertRaises(ValueError):
            sample_frame(self.video, 99.0)

    def test_encoder_gera_h264_legivel_e_close_idempotente(self):
        out = os.path.join(self.tmp, "sub", "out.mp4")
        n = 5
        with VideoEncoder(out, W, H, FPS) as enc:
            for i in range(n):
                frame = np.zeros((H, W, 3), dtype=np.uint8)
                frame[:] = COLORS[i % len(COLORS)]
                enc.write(frame)
        self.assertTrue(os.path.exists(out))
        self.assertGreater(os.path.getsize(out), 0)
        info = probe(out)
        self.assertEqual((info.width, info.height), (W, H))
        self.assertAlmostEqual(info.fps, FPS, places=1)
        self.assertEqual(info.frame_count, n)
        frames = list(iter_frames(out))
        self.assertEqual(len(frames), n)
        # i=2 usa COLORS[2]=(255,0,0) em BGR → canal azul alto após decodificar
        self.assertGreater(float(frames[2][1].reshape(-1, 3).mean(axis=0)[0]), 150)
        with self.assertRaises(ValueError):
            enc.write(np.zeros((H, W, 3), dtype=np.uint8))
        enc.close()  # idempotente
        enc.close()

    def test_encoder_frame_invalido(self):
        out = os.path.join(self.tmp, "invalido.mp4")
        with VideoEncoder(out, W, H, FPS) as enc:
            with self.assertRaises(ValueError):
                enc.write(np.zeros((H, W + 2, 3), dtype=np.uint8))
            enc.write(np.zeros((H, W, 3), dtype=np.uint8))


if __name__ == "__main__":
    unittest.main()
