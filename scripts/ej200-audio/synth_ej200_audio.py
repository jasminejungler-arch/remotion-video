#!/usr/bin/env python3
"""Procedural Rolls-Royce / Eurojet EJ200 Twin-Spool Turbofan & Afterburner Acoustic Synth.

Runs on GitHub Actions Ubuntu Cloud right before `remotion render EJ200EngineShowcase`.
Follows the EXACT throttle curve of `src/EJ200Engine/choreography.ts` (30.0s @ 48kHz stereo):
  - LP Fan Blade-Pass Frequency (18 blades x N1) + iconic titanium turbofan whistle
  - HP Core Spool high-frequency turbine whine (32 blades x N2)
  - Broadband core jet exhaust rush scaling smoothly with thrust (4.2 kN -> 60 kN)
  - Full Afterburner / Reheat ignition thump + deep supersonic Mach shock-cell crackle (90 kN!)
  - Crisp avionics HUD telemetry cues at mode transitions
"""
import os
import wave
import numpy as np

SR = 48000
DURATION = 30.0


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def throttle_curve(t: np.ndarray) -> np.ndarray:
    thr = np.zeros_like(t)

    m1 = t < 5.0
    tm1 = t[m1]
    thr[m1] = 0.08 + np.exp(-((tm1 - 3.3) / 0.65) ** 2) * 0.22

    m2 = (t >= 5.0) & (t < 11.6)
    thr[m2] = 0.14 + (0.67 - 0.14) * smoothstep(5.0, 11.4, t[m2])

    m3a = (t >= 11.6) & (t < 13.0)
    thr[m3a] = 0.67 + (1.0 - 0.67) * smoothstep(11.6, 13.0, t[m3a])

    m3b = (t >= 13.0) & (t < 16.8)
    thr[m3b] = 1.0

    m3c = (t >= 16.8) & (t < 18.4)
    thr[m3c] = 1.0 + (0.32 - 1.0) * smoothstep(16.8, 18.4, t[m3c])

    m4 = (t >= 18.4) & (t < 24.8)
    thr[m4] = 0.32 + (0.16 - 0.32) * smoothstep(18.4, 20.2, t[m4])

    m5 = t >= 24.8
    tm5 = t[m5]
    thr[m5] = 0.16 + np.exp(-((tm5 - 27.0) / 0.7) ** 2) * 0.42

    return thr


def bandpass_fft(sig: np.ndarray, lo: float, hi: float, pink: bool = False) -> np.ndarray:
    X = np.fft.rfft(sig)
    f = np.fft.rfftfreq(len(sig), 1.0 / SR)
    mask = ((f >= lo) & (f <= hi)).astype(np.float64)
    if pink:
        mask = mask / np.sqrt(np.maximum(f, 25.0))
    return np.fft.irfft(X * mask, len(sig))


def norm_peak(x: np.ndarray) -> np.ndarray:
    return x / max(float(np.max(np.abs(x))), 1e-9)


