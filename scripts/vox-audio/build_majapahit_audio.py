#!/usr/bin/env python3
"""Build frame-accurate synced VO + history-mood mixdown for MajapahitVoxShort.

Intended to run on GitHub Actions Ubuntu Cloud right before `remotion render`.
Uses FFmpeg (for pitch-preserving atempo) + vox-style-motion-indo-rupad's mix_audio.py.
"""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from audio_utils import SR, load_audio, write_wav


def main():
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    tl_path = os.path.join(repo_root, "vox-project", "timeline.json")
    raw_vo = os.path.join(repo_root, "public", "majapahit", "vo", "vo-clean.wav")
    out_dir = os.path.join(repo_root, "public", "majapahit", "audio")
    os.makedirs(out_dir, exist_ok=True)

    tl = json.load(open(tl_path, "r", encoding="utf-8"))
    tempo = float(tl.get("tempo", 1.12))
    tail = float(tl.get("tail", 0.52))
    scenes = sorted(tl["scenes"], key=lambda s: s["n"])
    total_sec = float(tl["total_sec"])
    total_samples = int(round(total_sec * SR))

    vo_track = np.zeros((total_samples, 2), dtype=np.float32)

    with tempfile.TemporaryDirectory() as tmp:
        for s in scenes:
            r0 = float(s["raw_start"])
            r1 = float(s["raw_end"])
            target_start = float(s["start"])
            seg_out = os.path.join(tmp, f"seg_{s['n']:03d}.wav")
            cmd = [
                "ffmpeg", "-y", "-v", "error",
                "-ss", f"{r0:.3f}",
                "-to", f"{r1:.3f}",
                "-i", raw_vo,
                "-af", f"atempo={tempo:.4f},afade=t=in:d=0.015,afade=t=out:st={max((r1 - r0)/tempo - 0.02, 0):.3f}:d=0.02",
                "-ar", str(SR),
                "-ac", "2",
                seg_out,
            ]
            subprocess.run(cmd, check=True)
            seg = load_audio(seg_out, 2)
            idx = int(round(target_start * SR))
            end_idx = min(idx + len(seg), total_samples)
            if end_idx > idx:
                vo_track[idx:end_idx] += seg[: end_idx - idx]

    vo_out = os.path.join(out_dir, "vo.wav")
    write_wav(vo_out, vo_track)
    print(f"Built synced VO track: {vo_out} ({total_sec:.2f}s, {len(scenes)} scenes)")

    mix_out = os.path.join(out_dir, "mix.wav")
    mix_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mix_audio.py")
    subprocess.run(
        [
            sys.executable,
            mix_script,
            "--timeline", tl_path,
            "--vo", vo_out,
            "--out", mix_out,
            "--mood", "history",
        ],
        check=True,
    )

    rep_path = mix_out + ".report.json"
    rep = json.load(open(rep_path, "r", encoding="utf-8"))
    print("Audio mix verification report:", json.dumps(rep, indent=2))
    if not rep.get("semua_di_bawah_vo"):
        raise RuntimeError(f"Audio mix failed semua_di_bawah_vo check: {rep}")
    print("PASS: semua_di_bawah_vo == true")


if __name__ == "__main__":
    main()
