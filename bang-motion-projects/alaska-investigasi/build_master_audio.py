#!/usr/bin/env python3
"""Master Dark Investigative Documentary Audio Engine (Vox / Johnny Harris / Lemmino Style)
for 'Rahasia Kelam Alaska — Investigasi Visual (9:16 YouTube Edition)' (48kHz stereo).

Layers:
  1. Indonesian Documentary VO (Google AI Studio Gemini TTS — Gacrux, default
     close-mic documentary style, Shorts-paced 1.12x + pause-tightened, 109.39s).
  2. FluidSynth (FluidR3_GM) Dark Investigative Score in D Minor / Dorian:
     String Ensemble, Solo Cello, Contrabass, Dark Felt/Grand Piano ostinato,
     French Horn, Celesta (arctic frost), Choir Aahs (Aurora finale),
     Timpani & Taiko Percussion (Cold War & Blizzard) + 2.4s Hall Reverb.
  3. Atmospheric Documentary Soundbed: Sub-arctic room drone, cold mountain wind
     surging into a howling Arctic blizzard (-45°C), and Cold War radar room hum.
  4. Precision Investigative Journalism Foley locked 1:1 to all 29 visual beats:
     analog shutter snaps, heavy classified stamp thuds, satellite lock-on telemetry,
     DEW Line radar sweeps, sub-bass impacts, signal-loss flatline & Aurora shimmer.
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
    for ms, gL, gR in [(22, 0.36, 0.14), (48, 0.15, 0.34), (82, 0.22, 0.12), (120, 0.12, 0.20)]:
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
        p = max(0, min(127, int(pitch)))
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


def build_investigative_midi(a: dict, midi_path: str):
    """D Minor / Dorian Investigative Documentary Score (Lemmino / Vox / Johnny Harris vibe)."""
    m = MiniMidi()
    total = a["total"]
    sec = a["sec"]
    p = a["p"]

    tr_str = m.new_track()    # ch 0: String Ensemble (48)
    tr_cel = m.new_track()    # ch 1: Solo Cello (42)
    tr_bas = m.new_track()    # ch 2: Contrabass (43)
    tr_pno = m.new_track()    # ch 3: Acoustic Grand Piano (0) — dark investigative pulse!
    tr_hrn = m.new_track()    # ch 4: French Horn (60)
    tr_cls = m.new_track()    # ch 5: Celesta (8)
    tr_cho = m.new_track()    # ch 6: Choir Aahs (52)
    tr_tim = m.new_track()    # ch 7: Timpani (47)
    tr_tai = m.new_track()    # ch 8: Taiko Drum (116)

    progs = [(tr_str, 0, 48), (tr_cel, 1, 42), (tr_bas, 2, 43), (tr_pno, 3, 0),
             (tr_hrn, 4, 60), (tr_cls, 5, 8), (tr_cho, 6, 52), (tr_tim, 7, 47), (tr_tai, 8, 116)]
    pans = [(tr_str, 0, 64), (tr_cel, 1, 46), (tr_bas, 2, 64), (tr_pno, 3, 76),
            (tr_hrn, 4, 86), (tr_cls, 5, 92), (tr_cho, 6, 64), (tr_tim, 7, 56), (tr_tai, 8, 72)]
    for tr, ch, pg in progs:
        m.program(tr, ch, pg, 0.0)
        m.cc(tr, ch, 7, 108, 0.0)
        m.cc(tr, ch, 91, 52, 0.0)
    for tr, ch, pn in pans:
        m.cc(tr, ch, 10, pn, 0.0)

    # Harmonic progression synced strictly to the 7 documentary acts
    prog_blocks = [
        # Act 0: Hook (0..4.23s) — stark D minor tension
        (0.0, sec[0][1], 38, [50, 57, 62, 65], 64),
        # Act 1a: Calm glacier paradise -> dark reveal (4.23..11.94s)
        (sec[1][0], float(p["p1_c"]["start"]), 38, [50, 57, 62, 69], 62),
        # Act 1b: Dark history, military, missing (11.94..21.48s)
        (float(p["p1_c"]["start"]), sec[1][1], 34, [46, 53, 58, 62], 70),
        # Act 2: Scale & Isolation 3D Map (21.48..32.02s)
        (sec[2][0], float(p["p2_b"]["start"]), 36, [48, 55, 60, 64], 66),
        (float(p["p2_b"]["start"]), sec[2][1], 33, [45, 52, 57, 62], 66),
        # Act 3: Cold War Bering Strait 3D Theater (32.02..48.41s)
        (sec[3][0], float(p["p3_c"]["start"]), 38, [50, 57, 61, 65], 76),
        (float(p["p3_c"]["start"]), sec[3][1], 34, [46, 53, 57, 62], 78),
        # Act 4: Extreme Wilderness & -45°C Blizzard (48.41..73.88s)
        (sec[4][0], float(p["p4_d"]["start"]), 38, [50, 57, 62, 65], 70),
        (float(p["p4_d"]["start"]), float(p["p4_f"]["start"]), 34, [46, 53, 58, 65], 82),
        (float(p["p4_f"]["start"]), sec[4][1], 33, [45, 52, 57, 61], 76),
        # Act 5: Alaska Triangle 16,000+ Missing (73.88..90.17s)
        (sec[5][0], float(p["p5_c"]["start"]), 38, [50, 56, 62, 65], 76),
        (float(p["p5_c"]["start"]), sec[5][1], 34, [46, 53, 57, 62], 72),
        # Act 6: Aurora Horizon Finale (90.17..109.39s)
        (sec[6][0], float(p["p6_c"]["start"]), 36, [48, 55, 60, 67], 74),
        (float(p["p6_c"]["start"]), total - 0.8, 38, [50, 57, 62, 69], 80),
    ]

    for t0, t1, bass_n, chord, vel in prog_blocks:
        dur = max(0.3, t1 - t0)
        m.note(tr_bas, 2, bass_n, vel + 4, t0, dur - 0.08)
        for idx, n_ in enumerate(chord):
            m.note(tr_str, 0, n_, vel - 4 + (idx % 2) * 3, t0 + idx * 0.04, dur - 0.10)

    # Signature investigative piano eighth-note ostinato (clean, tense, Vox/Lemmino feel)
    piano_pattern = [62, 65, 69, 65, 62, 64, 67, 64]
    t = 4.5
    step = 0
    while t < total - 4.0:
        if (11.5 <= t <= 31.8) or (33.2 <= t <= 48.0) or (53.2 <= t <= 89.6):
            note_p = piano_pattern[step % len(piano_pattern)]
            # Shift tension root during Cold War / Triangle
            if 33.2 <= t <= 48.0 and (step % 4 == 2):
                note_p -= 1
            vel_p = 54 if (step % 4 == 0) else 40
            m.note(tr_pno, 3, note_p, vel_p, t, 0.55)
            if step % 8 == 0:
                m.note(tr_pno, 3, 38 if (step % 16 == 0) else 34, 48, t, 1.4)
        t += 0.44
        step += 1

    # Expressive Solo Cello documentary themes
    cello_lines = [
        # Intro transition
        (4.5, 50, 1.8, 64), (6.4, 53, 1.6, 62), (8.2, 57, 2.2, 66), (12.1, 58, 2.4, 72),
        # Scale isolation
        (21.8, 55, 2.4, 64), (24.5, 53, 2.2, 62), (27.2, 50, 3.0, 64),
        # Cold War tension
        (33.6, 57, 2.0, 74), (35.8, 58, 2.4, 76), (38.5, 57, 2.2, 72), (42.0, 53, 2.6, 74), (45.0, 50, 2.6, 72),
        # Extreme weather & Triangle
        (53.5, 57, 2.0, 72), (59.0, 58, 2.6, 78), (62.0, 57, 2.2, 76), (66.8, 53, 3.0, 72),
        (74.2, 50, 2.4, 74), (77.0, 53, 2.2, 74), (80.8, 56, 2.6, 76), (85.0, 53, 2.8, 70),
        # Aurora resolution
        (90.5, 55, 2.6, 72), (93.5, 57, 2.8, 76), (99.4, 62, 3.6, 78), (103.8, 57, 4.2, 74),
    ]
    for t0, pit, d, v in cello_lines:
        if t0 < total - 1.5:
            m.note(tr_cel, 1, pit, v, t0, min(d, total - t0 - 0.5))

    # French Horn geopolitical swells (Cold War & Grand Scale & Finale)
    for t0, pit, d, v in [
        (21.6, 50, 3.2, 60),
        (33.5, 50, 3.8, 70), (41.6, 53, 4.0, 72),
        (59.0, 46, 3.8, 72), (74.0, 50, 4.0, 70),
        (90.3, 55, 3.5, 66), (99.3, 50, 5.5, 72),
    ]:
        m.note(tr_hrn, 4, pit, v, t0, d)

    # Timpani & Taiko rhythmic drive during Cold War (33..48s), Blizzard (58..73s), Triangle (74..86s)
    for seg_start, seg_end, step_t, vel_d in [
        (33.5, 47.6, 1.45, 72),
        (58.8, 72.5, 1.30, 76),
        (74.0, 86.2, 1.65, 68),
    ]:
        tt = seg_start
        k = 0
        while tt < seg_end:
            m.note(tr_tim, 7, 38 if k % 2 == 0 else 45, vel_d, tt, 0.7)
            if k % 2 == 1:
                m.note(tr_tai, 8, 43, vel_d - 10, tt + 0.36, 0.5)
            tt += step_t
            k += 1

    # Frost Celesta & Choir Aahs for haunting Aurora ending (98..108.5s)
    for t0, pit in [(0.4, 74), (4.4, 81), (99.3, 74), (100.6, 77), (101.9, 81), (103.5, 86), (105.2, 81), (106.8, 74)]:
        if t0 < total - 0.8:
            m.note(tr_cls, 5, pit, 58, t0, 1.8)
    m.note(tr_cho, 6, 62, 58, float(p["p6_c"]["start"]), total - float(p["p6_c"]["start"]) - 0.9)
    m.note(tr_cho, 6, 69, 54, float(p["p6_d"]["start"]), total - float(p["p6_d"]["start"]) - 0.9)

    m.save(midi_path)


def render_fluidsynth_score(a: dict, tmp_dir: str, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    total = a["total"]
    sf2 = next((c for c in SF2_CANDIDATES if os.path.exists(c)), None)
    if not sf2:
        raise FileNotFoundError(f"SoundFont not found in {SF2_CANDIDATES}")
    midi_path = os.path.join(tmp_dir, "alaska_inv.mid")
    wav_path = os.path.join(tmp_dir, "alaska_inv_raw.wav")
    build_investigative_midi(a, midi_path)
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


def generate_investigative_ambience(a: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Sub-arctic atmospheric room drone, howling blizzard during -45°C drop, and Cold War radar hum."""
    total = a["total"]
    sec = a["sec"]
    p = a["p"]
    n = int(math.ceil(total * SR))
    t = np.arange(n, dtype=np.float64) / SR
    n1, n2 = rng.standard_normal(n), rng.standard_normal(n)

    # Subtle cinematic sub-drone (D1 36.7Hz + A1 55Hz)
    drone = (0.60 * np.sin(2.0 * np.pi * 36.71 * t) + 0.35 * np.sin(2.0 * np.pi * 55.0 * t)) * 0.022

    # Arctic wind surging dramatically during Berkas 04 (-45°C blizzard)
    t_storm = float(p["p4_d"]["start"])
    e4 = sec[4][1]
    blizz = smoothstep(t_storm - 0.4, t_storm + 0.7, t) * (1.0 - smoothstep(e4 - 0.5, e4 + 0.4, t))
    wind_l = norm_peak(bandpass(n1, 190.0, 1650.0, order=3)) * (0.58 + 0.42 * np.sin(2.0 * np.pi * 0.24 * t))
    wind_r = norm_peak(bandpass(n2, 210.0, 1750.0, order=3)) * (0.58 + 0.42 * np.sin(2.0 * np.pi * 0.21 * t + 1.5))

    # Cold War / 3D Tactical Map room tone (Berkas 02, 03, 05)
    s2, e2 = sec[2]
    s3, e3 = sec[3]
    s5, e5 = sec[5]
    in_map = (
        smoothstep(s2 - 0.2, s2 + 0.3, t) * (1.0 - smoothstep(e2 - 0.2, e2 + 0.2, t))
        + smoothstep(s3 - 0.2, s3 + 0.3, t) * (1.0 - smoothstep(e3 - 0.2, e3 + 0.2, t))
        + smoothstep(s5 - 0.2, s5 + 0.3, t) * (1.0 - smoothstep(e5 - 0.2, e5 + 0.2, t))
    )
    radar_hum = np.sin(2.0 * np.pi * 110.0 * t) * 0.012 * np.clip(in_map, 0.0, 1.0)

    fade_io = smoothstep(0.0, 0.9, t) * (1.0 - smoothstep(total - 1.8, total, t))
    aL = (drone + radar_hum + wind_l * (0.020 + 0.072 * blizz)) * fade_io
    aR = (drone + radar_hum + wind_r * (0.020 + 0.072 * blizz)) * fade_io
    return aL, aR