def main():
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    out_path = os.path.join(repo_root, "public", "ej200", "ej200_engine_audio.wav")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    n = int(SR * DURATION)
    t = np.arange(n, dtype=np.float64) / SR
    thr = throttle_curve(t)
    dry_norm = np.clip(thr / 0.67, 0.0, 1.0)
    reheat = smoothstep(0.68, 0.92, thr)

    # 1. Twin-Spool Turbine Whine (LP Fan N1 + HP Core N2)
    # Real EJ200 N1 idle ~3000 RPM -> max ~12500 RPM; scaled smoothly into pleasing audible turbofan bands
    f_n1 = 680.0 + dry_norm * 1650.0 + reheat * 220.0
    f_n2 = 1180.0 + dry_norm * 2250.0 + reheat * 280.0
    ph_n1 = np.cumsum(2.0 * np.pi * f_n1 / SR)
    ph_n2 = np.cumsum(2.0 * np.pi * f_n2 / SR)

    fan_whine = (
        0.55 * np.sin(ph_n1)
        + 0.28 * np.sin(2.0 * ph_n1 + 0.3)
        + 0.25 * np.sin(0.5 * ph_n1)
    ) * (0.14 + 0.16 * dry_norm) * (1.0 - reheat * 0.35)

    core_whine = (
        0.55 * np.sin(ph_n2)
        + 0.25 * np.sin(1.5 * ph_n2 + 0.5)
    ) * (0.09 + 0.11 * dry_norm) * (1.0 - reheat * 0.4)

    # 2. Broadband Jet Exhaust Rush (Pink-Weighted Turbulence)
    rng = np.random.default_rng(200)
    w1 = rng.standard_normal(n)
    w2 = rng.standard_normal(n)

    jet_mid_l = norm_peak(bandpass_fft(w1, 140.0, 2600.0, pink=True))
    jet_mid_r = norm_peak(bandpass_fft(w2, 140.0, 2600.0, pink=True))
    jet_amp = 0.14 + 0.42 * (dry_norm ** 1.35)

    # 3. Afterburner / Reheat Supersonic Rumble + Shock-Cell Crackle!
    ab_sub_l = norm_peak(bandpass_fft(w1, 36.0, 220.0, pink=True))
    ab_sub_r = norm_peak(bandpass_fft(w2, 36.0, 220.0, pink=True))
    # Characteristic supersonic fighter jet crackle via mild asymmetric waveshaping on mid-high burst noise
    ab_crackle_raw = norm_peak(bandpass_fft(rng.standard_normal(n), 450.0, 5200.0))
    ab_crackle = np.tanh(ab_crackle_raw * 3.8) * (0.55 + 0.45 * np.sin(2.0 * np.pi * 27.0 * t))

    # Crisp Afterburner Light-off Ignition "THUMP" around t = 11.95s!
    ign_env = np.exp(-np.maximum(t - 11.92, 0.0) * 5.2) * (t >= 11.92)
    ign_thump = np.sin(2.0 * np.pi * 62.0 * np.maximum(t - 11.92, 0.0)) * ign_env * 0.65

    # 4. Subtle Aerospace Test-Cell Ambient Bed + Mode Switch Avionics Ticks
    sub_bed = 0.06 * (
        np.sin(2.0 * np.pi * 48.0 * t) * 0.65
        + np.sin(2.0 * np.pi * 96.0 * t) * 0.35
    )

    ui_fx = np.zeros(n, dtype=np.float64)
    for cue in [5.2, 11.8, 18.4, 24.8]:
        idx = int(cue * SR)
        m = int(0.16 * SR)
        if idx + m < n:
            tc = np.arange(m) / SR
            beep = (
                np.sin(2.0 * np.pi * 1760.0 * tc) * np.exp(-tc * 42.0) * 0.55
                + np.sin(2.0 * np.pi * 2640.0 * tc) * np.exp(-tc * 34.0) * 0.45
            )
            ui_fx[idx : idx + m] += beep * 0.18

    left = (
        fan_whine
        + core_whine
        + jet_mid_l * jet_amp
        + (ab_sub_l * 0.72 + ab_crackle * 0.36) * reheat
        + ign_thump
        + sub_bed
        + ui_fx
    )
    right = (
        fan_whine * 0.96
        + core_whine * 1.04
        + jet_mid_r * jet_amp
        + (ab_sub_r * 0.72 + ab_crackle * 0.36) * reheat
        + ign_thump
        + sub_bed
        + ui_fx
    )

    # Smooth Fade-In / Fade-Out
    fi = int(0.6 * SR)
    fo = int(1.0 * SR)
    left[:fi] *= np.linspace(0.0, 1.0, fi)
    right[:fi] *= np.linspace(0.0, 1.0, fi)
    left[-fo:] *= np.linspace(1.0, 0.0, fo)
    right[-fo:] *= np.linspace(1.0, 0.0, fo)

    stereo = np.stack([left, right], axis=1)
    peak = float(np.max(np.abs(stereo)))
    if peak > 0:
        stereo = stereo * (0.90 / peak)

    pcm = np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(out_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    print(f"Synthesized EJ200 acoustic track: {out_path} ({DURATION:.1f}s, {SR}Hz stereo)")


if __name__ == "__main__":
    main()
