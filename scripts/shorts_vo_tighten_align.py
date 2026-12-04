#!/usr/bin/env python3
"""Standard Bang Motion Shorts VO Tightener & Real-Time Clause Aligner.

Two-stage production standard for vertical Shorts/Reels documentaries:
1. Smart Silence Compression + Gentle Tempo (default 1.10x):
   - Compresses overly long internal TTS pauses (> max_pause_s) down to a tight
     natural breath (target_pause_s) with smooth 15ms crossfades — NEVER chops
     consonant tails or word onsets.
   - Applies gentle pitch-preserving FFmpeg `atempo` (default 1.10x) so Gacrux
     stays warm, adult, and authoritative while hitting the ~140-145 WPM Shorts
     retention sweet spot.
2. Exact Clause/Word Alignment:
   - Measures physical silence/speech segments via FFmpeg `silencedetect`.
   - Calls Gemini multimodal audio (`gemini-2.5-flash`) with the exact audio clip
     and verbatim clause list to extract exact spoken start/end timestamps
     (in seconds, accurate to ~0.05s) for every phrase/clause.
   - Outputs enriched `cues.json` containing both beat-level timings AND exact
     `phrases` timestamps (absolute video time) to lock kinetic typography 1:1
     with the narrator's voice.
"""
import argparse
import array
import base64
import json
import math
import os
import re
import subprocess
import time
import urllib.request
import wave

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ENV_PATH = os.path.join(REPO_ROOT, ".env")


def load_api_key() -> str:
    if os.environ.get("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"].strip()
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if s.startswith("GEMINI_API_KEY="):
                    return s.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("GEMINI_API_KEY not found in .env or environment")


def ffprobe_dur(path: str) -> float:
    return float(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path],
            text=True,
        ).strip()
    )


def detect_silences(path: str, noise_db: str = "-36dB", min_dur: float = 0.14) -> list[tuple[float, float]]:
    out = subprocess.check_output(
        ["ffmpeg", "-i", path, "-af", f"silencedetect=noise={noise_db}:d={min_dur}", "-f", "null", "-"],
        stderr=subprocess.STDOUT,
        text=True,
    )
    matches = re.findall(r"silence_start: ([\d.]+)|silence_end: ([\d.]+)", out)
    spans = []
    cur = None
    for s, e in matches:
        if s:
            cur = float(s)
        if e and cur is not None:
            spans.append((cur, float(e)))
            cur = None
    return spans


def tighten_audio_file(
    src_mp3: str,
    dst_mp3: str,
    tempo: float = 1.10,
    max_pause_s: float = 0.34,
    target_pause_s: float = 0.24,
    tmp_dir: str | None = None,
) -> tuple[float, float, int]:
    """Compress excess internal pauses smoothly with 15ms crossfade, then apply gentle atempo."""
    if tmp_dir is None:
        tmp_dir = os.path.dirname(dst_mp3)
    os.makedirs(tmp_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(dst_mp3))[0]
    raw_wav = os.path.join(tmp_dir, f".{stem}_raw.wav")
    comp_wav = os.path.join(tmp_dir, f".{stem}_comp.wav")

    orig_dur = ffprobe_dur(src_mp3)
    silences = detect_silences(src_mp3, noise_db="-36dB", min_dur=0.14)

    # Decode to 48kHz mono 16-bit PCM
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", src_mp3, "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", raw_wav],
        check=True,
    )

    with wave.open(raw_wav, "rb") as wf:
        sr = wf.getframerate()
        nframes = wf.getnframes()
        samples = array.array("h")
        samples.frombytes(wf.readframes(nframes))

    # Build list of (cut_start_sample, cut_end_sample) ONLY inside internal silences > max_pause_s
    cuts = []
    for s, e in silences:
        gap = e - s
        # Never cut leading/trailing edge here; only internal pauses
        if s < 0.08 or e > orig_dur - 0.08:
            continue
        if gap > max_pause_s:
            keep_left = target_pause_s * 0.50
            keep_right = target_pause_s * 0.50
            c0 = int((s + keep_left) * sr)
            c1 = int((e - keep_right) * sr)
            if c1 > c0 + int(0.03 * sr):
                cuts.append((c0, c1))

    # Stitch kept chunks with smooth 15ms equal-power/linear crossfades
    xfade = int(0.015 * sr)
    kept_ranges = []
    pos = 0
    for c0, c1 in cuts:
        kept_ranges.append((pos, c0))
        pos = c1
    kept_ranges.append((pos, len(samples)))

    out_samples = array.array("h")
    for idx, (a, b) in enumerate(kept_ranges):
        seg = samples[a:b]
        if idx == 0 or not out_samples:
            out_samples.extend(seg)
        else:
            ov = min(xfade, len(out_samples), len(seg))
            if ov > 0:
                base = len(out_samples) - ov
                for k in range(ov):
                    alpha = k / ov
                    v = int(round(out_samples[base + k] * (1.0 - alpha) + seg[k] * alpha))
                    out_samples[base + k] = max(-32768, min(32767, v))
                out_samples.extend(seg[ov:])
            else:
                out_samples.extend(seg)

    with wave.open(comp_wav, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(out_samples.tobytes())

    # Apply gentle pitch-preserving atempo + clean trim of dead leading/trailing silence
    af = (
        f"atempo={tempo:.4f},"
        "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-40dB,"
        "areverse,silenceremove=start_periods=1:start_silence=0.04:start_threshold=-40dB,areverse"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", comp_wav,
            "-af", af,
            "-ar", "48000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "192k",
            dst_mp3,
        ],
        check=True,
    )
    os.remove(raw_wav)
    os.remove(comp_wav)

    new_dur = ffprobe_dur(dst_mp3)
    return orig_dur, new_dur, len(cuts)


