#!/usr/bin/env python3
"""Generate & tighten Charon VO for 'Kapal Karam Belitung 826 M'
using scripts/charon-default-style.txt (commanding, rich vocal modulation, dramatic pause)
with crisp, grounded hook delivery for b0_hook + exact phrase alignment."""
import base64
import json
import os
import re
import subprocess
import time
import urllib.request
import wave

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(BASE_DIR, "..", ".."))
ENV_PATH = os.path.join(REPO_ROOT, ".env")
STYLE_PATH = os.path.join(REPO_ROOT, "scripts", "charon-default-style.txt")
VO_DIR = os.path.join(BASE_DIR, "vo_charon")
VOICE = "Charon"
MODELS = ["gemini-2.5-flash-preview-tts", "gemini-3.1-flash-tts-preview"]
TEMPO = 1.12


def load_api_key() -> str:
    if os.environ.get("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"].strip()
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if s.startswith("GEMINI_API_KEY="):
                    return s.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("GEMINI_API_KEY not found")


def ffprobe_dur(path: str) -> float:
    return float(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path],
            text=True,
        ).strip()
    )


def detect_silences(path: str) -> list[tuple[float, float]]:
    res = subprocess.run(
        ["ffmpeg", "-i", path, "-af", "silencedetect=noise=-35dB:d=0.14", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", res.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", res.stderr)]
    return list(zip(starts, ends))


def synth_beat(api_key: str, style: str, beat: dict, out_mp3: str) -> float:
    bid = beat["id"]
    if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 8000:
        d = ffprobe_dur(out_mp3)
        print(f"  [cached] {bid}: {d:.3f}s")
        return d

    extra = ""
    if beat.get("hook_mode"):
        extra = (
            "\n\nCatatan khusus pembuka (Hook):\n"
            "- Ini adalah 10 detik pembuka video dokumenter investigasi maritim. Sampaikan dengan suara tegas, lugas, berwibawa, dan mengalir natural—JANGAN mendayu-dayu, jangan teatrikal berlebihan, dan jangan terdengar seperti iklan.\n"
            "- Ucapkan angka '1.200' secara natural sebagai 'seribu dua ratus'."
        )
    else:
        extra = (
            "\n\nCatatan pelafalan angka & istilah:\n"
            "- Ucapkan angka tahun dan jumlah secara natural dalam bahasa Indonesia baku (misal: '1998' = seribu sembilan ratus sembilan puluh delapan, '60.000' = enam puluh ribu, '826' = delapan ratus dua puluh enam, '1.200' = seribu dua ratus).\n"
            "- Lafalkan 'Changsha' sebagai 'Cang-sya' secara natural."
        )

    payload = {
        "contents": [{
            "parts": [{
                "text": (
                    f"Instruksi gaya suara:\n{style}{extra}\n\n"
                    f"Bacakan naskah berikut dengan tepat kata demi kata tanpa menambah atau mengubah kata apa pun:\n{beat['text']}"
                )
            }]
        }],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE}}},
        },
    }

    raw_wav = out_mp3 + ".raw.wav"
    for attempt in range(1, 7):
        mdl = MODELS[(attempt - 1) % len(MODELS)]
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent"
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            parts = res["candidates"][0]["content"]["parts"]
            audio_part = next(p for p in parts if p.get("inlineData", {}).get("data"))
            pcm = base64.b64decode(audio_part["inlineData"]["data"])
            with wave.open(raw_wav, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(24000)
                wf.writeframes(pcm)
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error", "-i", raw_wav,
                    "-af", (
                        "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-40dB,"
                        "areverse,silenceremove=start_periods=1:start_silence=0.05:start_threshold=-40dB,areverse,"
                        f"atempo={TEMPO}"
                    ),
                    "-ar", "48000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "192k",
                    out_mp3,
                ],
                check=True,
            )
            os.remove(raw_wav)
            dur = ffprobe_dur(out_mp3)
            print(f"  [ok] {bid}: {dur:.3f}s (model={mdl}, attempt {attempt})")
            return dur
        except Exception as e:
            if os.path.exists(raw_wav):
                os.remove(raw_wav)
            print(f"  [retry {attempt}] {bid}: {e}")
            time.sleep(3)
    raise RuntimeError(f"Failed VO for {bid}")