def generate_investigative_sfx(a: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Johnny Harris / Vox journalism foley: shutter snaps, dossier stamps, radar pings, satellite lock, impacts."""
    total = a["total"]
    sec = a["sec"]
    p = a["p"]
    n = int(math.ceil(total * SR))
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)

    def add_whoosh(t0: float, gain: float = 0.28, pan_dir: float = 1.0):
        dur = 0.48
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = np.sin(math.pi * np.clip(tt / dur, 0.0, 1.0)) ** 1.5
        sig = (
            norm_peak(bandpass(rng.standard_normal(nt), 160.0, 720.0, order=2)) * 0.55
            + norm_peak(bandpass(rng.standard_normal(nt), 1300.0, 4600.0, order=2)) * 0.45
        ) * env
        pan_c = np.linspace(-0.45 * pan_dir, 0.45 * pan_dir, nt)
        ang = (pan_c + 1.0) * (math.pi * 0.25)
        i0 = int(round(t0 * SR))
        s0, d0 = max(0, -i0), max(0, i0)
        length = min(nt - s0, len(L) - d0)
        if length > 0:
            L[d0 : d0 + length] += sig[s0 : s0 + length] * np.cos(ang[s0 : s0 + length]) * gain
            R[d0 : d0 + length] += sig[s0 : s0 + length] * np.sin(ang[s0 : s0 + length]) * gain

    def add_shutter(t0: float, gain: float = 0.20, pan: float = 0.0):
        """Crisp 35mm archival camera shutter / slide click."""
        nt = int(0.09 * SR)
        tt = np.arange(nt) / SR
        c1 = norm_peak(bandpass(rng.standard_normal(nt), 1800.0, 6200.0, order=2)) * np.exp(-tt * 95.0)
        c2 = norm_peak(bandpass(rng.standard_normal(nt), 1200.0, 4200.0, order=2)) * np.exp(-np.maximum(0, tt - 0.032) * 110.0) * (tt >= 0.032)
        add_stereo(L, R, norm_peak(c1 + 0.7 * c2), t0, gain=gain, pan=pan)

    def add_stamp(t0: float, gain: float = 0.34, pan: float = 0.0):
        """Heavy classified dossier ink stamp thud + crisp paper smack."""
        nt = int(0.24 * SR)
        tt = np.arange(nt) / SR
        thud = np.sin(2.0 * np.pi * 88.0 * tt * np.exp(-tt * 8.0)) * np.exp(-tt * 16.0)
        paper = norm_peak(bandpass(rng.standard_normal(nt), 700.0, 2900.0, order=2)) * np.exp(-tt * 42.0) * 0.45
        add_stereo(L, R, norm_peak(thud + paper), t0, gain=gain, pan=pan)

    def add_impact(t0: float, gain: float = 0.42):
        dur = 1.45
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        sub = np.sin(2.0 * np.pi * 44.0 * tt * np.exp(-tt * 1.25)) * np.exp(-tt * 1.9) * 0.90
        boom = norm_peak(lowpass(rng.standard_normal(nt), 185.0, order=2)) * np.exp(-tt * 4.4) * 0.70
        add_stereo(L, R, np.tanh((sub + boom) * 1.3) * smoothstep(0.0, 0.010, tt), t0, gain=gain, pan=0.0)

    def add_radar_ping(t0: float, f0: float = 1280.0, gain: float = 0.16, pan: float = 0.0):
        dur = 1.30
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        sig = np.sin(2.0 * np.pi * f0 * tt) * smoothstep(0.0, 0.005, tt) * np.exp(-tt * 3.0)
        add_stereo(L, R, sig, t0, gain=gain, pan=pan)

    def add_sat_lock(t0: float, gain: float = 0.14):
        """Double telemetry lock-on beep for 3D satellite map."""
        for k, f_ in enumerate([1560.0, 2080.0]):
            nt = int(0.065 * SR)
            tt = np.arange(nt) / SR
            sig = np.sin(2.0 * np.pi * f_ * tt) * smoothstep(0.0, 0.004, tt) * np.exp(-tt * 34.0)
            add_stereo(L, R, sig, t0 + k * 0.085, gain=gain, pan=-0.12 + k * 0.24)

    def add_flatline(t0: float, gain: float = 0.12):
        """Short eerie radar distress tone fading into static on 'menghilang tanpa petunjuk'."""
        dur = 1.6
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        tone = np.sin(2.0 * np.pi * 880.0 * tt) * smoothstep(0.0, 0.04, tt) * (1.0 - smoothstep(1.1, 1.6, tt))
        stat = norm_peak(bandpass(rng.standard_normal(nt), 1500.0, 5200.0, order=2)) * smoothstep(0.7, 1.4, tt) * 0.22
        add_stereo(L, R, norm_peak(tone * 0.75 + stat), t0, gain=gain, pan=0.0)

    def add_ice_chime(t0: float, f0: float = 880.0, gain: float = 0.19):
        dur = 2.6
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.010, tt) * np.exp(-tt * 1.45)
        sig = (0.55 * np.sin(2.0 * np.pi * f0 * tt)
               + 0.28 * np.sin(2.0 * np.pi * (f0 * 2.0) * tt) * np.exp(-tt * 1.1)
               + 0.14 * np.sin(2.0 * np.pi * (f0 * 3.0) * tt) * np.exp(-tt * 2.0)) * env
        add_stereo(L, R, norm_peak(sig), t0, gain=gain, pan=0.0)

    # Major documentary impacts
    add_impact(0.28, gain=0.38)
    add_impact(float(p["p1_c"]["start"]), gain=0.40)
    add_impact(sec[3][0], gain=0.38)
    add_impact(float(p["p4_d"]["start"]), gain=0.44)
    add_impact(sec[5][0], gain=0.42)
    add_impact(float(p["p6_c"]["start"]), gain=0.32)

    # Section push-through whooshes
    for idx, d_ in [(1, 1.0), (2, -1.0), (3, 1.0), (4, -1.0), (5, 1.0), (6, -1.0)]:
        add_whoosh(sec[idx][0] - 0.16, gain=0.28, pan_dir=d_)

    # Analog camera shutters on rapid photo triptych & evidence card reveals
    for ts, pn in [
        (float(p["p1_b"]["start"]) + 0.2, -0.25),
        (float(p["p1_b"]["start"]) + 1.5, 0.0),
        (float(p["p1_b"]["start"]) + 2.8, 0.25),
        (float(p["p1_d"]["start"]), -0.22),
        (float(p["p1_e"]["start"]), 0.22),
        (float(p["p1_f"]["start"]), 0.0),
        (float(p["p4_c"]["start"]), -0.18),
        (float(p["p4_c"]["start"]) + 1.1, 0.18),
        (float(p["p6_b"]["start"]) + 0.5, -0.25),
        (float(p["p6_b"]["start"]) + 2.1, 0.0),
        (float(p["p6_b"]["start"]) + 3.7, 0.25),
    ]:
        add_shutter(ts, gain=0.20, pan=pn)

    # Classified dossier stamp slams
    for ts, pn in [
        (float(p["p0_b"]["start"]) + 0.1, 0.0),
        (float(p["p1_c"]["start"]) + 0.3, 0.12),
        (float(p["p2_b"]["start"]) + 0.4, -0.15),
        (float(p["p3_d"]["start"]) + 1.8, 0.14),
        (float(p["p5_b"]["start"]) + 0.3, -0.12),
        (float(p["p5_d"]["start"]) + 0.3, 0.0),
    ]:
        add_stamp(ts, gain=0.30, pan=pn)

    # 3D Satellite map telemetry lock-on beeps
    for ts in [float(p["p2_a"]["start"]) + 0.15, float(p["p2_c"]["start"]) + 0.1, float(p["p3_b"]["start"]) + 0.1, float(p["p5_a"]["start"]) + 0.15]:
        add_sat_lock(ts, gain=0.14)

    # Cold War DEW Line radar sweeps & Triangle distress sonar
    for tr, fr, pn in [
        (float(p["p3_b"]["start"]) + 0.6, 1320.0, -0.25),
        (float(p["p3_d"]["start"]) + 0.4, 1180.0, 0.22),
        (float(p["p3_d"]["start"]) + 3.2, 1240.0, -0.18),
        (float(p["p5_a"]["start"]) + 1.0, 1046.5, -0.15),
    ]:
        add_radar_ping(tr, f0=fr, gain=0.16, pan=pn)

    # Eerie signal loss flatline on "menghilang tanpa meninggalkan banyak petunjuk"
    add_flatline(float(p["p5_d"]["start"]) + 0.4, gain=0.13)

    # Aurora Finale crystalline chimes
    add_ice_chime(float(p["p6_c"]["start"]), f0=1046.5, gain=0.20)
    add_ice_chime(float(p["p6_d"]["start"]) + 0.7, f0=783.99, gain=0.19)

    L, R = convolution_hall_reverb(L, R, rng, rt60=2.1, wet=0.25)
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
    print(f"Building Alaska Dark Investigative Documentary Master Audio ({total:.2f}s @ {SR}Hz stereo, Voice={cues_data['voice']})...")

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
    ambL, ambR = generate_investigative_ambience(anchors, rng)
    sfxL, sfxR = generate_investigative_sfx(anchors, rng)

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
        rf.write(f"Alaska Dark Investigative Documentary Master Audio: {total:.2f}s\n")
        rf.write(f"Voice: {cues_data.get('provider')} — {cues_data['voice']} ({cues_data.get('style_file')})\n")
        rf.write("Orchestral Score: FluidSynth (FluidR3_GM) — D Minor / Dorian: Strings, Solo Cello, Contrabass, Investigative Piano Ostinato, French Horn, Celesta, Choir Aahs, Timpani & Taiko + 2.4s Hall Reverb\n")
        rf.write("Foley & Ambience: Analog Camera Shutters, Classified Dossier Stamps, 3D Satellite Lock-On Beeps, DEW Line Radar Sweeps, Arctic Blizzard Surge (-45°C), Triangle Signal Flatline & Aurora Shimmer\n\n")
        rf.write(res.stderr[-1500:])
    print(f"Master audio ready: {final_wav}")


if __name__ == "__main__":
    asyncio.run(main())
