#!/usr/bin/env python3
"""Master Polar Paleoclimate Documentary Audio Engine
for 'Antartika, Benua Hijau yang Membeku' (48kHz stereo, 1:1 phrase-synced to cues.json).

Layers:
  1. Indonesian Documentary VO (Google AI Studio Gemini TTS — Gacrux, default
     close-mic documentary style, Shorts-paced 1.10x + pause-tightened).
  2. FluidSynth (FluidR3_GM) Polar-to-Rainforest Cinematic Score in C Minor / Dorian:
     String Ensemble, Solo Cello, Contrabass, Celesta (ice shimmer), Orchestral Harp,
     Flute (Cretaceous rainforest), Choir Aahs (grand awe & deep freeze finale),
     Timpani & Seismic Taiko (34 Ma tectonic rift & Drake Passage) + 2.4s Hall Reverb.
  3. Dynamic Scene-Synced Ambience (Polar Breeze -> Subsea Drilling Hydrophone ->
     Temperate Rainforest Mist -> Polar Night Hush -> Circumpolar Vortex -> Glacial Freeze).
  4. Precision Foley SFX locked 1:1 to aligned `phrases` in cues.json.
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
    irL = lowpass(rng.standard_normal(ir_len) * decay, 4400.0, order=2)
    irR = lowpass(rng.standard_normal(ir_len) * decay, 4400.0, order=2)
    for ms, gL, gR in [(21, 0.38, 0.14), (44, 0.16, 0.36), (76, 0.24, 0.12), (115, 0.12, 0.22)]:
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
        "p0_green": float(p["p0_b"]["start"]),
        "p1_2017": float(p["p1_a"]["start"]),
        "p1_drill": float(p["p1_b"]["start"]),
        "p1_900": float(p["p1_c"]["start"]),
        "p1_roots": float(p["p1_d"]["start"]),
        "p1_90ma": float(p["p1_e"]["start"]),
        "p2_rain": float(p["p2_c"]["start"]),
        "p2_12c": float(p["p2_d"]["start"]),
        "p2_night": float(p["p2_e"]["start"]),
        "p3_co2": float(p["p3_co2_a"]["start"]),
        "p3_drop": float(p["p3_co2_b"]["start"]),
        "p3_plate": float(p["p3_plate"]["start"]),
        "p3_drake": float(p["p3_drake"]["start"]),
        "p3_acc": float(p["p3_acc"]["start"]),
        "p4_iso": float(p["p4_a"]["start"]),
        "p4_freeze": float(p["p4_b"]["start"]),
    }


def build_antarctica_midi(a: dict, midi_path: str):
    """Polar Paleoclimate Cinematic Score in C Minor / Dorian."""
    m = MiniMidi()
    sec = a["sec"]
    total = a["total"]
    s0, e0 = sec[0]
    s1, e1 = sec[1]
    s2, e2 = sec[2]
    s3, e3 = sec[3]
    s4, e4 = sec[4]

    t_str = m.new_track(); m.program(t_str, 0, 48, 0.0); m.cc(t_str, 0, 91, 102, 0.0)
    t_cel = m.new_track(); m.program(t_cel, 1, 42, 0.0); m.cc(t_cel, 1, 10, 48, 0.0); m.cc(t_cel, 1, 91, 96, 0.0)
    t_bas = m.new_track(); m.program(t_bas, 2, 43, 0.0)
    t_ice = m.new_track(); m.program(t_ice, 3, 8, 0.0);  m.cc(t_ice, 3, 10, 78, 0.0); m.cc(t_ice, 3, 91, 118, 0.0)  # Celesta
    t_hrp = m.new_track(); m.program(t_hrp, 4, 46, 0.0); m.cc(t_hrp, 4, 10, 46, 0.0); m.cc(t_hrp, 4, 91, 108, 0.0)
    t_flt = m.new_track(); m.program(t_flt, 5, 73, 0.0); m.cc(t_flt, 5, 10, 62, 0.0); m.cc(t_flt, 5, 91, 112, 0.0)  # Concert Flute
    t_cho = m.new_track(); m.program(t_cho, 6, 52, 0.0); m.cc(t_cho, 6, 91, 118, 0.0)
    t_prc = m.new_track()
    m.program(t_prc, 7, 47, 0.0)  # Timpani
    m.program(t_prc, 8, 116, 0.0)  # Taiko / Seismic drum
    m.cc(t_prc, 7, 91, 96, 0.0); m.cc(t_prc, 8, 91, 92, 0.0)

    # Emotional chord arc in C Minor / Dorian synced to Antarctica's climate story!
    chords = [
        # BERKAS 00 (Ice -> Green Wonder): Cm9 -> Abmaj7
        (0.15, a["p0_green"] - 0.15, 36, [48, 55, 60, 63], 62, 72),
        (a["p0_green"], e0 - a["p0_green"], 32, [44, 51, 56, 60], 70, 76),
        # BERKAS 01 (2017 Pine Island Core Discovery): Cm -> Fm9 -> Gsus4 -> Abmaj7
        (s1, a["p1_drill"] - s1, 36, [48, 55, 60, 62], 66, 74),
        (a["p1_drill"], a["p1_roots"] - a["p1_drill"], 41, [53, 56, 60, 67], 68, 76),
        (a["p1_roots"], e1 - a["p1_roots"], 32, [44, 51, 55, 60], 74, 80),
        # BERKAS 02 (Cretaceous Rainforest 12°C -> 4-Month Polar Night): Ebmaj7 -> F6 (Dorian!) -> Cm9 (Polar Night!)
        (s2, a["p2_rain"] - s2, 39, [51, 58, 62, 67], 68, 74),
        (a["p2_rain"], a["p2_night"] - a["p2_rain"], 41, [53, 57, 60, 65], 72, 76),
        (a["p2_night"], e2 - a["p2_night"], 36, [48, 55, 58, 63], 62, 72),
        # BERKAS 03 (Why? -> 34 Ma CO2 Drop -> Tectonic Rift & Drake Passage!): Gm -> Fm -> Db/C Phrygian Tension!
        (s3, a["p3_co2"] - s3, 43, [55, 58, 62, 67], 60, 68),
        (a["p3_co2"], a["p3_plate"] - a["p3_co2"], 41, [53, 56, 60, 63], 70, 78),
        (a["p3_plate"], e3 - a["p3_plate"], 36, [48, 49, 55, 60], 84, 94),
        # BERKAS 04 (Thermal Isolation -> Deep Freeze Today): Abm -> Cm(add9) solemn tragic resolve!
        (s4, a["p4_freeze"] - s4, 32, [44, 51, 56, 63], 78, 86),
        (a["p4_freeze"], max(2.8, total - a["p4_freeze"] - 0.35), 36, [48, 55, 60, 62], 74, 84),
    ]
    for t0, dur, bass, notes, vs, vb in chords:
        if dur < 0.2:
            continue
        m.note(t_bas, 2, bass, vb, t0, dur)
        for p in notes:
            m.note(t_str, 0, p, vs, t0, dur)
        m.note(t_cel, 1, notes[0], min(90, vs + 6), t0 + 0.12, dur * 0.52)
        m.note(t_cel, 1, notes[-1] - 12, min(90, vs + 8), t0 + dur * 0.48, dur * 0.50)

    # Warm Concert Flute melody during Cretaceous Rainforest (Berkas 02 until Polar Night!)
    f0 = a["p2_rain"] - 0.2
    flute_notes = [
        (f0 + 0.1, 72, 1.3, 64), (f0 + 1.5, 74, 1.1, 62), (f0 + 2.7, 79, 1.8, 68),
        (f0 + 4.7, 77, 1.1, 60), (f0 + 5.9, 74, 1.6, 56),
    ]
    for ft, fp, fd, fv in flute_notes:
        if ft + fd < a["p2_night"] + 0.6:
            m.note(t_flt, 5, fp, fv, ft, fd)

    # Ethereal Choir Aahs on 90 Ma Discovery & Deep Freeze Finale!
    for t0, dur, notes, vel in [
        (a["p1_90ma"] - 0.1, max(2.0, e1 - a["p1_90ma"]), [60, 67, 72], 52),
        (a["p4_iso"], max(3.5, total - a["p4_iso"] - 0.7), [60, 63, 67, 72], 64),
    ]:
        for p in notes:
            m.note(t_cho, 6, p, vel, t0, dur)

    # Crystalline Celesta (Ice Shimmer in Berkas 00, Polar Night, & Finale Freeze!) + Harp pulse throughout
    dorian = [60, 62, 63, 67, 69, 70, 72, 74, 75, 79]
    pats = [
        [0, 2, 3, 6, 3, 2, 1, 3],
        [0, 3, 4, 6, 7, 6, 4, 3],
        [6, 3, 2, 0, 2, 3, 5, 3],
    ]
    tn = 0.45
    idx = 0
    while tn < total - 2.0:
        if not (a["p3_plate"] - 0.3 < tn < a["p3_plate"] + 1.1):
            in_ice = (tn < a["p0_green"]) or (a["p2_night"] <= tn < s3) or (tn >= a["p4_iso"])
            pid = 1 if (s2 <= tn < a["p2_night"]) else (2 if tn >= a["p3_plate"] else 0)
            np_ = dorian[pats[pid][idx % 8]]
            vh = 58 if idx % 4 == 0 else 42
            m.note(t_hrp, 4, np_, vh, tn, 1.15)
            if in_ice and idx % 2 == 0:
                m.note(t_ice, 3, np_ + 12, int(vh * 0.76), tn + 0.02, 1.35)
        idx += 1
        tn += 0.56

    # Investigative & Seismic Taiko Pulse on Berkas 01 (Drilling) & Berkas 03 Beat 2 (Tectonic Rift + ACC!)
    tb = a["p1_drill"]
    bi = 0
    while tb < s4 - 0.3:
        in_drill = (a["p1_drill"] <= tb < e1 - 0.4)
        in_rift = (a["p3_plate"] <= tb < e3 - 0.3)
        if in_drill or in_rift:
            acc = (bi % 4 == 0)
            vel = (92 if acc else 58) if in_rift else (58 if acc else 34)
            m.note(t_prc, 8, 36 if acc else 43, vel, tb, 0.32)
            if acc and in_rift:
                m.note(t_prc, 8, 36, 78, tb + 0.18, 0.25)
        bi += 1
        tb += 0.50

    # Orchestral Timpani + Cymbal Swells on Key Narrative Beats
    for th, vh in [
        (0.15, 80), (s1 - 0.04, 84), (a["p1_90ma"], 88), (s2 - 0.04, 78),
        (a["p3_co2"], 84), (a["p3_plate"], 110), (a["p3_drake"], 114),
        (a["p4_iso"], 90), (a["p4_freeze"], 102),
    ]:
        m.note(t_prc, 7, 36, vh, max(0.0, th), 1.8)
        m.note(t_prc, 8, 36, min(118, vh + 4), max(0.0, th), 1.2)
        m.note(t_prc, 9, 49, int(vh * 0.46), max(0.0, th), 2.0)

    m.save(midi_path)


def render_fluidsynth_score(a: dict, tmp_dir: str, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    total = a["total"]
    sf2 = next((p for p in SF2_CANDIDATES if os.path.exists(p)), None)
    if not sf2:
        raise FileNotFoundError(f"SoundFont missing: {SF2_CANDIDATES}")
    midi_path = os.path.join(tmp_dir, "antartika.mid")
    wav_path = os.path.join(tmp_dir, "antartika_raw.wav")
    build_antarctica_midi(a, midi_path)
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
    fade_io = smoothstep(0.0, 1.1, t) * (1.0 - smoothstep(total - 2.2, total - 0.1, t))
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


def generate_polar_ambience(a: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Polar wind -> subsea drilling hum -> Cretaceous misty rainforest -> Circumpolar ocean roar -> glacial freeze."""
    total = a["total"]
    s1, e1 = a["sec"][1]
    s2, e2 = a["sec"][2]
    n = int(math.ceil(total * SR))
    t = np.arange(n, dtype=np.float64) / SR
    n1, n2 = rng.standard_normal(n), rng.standard_normal(n)

    # Polar wind (Berkas 00 cold intro & Berkas 03-04 Drake/Freeze!)
    wind_zone = (1.0 - smoothstep(a["p0_green"] - 0.3, a["p0_green"] + 1.2, t)) + smoothstep(a["p3_acc"] - 0.6, a["p3_acc"] + 0.8, t)
    wind_zone = np.clip(wind_zone, 0.0, 1.0)
    wL = norm_peak(bandpass(n1, 180.0, 1100.0, order=3)) * (0.55 + 0.45 * np.sin(2.0 * np.pi * 0.19 * t))
    wR = norm_peak(bandpass(n2, 200.0, 1180.0, order=3)) * (0.55 + 0.45 * np.sin(2.0 * np.pi * 0.17 * t + 1.3))

    # Subsea hydrophone & icy ocean swell (Berkas 01 Pine Island drilling)
    sea_zone = smoothstep(s1 - 0.3, s1 + 1.0, t) * (1.0 - smoothstep(e1 - 0.6, e1 + 0.6, t))
    seaL = norm_peak(bandpass(n1, 55.0, 290.0, order=2))
    seaR = norm_peak(bandpass(n2, 60.0, 310.0, order=2))

    # Cretaceous temperate rainforest mist & gentle rain (Berkas 02 until Polar Night!)
    rain_zone = smoothstep(s2 - 0.3, s2 + 1.0, t) * (1.0 - smoothstep(a["p2_night"] - 0.5, a["p2_night"] + 0.8, t))
    rainL = norm_peak(bandpass(n1, 900.0, 5200.0, order=2)) * (0.65 + 0.35 * np.sin(2.0 * np.pi * 0.24 * t))
    rainR = norm_peak(bandpass(n2, 950.0, 5400.0, order=2)) * (0.65 + 0.35 * np.sin(2.0 * np.pi * 0.27 * t + 1.6))

    roomL = norm_peak(lowpass(n1, 175.0, order=2)) * 0.022
    roomR = norm_peak(lowpass(n2, 180.0, order=2)) * 0.022

    fade_io = smoothstep(0.0, 1.0, t) * (1.0 - smoothstep(total - 1.8, total, t))
    aL = (roomL + wL * 0.056 * wind_zone + seaL * 0.044 * sea_zone + rainL * 0.032 * rain_zone) * fade_io
    aR = (roomR + wR * 0.056 * wind_zone + seaR * 0.044 * sea_zone + rainR * 0.032 * rain_zone) * fade_io
    return aL, aR


