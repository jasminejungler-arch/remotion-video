#!/usr/bin/env python3
"""Master Historical Print & Heritage Documentary Audio Engine
for 'Asal-Usul Nama Indonesia (1850–1928)' (48kHz stereo, 1:1 synced to Charon VO).

Layers:
  1. Indonesian Documentary VO (Google AI Studio Gemini TTS — Charon,
     scripts/charon-default-style.txt: commanding, rich vocal modulation, dramatic pause).
  2. FluidSynth (FluidR3_GM) 19th-Century Chamber-to-Sovereign Orchestral Score
     (G Minor scholarly intrigue -> triumphant G Major Sumpah Pemuda 1928 finale):
     String Ensemble, Solo Cello, Solo Violin, Contrabass, Harpsichord/Classical Piano,
     French Horn, Choir Aahs (1928) & Timpani + 2.3s Warm Concert Hall Reverb.
  3. Subtle Historical Ambience: Warm archival library room tone + distant 1850 Singapore harbor hush.
  4. Precision Archival Print Foley locked 1:1 to phrases in cues.json:
     iron letterpress clacks, parchment page turns, fountain pen ink scratches (u -> o!),
     crimson strikethrough strokes, brass bookplate thuds, and Sumpah Pemuda orchestral swell.
  5. Smooth RMS VO Sidechain Ducking + Broadcast -14 LUFS Loudnorm Mastering.
"""
import asyncio
import json
import math
import os
import struct
import subprocess
import wave
import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

