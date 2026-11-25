#!/usr/bin/env python3
"""Procedural Naturally-Aspirated 60° V12 Engine Acoustic Synthesizer.

Runs on GitHub Actions Ubuntu Cloud right before `remotion render V12EngineShowcase`.
Follows the EXACT same RPM timeline as `src/V12Engine/choreography.ts` (30.0s @ 48kHz stereo):
  - 6th-order firing fundamental (f0 = 6 * RPM / 60 -> 95 Hz idle to 895 Hz screaming redline!)
  - Authentic V12 harmonic series (3rd, 6th, 9th, 12th, 18th, 24th orders)
  - Carbon-plenum intake induction resonance & exhaust pipe formant filtering
  - Subtle mechanical DOHC gear whine + crisp UI telemetry ticks at mode transitions
"""
import math
import os
import wave
import numpy as np

SR = 48000
DURATION = 30.0


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def rpm_curve(t: np.ndarray) -> np.ndarray:
    rpm = np.zeros_like(t)

    m1 = t < 5.0
    tm = t[m1]
    blip1 = np.exp(-((tm - 3.6) / 0.55) ** 2) * 950.0
    rpm[m1] = 950.0 + np.sin(tm * 2.5) * 35.0 + blip1

    m2 = (t >= 5.0) & (t < 11.5)
    u2 = smoothstep(5.0, 11.5, t[m2])
    rpm[m2] = 1450.0 + (3400.0 - 1450.0) * u2

    m3a = (t >= 11.5) & (t < 16.4)
    u3a = smoothstep(11.5, 16.4, t[m3a])
    rpm[m3a] = 3400.0 + (8950.0 - 3400.0) * (u3a ** 0.85)

    m3b = (t >= 16.4) & (t < 18.2)
    u3b = smoothstep(16.4, 18.2, t[m3b])
    rpm[m3b] = 8950.0 + (2600.0 - 8950.0) * u3b

    m4 = (t >= 18.2) & (t < 24.5)
    u4 = smoothstep(18.2, 20.0, t[m4])
    rpm[m4] = 2600.0 + (1050.0 - 2600.0) * u4

    m5 = t >= 24.5
    tm5 = t[m5]
    blip5 = np.exp(-((tm5 - 26.8) / 0.65) ** 2) * 2800.0
    rpm[m5] = 1100.0 + blip5

    return rpm


def bandpass_fft(sig: np.ndarray, lo: float, hi: float) -> np.ndarray:
    X = np.fft.rfft(sig)
    f = np.fft.rfftfreq(len(sig), 1.0 / SR)
    mask = ((f >= lo) & (f <= hi)).astype(np.float64)
    return np.fft.irfft(X * mask, len(sig))


def main():
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    out_path = os.path.join(repo_root, "public", "v12", "v12_engine_audio.wav")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    n = int(SR * DURATION)
    t = np.arange(n, dtype=np.float64) / SR
    rpm = rpm_curve(t)
    rpm_norm = np.clip((rpm - 900.0) / 8100.0, 0.0, 1.0)

    # Engine shaft frequency (rev/sec) -> 60° V12 fires 6 times per rev (6th order!)
    f_rev = rpm / 60.0
    phase_rev = np.cumsum(2.0 * np.pi * f_rev / SR)

    # Multi-harmonic F1/Ferrari NA V12 harmonic synthesis
    # Sub-harmonics (1.5x, 3x) add deep burble at idle; 6x, 12x, 18x create iconic V12 shriek at high RPM!
    idle_weight = 1.0 - rpm_norm * 0.65
    scream_weight = 0.25 + rpm_norm * 1.15

    engine = (
        0.22 * idle_weight * np.sin(3.0 * phase_rev)
        + 0.48 * np.sin(6.0 * phase_rev)
        + 0.16 * np.sin(9.0 * phase_rev + 0.4)
        + 0.42 * scream_weight * np.sin(12.0 * phase_rev + 0.2)
        + 0.26 * (rpm_norm ** 1.2) * np.sin(18.0 * phase_rev + 0.7)
        + 0.14 * (rpm_norm ** 1.6) * np.sin(24.0 * phase_rev + 1.1)
        + 0.07 * (rpm_norm ** 2.0) * np.sin(30.0 * phase_rev)
    )

    # Soft waveshaping saturation for warm metallic exhaust header resonance
    drive = 1.15 + rpm_norm * 1.9
    engine = np.tanh(engine * drive) / np.tanh(drive)

    # Intake induction rush & mechanical valvetrain texture (band-limited noise modulated by firing pulse)
    rng = np.random.default_rng(12)
    noise = rng.standard_normal(n)
    intake_roar = bandpass_fft(noise, 320.0, 2400.0)
    intake_roar /= max(np.max(np.abs(intake_roar)), 1e-6)
    pulse_env = 0.55 + 0.45 * np.sin(6.0 * phase_rev)
    air_layer = intake_roar * pulse_env * (0.06 + 0.22 * (rpm_norm ** 1.3))

    # Subtle straight-cut timing gear & DOHC mechanical precision whine
    whine = 0.035 * (0.3 + rpm_norm) * np.sin(22.0 * phase_rev)

    # Subtle cinematic dark showroom sub-bed (low D1 36.7 Hz + A1 55 Hz)
    sub_bed = 0.09 * (
        np.sin(2.0 * np.pi * 55.0 * t) * 0.6
        + np.sin(2.0 * np.pi * 110.0 * t) * 0.25
        + np.sin(2.0 * np.pi * 164.81 * t) * 0.15
    )

    # Subtle precision configurator UI clicks at mode transitions (5.2s, 11.8s, 18.4s, 24.8s)
    ui_fx = np.zeros(n, dtype=np.float64)
    for cue in [5.2, 11.8, 18.4, 24.8]:
        idx = int(cue * SR)
        m = int(0.18 * SR)
        if idx + m < n:
            tc = np.arange(m) / SR
            tick = (
                np.sin(2.0 * np.pi * 1480.0 * tc) * np.exp(-tc * 45.0) * 0.6
                + np.sin(2.0 * np.pi * 2220.0 * tc) * np.exp(-tc * 32.0) * 0.4
            )
            ui_fx[idx : idx + m] += tick * 0.22

    # Overall dynamic envelope (quiet refined idle -> thrilling redline -> clean fade)
    dyn = 0.48 + 0.52 * (rpm_norm ** 0.75)
    mono = (engine * 0.72 + air_layer + whine) * dyn + sub_bed + ui_fx

    # Gentle stereo width (left/right exhaust bank separation!)
    left = mono + 0.08 * np.sin(6.0 * phase_rev + 0.35) * dyn
    right = mono + 0.08 * np.sin(6.0 * phase_rev - 0.35) * dyn

    # Clean fade-in (0.6s) & fade-out (1.0s)
    fi = int(0.6 * SR)
    fo = int(1.0 * SR)
    left[:fi] *= np.linspace(0.0, 1.0, fi)
    right[:fi] *= np.linspace(0.0, 1.0, fi)
    left[-fo:] *= np.linspace(1.0, 0.0, fo)
    right[-fo:] *= np.linspace(1.0, 0.0, fo)

    stereo = np.stack([left, right], axis=1)
    peak = np.max(np.abs(stereo))
    if peak > 0:
        stereo = stereo * (0.90 / peak)

    pcm = np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(out_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    print(f"Synthesized V12 acoustic track: {out_path} ({DURATION:.1f}s, {SR}Hz stereo)")


if __name__ == "__main__":
    main()
