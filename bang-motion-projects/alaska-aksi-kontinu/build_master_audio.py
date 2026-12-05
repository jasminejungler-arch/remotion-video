#!/usr/bin/env python3
"""Master Arctic Aerial Documentary Audio Engine
for 'Rahasia Kelam Alaska — Style Aksi Kontinu (Bush Plane 9:16)' (48kHz stereo).

Layers:
  1. Indonesian Documentary VO (Google AI Studio Gemini TTS — Gacrux, default
     close-mic documentary style, Shorts-paced 1.12x + pause-tightened).
  2. FluidSynth (FluidR3_GM) Arctic Frontier Cinematic Score in D Minor / Dorian:
     String Ensemble, Solo Cello, Contrabass, French Horn (aerial frontier),
     Celesta (frost shimmer), Orchestral Harp, Choir Aahs (Aurora horizon finale),
     Timpani & Taiko War Drums (Cold War Bering Strait + Extreme Storm) + 2.4s Hall Reverb.
  3. Continuous Bush Plane Propeller Hum + Dynamic Weather Ambience (crisp altitude
     breeze -> whistling Arctic blizzard gusts -> Cold War radar room hush -> Aurora night).
  4. Precision Aerial & Radar Foley SFX locked 1:1 to aligned `phrases` in cues.json.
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
                            rt60: float = 2.4, wet: float = 0.28) -> tuple[np.ndarray, np.ndarray]:
    ir_len = int(rt60 * SR)
    t_ir = np.arange(ir_len, dtype=np.float64) / SR
    decay = np.exp(-6.907755 * t_ir / rt60) * smoothstep(0.0, 0.022, t_ir)
    irL = lowpass(rng.standard_normal(ir_len) * decay, 4300.0, order=2)
    irR = lowpass(rng.standard_normal(ir_len) * decay, 4300.0, order=2)
    for ms, gL, gR in [(22, 0.38, 0.14), (46, 0.16, 0.36), (78, 0.24, 0.12), (116, 0.12, 0.22)]:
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
        p = max(12, min(115, pitch))
        v = max(1, min(127, vel))
        self.tracks[trk].append((self.sec_to_tick(t0), bytes([0x90 | (ch & 0xF), p, v])))
        self.tracks[trk].append((self.sec_to_tick(t0 + dur), bytes([0x80 | (ch & 0xF), p, 0])))

    @staticmethod
    def _vlq(val: int) -> bytes:
        out = [val & 0x7F]
        val >>= 7
        while val:
            out.append((val & 0x7F) | 0x80)
            val >>= 7
        return bytes(reversed(out))

    def save(self, path: str):
        chunks = [b"MThd" + struct.pack(">IHHH", 6, 1, len(self.tracks) + 1, self.TPQ)]
        t_ev = self._vlq(0) + b"\xFF\x51\x03" + struct.pack(">I", 500000)[1:] + self._vlq(0) + b"\xFF\x2F\x00"
        chunks.append(b"MTrk" + struct.pack(">I", len(t_ev)) + t_ev)
        for evs in self.tracks:
            evs_sorted = sorted(evs, key=lambda x: x[0])
            buf = bytearray()
            prev = 0
            for tk, raw in evs_sorted:
                buf.extend(self._vlq(max(0, tk - prev)))
                buf.extend(raw)
                prev = tk
            buf.extend(self._vlq(0) + b"\xFF\x2F\x00")
            chunks.append(b"MTrk" + struct.pack(">I", len(buf)) + bytes(buf))
        with open(path, "wb") as f:
            f.write(b"".join(chunks))


def get_anchors(cues_data: dict) -> dict:
    sec = {int(s["berkas"]): (float(s["start"]), float(s["end"])) for s in cues_data["sections"]}
    p = {ph["id"]: ph for ph in cues_data.get("phrases", [])}
    return {
        "total": float(cues_data["total_duration"]),
        "sec": sec,
        "p": p,
    }


def build_alaska_midi(a: dict, midi_path: str):
    """Arctic Aerial Documentary Score in D Minor / Dorian."""
    m = MiniMidi()
    sec = a["sec"]
    p = a["p"]
    total = a["total"]

    t_str = m.new_track(); m.program(t_str, 0, 48, 0.0); m.cc(t_str, 0, 91, 100, 0.0)
    t_cel = m.new_track(); m.program(t_cel, 1, 42, 0.0); m.cc(t_cel, 1, 10, 48, 0.0); m.cc(t_cel, 1, 91, 96, 0.0)
    t_bas = m.new_track(); m.program(t_bas, 2, 43, 0.0)
    t_ice = m.new_track(); m.program(t_ice, 3, 8, 0.0);  m.cc(t_ice, 3, 10, 80, 0.0); m.cc(t_ice, 3, 91, 118, 0.0)   # Celesta
    t_hrp = m.new_track(); m.program(t_hrp, 4, 46, 0.0); m.cc(t_hrp, 4, 10, 46, 0.0); m.cc(t_hrp, 4, 91, 108, 0.0)   # Harp
    t_hrn = m.new_track(); m.program(t_hrn, 5, 60, 0.0); m.cc(t_hrn, 5, 10, 58, 0.0); m.cc(t_hrn, 5, 91, 110, 0.0)   # French Horn
    t_cho = m.new_track(); m.program(t_cho, 6, 52, 0.0); m.cc(t_cho, 6, 91, 118, 0.0)
    t_prc = m.new_track()
    m.program(t_prc, 7, 47, 0.0)  # Timpani
    m.program(t_prc, 8, 116, 0.0) # Taiko / Storm drum
    m.cc(t_prc, 7, 91, 96, 0.0); m.cc(t_prc, 8, 91, 92, 0.0)

    s0, e0 = sec[0]
    s1, e1 = sec[1]
    s2, e2 = sec[2]
    s3, e3 = sec[3]
    s4, e4 = sec[4]
    s5, e5 = sec[5]
    s6, e6 = sec[6]
    t_dark = float(p["p1_c"]["start"])
    t_storm = float(p["p4_d"]["start"])
    t_aurora = float(p["p6_c"]["start"])

    chords = [
        # 0: Hook (Dm9 twilight aerial sweep)
        (0.15, e0 - 0.15, 38, [50, 57, 62, 64], 66, 76),
        # 1: Intro (Quiet ice paradise -> ominous turn at p1_c)
        (s1, t_dark - s1, 34, [46, 53, 57, 62], 64, 72),
        (t_dark, e1 - t_dark, 38, [50, 55, 62, 65], 72, 80),
        # 2: Largest State Scale (Open 5th expanse)
        (s2, e2 - s2, 36, [48, 55, 60, 62], 70, 78),
        # 3: Cold War Bering Strait (Phrygian tension Dm -> Eb -> Gm)
        (s3, (e3 - s3) * 0.5, 38, [50, 51, 57, 62], 78, 86),
        (s3 + (e3 - s3) * 0.5, (e3 - s3) * 0.5, 43, [55, 58, 62, 67], 76, 84),
        # 4: Extreme Wilderness -> Sudden Blizzard at p4_d
        (s4, t_storm - s4, 34, [46, 53, 57, 62], 70, 78),
        (t_storm, e4 - t_storm, 38, [50, 51, 58, 62], 84, 92),
        # 5: Alaska Triangle Missing Persons (Spacious dark Am -> Dm)
        (s5, e5 - s5, 33, [45, 52, 57, 60], 70, 78),
        # 6: Arctic Horizon & Aurora Finale (Bbmaj7 -> Dm9 shimmer)
        (s6, t_aurora - s6, 34, [46, 53, 57, 62], 72, 80),
        (t_aurora, max(2.8, total - t_aurora - 0.35), 38, [50, 57, 62, 69], 78, 84),
    ]
    for t0, dur, bass, notes, vs, vb in chords:
        if dur < 0.2:
            continue
        m.note(t_bas, 2, bass, vb, t0, dur)
        for pt in notes:
            m.note(t_str, 0, pt, vs, t0, dur)
        m.note(t_cel, 1, notes[0], min(90, vs + 6), t0 + 0.12, dur * 0.50)
        m.note(t_cel, 1, notes[-1] - 12, min(90, vs + 8), t0 + dur * 0.48, dur * 0.50)

    # Noble French Horn motifs during Vast Flight (Berkas 02) & Aurora Finale (Berkas 06)
    for ht, hp, hd, hv in [
        (s2 + 0.4, 57, 2.2, 68), (s2 + 2.8, 62, 2.6, 72), (s2 + 5.6, 60, 2.2, 64),
        (s6 + 0.4, 62, 2.4, 66), (s6 + 3.1, 65, 2.2, 68), (t_aurora + 0.2, 69, 3.2, 72),
    ]:
        if ht + hd < total - 0.3:
            m.note(t_hrn, 5, hp, hv, ht, hd)

    # Ethereal Choir Aahs on Alaska Triangle climax & Aurora Finale
    for t0, dur, notes, vel in [
        (float(p["p5_b"]["start"]), max(2.0, e5 - float(p["p5_b"]["start"])), [57, 62, 69], 48),
        (t_aurora, max(3.0, total - t_aurora - 0.7), [57, 62, 69, 74], 60),
    ]:
        for pt in notes:
            m.note(t_cho, 6, pt, vel, t0, dur)

    # Crystalline Celesta & Aerial Harp motion pulse (steady flying momentum!)
    dorian = [62, 64, 65, 69, 71, 72, 74, 76, 77, 81]
    pats = [
        [0, 2, 3, 6, 3, 2, 1, 3],
        [0, 3, 5, 6, 7, 6, 5, 3],
        [6, 5, 3, 1, 0, 1, 3, 5],
    ]
    tn = 0.40
    idx = 0
    while tn < total - 1.6:
        pid = 2 if (s3 <= tn < e3 or t_storm <= tn < e4) else (1 if tn >= s6 else 0)
        np_ = dorian[pats[pid][idx % 8]]
        vh = 58 if idx % 4 == 0 else 42
        m.note(t_hrp, 4, np_, vh, tn, 1.05)
        if idx % 2 == 0:
            m.note(t_ice, 3, np_ + 12, int(vh * 0.74), tn + 0.02, 1.25)
        idx += 1
        tn += 0.48

    # Propulsive Taiko Pulse during Cold War Bering Radar (Berkas 03) & Sudden Blizzard (Berkas 04 storm)
    tb = s3
    bi = 0
    while tb < e4 - 0.3:
        in_cw = (s3 <= tb < e3 - 0.3)
        in_st = (t_storm <= tb < e4 - 0.3)
        if in_cw or in_st:
            acc = (bi % 4 == 0)
            vel = (90 if acc else 58) if in_st else (76 if acc else 48)
            m.note(t_prc, 8, 36 if acc else 43, vel, tb, 0.30)
            if acc and in_st:
                m.note(t_prc, 8, 36, 74, tb + 0.16, 0.22)
        bi += 1
        tb += 0.46

    # Timpani & Cymbal Swells on section Whip-Cuts & Major Story Turns
    for th, vh in [
        (0.15, 82), (s1, 80), (t_dark, 88), (s2, 82),
        (s3, 98), (s4, 86), (t_storm, 108), (s5, 96), (s6, 86), (t_aurora, 96),
    ]:
        m.note(t_prc, 7, 38, vh, max(0.0, th), 1.8)
        m.note(t_prc, 8, 36, min(116, vh + 4), max(0.0, th), 1.2)
        m.note(t_prc, 9, 49, int(vh * 0.44), max(0.0, th), 2.0)

    m.save(midi_path)


def render_fluidsynth_score(a: dict, tmp_dir: str, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    total = a["total"]
    sf2 = next((p for p in SF2_CANDIDATES if os.path.exists(p)), None)
    if not sf2:
        raise FileNotFoundError(f"SoundFont missing: {SF2_CANDIDATES}")
    midi_path = os.path.join(tmp_dir, "alaska.mid")
    wav_path = os.path.join(tmp_dir, "alaska_raw.wav")
    build_alaska_midi(a, midi_path)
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
    L, R = convolution_hall_reverb(L, R, rng, rt60=2.4, wet=0.28)
    t = np.arange(n, dtype=np.float64) / SR
    fade_io = smoothstep(0.0, 1.0, t) * (1.0 - smoothstep(total - 2.2, total - 0.1, t))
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
    vo = highpass(vo, 72.0, order=2)
    warmth = bandpass(vo, 180.0, 360.0, order=2) * 0.10
    presence = bandpass(vo, 2800.0, 5200.0, order=2) * 0.08
    return norm_peak(vo + warmth + presence, 0.89)


def generate_aerial_ambience(a: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Subtle Bush Plane propeller cruise hum (when in #side view) + Arctic mountain wind & blizzard gusts."""
    total = a["total"]
    sec = a["sec"]
    p = a["p"]
    n = int(math.ceil(total * SR))
    t = np.arange(n, dtype=np.float64) / SR
    n1, n2 = rng.standard_normal(n), rng.standard_normal(n)

    # Bush plane flying zones: Berkas 00-02, Berkas 04, and Berkas 06 (ducked smoothly on #map whip-cuts 03 & 05!)
    s3, e3 = sec[3]
    s5, e5 = sec[5]
    in_map = smoothstep(s3 - 0.15, s3 + 0.35, t) * (1.0 - smoothstep(e3 - 0.25, e3 + 0.25, t))
    in_map += smoothstep(s5 - 0.15, s5 + 0.35, t) * (1.0 - smoothstep(e5 - 0.25, e5 + 0.25, t))
    plane_vis = np.clip(1.0 - 0.72 * in_map, 0.25, 1.0)

    # Warm, gentle low-passed piston/propeller cruise purr (74Hz + 148Hz + air slipstream — clean under VO!)
    rpm_mod = 1.0 + 0.015 * np.sin(2.0 * np.pi * 0.45 * t)
    prop = (
        0.55 * np.sin(2.0 * np.pi * 74.0 * t * rpm_mod)
        + 0.30 * np.sin(2.0 * np.pi * 148.0 * t * rpm_mod)
        + 0.15 * np.sin(2.0 * np.pi * 222.0 * t * rpm_mod)
    )
    slip = norm_peak(lowpass(bandpass(n1, 140.0, 520.0, order=2), 480.0)) * 0.45
    prop_sig = norm_peak(lowpass(prop * 0.55 + slip * 0.45, 360.0)) * 0.042 * plane_vis

    # Arctic altitude wind + sudden blizzard surge in Berkas 04!
    t_storm = float(p["p4_d"]["start"])
    e4 = sec[4][1]
    blizz = smoothstep(t_storm - 0.3, t_storm + 0.6, t) * (1.0 - smoothstep(e4 - 0.4, e4 + 0.4, t))
    wind_l = norm_peak(bandpass(n1, 210.0, 1400.0, order=3)) * (0.60 + 0.40 * np.sin(2.0 * np.pi * 0.22 * t))
    wind_r = norm_peak(bandpass(n2, 230.0, 1500.0, order=3)) * (0.60 + 0.40 * np.sin(2.0 * np.pi * 0.20 * t + 1.4))

    # Map radar room tone during Berkas 03 & 05
    radar_hum = np.sin(2.0 * np.pi * 110.0 * t) * 0.014 * in_map

    fade_io = smoothstep(0.0, 0.9, t) * (1.0 - smoothstep(total - 1.8, total, t))
    aL = (prop_sig + radar_hum + wind_l * (0.026 + 0.068 * blizz)) * fade_io
    aR = (prop_sig + radar_hum + wind_r * (0.026 + 0.068 * blizz)) * fade_io
    return aL, aR


