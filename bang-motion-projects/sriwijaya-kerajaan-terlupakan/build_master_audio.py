#!/usr/bin/env python3
"""Master Nusantara Maritime Historical Documentary Audio Engine
for 'Sriwijaya, Kerajaan Raksasa yang Dilupakan' (81.12s @ 48kHz stereo).

Layers:
  1. Indonesian Documentary VO (Google AI Studio Gemini TTS — Gacrux, default
     close-mic documentary style) pinned to cues.json.
  2. FluidSynth (FluidR3_GM) Nusantara-Maritime Cinematic Score in D Minor / Pelog:
     String Ensemble, Solo Cello, Contrabass, Bronze Metallophone/Marimba,
     Shakuhachi Flute (Yijing 671 M), Orchestral Harp, Choir Aahs, Timpani &
     Taiko War Drums (Chola Naval Raid 1025 M) + 2.4s Hall Convolution Reverb.
  3. Dynamic Scene-Synced Historical Ambience (Malacca Sea Breeze -> Musi River
     Monastery Twilight -> Coastal Storm/Naval Tension -> Archive Room Tone).
  4. Precision Historical Foley SFX (Bronze Temple/Maritime Gong, Parchment
     Transition Whooshes, Chola Naval Drum/Impact Boom, Archival Stamp Thumps,
     Cartographic Pin Ticks).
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
    irL = lowpass(rng.standard_normal(ir_len) * decay, 4200.0, order=2)
    irR = lowpass(rng.standard_normal(ir_len) * decay, 4200.0, order=2)
    for ms, gL, gR in [(22, 0.38, 0.14), (45, 0.16, 0.36), (78, 0.24, 0.12), (118, 0.12, 0.22)]:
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
    by_id = {c["id"]: c for c in cues_data["cues"]}
    p_by_id = {p["id"]: p for p in cues_data.get("phrases", [])}
    t_chola = float(by_id["b3_chola"]["start"])
    t_chola_strike = float(p_by_id["p3_c2"]["start"]) if "p3_c2" in p_by_id else (t_chola + 2.15)
    t_chola_1025 = float(p_by_id["p3_c3"]["start"]) if "p3_c3" in p_by_id else (t_chola + 4.90)
    t_yijing_671 = float(p_by_id["p2_b"]["start"]) if "p2_b" in p_by_id else (sec[2][0] + 2.15)
    t_proof = float(p_by_id["p4_c"]["start"]) if "p4_c" in p_by_id else (
        float(by_id["b4_coedes"]["start"]) + float(by_id["b4_coedes"]["speech_dur"]) * 0.45
    )
    t_nyata = float(p_by_id["p4_e"]["start"]) + 0.95 if "p4_e" in p_by_id else (t_proof + 6.5)
    return {
        "total": float(cues_data["total_duration"]),
        "sec": sec,
        "chola": t_chola,
        "chola_strike": t_chola_strike,
        "chola_1025": t_chola_1025,
        "yijing_671": t_yijing_671,
        "coedes_proof": t_proof,
        "nyata": t_nyata,
    }


def build_sriwijaya_midi(anchors: dict, midi_path: str):
    """Nusantara Maritime Historical Documentary Score in D Minor / Pelog."""
    m = MiniMidi()
    sec = anchors["sec"]
    total = anchors["total"]
    s0, e0 = sec[0]
    s1, e1 = sec[1]
    s2, e2 = sec[2]
    s3, e3 = sec[3]
    s4, e4 = sec[4]
    t_chola = anchors["chola"]
    t_proof = anchors["coedes_proof"]

    # Ch 0: String Ensemble 1
    t_str = m.new_track()
    m.program(t_str, 0, 48, 0.0)
    m.cc(t_str, 0, 91, 98, 0.0)

    # Ch 1: Solo Cello (noble historical voice)
    t_cel = m.new_track()
    m.program(t_cel, 1, 42, 0.0)
    m.cc(t_cel, 1, 10, 48, 0.0)
    m.cc(t_cel, 1, 91, 94, 0.0)

    # Ch 2: Contrabass
    t_bas = m.new_track()
    m.program(t_bas, 2, 43, 0.0)

    # Ch 3: Bronze Metallophone / Vibraphone (evocative Nusantara bronze shimmer!)
    t_gam = m.new_track()
    m.program(t_gam, 3, 11, 0.0)
    m.cc(t_gam, 3, 10, 82, 0.0)
    m.cc(t_gam, 3, 91, 114, 0.0)

    # Ch 4: Orchestral Harp / Koto-like plucked resonance
    t_hrp = m.new_track()
    m.program(t_hrp, 4, 46, 0.0)
    m.cc(t_hrp, 4, 10, 44, 0.0)
    m.cc(t_hrp, 4, 91, 104, 0.0)

    # Ch 5: Shakuhachi / Bamboo Flute (Yijing 671 M Buddhist Palembang!)
    t_flt = m.new_track()
    m.program(t_flt, 5, 77, 0.0)
    m.cc(t_flt, 5, 10, 62, 0.0)
    m.cc(t_flt, 5, 91, 112, 0.0)

    # Ch 6: Choir Aahs (grand proof reveal 1918)
    t_cho = m.new_track()
    m.program(t_cho, 6, 52, 0.0)
    m.cc(t_cho, 6, 91, 116, 0.0)

    # Ch 7: Timpani + Ch 8: Taiko War Drums + Ch 9: Percussion
    t_prc = m.new_track()
    m.program(t_prc, 7, 47, 0.0)
    m.program(t_prc, 8, 116, 0.0)
    m.cc(t_prc, 7, 91, 92, 0.0)
    m.cc(t_prc, 8, 91, 88, 0.0)

    # Harmonic progression in D Minor / Pelog synced to all 5 Berkas!
    chords = [
        # BERKAS 00 (0 -> 11.73): Forgotten Maritime Empire (Dm9 -> Bbmaj7)
        (0.2, (e0 - 0.2) * 0.55, 38, [50, 57, 62, 65], 64, 74),
        (0.2 + (e0 - 0.2) * 0.55, (e0 - 0.2) * 0.45, 34, [46, 53, 57, 62], 68, 76),
        # BERKAS 01 (11.73 -> 23.30): Malacca Strait Maritime Power (Dm -> C -> Bb -> A7sus4)
        (s1, (e1 - s1) * 0.50, 38, [50, 57, 62, 69], 72, 82),
        (s1 + (e1 - s1) * 0.50, (e1 - s1) * 0.50, 36, [48, 55, 60, 64], 70, 78),
        # BERKAS 02 (23.30 -> 42.24): Yijing & 1.000 Monks in Palembang (Bbmaj7 -> C6 -> Dm9)
        (s2, (e2 - s2) * 0.34, 34, [46, 53, 57, 62], 64, 72),
        (s2 + (e2 - s2) * 0.34, (e2 - s2) * 0.33, 36, [48, 55, 60, 62], 66, 72),
        (s2 + (e2 - s2) * 0.67, (e2 - s2) * 0.33, 38, [50, 57, 62, 64], 68, 74),
        # BERKAS 03 (42.24 -> 60.54): Wooden Decay (Gm9) -> CHOLA 1025 RAID (D Phrygian Tension!)
        (s3, max(2.0, t_chola - s3), 43, [55, 58, 62, 69], 66, 74),
        (t_chola, max(2.5, e3 - t_chola), 38, [50, 51, 57, 62], 84, 94),
        # BERKAS 04 (60.54 -> 81.12): Disconnected Archives (Bb) -> Cœdès 1918 Grand Proof (D Major/Open 5th!)
        (s4, max(2.5, t_proof - s4), 34, [46, 53, 57, 62], 68, 74),
        (t_proof, max(3.5, total - t_proof - 0.4), 38, [50, 57, 62, 69], 78, 84),
    ]
    for t0, dur, bass, notes, vs, vb in chords:
        m.note(t_bas, 2, bass, vb, t0, dur)
        for p in notes:
            m.note(t_str, 0, p, vs, t0, dur)
        m.note(t_cel, 1, notes[0], min(90, vs + 6), t0 + 0.15, dur * 0.55)
        m.note(t_cel, 1, notes[-1] - 12, min(90, vs + 8), t0 + dur * 0.50, dur * 0.50)

    # Haunting Shakuhachi / Bamboo Flute solo during Berkas 02 (Yijing 671 M!)
    flute_phrases = [
        (s2 + 1.0, 69, 2.2, 66), (s2 + 3.4, 72, 1.8, 62), (s2 + 5.4, 74, 2.6, 68),
        (s2 + 8.6, 72, 1.5, 60), (s2 + 10.2, 69, 2.8, 64), (s2 + 13.6, 65, 2.0, 58),
        (s2 + 15.8, 69, 2.6, 62),
    ]
    for ft, fp, fd, fv in flute_phrases:
        if ft + fd < e2:
            m.note(t_flt, 5, fp, fv, ft, fd)

    # Ethereal Choir Aahs on Berkas 02 climax & George Cœdès 1918 Grand Proof!
    for t0, dur, notes, vel in [
        (s2 + 8.5, max(2.0, e2 - s2 - 9.0), [62, 69, 74], 48),
        (t_proof + 0.2, max(3.0, total - t_proof - 1.2), [62, 69, 74], 62),
    ]:
        for p in notes:
            m.note(t_cho, 6, p, vel, t0, dur)

    # Nusantara Pelog-Inflected Bronze Metallophone & Harp Pulse (D, E, F, A, Bb, C, D)
    pelog = [62, 64, 65, 69, 70, 72, 74, 76, 77, 81]
    pats = [
        [0, 3, 2, 6, 3, 2, 1, 3],
        [0, 2, 3, 4, 6, 4, 3, 2],
        [6, 4, 3, 1, 0, 1, 3, 4],
    ]
    tn = 0.85
    idx = 0
    while tn < total - 2.6:
        if not (t_chola - 0.5 < tn < t_chola + 1.4):
            pid = 2 if (t_chola <= tn < e3) else (idx // 16) % 2
            np_ = pelog[pats[pid][idx % 8]]
            vh = 60 if idx % 4 == 0 else 44
            m.note(t_hrp, 4, np_, vh, tn, 1.30)
            if idx % 3 == 0:
                m.note(t_gam, 3, np_ + 12 if idx % 6 == 0 else np_, int(vh * 0.72), tn + 0.03, 1.65)
        idx += 1
        tn += 0.60

    # Driving Maritime Taiko Pulse on Berkas 01 (Fleet Dominance) & Berkas 03 Beat 2 (Chola 1025 Invasion!)
    tb = s1 + 0.1
    bi = 0
    while tb < e3:
        in_trade = (s1 <= tb < e1 - 0.4)
        in_chola = (t_chola <= tb < e3 - 0.4)
        if in_trade or in_chola:
            acc = (bi % 4 == 0)
            vel = (88 if acc else 56) if in_chola else (68 if acc else 40)
            m.note(t_prc, 8, 36 if acc else 43, vel, tb, 0.35)
            if acc and in_chola:
                m.note(t_prc, 8, 36, 74, tb + 0.20, 0.25)
        bi += 1
        tb += 0.54

    # Orchestral Timpani + Cymbal Accents on Major Section Reveals & 1025 Chola Raid
    for th, vh in [
        (0.15, 86), (s1 - 0.05, 88), (s2 - 0.05, 80), (s3 - 0.05, 82),
        (t_chola - 0.04, 114), (s4 - 0.05, 84), (t_proof - 0.05, 98),
    ]:
        m.note(t_prc, 7, 38, vh, max(0.0, th), 1.9)
        m.note(t_prc, 8, 36, min(118, vh + 4), max(0.0, th), 1.3)
        m.note(t_prc, 9, 49, int(vh * 0.48), max(0.0, th), 2.2)

    m.save(midi_path)


def render_fluidsynth_score(anchors: dict, tmp_dir: str, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    total = anchors["total"]
    sf2 = next((p for p in SF2_CANDIDATES if os.path.exists(p)), None)
    if not sf2:
        raise FileNotFoundError(f"SoundFont missing: {SF2_CANDIDATES}")
    midi_path = os.path.join(tmp_dir, "sriwijaya.mid")
    wav_path = os.path.join(tmp_dir, "sriwijaya_raw.wav")
    build_sriwijaya_midi(anchors, midi_path)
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
    fade_io = smoothstep(0.0, 1.4, t) * (1.0 - smoothstep(total - 2.6, total - 0.1, t))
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


def generate_historical_ambience(anchors: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Tropical Malacca sea breeze, twilight Musi River ambience, and Chola storm tension."""
    total = anchors["total"]
    s1, e1 = anchors["sec"][1]
    s2, e2 = anchors["sec"][2]
    s3, e3 = anchors["sec"][3]
    t_chola = anchors["chola"]

    n = int(math.ceil(total * SR))
    t = np.arange(n, dtype=np.float64) / SR
    n1, n2 = rng.standard_normal(n), rng.standard_normal(n)

    # Gentle rolling Malacca Strait maritime surf (Berkas 00 + 01)
    sea_zone = 1.0 - smoothstep(e1 - 0.5, e1 + 1.5, t)
    surfL = norm_peak(bandpass(n1, 140.0, 820.0, order=2)) * (0.55 + 0.45 * np.sin(2.0 * np.pi * 0.16 * t))
    surfR = norm_peak(bandpass(n2, 160.0, 860.0, order=2)) * (0.55 + 0.45 * np.sin(2.0 * np.pi * 0.15 * t + 1.2))

    # Calm twilight Musi River lap (Berkas 02 Yijing)
    river_zone = smoothstep(s2 - 0.4, s2 + 1.4, t) * (1.0 - smoothstep(e2 - 0.8, e2 + 0.8, t))
    rivL = norm_peak(bandpass(n1, 220.0, 1250.0, order=2)) * (0.65 + 0.35 * np.sin(2.0 * np.pi * 0.28 * t + 0.5))
    rivR = norm_peak(bandpass(n2, 240.0, 1300.0, order=2)) * (0.65 + 0.35 * np.sin(2.0 * np.pi * 0.31 * t + 1.9))

    # Naval storm wind & low pressure rumble on Chola 1025 Invasion!
    raid_zone = smoothstep(t_chola - 0.6, t_chola + 0.8, t) * (1.0 - smoothstep(e3 - 0.6, e3 + 0.8, t))
    stormL = norm_peak(bandpass(n1, 50.0, 260.0, order=3))
    stormR = norm_peak(bandpass(n2, 55.0, 280.0, order=3))

    # Subtle warm room tone throughout
    roomL = norm_peak(lowpass(n1, 180.0, order=2)) * 0.024
    roomR = norm_peak(lowpass(n2, 185.0, order=2)) * 0.024

    fade_io = smoothstep(0.0, 1.2, t) * (1.0 - smoothstep(total - 2.2, total, t))
    aL = (roomL + surfL * 0.050 * sea_zone + rivL * 0.036 * river_zone + stormL * 0.072 * raid_zone) * fade_io
    aR = (roomR + surfR * 0.050 * sea_zone + rivR * 0.036 * river_zone + stormR * 0.072 * raid_zone) * fade_io
    return aL, aR


