#!/usr/bin/env python3
"""Generate & align full Gacrux Shorts VO for 'Kilimanjaro: Misi Penyelamatan Arsip Iklim (NatGeo)'
using clean, natural, anti-lebay Gacrux Shorts Storyteller style."""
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
VO_DIR = os.path.join(BASE_DIR, "vo_gacrux")
VOICE = "Gacrux"
MODELS = ["gemini-2.5-flash-preview-tts", "gemini-3.1-flash-tts-preview"]
TEMPO = 1.12

GACRUX_SHORTS_STYLE = (
    "Bacakan naskah dokumenter pendek ini dengan natural, tegas, cepat-terukur, jelas, dan mengalir "
    "penuh rasa ingin tahu seperti pencerita sejarah profesional—tanpa dramatisasi, tanpa nada mendayu-dayu, "
    "dan tanpa intonasi berlebihan. Lafalkan nama, singkatan, dan angka secara natural dalam bahasa Indonesia baku: "
    "Lonnie Thompson dibaca Loni Tomson, 5.895 = lima ribu delapan ratus sembilan puluh lima, "
    "11.700 = sebelas ribu tujuh ratus, 4.200 = empat ribu dua ratus, 5.800 = lima ribu delapan ratus, "
    "Georg Kaser = Georg Kaser, Douglas Hardy = Daglas Hardi, 96 persen = sembilan puluh enam persen, "
    "1912 = seribu sembilan ratus dua belas, 85 persen = delapan puluh lima persen, "
    "WMO = We-Em-O, 2040-an = dua ribu empat puluhan."
)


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
        ["ffmpeg", "-i", path, "-af", "silencedetect=noise=-34dB:d=0.11", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", res.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", res.stderr)]
    return list(zip(starts, ends))


def synth_beat(api_key: str, beat: dict, out_mp3: str) -> float:
    bid = beat["id"]
    if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 8000:
        d = ffprobe_dur(out_mp3)
        print(f"  [cached] {bid}: {d:.3f}s")
        return d

    payload = {
        "contents": [{
            "parts": [{
                "text": (
                    f"Instruksi gaya suara:\n{GACRUX_SHORTS_STYLE}\n\n"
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
            time.sleep(2.5)
    raise RuntimeError(f"Failed Gacrux VO for {bid}")


def align_clauses(clauses: list[dict], dur: float, silences: list[tuple[float, float]]) -> list[tuple[float, float]]:
    n = len(clauses)
    if n == 1:
        return [(0.0, round(dur, 3))]
    weights = [len(c["text"]) for c in clauses]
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
        best_dist = 1.8
        for idx, (s0, s1) in enumerate(silences):
            if idx in used:
                continue
            mid = 0.5 * (s0 + s1)
            dist = abs(mid - tc)
            if dist < best_dist and 0.35 < mid < dur - 0.35:
                best_dist = dist
                best_idx = idx
        if best_idx is not None:
            used.add(best_idx)
            cuts.append(silences[best_idx])
        else:
            cuts.append((round(tc - 0.04, 3), round(tc + 0.04, 3)))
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
    clauses_data = json.load(open(os.path.join(BASE_DIR, "clauses.json"), "r", encoding="utf-8"))
    os.makedirs(VO_DIR, exist_ok=True)

    cursor = 0.30
    cues = []
    all_phrases = []
    sections = []

    for idx, beat in enumerate(clauses_data["beats"]):
        bid = beat["id"]
        berkas = int(beat["berkas"])
        tag = beat["tag"]
        pause_after = float(beat["pause_after"])
        out_mp3 = os.path.join(VO_DIR, f"{bid}.mp3")
        dur = synth_beat(api_key, beat, out_mp3)
        silences = detect_silences(out_mp3)
        print(f"    silences({bid}): {[(round(a,2), round(b,2)) for a,b in silences]}")

        start = round(cursor, 3)
        end = round(cursor + dur, 3)
        spans = align_clauses(beat["clauses"], dur, silences)
        phrases = []
        for cl, (rs, re_) in zip(beat["clauses"], spans):
            ph = {
                "id": cl["id"],
                "beat": bid,
                "berkas": berkas,
                "text": cl["text"],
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
            "file": f"vo_gacrux/{bid}.mp3",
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
        "style_name": "Gacrux Crisp Shorts Storyteller",
        "style": GACRUX_SHORTS_STYLE,
        "shorts_pacing": {"tempo": TEMPO, "aligned": True},
        "total_duration": round(cursor, 2),
        "sections": sections,
        "cues": cues,
        "phrases": all_phrases,
    }
    cues_path = os.path.join(BASE_DIR, "cues.json")
    with open(cues_path, "w", encoding="utf-8") as f:
        json.dump(out_json, f, ensure_ascii=False, indent=2)
    print(f"\nDONE Gacrux Shorts VO! Total duration = {out_json['total_duration']:.2f}s -> {cues_path}")


if __name__ == "__main__":
    main()
