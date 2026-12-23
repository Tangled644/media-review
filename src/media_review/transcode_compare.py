import os
import re
import shutil
import subprocess
import tempfile
import threading

from imageio_ffmpeg import get_ffmpeg_exe


class TranscodeCancelled(Exception):
    pass


class TranscodeCompare:
    def __init__(self, video1: str, video2: str, HWaccel=False):
        self.video1 = video1
        self.video2 = video2
        self.HWaccel = HWaccel

        self.ffmpeg = get_ffmpeg_exe()
        if self.ffmpeg is None:
            self.ffmpeg = shutil.which("ffmpeg")
            if self.ffmpeg is None:
                raise FileNotFoundError("ffmpeg not found")

        print(f"Using ffmpeg located at: {self.ffmpeg}")
        self.tmp_dir = tempfile.mkdtemp(prefix="transcode_")
        self.temp_path = os.path.join(self.tmp_dir, "blend.mp4")
        self.rendered = False

        self._cancel = threading.Event()
        self._lock = threading.Lock()
        self._proc = None

    def cancel(self):
        self._cancel.set()
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                self._proc.terminate()

    def transcode(self):
        output_fps = min(self.get_fps(self.video1), self.get_fps(self.video2))

        cmd = [
            self.ffmpeg,
            "-y",
            "-hwaccel",
            "auto",
            "-i",
            self.video1,
            "-i",
            self.video2,
            "-filter_complex",
            f"[0:v]fps={output_fps}[v0];[1:v]fps={output_fps}[v1];[v0][v1]blend=all_mode=difference,format=yuv420p[v]",
            "-map",
            "[v]",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-threads",
            "0",
            "-an",
            self.temp_path,
        ]

        with self._lock:
            if self._cancel.is_set():
                raise TranscodeCancelled()
            self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)  # ty: ignore[no-matching-overload]

        _, err = self._proc.communicate()
        code = self._proc.returncode
        with self._lock:
            self._proc = None
        if self._cancel.is_set():
            raise TranscodeCancelled()
        if code != 0:
            raise RuntimeError(err)
        self.rendered = True
        return self.temp_path

    def get_fps(self, video: str):
        if self.ffmpeg is None:
            raise FileNotFoundError("ffmpeg not on PATH")

        result = subprocess.run([self.ffmpeg, "-i", video], check=False, capture_output=True, text=True)
        match = re.search(r"(\d+(?:\.\d+)?) fps", result.stderr)
        if match is None:
            raise RuntimeError(f"Failed to find FPS: {result.stderr}")

        return float(match.group(1))

    def cleanup(self):
        self.cancel()
        with self._lock:
            p = self._proc
        if p is not None:
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()

        shutil.rmtree(self.tmp_dir, ignore_errors=True)
