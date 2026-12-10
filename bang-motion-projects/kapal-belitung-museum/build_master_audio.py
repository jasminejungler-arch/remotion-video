#!/usr/bin/env python3
"""Master Deep-Sea Museum & Netflix Chiaroscuro Audio Engine
for 'Kapal Karam Belitung 826 M' (48kHz stereo, 1:1 synced to Opsi B Crisp Shorts Storyteller Charon VO).

Layers:
  1. Indonesian Documentary VO (Google AI Studio Gemini TTS — Charon, Opsi B Crisp Shorts Storyteller, 49.22s).
  2. FluidSynth (FluidR3_GM) Netflix Prestige Deep-Sea & Silk Road Score
     (C Minor brooding abyssal strings + Tang Koto + Persian Nylon-Oud + Choir Aahs -> Radiant C Major 826 M):
     String Ensemble, Solo Cello, Contrabass, Orchestral Harp, Koto, Nylon Guitar,
     French Horn, Choir Aahs & Deep Timpani + 2.7s Velvet Concert Hall Reverb.
  3. Subtle Deep-Sea Velvet Ambience (warm low underwater swell, ZERO clinical radar beeps).
  4. Prestige Cinema Sound Design locked 1:1 to cues.json:
     deep sub-cinema swells, velvet spotlight whooshes, delicate porcelain stoneware resonance,
     molten gold shimmer on the Octagonal Gold Cup, and warm golden chime on 826 Masehi.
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
                            rt60: float = 2.7, wet: float = 0.30) -> tuple[np.ndarray, np.ndarray]:
    ir_len = int(rt60 * SR)
    t_ir = np.arange(ir_len, dtype=np.float64) / SR
    decay = np.exp(-6.907755 * t_ir / rt60) * smoothstep(0.0, 0.026, t_ir)
    irL = lowpass(rng.standard_normal(ir_len) * decay, 3900.0, order=2)
    irR = lowpass(rng.standard_normal(ir_len) * decay, 3900.0, order=2)
    for ms, gL, gR in [(24, 0.34, 0.14), (52, 0.16, 0.32), (88, 0.22, 0.12), (134, 0.12, 0.20)]:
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


def build_museum_chiaroscuro_midi(a: dict, midi_path: str):
    """Netflix Deep-Sea Museum & Silk Road Score (C Minor mystery -> Radiant C Major 826 CE)."""
    m = MiniMidi()
    total = a["total"]
    sec = a["sec"]
    p = a["p"]

    tr_str = m.new_track()   # ch 0: String Ensemble (48)
    tr_cel = m.new_track()   # ch 1: Solo Cello (42)
    tr_bas = m.new_track()   # ch 2: Contrabass (43)
    tr_hrp = m.new_track()   # ch 3: Orchestral Harp (46)
    tr_kto = m.new_track()   # ch 4: Koto (107) — Tang China porcelain sparkle
    tr_oud = m.new_track()   # ch 5: Nylon Acoustic Guitar (24) — Arabian/Persian Silk Road color
    tr_hrn = m.new_track()   # ch 6: French Horn (60)
    tr_chr = m.new_track()   # ch 7: Choir Aahs (52) — museum wonder lift
    tr_tim = m.new_track()   # ch 8: Timpani (47)

    progs = [
        (tr_str, 0, 48), (tr_cel, 1, 42), (tr_bas, 2, 43), (tr_hrp, 3, 46),
        (tr_kto, 4, 107), (tr_oud, 5, 24), (tr_hrn, 6, 60), (tr_chr, 7, 52), (tr_tim, 8, 47),
    ]
    pans = [
        (tr_str, 0, 64), (tr_cel, 1, 48), (tr_bas, 2, 64), (tr_hrp, 3, 84),
        (tr_kto, 4, 38), (tr_oud, 5, 90), (tr_hrn, 6, 72), (tr_chr, 7, 64), (tr_tim, 8, 56),
    ]
    for tr, ch, pg in progs:
        m.program(tr, ch, pg, 0.0)
        m.cc(tr, ch, 7, 108, 0.0)
        m.cc(tr, ch, 91, 64, 0.0)
    for tr, ch, pn in pans:
        m.cc(tr, ch, 10, pn, 0.0)

    t_p0c = float(p["p0_c"]["start"])
    t_p1b = float(p["p1_b"]["start"])
    t_p2b = float(p["p2_b"]["start"])
    t_p2c = float(p["p2_c"]["start"])
    t_p2d = float(p["p2_d"]["start"])
    t_p3b = float(p["p3_b"]["start"])
    t_p3c = float(p["p3_c"]["start"])

    blocks = [
        (0.0, t_p0c, 36, [48, 55, 60, 63], 66),               # Cm (deep ocean hook)
        (t_p0c, sec[0][1], 32, [44, 51, 55, 60], 70),         # AbMaj7 (Arabic twist!)
        (sec[1][0], t_p1b, 34, [46, 53, 58, 62], 72),         # BbMaj (60,000 artifacts)
        (t_p1b, sec[1][1], 29, [41, 48, 53, 56, 60], 72),     # Fm9 (storage jars sanctuary)
        (sec[2][0], t_p2b, 36, [48, 55, 60, 63], 72),         # Cm (global trade)
        (t_p2b, t_p2c, 32, [44, 51, 56, 60], 74),             # Ab (Middle East)
        (t_p2c, t_p2d, 34, [46, 53, 58, 62], 76),             # Bb (Iran Cobalt)
        (t_p2d, sec[2][1], 31, [43, 50, 55, 59], 80),         # G Major (Octagonal Gold Cup!)
        (sec[3][0], t_p3b, 33, [45, 52, 57, 60], 74),         # Am (Star Anise)
        (t_p3b, t_p3c, 31, [43, 50, 55, 60], 78),             # Gsus4 (826 Masehi match!)
        (t_p3c, total - 0.5, 36, [48, 52, 55, 60, 67], 86),   # Sovereign C Major Finale!
    ]
    for t0, t1, bn, chd, vel in blocks:
        dur = max(0.3, t1 - t0)
        m.note(tr_bas, 2, bn, vel + 5, t0, dur - 0.06)
        for i, n_ in enumerate(chd):
            m.note(tr_str, 0, n_, vel - 4 + (i % 2) * 3, t0 + i * 0.04, dur - 0.06)

    # Shimmering underwater-to-museum harp ostinato
    cm_arp = [60, 63, 67, 72, 67, 63, 62, 55]
    cmaj_arp = [60, 64, 67, 72, 74, 72, 67, 64]
    t = 0.40
    step = 0
    while t < total - 1.8:
        pat = cmaj_arp if t >= t_p3c else cm_arp
        m.note(tr_hrp, 3, pat[step % 8], 52 if step % 4 == 0 else 40, t, 0.90)
        t += 0.38
        step += 1

    # Subtle Tang Koto & Arabian/Persian Oud melodic accents
    for t0, seq in [
        (float(p["p0_b"]["start"]), [(60, 0.28), (62, 0.28), (67, 0.40), (72, 0.75)]),
        (t_p1b + 0.2, [(67, 0.28), (72, 0.28), (74, 0.42), (79, 0.80)]),
        (t_p2b + 0.1, [(60, 0.26), (65, 0.26), (67, 0.38), (72, 0.72)]),
    ]:
        ct = t0
        for pit, dt in seq:
            m.note(tr_kto, 4, pit, 58, ct, dt + 0.35)
            ct += dt

    for t0, seq in [
        (t_p0c + 0.15, [(67, 0.26), (68, 0.26), (63, 0.34), (62, 0.30), (60, 0.75)]),
        (t_p2c + 0.15, [(67, 0.25), (68, 0.25), (71, 0.34), (72, 0.75)]),
    ]:
        ct = t0
        for pit, dt in seq:
            m.note(tr_oud, 5, pit, 60, ct, dt + 0.30)
            ct += dt

    # Rich Solo Cello melody
    cello_mel = [
        (0.4, 48, 2.0, 70), (3.0, 51, 2.2, 72), (6.6, 55, 2.8, 74),
        (10.5, 53, 2.4, 72), (13.6, 58, 2.6, 76), (17.2, 56, 2.8, 74),
        (24.6, 55, 2.0, 74), (27.1, 56, 2.2, 76), (30.0, 58, 2.1, 78), (32.7, 59, 2.4, 80),
        (35.7, 57, 2.0, 74), (38.5, 60, 3.6, 78), (43.7, 64, 4.6, 84),
    ]
    for t0, pit, d, v in cello_mel:
        if t0 < total - 0.8:
            m.note(tr_cel, 1, pit, v, t0, min(d, total - t0 - 0.4))

    # Ethereal Choir Aahs + French Horn + Timpani on Gold Cup & 826 CE Finale
    for t0, d, chd, v in [
        (t_p2d, 2.6, [59, 62, 67], 60),
        (t_p3c, 5.2, [60, 64, 67, 72], 70),
    ]:
        for pit in chd:
            m.note(tr_chr, 7, pit, v, t0, min(d, total - t0 - 0.4))

    for t0, pit, d, v in [
        (sec[1][0] + 0.2, 58, 2.8, 70),
        (t_p2d, 55, 2.5, 78),
        (t_p3b + 0.4, 55, 3.0, 76),
        (t_p3c, 60, 5.0, 86),
    ]:
        m.note(tr_hrn, 6, pit, v, t0, min(d, total - t0 - 0.4))

    for t0, pit, v in [
        (0.30, 36, 74), (t_p0c, 32, 76), (sec[1][0], 34, 76),
        (sec[2][0], 36, 74), (t_p2d, 43, 82), (t_p3b, 43, 78),
        (t_p3c, 36, 88), (t_p3c + 1.8, 43, 80), (t_p3c + 3.4, 36, 86),
    ]:
        if t0 < total - 0.8:
            m.note(tr_tim, 8, pit, v, t0, 0.90)

    m.save(midi_path)


def render_fluidsynth_score(a: dict, tmp_dir: str, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    total = a["total"]
    sf2 = next((c for c in SF2_CANDIDATES if os.path.exists(c)), None)
    if not sf2:
        raise FileNotFoundError(f"SoundFont not found in {SF2_CANDIDATES}")
    midi_path = os.path.join(tmp_dir, "belitung_museum.mid")
    wav_path = os.path.join(tmp_dir, "belitung_museum_raw.wav")
    build_museum_chiaroscuro_midi(a, midi_path)
    subprocess.run(
        ["fluidsynth", "-ni", "-F", wav_path, "-r", str(SR), "-g", "0.74", "-R", "1", "-C", "1", sf2, midi_path],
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
    L, R = convolution_hall_reverb(L, R, rng, rt60=2.7, wet=0.30)
    t = np.arange(n, dtype=np.float64) / SR
    fade_io = smoothstep(0.0, 0.7, t) * (1.0 - smoothstep(total - 1.6, total - 0.08, t))
    return norm_peak(L, 0.86) * fade_io, norm_peak(R, 0.86) * fade_io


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
    warmth = bandpass(vo, 130.0, 310.0, order=2) * 0.11
    presence = bandpass(vo, 2700.0, 5200.0, order=2) * 0.09
    return norm_peak(vo + warmth + presence, 0.90)


def generate_museum_ocean_ambience(a: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Subtle velvety deep-sea pressure air transitioning into quiet dark museum gallery space."""
    total = a["total"]
    n = int(math.ceil(total * SR))
    t = np.arange(n, dtype=np.float64) / SR
    n1, n2 = rng.standard_normal(n), rng.standard_normal(n)
    ocean_env = 0.50 + 0.50 * (1.0 - smoothstep(23.5, 26.0, t) + smoothstep(43.0, 45.0, t))
    deepL = norm_peak(lowpass(n1, 130.0, order=2)) * (0.65 + 0.35 * np.sin(2.0 * np.pi * 0.12 * t)) * 0.026
    deepR = norm_peak(lowpass(n2, 135.0, order=2)) * (0.65 + 0.35 * np.sin(2.0 * np.pi * 0.11 * t + 1.3)) * 0.026
    fade_io = smoothstep(0.0, 0.7, t) * (1.0 - smoothstep(total - 1.4, total, t))
    return deepL * ocean_env * fade_io, deepR * ocean_env * fade_io


