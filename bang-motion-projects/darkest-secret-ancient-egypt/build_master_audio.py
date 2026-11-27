#!/usr/bin/env python3
"""Master Documentary Audio Composer & Mixer for 'The Darkest Secret of Ancient Egypt'.

Runs on GitHub Cloud Actions (Python 3.12 + edge-tts + numpy + scipy + ffmpeg):
  1. Synthesizes all 29 English cues via edge-tts (en-US-ChristopherNeural, Rate +3%, Pitch -2Hz)
     with automatic retries and pins every clip to its EXACT millisecond start in cues.json.
  2. Composes an original 48kHz stereo Dark Egyptian Documentary Score in D Hijaz / Phrygian Dominant
     (bowed contrabass/cello drones, Karplus-Strong plucked oud motifs, breathy ney flute melodies,
     ceremonial frame drum pulses, and lush cavernous hall reverb).
  3. Generates dynamic atmospheric ambience (Giza desert wind shifting into deep subterranean tomb
     resonance during Act 4 Turning Point).
  4. Places precision-synced SFX locked to animation beats (parchment push-through whooshes,
     cinematic sub-bass booms, archival wax seal / stamp thumps, engraving ink scratches,
     limestone hauling rumble, and golden relic harmonic shimmers).
  5. Mixes with smooth RMS VO sidechain ducking and masters to broadcast -14 LUFS via ffmpeg.
"""
import asyncio
import json
import math
import os
import subprocess
import wave
import edge_tts
import numpy as np
from scipy.signal import butter, sosfilt