def generate_historical_sfx(anchors: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Authentic bronze Nusantara gongs, parchment rustles, naval impacts, and stamp thumps."""
    total = anchors["total"]
    sec = anchors["sec"]
    t_chola = anchors["chola"]
    t_proof = anchors["coedes_proof"]

    n = int(math.ceil(total * SR))
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)

    def add_bronze_gong(t0: float, f0: float = 146.83, gain: float = 0.24, pan: float = 0.0):
        """Warm Nusantara bronze gong / temple bell resonance."""
        dur = 3.4
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.014, tt) * np.exp(-tt * 1.15)
        shimmer = 1.0 + 0.08 * np.sin(2.0 * np.pi * 4.2 * tt)
        sig = (
            0.55 * np.sin(2.0 * np.pi * f0 * tt) * shimmer
            + 0.26 * np.sin(2.0 * np.pi * (f0 * 2.01) * tt) * np.exp(-tt * 0.6)
            + 0.14 * np.sin(2.0 * np.pi * (f0 * 2.98) * tt) * np.exp(-tt * 1.4)
            + 0.08 * np.sin(2.0 * np.pi * (f0 * 4.42) * tt) * np.exp(-tt * 2.4)
        ) * env
        add_stereo(L, R, norm_peak(sig), t0, gain=gain, pan=pan)

    def add_parchment_whoosh(t0: float, gain: float = 0.24, pan_dir: float = 1.0):
        dur = 0.72
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = np.sin(math.pi * np.clip(tt / dur, 0.0, 1.0)) ** 1.5
        sig = (
            norm_peak(bandpass(rng.standard_normal(nt), 160.0, 720.0, order=2)) * 0.60
            + norm_peak(bandpass(rng.standard_normal(nt), 1400.0, 4800.0, order=2)) * 0.40
        ) * env
        pan_c = np.linspace(-0.42 * pan_dir, 0.42 * pan_dir, nt)
        ang = (pan_c + 1.0) * (math.pi * 0.25)
        i0 = int(round(t0 * SR))
        s0, d0 = max(0, -i0), max(0, i0)
        length = min(nt - s0, len(L) - d0)
        if length > 0:
            L[d0 : d0 + length] += sig[s0 : s0 + length] * np.cos(ang[s0 : s0 + length]) * gain
            R[d0 : d0 + length] += sig[s0 : s0 + length] * np.sin(ang[s0 : s0 + length]) * gain

    def add_naval_impact(t0: float, gain: float = 0.56):
        """Heavy Chola 1025 naval strike boom + timber splinter crack."""
        dur = 1.8
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        sub = np.sin(2.0 * np.pi * 48.0 * tt * np.exp(-tt * 1.4)) * np.exp(-tt * 2.1) * 0.90
        timber = norm_peak(bandpass(rng.standard_normal(nt), 350.0, 2400.0, order=2)) * np.exp(-tt * 16.0) * 0.55
        boom = norm_peak(lowpass(rng.standard_normal(nt), 200.0, order=2)) * np.exp(-tt * 5.2) * 0.75
        add_stereo(L, R, np.tanh((sub + timber + boom) * 1.35) * smoothstep(0.0, 0.010, tt), t0, gain=gain, pan=0.0)

    def add_stamp_thump(t0: float, gain: float = 0.38):
        nt = int(0.30 * SR)
        tt = np.arange(nt) / SR
        thud = np.sin(2.0 * np.pi * 88.0 * tt * np.exp(-tt * 7.0)) * np.exp(-tt * 16.0)
        snap = norm_peak(bandpass(rng.standard_normal(nt), 900.0, 3800.0, order=2)) * np.exp(-tt * 55.0) * 0.45
        add_stereo(L, R, thud * 0.80 + snap * 0.40, t0, gain=gain, pan=0.0)

    def add_map_tick(t0: float, freq: float = 1650.0, gain: float = 0.09, pan: float = 0.2):
        nt = int(0.08 * SR)
        tt = np.arange(nt) / SR
        sig = np.sin(2.0 * np.pi * freq * tt) * smoothstep(0.0, 0.004, tt) * np.exp(-tt * 46.0)
        add_stereo(L, R, sig, t0, gain=gain, pan=pan)

    # 1. Nusantara Bronze Gongs on grand chapter openings & Cœdès 1918 proof!
    for tg, fr, gn, pn in [
        (0.20, 146.83, 0.24, 0.0),
        (sec[1][0] + 0.08, 174.61, 0.22, -0.15),
        (sec[2][0] + 0.15, 220.00, 0.22, 0.18),
        (t_proof, 146.83, 0.28, 0.0),
        (anchors["nyata"], 293.66, 0.26, 0.0),
    ]:
        add_bronze_gong(tg, f0=fr, gain=gn, pan=pn)

    # 2. Parchment transition whooshes between all 5 Berkas
    for idx, b in enumerate([1, 2, 3, 4]):
        add_parchment_whoosh(max(0.0, sec[b][0] - 0.52), gain=0.26, pan_dir=1.0 if idx % 2 == 0 else -1.0)

    # 3. Chola 1025 M Naval Raid Strike Impact (synced right to "setelah digempur armada Chola"!)
    add_parchment_whoosh(t_chola - 0.30, gain=0.30, pan_dir=-1.0)
    add_naval_impact(anchors["chola_strike"], gain=0.54)

    # 4. Archival Stamp Thumps locked 1:1 to spoken timestamps (671 M, 1025 M, TERBUKTI NYATA)
    for ts in [anchors["yijing_671"] + 0.08, anchors["chola_1025"], anchors["nyata"]]:
        add_stamp_thump(ts, gain=0.38)

    # 5. Subtle cartographic & evidence-thread lock ticks
    for tt_ in [
        2.58, 7.95, sec[1][0] + 3.24, sec[1][0] + 5.72,
        sec[2][0] + 7.05, sec[3][0] + 2.10, sec[3][0] + 4.18,
        sec[4][0] + 1.0, sec[4][0] + 2.0, sec[4][0] + 3.0, t_proof + 4.0,
    ]:
        add_map_tick(tt_)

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
    print(f"Building Sriwijaya Maritime Historical Master Audio ({total:.2f}s @ {SR}Hz stereo, Voice={cues_data['voice']})...")

    tmp_dir = os.path.join(base_dir, ".tmp_vo_cloud")
    os.makedirs(tmp_dir, exist_ok=True)
    rng = np.random.default_rng(6821918)

    vo = load_vo_cues(base_dir, cues_data)
    n = len(vo)

    sq = vo * vo
    rms = np.sqrt(np.convolve(sq, np.ones(int(0.075 * SR)) / int(0.075 * SR), mode="same"))
    speech_env = np.convolve(np.clip(rms / 0.040, 0.0, 1.0), np.ones(int(0.48 * SR)) / int(0.48 * SR), mode="same")
    speech_env = np.clip(speech_env * 1.50, 0.0, 1.0)
    music_duck = 1.0 - 0.58 * speech_env

    musL, musR = render_fluidsynth_score(anchors, tmp_dir, rng)
    ambL, ambR = generate_historical_ambience(anchors, rng)
    sfxL, sfxR = generate_historical_sfx(anchors, rng)

    musL, musR = musL[:n], musR[:n]
    ambL, ambR = ambL[:n], ambR[:n]
    sfxL, sfxR = sfxL[:n], sfxR[:n]

    mixL = vo * 0.96 + musL * music_duck * 0.58 + ambL * (1.0 - 0.25 * speech_env) + sfxL * 0.78
    mixR = vo * 0.96 + musR * music_duck * 0.58 + ambR * (1.0 - 0.25 * speech_env) + sfxR * 0.78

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
        rf.write(f"Sriwijaya Maritime Historical Master Audio: {total:.2f}s\n")
        rf.write(f"Voice: {cues_data.get('provider')} — {cues_data['voice']} ({cues_data.get('style_file')})\n")
        rf.write("Orchestral Score: FluidSynth (FluidR3_GM) — D Minor / Pelog: Strings, Solo Cello, Contrabass, Bronze Metallophone, Shakuhachi Flute (Yijing 671 M), Harp, Choir Aahs, Timpani & Taiko (Chola 1025 M) + 2.4s Hall Reverb\n")
        rf.write("Foley & Ambience: Malacca Sea Surf, Musi River Twilight, Chola Naval Storm & Strike Impact, Bronze Nusantara Gongs, Parchment Whooshes, Stamp Thumps\n\n")
        rf.write(res.stderr[-1500:])
    print(f"Master audio ready: {final_wav}")


if __name__ == "__main__":
    asyncio.run(main())