def generate_museum_sfx(a: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Velvet prestige cinema booms, spotlight sweeps, porcelain stoneware chimes & golden shimmer."""
    total = a["total"]
    sec = a["sec"]
    p = a["p"]
    n = int(math.ceil(total * SR))
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)

    def add_sub_boom(t0: float, f0: float = 56.0, gain: float = 0.34):
        dur = 1.45
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        freq = f0 * (0.65 + 0.35 * np.exp(-tt * 3.9))
        phase = 2.0 * np.pi * np.cumsum(freq) / SR
        body = np.sin(phase) * smoothstep(0.0, 0.016, tt) * np.exp(-tt * 2.5)
        add_stereo(L, R, norm_peak(body), t0, gain=gain, pan=0.0)

    def add_velvet_whoosh(t0: float, dur: float = 0.62, gain: float = 0.24, pan_dir: float = 1.0):
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = np.sin(math.pi * np.clip(tt / dur, 0.0, 1.0)) ** 1.45
        sig = norm_peak(bandpass(rng.standard_normal(nt), 120.0, 950.0, order=2)) * env
        pan_c = np.linspace(-0.42 * pan_dir, 0.42 * pan_dir, nt)
        ang = (pan_c + 1.0) * (math.pi * 0.25)
        i0 = int(round(t0 * SR))
        s0, d0 = max(0, -i0), max(0, i0)
        length = min(nt - s0, len(L) - d0)
        if length > 0:
            L[d0 : d0 + length] += sig[s0 : s0 + length] * np.cos(ang[s0 : s0 + length]) * gain
            R[d0 : d0 + length] += sig[s0 : s0 + length] * np.sin(ang[s0 : s0 + length]) * gain

    def add_porcelain_chime(t0: float, f0: float = 2160.0, gain: float = 0.20, pan: float = 0.0):
        dur = 0.95
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.003, tt) * np.exp(-tt * 5.0)
        sig = (
            0.56 * np.sin(2.0 * np.pi * f0 * tt)
            + 0.29 * np.sin(2.0 * np.pi * (f0 * 1.41) * tt) * np.exp(-tt * 6.5)
            + 0.15 * np.sin(2.0 * np.pi * (f0 * 2.13) * tt) * np.exp(-tt * 9.0)
        ) * env
        add_stereo(L, R, norm_peak(sig), t0, gain=gain, pan=pan)

    def add_gold_shimmer(t0: float, f0: float = 1046.5, gain: float = 0.28):
        dur = 2.5
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.014, tt) * np.exp(-tt * 1.35)
        sig = (
            0.50 * np.sin(2.0 * np.pi * f0 * tt)
            + 0.30 * np.sin(2.0 * np.pi * (f0 * 1.5) * tt) * np.exp(-tt * 1.1)
            + 0.18 * np.sin(2.0 * np.pi * (f0 * 2.0) * tt) * np.exp(-tt * 1.7)
        ) * env
        sparkle = norm_peak(bandpass(rng.standard_normal(nt), 3000.0, 7600.0, order=2)) * smoothstep(0.0, 0.10, tt) * np.exp(-tt * 2.6) * 0.22
        add_stereo(L, R, norm_peak(sig + sparkle), t0, gain=gain, pan=0.0)

    add_sub_boom(0.28, f0=56.0, gain=0.32)
    add_sub_boom(float(p["p0_c"]["start"]), f0=52.0, gain=0.34)
    for idx, b in enumerate([1, 2, 3]):
        add_velvet_whoosh(sec[b][0] - 0.28, dur=0.62, gain=0.22, pan_dir=1.0 if idx % 2 == 0 else -1.0)
        add_sub_boom(sec[b][0], f0=56.0, gain=0.30)

    add_porcelain_chime(float(p["p0_b"]["start"]) + 0.15, f0=2140.0, gain=0.20, pan=-0.12)
    add_porcelain_chime(float(p["p0_c"]["start"]) + 0.12, f0=2400.0, gain=0.22, pan=0.12)
    add_porcelain_chime(float(p["p1_b"]["start"]) + 0.15, f0=1980.0, gain=0.20, pan=0.0)
    add_porcelain_chime(float(p["p2_b"]["start"]) + 0.10, f0=2280.0, gain=0.20, pan=-0.10)
    add_porcelain_chime(float(p["p2_c"]["start"]) + 0.10, f0=2560.0, gain=0.22, pan=0.10)

    add_gold_shimmer(float(p["p2_d"]["start"]) + 0.12, f0=1046.5, gain=0.28)
    add_gold_shimmer(float(p["p3_b"]["start"]) + 1.75, f0=783.99, gain=0.24)
    add_sub_boom(float(p["p3_c"]["start"]), f0=50.0, gain=0.38)
    add_gold_shimmer(float(p["p3_c"]["start"]) + 0.08, f0=1174.66, gain=0.28)

    L, R = convolution_hall_reverb(L, R, rng, rt60=2.5, wet=0.28)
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
    print(f"Building Kapal Belitung (Deep-Sea Museum Cut) Audio ({total:.2f}s @ {SR}Hz stereo, Voice={cues_data['voice']})...")

    tmp_dir = os.path.join(base_dir, ".tmp_vo_cloud")
    os.makedirs(tmp_dir, exist_ok=True)
    rng = np.random.default_rng(826826)

    vo = load_vo_cues(base_dir, cues_data)
    n = len(vo)

    sq = vo * vo
    rms = np.sqrt(np.convolve(sq, np.ones(int(0.075 * SR)) / int(0.075 * SR), mode="same"))
    speech_env = np.convolve(np.clip(rms / 0.040, 0.0, 1.0), np.ones(int(0.42 * SR)) / int(0.42 * SR), mode="same")
    speech_env = np.clip(speech_env * 1.50, 0.0, 1.0)
    music_duck = 1.0 - 0.58 * speech_env

    musL, musR = render_fluidsynth_score(anchors, tmp_dir, rng)
    ambL, ambR = generate_museum_ocean_ambience(anchors, rng)
    sfxL, sfxR = generate_museum_sfx(anchors, rng)

    musL, musR = musL[:n], musR[:n]
    ambL, ambR = ambL[:n], ambR[:n]
    sfxL, sfxR = sfxL[:n], sfxR[:n]

    mixL = vo * 0.96 + musL * music_duck * 0.55 + ambL * (1.0 - 0.25 * speech_env) + sfxL * 0.78
    mixR = vo * 0.96 + musR * music_duck * 0.55 + ambR * (1.0 - 0.25 * speech_env) + sfxR * 0.78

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
        rf.write(f"Kapal Karam Belitung 826 M (Deep-Sea Museum & Netflix Chiaroscuro) Master Audio: {total:.2f}s\n")
        rf.write(f"Voice: {cues_data.get('provider')} — {cues_data['voice']} (Opsi B: Crisp Shorts Storyteller)\n")
        rf.write("Orchestral Score: FluidSynth (FluidR3_GM) — C Minor Deep-Sea Chiaroscuro + Tang Koto, Persian Oud & Choir Aahs -> Radiant C Major 826 CE + 2.7s Concert Hall Reverb\n")
        rf.write("Sound Design: Sub-Cinema Swells, Velvet Spotlight Whooshes, Ceramic Stoneware Chimes & Molten Gold Shimmer\n\n")
        rf.write(res.stderr[-1500:])
    print(f"Master audio ready: {final_wav}")


if __name__ == "__main__":
    asyncio.run(main())