SR = 48000
SF2_CANDIDATES = [
    "/usr/share/sounds/sf2/FluidR3_GM.sf2",
    "/usr/share/soundfonts/FluidR3_GM.sf2",
    "/usr/share/sounds/sf2/default-GM.sf2",
]


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    u = np.clip((x - e0) / max(e1 - e0, 1e-9), 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


def bandpass(sig: np.ndarray, lo: float, hi: float, order: int = 3) -> np.ndarray:
    lo = max(14.0, min(lo, SR * 0.45))
    hi = max(lo + 10.0, min(hi, SR * 0.48))
    sos = butter(order, [lo, hi], btype="bandpass", fs=SR, output="sos")
    return sosfilt(sos, sig)


def lowpass(sig: np.ndarray, cutoff: float, order: int = 3) -> np.ndarray:
    cutoff = max(20.0, min(cutoff, SR * 0.48))
    sos = butter(order, cutoff, btype="lowpass", fs=SR, output="sos")
    return sosfilt(sos, sig)


def highpass(sig: np.ndarray, cutoff: float, order: int = 2) -> np.ndarray:
    cutoff = max(15.0, min(cutoff, SR * 0.45))
    sos = butter(order, cutoff, btype="highpass", fs=SR, output="sos")
    return sosfilt(sos, sig)


def norm_peak(x: np.ndarray, target: float = 1.0) -> np.ndarray:
    p = float(np.max(np.abs(x)))
    return x * (target / p) if p > 1e-9 else x


def convolution_hall_reverb(L: np.ndarray, R: np.ndarray, rng: np.random.Generator,
                            rt60: float = 2.3, wet: float = 0.27) -> tuple[np.ndarray, np.ndarray]:
    ir_len = int(rt60 * SR)
    t_ir = np.arange(ir_len, dtype=np.float64) / SR
    decay = np.exp(-6.907755 * t_ir / rt60) * smoothstep(0.0, 0.022, t_ir)
    irL = lowpass(rng.standard_normal(ir_len) * decay, 4300.0, order=2)
    irR = lowpass(rng.standard_normal(ir_len) * decay, 4300.0, order=2)
    for ms, gL, gR in [(20, 0.36, 0.14), (45, 0.16, 0.34), (78, 0.22, 0.12), (118, 0.12, 0.20)]:
        idx = int(ms * SR / 1000)
        if idx < ir_len:
            irL[idx] += gL
            irR[idx] += gR
    e = math.sqrt(float(np.sum(irL * irL)) + 1e-9)
    irL /= e
    irR /= e
    wetL = fftconvolve(L, irL, mode="full")[: len(L)]
    wetR = fftconvolve(R, irR, mode="full")[: len(R)]
    return L * (1.0 - wet * 0.30) + wetL * wet, R * (1.0 - wet * 0.30) + wetR * wet


def add_stereo(L: np.ndarray, R: np.ndarray, sig: np.ndarray, t0: float, gain: float = 1.0, pan: float = 0.0):
    i0 = int(round(t0 * SR))
    if i0 >= len(L) or i0 + len(sig) <= 0:
        return
    s0 = max(0, -i0)
    d0 = max(0, i0)
    length = min(len(sig) - s0, len(L) - d0)
    if length <= 0:
        return
    ang = (pan + 1.0) * (math.pi * 0.25)
    seg = sig[s0 : s0 + length]
    L[d0 : d0 + length] += seg * (math.cos(ang) * gain)
    R[d0 : d0 + length] += seg * (math.sin(ang) * gain)


class MiniMidi:
    TPQ = 480
    TICKS_PER_SEC = 960.0

    def __init__(self):
        self.tracks: list[list[tuple[int, bytes]]] = []

    def new_track(self) -> int:
        self.tracks.append([])
        return len(self.tracks) - 1

    def sec_to_tick(self, sec: float) -> int:
        return max(0, int(round(sec * self.TICKS_PER_SEC)))

    def program(self, trk: int, ch: int, prog: int, t: float = 0.0):
        self.tracks[trk].append((self.sec_to_tick(t), bytes([0xC0 | (ch & 0xF), prog & 0x7F])))

    def cc(self, trk: int, ch: int, ctrl: int, val: int, t: float):
        self.tracks[trk].append((self.sec_to_tick(t), bytes([0xB0 | (ch & 0xF), ctrl & 0x7F, max(0, min(127, val))])))

    def note(self, trk: int, ch: int, pitch: int, vel: int, t0: float, dur: float):
        if dur <= 0.01:
            return
        v = max(1, min(127, int(vel)))
        p = max(12, min(115, int(pitch)))
        self.tracks[trk].append((self.sec_to_tick(t0), bytes([0x90 | (ch & 0xF), p, v])))
        self.tracks[trk].append((self.sec_to_tick(t0 + dur), bytes([0x80 | (ch & 0xF), p, 0])))

    @staticmethod
    def _vlq(n: int) -> bytes:
        out = [n & 0x7F]
        n >>= 7
        while n:
            out.append((n & 0x7F) | 0x80)
            n >>= 7
        return bytes(reversed(out))

    def save(self, path: str):
        header = b"MThd" + struct.pack(">IHHH", 6, 1, len(self.tracks), self.TPQ)
        chunks = [header]
        for idx, evs in enumerate(self.tracks):
            body = bytearray()
            if idx == 0:
                body += b"\x00\xFF\x51\x03" + (500000).to_bytes(3, "big")
            evs_sorted = sorted(evs, key=lambda x: x[0])
            last = 0
            for tick, msg in evs_sorted:
                delta = max(0, tick - last)
                last = tick
                body += self._vlq(delta) + msg
            body += b"\x00\xFF\x2F\x00"
            chunks.append(b"MTrk" + struct.pack(">I", len(body)) + bytes(body))
        with open(path, "wb") as f:
            f.write(b"".join(chunks))


def get_anchors(cues_data: dict) -> dict:
    sec = {int(s["berkas"]): (float(s["start"]), float(s["end"])) for s in cues_data["sections"]}
    phrases = {p["id"]: p for p in cues_data["phrases"]}
    return {"total": float(cues_data["total_duration"]), "sec": sec, "p": phrases}


def build_heritage_midi(a: dict, midi_path: str):
    """19th-Century Chamber-to-Sovereign Score (G Minor intrigue -> G Major Sumpah Pemuda 1928)."""
    m = MiniMidi()
    total = a["total"]
    sec = a["sec"]
    p = a["p"]

    tr_str = m.new_track()   # ch 0: String Ensemble (48)
    tr_cel = m.new_track()   # ch 1: Solo Cello (42)
    tr_vln = m.new_track()   # ch 2: Solo Violin (40)
    tr_bas = m.new_track()   # ch 3: Contrabass (43)
    tr_key = m.new_track()   # ch 4: Acoustic Grand Piano (0) — crisp baroque/scholarly pulse
    tr_hrp = m.new_track()   # ch 5: Orchestral Harp (46)
    tr_hrn = m.new_track()   # ch 6: French Horn (60)
    tr_tim = m.new_track()   # ch 7: Timpani (47)

    progs = [(tr_str, 0, 48), (tr_cel, 1, 42), (tr_vln, 2, 40), (tr_bas, 3, 43),
             (tr_key, 4, 0), (tr_hrp, 5, 46), (tr_hrn, 6, 60), (tr_tim, 7, 47)]
    pans = [(tr_str, 0, 64), (tr_cel, 1, 44), (tr_vln, 2, 84), (tr_bas, 3, 64),
            (tr_key, 4, 52), (tr_hrp, 5, 88), (tr_hrn, 6, 74), (tr_tim, 7, 56)]
    for tr, ch, pg in progs:
        m.program(tr, ch, pg, 0.0)
        m.cc(tr, ch, 7, 108, 0.0)
        m.cc(tr, ch, 91, 50, 0.0)
    for tr, ch, pn in pans:
        m.cc(tr, ch, 10, pn, 0.0)

    t_p0b = float(p["p0_b"]["start"])
    t_p1b = float(p["p1_b"]["start"])
    t_p1d = float(p["p1_d"]["start"])
    t_p2c = float(p["p2_c"]["start"])
    t_p3c = float(p["p3_c"]["start"])
    t_p3d = float(p["p3_d"]["start"])
    t_p4b = float(p["p4_b"]["start"])
    t_p4d = float(p["p4_d"]["start"])

    # Harmonic Arc: G Minor (1850 mystery) -> Eb Major / F (Editorial twist) -> Triumphant G Major (1928!)
    blocks = [
        (0.0, t_p0b, 43, [55, 58, 62, 67], 64),           # Gm
        (t_p0b, sec[0][1], 41, [53, 57, 62, 65], 66),     # Dm/F
        (sec[1][0], t_p1b, 39, [51, 55, 58, 62], 66),     # EbMaj7
        (t_p1b, t_p1d, 36, [48, 55, 58, 62], 68),         # Cm9
        (t_p1d, sec[1][1], 38, [50, 54, 57, 62], 70),     # D7 (tension)
        (sec[2][0], t_p2c, 43, [55, 58, 62, 65], 70),     # Gm7 (irony)
        (t_p2c, sec[2][1], 39, [51, 55, 58, 63], 68),     # Eb
        (sec[3][0], t_p3c, 36, [48, 55, 60, 62], 70),     # Csus2
        (t_p3c, t_p3d, 38, [50, 54, 57, 62], 74),         # D (build to u->o!)
        (t_p3d, sec[3][1], 43, [55, 59, 62, 67], 78),     # G Major triumph ("lahirlah Indonesia"!)
        (sec[4][0], t_p4b, 40, [52, 55, 59, 64], 72),     # Em (Bastian 1884)
        (t_p4b, t_p4d, 36, [48, 55, 60, 64], 78),         # C Major (Suwardi & Perhimpunan)
        (t_p4d, total - 0.8, 43, [55, 59, 62, 67, 74], 84), # Grand G Major (Sumpah Pemuda 1928!)
    ]
    for t0, t1, bn, chd, vel in blocks:
        dur = max(0.3, t1 - t0)
        m.note(tr_bas, 3, bn, vel + 4, t0, dur - 0.08)
        for i, n_ in enumerate(chd):
            m.note(tr_str, 0, n_, vel - 4 + (i % 2) * 3, t0 + i * 0.04, dur - 0.08)

    # Scholarly 19th-Century Chamber Piano Arpeggios (light, rhythmic, never muddy)
    gm_pat = [67, 62, 58, 62, 67, 65, 62, 58]
    gmaj_pat = [67, 62, 59, 62, 71, 67, 62, 59]
    t = 0.6
    step = 0
    while t < total - 2.6:
        pat = gmaj_pat if (t >= t_p3d and t < sec[3][1]) or (t >= t_p4b) else gm_pat
        m.note(tr_key, 4, pat[step % 8], 46 if step % 4 == 0 else 36, t, 0.45)
        if step % 8 == 0:
            m.note(tr_hrp, 5, pat[step % 8] - 12, 48, t, 1.3)
        t += 0.42
        step += 1

    # Expressive Solo Cello & Solo Violin dialogue
    cello_mel = [
        (0.5, 55, 2.2, 66), (3.0, 58, 2.0, 68), (6.5, 62, 2.8, 70),
        (14.2, 55, 2.6, 66), (17.2, 58, 2.4, 68), (20.9, 60, 2.8, 70),
        (31.6, 58, 2.2, 72), (35.8, 55, 2.4, 70),
        (40.6, 60, 2.6, 72), (48.5, 62, 2.2, 74), (50.8, 66, 2.8, 76), (56.4, 67, 3.0, 80),
        (60.2, 64, 2.8, 72), (68.0, 67, 2.6, 76), (73.1, 71, 5.2, 82),
    ]
    for t0, pit, d, v in cello_mel:
        if t0 < total - 1.2:
            m.note(tr_cel, 1, pit, v, t0, min(d, total - t0 - 0.5))

    # Noble Violin + French Horn + Timpani swelling at "lahirlah kata Indonesia" & "Sumpah Pemuda 1928"!
    for t0, pit, d, v in [(t_p3d, 74, 2.8, 72), (t_p4b, 72, 2.6, 72), (t_p4d, 79, 5.5, 80)]:
        m.note(tr_vln, 2, pit, v, t0, min(d, total - t0 - 0.6))
    for t0, pit, d, v in [(t_p0b, 55, 3.0, 64), (t_p3d, 55, 3.0, 74), (t_p4b, 60, 3.5, 74), (t_p4d, 62, 5.8, 80)]:
        m.note(tr_hrn, 6, pit, v, t0, min(d, total - t0 - 0.6))
    for t0, pit, v in [(0.35, 43, 68), (t_p0b, 43, 66), (sec[2][0], 43, 72), (t_p3c, 50, 72), (t_p3d, 43, 82), (t_p4d, 43, 86), (t_p4d + 1.6, 50, 76), (t_p4d + 3.2, 43, 82)]:
        if t0 < total - 1.0:
            m.note(tr_tim, 7, pit, v, t0, 0.9)

    m.save(midi_path)


def render_fluidsynth_score(a: dict, tmp_dir: str, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    total = a["total"]
    sf2 = next((c for c in SF2_CANDIDATES if os.path.exists(c)), None)
    if not sf2:
        raise FileNotFoundError(f"SoundFont not found in {SF2_CANDIDATES}")
    midi_path = os.path.join(tmp_dir, "indonesia_heritage.mid")
    wav_path = os.path.join(tmp_dir, "indonesia_heritage_raw.wav")
    build_heritage_midi(a, midi_path)
    subprocess.run(
        ["fluidsynth", "-ni", "-F", wav_path, "-r", str(SR), "-g", "0.72", "-R", "1", "-C", "1", sf2, midi_path],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    with wave.open(wav_path, "rb") as wf:
        raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
    L, R = raw[0::2], raw[1::2]
    n = int(math.ceil(total * SR))
    if len(L) < n:
        L = np.pad(L, (0, n - len(L)))
        R = np.pad(R, (0, n - len(R)))
    else:
        L, R = L[:n], R[:n]
    L, R = convolution_hall_reverb(L, R, rng, rt60=2.3, wet=0.27)
    t = np.arange(n, dtype=np.float64) / SR
    fade_io = smoothstep(0.0, 1.0, t) * (1.0 - smoothstep(total - 2.0, total - 0.1, t))
    return norm_peak(L, 0.85) * fade_io, norm_peak(R, 0.85) * fade_io


def decode_audio_to_f32(path: str) -> np.ndarray:
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "pipe:1"]
    return np.frombuffer(subprocess.check_output(cmd), dtype=np.float32).astype(np.float64)


def load_vo_cues(base_dir: str, cues_data: dict) -> np.ndarray:
    total = float(cues_data["total_duration"])
    n_total = int(math.ceil(total * SR))
    vo = np.zeros(n_total, dtype=np.float64)
    for cue in cues_data["cues"]:
        clip_path = os.path.join(base_dir, cue["file"])
        if not (os.path.exists(clip_path) and os.path.getsize(clip_path) > 4000):
            raise FileNotFoundError(f"Missing Charon VO clip: {clip_path}")
        clip = decode_audio_to_f32(clip_path)
        fade = min(int(0.014 * SR), len(clip) // 4)
        if fade > 0:
            clip[:fade] *= np.linspace(0.0, 1.0, fade)
            clip[-fade:] *= np.linspace(1.0, 0.0, fade)
        i0 = int(round(float(cue["start"]) * SR))
        end_idx = min(n_total, i0 + len(clip))
        if i0 < n_total:
            vo[i0:end_idx] += clip[: end_idx - i0]
    vo = highpass(vo, 65.0, order=2)
    warmth = bandpass(vo, 140.0, 320.0, order=2) * 0.10
    presence = bandpass(vo, 2600.0, 5000.0, order=2) * 0.08
    return norm_peak(vo + warmth + presence, 0.90)


def generate_archival_ambience(a: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Warm archival library air + subtle 1850 Singapore harbor hush."""
    total = a["total"]
    n = int(math.ceil(total * SR))
    t = np.arange(n, dtype=np.float64) / SR
    n1, n2 = rng.standard_normal(n), rng.standard_normal(n)
    roomL = norm_peak(lowpass(n1, 180.0, order=2)) * 0.020
    roomR = norm_peak(lowpass(n2, 185.0, order=2)) * 0.020
    harbor_env = 1.0 - smoothstep(14.0, 18.0, t)
    harbL = norm_peak(bandpass(n1, 160.0, 780.0, order=2)) * (0.55 + 0.45 * np.sin(2.0 * np.pi * 0.16 * t)) * 0.024 * harbor_env
    harbR = norm_peak(bandpass(n2, 170.0, 820.0, order=2)) * (0.55 + 0.45 * np.sin(2.0 * np.pi * 0.15 * t + 1.2)) * 0.024 * harbor_env
    fade_io = smoothstep(0.0, 0.8, t) * (1.0 - smoothstep(total - 1.6, total, t))
    return (roomL + harbL) * fade_io, (roomR + harbR) * fade_io


def generate_archival_sfx(a: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Tactile 1850 letterpress clacks, parchment page turns, fountain pen ink scratches & Sumpah Pemuda chimes."""
    total = a["total"]
    sec = a["sec"]
    p = a["p"]
    n = int(math.ceil(total * SR))
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)

    def add_page_turn(t0: float, gain: float = 0.28, pan_dir: float = 1.0):
        dur = 0.46
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = np.sin(math.pi * np.clip(tt / dur, 0.0, 1.0)) ** 1.3
        rustle = norm_peak(bandpass(rng.standard_normal(nt), 1400.0, 5800.0, order=2)) * 0.72
        body = norm_peak(bandpass(rng.standard_normal(nt), 280.0, 900.0, order=2)) * 0.28
        sig = (rustle + body) * env
        pan_c = np.linspace(-0.4 * pan_dir, 0.4 * pan_dir, nt)
        ang = (pan_c + 1.0) * (math.pi * 0.25)
        i0 = int(round(t0 * SR))
        s0, d0 = max(0, -i0), max(0, i0)
        length = min(nt - s0, len(L) - d0)
        if length > 0:
            L[d0 : d0 + length] += sig[s0 : s0 + length] * np.cos(ang[s0 : s0 + length]) * gain
            R[d0 : d0 + length] += sig[s0 : s0 + length] * np.sin(ang[s0 : s0 + length]) * gain

    def add_letterpress(t0: float, gain: float = 0.34, pan: float = 0.0):
        """Crisp cast-iron 1850 letterpress stamp clack."""
        nt = int(0.24 * SR)
        tt = np.arange(nt) / SR
        clack = norm_peak(bandpass(rng.standard_normal(nt), 900.0, 3800.0, order=2)) * np.exp(-tt * 65.0)
        thump = np.sin(2.0 * np.pi * 96.0 * tt * np.exp(-tt * 6.0)) * np.exp(-tt * 15.0)
        add_stereo(L, R, norm_peak(thump * 0.78 + clack * 0.55), t0, gain=gain, pan=pan)

    def add_pen_stroke(t0: float, dur: float = 0.52, gain: float = 0.24, pan: float = 0.0):
        """Authentic fountain pen nib scratching ink across cotton parchment."""
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.06, tt) * (1.0 - smoothstep(dur - 0.08, dur, tt))
        nib = norm_peak(bandpass(rng.standard_normal(nt), 2400.0, 7200.0, order=3)) * (0.65 + 0.35 * np.sin(2.0 * np.pi * 18.0 * tt))
        add_stereo(L, R, nib * env, t0, gain=gain, pan=pan)

    def add_bell_accent(t0: float, f0: float = 783.99, gain: float = 0.22):
        dur = 2.6
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.010, tt) * np.exp(-tt * 1.4)
        sig = (0.58 * np.sin(2.0 * np.pi * f0 * tt)
               + 0.26 * np.sin(2.0 * np.pi * (f0 * 2.0) * tt) * np.exp(-tt * 1.2)
               + 0.14 * np.sin(2.0 * np.pi * (f0 * 3.0) * tt) * np.exp(-tt * 2.1)) * env
        add_stereo(L, R, norm_peak(sig), t0, gain=gain, pan=0.0)

    # Parchment page turns between acts
    for idx, b in enumerate([1, 2, 3, 4]):
        add_page_turn(sec[b][0] - 0.18, gain=0.28, pan_dir=1.0 if idx % 2 == 0 else -1.0)

    # 1850 Letterpress stamps on key dates & journal mastheads
    for ts, pn in [
        (float(p["p0_b"]["start"]) + 0.15, 0.0),
        (float(p["p1_b"]["start"]) + 0.10, -0.15),
        (float(p["p1_d"]["start"]) + 0.05, 0.15),
        (float(p["p4_a"]["start"]) + 0.20, -0.12),
        (float(p["p4_b"]["start"]) + 0.10, 0.12),
        (float(p["p4_d"]["start"]) + 0.20, 0.0),
    ]:
        add_letterpress(ts, gain=0.32, pan=pn)

    # Fountain pen ink scratches: Earl crosses out "Indunesia", Logan crosses out "u" and writes "o"!
    add_pen_stroke(float(p["p2_a"]["start"]) + 1.2, dur=0.55, gain=0.26, pan=-0.1)
    add_pen_stroke(float(p["p3_c"]["start"]) + 0.5, dur=0.50, gain=0.26, pan=-0.1)
    add_pen_stroke(float(p["p3_c"]["start"]) + 1.6, dur=0.55, gain=0.28, pan=0.1)

    # Noble historical resonance chimes on "lahirlah kata Indonesia" & "Sumpah Pemuda 1928"
    add_bell_accent(float(p["p3_d"]["start"]) + 0.1, f0=783.99, gain=0.22)
    add_bell_accent(float(p["p4_d"]["start"]) + 0.3, f0=987.77, gain=0.24)

    L, R = convolution_hall_reverb(L, R, rng, rt60=2.0, wet=0.24)
    return L, R


def write_wav_stereo(path: str, L: np.ndarray, R: np.ndarray):
    inter = np.empty(len(L) * 2, dtype=np.int16)
    inter[0::2] = np.clip(L, -1.0, 1.0) * 32767.0
    inter[1::2] = np.clip(R, -1.0, 1.0) * 32767.0
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(inter.tobytes())


async def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(base_dir, "cues.json"), "r", encoding="utf-8") as f:
        cues_data = json.load(f)

    anchors = get_anchors(cues_data)
    total = anchors["total"]
    print(f"Building Asal-Usul Indonesia Master Audio ({total:.2f}s @ {SR}Hz stereo, Voice={cues_data['voice']})...")

    tmp_dir = os.path.join(base_dir, ".tmp_vo_cloud")
    os.makedirs(tmp_dir, exist_ok=True)
    rng = np.random.default_rng(18501928)

    vo = load_vo_cues(base_dir, cues_data)
    n = len(vo)

    sq = vo * vo
    rms = np.sqrt(np.convolve(sq, np.ones(int(0.075 * SR)) / int(0.075 * SR), mode="same"))
    speech_env = np.convolve(np.clip(rms / 0.040, 0.0, 1.0), np.ones(int(0.42 * SR)) / int(0.42 * SR), mode="same")
    speech_env = np.clip(speech_env * 1.50, 0.0, 1.0)
    music_duck = 1.0 - 0.58 * speech_env

    musL, musR = render_fluidsynth_score(anchors, tmp_dir, rng)
    ambL, ambR = generate_archival_ambience(anchors, rng)
    sfxL, sfxR = generate_archival_sfx(anchors, rng)

    musL, musR = musL[:n], musR[:n]
    ambL, ambR = ambL[:n], ambR[:n]
    sfxL, sfxR = sfxL[:n], sfxR[:n]

    mixL = vo * 0.96 + musL * music_duck * 0.54 + ambL * (1.0 - 0.25 * speech_env) + sfxL * 0.78
    mixR = vo * 0.96 + musR * music_duck * 0.54 + ambR * (1.0 - 0.25 * speech_env) + sfxR * 0.78

    peak = max(float(np.max(np.abs(mixL))), float(np.max(np.abs(mixR))), 1e-9)
    if peak > 0.92:
        mixL *= 0.92 / peak
        mixR *= 0.92 / peak

    raw_wav = os.path.join(base_dir, ".master_raw.wav")
    final_wav = os.path.join(base_dir, "master_audio.wav")
    write_wav_stereo(raw_wav, mixL, mixR)

    cmd = [
        "ffmpeg", "-y", "-i", raw_wav,
        "-af", "loudnorm=I=-14:TP=-1.5:LRA=9:print_format=summary",
        "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le",
        final_wav,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    if os.path.exists(raw_wav):
        os.remove(raw_wav)

    report_path = os.path.join(base_dir, "audio_report.txt")
    with open(report_path, "w", encoding="utf-8") as rf:
        rf.write(f"Asal-Usul Nama Indonesia Master Audio: {total:.2f}s\n")
        rf.write(f"Voice: {cues_data.get('provider')} — {cues_data['voice']} ({cues_data.get('style_file')})\n")
        rf.write("Orchestral Score: FluidSynth (FluidR3_GM) — G Minor Chamber Intrigue -> G Major Sumpah Pemuda 1928 Finale: Strings, Solo Cello, Solo Violin, Contrabass, Classical Piano, Harp, French Horn & Timpani + 2.3s Hall Reverb\n")
        rf.write("Foley & Ambience: 1850 Iron Letterpress Clacks, Parchment Page Turns, Fountain Pen Ink Scratches (u -> o!), Archival Library & Singapore Harbor Hush\n\n")
        rf.write(res.stderr[-1500:])
    print(f"Master audio ready: {final_wav}")


if __name__ == "__main__":
    asyncio.run(main())
