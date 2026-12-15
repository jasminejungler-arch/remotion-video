#!/usr/bin/env python3
"""Master NatGeo Expedition & Alpine Science Audio Engine
for 'Kilimanjaro: Misi Penyelamatan Arsip Iklim 11.700 Tahun' (48kHz stereo, 1:1 synced to Gacrux Shorts VO).

Layers:
  1. Indonesian Documentary VO (Google AI Studio Gemini TTS — Gacrux, Crisp Shorts Storyteller).
  2. FluidSynth (FluidR3_GM) NatGeo Alpine Expedition & Climate Science Score
     (E Minor crisp mountain strings, glacial celesta shimmer, scientific piano/marimba pulse,
      solo cello elegy, contrabass, French horn majesty & alpine timpani + 2.3s Alpine Hall Reverb).
  3. Dynamic Altitude Ambience: thin high-altitude summit wind (Acts 0–2, 4) transitioning smoothly
     into warm tropical cloud-forest mist/rain ambience during Act 3 (sabuk hutan awan).
  4. Tactile Scientific & Expedition Foley locked 1:1 to cues.json:
     elevation telemetry pings, rotary ice-core drill pulse, crystalline glacier crack/shimmer,
     sub-zero physics chime, upward sublimation dry vapor whoosh, cloud-forest rain swell,
     NASA satellite shutter wipe (1993 -> 2000) & 2040s climate countdown ticks.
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


def convolution_alpine_reverb(L: np.ndarray, R: np.ndarray, rng: np.random.Generator,
                              rt60: float = 2.3, wet: float = 0.25) -> tuple[np.ndarray, np.ndarray]:
    ir_len = int(rt60 * SR)
    t_ir = np.arange(ir_len, dtype=np.float64) / SR
    decay = np.exp(-6.907755 * t_ir / rt60) * smoothstep(0.0, 0.022, t_ir)
    irL = lowpass(rng.standard_normal(ir_len) * decay, 5200.0, order=2)
    irR = lowpass(rng.standard_normal(ir_len) * decay, 5200.0, order=2)
    for ms, gL, gR in [(22, 0.34, 0.14), (48, 0.16, 0.32), (86, 0.22, 0.12), (132, 0.12, 0.20)]:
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


def build_natgeo_alpine_midi(a: dict, midi_path: str):
    """NatGeo Expedition & Alpine Science Score (E Minor -> Glacial Discovery -> Solemn 2040s Elegy)."""
    m = MiniMidi()
    total = a["total"]
    sec = a["sec"]
    p = a["p"]

    tr_pno = m.new_track()   # ch 0: Acoustic Grand Piano (0) — crisp alpine pulse
    tr_cel = m.new_track()   # ch 1: Celesta (8) — glacial ice-crystal shimmer
    tr_str = m.new_track()   # ch 2: String Ensemble (48) — NatGeo alpine sweep
    tr_celo = m.new_track()  # ch 3: Solo Cello (42) — emotional climate elegy
    tr_bas = m.new_track()   # ch 4: Contrabass (43) — volcanic basalt foundation
    tr_mar = m.new_track()   # ch 5: Marimba (12) — scientific telemetry pulse
    tr_hrn = m.new_track()   # ch 6: French Horn (60) — summit expedition majesty
    tr_tim = m.new_track()   # ch 7: Timpani (47) — resonant alpine emphasis

    progs = [
        (tr_pno, 0, 0), (tr_cel, 1, 8), (tr_str, 2, 48), (tr_celo, 3, 42),
        (tr_bas, 4, 43), (tr_mar, 5, 12), (tr_hrn, 6, 60), (tr_tim, 7, 47),
    ]
    pans = [
        (tr_pno, 0, 56), (tr_cel, 1, 82), (tr_str, 2, 64), (tr_celo, 3, 46),
        (tr_bas, 4, 64), (tr_mar, 5, 76), (tr_hrn, 6, 68), (tr_tim, 7, 58),
    ]
    for tr, ch, pg in progs:
        m.program(tr, ch, pg, 0.0)
        m.cc(tr, ch, 7, 106, 0.0)
        m.cc(tr, ch, 91, 52, 0.0)
    for tr, ch, pn in pans:
        m.cc(tr, ch, 10, pn, 0.0)

    t_p0b = float(p["p0_b"]["start"])
    t_p1b = float(p["p1_b"]["start"])
    t_p1c = float(p["p1_c"]["start"])
    t_p2b = float(p["p2_b"]["start"])
    t_p2c = float(p["p2_c"]["start"])
    t_p3b = float(p["p3_b"]["start"])
    t_p4b = float(p["p4_b"]["start"])

    # Harmonic arc in E minor:
    # Act 0 (Summit 2000): Em -> Cmaj7 (Urgent expedition)
    # Act 1 (6 Ice Cores / 11.700 yr): G -> D -> Am9 (Deep time + 4.2k drought tension)
    # Act 2 (Sublimation <0°C): Em9 -> Bm7 -> Cmaj7 (Crisp physics reveal)
    # Act 3 (96% Cloud Forest -> Lost Archive): Gmaj7 (lush emerald relief) -> Em (solemn realization)
    # Act 4 (1912 -> 85% gone -> 2040s): C -> D -> Em9 (haunting vanishing summit)
    blocks = [
        (0.0, t_p0b, 40, [52, 59, 64, 67], 64),             # Em
        (t_p0b, sec[0][1], 36, [48, 55, 60, 64], 68),       # Cmaj7
        (sec[1][0], t_p1b, 43, [55, 59, 62, 67], 66),       # G
        (t_p1b, t_p1c, 38, [50, 57, 62, 66], 68),           # D
        (t_p1c, sec[1][1], 45, [57, 60, 64, 69], 70),       # Am9 (drought stratum)
        (sec[2][0], t_p2b, 40, [52, 55, 59, 66], 66),       # Em9 (<0°C paradox)
        (t_p2b, t_p2c, 35, [47, 54, 59, 62], 68),           # Bm7 (Kaser & Hardy)
        (t_p2c, sec[2][1], 36, [48, 55, 59, 64], 72),       # Cmaj7 (sublimation vapor)
        (sec[3][0], t_p3b, 43, [55, 59, 62, 66], 70),       # Gmaj7 (lush cloud forest)
        (t_p3b, sec[3][1], 40, [52, 55, 59, 64], 74),       # Em (archive lost forever)
        (sec[4][0], t_p4b, 36, [48, 55, 60, 64], 76),       # C (1912 -> 85% vanished)
        (t_p4b, total - 0.55, 40, [52, 59, 64, 66], 78),    # Em9 (2040s final horizon)
    ]
    for t0, t1, bn, chd, vel in blocks:
        dur = max(0.3, t1 - t0)
        m.note(tr_bas, 4, bn, vel + 2, t0, dur - 0.06)
        for i, n_ in enumerate(chd):
            m.note(tr_str, 2, n_, vel - 6 + (i % 2) * 3, t0 + i * 0.04, dur - 0.06)

    # Crisp Alpine Piano + Scientific Marimba Pulse
    em_arp = [64, 67, 71, 67, 64, 74, 71, 67]
    gmaj_arp = [67, 71, 74, 71, 78, 74, 71, 67]
    t = 0.30
    step = 0
    while t < total - 2.0:
        in_forest = (sec[3][0] <= t < t_p3b)
        pat = gmaj_arp if in_forest else em_arp
        vel_p = 62 if step % 4 == 0 else 46
        m.note(tr_pno, 0, pat[step % 8], vel_p, t, 0.34)
        # Marimba scientific pulse during Acts 1 & 2 (drilling + sublimation physics)
        if sec[1][0] <= t < sec[3][0] and step % 2 == 0:
            m.note(tr_mar, 5, pat[(step + 2) % 8] - 12, 52 if step % 4 == 0 else 40, t, 0.24)
        # Glacial Celesta crystalline shimmer on key beats
        if step % 4 == 0 and (t < sec[3][0] or t >= t_p3b):
            m.note(tr_cel, 1, pat[step % 8] + 12, 48, t + 0.02, 0.65)
        t += 0.30
        step += 1

    # Solo Cello Documentary Voice (emotive alpine storytelling)
    cello_mel = [
        (0.4, 59, 2.2, 66), (t_p0b, 60, 2.4, 70),
        (sec[1][0] + 0.2, 62, 2.6, 68), (t_p1b + 0.2, 66, 2.8, 72), (t_p1c + 0.1, 64, 3.0, 74),
        (sec[2][0] + 0.2, 59, 2.4, 68), (t_p2b + 0.2, 62, 2.8, 70), (t_p2c + 0.1, 64, 3.0, 74),
        (sec[3][0] + 0.2, 67, 3.2, 72), (t_p3b + 0.1, 64, 3.2, 76),
        (sec[4][0] + 0.1, 60, 2.8, 76), (t_p4b + 0.1, 59, 3.6, 78),
    ]
    for t0, pit, d, v in cello_mel:
        if t0 < total - 0.8:
            m.note(tr_celo, 3, pit, v, t0, min(d, total - t0 - 0.35))

    # Noble French Horn swells on Expedition Hook, Cloud Forest, and 2040s Final Forecast
    for t0, pit, d, v in [
        (0.5, 59, 3.2, 66),
        (t_p1b, 62, 2.6, 68),
        (sec[3][0] + 0.4, 62, 3.0, 68),
        (sec[4][0] + 0.2, 60, 3.0, 74),
        (t_p4b, 59, 3.8, 76),
    ]:
        if t0 < total - 0.7:
            m.note(tr_hrn, 6, pit, v, t0, min(d, total - t0 - 0.35))

    # Alpine Timpani Punctuation
    for t0, pit, v in [
        (t_p0b, 40, 72), (sec[1][0], 43, 70), (t_p1c, 45, 74),
        (t_p2c, 40, 72), (t_p3b, 40, 76), (sec[4][0], 36, 78), (t_p4b, 40, 82),
    ]:
        if t0 < total - 0.7:
            m.note(tr_tim, 7, pit, v, t0, 0.9)

    m.save(midi_path)


def render_fluidsynth_score(a: dict, tmp_dir: str, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    total = a["total"]
    sf2 = next((c for c in SF2_CANDIDATES if os.path.exists(c)), None)
    if not sf2:
        raise FileNotFoundError(f"SoundFont not found in {SF2_CANDIDATES}")
    midi_path = os.path.join(tmp_dir, "kilimanjaro_natgeo.mid")
    wav_path = os.path.join(tmp_dir, "kilimanjaro_natgeo_raw.wav")
    build_natgeo_alpine_midi(a, midi_path)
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
    L, R = convolution_alpine_reverb(L, R, rng, rt60=2.3, wet=0.25)
    t = np.arange(n, dtype=np.float64) / SR
    fade_io = smoothstep(0.0, 0.65, t) * (1.0 - smoothstep(total - 1.5, total - 0.08, t))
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


def generate_alpine_ambience(a: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """High-altitude thin summit wind (Acts 0–2, 4) + warm tropical cloud-forest mist/rain (Act 3)."""
    total = a["total"]
    sec = a["sec"]
    p = a["p"]
    n = int(math.ceil(total * SR))
    t = np.arange(n, dtype=np.float64) / SR

    # High-altitude dry summit wind (gentle stereo sweep)
    modL = 0.65 + 0.35 * np.sin(2.0 * np.pi * 0.14 * t)
    modR = 0.65 + 0.35 * np.sin(2.0 * np.pi * 0.17 * t + 1.2)
    windL = norm_peak(bandpass(rng.standard_normal(n), 320.0, 1250.0, order=2)) * modL * 0.026
    windR = norm_peak(bandpass(rng.standard_normal(n), 340.0, 1300.0, order=2)) * modR * 0.026

    # Tropical cloud-forest soft rain/mist envelope during p3_a
    t_f0 = sec[3][0]
    t_f1 = float(p["p3_b"]["start"])
    forest_env = smoothstep(t_f0 - 0.3, t_f0 + 0.7, t) * (1.0 - smoothstep(t_f1 - 0.4, t_f1 + 0.5, t))
    rainL = norm_peak(bandpass(rng.standard_normal(n), 1400.0, 5800.0, order=2)) * forest_env * 0.028
    rainR = norm_peak(bandpass(rng.standard_normal(n), 1500.0, 6000.0, order=2)) * forest_env * 0.028

    wind_duck = 1.0 - 0.65 * forest_env
    fade_io = smoothstep(0.0, 0.7, t) * (1.0 - smoothstep(total - 1.3, total, t))
    return (windL * wind_duck + rainL) * fade_io, (windR * wind_duck + rainR) * fade_io


def generate_natgeo_foley(a: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """NatGeo Expedition & Alpine Science tactile foley locked 1:1 to cues.json."""
    total = a["total"]
    sec = a["sec"]
    p = a["p"]
    n = int(math.ceil(total * SR))
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)

    def add_telemetry_ping(t0: float, f0: float = 1320.0, gain: float = 0.15, pan: float = 0.0):
        nt = int(0.14 * SR)
        tt = np.arange(nt) / SR
        sig = (np.sin(2.0 * np.pi * f0 * tt) + 0.35 * np.sin(2.0 * np.pi * f0 * 1.5 * tt)) * np.exp(-tt * 34.0)
        add_stereo(L, R, norm_peak(sig), t0, gain=gain, pan=pan)

    def add_ice_drill_pulse(t0: float, dur: float = 1.35, gain: float = 0.18, pan: float = 0.0):
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.18, tt) * (1.0 - smoothstep(dur - 0.22, dur, tt))
        # Subtle mechanical rotary hum + crisp ice-shaving scrape
        motor = np.sin(2.0 * np.pi * 138.0 * tt) * 0.45 + np.sin(2.0 * np.pi * 276.0 * tt) * 0.25
        ice_grind = norm_peak(bandpass(rng.standard_normal(nt), 1800.0, 5200.0, order=3)) * 0.55
        sig = (motor + ice_grind) * env
        add_stereo(L, R, norm_peak(sig), t0, gain=gain, pan=pan)

    def add_ice_shimmer(t0: float, gain: float = 0.22, pan: float = 0.0):
        nt = int(0.55 * SR)
        tt = np.arange(nt) / SR
        sig = (
            np.sin(2.0 * np.pi * 2637.0 * tt) * np.exp(-tt * 9.0) * 0.55
            + np.sin(2.0 * np.pi * 3520.0 * tt) * np.exp(-tt * 11.0) * 0.40
            + np.sin(2.0 * np.pi * 4186.0 * tt) * np.exp(-tt * 14.0) * 0.25
        )
        crack = norm_peak(bandpass(rng.standard_normal(nt), 3000.0, 7500.0, order=2)) * np.exp(-tt * 48.0) * 0.45
        add_stereo(L, R, norm_peak(sig + crack), t0, gain=gain, pan=pan)

    def add_vapor_whoosh(t0: float, dur: float = 1.15, gain: float = 0.24):
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = np.sin(math.pi * np.clip(tt / dur, 0.0, 1.0)) ** 1.4
        # Rising airy high-band sublimation mist sweep
        hi_air = norm_peak(bandpass(rng.standard_normal(nt), 2000.0, 7200.0, order=2)) * 0.75
        mid_air = norm_peak(bandpass(rng.standard_normal(nt), 700.0, 1800.0, order=2)) * 0.35
        sig = (hi_air + mid_air) * env
        pan_c = np.linspace(-0.28, 0.28, nt)
        ang = (pan_c + 1.0) * (math.pi * 0.25)
        i0 = int(round(t0 * SR))
        s0, d0 = max(0, -i0), max(0, i0)
        length = min(nt - s0, len(L) - d0)
        if length > 0:
            L[d0 : d0 + length] += sig[s0 : s0 + length] * np.cos(ang[s0 : s0 + length]) * gain
            R[d0 : d0 + length] += sig[s0 : s0 + length] * np.sin(ang[s0 : s0 + length]) * gain

    def add_sub_impact(t0: float, gain: float = 0.32):
        nt = int(0.45 * SR)
        tt = np.arange(nt) / SR
        freq = 92.0 * np.exp(-tt * 4.5) + 42.0
        phase = 2.0 * np.pi * np.cumsum(freq) / SR
        sig = np.sin(phase) * np.exp(-tt * 7.5)
        add_stereo(L, R, norm_peak(sig), t0, gain=gain, pan=0.0)

    def add_shutter_click(t0: float, gain: float = 0.24, pan: float = 0.0):
        nt = int(0.08 * SR)
        tt = np.arange(nt) / SR
        click = norm_peak(bandpass(rng.standard_normal(nt), 1400.0, 5800.0, order=2)) * np.exp(-tt * 75.0)
        add_stereo(L, R, click, t0, gain=gain, pan=pan)

    # Act 0: Elevation telemetry & summit rescue reveal
    add_telemetry_ping(0.45, f0=1175.0, gain=0.14, pan=-0.15)
    add_telemetry_ping(float(p["p0_a"]["start"]) + 4.3, f0=1480.0, gain=0.16, pan=0.15)
    add_ice_shimmer(float(p["p0_b"]["start"]) + 0.35, gain=0.22, pan=0.0)

    # Act 1: 6 Ice Core Drill + 11.700-yr shimmer + 4.200-yr drought dust band
    add_ice_drill_pulse(sec[1][0] + 0.25, dur=1.55, gain=0.19, pan=-0.1)
    add_ice_shimmer(float(p["p1_b"]["start"]) + 0.40, gain=0.24, pan=0.12)
    add_sub_impact(float(p["p1_c"]["start"]) + 0.45, gain=0.26)

    # Act 2: < 0°C thermometer ping + Kaser/Hardy + Sublimation rising vapor whoosh
    add_telemetry_ping(sec[2][0] + 0.35, f0=1568.0, gain=0.16, pan=-0.12)
    add_telemetry_ping(float(p["p2_b"]["start"]) + 0.30, f0=1318.0, gain=0.14, pan=0.12)
    add_vapor_whoosh(float(p["p2_c"]["start"]) + 0.65, dur=1.40, gain=0.26)
    add_ice_shimmer(float(p["p2_c"]["start"]) + 1.10, gain=0.20, pan=-0.10)

    # Act 3: Cloud-forest mist transition + solemn drop on lost climate archive
    add_vapor_whoosh(sec[3][0] - 0.15, dur=0.90, gain=0.18)
    add_telemetry_ping(sec[3][0] + 2.8, f0=1046.0, gain=0.14, pan=0.10)
    add_sub_impact(float(p["p3_b"]["start"]) + 0.15, gain=0.34)

    # Act 4: NASA 1993 -> 2000 satellite comparison shutter + 2040s countdown ticks
    add_shutter_click(sec[4][0] + 0.25, gain=0.26, pan=-0.15)
    add_shutter_click(sec[4][0] + 2.25, gain=0.28, pan=0.15)
    t_tick = float(p["p4_b"]["start"]) + 0.20
    for k in range(5):
        add_telemetry_ping(t_tick + k * 0.42, f0=988.0 + k * 90.0, gain=0.14, pan=-0.16 + 0.08 * k)
    add_sub_impact(float(p["p4_b"]["end"]) - 0.35, gain=0.32)

    L, R = convolution_alpine_reverb(L, R, rng, rt60=2.0, wet=0.22)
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
    print(f"Building Kilimanjaro (NatGeo Alpine Science) Audio ({total:.2f}s @ {SR}Hz stereo, Voice={cues_data['voice']})...")

    tmp_dir = os.path.join(base_dir, ".tmp_vo_cloud")
    os.makedirs(tmp_dir, exist_ok=True)
    rng = np.random.default_rng(58952000)

    vo = load_vo_cues(base_dir, cues_data)
    n = len(vo)

    sq = vo * vo
    rms = np.sqrt(np.convolve(sq, np.ones(int(0.075 * SR)) / int(0.075 * SR), mode="same"))
    speech_env = np.convolve(np.clip(rms / 0.040, 0.0, 1.0), np.ones(int(0.42 * SR)) / int(0.42 * SR), mode="same")
    speech_env = np.clip(speech_env * 1.50, 0.0, 1.0)
    music_duck = 1.0 - 0.58 * speech_env

    musL, musR = render_fluidsynth_score(anchors, tmp_dir, rng)
    ambL, ambR = generate_alpine_ambience(anchors, rng)
    sfxL, sfxR = generate_natgeo_foley(anchors, rng)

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
        rf.write(f"Kilimanjaro: Misi Penyelamatan Arsip Iklim (NatGeo Expedition) Master Audio: {total:.2f}s\n")
        rf.write(f"Voice: {cues_data.get('provider')} — {cues_data['voice']} ({cues_data.get('style_name')})\n")
        rf.write("Score: FluidSynth (FluidR3_GM) — E Minor Alpine Expedition Strings, Glacial Celesta, Scientific Piano/Marimba, Solo Cello & French Horn\n")
        rf.write("Foley: Elevation Telemetry Pings, Ice-Core Rotary Drill, Glacier Shimmer, Sublimation Vapor Whoosh, Cloud-Forest Mist & NASA Satellite Shutter\n\n")
        rf.write(res.stderr[-1500:])
    print(f"Master audio ready: {final_wav}")


if __name__ == "__main__":
    asyncio.run(main())
