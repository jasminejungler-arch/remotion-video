#!/usr/bin/env python3
"""Master Vox / Johnny Harris Archival Editorial Audio Engine
for 'Gajah Mada & Sumpah Palapa' (48kHz stereo, 1:1 synced to Gacrux Shorts VO).

Layers:
  1. Indonesian Documentary VO (Google AI Studio Gemini TTS — Gacrux, Crisp Shorts Storyteller, 62.65s).
  2. FluidSynth (FluidR3_GM) Inquisitive Vox / Johnny Harris Editorial Chamber Score
     (A Minor investigative pizzicato & marimba pulse -> warm editorial strings & noble 1945 resolution):
     Pizzicato Strings, Marimba, String Ensemble, Solo Cello, Contrabass, Acoustic Grand Piano,
     French Horn & Subtle Timpani + 1.9s Warm Studio-Chamber Reverb.
  3. Subtle Archival Study Room Tone.
  4. Tactile Editorial Journalism Foley locked 1:1 to cues.json:
     red proofreader pen slash, dictionary page turns, yellow highlighter swipe,
     10 map pin clicks across Nusantara, archival document stamps, and BPUPKI tally clicks.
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
                            rt60: float = 1.9, wet: float = 0.22) -> tuple[np.ndarray, np.ndarray]:
    ir_len = int(rt60 * SR)
    t_ir = np.arange(ir_len, dtype=np.float64) / SR
    decay = np.exp(-6.907755 * t_ir / rt60) * smoothstep(0.0, 0.018, t_ir)
    irL = lowpass(rng.standard_normal(ir_len) * decay, 4600.0, order=2)
    irR = lowpass(rng.standard_normal(ir_len) * decay, 4600.0, order=2)
    for ms, gL, gR in [(18, 0.36, 0.14), (40, 0.16, 0.34), (72, 0.22, 0.12), (108, 0.12, 0.20)]:
        idx = int(ms * SR / 1000)
        if idx < ir_len:
            irL[idx] += gL
            irR[idx] += gR
    e = math.sqrt(float(np.sum(irL * irL)) + 1e-9)
    irL /= e
    irR /= e
    wetL = fftconvolve(L, irL, mode="full")[: len(L)]
    wetR = fftconvolve(R, irR, mode="full")[: len(R)]
    return L * (1.0 - wet * 0.28) + wetL * wet, R * (1.0 - wet * 0.28) + wetR * wet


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


def build_vox_editorial_midi(a: dict, midi_path: str):
    """Inquisitive Vox / Johnny Harris Editorial Score (A Minor pizzicato/marimba -> Noble 1945 resolution)."""
    m = MiniMidi()
    total = a["total"]
    sec = a["sec"]
    p = a["p"]

    tr_piz = m.new_track()   # ch 0: Pizzicato Strings (45) — signature Vox/Johnny Harris editorial pluck!
    tr_mar = m.new_track()   # ch 1: Marimba (12) — warm wooden investigative pulse
    tr_str = m.new_track()   # ch 2: String Ensemble (48) — warm harmonic bed
    tr_cel = m.new_track()   # ch 3: Solo Cello (42) — thoughtful documentary voice
    tr_bas = m.new_track()   # ch 4: Contrabass (43)
    tr_pno = m.new_track()   # ch 5: Acoustic Grand Piano (0) — crisp modern chords
    tr_hrn = m.new_track()   # ch 6: French Horn (60) — warm historical authority
    tr_tim = m.new_track()   # ch 7: Timpani (47)

    progs = [
        (tr_piz, 0, 45), (tr_mar, 1, 12), (tr_str, 2, 48), (tr_cel, 3, 42),
        (tr_bas, 4, 43), (tr_pno, 5, 0), (tr_hrn, 6, 60), (tr_tim, 7, 47),
    ]
    pans = [
        (tr_piz, 0, 48), (tr_mar, 1, 80), (tr_str, 2, 64), (tr_cel, 3, 52),
        (tr_bas, 4, 64), (tr_pno, 5, 72), (tr_hrn, 6, 68), (tr_tim, 7, 58),
    ]
    for tr, ch, pg in progs:
        m.program(tr, ch, pg, 0.0)
        m.cc(tr, ch, 7, 108, 0.0)
        m.cc(tr, ch, 91, 44, 0.0)
    for tr, ch, pn in pans:
        m.cc(tr, ch, 10, pn, 0.0)

    t_p0b = float(p["p0_b"]["start"])
    t_p1b = float(p["p1_b"]["start"])
    t_p1c = float(p["p1_c"]["start"])
    t_p2b = float(p["p2_b"]["start"])
    t_p2c = float(p["p2_c"]["start"])
    t_p3b = float(p["p3_b"]["start"])
    t_p3c = float(p["p3_c"]["start"])

    # Harmonic progression: Am (myth hook) -> F/G (dictionary) -> Dm/Em (10 territories) -> Am/F/G (manuscripts) -> C/G/A Major (BPUPKI 1945)
    blocks = [
        (0.0, t_p0b, 45, [57, 60, 64, 69], 62),              # Am
        (t_p0b, sec[0][1], 41, [53, 57, 60, 64], 66),        # FMaj7 (myth debunk)
        (sec[1][0], t_p1b, 43, [55, 59, 62, 67], 64),        # G (Zoetmulder)
        (t_p1b, t_p1c, 45, [57, 60, 64, 67], 66),            # Am7 (amukti palapa)
        (t_p1c, sec[1][1], 41, [53, 57, 60, 65], 72),        # F (10 maritime territories!)
        (sec[2][0], t_p2b, 38, [50, 57, 60, 64], 66),        # Dm9 (Pararaton)
        (t_p2b, t_p2c, 40, [52, 55, 59, 64], 68),            # Em (Nagarakretagama 1365)
        (t_p2c, sec[2][1], 45, [57, 60, 64, 69], 70),        # Am (missing oath!)
        (sec[3][0], t_p3b, 41, [53, 57, 60, 64], 72),        # FMaj7 (6 centuries!)
        (t_p3b, t_p3c, 43, [55, 59, 62, 67], 78),            # G Major (39 suara BPUPKI!)
        (t_p3c, total - 0.6, 48, [60, 64, 67, 72], 80),      # Crisp C Major Resolution!
    ]
    for t0, t1, bn, chd, vel in blocks:
        dur = max(0.3, t1 - t0)
        m.note(tr_bas, 4, bn, vel + 2, t0, dur - 0.06)
        for i, n_ in enumerate(chd):
            m.note(tr_str, 2, n_, vel - 6 + (i % 2) * 3, t0 + i * 0.035, dur - 0.06)

    # Signature Vox / Johnny Harris Crisp Pizzicato + Marimba Pulse
    am_pulse = [57, 64, 60, 64, 57, 67, 64, 60]
    cmaj_pulse = [60, 67, 64, 67, 72, 67, 64, 60]
    t = 0.35
    step = 0
    while t < total - 1.8:
        pat = cmaj_pulse if t >= t_p3b else am_pulse
        vel_p = 66 if step % 4 == 0 else 50
        m.note(tr_piz, 0, pat[step % 8], vel_p, t, 0.24)
        if step % 2 == 0:
            m.note(tr_mar, 1, pat[(step + 2) % 8], 54 if step % 4 == 0 else 42, t, 0.26)
        if step % 8 == 0:
            m.note(tr_pno, 5, pat[step % 8] - 12, 48, t, 0.85)
        t += 0.28
        step += 1

    # Warm Solo Cello Investigative Line
    cello_mel = [
        (0.4, 57, 2.0, 66), (t_p0b, 60, 2.2, 70),
        (sec[1][0] + 0.2, 59, 2.4, 68), (t_p1b + 0.2, 64, 2.8, 70), (t_p1c + 0.2, 65, 3.2, 74),
        (sec[2][0] + 0.2, 62, 2.6, 70), (t_p2b + 0.2, 64, 2.8, 72), (t_p2c, 60, 2.2, 74),
        (sec[3][0] + 0.1, 64, 2.0, 74), (t_p3b + 0.2, 67, 3.6, 78), (t_p3c, 72, 3.2, 80),
    ]
    for t0, pit, d, v in cello_mel:
        if t0 < total - 0.8:
            m.note(tr_cel, 3, pit, v, t0, min(d, total - t0 - 0.4))

    # Subtle French Horn & Timpani editorial emphasis
    for t0, pit, d, v in [
        (t_p1c, 57, 3.0, 68),
        (sec[3][0], 60, 2.2, 70),
        (t_p3b + 4.5, 62, 3.2, 76),
        (t_p3c, 60, 3.4, 78),
    ]:
        m.note(tr_hrn, 6, pit, v, t0, min(d, total - t0 - 0.4))

    for t0, pit, v in [
        (t_p0b + 0.2, 45, 72), (t_p1c, 41, 74), (t_p2c, 45, 74),
        (t_p3b + 4.6, 43, 80), (t_p3c, 48, 82),
    ]:
        if t0 < total - 0.8:
            m.note(tr_tim, 7, pit, v, t0, 0.8)

    m.save(midi_path)


def render_fluidsynth_score(a: dict, tmp_dir: str, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    total = a["total"]
    sf2 = next((c for c in SF2_CANDIDATES if os.path.exists(c)), None)
    if not sf2:
        raise FileNotFoundError(f"SoundFont not found in {SF2_CANDIDATES}")
    midi_path = os.path.join(tmp_dir, "gajah_mada_vox.mid")
    wav_path = os.path.join(tmp_dir, "gajah_mada_vox_raw.wav")
    build_vox_editorial_midi(a, midi_path)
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
    L, R = convolution_hall_reverb(L, R, rng, rt60=1.9, wet=0.22)
    t = np.arange(n, dtype=np.float64) / SR
    fade_io = smoothstep(0.0, 0.6, t) * (1.0 - smoothstep(total - 1.4, total - 0.08, t))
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
            raise FileNotFoundError(f"Missing Gacrux VO clip: {clip_path}")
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
    warmth = bandpass(vo, 150.0, 320.0, order=2) * 0.10
    presence = bandpass(vo, 2700.0, 5200.0, order=2) * 0.09
    return norm_peak(vo + warmth + presence, 0.90)


def generate_editorial_ambience(a: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    total = a["total"]
    n = int(math.ceil(total * SR))
    t = np.arange(n, dtype=np.float64) / SR
    roomL = norm_peak(lowpass(rng.standard_normal(n), 170.0, order=2)) * 0.016
    roomR = norm_peak(lowpass(rng.standard_normal(n), 175.0, order=2)) * 0.016
    fade_io = smoothstep(0.0, 0.6, t) * (1.0 - smoothstep(total - 1.2, total, t))
    return roomL * fade_io, roomR * fade_io


def generate_vox_foley(a: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Tactile Vox / Johnny Harris paper flips, marker slashes, map pin clicks, stamps & tally ticks."""
    total = a["total"]
    sec = a["sec"]
    p = a["p"]
    n = int(math.ceil(total * SR))
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)

    def add_paper_flip(t0: float, gain: float = 0.28, pan_dir: float = 1.0):
        dur = 0.42
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = np.sin(math.pi * np.clip(tt / dur, 0.0, 1.0)) ** 1.3
        rustle = norm_peak(bandpass(rng.standard_normal(nt), 1500.0, 6200.0, order=2)) * 0.72
        body = norm_peak(bandpass(rng.standard_normal(nt), 280.0, 920.0, order=2)) * 0.28
        sig = (rustle + body) * env
        pan_c = np.linspace(-0.4 * pan_dir, 0.4 * pan_dir, nt)
        ang = (pan_c + 1.0) * (math.pi * 0.25)
        i0 = int(round(t0 * SR))
        s0, d0 = max(0, -i0), max(0, i0)
        length = min(nt - s0, len(L) - d0)
        if length > 0:
            L[d0 : d0 + length] += sig[s0 : s0 + length] * np.cos(ang[s0 : s0 + length]) * gain
            R[d0 : d0 + length] += sig[s0 : s0 + length] * np.sin(ang[s0 : s0 + length]) * gain

    def add_marker_swipe(t0: float, dur: float = 0.42, gain: float = 0.26, pan: float = 0.0):
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.04, tt) * (1.0 - smoothstep(dur - 0.08, dur, tt))
        sig = norm_peak(bandpass(rng.standard_normal(nt), 1900.0, 6400.0, order=3)) * env
        add_stereo(L, R, sig, t0, gain=gain, pan=pan)

    def add_stamp(t0: float, gain: float = 0.32, pan: float = 0.0):
        nt = int(0.22 * SR)
        tt = np.arange(nt) / SR
        clack = norm_peak(bandpass(rng.standard_normal(nt), 700.0, 3200.0, order=2)) * np.exp(-tt * 60.0)
        thud = np.sin(2.0 * np.pi * 105.0 * tt * np.exp(-tt * 6.0)) * np.exp(-tt * 16.0)
        add_stereo(L, R, norm_peak(thud * 0.78 + clack * 0.52), t0, gain=gain, pan=pan)

    def add_pin_click(t0: float, f0: float = 1150.0, gain: float = 0.16, pan: float = 0.0):
        nt = int(0.09 * SR)
        tt = np.arange(nt) / SR
        sig = np.sin(2.0 * np.pi * f0 * tt) * np.exp(-tt * 48.0)
        add_stereo(L, R, norm_peak(sig), t0, gain=gain, pan=pan)

    # Paper flips on act transitions
    for idx, b in enumerate([1, 2, 3]):
        add_paper_flip(sec[b][0] - 0.16, gain=0.28, pan_dir=1.0 if idx % 2 == 0 else -1.0)

    # Red marker slash + "BUKAN MAKANAN" stamp
    add_marker_swipe(float(p["p0_b"]["start"]) + 1.80, dur=0.40, gain=0.28, pan=0.0)
    add_stamp(float(p["p0_b"]["start"]) + 2.35, gain=0.34, pan=0.0)

    # Yellow highlighter swipes on dictionary definitions
    add_marker_swipe(float(p["p1_b"]["start"]) + 0.55, dur=0.48, gain=0.22, pan=-0.12)
    add_marker_swipe(float(p["p1_b"]["start"]) + 2.85, dur=0.48, gain=0.22, pan=0.12)

    # 10 Nusantara maritime pin clicks (spread across p1_c!)
    t_map = float(p["p1_c"]["start"]) + 2.40
    for k in range(10):
        add_pin_click(t_map + k * 0.24, f0=980.0 + k * 55.0, gain=0.15, pan=-0.35 + 0.078 * k)

    # Pararaton ✓ & Nagarakretagama 1365 ✕ archival stamps
    add_stamp(float(p["p2_a"]["start"]) + 2.20, gain=0.30, pan=-0.12)
    add_paper_flip(float(p["p2_b"]["start"]) - 0.10, gain=0.24, pan_dir=-1.0)
    add_stamp(float(p["p2_c"]["start"]) + 0.45, gain=0.34, pan=0.12)

    # BPUPKI 11 Juli 1945 tally clicks & final verdict stamp
    t_vote = float(p["p3_b"]["start"]) + 4.40
    for k in range(6):
        add_pin_click(t_vote + k * 0.16, f0=1120.0 + k * 85.0, gain=0.16, pan=-0.15 + 0.06 * k)
    add_stamp(float(p["p3_b"]["start"]) + 5.60, gain=0.32, pan=0.0)
    add_marker_swipe(float(p["p3_c"]["start"]) + 0.50, dur=0.45, gain=0.24, pan=0.0)

    L, R = convolution_hall_reverb(L, R, rng, rt60=1.7, wet=0.20)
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
    print(f"Building Gajah Mada (Vox/Johnny Harris) Audio ({total:.2f}s @ {SR}Hz stereo, Voice={cues_data['voice']})...")

    tmp_dir = os.path.join(base_dir, ".tmp_vo_cloud")
    os.makedirs(tmp_dir, exist_ok=True)
    rng = np.random.default_rng(13651945)

    vo = load_vo_cues(base_dir, cues_data)
    n = len(vo)

    sq = vo * vo
    rms = np.sqrt(np.convolve(sq, np.ones(int(0.075 * SR)) / int(0.075 * SR), mode="same"))
    speech_env = np.convolve(np.clip(rms / 0.040, 0.0, 1.0), np.ones(int(0.42 * SR)) / int(0.42 * SR), mode="same")
    speech_env = np.clip(speech_env * 1.50, 0.0, 1.0)
    music_duck = 1.0 - 0.58 * speech_env

    musL, musR = render_fluidsynth_score(anchors, tmp_dir, rng)
    ambL, ambR = generate_editorial_ambience(anchors, rng)
    sfxL, sfxR = generate_vox_foley(anchors, rng)

    musL, musR = musL[:n], musR[:n]
    ambL, ambR = ambL[:n], ambR[:n]
    sfxL, sfxR = sfxL[:n], sfxR[:n]

    mixL = vo * 0.96 + musL * music_duck * 0.52 + ambL * (1.0 - 0.25 * speech_env) + sfxL * 0.78
    mixR = vo * 0.96 + musR * music_duck * 0.52 + ambR * (1.0 - 0.25 * speech_env) + sfxR * 0.78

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
        rf.write(f"Gajah Mada & Sumpah Palapa (Vox / Johnny Harris Editorial) Master Audio: {total:.2f}s\n")
        rf.write(f"Voice: {cues_data.get('provider')} — {cues_data['voice']} ({cues_data.get('style_name')})\n")
        rf.write("Score: FluidSynth (FluidR3_GM) — Inquisitive A Minor Pizzicato & Marimba Editorial Pulse + Chamber Strings, Cello & Piano -> Noble C Major 1945 Resolution\n")
        rf.write("Foley: Paper Flips, Red Proofreader Marker Slash, Yellow Highlighter Swipes, 10 Map Pin Clicks, Archival Stamps & BPUPKI Tally Clicks\n\n")
        rf.write(res.stderr[-1500:])
    print(f"Master audio ready: {final_wav}")


if __name__ == "__main__":
    asyncio.run(main())
