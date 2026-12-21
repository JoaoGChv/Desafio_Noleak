"""Leitura e escrita de vídeo via OpenCV e ffmpeg."""
from __future__ import annotations

import os
import subprocess
from collections.abc import Iterator

import cv2
import numpy as np

from .contracts import VideoInfo

FFMPEG = os.environ.get("FFMPEG_BIN", "ffmpeg")


def probe(path: str) -> VideoInfo:
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise FileNotFoundError(f"não foi possível abrir o vídeo: {path}")
    try:
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = float(cap.get(cv2.CAP_PROP_FPS))
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    finally:
        cap.release()
    if width <= 0 or height <= 0 or fps <= 0:
        raise ValueError(f"metadados inválidos para {path}: {width}x{height}@{fps}")
    return VideoInfo(
        width=width,
        height=height,
        fps=fps,
        duration_s=frame_count / fps,
        frame_count=frame_count,
    )


def iter_frames(path: str, step: int = 1) -> Iterator[tuple[float, np.ndarray]]:
    if step < 1:
        raise ValueError("step deve ser >= 1")
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise FileNotFoundError(f"não foi possível abrir o vídeo: {path}")
    fps = float(cap.get(cv2.CAP_PROP_FPS)) or 1.0
    try:
        idx = 0
        while True:
            if idx % step == 0:
                ok, frame = cap.read()
                if not ok:
                    break
                yield idx / fps, frame
            else:
                if not cap.grab():
                    break
            idx += 1
    finally:
        cap.release()


def sample_frame(path: str, t_s: float) -> np.ndarray:
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise FileNotFoundError(f"não foi possível abrir o vídeo: {path}")
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS)) or 1.0
        frame_idx = max(0, int(round(t_s * fps)))
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ok, frame = cap.read()
        if not ok:
            raise ValueError(f"não foi possível ler o frame em t={t_s}s de {path}")
        return frame
    finally:
        cap.release()


class VideoEncoder:
    """Codifica frames BGR em H.264/yuv420p (+faststart) via pipe do ffmpeg."""

    def __init__(self, out_path: str, width: int, height: int, fps: float):
        self.out_path = out_path
        self.width = int(width)
        self.height = int(height)
        self.fps = float(fps)
        parent = os.path.dirname(os.path.abspath(out_path))
        os.makedirs(parent, exist_ok=True)
        cmd = [
            FFMPEG, "-y", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "bgr24",
            "-s", f"{self.width}x{self.height}", "-r", f"{self.fps:g}", "-i", "-",
            "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-preset", "veryfast", "-crf", "20",
            "-movflags", "+faststart", out_path,
        ]
        self._proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE
        )
        self._closed = False

    def write(self, frame: np.ndarray) -> None:
        if self._closed:
            raise ValueError("encoder já foi fechado")
        if frame.shape != (self.height, self.width, 3) or frame.dtype != np.uint8:
            raise ValueError(
                f"frame inválido {frame.shape} {frame.dtype}; esperado "
                f"({self.height}, {self.width}, 3) uint8"
            )
        try:
            self._proc.stdin.write(np.ascontiguousarray(frame).tobytes())
        except BrokenPipeError as exc:
            err = self._proc.stderr.read().decode("utf-8", "replace")
            raise RuntimeError(f"ffmpeg encerrou a entrada: {err}") from exc

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if self._proc.stdin and not self._proc.stdin.closed:
                self._proc.stdin.close()
        finally:
            stderr = self._proc.stderr.read().decode("utf-8", "replace")
            self._proc.stderr.close()
            code = self._proc.wait()
        if code != 0:
            raise RuntimeError(f"ffmpeg falhou (código {code}): {stderr}")

    def __enter__(self) -> "VideoEncoder":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