def generate_polar_sfx(a: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Crystalline ice chimes, hydrophone sonar pings, tectonic rift crack, cold vortex whoosh, glacial freeze."""
    total = a["total"]
    sec = a["sec"]
    n = int(math.ceil(total * SR))
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)

    def add_ice_chime(t0: float, f0: float = 1046.5, gain: float = 0.20, pan: float = 0.0):
        dur = 2.6
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.010, tt) * np.exp(-tt * 1.65)
        sig = (
            0.55 * np.sin(2.0 * np.pi * f0 * tt)
            + 0.28 * np.sin(2.0 * np.pi * (f0 * 2.0) * tt) * np.exp(-tt * 1.1)
            + 0.14 * np.sin(2.0 * np.pi * (f0 * 3.01) * tt) * np.exp(-tt * 2.2)
        ) * env
        add_stereo(L, R, norm_peak(sig), t0, gain=gain, pan=pan)

    def add_sonar_ping(t0: float, f0: float = 1320.0, gain: float = 0.14, pan: float = -0.2):
        dur = 1.4
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        sig = np.sin(2.0 * np.pi * f0 * tt) * smoothstep(0.0, 0.008, tt) * np.exp(-tt * 3.2)
        add_stereo(L, R, sig, t0, gain=gain, pan=pan)

    def add_whoosh(t0: float, dur: float = 0.65, gain: float = 0.26, pan_dir: float = 1.0, lo: float = 180.0, hi: float = 2800.0):
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = np.sin(math.pi * np.clip(tt / dur, 0.0, 1.0)) ** 1.5
        sig = norm_peak(bandpass(rng.standard_normal(nt), lo, hi, order=2)) * env
        pan_c = np.linspace(-0.45 * pan_dir, 0.45 * pan_dir, nt)
        ang = (pan_c + 1.0) * (math.pi * 0.25)
        i0 = int(round(t0 * SR))
        s0, d0 = max(0, -i0), max(0, i0)
        length = min(nt - s0, len(L) - d0)
        if length > 0:
            L[d0 : d0 + length] += sig[s0 : s0 + length] * np.cos(ang[s0 : s0 + length]) * gain
            R[d0 : d0 + length] += sig[s0 : s0 + length] * np.sin(ang[s0 : s0 + length]) * gain

    def add_tectonic_rift(t0: float, gain: float = 0.56):
        """Deep continental plate separation sub-boom + crustal fracture crackle."""
        dur = 2.4
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        sub = np.sin(2.0 * np.pi * 42.0 * tt * np.exp(-tt * 0.9)) * np.exp(-tt * 1.4) * 0.92
        rumble = norm_peak(lowpass(rng.standard_normal(nt), 140.0, order=3)) * np.exp(-tt * 2.0) * 0.78
        crack = norm_peak(bandpass(rng.standard_normal(nt), 450.0, 3200.0, order=2)) * np.exp(-tt * 12.0) * 0.42
        add_stereo(L, R, np.tanh((sub + rumble + crack) * 1.35) * smoothstep(0.0, 0.015, tt), t0, gain=gain, pan=0.0)

    def add_freeze_crystallize(t0: float, gain: float = 0.44):
        """Glacial deep-freeze crystalline ice crackle + cold sub impact."""
        dur = 2.2
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        sub = np.sin(2.0 * np.pi * 54.0 * tt * np.exp(-tt * 1.5)) * np.exp(-tt * 2.2) * 0.72
        shimmer = norm_peak(bandpass(rng.standard_normal(nt), 2400.0, 8200.0, order=2)) * smoothstep(0.0, 0.25, tt) * np.exp(-tt * 1.8) * 0.52
        crackle = (np.sin(2.0 * np.pi * 2093.0 * tt) * 0.3 + np.sin(2.0 * np.pi * 2637.0 * tt) * 0.22) * np.exp(-tt * 3.5)
        add_stereo(L, R, norm_peak(sub + shimmer + crackle), t0, gain=gain, pan=0.0)

    def add_stamp_thump(t0: float, gain: float = 0.38):
        nt = int(0.30 * SR)
        tt = np.arange(nt) / SR
        thud = np.sin(2.0 * np.pi * 88.0 * tt * np.exp(-tt * 7.0)) * np.exp(-tt * 16.0)
        snap = norm_peak(bandpass(rng.standard_normal(nt), 900.0, 3800.0, order=2)) * np.exp(-tt * 55.0) * 0.45
        add_stereo(L, R, thud * 0.80 + snap * 0.40, t0, gain=gain, pan=0.0)

    def add_tick(t0: float, freq: float = 1760.0, gain: float = 0.09, pan: float = 0.2):
        nt = int(0.08 * SR)
        tt = np.arange(nt) / SR
        sig = np.sin(2.0 * np.pi * freq * tt) * smoothstep(0.0, 0.004, tt) * np.exp(-tt * 46.0)
        add_stereo(L, R, sig, t0, gain=gain, pan=pan)

    # 1. Crystalline ice chimes & sonar pings synced 1:1 to phrases!
    add_ice_chime(0.25, f0=1046.5, gain=0.18, pan=0.0)
    add_ice_chime(a["p0_green"], f0=659.25, gain=0.18, pan=0.15)
    add_sonar_ping(a["p1_drill"] + 0.15, f0=1320.0, gain=0.14, pan=-0.2)
    add_sonar_ping(a["p1_900"], f0=1174.6, gain=0.12, pan=0.2)
    add_ice_chime(a["p1_90ma"], f0=783.99, gain=0.20, pan=0.0)
    add_ice_chime(a["p2_night"], f0=523.25, gain=0.18, pan=-0.15)

    # 2. Transition whooshes between all 5 Berkas
    for idx, b in enumerate([1, 2, 3, 4]):
        add_whoosh(max(0.0, sec[b][0] - 0.48), dur=0.62, gain=0.25, pan_dir=1.0 if idx % 2 == 0 else -1.0)

    # 3. 34 Ma CO2 Drop + Tectonic Plate Separation + Drake Passage Circumpolar Current!
    add_whoosh(a["p3_drop"], dur=0.80, gain=0.28, pan_dir=-1.0, lo=110.0, hi=900.0)
    add_tectonic_rift(a["p3_plate"] + 0.20, gain=0.52)
    add_whoosh(a["p3_acc"], dur=1.40, gain=0.34, pan_dir=1.0, lo=240.0, hi=3600.0)

    # 4. Deep Freeze Finale Crystallizer!
    add_freeze_crystallize(a["p4_freeze"], gain=0.46)

    # 5. Archival Stamp Thumps locked 1:1 (2017, 12°C / 90 JUTA TAHUN, 34 JUTA TAHUN, MEMBEKU)
    for ts in [a["p1_2017"] + 1.4, a["p2_12c"] + 0.1, a["p3_drake"], a["p4_freeze"] + 0.15]:
        add_stamp_thump(ts, gain=0.36)

    # 6. Subtle scientific telemetry ticks
    for tt_ in [a["p1_roots"], a["p2_rain"], a["p3_co2"], a["p4_iso"]]:
        add_tick(tt_)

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
    print(f"Building Antartika Polar Paleoclimate Master Audio ({total:.2f}s @ {SR}Hz stereo, Voice={cues_data['voice']})...")

    tmp_dir = os.path.join(base_dir, ".tmp_vo_cloud")
    os.makedirs(tmp_dir, exist_ok=True)
    rng = np.random.default_rng(20179034)

    vo = load_vo_cues(base_dir, cues_data)
    n = len(vo)

    sq = vo * vo
    rms = np.sqrt(np.convolve(sq, np.ones(int(0.075 * SR)) / int(0.075 * SR), mode="same"))
    speech_env = np.convolve(np.clip(rms / 0.040, 0.0, 1.0), np.ones(int(0.45 * SR)) / int(0.45 * SR), mode="same")
    speech_env = np.clip(speech_env * 1.50, 0.0, 1.0)
    music_duck = 1.0 - 0.58 * speech_env

    musL, musR = render_fluidsynth_score(anchors, tmp_dir, rng)
    ambL, ambR = generate_polar_ambience(anchors, rng)
    sfxL, sfxR = generate_polar_sfx(anchors, rng)

    musL, musR = musL[:n], musR[:n]
    ambL, ambR = ambL[:n], ambR[:n]
    sfxL, sfxR = sfxL[:n], sfxR[:n]

    mixL = vo * 0.96 + musL * music_duck * 0.56 + ambL * (1.0 - 0.25 * speech_env) + sfxL * 0.78
    mixR = vo * 0.96 + musR * music_duck * 0.56 + ambR * (1.0 - 0.25 * speech_env) + sfxR * 0.78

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
        rf.write(f"Antartika Polar Paleoclimate Master Audio: {total:.2f}s\n")
        rf.write(f"Voice: {cues_data.get('provider')} — {cues_data['voice']} ({cues_data.get('style_file')})\n")
        rf.write("Orchestral Score: FluidSynth (FluidR3_GM) — C Minor / Dorian: Strings, Solo Cello, Contrabass, Celesta (ice shimmer), Harp, Concert Flute (Cretaceous rainforest), Choir Aahs, Timpani & Seismic Taiko (34 Ma tectonic rift) + 2.4s Hall Reverb\n")
        rf.write("Foley & Ambience: Polar Wind, Subsea Drilling Hydrophone, Cretaceous Misty Rainforest, Tectonic Plate Rift Crack, Circumpolar Vortex Current, Glacial Deep-Freeze Crystallizer\n\n")
        rf.write(res.stderr[-1500:])
    print(f"Master audio ready: {final_wav}")


if __name__ == "__main__":
    asyncio.run(main())
