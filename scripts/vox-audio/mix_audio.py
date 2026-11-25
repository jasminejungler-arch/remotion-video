#!/usr/bin/env python3
"""Mixdown audio: VO (dominan) + musik latar + ambience + SFX. Semua layer non-VO selalu lebih pelan dari VO.

Pemakaian:
  python mix_audio.py --timeline timeline.json --vo audio/vo.wav --out audio/mix.wav \
      [--music musik.mp3] [--ambience ambience.wav] [--sfx-dir sfx/] [--mood history]

Tanpa --music / --ambience / --sfx-dir, skrip membuat versi sintetis sederhana (placeholder)
sesuai --mood: history | business | tech | nature | mystery | war | default.
Level (relatif terhadap RMS VO saat berbicara): musik -17 dB (turun 6 dB lagi saat VO bicara),
ambience -26 dB, puncak SFX -8 dB. Laporan margin ditulis ke <out>.report.json.
"""
import argparse
import glob
import json
import os
import numpy as np
from audio_utils import SR, load_audio, write_wav, db, rms

rng = np.random.default_rng(7)
MOODS = {
    "history": [220.0, 261.63, 329.63], "business": [196.0, 246.94, 293.66],
    "tech": [174.61, 220.0, 261.63], "nature": [196.0, 293.66, 392.0],
    "mystery": [110.0, 130.81, 164.81], "war": [98.0, 116.54, 146.83],
    "default": [196.0, 246.94, 293.66],
}


def band(x, lo, hi, pink=False):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    m = ((f >= lo) & (f <= hi)).astype(float)
    if pink:
        m = m / np.sqrt(np.maximum(f, 20.0))
    return np.fft.irfft(X * m, len(x))


def norm_peak(x):
    return x / max(np.max(np.abs(x)), 1e-9)


def synth_swish():
    n = int(0.45 * SR); t = np.arange(n) / SR
    e = np.sin(0.5 * np.pi * np.minimum(t / 0.16, 1)) ** 2 * np.exp(-np.maximum(t - 0.16, 0) * 9)
    return norm_peak(band(rng.standard_normal(n), 500, 5000) * e)


def synth_place():
    n = int(0.3 * SR); t = np.arange(n) / SR
    thud = np.sin(2 * np.pi * 120 * t) * np.exp(-t * 28)
    paper = band(rng.standard_normal(n), 800, 3500) * np.exp(-t * 35)
    return norm_peak(0.7 * norm_peak(thud) + 0.5 * norm_peak(paper))


def synth_pad(seconds, mood):
    t = np.arange(int(seconds * SR)) / SR
    y = np.zeros_like(t)
    for i, f in enumerate(MOODS.get(mood, MOODS["default"])):
        for d in (-0.6, 0.0, 0.7):
            y += np.sin(2 * np.pi * (f + d) * t + i) * (0.6 + 0.4 * np.sin(2 * np.pi * (0.05 + 0.02 * i) * t))
        y += 0.5 * np.sin(2 * np.pi * (f / 2) * t)
    y = norm_peak(y)
    return np.stack([y, np.roll(y, 211)], axis=1).astype(np.float32)


def synth_ambience(seconds):
    y = norm_peak(band(rng.standard_normal(int(seconds * SR)), 60, 1800, pink=True))
    return np.stack([y, np.roll(y, 997)], axis=1).astype(np.float32)