SR = 48000


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    u = np.clip((x - e0) / max(e1 - e0, 1e-9), 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


def bandpass(sig: np.ndarray, lo: float, hi: float, order: int = 3) -> np.ndarray:
    lo = max(12.0, min(lo, SR * 0.45))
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


def stereo_reverb(L: np.ndarray, R: np.ndarray, wet: float = 0.32) -> tuple[np.ndarray, np.ndarray]:
    """Rich multi-tap stereo temple/hall reverb (pure vectorized numpy — fast & lush)."""
    outL = L.copy()
    outR = R.copy()
    taps = [
        (0.037, 0.34, 0.14),
        (0.071, 0.16, 0.30),
        (0.119, 0.24, 0.12),
        (0.183, 0.10, 0.22),
        (0.277, 0.16, 0.09),
        (0.391, 0.08, 0.14),
        (0.547, 0.10, 0.06),
        (0.761, 0.05, 0.08),
    ]
    n = len(L)
    revL = np.zeros(n, dtype=np.float64)
    revR = np.zeros(n, dtype=np.float64)
    for sec, gL, gR in taps:
        d = int(sec * SR)
        if d < n:
            revL[d:] += L[: n - d] * gL + R[: n - d] * (gR * 0.45)
            revR[d:] += R[: n - d] * gR + L[: n - d] * (gL * 0.45)
    revL = lowpass(revL, 3400.0, order=2)
    revR = lowpass(revR, 3400.0, order=2)
    return outL + revL * wet, outR + revR * wet


def karplus_strong_oud(freq: float, dur: float, rng: np.random.Generator, brightness: float = 0.48) -> np.ndarray:
    """Organic plucked Egyptian oud/lyre tone via damped Karplus-Strong waveguide."""
    n = int(dur * SR)
    period = max(8, int(round(SR / freq)))
    # Warm plucked excitation burst (filtered noise + soft body transient)
    buf = lowpass(rng.standard_normal(period), min(3200.0, freq * 8.0), order=2)
    buf = norm_peak(buf, 0.9)
    out = np.zeros(n, dtype=np.float64)
    decay = 0.9968 if freq < 260 else 0.9952
    idx = 0
    for i in range(n):
        nxt = (idx + 1) % period
        val = buf[idx]
        out[i] = val
        buf[idx] = decay * (brightness * val + (1.0 - brightness) * buf[nxt])
        idx = nxt
    env = np.minimum(1.0, np.arange(n) / (0.006 * SR)) * np.exp(-np.arange(n) / (dur * 0.52 * SR))
    return out * env


def ney_flute_note(freq: float, dur: float, rng: np.random.Generator) -> np.ndarray:
    """Haunting breathy Middle-Eastern ney flute note with gentle expressive vibrato."""
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    vib = 1.0 + 0.0085 * np.sin(2.0 * np.pi * 4.8 * t) * smoothstep(0.25, 0.8, t)
    # Subtle micro-glide into pitch at start
    glide = 1.0 - 0.025 * np.exp(-t * 14.0)
    ph = np.cumsum(2.0 * np.pi * freq * vib * glide / SR)
    tone = 0.72 * np.sin(ph) + 0.22 * np.sin(2.0 * ph + 0.4) + 0.08 * np.sin(3.0 * ph)
    breath = bandpass(rng.standard_normal(n), freq * 0.85, min(freq * 3.8, 6500.0), order=2)
    breath = norm_peak(breath, 0.24)
    atk = smoothstep(0.0, min(0.32, dur * 0.35), t)
    rel = 1.0 - smoothstep(max(0.0, dur - 0.45), dur, t)
    return (tone + breath) * atk * rel


def add_stereo(L: np.ndarray, R: np.ndarray, sig: np.ndarray, t0: float, gain: float = 1.0, pan: float = 0.0):
    """Mix mono signal into stereo buffers at timestamp t0 with constant-power pan (-1..+1)."""
    i0 = int(round(t0 * SR))
    if i0 >= len(L) or i0 + len(sig) <= 0:
        return
    s0 = max(0, -i0)
    d0 = max(0, i0)
    length = min(len(sig) - s0, len(L) - d0)
    if length <= 0:
        return
    ang = (pan + 1.0) * (math.pi * 0.25)
    gL = math.cos(ang) * gain
    gR = math.sin(ang) * gain
    seg = sig[s0 : s0 + length]
    L[d0 : d0 + length] += seg * gL
    R[d0 : d0 + length] += seg * gR


def decode_audio_to_f32(path: str) -> np.ndarray:
    """Decode any MP3/WAV file cleanly to 48kHz mono float64 numpy array using ffmpeg."""
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", path,
        "-ac", "1", "-ar", str(SR), "-f", "f32le", "pipe:1"
    ]
    raw = subprocess.check_output(cmd)
    return np.frombuffer(raw, dtype=np.float32).astype(np.float64)