def align_clauses(clauses: list[str], dur: float, silences: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Map N clauses to best matching silence split points (fallback to weighted char ratio)."""
    n = len(clauses)
    if n == 1:
        return [(0.0, round(dur, 3))]
    weights = [len(c) for c in clauses]
    total_w = sum(weights)
    target_cuts = []
    acc = 0
    for w in weights[:-1]:
        acc += w
        target_cuts.append(dur * acc / total_w)

    used = set()
    cuts = []
    for tc in target_cuts:
        best_idx = None
        best_dist = 1.65  # max 1.65s window from expected proportional cut
        for idx, (s0, s1) in enumerate(silences):
            if idx in used:
                continue
            mid = 0.5 * (s0 + s1)
            dist = abs(mid - tc)
            if dist < best_dist and 0.4 < mid < dur - 0.4:
                best_dist = dist
                best_idx = idx
        if best_idx is not None:
            used.add(best_idx)
            cuts.append(silences[best_idx])
        else:
            cuts.append((round(tc - 0.05, 3), round(tc + 0.05, 3)))
    cuts.sort(key=lambda x: x[0])

    spans = []
    prev = 0.0
    for s0, s1 in cuts:
        spans.append((round(prev, 3), round(max(prev + 0.2, s0), 3)))
        prev = min(dur - 0.1, s1)
    spans.append((round(prev, 3), round(dur, 3)))
    return spans


def main():
    api_key = load_api_key()
    style = open(STYLE_PATH, "r", encoding="utf-8").read().strip()
    clauses_data = json.load(open(os.path.join(BASE_DIR, "clauses.json"), "r", encoding="utf-8"))
    os.makedirs(VO_DIR, exist_ok=True)

    cursor = 0.35
    cues = []
    all_phrases = []
    sections = []

    for idx, beat in enumerate(clauses_data["beats"]):
        bid = beat["id"]
        berkas = int(beat["berkas"])
        tag = beat["tag"]
        pause_after = float(beat["pause_after"])
        out_mp3 = os.path.join(VO_DIR, f"{bid}.mp3")
        dur = synth_beat(api_key, style, beat, out_mp3)
        silences = detect_silences(out_mp3)
        print(f"    silences({bid}): {[(round(a,2), round(b,2)) for a,b in silences]}")

        start = round(cursor, 3)
        end = round(cursor + dur, 3)
        spans = align_clauses(beat["clauses"], dur, silences)
        phrases = []
        for pi, (cl_text, (rs, re_)) in enumerate(zip(beat["clauses"], spans)):
            pid = f"p{berkas}_{chr(97 + pi)}"
            ph = {
                "id": pid,
                "beat": bid,
                "berkas": berkas,
                "text": cl_text,
                "rel_start": rs,
                "rel_end": re_,
                "start": round(start + rs, 3),
                "end": round(start + re_, 3),
            }
            phrases.append(ph)
            all_phrases.append(ph)

        cues.append({
            "id": bid,
            "berkas": berkas,
            "tag": tag,
            "file": f"vo_charon/{bid}.mp3",
            "text": beat["text"],
            "start": start,
            "speech_dur": round(dur, 3),
            "end": end,
            "pause_after": pause_after,
            "phrases": phrases,
        })
        sec_start = 0.0 if berkas == 0 else start
        sec_end = round(end + pause_after, 3)
        sections.append({"berkas": berkas, "tag": tag, "start": sec_start, "end": sec_end})
        cursor = sec_end
        if idx < len(clauses_data["beats"]) - 1:
            time.sleep(2.0)

    out_json = {
        "provider": "Google AI Studio (Gemini TTS)",
        "model": MODELS[0],
        "voice": VOICE,
        "style_file": "scripts/charon-default-style.txt",
        "style": style,
        "shorts_pacing": {"tempo": TEMPO, "aligned": True},
        "total_duration": round(cursor, 2),
        "sections": sections,
        "cues": cues,
        "phrases": all_phrases,
    }
    cues_path = os.path.join(BASE_DIR, "cues.json")
    with open(cues_path, "w", encoding="utf-8") as f:
        json.dump(out_json, f, ensure_ascii=False, indent=2)
    print(f"\nDONE! Total duration = {out_json['total_duration']:.2f}s -> {cues_path}")


if __name__ == "__main__":
    main()