def generate_aerial_sfx(a: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Aerial whip-cut whooshes, Cold War radar pings, thermometer drop, Alaska Triangle SOS sonar & aurora shimmer."""
    total = a["total"]
    sec = a["sec"]
    p = a["p"]
    n = int(math.ceil(total * SR))
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)

    def add_whip(t0: float, gain: float = 0.34, pan_dir: float = 1.0):
        dur = 0.56
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = np.sin(math.pi * np.clip(tt / dur, 0.0, 1.0)) ** 1.4
        sig = (
            norm_peak(bandpass(rng.standard_normal(nt), 140.0, 680.0, order=2)) * 0.55
            + norm_peak(bandpass(rng.standard_normal(nt), 1200.0, 4800.0, order=2)) * 0.45
        ) * env
        pan_c = np.linspace(-0.5 * pan_dir, 0.5 * pan_dir, nt)
        ang = (pan_c + 1.0) * (math.pi * 0.25)
        i0 = int(round(t0 * SR))
        s0, d0 = max(0, -i0), max(0, i0)
        length = min(nt - s0, len(L) - d0)
        if length > 0:
            L[d0 : d0 + length] += sig[s0 : s0 + length] * np.cos(ang[s0 : s0 + length]) * gain
            R[d0 : d0 + length] += sig[s0 : s0 + length] * np.sin(ang[s0 : s0 + length]) * gain

    def add_radar_ping(t0: float, f0: float = 1280.0, gain: float = 0.16, pan: float = 0.0):
        dur = 1.35
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        sig = np.sin(2.0 * np.pi * f0 * tt) * smoothstep(0.0, 0.006, tt) * np.exp(-tt * 3.1)
        add_stereo(L, R, sig, t0, gain=gain, pan=pan)

    def add_ice_chime(t0: float, f0: float = 880.0, gain: float = 0.20, pan: float = 0.0):
        dur = 2.5
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.010, tt) * np.exp(-tt * 1.5)
        sig = (
            0.55 * np.sin(2.0 * np.pi * f0 * tt)
            + 0.28 * np.sin(2.0 * np.pi * (f0 * 2.0) * tt) * np.exp(-tt * 1.1)
            + 0.14 * np.sin(2.0 * np.pi * (f0 * 3.0) * tt) * np.exp(-tt * 2.1)
        ) * env
        add_stereo(L, R, norm_peak(sig), t0, gain=gain, pan=pan)

    def add_impact(t0: float, gain: float = 0.44):
        dur = 1.4
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        sub = np.sin(2.0 * np.pi * 46.0 * tt * np.exp(-tt * 1.3)) * np.exp(-tt * 2.0) * 0.90
        boom = norm_peak(lowpass(rng.standard_normal(nt), 190.0, order=2)) * np.exp(-tt * 4.5) * 0.72
        add_stereo(L, R, np.tanh((sub + boom) * 1.3) * smoothstep(0.0, 0.010, tt), t0, gain=gain, pan=0.0)

    def add_tick(t0: float, freq: float = 1680.0, gain: float = 0.10, pan: float = 0.15):
        nt = int(0.07 * SR)
        tt = np.arange(nt) / SR
        sig = np.sin(2.0 * np.pi * freq * tt) * smoothstep(0.0, 0.004, tt) * np.exp(-tt * 48.0)
        add_stereo(L, R, sig, t0, gain=gain, pan=pan)

    # Aerial whip-cuts between views (#side <-> #map <-> #side)
    add_whip(sec[3][0] - 0.18, gain=0.36, pan_dir=1.0)   # whip UP into Bering Strait map
    add_whip(sec[4][0] - 0.18, gain=0.36, pan_dir=-1.0)  # whip DOWN back to Bush Plane in taiga
    add_whip(sec[5][0] - 0.18, gain=0.36, pan_dir=1.0)   # whip UP into Alaska Triangle map
    add_whip(sec[6][0] - 0.18, gain=0.36, pan_dir=-1.0)  # whip DOWN back to Bush Plane under Aurora

    # Smooth fly-by wind whooshes inside #side world transitions
    add_whip(sec[1][0] - 0.15, gain=0.22, pan_dir=1.0)
    add_whip(sec[2][0] - 0.15, gain=0.24, pan_dir=-1.0)

    # Dark reveal impacts & storm surge
    add_impact(float(p["p1_c"]["start"]), gain=0.40)
    add_impact(float(p["p4_d"]["start"]), gain=0.46)
    add_impact(float(p["p5_b"]["start"]), gain=0.42)

    # DEW Line radar pings (Cold War Bering Strait) & Triangle distress pings (Berkas 05)
    for tr, fr, pn in [
        (float(p["p3_b"]["start"]) + 0.1, 1320.0, -0.25),
        (float(p["p3_d"]["start"]), 1180.0, 0.20),
        (float(p["p5_a"]["start"]) + 0.3, 1046.5, -0.15),
        (float(p["p5_d"]["start"]), 784.0, 0.15),
    ]:
        add_radar_ping(tr, f0=fr, gain=0.17, pan=pn)

    # Landscape world-sign ticks (Scale #1, 100+ KM, Temperature crash, Aurora finale)
    for tt_ in [float(p["p2_a"]["start"]), float(p["p2_c"]["start"]), float(p["p4_d"]["start"]) + 0.1]:
        add_tick(tt_)

    add_ice_chime(0.25, f0=880.0, gain=0.18)
    add_ice_chime(float(p["p6_c"]["start"]), f0=1046.5, gain=0.22)
    add_ice_chime(float(p["p6_d"]["start"]) + 0.6, f0=783.99, gain=0.20)

    L, R = convolution_hall_reverb(L, R, rng, rt60=2.1, wet=0.26)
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
    print(f"Building Alaska Continuous Action Master Audio ({total:.2f}s @ {SR}Hz stereo, Voice={cues_data['voice']})...")

    tmp_dir = os.path.join(base_dir, ".tmp_vo_cloud")
    os.makedirs(tmp_dir, exist_ok=True)
    rng = np.random.default_rng(19590103)

    vo = load_vo_cues(base_dir, cues_data)
    n = len(vo)

    sq = vo * vo
    rms = np.sqrt(np.convolve(sq, np.ones(int(0.075 * SR)) / int(0.075 * SR), mode="same"))
    speech_env = np.convolve(np.clip(rms / 0.040, 0.0, 1.0), np.ones(int(0.42 * SR)) / int(0.42 * SR), mode="same")
    speech_env = np.clip(speech_env * 1.50, 0.0, 1.0)
    music_duck = 1.0 - 0.58 * speech_env

    musL, musR = render_fluidsynth_score(anchors, tmp_dir, rng)
    ambL, ambR = generate_aerial_ambience(anchors, rng)
    sfxL, sfxR = generate_aerial_sfx(anchors, rng)

    musL, musR = musL[:n], musR[:n]
    ambL, ambR = ambL[:n], ambR[:n]
    sfxL, sfxR = sfxL[:n], sfxR[:n]

    mixL = vo * 0.96 + musL * music_duck * 0.56 + ambL * (1.0 - 0.30 * speech_env) + sfxL * 0.78
    mixR = vo * 0.96 + musR * music_duck * 0.56 + ambR * (1.0 - 0.30 * speech_env) + sfxR * 0.78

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
        rf.write(f"Alaska Continuous Action Bush Plane Master Audio: {total:.2f}s\n")
        rf.write(f"Voice: {cues_data.get('provider')} — {cues_data['voice']} ({cues_data.get('style_file')})\n")
        rf.write("Orchestral Score: FluidSynth (FluidR3_GM) — D Minor / Dorian: Strings, Solo Cello, Contrabass, French Horn, Celesta, Harp, Choir Aahs, Timpani & Taiko + 2.4s Hall Reverb\n")
        rf.write("Foley & Ambience: Bush Plane Propeller Cruise Purr, Arctic Blizzard Surge, DEW Radar Pings, Whip-Cut Whooshes, Triangle Distress Sonar, Aurora Shimmer\n\n")
        rf.write(res.stderr[-1500:])
    print(f"Master audio ready: {final_wav}")


if __name__ == "__main__":
    asyncio.run(main())