def fit_loop(a, n):
    if len(a) == 0:
        return np.zeros((n, 2), np.float32)
    return np.tile(a, (n // len(a) + 1, 1))[:n]


def smooth_env(active, frame, attack=0.05, release=0.4):
    out = np.zeros(len(active)); v = 0.0
    ka, kr = np.exp(-frame / attack), np.exp(-frame / release)
    for i, x in enumerate(active):
        k = ka if x > v else kr
        v = k * v + (1 - k) * x
        out[i] = v
    return out


def load_cues(sfx_dir):
    sw, pl = synth_swish(), synth_place()
    if sfx_dir:
        s = sorted(glob.glob(os.path.join(sfx_dir, "swish*"))); p = sorted(glob.glob(os.path.join(sfx_dir, "place*")))
        if s: sw = norm_peak(load_audio(s[0], 1)[:, 0])
        if p: pl = norm_peak(load_audio(p[0], 1)[:, 0])
    return sw, pl


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeline", required=True)
    ap.add_argument("--vo", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--music"); ap.add_argument("--ambience"); ap.add_argument("--sfx-dir")
    ap.add_argument("--mood", default="default")
    ap.add_argument("--music-db", type=float, default=-17.0)
    ap.add_argument("--duck-db", type=float, default=6.0)
    ap.add_argument("--amb-db", type=float, default=-26.0)
    ap.add_argument("--sfx-db", type=float, default=-8.0)
    a = ap.parse_args()

    tl = json.load(open(a.timeline))
    fps = int(tl.get("fps", 30)); lead = float(tl.get("lead", 0.1)); tail = float(tl.get("tail", 0.8))
    scenes = sorted(tl["scenes"], key=lambda s: s["n"])
    total = scenes[-1]["end"] + tail
    n = int(total * SR) + 1

    vo = load_audio(a.vo)
    vo = np.concatenate([vo, np.zeros((max(n - len(vo), 0), 2), np.float32)])[:n]

    # normalisasi VO: RMS saat berbicara = -20 dBFS, puncak <= -1 dBFS
    frame = int(0.02 * SR)
    nf = len(vo) // frame
    fr = np.sqrt(np.mean(vo[: nf * frame, 0].reshape(nf, frame) ** 2, axis=1))
    active = fr > 0.05 * fr.max() if fr.max() > 0 else fr > 0
    A = rms(np.concatenate([vo[i * frame:(i + 1) * frame, 0] for i in np.where(active)[0]])) if active.any() else 1e-3
    vo *= 10 ** ((-20 - db(A)) / 20)
    pk = np.max(np.abs(vo))
    if pk > 0.89:
        vo *= 0.89 / pk
    A_vo = rms(np.concatenate([vo[i * frame:(i + 1) * frame, 0] for i in np.where(active)[0]])) if active.any() else 0.1

    # ducking dari aktivitas VO
    env = smooth_env(active.astype(float), 0.02)
    env_s = np.interp(np.arange(n) / SR, (np.arange(nf) + 0.5) * 0.02, env)
    duck = 1 - (1 - 10 ** (-a.duck_db / 20)) * env_s

    # musik
    music = fit_loop(load_audio(a.music), n) if a.music else synth_pad(total + 1, a.mood)[:n]
    fade_in, fade_out = int(2 * SR), int(3 * SR)
    g = np.ones(n); g[:fade_in] = np.linspace(0, 1, fade_in); g[-fade_out:] = np.minimum(g[-fade_out:], np.linspace(1, 0, fade_out))
    music = music * g[:, None]
    music *= (A_vo * 10 ** (a.music_db / 20)) / max(rms(music), 1e-9)
    music_eff = music * duck[:, None]

    # ambience
    amb = fit_loop(load_audio(a.ambience), n) if a.ambience else synth_ambience(total + 1)[:n]
    amb *= (A_vo * 10 ** (a.amb_db / 20)) / max(rms(amb), 1e-9)

    # SFX: "swish" di awal tiap klip, "place" sedikit setelah tiap scene dimulai
    sw, pl = load_cues(a.sfx_dir)
    sfx = np.zeros((n, 2), np.float32)
    amp = A_vo * 10 ** (a.sfx_db / 20)
    first_scene_of_clip = {c["scenes"][0] for c in tl.get("clips", [])}
    def put(snd, t):
        i = int(max(t, 0) * SR)
        m = min(len(snd), n - i)
        if m > 0:
            sfx[i:i + m, :] += (snd[:m] * amp)[:, None]
    for s in scenes:
        t0 = 0.0 if s["n"] == scenes[0]["n"] else max(s["start"] - lead, 0)
        if s["n"] in first_scene_of_clip and s["n"] != scenes[0]["n"]:
            put(sw, t0 - 0.05)
        put(pl, t0 + 0.35)

    mix = vo + music_eff + amb + sfx
    peak = np.max(np.abs(mix))
    if peak > 0.97:
        mix *= 0.97 / peak
    write_wav(a.out, mix)

    mask = np.repeat(active, frame)
    mask = np.concatenate([mask, np.zeros(n - len(mask), bool)])[:n]
    def r(x): return rms(x[mask]) if mask.any() else 0.0
    rep = {
        "vo_rms_db": round(db(r(vo)), 1),
        "musik_vs_vo_db": round(db(r(music_eff)) - db(r(vo)), 1),
        "ambience_vs_vo_db": round(db(r(amb)) - db(r(vo)), 1),
        "sfx_peak_vs_vo_rms_db": round(db(np.max(np.abs(sfx))) - db(r(vo)), 1),
    }
    rep["semua_di_bawah_vo"] = bool(rep["musik_vs_vo_db"] <= -10 and rep["ambience_vs_vo_db"] <= -10 and rep["sfx_peak_vs_vo_rms_db"] <= -6)
    json.dump(rep, open(a.out + ".report.json", "w"), indent=1)
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