async def synth_vo_cues(cues_data: dict, tmp_dir: str) -> np.ndarray:
    os.makedirs(tmp_dir, exist_ok=True)
    voice = cues_data["voice"]
    rate = cues_data["rate"]
    pitch = cues_data["pitch"]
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
        # Gentle 10ms fade-in/out on clip boundaries
        fade = min(int(0.012 * SR), len(clip) // 4)
        if fade > 0:
            clip[:fade] *= np.linspace(0.0, 1.0, fade)
            clip[-fade:] *= np.linspace(1.0, 0.0, fade)
        i0 = int(round(float(cue["start"]) * SR))
        end_idx = min(n_total, i0 + len(clip))
        if i0 < n_total:
            vo[i0:end_idx] += clip[: end_idx - i0]

    # Warm broadcast documentary voice polish: clean rumble below 70Hz, warm soft limiter
    vo = highpass(vo, 70.0, order=2)
    vo = norm_peak(vo, 0.86)
    return vo


def compose_egyptian_score(total_dur: float, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Original Dark Egyptian Documentary Score in D Hijaz (D, Eb, F#, G, A, Bb, C, D)."""
    n = int(math.ceil(total_dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)

    # 1. Bowed Low Cello / Contrabass Drone evolving across all 6 documentary acts
    # Harmonic root changes per narrative act (D2=73.42, C2=65.41, Bb1=58.27, Eb2=77.78, A1=55.0)
    root = np.full(n, 73.42, dtype=np.float64)
    sections = [
        (0.0, 21.9, 73.42),     # Hook: D2 (mysterious anchor)
        (21.9, 38.4, 73.42),    # Intro: D2 (regal, majestic)
        (38.4, 51.6, 65.41),    # Labor: C2 (heavy monumental weight)
        (51.6, 68.7, 73.42),    # Myth vs Fact: D2 (investigative)
        (68.7, 79.8, 58.27),    # Exhaustion & Death: Bb1 (somber)
        (79.8, 94.8, 65.41),    # Social Divide: C2 (tension)
        (94.8, 127.7, 55.00),   # Turning Point (Tombs): A1 -> dark Phrygian dominant gravity!
        (127.7, 150.8, 58.27),  # Big Picture: Bb1 -> emotional swell
        (150.8, total_dur, 73.42),  # Ending: resolves back to D2
    ]
    for s0, s1, f_hz in sections:
        m = (t >= s0) & (t < s1)
        root[m] = f_hz
    # Smooth pitch transitions over 1.2s so drone glides like real orchestral cellos
    win = int(1.0 * SR)
    kernel = np.ones(win) / win
    root_smooth = np.convolve(root, kernel, mode="same")
    root_smooth[:win] = sections[0][2]
    root_smooth[-win:] = sections[-1][2]

    vib_l = 1.0 + 0.0028 * np.sin(2.0 * np.pi * 0.22 * t)
    vib_r = 1.0 + 0.0031 * np.sin(2.0 * np.pi * 0.19 * t + 1.2)
    phL = np.cumsum(2.0 * np.pi * root_smooth * vib_l / SR)
    phR = np.cumsum(2.0 * np.pi * root_smooth * 1.0025 * vib_r / SR)

    celloL = (
        0.55 * np.sin(phL)
        + 0.30 * np.sin(2.0 * phL + 0.3)
        + 0.16 * np.sin(3.0 * phL + 0.7)
        + 0.08 * np.sin(4.0 * phL)
    )
    celloR = (
        0.55 * np.sin(phR)
        + 0.30 * np.sin(2.0 * phR + 0.9)
        + 0.16 * np.sin(3.0 * phR + 0.2)
        + 0.08 * np.sin(4.0 * phR)
    )
    # Add fifth & dark Hijaz upper string shimmer pad during emotional acts
    fifth_ph = np.cumsum(2.0 * np.pi * (root_smooth * 1.4983) / SR)
    pad_swell = (
        0.45
        + 0.25 * np.sin(2.0 * np.pi * 0.055 * t)
        + 0.35 * smoothstep(93.0, 99.0, t) * (1.0 - smoothstep(127.0, 132.0, t))
        + 0.30 * smoothstep(130.0, 142.0, t) * (1.0 - smoothstep(166.0, 174.0, t))
    )
    fade_io = smoothstep(0.0, 2.2, t) * (1.0 - smoothstep(total_dur - 4.0, total_dur - 0.1, t))
    L += lowpass(celloL + 0.22 * np.sin(fifth_ph), 520.0, order=2) * 0.24 * pad_swell * fade_io
    R += lowpass(celloR + 0.22 * np.sin(fifth_ph + 0.5), 520.0, order=2) * 0.24 * pad_swell * fade_io

    # 2. Plucked Egyptian Oud Arpeggios (D Hijaz scale: D3=146.83, Eb3=155.56, F#3=185.0, G3=196.0, A3=220.0, Bb3=233.08, C4=261.63, D4=293.66)
    hijaz = [146.83, 155.56, 185.00, 196.00, 220.00, 233.08, 261.63, 293.66, 311.13, 369.99]
    patterns = [
        [0, 4, 2, 1, 0, 4, 5, 4],      # Classic haunting Hijaz motif
        [0, 2, 4, 7, 5, 4, 2, 1],      # Regal ascending descent
        [4, 5, 7, 5, 4, 2, 1, 0],      # Tense minor downward cadence
        [0, 1, 4, 2, 0, 5, 4, 2],      # Tomb dark mystery
    ]
    oud_L = np.zeros(n, dtype=np.float64)
    oud_R = np.zeros(n, dtype=np.float64)
    step = 0.72  # dignified documentary pulse (~83 BPM)
    t_note = 1.2
    idx_n = 0
    while t_note < total_dur - 4.5:
        # Leave space right before biggest dramatic silence (around 120-124s and 163-166s)
        if not ((119.5 < t_note < 123.5) or (161.5 < t_note < 165.0)):
            pat_id = 3 if (94.0 <= t_note < 127.0) else (2 if (68.0 <= t_note < 94.0) else (idx_n // 16) % 2)
            note_idx = patterns[pat_id][idx_n % 8]
            freq = hijaz[note_idx]
            dur = 1.45 if (idx_n % 4 == 0) else 0.95
            # Slight dynamic intensity arc
            vel = 0.22 if (idx_n % 4 == 0) else 0.14
            if t_note > 151.0:
                vel *= 0.85
            pluck = karplus_strong_oud(freq, dur, rng, brightness=0.45)
            pan = -0.32 if (idx_n % 2 == 0) else 0.28
            add_stereo(oud_L, oud_R, pluck, t_note, gain=vel, pan=pan)
        idx_n += 1
        t_note += step * (1.5 if idx_n % 8 == 0 else 1.0)

    oud_L, oud_R = stereo_reverb(oud_L, oud_R, wet=0.42)
    L += oud_L
    R += oud_R

    # 3. Haunting Breathy Ney Flute Phrases during atmospheric transitions & emotional peaks
    ney_phrases = [
        # (start_t, [(freq, dur, gap), ...], gain, pan)
        (16.8, [(587.33, 1.8, 0.1), (622.25, 1.1, 0.1), (587.33, 2.2, 0.0)], 0.13, 0.25),
        (34.5, [(440.00, 1.5, 0.08), (466.16, 1.2, 0.08), (369.99, 2.1, 0.0)], 0.12, -0.25),
        (95.2, [(440.00, 2.1, 0.12), (466.16, 1.4, 0.10), (440.00, 1.8, 0.12), (369.99, 2.5, 0.0)], 0.15, 0.18),
        (113.5, [(587.33, 1.9, 0.12), (523.25, 1.4, 0.10), (466.16, 1.8, 0.10), (440.00, 2.4, 0.0)], 0.14, -0.20),
        (145.5, [(466.16, 1.6, 0.10), (440.00, 1.8, 0.10), (369.99, 2.4, 0.0)], 0.13, 0.20),
        (166.0, [(587.33, 2.0, 0.12), (466.16, 1.6, 0.12), (440.00, 2.2, 0.12), (293.66, 3.6, 0.0)], 0.14, 0.0),
    ]
    ney_L = np.zeros(n, dtype=np.float64)
    ney_R = np.zeros(n, dtype=np.float64)
    for t0, notes, g, pan in ney_phrases:
        tc = t0
        for f_hz, d_s, gap in notes:
            add_stereo(ney_L, ney_R, ney_flute_note(f_hz, d_s, rng), tc, gain=g, pan=pan)
            tc += d_s + gap
    ney_L, ney_R = stereo_reverb(ney_L, ney_R, wet=0.55)
    L += ney_L
    R += ney_R

    # 4. Ceremonial Frame Drum / Bendir Pulse during Main Story Labor (38-93s) & Turning Point (95-126s)
    drum_L = np.zeros(n, dtype=np.float64)
    drum_R = np.zeros(n, dtype=np.float64)
    t_beat = 38.4
    b_idx = 0
    while t_beat < 149.0:
        if (38.4 <= t_beat < 51.0) or (69.0 <= t_beat < 93.8) or (95.0 <= t_beat < 126.5) or (134.0 <= t_beat < 148.5):
            accent = (b_idx % 4 == 0)
            dur = 0.42 if accent else 0.24
            nt = int(dur * SR)
            tt = np.arange(nt) / SR
            f0 = 72.0 if accent else 118.0
            f_env = f0 * (1.0 + 0.45 * np.exp(-tt * 28.0))
            body = np.sin(np.cumsum(2.0 * np.pi * f_env / SR)) * np.exp(-tt * (7.5 if accent else 13.0))
            skin = bandpass(rng.standard_normal(nt), 240.0, 1400.0, order=2) * np.exp(-tt * 38.0) * 0.25
            hit = (body + skin) * (0.26 if accent else 0.13)
            add_stereo(drum_L, drum_R, hit, t_beat, gain=1.0, pan=-0.12 if accent else 0.14)
        b_idx += 1
        t_beat += 0.72
    drum_L, drum_R = stereo_reverb(drum_L, drum_R, wet=0.30)
    L += drum_L
    R += drum_R

    return L, R


def generate_ambience(total_dur: float, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Dynamic stereo Giza Desert Wind transitioning into Deep Subterranean Tomb Resonance in Act 4."""
    n = int(math.ceil(total_dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    n1 = rng.standard_normal(n)
    n2 = rng.standard_normal(n)

    # Warm desert wind gusts (slowly modulating stereo breeze)
    windL = norm_peak(bandpass(n1, 140.0, 720.0, order=2), 1.0)
    windR = norm_peak(bandpass(n2, 160.0, 780.0, order=2), 1.0)
    gustL = 0.55 + 0.45 * np.sin(2.0 * np.pi * 0.085 * t + 0.2) * np.sin(2.0 * np.pi * 0.031 * t)
    gustR = 0.55 + 0.45 * np.sin(2.0 * np.pi * 0.079 * t + 1.9) * np.sin(2.0 * np.pi * 0.037 * t)

    # Subterranean stone tomb hollow air (Act 4: 94s -> 128s)
    tomb_zone = smoothstep(93.5, 96.5, t) * (1.0 - smoothstep(126.5, 130.0, t))
    desert_zone = 1.0 - 0.65 * tomb_zone
    tombL = norm_peak(bandpass(n1, 48.0, 155.0, order=3), 1.0)
    tombR = norm_peak(bandpass(n2, 52.0, 165.0, order=3), 1.0)

    fade_io = smoothstep(0.0, 1.5, t) * (1.0 - smoothstep(total_dur - 2.5, total_dur, t))
    aL = (windL * gustL * 0.048 * desert_zone + tombL * 0.075 * tomb_zone) * fade_io
    aR = (windR * gustR * 0.048 * desert_zone + tombR * 0.075 * tomb_zone) * fade_io
    return aL, aR


def generate_synced_sfx(total_dur: float, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Precision-timed cinematic documentary SFX locked to animation & narration beats."""
    n = int(math.ceil(total_dur * SR))
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)

    def add_boom(t0: float, gain: float = 0.52, pitch_hz: float = 54.0):
        dur = 2.4
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        f = pitch_hz * (1.0 + 0.9 * np.exp(-tt * 12.0))
        sub = np.sin(np.cumsum(2.0 * np.pi * f / SR)) * np.exp(-tt * 1.9)
        impact = lowpass(rng.standard_normal(nt), 380.0, order=2) * np.exp(-tt * 16.0) * 0.55
        sig = np.tanh((sub + impact) * 1.35) * smoothstep(0.0, 0.012, tt)
        add_stereo(L, R, sig, t0, gain=gain, pan=0.0)

    def add_parchment_whoosh(t0: float, gain: float = 0.24, pan: float = 0.0):
        dur = 0.85
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = np.sin(math.pi * np.clip(tt / dur, 0.0, 1.0)) ** 1.7
        air = norm_peak(bandpass(rng.standard_normal(nt), 240.0, 1800.0, order=2)) * env * 0.65
        paper = norm_peak(bandpass(rng.standard_normal(nt), 2200.0, 6800.0, order=2)) * (env ** 2.2) * 0.35
        add_stereo(L, R, air + paper, t0, gain=gain, pan=pan)

    def add_wax_stamp(t0: float, gain: float = 0.44):
        dur = 0.38
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        thud = np.sin(2.0 * np.pi * 88.0 * tt * np.exp(-tt * 6.0)) * np.exp(-tt * 16.0)
        crack = norm_peak(bandpass(rng.standard_normal(nt), 700.0, 3800.0, order=2)) * np.exp(-tt * 48.0) * 0.65
        add_stereo(L, R, thud * 0.85 + crack * 0.45, t0, gain=gain, pan=0.0)

    def add_ink_scratch(t0: float, dur: float = 0.62, gain: float = 0.14, pan: float = 0.1):
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.05, tt) * (1.0 - smoothstep(dur - 0.08, dur, tt))
        # Subtle rhythmic nib-on-parchment friction texture
        mod = 0.65 + 0.35 * np.sin(2.0 * np.pi * 17.0 * tt)
        nib = norm_peak(bandpass(rng.standard_normal(nt), 2800.0, 7600.0, order=2)) * env * mod
        add_stereo(L, R, nib, t0, gain=gain, pan=pan)

    def add_stone_rumble(t0: float, dur: float = 2.6, gain: float = 0.22):
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.35, tt) * (1.0 - smoothstep(dur - 0.5, dur, tt))
        rumble = norm_peak(bandpass(rng.standard_normal(nt), 55.0, 260.0, order=2)) * env
        grit = norm_peak(bandpass(rng.standard_normal(nt), 900.0, 3200.0, order=2)) * env * 0.16
        add_stereo(L, R, rumble + grit, t0, gain=gain, pan=-0.12)

    def add_gold_shimmer(t0: float, gain: float = 0.14):
        dur = 1.9
        nt = int(dur * SR)
        tt = np.arange(nt) / SR
        env = smoothstep(0.0, 0.04, tt) * np.exp(-tt * 2.1)
        chime = (
            0.5 * np.sin(2.0 * np.pi * 880.0 * tt)
            + 0.32 * np.sin(2.0 * np.pi * 1174.66 * tt)
            + 0.22 * np.sin(2.0 * np.pi * 1760.0 * tt)
        ) * env
        add_stereo(L, R, chime, t0, gain=gain, pan=0.22)

    # A. Deep Documentary Sub-Booms at major dramatic pivots
    for t_b, g, f in [
        (0.15, 0.44, 56.0),    # Opening Hook impact
        (16.45, 0.42, 52.0),   # "much darker reality"
        (38.30, 0.38, 54.0),   # "extraordinary amounts of labor"
        (68.60, 0.36, 50.0),   # "However, life was far from easy"
        (94.60, 0.56, 46.0),   # TURNING POINT: "darkest discovery came from the royal tombs"
        (106.40, 0.52, 48.0),  # "servants were actually buried alongside deceased kings"
        (122.55, 0.50, 46.0),  # "power of the pharaoh did not necessarily end with death"
        (145.65, 0.42, 50.0),  # "human costs that history should never ignore"
        (164.95, 0.46, 52.0),  # POWERFUL ENDING: Final Question
    ]:
        add_boom(t_b, gain=g, pitch_hz=f)

    # B. Parchment Scroll Push-Through Whooshes on all 9 camera transitions
    for idx, t_w in enumerate([21.15, 37.70, 50.98, 68.12, 79.08, 94.02, 112.20, 126.98, 150.00]):
        add_parchment_whoosh(t_w, gain=0.24, pan=-0.25 if idx % 2 == 0 else 0.25)

    # C. Archival Wax Seal / Stamp Slams
    for t_s in [6.20, 57.20, 107.00]:
        add_wax_stamp(t_s, gain=0.42)

    # D. Quill Ink Scratches synced to SVG annotation draws
    for t_i, d_i in [
        (17.00, 0.65),  # Hook dark circle
        (22.60, 0.90),  # Nile river ink path
        (47.20, 0.55),  # Pyramid underline
        (56.35, 0.55),  # Crimson strike-through SLAVES
        (75.50, 0.60),  # Bone trauma brackets
        (89.90, 0.55),  # Social pyramid divider
        (100.50, 0.70), # Tomb chamber callouts
        (107.60, 0.65), # Alcove red circles
        (124.20, 0.55), # Eternal power double rule
        (144.80, 0.65), # Scale plate corners
        (153.50, 0.85), # Giza sky compass geometry
    ]:
        add_ink_scratch(t_i, dur=d_i, gain=0.14)

    # E. Limestone Hauling Rumble & Gold Shimmers
    add_stone_rumble(42.80, dur=3.2, gain=0.22)
    add_stone_rumble(46.80, dur=2.6, gain=0.18)
    add_gold_shimmer(9.80, gain=0.13)
    add_gold_shimmer(29.00, gain=0.11)
    add_gold_shimmer(115.20, gain=0.14)
    add_gold_shimmer(151.20, gain=0.14)

    L, R = stereo_reverb(L, R, wet=0.26)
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
    print(f"Building Master Audio for '{os.path.basename(base_dir)}' ({total_dur:.2f}s @ {SR}Hz stereo)...")

    tmp_dir = os.path.join(base_dir, ".tmp_vo_cloud")
    vo = await synth_vo_cues(cues_data, tmp_dir)
    n = len(vo)

    # Smooth RMS speech activity envelope for natural sidechain ducking
    sq = vo * vo
    win_atk = int(0.08 * SR)
    rms = np.sqrt(np.convolve(sq, np.ones(win_atk) / win_atk, mode="same"))
    # Smooth release trail (~0.55s) so music swells gently during pauses
    win_rel = int(0.55 * SR)
    speech_env = np.convolve(np.clip(rms / 0.045, 0.0, 1.0), np.ones(win_rel) / win_rel, mode="same")
    speech_env = np.clip(speech_env * 1.45, 0.0, 1.0)
    music_duck = 1.0 - 0.56 * speech_env  # ducks music ~-7 dB whenever narrator speaks!

    rng = np.random.default_rng(3100)
    musL, musR = compose_egyptian_score(total_dur, rng)
    ambL, ambR = generate_ambience(total_dur, rng)
    sfxL, sfxR = generate_synced_sfx(total_dur, rng)

    # Trim/match lengths cleanly
    musL, musR = musL[:n], musR[:n]
    ambL, ambR = ambL[:n], ambR[:n]
    sfxL, sfxR = sfxL[:n], sfxR[:n]

    mixL = vo * 0.94 + musL * music_duck * 0.72 + ambL * (1.0 - 0.25 * speech_env) + sfxL * 0.80
    mixR = vo * 0.94 + musR * music_duck * 0.72 + ambR * (1.0 - 0.25 * speech_env) + sfxR * 0.80

    # Gentle soft-clip safety ceiling before loudnorm
    peak = max(float(np.max(np.abs(mixL))), float(np.max(np.abs(mixR))), 1e-9)
    if peak > 0.92:
        mixL = mixL * (0.92 / peak)
        mixR = mixR * (0.92 / peak)

    raw_wav = os.path.join(base_dir, ".master_raw.wav")
    final_wav = os.path.join(base_dir, "master_audio.wav")
    write_wav_stereo(raw_wav, mixL, mixR)

    # Broadcast loudness normalization (-14 LUFS, True Peak -1.5 dBTP)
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
        rf.write(f"Master Audio Duration: {total_dur:.2f}s\n")
        rf.write(f"Voice: {cues_data['voice']} (rate={cues_data['rate']}, pitch={cues_data['pitch']})\n")
        rf.write("Layers: VO + Dark Egyptian Hijaz Score + Desert/Tomb Ambience + Synced Documentary SFX\n\n")
        rf.write(res.stderr[-1500:])
    print(f"Master audio ready: {final_wav}")


if __name__ == "__main__":
    asyncio.run(main())
