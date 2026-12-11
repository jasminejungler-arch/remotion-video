#!/usr/bin/env python3
"""Master Netflix Prestige Historical Documentary Audio Engine
for 'Asal-Usul Nama Indonesia — Dark Museum / Chiaroscuro Cut' (48kHz stereo, 1:1 synced to Charon VO).

Layers:
  1. Indonesian Documentary VO (Google AI Studio Gemini TTS — Charon,
     scripts/charon-default-style.txt: commanding, rich vocal modulation, dramatic pause).
  2. FluidSynth (FluidR3_GM) Prestige Historical Drama Score
     (D Minor chiaroscuro intrigue -> Bb/A tension -> Triumphant D Major Sumpah Pemuda 1928):
     String Ensemble, Tremolo Strings, Solo Cello, Contrabass, Dark Grand Piano Ostinato,
     French Horn, Choir Aahs & Deep Timpani + 2.7s Prestige Cinema Hall Reverb.
  3. Atmospheric Dark Museum & 1850 Colonial Night Ambience (warm low room air + midnight harbor wind).
  4. Precision Cinema Foley & Sound Design locked 1:1 to cues.json:
     deep sub-cinema chapter impacts, heavy cast-iron 1850 letterpress stamps, ruby nib slash,
     molten gold-crimson U -> O ignition whoosh & harmonic chime, and 1928 sovereign climax swell.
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
                            rt60: float = 2.7, wet: float = 0.31) -> tuple[np.ndarray, np.ndarray]:
    ir_len = int(rt60 * SR)
    t_ir = np.arange(ir_len, dtype=np.float64) / SR
    decay = np.exp(-6.907755 * t_ir / rt60) * smoothstep(0.0, 0.028, t_ir)
    irL = lowpass(rng.standard_normal(ir_len) * decay, 3900.0, order=2)
    irR = lowpass(rng.standard_normal(ir_len) * decay, 3900.0, order=2)
    for ms, gL, gR in [(24, 0.34, 0.14), (52, 0.16, 0.32), (88, 0.22, 0.12), (136, 0.12, 0.20)]:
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


def build_netflix_prestige_midi(a: dict, midi_path: str):
    """Netflix Prestige Historical Drama Score (D Minor brooding intrigue -> Triumphant D Major 1928)."""
    m = MiniMidi()
    total = a["total"]
    sec = a["sec"]
    p = a["p"]

    tr_str = m.new_track()   # ch 0: String Ensemble (48)
    tr_cel = m.new_track()   # ch 1: Solo Cello (42)
    tr_trm = m.new_track()   # ch 2: Tremolo Strings (44) — tension shimmer
    tr_bas = m.new_track()   # ch 3: Contrabass (43)
    tr_pno = m.new_track()   # ch 4: Acoustic Grand Piano (0) — dark brooding pulse
    tr_chr = m.new_track()   # ch 5: Choir Aahs (52) — prestige cinema lift
    tr_hrn = m.new_track()   # ch 6: French Horn (60) — dark noble brass
    tr_tim = m.new_track()   # ch 7: Timpani (47)

    progs = [
        (tr_str, 0, 48), (tr_cel, 1, 42), (tr_trm, 2, 44), (tr_bas, 3, 43),
        (tr_pno, 4, 0), (tr_chr, 5, 52), (tr_hrn, 6, 60), (tr_tim, 7, 47),
    ]
    pans = [
        (tr_str, 0, 64), (tr_cel, 1, 46), (tr_trm, 2, 82), (tr_bas, 3, 64),
        (tr_pno, 4, 54), (tr_chr, 5, 64), (tr_hrn, 6, 74), (tr_tim, 7, 56),
    ]
    for tr, ch, pg in progs:
        m.program(tr, ch, pg, 0.0)
        m.cc(tr, ch, 7, 108, 0.0)
        m.cc(tr, ch, 91, 62, 0.0)
    for tr, ch, pn in pans:
        m.cc(tr, ch, 10, pn, 0.0)

    t_p0b = float(p["p0_b"]["start"])
    t_p1b = float(p["p1_b"]["start"])
    t_p1d = float(p["p1_d"]["start"])
    t_p2c = float(p["p2_c"]["start"])
    t_p3b = float(p["p3_b"]["start"])
    t_p3c = float(p["p3_c"]["start"])
    t_p3d = float(p["p3_d"]["start"])
    t_p4b = float(p["p4_b"]["start"])
    t_p4d = float(p["p4_d"]["start"])

    # Prestige Drama Harmonic Arc: D Minor (dark archive) -> BbMaj7/Gm -> A7 tension (U->O) -> Sovereign D Major!
    blocks = [
        (0.0, t_p0b, 38, [50, 57, 62, 65], 66),              # Dm (dark mystery hook)
        (t_p0b, sec[0][1], 36, [48, 55, 60, 64], 68),        # C/D -> Am7 color
        (sec[1][0], t_p1b, 34, [46, 53, 57, 62], 68),        # BbMaj7
        (t_p1b, t_p1d, 31, [43, 50, 55, 58], 70),            # Gm9
        (t_p1d, sec[1][1], 33, [45, 52, 57, 61], 72),        # A7 (two names proposed)
        (sec[2][0], t_p2c, 38, [50, 57, 60, 65], 74),        # Dm7 (irony tension)
        (t_p2c, sec[2][1], 34, [46, 53, 58, 62], 70),        # Bb
        (sec[3][0], t_p3b, 31, [43, 50, 55, 60], 72),        # Gsus4 (Logan enters)
        (t_p3b, t_p3d, 33, [45, 52, 57, 61], 76),            # A7 build (u -> o!)
        (t_p3d, sec[3][1], 38, [50, 54, 57, 62, 66], 82),    # D Major ignition ("lahirlah Indonesia"!)
        (sec[4][0], t_p4b, 35, [47, 54, 59, 62], 74),        # Bm (Adolf Bastian 1884)
        (t_p4b, t_p4d, 31, [43, 50, 55, 59], 80),            # G Major (Suwardi & Perhimpunan)
        (t_p4d, total - 0.7, 38, [50, 54, 57, 62, 69], 88),  # Grand Sovereign D Major (Sumpah Pemuda 1928!)
    ]
    for t0, t1, bn, chd, vel in blocks:
        dur = max(0.3, t1 - t0)
        m.note(tr_bas, 3, bn, vel + 6, t0, dur - 0.08)
        for i, n_ in enumerate(chd):
            m.note(tr_str, 0, n_, vel - 4 + (i % 2) * 3, t0 + i * 0.045, dur - 0.08)

    # Brooding Max Richter / Hans Zimmer Minimalist Dark Piano Ostinato
    dm_ost = [62, 57, 53, 57, 62, 60, 57, 53]
    dmaj_ost = [62, 57, 54, 57, 66, 62, 57, 54]
    t = 0.50
    step = 0
    while t < total - 2.4:
        pat = dmaj_ost if (t >= t_p3d and t < sec[3][1]) or (t >= t_p4b) else dm_ost
        vel_p = 50 if step % 4 == 0 else 38
        m.note(tr_pno, 4, pat[step % 8], vel_p, t, 0.56)
        if step % 8 == 0:
            m.note(tr_pno, 4, pat[step % 8] - 24, 52, t, 1.55)
        t += 0.46
        step += 1

    # Deep Expressive Solo Cello Motif (dynamically anchored to cues.json)
    cello_mel = [
        (0.40, 50, 2.0, 70), (2.6, 53, 1.9, 72), (t_p0b + 0.1, 57, 2.8, 74),
        (sec[1][0] + 0.2, 50, 2.4, 70), (sec[1][0] + 2.8, 53, 2.2, 72), (t_p1b + 0.2, 55, 2.6, 74),
        (sec[2][0] + 0.15, 53, 2.2, 76), (t_p2c, 50, 2.0, 72),
        (sec[3][0] + 0.2, 55, 2.6, 74), (t_p3b, 57, 1.4, 76), (t_p3c, 61, 2.8, 80), (t_p3d, 62, 2.2, 84),
        (sec[4][0] + 0.2, 59, 2.8, 74), (t_p4b, 62, 2.6, 78), (t_p4d, 66, 4.4, 86),
    ]
    for t0, pit, d, v in cello_mel:
        if t0 < total - 1.0:
            m.note(tr_cel, 1, pit, v, t0, min(d, total - t0 - 0.5))

    # Tremolo Strings Suspense Shimmer during Irony & U -> O transformation
    for t0, t1, pit, v in [
        (sec[2][0], sec[2][1], 69, 48),
        (t_p3b, t_p3d, 69, 56),
        (t_p3b + 1.0, t_p3d, 73, 52),
    ]:
        m.note(tr_trm, 2, pit, v, t0, max(0.4, t1 - t0 - 0.05))

    # Dark Noble French Horn Swells
    for t0, pit, d, v in [
        (t_p0b, 50, 3.4, 68),
        (sec[2][0], 53, 2.6, 70),
        (t_p3c, 57, 3.2, 74),
        (t_p3d, 62, 3.0, 80),
        (t_p4b, 55, 3.4, 78),
        (t_p4d, 62, 6.2, 86),
    ]:
        m.note(tr_hrn, 6, pit, v, t0, min(d, total - t0 - 0.5))

    # Ethereal Choir Aahs lift at Birth of "Indonesia" & Grand Sumpah Pemuda 1928 Finale
    for t0, d, chd, v in [
        (t_p3d, 3.2, [62, 66, 69], 62),
        (t_p4d, 6.4, [62, 66, 69, 74], 72),
    ]:
        for pit in chd:
            m.note(tr_chr, 5, pit, v, t0, min(d, total - t0 - 0.5))

    # Ceremonial Deep Timpani Hits
    for t0, pit, v in [
        (0.35, 38, 76), (t_p0b, 38, 74), (sec[1][0], 34, 70),
        (sec[2][0], 38, 78), (sec[3][0], 31, 74), (t_p3c, 45, 76),
        (t_p3d, 38, 88), (sec[4][0], 35, 74), (t_p4d, 38, 92),
        (t_p4d + 1.6, 45, 82), (t_p4d + 3.2, 38, 88),
    ]:
        if t0 < total - 0.9:
            m.note(tr_tim, 7, pit, v, t0, 1.0)

    m.save(midi_path)


def render_fluidsynth_score(a: dict, tmp_dir: str, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    total = a["total"]
    sf2 = next((c for c in SF2_CANDIDATES if os.path.exists(c)), None)
    if not sf2:
        raise FileNotFoundError(f"SoundFont not found in {SF2_CANDIDATES}")
    midi_path = os.path.join(tmp_dir, "indonesia_netflix.mid")
    wav_path = os.path.join(tmp_dir, "indonesia_netflix_raw.wav")
    build_netflix_prestige_midi(a, midi_path)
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
    L, R = convolution_hall_reverb(L, R, rng, rt60=2.7, wet=0.31)
    t = np.arange(n, dtype=np.float64) / SR
    fade_io = smoothstep(0.0, 0.9, t) * (1.0 - smoothstep(total - 2.0, total - 0.1, t))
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
    warmth = bandpass(vo, 130.0, 310.0, order=2) * 0.12
    presence = bandpass(vo, 2700.0, 5200.0, order=2) * 0.09
    return norm_peak(vo + warmth + presence, 0.90)


def generate_museum_ambience(a: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Deep dark museum hall air + subtle 1850 midnight colonial harbor hush."""
    total = a["total"]
    n = int(math.ceil(total * SR))
    t = np.arange(n, dtype=np.float64) / SR
    n1, n2 = rng.standard_normal(n), rng.standard_normal(n)
    roomL = norm_peak(lowpass(n1, 145.0, order=2)) * 0.022
    roomR = norm_peak(lowpass(n2, 150.0, order=2)) * 0.022
    harbor_env = 1.0 - smoothstep(13.8, 17.5, t)
    harbL = norm_peak(bandpass(n1, 140.0, 640.0, order=2)) * (0.55 + 0.45 * np.sin(2.0 * np.pi * 0.14 * t)) * 0.024 * harbor_env
    harbR = norm_peak(bandpass(n2, 150.0, 680.0, order=2)) * (0.55 + 0.45 * np.sin(2.0 * np.pi * 0.13 * t + 1.1)) * 0.024 * harbor_env
    fade_io = smoothstep(0.0, 0.8, t) * (1.0 - smoothstep(total - 1.6, total, t))
    return (roomL + harbL) * fade_io, (roomR + harbR) * fade_io