def align_clauses_gemini(api_key: str, mp3_path: str, clauses: list[dict], clip_dur: float) -> list[dict]:
    """Ask Gemini 2.5 Flash to listen to the audio clip and return exact spoken start/end seconds for each clause."""
    with open(mp3_path, "rb") as f:
        b64_audio = base64.b64encode(f.read()).decode("ascii")

    silences = detect_silences(mp3_path, noise_db="-36dB", min_dur=0.10)
    sil_desc = ", ".join([f"{s:.2f}s..{e:.2f}s" for s, e in silences]) or "none"

    clause_list_str = "\n".join(
        [f"{i+1}. id={c['id']} | text=\"{c['text']}\"" for i, c in enumerate(clauses)]
    )
    prompt = (
        f"You are a precision audio-text forced alignment engineer. "
        f"Listen carefully to this Indonesian narration clip (exact total duration: {clip_dur:.2f} seconds). "
        f"Measured physical silence gaps in the waveform: [{sil_desc}].\n\n"
        f"Find the EXACT spoken start_sec and end_sec (floating point seconds from 0.00 to {clip_dur:.2f}, "
        f"accurate to 0.05s) for EVERY clause below in order:\n{clause_list_str}\n\n"
        f"Rules:\n"
        f"- start_sec is the exact moment the narrator starts pronouncing the FIRST word of that clause.\n"
        f"- end_sec is the exact moment the narrator finishes pronouncing the LAST word of that clause.\n"
        f"- Use the measured silence gaps above as exact anchors whenever a clause starts right after a pause.\n"
        f"- Clauses must be strictly chronological (start_sec >= previous end_sec - 0.05) and within [0.00, {clip_dur:.2f}].\n"
        f"- Return ONLY valid JSON matching this schema:\n"
        f'{{"clauses": [{{"id": "...", "start_sec": 0.00, "end_sec": 1.23}}]}}'
    )

    payload = {
        "contents": [{
            "parts": [
                {"inlineData": {"mimeType": "audio/mp3", "data": b64_audio}},
                {"text": prompt},
            ]
        }],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.0,
        },
    }

    models = ["gemini-3.5-flash", "gemini-3.8-flash", "gemini-flash-latest", "gemini-3.5-flash-lite"]
    for attempt in range(1, 5):
        mdl = models[(attempt - 1) % len(models)]
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent"
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=90) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            txt = res["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(txt)
            got = parsed["clauses"]
            if len(got) != len(clauses):
                raise ValueError(f"Expected {len(clauses)} clauses, got {len(got)}")
            out = []
            for orig, al in zip(clauses, got):
                s = max(0.0, min(clip_dur, float(al["start_sec"])))
                e = max(s + 0.1, min(clip_dur, float(al["end_sec"])))
                out.append({"id": orig["id"], "text": orig["text"], "rel_start": round(s, 3), "rel_end": round(e, 3)})
            return out
        except Exception as exc:
            print(f"  [align retry {attempt}/4 model={mdl}] {mp3_path}: {exc}")
            time.sleep(2 * attempt)
    raise RuntimeError(f"Failed Gemini audio alignment for {mp3_path}")


def main():
    ap = argparse.ArgumentParser(description="Tighten Shorts VO & extract exact clause-level timestamps")
    ap.add_argument("--project-dir", required=True, help="Path to Bang Motion project folder")
    ap.add_argument("--raw-dir", required=True, help="Directory containing raw untightened beat MP3s")
    ap.add_argument("--clauses-json", required=True, help="JSON file defining beat clauses & target pauses")
    ap.add_argument("--tempo", type=float, default=1.10, help="Gentle Shorts tempo multiplier (default 1.10)")
    ap.add_argument("--max-pause", type=float, default=0.34, help="Compress internal silences longer than this (s)")
    ap.add_argument("--target-pause", type=float, default=0.24, help="Target compressed internal silence duration (s)")
    ap.add_argument("--intro-lead", type=float, default=0.35, help="Intro lead-in before first beat (s)")
    ap.add_argument("--tmp-dir", default=None, help="Temp directory for intermediate WAVs")
    args = ap.parse_args()

    api_key = load_api_key()
    with open(args.clauses_json, "r", encoding="utf-8") as f:
        spec = json.load(f)

    cues_path = os.path.join(args.project_dir, "cues.json")
    with open(cues_path, "r", encoding="utf-8") as f:
        old_cues = json.load(f)

    vo_dir = os.path.join(args.project_dir, "vo_gacrux")
    os.makedirs(vo_dir, exist_ok=True)
    tmp_dir = args.tmp_dir or os.path.join(args.project_dir, ".tmp_vo")

    cursor = args.intro_lead
    new_cues = []
    sec_bounds = {}
    all_phrases = []

    print(f"=== Shorts VO Tightening (tempo={args.tempo:.2f}x, max_pause={args.max_pause:.2f}s -> {args.target_pause:.2f}s) ===")
    for item in spec["beats"]:
        bid = item["id"]
        berkas = item["berkas"]
        tag = item["tag"]
        pause_after = item["pause_after"]
        text = item["text"]
        clauses = item["clauses"]

        raw_mp3 = os.path.join(args.raw_dir, f"{bid}.mp3")
        dst_mp3 = os.path.join(vo_dir, f"{bid}.mp3")

        orig_d, new_d, n_cuts = tighten_audio_file(
            raw_mp3, dst_mp3,
            tempo=args.tempo,
            max_pause_s=args.max_pause,
            target_pause_s=args.target_pause,
            tmp_dir=tmp_dir,
        )
        start = round(cursor, 3)
        end = round(cursor + new_d, 3)

        # Print physical silences of tightened clip for transparency
        tight_sils = detect_silences(dst_mp3, noise_db="-36dB", min_dur=0.10)
        aligned = align_clauses_gemini(api_key, dst_mp3, clauses, new_d)

        phrases = []
        for al in aligned:
            p_abs_start = round(start + al["rel_start"], 3)
            p_abs_end = round(start + al["rel_end"], 3)
            rec = {
                "id": al["id"],
                "beat": bid,
                "berkas": berkas,
                "text": al["text"],
                "rel_start": al["rel_start"],
                "rel_end": al["rel_end"],
                "start": p_abs_start,
                "end": p_abs_end,
            }
            phrases.append(rec)
            all_phrases.append(rec)

        print(f"\n[{bid}] {orig_d:.2f}s -> {new_d:.2f}s (compressed {n_cuts} pauses) | abs {start:.2f}s..{end:.2f}s")
        if tight_sils:
            print("  waveform pauses:", ", ".join([f"{s:.2f}..{e:.2f}s (abs {start+s:.2f}..{start+e:.2f}s)" for s, e in tight_sils]))
        for p in phrases:
            print(f"  phrase {p['id']:14s}: {p['start']:6.2f}s .. {p['end']:6.2f}s | {p['text']}")

        new_cues.append({
            "id": bid,
            "berkas": berkas,
            "tag": tag,
            "file": f"vo_gacrux/{bid}.mp3",
            "text": text,
            "start": start,
            "speech_dur": round(new_d, 3),
            "end": end,
            "pause_after": pause_after,
            "phrases": phrases,
        })
        if berkas not in sec_bounds:
            sec_bounds[berkas] = [0.0 if berkas == 0 else start, round(end + pause_after, 3), tag]
        else:
            sec_bounds[berkas][1] = round(end + pause_after, 3)
        cursor = end + pause_after

    sections = [
        {"berkas": b, "tag": sec_bounds[b][2], "start": round(sec_bounds[b][0], 3), "end": round(sec_bounds[b][1], 3)}
        for b in sorted(sec_bounds.keys())
    ]
    total_dur = round(cursor, 2)

    out_json = {
        "provider": old_cues.get("provider", "Google AI Studio (Gemini TTS)"),
        "model": old_cues.get("model", "gemini-2.5-flash-preview-tts"),
        "voice": old_cues.get("voice", "Gacrux"),
        "style_file": old_cues.get("style_file", "scripts/gacrux-default-style.txt"),
        "style": old_cues.get("style", ""),
        "shorts_pacing": {
            "tempo": args.tempo,
            "max_internal_pause_s": args.max_pause,
            "target_internal_pause_s": args.target_pause,
            "aligned": True,
        },
        "total_duration": total_dur,
        "sections": sections,
        "cues": new_cues,
        "phrases": all_phrases,
    }
    with open(cues_path, "w", encoding="utf-8") as f:
        json.dump(out_json, f, ensure_ascii=False, indent=2)

    # Clean up temp dir if empty
    if os.path.isdir(tmp_dir) and not os.listdir(tmp_dir):
        os.rmdir(tmp_dir)

    print(f"\n=== DONE! Updated {cues_path} -> total_duration = {total_dur:.2f}s ({len(all_phrases)} aligned phrases) ===")
    for s in sections:
        print(f"  BERKAS {s['berkas']:02d} ({s['tag']}): {s['start']:.2f}s .. {s['end']:.2f}s")


if __name__ == "__main__":
    main()
