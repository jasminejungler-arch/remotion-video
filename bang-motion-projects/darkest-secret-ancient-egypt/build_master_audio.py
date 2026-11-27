#!/usr/bin/env python3
"""Director's Cut v2 Master Audio Engine — 'The Darkest Secret of Ancient Egypt'.

Upgraded Cinematic Studio Pipeline (GitHub Cloud Actions: FluidSynth + FluidR3_GM + NumPy/SciPy + FFmpeg):
  1. Voiceover: en-US-ChristopherNeural (+3% rate, -2Hz pitch) pinned to exact cues.json millisecond grid,
     treated with warm broadcast chest presence EQ + de-rumble high-pass.
  2. Studio-Sampled Orchestral Score via FluidSynth (FluidR3_GM.sf2):
     - String Ensemble 1 (GM 48) + Solo Cello (GM 42) + Contrabass (GM 43) playing expressive D Hijaz
       (Phrygian Dominant) dark documentary harmonies evolving across all 6 acts.
     - Exotic Plucked Sitar/Oud (GM 104) + Orchestral Harp (GM 46) arpeggios & golden glissandos.
     - Haunting Shakuhachi / Breathy Ney Woodwind (GM 77) emotional solos.
     - Chilling Choir Aahs (GM 52) entering strictly during Act 4 Turning Point (Royal Tombs & Shabtis).
     - Orchestral Timpani (GM 47) + Taiko Drums (GM 116) + Cymbal swells for monumental pyramid labor & dark hits.
     - Processed through a REAL 2.2-second Stereo Stone-Temple Convolution Reverb (scipy fftconvolve!).
  3. Multi-Layered Organic Foley SFX & Dynamic Ambience:
     - Stochastic crinkled parchment fiber page-turns panned along camera push-through direction.
     - Metallic copper chisel-on-limestone clinks + heavy sandstone sledge hauling rumble (Act 3).
     - Grinding granite tomb slab + echoing cavern water drops + deep subterranean resonance (Act 4).
     - Layered trailer sub-drops (44Hz sine dive + low percussion impact) synced to FluidSynth Timpani hits.
     - Fountain quill / copperplate burin ink scratches + heavy wax seal wooden desk slams.
  4. Intelligent RMS VO Sidechain Ducking + Broadcast -14 LUFS Mastering.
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


def convolution_hall_reverb(L: np.ndarray, R: np.ndarray, rng: np.random.Generator,
                            rt60: float = 2.2, wet: float = 0.28) -> tuple[np.ndarray, np.ndarray]:
    """True stereo stone-hall convolution reverb using exponentially decaying filtered stereo IR."""
    ir_len = int(rt60 * SR)
    t_ir = np.arange(ir_len, dtype=np.float64) / SR
    decay = np.exp(-6.907755 * t_ir / rt60) * smoothstep(0.0, 0.018, t_ir)
    irL = lowpass(rng.standard_normal(ir_len) * decay, 4200.0, order=2)
    irR = lowpass(rng.standard_normal(ir_len) * decay, 4200.0, order=2)
    # Add crisp early stone reflections (18ms..95ms)
    for ms, gL, gR in [(19, 0.45, 0.15), (34, 0.18, 0.42), (57, 0.30, 0.12), (83, 0.14, 0.28)]:
        idx = int(ms * SR / 1000)
        if idx < ir_len:
            irL[idx] += gL
            irR[idx] += gR
    ir_energy = math.sqrt(float(np.sum(irL * irL)) + 1e-9)
    irL /= ir_energy
    irR /= ir_energy

    wetL = fftconvolve(L, irL, mode="full")[: len(L)]
    wetR = fftconvolve(R, irR, mode="full")[: len(R)]
    return L * (1.0 - wet * 0.35) + wetL * wet, R * (1.0 - wet * 0.35) + wetR * wet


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


# ---------------------------------------------------------------------------
# Pure-Python Standard MIDI File (SMF Type 1) Builder for FluidSynth
# ---------------------------------------------------------------------------
class MiniMidi:
    """Zero-dependency SMF Type 1 MIDI writer (TPQ=480, 120 BPM => 1 sec = 960 ticks exact!)."""
    TPQ = 480
    TICKS_PER_SEC = 960.0  # at 120 BPM (500,000 us/quarter)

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
        # Track 0: tempo meta track (120 BPM = 500,000 us/beat)
        meta = bytearray(b"\x00\xFF\x51\x03\x07\xA1\x20\x00\xFF\x2F\x00")
        chunks = [b"MTrk" + struct.pack(">I", len(meta)) + bytes(meta)]
        for evs in self.tracks:
            # Sort stable: note-offs before note-ons at identical ticks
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


def build_egyptian_orchestral_midi(total_dur: float, midi_path: str):
    """Compose a full 6-act dark cinematic Egyptian orchestral score in D Hijaz (Phrygian Dominant).

    Scale (D Hijaz): D(62), Eb(63), F#(66), G(67), A(69), Bb(70), C(72), D(74), Eb(75), F#(78)
    """
    m = MiniMidi()

    # Track 1 (Ch 0): String Ensemble 1 — lush dark cinematic orchestral harmonies
    t_str = m.new_track()
    m.program(t_str, 0, 48, 0.0)
    m.cc(t_str, 0, 10, 64, 0.0)   # center stereo spread
    m.cc(t_str, 0, 91, 95, 0.0)   # hall reverb send

    # Track 2 (Ch 1): Solo Cello — deep expressive documentary anchor
    t_cel = m.new_track()
    m.program(t_cel, 1, 42, 0.0)
    m.cc(t_cel, 1, 10, 48, 0.0)
    m.cc(t_cel, 1, 91, 88, 0.0)

    # Track 3 (Ch 2): Contrabass — ominous low foundation
    t_bas = m.new_track()
    m.program(t_bas, 2, 43, 0.0)
    m.cc(t_bas, 2, 10, 64, 0.0)

    # Track 4 (Ch 3): Exotic Oud / Sitar — Middle-Eastern Hijaz plucks
    t_oud = m.new_track()
    m.program(t_oud, 3, 104, 0.0)  # Sitar (rich resonant plucked Middle-Eastern timbre)
    m.cc(t_oud, 3, 10, 44, 0.0)
    m.cc(t_oud, 3, 91, 90, 0.0)

    # Track 5 (Ch 4): Orchestral Harp — golden glissandos & warm arpeggio shimmer
    t_hrp = m.new_track()
    m.program(t_hrp, 4, 46, 0.0)
    m.cc(t_hrp, 4, 10, 86, 0.0)
    m.cc(t_hrp, 4, 91, 100, 0.0)

    # Track 6 (Ch 5): Shakuhachi / Breathy Ney Woodwind — haunting Egyptian desert flute solos
    t_ney = m.new_track()
    m.program(t_ney, 5, 77, 0.0)
    m.cc(t_ney, 5, 10, 78, 0.0)
    m.cc(t_ney, 5, 91, 108, 0.0)

    # Track 7 (Ch 6): Choir Aahs — chilling spectral veil in Act 4 Turning Point & Act 6 resolution
    t_cho = m.new_track()
    m.program(t_cho, 6, 52, 0.0)
    m.cc(t_cho, 6, 10, 64, 0.0)
    m.cc(t_cho, 6, 91, 115, 0.0)

    # Track 8 (Ch 7): Orchestral Timpani + Ch 8 Taiko Drum + Ch 9 Percussion (Cymbal swells / Shakers)
    t_prc = m.new_track()
    m.program(t_prc, 7, 47, 0.0)   # Timpani
    m.program(t_prc, 8, 116, 0.0)  # Taiko Drum
    m.cc(t_prc, 7, 91, 95, 0.0)
    m.cc(t_prc, 8, 91, 88, 0.0)

    # --- A. Harmonic String & Contrabass Chord Architecture across all 10 Tableaus ---
    # (t0, dur, bass_note, chord_notes, vel_str, vel_bass)
    chords = [
        # Act 1 Hook (0 -> 21.9): D Hijaz mystery -> dark Eb tension on "much darker reality"
        (0.2, 8.8, 38, [50, 57, 62, 66], 62, 74),    # D major-Hijaz open fifth + F#
        (9.2, 7.2, 38, [50, 57, 62, 69], 70, 76),    # Golden glory swell
        (16.4, 5.4, 39, [51, 55, 58, 63], 74, 82),   # Dark Eb minor-maj tension!
        # Act 2 Intro (21.9 -> 38.4): Regal D -> C -> Bb -> A
        (21.9, 6.6, 38, [50, 57, 62, 66], 68, 74),
        (28.5, 5.9, 36, [48, 55, 60, 63], 70, 74),   # Cm regal grandeur
        (34.4, 4.0, 34, [46, 53, 58, 62], 66, 72),   # Bb ("not everyone shared")
        # Act 3A Labor (38.4 -> 51.6): Heavy monumental C -> Bb -> D
        (38.4, 6.6, 36, [48, 55, 60, 63], 72, 84),
        (45.0, 6.6, 34, [46, 53, 58, 62], 74, 84),
        # Act 3B Myth vs Fact (51.6 -> 68.7): Investigative lighter D -> Gm -> D
        (51.6, 8.6, 38, [50, 57, 62], 58, 66),
        (60.2, 8.5, 43, [55, 58, 62, 67], 62, 70),
        # Act 3C Human Cost (68.7 -> 79.8): Somber Bb -> Eb -> A
        (68.7, 5.8, 34, [46, 50, 58, 62], 70, 78),
        (74.5, 5.3, 39, [51, 55, 58, 63], 74, 82),
        # Act 3D Social Divide (79.8 -> 94.8): Tense Cm -> Eb -> A7(b9)
        (79.8, 7.4, 36, [48, 55, 60, 63], 68, 78),
        (87.2, 7.5, 33, [45, 52, 57, 61], 74, 84),
        # Act 4A Turning Point Royal Tombs (94.8 -> 112.9): DEEP SUBTERRANEAN DARKNESS!
        (94.8, 6.0, 38, [50, 51, 57, 62], 76, 88),   # Dark D + Eb phrygian clash!
        (100.8, 5.6, 39, [51, 55, 58, 63], 78, 88),
        (106.4, 6.5, 33, [45, 51, 57, 62], 84, 92),  # "servants buried alongside kings"
        # Act 4B Shabtis & Eternal Power (112.9 -> 127.7): Chilling crescendo
        (112.9, 6.7, 38, [50, 57, 63, 66], 80, 88),
        (119.6, 3.0, 39, [51, 57, 63], 64, 78),      # Tension breath before reveal
        (122.6, 5.2, 38, [50, 57, 62, 66], 88, 94),  # "power did not end with death"
        # Act 5 Big Picture (127.7 -> 150.8): Majestic bittersweet sweep
        (127.7, 6.2, 34, [46, 53, 58, 62], 72, 78),
        (133.9, 8.6, 36, [48, 55, 60, 63], 76, 82),
        (142.5, 8.2, 33, [45, 52, 57, 62], 80, 84),
        # Act 6 Powerful Ending (150.8 -> 175.7): Poignant D minor/Hijaz resolution
        (150.8, 10.0, 38, [50, 57, 62, 65], 68, 72), # Warm noble Dm
        (160.8, 4.3, 34, [46, 53, 58, 62], 58, 64),  # Quiet breath before final question
        (165.1, 10.2, 38, [50, 57, 62, 69], 66, 70), # Lingering eternal open D5 cadence
    ]
    for t0, dur, bass, notes, vs, vb in chords:
        m.note(t_bas, 2, bass, vb, t0, dur)
        for p in notes:
            m.note(t_str, 0, p, vs, t0, dur)
        # Expressive solo cello counter-line entering gently inside each phrase
        m.note(t_cel, 1, notes[0], min(90, vs + 8), t0 + 0.15, dur * 0.52)
        m.note(t_cel, 1, notes[-1] - 12, min(92, vs + 10), t0 + dur * 0.50, dur * 0.48)

    # --- B. Ghostly Choir Aahs strictly for Act 4 Turning Point & Final Question ---
    choir_cues = [
        (95.0, 10.5, [62, 69], 54),
        (106.5, 6.2, [63, 69, 74], 66),   # Retainer sacrifice chill!
        (113.0, 6.5, [62, 66, 69], 58),
        (122.7, 4.9, [62, 69, 74], 70),   # Power did not end with death!
        (165.5, 9.2, [62, 69], 46),       # Soft reverent echo in closing question
    ]
    for t0, dur, notes, vel in choir_cues:
        for p in notes:
            m.note(t_cho, 6, p, vel, t0, dur)

    # --- C. Exotic Plucked Oud/Sitar & Harp D-Hijaz Arpeggios ---
    hijaz_mid = [50, 51, 54, 55, 57, 58, 60, 62, 63, 66]  # D3..F#4
    patterns = [
        [0, 4, 2, 1, 0, 4, 5, 4],
        [0, 2, 4, 7, 5, 4, 2, 1],
        [4, 5, 7, 5, 4, 2, 1, 0],
        [0, 1, 4, 2, 0, 5, 4, 2],
    ]
    t_n = 1.0
    idx = 0
    while t_n < total_dur - 4.2:
        # Leave dramatic silence right before key revelations
        if not ((119.5 < t_n < 123.0) or (161.2 < t_n < 165.2)):
            pat = 3 if (94.5 <= t_n < 127.5) else (2 if (68.5 <= t_n < 94.5) else (idx // 16) % 2)
            p = hijaz_mid[patterns[pat][idx % 8]]
            vel = 68 if (idx % 4 == 0) else 52
            if t_n > 151.0:
                vel = int(vel * 0.78)
            m.note(t_oud, 3, p, vel, t_n, 0.95)
            if idx % 2 == 0:
                m.note(t_hrp, 4, p + 12, int(vel * 0.72), t_n + 0.02, 1.35)
        idx += 1
        t_n += 0.68 * (1.5 if idx % 8 == 0 else 1.0)

    # Sparkling Harp D-Hijaz Glissandos on Golden Moments (Hook Gold, Intro Temple, Shabtis, Ending)
    for t_g, asc in [(9.55, True), (28.70, True), (114.90, False), (150.90, True)]:
        gliss = [62, 63, 66, 67, 69, 70, 74, 75, 78, 81]
        if not asc:
            gliss = list(reversed(gliss))
        for k, note_p in enumerate(gliss):
            m.note(t_hrp, 4, note_p, 62 + k * 2, t_g + k * 0.075, 1.6)

    # --- D. Haunting Breathy Shakuhachi / Ney Flute Solos ---
    ney_solos = [
        (16.6, [(74, 1.7), (75, 1.2), (74, 1.5), (69, 2.2)], 66),
        (34.5, [(69, 1.4), (70, 1.1), (66, 2.0)], 60),
        (72.5, [(70, 1.5), (69, 1.3), (67, 1.5), (66, 2.1)], 62),
        (95.4, [(69, 2.0), (70, 1.3), (69, 1.6), (66, 2.4)], 70),
        (113.8, [(74, 1.8), (72, 1.3), (70, 1.6), (69, 2.3)], 68),
        (145.8, [(70, 1.5), (69, 1.6), (66, 2.4)], 64),
        (166.2, [(74, 1.9), (70, 1.5), (69, 2.0), (62, 3.8)], 66),
    ]
    for t0, seq, vel in ney_solos:
        tc = t0
        for p, d in seq:
            m.note(t_ney, 5, p, vel, tc, d)
            tc += d + 0.08

    # --- E. Monumental Timpani & Taiko Percussion + Trailer Boom Impacts ---
    # Steady labor / tension percussion pulse
    t_b = 38.4
    bi = 0
    while t_b < 149.2:
        if (38.4 <= t_b < 51.2) or (68.8 <= t_b < 93.8) or (95.0 <= t_b < 126.5) or (134.0 <= t_b < 148.5):
            accent = (bi % 4 == 0)
            vel_t = 76 if accent else 48
            m.note(t_prc, 8, 38 if accent else 45, vel_t, t_b, 0.38)
            if accent and (95.0 <= t_b < 126.5):
                # Heartbeat double-pulse inside the Royal Tombs
                m.note(t_prc, 8, 38, 56, t_b + 0.24, 0.28)
            if bi % 2 == 1:
                # Subtle sand shaker on GM percussion Ch 9 (note 70 = Maracas)
                m.note(t_prc, 9, 70, 32, t_b, 0.12)
        bi += 1
        t_b += 0.68

    # Big Orchestral Timpani + Crash/Tam-Tam Swell Impacts on Dramatic Turning Points
    for t_hit, vel_h in [
        (0.15, 92), (16.45, 90), (38.30, 86), (68.60, 84),
        (94.60, 108), (106.40, 106), (122.55, 104), (145.65, 92), (164.95, 94),
    ]:
        m.note(t_prc, 7, 38, vel_h, t_hit, 1.8)           # Low D Timpani boom
        m.note(t_prc, 8, 36, min(115, vel_h + 6), t_hit, 1.2)  # Taiko sub punch
        m.note(t_prc, 9, 49, int(vel_h * 0.52), t_hit, 2.2)    # Crash/Cymbal shimmer tail

    m.save(midi_path)


def render_fluidsynth_score(total_dur: float, tmp_dir: str, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    sf2 = next((p for p in SF2_CANDIDATES if os.path.exists(p)), None)
    if not sf2:
        raise FileNotFoundError(f"FluidSynth SoundFont not found in {SF2_CANDIDATES}")
    midi_path = os.path.join(tmp_dir, "egypt_score.mid")
    wav_path = os.path.join(tmp_dir, "egypt_score_raw.wav")
    build_egyptian_orchestral_midi(total_dur, midi_path)

    cmd = [
        "fluidsynth", "-ni", "-F", wav_path, "-r", str(SR),
        "-g", "0.72", "-R", "1", "-C", "1", sf2, midi_path
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    # Read 16-bit stereo WAV from FluidSynth
    with wave.open(wav_path, "rb") as wf:
        raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
    L = raw[0::2]
    R = raw[1::2]
    n = int(math.ceil(total_dur * SR))
    if len(L) < n:
        L = np.pad(L, (0, n - len(L)))
        R = np.pad(R, (0, n - len(R)))
    else:
        L, R = L[:n], R[:n]

    # Add warm stone-temple convolution reverb + gentle high-end warmth polish
    L, R = convolution_hall_reverb(L, R, rng, rt60=2.1, wet=0.26)
    t = np.arange(n, dtype=np.float64) / SR
    fade_io = smoothstep(0.0, 1.8, t) * (1.0 - smoothstep(total_dur - 3.5, total_dur - 0.1, t))
    L = norm_peak(L, 0.85) * fade_io
    R = norm_peak(R, 0.85) * fade_io
    return L, R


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

    # Warm documentary narrator voice polish: clean sub rumble + subtle warm chest body
    vo = highpass(vo, 68.0, order=2)
    chest = bandpass(vo, 140.0, 320.0, order=2) * 0.12
    clarity = bandpass(vo, 2600.0, 4800.0, order=2) * 0.08
    vo = norm_peak(vo + chest + clarity, 0.88)
    return vo


def generate_ambience_v2(total_dur: float, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Rich multi-zone atmospheric ambience: Giza Desert Wind -> Underground Tomb Resonance + Echoing Drops."""
    n = int(math.ceil(total_dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    n1 = rng.standard_normal(n)
    n2 = rng.standard_normal(n)

    # Layered desert wind: low sand-dune sweep + mid airy whisper
    wind_lo_L = norm_peak(bandpass(n1, 110.0, 420.0, order=2))
    wind_lo_R = norm_peak(bandpass(n2, 125.0, 460.0, order=2))
    wind_hi_L = norm_peak(bandpass(n1, 520.0, 1650.0, order=2))
    wind_hi_R = norm_peak(bandpass(n2, 560.0, 1750.0, order=2))
    gustL = 0.52 + 0.48 * np.sin(2.0 * np.pi * 0.075 * t + 0.3) * np.sin(2.0 * np.pi * 0.029 * t)
    gustR = 0.52 + 0.48 * np.sin(2.0 * np.pi * 0.068 * t + 2.1) * np.sin(2.0 * np.pi * 0.033 * t)

    # Deep subterranean tomb cavern room-tone (Act 4: 94s -> 128s)
    tomb_zone = smoothstep(93.5, 96.2, t) * (1.0 - smoothstep(126.5, 130.0, t))
    desert_zone = 1.0 - 0.72 * tomb_zone
    tombL = norm_peak(bandpass(n1, 44.0, 145.0, order=3))
    tombR = norm_peak(bandpass(n2, 48.0, 155.0, order=3))

    fade_io = smoothstep(0.0, 1.5, t) * (1.0 - smoothstep(total_dur - 2.5, total_dur, t))
    aL = ((wind_lo_L * 0.044 + wind_hi_L * 0.014) * gustL * desert_zone + tombL * 0.082 * tomb_zone) * fade_io
    aR = ((wind_lo_R * 0.044 + wind_hi_R * 0.014) * gustR * desert_zone + tombR * 0.082 * tomb_zone) * fade_io

    # Distant echoing cavern stone water-drops inside Act 4 Royal Tombs (98s..121s)
    dropL = np.zeros(n, dtype=np.float64)
    dropR = np.zeros(n, dtype=np.float64)
    for td, f0, pan in [(98.2, 920.0, -0.45), (104.6, 1140.0, 0.50), (111.5, 860.0, -0.35), (118.4, 1020.0, 0.40)]:
        nt = int(0.18 * SR)
        tt = np.arange(nt) / SR
        f_drop = f0 * (1.0 + 0.55 * (1.0 - np.exp(-tt * 34.0)))
        blip = np.sin(np.cumsum(2.0 * np.pi * f_drop / SR)) * np.exp(-tt * 28.0) * smoothstep(0.0, 0.004, tt)
        add_stereo(dropL, dropR, blip, td, gain=0.09, pan=pan)
    dropL, dropR = convolution_hall_reverb(dropL, dropR, rng, rt60=2.8, wet=0.72)
    return aL + dropL, aR + dropR


def generate_foley_sfx_v2(total_dur: float, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Realistic multi-layered documentary Foley SFX & cinematic sub-drops."""
    n = int(math.ceil(total_dur * SR))
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)

    def add_sub_drop(t0: float, gain: float = 0.48, f_start: float = 82.0, f_end: float = 36.0):
        dur = 2.2
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        f = f_end + (f_start - f_end) * np.exp(-tt * 6.5)
        sub = np.sin(np.cumsum(2.0 * np.pi * f / SR)) * np.exp(-tt * 1.8)
        punch = lowpass(rng.standard_normal(nt), 280.0, order=2) * np.exp(-tt * 20.0) * 0.45
        sig = np.tanh((sub + punch) * 1.25) * smoothstep(0.0, 0.010, tt)
        add_stereo(L, R, sig, t0, gain=gain, pan=0.0)

    def add_organic_parchment_turn(t0: float, dur: float = 0.92, gain: float = 0.30, pan_dir: float = 1.0):
        """Realistic aged paper scroll sweep with stochastic fiber micro-crackles & stereo motion."""
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = np.sin(math.pi * np.clip(tt / dur, 0.0, 1.0)) ** 1.5
        # Soft cloth/air body + crisp high paper brush + tiny organic fiber crackle impulses
        body = norm_peak(bandpass(rng.standard_normal(nt), 260.0, 1600.0, order=2)) * env * 0.52
        brush = norm_peak(bandpass(rng.standard_normal(nt), 2400.0, 7400.0, order=2)) * (env ** 2.0) * 0.38
        # Stochastic paper crinkle micro-pops
        crackle = np.zeros(nt, dtype=np.float64)
        for _ in range(28):
            pos = int(rng.uniform(0.08, 0.88) * nt)
            w = min(int(0.009 * SR), nt - pos)
            if w > 8:
                crackle[pos : pos + w] += rng.standard_normal(w) * np.exp(-np.arange(w) / (0.002 * SR)) * rng.uniform(0.3, 1.0)
        crackle = norm_peak(bandpass(crackle, 3000.0, 9500.0, order=2)) * env * 0.32
        sig = body + brush + crackle
        # Pan smoothly across stereo field along camera direction!
        pan_curve = np.linspace(-0.48 * pan_dir, 0.48 * pan_dir, nt)
        ang = (pan_curve + 1.0) * (math.pi * 0.25)
        i0 = int(round(t0 * SR))
        s0 = max(0, -i0)
        d0 = max(0, i0)
        length = min(nt - s0, len(L) - d0)
        if length > 0:
            L[d0 : d0 + length] += sig[s0 : s0 + length] * np.cos(ang[s0 : s0 + length]) * gain
            R[d0 : d0 + length] += sig[s0 : s0 + length] * np.sin(ang[s0 : s0 + length]) * gain

    def add_wax_seal_slam(t0: float, gain: float = 0.46):
        dur = 0.42
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        wood_thud = np.sin(2.0 * np.pi * 92.0 * tt * np.exp(-tt * 7.0)) * np.exp(-tt * 15.0)
        # Double wooden desk micro-bounce + seal press crunch
        click1 = norm_peak(bandpass(rng.standard_normal(nt), 650.0, 3400.0, order=2)) * np.exp(-tt * 55.0) * 0.65
        click2 = norm_peak(bandpass(rng.standard_normal(nt), 900.0, 4200.0, order=2)) * np.exp(-np.maximum(tt - 0.032, 0.0) * 65.0) * (tt >= 0.032) * 0.35
        add_stereo(L, R, wood_thud * 0.85 + click1 + click2, t0, gain=gain, pan=0.0)

    def add_quill_scratch(t0: float, dur: float = 0.65, gain: float = 0.16, pan: float = 0.12):
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.04, tt) * (1.0 - smoothstep(dur - 0.07, dur, tt))
        stroke_mod = 0.55 + 0.45 * np.abs(np.sin(2.0 * np.pi * 7.5 * tt))
        nib = norm_peak(bandpass(rng.standard_normal(nt), 2600.0, 8200.0, order=2)) * env * stroke_mod
        add_stereo(L, R, nib, t0, gain=gain, pan=pan)

    def add_chisel_and_stone(t0: float, dur: float = 3.6, gain: float = 0.24):
        """Heavy limestone sledge drag + authentic ringing copper-chisel strikes."""
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.4, tt) * (1.0 - smoothstep(dur - 0.6, dur, tt))
        rumble = norm_peak(bandpass(rng.standard_normal(nt), 48.0, 220.0, order=2)) * env * 0.78
        grit = norm_peak(bandpass(rng.standard_normal(nt), 1100.0, 3800.0, order=2)) * env * 0.22
        add_stereo(L, R, rumble + grit, t0, gain=gain, pan=-0.16)
        # 4 metallic copper chisel clinks spaced rhythmically
        for k, off in enumerate([0.35, 1.15, 1.98, 2.75]):
            if off < dur - 0.3:
                nc = int(0.32 * SR)
                tc = np.arange(nc) / SR
                f1 = 2380.0 + (k % 2) * 190.0
                ring = (
                    0.55 * np.sin(2.0 * np.pi * f1 * tc)
                    + 0.35 * np.sin(2.0 * np.pi * (f1 * 1.47) * tc)
                    + 0.22 * np.sin(2.0 * np.pi * (f1 * 2.13) * tc)
                ) * np.exp(-tc * 24.0)
                tap = norm_peak(bandpass(rng.standard_normal(nc), 1800.0, 6200.0, order=2)) * np.exp(-tc * 95.0) * 0.65
                add_stereo(L, R, ring * 0.42 + tap * 0.58, t0 + off, gain=0.16, pan=0.22 if k % 2 else -0.22)

    def add_tomb_slab_grind(t0: float, dur: float = 2.4, gain: float = 0.34):
        """Heavy ancient granite sarcophagus/tomb slab grinding open as we descend into Act 4."""
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.25, tt) * (1.0 - smoothstep(dur - 0.55, dur, tt))
        grind_lo = norm_peak(bandpass(rng.standard_normal(nt), 42.0, 185.0, order=3)) * env
        scrape_mid = norm_peak(bandpass(rng.standard_normal(nt), 320.0, 1150.0, order=2)) * env * (0.6 + 0.4 * np.sin(2.0 * np.pi * 4.2 * tt))
        add_stereo(L, R, grind_lo * 0.85 + scrape_mid * 0.35, t0, gain=gain, pan=0.0)

    # 1. Sub-bass drops layered beneath FluidSynth Timpani hits
    for t_b, g in [
        (0.15, 0.44), (16.45, 0.44), (38.30, 0.40), (68.60, 0.38),
        (94.60, 0.56), (106.40, 0.54), (122.55, 0.52), (145.65, 0.42), (164.95, 0.46),
    ]:
        add_sub_drop(t_b, gain=g)

    # 2. Directional Parchment Scroll Sweeps across all 9 camera push-through transitions
    for idx, (t_w, pdir) in enumerate([
        (21.12, 1.0), (37.65, 1.0), (50.95, 0.3), (68.10, -1.0), (79.05, -1.0),
        (94.00, 0.0), (112.18, 1.0), (126.95, 1.0), (149.95, -0.3),
    ]):
        add_organic_parchment_turn(t_w, gain=0.28, pan_dir=pdir)

    # 3. Wax Seal & Archival Stamp Slams
    for t_s in [6.20, 57.20, 107.00]:
        add_wax_seal_slam(t_s, gain=0.44)

    # 4. Fountain Quill / Burin Ink Scratches synced to SVG annotations
    for t_i, d_i in [
        (16.80, 0.72), (22.65, 1.05), (47.20, 0.60), (56.35, 0.55),
        (75.55, 0.65), (100.30, 0.85), (107.45, 0.80), (124.20, 0.55),
        (144.80, 0.70), (153.40, 1.05),
    ]:
        add_quill_scratch(t_i, dur=d_i, gain=0.16)

    # 5. Act 3 Pyramid Quarry Chisels & Limestone Sledge + Act 4 Grinding Granite Tomb Slab
    add_chisel_and_stone(42.75, dur=3.8, gain=0.25)
    add_chisel_and_stone(47.20, dur=3.2, gain=0.20)
    add_tomb_slab_grind(94.15, dur=2.6, gain=0.36)

    L, R = convolution_hall_reverb(L, R, rng, rt60=1.6, wet=0.24)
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
    print(f"Building Director's Cut v2 Audio ({total_dur:.2f}s @ {SR}Hz stereo)...")

    tmp_dir = os.path.join(base_dir, ".tmp_vo_cloud")
    os.makedirs(tmp_dir, exist_ok=True)
    rng = np.random.default_rng(2560)

    vo = await synth_vo_cues(cues_data, tmp_dir)
    n = len(vo)

    # Smooth RMS speech activity envelope for musical sidechain ducking
    sq = vo * vo
    rms = np.sqrt(np.convolve(sq, np.ones(int(0.075 * SR)) / int(0.075 * SR), mode="same"))
    speech_env = np.convolve(np.clip(rms / 0.042, 0.0, 1.0), np.ones(int(0.55 * SR)) / int(0.55 * SR), mode="same")
    speech_env = np.clip(speech_env * 1.48, 0.0, 1.0)
    music_duck = 1.0 - 0.58 * speech_env  # ducks orchestral score smoothly ~-7.5dB under narrator!

    musL, musR = render_fluidsynth_score(total_dur, tmp_dir, rng)
    ambL, ambR = generate_ambience_v2(total_dur, rng)
    sfxL, sfxR = generate_foley_sfx_v2(total_dur, rng)

    musL, musR = musL[:n], musR[:n]
    ambL, ambR = ambL[:n], ambR[:n]
    sfxL, sfxR = sfxL[:n], sfxR[:n]

    mixL = vo * 0.94 + musL * music_duck * 0.62 + ambL * (1.0 - 0.25 * speech_env) + sfxL * 0.78
    mixR = vo * 0.94 + musR * music_duck * 0.62 + ambR * (1.0 - 0.25 * speech_env) + sfxR * 0.78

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
        rf.write(f"Director's Cut v2 Master Audio Duration: {total_dur:.2f}s\n")
        rf.write(f"Voice: {cues_data['voice']} (rate={cues_data['rate']}, pitch={cues_data['pitch']})\n")
        rf.write("Orchestral Score: FluidSynth (FluidR3_GM) — Strings, Cello, Contrabass, Sitar/Oud, Harp, Shakuhachi/Ney, Choir, Timpani, Taiko + 2.1s Stereo Stone-Hall Convolution Reverb\n")
        rf.write("Foley & Ambience: Organic Parchment Scroll Sweeps, Copper Chisels, Stone Sledge, Granite Tomb Slab, Cavern Drops, Giza Desert Wind, Sub-Drops\n\n")
        rf.write(res.stderr[-1500:])
    print(f"Director's Cut v2 audio ready: {final_wav}")


if __name__ == "__main__":
    asyncio.run(main())
