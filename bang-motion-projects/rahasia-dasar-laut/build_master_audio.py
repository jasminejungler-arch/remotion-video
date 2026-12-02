#!/usr/bin/env python3
"""Master Deep-Sea Investigative Documentary Audio Engine
for 'Rahasia Dunia yang Tersembunyi di Dasar Laut' (102.72s @ 48kHz stereo).

Layers:
  1. Indonesian Documentary VO (id-ID-ArdiNeural, rate +3%, pitch -3Hz) pinned to cues.json.
  2. FluidSynth (FluidR3_GM) Deep-Sea Cinematic Score in C Minor / Phrygian:
     String Ensemble, Contrabass, Solo Cello, Bioluminescent Celesta & Harp, Warm Pad,
     Choir Aahs, Orchestral Timpani & Taiko Pulse + 2.5s Abyssal Hall Convolution Reverb.
  3. Dynamic Depth-Synced Underwater Ambience (Surface Swell -> Hydrophone Pressure ->
     Hydrothermal Vent Bubbling -> Abyssal Trench Rumble).
  4. Precision-Synced Deep-Sea Foley SFX (Active Sonar Pings, Underwater Current Whooshes,
     Hydrothermal Roar, Strained Steel Hull Metallic Creaks & Crush Impact, HUD Lock Clicks,
     Classified Stamp Thumps, Cinematic Sub-Drops).
  5. Smooth RMS VO Sidechain Ducking + Broadcast -14 LUFS Loudnorm Mastering.
"""
import asyncio
import json
import math
import os
import struct
import subprocess
import wave
import edge_tts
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


def convolution_abyss_reverb(L: np.ndarray, R: np.ndarray, rng: np.random.Generator,
                             rt60: float = 2.5, wet: float = 0.30) -> tuple[np.ndarray, np.ndarray]:
    """Lush deep-ocean stereo convolution reverb with warm low-passed underwater tail."""
    ir_len = int(rt60 * SR)
    t_ir = np.arange(ir_len, dtype=np.float64) / SR
    decay = np.exp(-6.907755 * t_ir / rt60) * smoothstep(0.0, 0.025, t_ir)
    irL = lowpass(rng.standard_normal(ir_len) * decay, 3200.0, order=2)
    irR = lowpass(rng.standard_normal(ir_len) * decay, 3200.0, order=2)
    for ms, gL, gR in [(24, 0.40, 0.14), (48, 0.16, 0.38), (82, 0.25, 0.12), (126, 0.12, 0.24)]:
        idx = int(ms * SR / 1000)
        if idx < ir_len:
            irL[idx] += gL
            irR[idx] += gR
    e = math.sqrt(float(np.sum(irL * irL)) + 1e-9)
    irL /= e
    irR /= e
    wetL = fftconvolve(L, irL, mode="full")[: len(L)]
    wetR = fftconvolve(R, irR, mode="full")[: len(R)]
    return L * (1.0 - wet * 0.32) + wetL * wet, R * (1.0 - wet * 0.32) + wetR * wet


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

    def note(self, trk: int, ch: int, pitch: int, vel: int, t_start: float, dur: float):
        if dur <= 0.01 or vel <= 0:
            return
        p = max(12, min(120, int(pitch)))
        v = max(1, min(127, int(vel)))
        t0 = self.sec_to_tick(t_start)
        t1 = max(t0 + 1, self.sec_to_tick(t_start + dur))
        self.tracks[trk].append((t0, bytes([0x90 | (ch & 0xF), p, v])))
        self.tracks[trk].append((t1, bytes([0x80 | (ch & 0xF), p, 0])))

    @staticmethod
    def _vlq(n: int) -> bytes:
        out = [n & 0x7F]
        n >>= 7
        while n:
            out.append((n & 0x7F) | 0x80)
            n >>= 7
        return bytes(reversed(out))

    def save(self, path: str):
        meta = bytearray(b"\x00\xFF\x51\x03\x07\xA1\x20\x00\xFF\x2F\x00")
        chunks = [b"MTrk" + struct.pack(">I", len(meta)) + bytes(meta)]
        for evs in self.tracks:
            evs_sorted = sorted(evs, key=lambda x: (x[0], 0 if (x[1][0] & 0xF0) == 0x80 else 1))
            data = bytearray()
            prev = 0
            for tick, msg in evs_sorted:
                data.extend(self._vlq(max(0, tick - prev)))
                data.extend(msg)
                prev = tick
            data.extend(b"\x00\xFF\x2F\x00")
            chunks.append(b"MTrk" + struct.pack(">I", len(data)) + bytes(data))
        header = b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), self.TPQ)
        with open(path, "wb") as f:
            f.write(header)
            for c in chunks:
                f.write(c)