def generate_netflix_sfx(a: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Netflix Prestige Cinema sub-impacts, heavy cast-iron press clacks, ruby slash & molten gold U->O ignition."""
    total = a["total"]
    sec = a["sec"]
    p = a["p"]
    n = int(math.ceil(total * SR))
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)

    def add_sub_boom(t0: float, f0: float = 64.0, gain: float = 0.36):
        """Deep prestige documentary low-end chapter boom."""
        dur = 1.55
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        freq = f0 * (0.65 + 0.35 * np.exp(-tt * 3.8))
        phase = 2.0 * np.pi * np.cumsum(freq) / SR
        body = np.sin(phase) * smoothstep(0.0, 0.018, tt) * np.exp(-tt * 2.4)
        air = norm_peak(lowpass(rng.standard_normal(nt), 240.0, order=2)) * np.exp(-tt * 4.2) * 0.32
        add_stereo(L, R, norm_peak(body + air), t0, gain=gain, pan=0.0)

    def add_cinema_whoosh(t0: float, dur: float = 0.72, gain: float = 0.28, pan_dir: float = 1.0):
        """Velvety dark spotlight sweep whoosh between museum chapters."""
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = np.sin(math.pi * np.clip(tt / dur, 0.0, 1.0)) ** 1.45
        low_sw = norm_peak(bandpass(rng.standard_normal(nt), 110.0, 480.0, order=2)) * 0.65
        hi_sw = norm_peak(bandpass(rng.standard_normal(nt), 850.0, 3200.0, order=2)) * 0.35
        sig = (low_sw + hi_sw) * env
        pan_c = np.linspace(-0.45 * pan_dir, 0.45 * pan_dir, nt)
        ang = (pan_c + 1.0) * (math.pi * 0.25)
        i0 = int(round(t0 * SR))
        s0, d0 = max(0, -i0), max(0, i0)
        length = min(nt - s0, len(L) - d0)
        if length > 0:
            L[d0 : d0 + length] += sig[s0 : s0 + length] * np.cos(ang[s0 : s0 + length]) * gain
            R[d0 : d0 + length] += sig[s0 : s0 + length] * np.sin(ang[s0 : s0 + length]) * gain

    def add_iron_stamp(t0: float, gain: float = 0.34, pan: float = 0.0):
        """Heavy cast-iron 1850 letterpress metal block impact with faint metallic ring."""
        nt = int(0.38 * SR)
        tt = np.arange(nt) / SR
        clack = norm_peak(bandpass(rng.standard_normal(nt), 850.0, 3600.0, order=2)) * np.exp(-tt * 55.0)
        thump = np.sin(2.0 * np.pi * 88.0 * tt * np.exp(-tt * 5.0)) * np.exp(-tt * 14.0)
        ring = np.sin(2.0 * np.pi * 1180.0 * tt) * np.exp(-tt * 16.0) * 0.22
        add_stereo(L, R, norm_peak(thump * 0.78 + clack * 0.55 + ring), t0, gain=gain, pan=pan)

    def add_ruby_slash(t0: float, dur: float = 0.42, gain: float = 0.28, pan: float = 0.0):
        """Crisp dramatic ink-blade slash across 'INDUNESIA' / letter 'U'."""
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.04, tt) * np.exp(-tt * 6.5)
        swish = norm_peak(bandpass(rng.standard_normal(nt), 1600.0, 6800.0, order=3))
        bite = np.sin(2.0 * np.pi * 420.0 * tt * np.exp(-tt * 4.0)) * np.exp(-tt * 18.0) * 0.35
        add_stereo(L, R, norm_peak(swish * env + bite), t0, gain=gain, pan=pan)

    def add_golden_ignition(t0: float, f0: float = 587.33, gain: float = 0.30):
        """Radiant molten-gold harmonic shimmer & resonant bell on U->O and Indonesia reveal."""
        dur = 3.0
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.014, tt) * np.exp(-tt * 1.25)
        tone = (
            0.52 * np.sin(2.0 * np.pi * f0 * tt)
            + 0.28 * np.sin(2.0 * np.pi * (f0 * 1.5) * tt) * np.exp(-tt * 0.9)
            + 0.16 * np.sin(2.0 * np.pi * (f0 * 2.0) * tt) * np.exp(-tt * 1.4)
            + 0.08 * np.sin(2.0 * np.pi * (f0 * 3.0) * tt) * np.exp(-tt * 2.2)
        ) * env
        shimmer = norm_peak(bandpass(rng.standard_normal(nt), 2800.0, 7600.0, order=2)) * smoothstep(0.0, 0.12, tt) * np.exp(-tt * 2.6) * 0.22
        add_stereo(L, R, norm_peak(tone + shimmer), t0, gain=gain, pan=0.0)

    # Chapter spotlight sweeps & deep documentary booms
    add_sub_boom(0.28, f0=62.0, gain=0.34)
    add_sub_boom(float(p["p0_b"]["start"]) + 3.65, f0=58.0, gain=0.34)  # 1850 stamp
    for idx, b in enumerate([1, 2, 3, 4]):
        add_cinema_whoosh(sec[b][0] - 0.30, dur=0.68, gain=0.26, pan_dir=1.0 if idx % 2 == 0 else -1.0)
        add_sub_boom(sec[b][0], f0=60.0 if b != 2 else 55.0, gain=0.32)

    # Cast-iron metal letterpress block impacts
    for ts, pn in [
        (float(p["p1_b"]["start"]) + 0.10, 0.0),
        (float(p["p1_d"]["start"]) + 0.08, -0.14),
        (float(p["p1_d"]["start"]) + 0.90, 0.14),
        (float(p["p4_a"]["start"]) + 0.20, -0.10),
        (float(p["p4_b"]["start"]) + 0.12, 0.10),
        (float(p["p4_c"]["start"]) + 0.10, 0.0),
    ]:
        add_iron_stamp(ts, gain=0.30, pan=pn)

    # Ruby slashes: Earl rejects Indunesia & Logan slashes U
    add_ruby_slash(float(p["p2_a"]["start"]) + 1.50, dur=0.42, gain=0.30, pan=-0.10)
    add_ruby_slash(float(p["p3_c"]["start"]) + 0.95, dur=0.40, gain=0.32, pan=0.0)

    # Molten Gold Ignition on "O", "lahirlah kata Indonesia" & "Sumpah Pemuda 1928"
    add_golden_ignition(float(p["p3_c"]["start"]) + 1.55, f0=587.33, gain=0.28)  # D5
    add_sub_boom(float(p["p3_d"]["start"]), f0=55.0, gain=0.38)
    add_golden_ignition(float(p["p3_d"]["start"]) + 0.05, f0=880.00, gain=0.26)  # A5
    add_sub_boom(float(p["p4_d"]["start"]) + 0.95, f0=52.0, gain=0.40)
    add_golden_ignition(float(p["p4_d"]["start"]) + 1.00, f0=1174.66, gain=0.26) # D6

    L, R = convolution_hall_reverb(L, R, rng, rt60=2.4, wet=0.26)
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
    print(f"Building Asal-Usul Indonesia (Netflix Chiaroscuro Cut) Audio ({total:.2f}s @ {SR}Hz stereo, Voice={cues_data['voice']})...")

    tmp_dir = os.path.join(base_dir, ".tmp_vo_cloud")
    os.makedirs(tmp_dir, exist_ok=True)
    rng = np.random.default_rng(18502028)

    vo = load_vo_cues(base_dir, cues_data)
    n = len(vo)

    sq = vo * vo
    rms = np.sqrt(np.convolve(sq, np.ones(int(0.075 * SR)) / int(0.075 * SR), mode="same"))
    speech_env = np.convolve(np.clip(rms / 0.040, 0.0, 1.0), np.ones(int(0.42 * SR)) / int(0.42 * SR), mode="same")
    speech_env = np.clip(speech_env * 1.50, 0.0, 1.0)
    music_duck = 1.0 - 0.58 * speech_env

    musL, musR = render_fluidsynth_score(anchors, tmp_dir, rng)
    ambL, ambR = generate_museum_ambience(anchors, rng)
    sfxL, sfxR = generate_netflix_sfx(anchors, rng)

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
        rf.write(f"Asal-Usul Nama Indonesia (Netflix Dark Museum Cut) Master Audio: {total:.2f}s\n")
        rf.write(f"Voice: {cues_data.get('provider')} — {cues_data['voice']} ({cues_data.get('style_file')})\n")
        rf.write("Orchestral Score: FluidSynth (FluidR3_GM) — D Minor Prestige Historical Drama -> Sovereign D Major 1928: Strings, Tremolo Strings, Solo Cello, Contrabass, Dark Grand Piano Ostinato, French Horn, Choir Aahs & Deep Timpani + 2.7s Cinema Hall Reverb\n")
        rf.write("Sound Design & Ambience: Deep Sub-Cinema Booms, Spotlight Whooshes, 1850 Cast-Iron Letterpress Impacts, Ruby Slash, Molten Gold U -> O Ignition & Midnight Colonial Hall Room Tone\n\n")
        rf.write(res.stderr[-1500:])
    print(f"Master audio ready: {final_wav}")


if __name__ == "__main__":
    asyncio.run(main())
