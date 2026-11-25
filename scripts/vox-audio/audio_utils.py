"""Fungsi bantu audio (numpy + ffmpeg) untuk skill VOX STYLE MOTION INDO RUPAD."""
import subprocess
import wave
import numpy as np

SR = 44100


def load_audio(path, channels=2, sr=SR):
    """Decode berkas audio/video apa pun lewat ffmpeg -> array float32 (n, channels)."""
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-vn", "-f", "f32le",
           "-ac", str(channels), "-ar", str(sr), "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, channels).copy()


def write_wav(path, a, sr=SR):
    pcm = (np.clip(a, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(a.shape[1])
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def db(x):
    return 20 * np.log10(max(float(x), 1e-9))


def rms(a):
    return float(np.sqrt(np.mean(np.square(a)))) if len(a) else 0.0


def trim_silence(a, thresh_db=-45, pad_start=0.03, pad_end=0.08, sr=SR):
    thr = 10 ** (thresh_db / 20)
    idx = np.where(np.abs(a).max(axis=1) > thr)[0]
    if len(idx) == 0:
        return a
    s = max(idx[0] - int(pad_start * sr), 0)
    e = min(idx[-1] + int(pad_end * sr), len(a))
    return a[s:e]