def build_deep_sea_midi(total_dur: float, midi_path: str):
    """Deep-Sea Investigative Documentary Score in C Minor / Phrygian."""
    m = MiniMidi()

    # Ch 0: String Ensemble 1 (oceanic cinematic swells)
    t_str = m.new_track()
    m.program(t_str, 0, 48, 0.0)
    m.cc(t_str, 0, 91, 100, 0.0)

    # Ch 1: Solo Cello (expressive dark narrative anchor)
    t_cel = m.new_track()
    m.program(t_cel, 1, 42, 0.0)
    m.cc(t_cel, 1, 10, 48, 0.0)
    m.cc(t_cel, 1, 91, 96, 0.0)

    # Ch 2: Contrabass (abyssal pressure foundation)
    t_bas = m.new_track()
    m.program(t_bas, 2, 43, 0.0)

    # Ch 3: Celesta (bioluminescent deep-sea shimmer drops)
    t_cls = m.new_track()
    m.program(t_cls, 3, 8, 0.0)
    m.cc(t_cls, 3, 10, 82, 0.0)
    m.cc(t_cls, 3, 91, 118, 0.0)

    # Ch 4: Orchestral Harp (fluid underwater arpeggio pulse)
    t_hrp = m.new_track()
    m.program(t_hrp, 4, 46, 0.0)
    m.cc(t_hrp, 4, 10, 42, 0.0)
    m.cc(t_hrp, 4, 91, 108, 0.0)

    # Ch 5: Warm Pad + Ch 6 Choir Aahs (mysterious oceanic wonder & abyssal depth)
    t_pad = m.new_track()
    m.program(t_pad, 5, 89, 0.0)
    m.program(t_pad, 6, 52, 0.0)
    m.cc(t_pad, 5, 91, 110, 0.0)
    m.cc(t_pad, 6, 91, 116, 0.0)

    # Ch 7: Timpani + Ch 8 Taiko + Ch 9 Percussion
    t_prc = m.new_track()
    m.program(t_prc, 7, 47, 0.0)
    m.program(t_prc, 8, 116, 0.0)
    m.cc(t_prc, 7, 91, 96, 0.0)
    m.cc(t_prc, 8, 91, 90, 0.0)

    # Harmonic progression synced to all 7 Berkas (00..06)
    chords = [
        # BERKAS 00 (0.0 -> 17.7): Space vs Ocean Mystery (Cm9 -> Abmaj7 -> Gsus4)
        (0.2, 7.2, 36, [48, 55, 62, 63], 64, 74),
        (7.4, 5.4, 32, [44, 51, 55, 60], 70, 76),
        (12.8, 4.9, 31, [43, 50, 55, 60], 68, 76),
        # BERKAS 01 (17.7 -> 28.3): Scale 70% (Cm -> Eb -> Bb)
        (17.7, 5.3, 36, [48, 55, 60, 63], 68, 74),
        (23.0, 5.3, 34, [46, 53, 58, 62], 66, 72),
        # BERKAS 02 (28.3 -> 45.0): Hydrothermal Vents (Dark Phrygian C -> Db -> G7b9 -> Cm)
        (28.3, 6.0, 36, [48, 55, 60, 61], 74, 84),
        (34.3, 5.6, 37, [49, 56, 61, 65], 72, 82),
        (39.9, 5.1, 31, [43, 50, 56, 60], 70, 78),
        # BERKAS 03 (45.0 -> 54.2): Extreme Bioluminescent Ecosystem (Fm9 -> Abmaj7)
        (45.0, 4.7, 41, [53, 56, 60, 67], 70, 76),
        (49.7, 4.5, 32, [44, 51, 56, 63], 72, 78),
        # BERKAS 04 (54.2 -> 69.8): Turning Point — Abyssal Trench Crush! (Low C Phrygian tension!)
        (54.2, 5.0, 36, [48, 49, 55, 60], 76, 88),
        (59.2, 5.4, 37, [49, 55, 61, 64], 82, 92),
        (64.6, 5.2, 31, [43, 49, 55, 60], 86, 94),  # Hull crush climax!
        # BERKAS 05 (69.8 -> 81.6): Big Picture — Wonder & Origin of Life (Abmaj7 -> Bbadd9)
        (69.8, 5.8, 32, [44, 51, 55, 60], 70, 74),
        (75.6, 6.0, 34, [46, 53, 58, 60], 74, 78),
        # BERKAS 06 (81.6 -> 102.7): Ending — Hidden Beneath Our Feet (Cm9 -> Fm -> Cm open fifth)
        (81.6, 6.2, 36, [48, 55, 62, 63], 68, 72),
        (87.8, 4.8, 32, [44, 51, 56, 60], 64, 68),
        (92.6, 9.8, 36, [48, 55, 60, 67], 74, 76),  # Poignant lasting oceanic resolution
    ]
    for t0, dur, bass, notes, vs, vb in chords:
        m.note(t_bas, 2, bass, vb, t0, dur)
        for p in notes:
            m.note(t_str, 0, p, vs, t0, dur)
        m.note(t_pad, 5, notes[1], int(vs * 0.72), t0, dur)
        m.note(t_cel, 1, notes[0], min(90, vs + 6), t0 + 0.15, dur * 0.55)
        m.note(t_cel, 1, notes[-1] - 12, min(90, vs + 8), t0 + dur * 0.50, dur * 0.50)

    # Ethereal Choir Aahs in Berkas 03 (Bioluminescence), Berkas 04 Climax, and Ending
    for t0, dur, notes, vel in [
        (45.2, 8.6, [60, 67, 72], 52),
        (59.4, 9.8, [60, 61, 67], 62),
        (92.8, 9.0, [60, 67, 72], 54),
    ]:
        for p in notes:
            m.note(t_pad, 6, p, vel, t0, dur)

    # Bioluminescent Celesta & Harp Water-Droplet Arpeggios (C minor / Phrygian)
    cm_scale = [60, 62, 63, 67, 68, 70, 72, 74, 75, 79]
    pat_list = [
        [0, 3, 2, 6, 3, 2, 1, 3],
        [0, 2, 3, 5, 6, 5, 3, 2],
        [6, 4, 3, 2, 0, 2, 3, 4],
    ]
    tn = 0.9
    idx = 0
    while tn < total_dur - 3.0:
        if not (63.8 < tn < 66.2):  # Hold breath right on hull crush!
            pid = 2 if (54.0 <= tn < 69.5) else (idx // 16) % 2
            note_p = cm_scale[pat_list[pid][idx % 8]]
            vel_h = 62 if idx % 4 == 0 else 46
            m.note(t_hrp, 4, note_p, vel_h, tn, 1.35)
            if idx % 3 == 0:
                m.note(t_cls, 3, note_p + 12, int(vel_h * 0.72), tn + 0.04, 1.4)
        idx += 1
        tn += 0.62

    # Deep Pressure Heartbeat Pulse (Berkas 02 Hydrothermal + Berkas 04 Turning Point)
    tb = 28.4
    bi = 0
    while tb < 80.5:
        if (28.4 <= tb < 44.5) or (54.3 <= tb < 69.2):
            acc = (bi % 4 == 0)
            vel = 78 if acc else 46
            m.note(t_prc, 8, 36 if acc else 43, vel, tb, 0.35)
            if acc and (54.3 <= tb < 69.2):
                m.note(t_prc, 8, 36, 58, tb + 0.22, 0.25)  # Tense deep pressure double-thump
        bi += 1
        tb += 0.62

    # Big Orchestral Timpani + Cymbal Swells on Major Beats
    for th, vh in [
        (0.15, 90), (17.65, 84), (28.25, 92), (44.95, 84),
        (54.15, 102), (64.50, 114), (69.75, 86), (81.55, 84), (92.55, 96),
    ]:
        m.note(t_prc, 7, 36, vh, th, 1.9)
        m.note(t_prc, 8, 36, min(118, vh + 6), th, 1.3)
        m.note(t_prc, 9, 49, int(vh * 0.50), th, 2.3)

    m.save(midi_path)


def render_fluidsynth_score(total_dur: float, tmp_dir: str, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    sf2 = next((p for p in SF2_CANDIDATES if os.path.exists(p)), None)
    if not sf2:
        raise FileNotFoundError(f"SoundFont missing: {SF2_CANDIDATES}")
    midi_path = os.path.join(tmp_dir, "deep_sea.mid")
    wav_path = os.path.join(tmp_dir, "deep_sea_raw.wav")
    build_deep_sea_midi(total_dur, midi_path)
    subprocess.run(
        ["fluidsynth", "-ni", "-F", wav_path, "-r", str(SR), "-g", "0.72", "-R", "1", "-C", "1", sf2, midi_path],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    with wave.open(wav_path, "rb") as wf:
        raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
    L, R = raw[0::2], raw[1::2]
    n = int(math.ceil(total_dur * SR))
    if len(L) < n:
        L = np.pad(L, (0, n - len(L)))
        R = np.pad(R, (0, n - len(R)))
    else:
        L, R = L[:n], R[:n]
    L, R = convolution_abyss_reverb(L, R, rng, rt60=2.5, wet=0.30)
    t = np.arange(n, dtype=np.float64) / SR
    fade_io = smoothstep(0.0, 1.6, t) * (1.0 - smoothstep(total_dur - 3.2, total_dur - 0.1, t))
    return norm_peak(L, 0.85) * fade_io, norm_peak(R, 0.85) * fade_io


def decode_audio_to_f32(path: str) -> np.ndarray:
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "pipe:1"]
    return np.frombuffer(subprocess.check_output(cmd), dtype=np.float32).astype(np.float64)


async def synth_vo_cues(cues_data: dict, tmp_dir: str) -> np.ndarray:
    os.makedirs(tmp_dir, exist_ok=True)
    voice, rate, pitch = cues_data["voice"], cues_data["rate"], cues_data["pitch"]
    total_dur = float(cues_data["total_duration"])
    n_total = int(math.ceil(total_dur * SR))
    vo = np.zeros(n_total, dtype=np.float64)

    for cue in cues_data["cues"]:
        mp3_path = os.path.join(tmp_dir, f"{cue['id']}.mp3")
        if not (os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 1000):
            last_err = None
            for attempt in range(6):
                try:
                    comm = edge_tts.Communicate(cue["text"], voice, rate=rate, pitch=pitch)
                    await comm.save(mp3_path)
                    if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 1000:
                        break
                except Exception as e:
                    last_err = e
                    await asyncio.sleep(1.5 * (attempt + 1))
            else:
                raise RuntimeError(f"edge-tts failed for {cue['id']}: {last_err}")

        clip = decode_audio_to_f32(mp3_path)
        fade = min(int(0.012 * SR), len(clip) // 4)
        if fade > 0:
            clip[:fade] *= np.linspace(0.0, 1.0, fade)
            clip[-fade:] *= np.linspace(1.0, 0.0, fade)
        i0 = int(round(float(cue["start"]) * SR))
        end_idx = min(n_total, i0 + len(clip))
        if i0 < n_total:
            vo[i0:end_idx] += clip[: end_idx - i0]

    vo = highpass(vo, 68.0, order=2)
    chest = bandpass(vo, 135.0, 300.0, order=2) * 0.13
    clarity = bandpass(vo, 2700.0, 5000.0, order=2) * 0.09
    return norm_peak(vo + chest + clarity, 0.88)


def generate_ocean_ambience(total_dur: float, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Dynamic depth-synced underwater hydrophone soundscape."""
    n = int(math.ceil(total_dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    n1, n2 = rng.standard_normal(n), rng.standard_normal(n)

    # Muffled deep-sea underwater current rumble (38-210 Hz)
    deepL = norm_peak(bandpass(n1, 38.0, 195.0, order=3))
    deepR = norm_peak(bandpass(n2, 42.0, 210.0, order=3))
    swellL = 0.62 + 0.38 * np.sin(2.0 * np.pi * 0.09 * t + 0.4)
    swellR = 0.62 + 0.38 * np.sin(2.0 * np.pi * 0.08 * t + 1.8)

    # Extra heavy trench pressure resonance in Berkas 04 (54s -> 70s)
    trench = smoothstep(53.5, 56.0, t) * (1.0 - smoothstep(69.0, 71.5, t))
    trenchL = norm_peak(bandpass(n1, 30.0, 95.0, order=3))
    trenchR = norm_peak(bandpass(n2, 32.0, 100.0, order=3))

    # Underwater hydrothermal vent bubbling shimmer in Berkas 02 (28s -> 44s)
    vent_zone = smoothstep(28.0, 30.0, t) * (1.0 - smoothstep(43.2, 45.2, t))
    bubL = norm_peak(bandpass(n1, 240.0, 980.0, order=2)) * (0.5 + 0.5 * np.sin(2.0 * np.pi * 6.5 * t))
    bubR = norm_peak(bandpass(n2, 260.0, 1050.0, order=2)) * (0.5 + 0.5 * np.sin(2.0 * np.pi * 7.2 * t + 1.1))

    fade_io = smoothstep(0.0, 1.4, t) * (1.0 - smoothstep(total_dur - 2.5, total_dur, t))
    aL = (deepL * swellL * 0.068 + trenchL * 0.085 * trench + bubL * 0.042 * vent_zone) * fade_io
    aR = (deepR * swellR * 0.068 + trenchR * 0.085 * trench + bubR * 0.042 * vent_zone) * fade_io
    return aL, aR


def generate_deep_sea_sfx(total_dur: float, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Deep-sea ROV & documentary Foley SFX synced to exact cues."""
    n = int(math.ceil(total_dur * SR))
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)

    def add_sonar_ping(t0: float, freq: float = 1318.5, gain: float = 0.22, pan: float = 0.15):
        dur = 2.6
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.008, tt) * np.exp(-tt * 2.1)
        sig = (0.78 * np.sin(2.0 * np.pi * freq * tt) + 0.22 * np.sin(2.0 * np.pi * (freq * 2.003) * tt)) * env
        add_stereo(L, R, sig, t0, gain=gain, pan=pan)

    def add_sub_drop(t0: float, gain: float = 0.48, f_start: float = 78.0, f_end: float = 34.0):
        dur = 2.2
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        f = f_end + (f_start - f_end) * np.exp(-tt * 6.0)
        sub = np.sin(np.cumsum(2.0 * np.pi * f / SR)) * np.exp(-tt * 1.7)
        impact = lowpass(rng.standard_normal(nt), 240.0, order=2) * np.exp(-tt * 18.0) * 0.45
        add_stereo(L, R, np.tanh((sub + impact) * 1.25) * smoothstep(0.0, 0.012, tt), t0, gain=gain, pan=0.0)

    def add_water_whoosh(t0: float, gain: float = 0.28, pan_dir: float = 1.0):
        dur = 0.90
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = np.sin(math.pi * np.clip(tt / dur, 0.0, 1.0)) ** 1.6
        low_curr = norm_peak(bandpass(rng.standard_normal(nt), 90.0, 480.0, order=2)) * env * 0.72
        foam = norm_peak(bandpass(rng.standard_normal(nt), 700.0, 2600.0, order=2)) * (env ** 2.0) * 0.28
        sig = low_curr + foam
        pan_c = np.linspace(-0.45 * pan_dir, 0.45 * pan_dir, nt)
        ang = (pan_c + 1.0) * (math.pi * 0.25)
        i0 = int(round(t0 * SR))
        s0, d0 = max(0, -i0), max(0, i0)
        length = min(nt - s0, len(L) - d0)
        if length > 0:
            L[d0 : d0 + length] += sig[s0 : s0 + length] * np.cos(ang[s0 : s0 + length]) * gain
            R[d0 : d0 + length] += sig[s0 : s0 + length] * np.sin(ang[s0 : s0 + length]) * gain

    def add_hull_creak(t0: float, dur: float = 1.8, gain: float = 0.28, pan: float = -0.22):
        """Eerie submarine metallic pressure hull groan/creak under abyssal pressure."""
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.15, tt) * (1.0 - smoothstep(dur - 0.35, dur, tt))
        # Nonlinear FM metallic groan (in-harmonic steel modes bending under stress)
        mod = 1.0 + 0.14 * np.sin(2.0 * np.pi * 2.3 * tt) - 0.12 * (tt / dur)
        ph1 = np.cumsum(2.0 * np.pi * 165.0 * mod / SR)
        ph2 = np.cumsum(2.0 * np.pi * 312.0 * mod / SR)
        ph3 = np.cumsum(2.0 * np.pi * 548.0 * mod / SR)
        metal = np.tanh((0.55 * np.sin(ph1) + 0.32 * np.sin(ph2) + 0.18 * np.sin(ph3)) * 2.2)
        scrape = norm_peak(bandpass(rng.standard_normal(nt), 280.0, 1400.0, order=2)) * 0.22
        add_stereo(L, R, (metal * 0.78 + scrape) * env, t0, gain=gain, pan=pan)

    def add_hull_crush(t0: float, gain: float = 0.56):
        """Dramatic deep-sea pressure implosion/crush snap right on 'peralatan biasa bisa hancur'."""
        dur = 1.6
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        crack = norm_peak(bandpass(rng.standard_normal(nt), 550.0, 4600.0, order=2)) * np.exp(-tt * 28.0) * 0.65
        buckling = norm_peak(bandpass(rng.standard_normal(nt), 65.0, 380.0, order=2)) * np.exp(-tt * 4.5) * 0.85
        sub = np.sin(2.0 * np.pi * 44.0 * tt * np.exp(-tt * 1.5)) * np.exp(-tt * 2.4) * 0.90
        add_stereo(L, R, np.tanh((crack + buckling + sub) * 1.4), t0, gain=gain, pan=0.0)

    def add_hud_beep(t0: float, freq: float = 1850.0, gain: float = 0.11, pan: float = 0.25):
        nt = int(0.09 * SR)
        tt = np.arange(nt) / SR
        sig = np.sin(2.0 * np.pi * freq * tt) * smoothstep(0.0, 0.005, tt) * np.exp(-tt * 42.0)
        add_stereo(L, R, sig, t0, gain=gain, pan=pan)

    def add_stamp_thump(t0: float, gain: float = 0.40):
        nt = int(0.32 * SR)
        tt = np.arange(nt) / SR
        thud = np.sin(2.0 * np.pi * 84.0 * tt * np.exp(-tt * 7.0)) * np.exp(-tt * 16.0)
        snap = norm_peak(bandpass(rng.standard_normal(nt), 800.0, 3600.0, order=2)) * np.exp(-tt * 55.0) * 0.50
        add_stereo(L, R, thud * 0.8 + snap * 0.4, t0, gain=gain, pan=0.0)

    # 1. Active Submarine Sonar Pings on key reveals & radar sweeps
    for tp, fr, pan in [
        (0.45, 1318.5, 0.20),
        (17.95, 1174.7, -0.22),
        (45.25, 1318.5, 0.24),
        (70.05, 1396.9, -0.18),
        (74.80, 1396.9, 0.22),
        (81.85, 1174.7, 0.0),
        (98.80, 1046.5, 0.0),
    ]:
        add_sonar_ping(tp, freq=fr, gain=0.20, pan=pan)

    # 2. Sub-bass documentary booms
    for tb, g in [
        (0.15, 0.44), (17.65, 0.38), (28.25, 0.44), (44.95, 0.40),
        (54.15, 0.52), (69.75, 0.40), (81.55, 0.40), (92.55, 0.48),
    ]:
        add_sub_drop(tb, gain=g)

    # 3. Underwater current push-through whooshes between all 7 Berkas
    for idx, tw in enumerate([17.05, 27.60, 44.30, 53.50, 69.05, 80.90]):
        add_water_whoosh(tw, gain=0.28, pan_dir=1.0 if idx % 2 == 0 else -1.0)

    # 4. Turning Point Metallic Pressure Creaks & Hull Crush!
    add_hull_creak(59.10, dur=2.1, gain=0.26, pan=-0.28)
    add_hull_creak(62.20, dur=2.0, gain=0.30, pan=0.26)
    add_hull_crush(64.55, gain=0.55)

    # 5. Classified Dossier Stamp Slams & Telemetry HUD Beeps
    for ts in [30.8, 46.8, 65.1]:
        add_stamp_thump(ts, gain=0.40)
    for tb_hud in [2.6, 10.5, 19.8, 34.8, 48.5, 56.5, 73.8, 76.0, 78.2, 95.5]:
        add_hud_beep(tb_hud)

    L, R = convolution_abyss_reverb(L, R, rng, rt60=2.2, wet=0.28)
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

    total_dur = float(cues_data["total_duration"])
    print(f"Building Deep-Sea Master Audio ({total_dur:.2f}s @ {SR}Hz stereo)...")

    tmp_dir = os.path.join(base_dir, ".tmp_vo_cloud")
    os.makedirs(tmp_dir, exist_ok=True)
    rng = np.random.default_rng(10984)

    vo = await synth_vo_cues(cues_data, tmp_dir)
    n = len(vo)

    # Smooth RMS speech activity envelope for natural sidechain ducking
    sq = vo * vo
    rms = np.sqrt(np.convolve(sq, np.ones(int(0.075 * SR)) / int(0.075 * SR), mode="same"))
    speech_env = np.convolve(np.clip(rms / 0.042, 0.0, 1.0), np.ones(int(0.50 * SR)) / int(0.50 * SR), mode="same")
    speech_env = np.clip(speech_env * 1.48, 0.0, 1.0)
    music_duck = 1.0 - 0.56 * speech_env

    musL, musR = render_fluidsynth_score(total_dur, tmp_dir, rng)
    ambL, ambR = generate_ocean_ambience(total_dur, rng)
    sfxL, sfxR = generate_deep_sea_sfx(total_dur, rng)

    musL, musR = musL[:n], musR[:n]
    ambL, ambR = ambL[:n], ambR[:n]
    sfxL, sfxR = sfxL[:n], sfxR[:n]

    mixL = vo * 0.95 + musL * music_duck * 0.60 + ambL * (1.0 - 0.25 * speech_env) + sfxL * 0.78
    mixR = vo * 0.95 + musR * music_duck * 0.60 + ambR * (1.0 - 0.25 * speech_env) + sfxR * 0.78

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
        rf.write(f"Deep-Sea Documentary Master Audio: {total_dur:.2f}s\n")
        rf.write(f"Voice: {cues_data['voice']} (rate={cues_data['rate']}, pitch={cues_data['pitch']})\n")
        rf.write("Orchestral Score: FluidSynth (FluidR3_GM) — Strings, Cello, Contrabass, Bioluminescent Celesta & Harp, Warm Pad, Choir, Timpani + 2.5s Abyssal Convolution Reverb\n")
        rf.write("Foley & Ambience: Submarine Sonar Pings, Underwater Hydrophone Current, Hydrothermal Bubbling, Strained Hull Metallic Creaks & Crush Impact, HUD Ticks, Sub-Drops\n\n")
        rf.write(res.stderr[-1500:])
    print(f"Master audio ready: {final_wav}")


if __name__ == "__main__":
    asyncio.run(main())
