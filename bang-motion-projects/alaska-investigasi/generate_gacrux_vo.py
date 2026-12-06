#!/usr/bin/env python3
"""Generate raw Gacrux VO for 'Rahasia Kelam Alaska' (Continuous Action Bush Plane Edition)
using the user's default close-mic documentary style (scripts/gacrux-default-style.txt)."""
import base64
import json
import os
import subprocess
import time
import urllib.request
import wave

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(BASE_DIR, "..", ".."))
ENV_PATH = os.path.join(REPO_ROOT, ".env")
STYLE_PATH = os.path.join(REPO_ROOT, "scripts", "gacrux-default-style.txt")
RAW_DIR = os.environ.get("RAW_VO_DIR", os.path.join(BASE_DIR, ".vo_gacrux_raw"))
VO_DIR = os.path.join(BASE_DIR, "vo_gacrux")

VOICE = "Gacrux"
MODELS = [
    "gemini-2.5-flash-preview-tts",
    "gemini-3.1-flash-tts-preview",
    "gemini-3.8-flash-tts",
    "gemini-2.5-pro-preview-tts",
]

# 7 verbatim beats from the original Alaska script!
BEATS = [
    ("b0_hook", 0, "ZONA UDARA · ALASKA", 0.30,
     "Rahasia kelam Alaska yang tidak banyak diketahui dunia."),
    ("b1_intro", 1, "PEDALAMAN ES", 0.32,
     "Alaska terlihat seperti surga es yang tenang, tetapi di balik pegunungan, hutan luas, dan hamparan salju yang tidak berujung, tersimpan sejarah kelam yang jarang dibicarakan. Ada instalasi militer strategis, wilayah yang sangat sulit dijangkau, dan ribuan orang yang menghilang di alam liarnya."),
    ("b2_scale", 2, "SKALA WILAYAH", 0.32,
     "Alaska adalah negara bagian terbesar di Amerika Serikat. Namun sebagian wilayahnya begitu terpencil hingga manusia bisa berada ratusan kilometer dari pemukiman terdekat."),
    ("b3_coldwar", 3, "PERANG DINGIN · BERING", 0.34,
     "Selama Perang Dingin, kedekatan Alaska dengan Rusia menjadikannya wilayah penting dalam strategi pertahanan Amerika Serikat. Di balik keindahan alamnya, Alaska menyimpan sejarah operasi militer dan pengawasan yang berkaitan dengan ketegangan antara dua kekuatan dunia."),
    ("b4_wild", 4, "CUACA EKSTREM", 0.34,
     "Namun sisi paling misterius Alaska bukan hanya sejarah militernya, melainkan alam liarnya yang ekstrem. Hutan lebat, pegunungan terpencil, suhu yang bisa turun drastis, dan cuaca yang berubah tiba-tiba menjadikan perjalanan di wilayah ini sangat berbahaya. Banyak orang menghadapi risiko tersesat, mengalami kecelakaan, atau tidak mampu bertahan menghadapi kondisi alam."),
    ("b5_missing", 5, "SEGITIGA ALASKA", 0.34,
     "Alaska juga dikenal memiliki tingkat laporan orang hilang yang tinggi dibandingkan banyak wilayah lain di Amerika Serikat. Dan inilah yang membuat Alaska begitu menarik sekaligus mengerikan. Di tempat yang terlihat begitu indah, manusia bisa menghilang tanpa meninggalkan banyak petunjuk."),
    ("b6_ending", 6, "HORIZON ARKTIK", 1.25,
     "Alaska bukan sekadar tanah es di ujung Amerika. Ia adalah wilayah tempat keindahan, sejarah geopolitik, dan bahaya alam hidup berdampingan. Dan mungkin, rahasia terbesarnya bukanlah sesuatu yang sengaja disembunyikan manusia, melainkan sesuatu yang sampai sekarang belum berhasil ditemukan manusia."),
]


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


def load_style() -> str:
    with open(STYLE_PATH, "r", encoding="utf-8") as f:
        return f.read().strip()


def ffprobe_dur(path: str) -> float:
    return float(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path],
            text=True,
        ).strip()
    )


def synth_beat(api_key: str, style: str, beat_id: str, text: str, out_mp3: str) -> tuple[float, str]:
    if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 8000:
        d = ffprobe_dur(out_mp3)
        print(f"  [cached] {beat_id}: {d:.3f}s")
        return d, "cached"

    payload = {
        "contents": [{
            "parts": [{
                "text": (
                    f"Instruksi gaya suara:\n{style}\n\n"
                    f"Bacakan naskah berikut dengan tepat kata demi kata tanpa menambah atau mengubah kata apa pun:\n{text}"
                )
            }]
        }],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": VOICE}
                }
            },
        },
    }

    raw_wav = out_mp3 + ".raw.wav"
    for attempt in range(1, 9):
        mdl = MODELS[(attempt - 1) % len(MODELS)]
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent"
        try:
            t0 = time.time()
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
                    "-af", "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-40dB,areverse,silenceremove=start_periods=1:start_silence=0.05:start_threshold=-40dB,areverse",
                    "-ar", "48000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "192k",
                    out_mp3,
                ],
                check=True,
            )
            os.remove(raw_wav)
            dur = ffprobe_dur(out_mp3)
            print(f"  [ok] {beat_id}: {dur:.3f}s (model={mdl}, gen {time.time()-t0:.1f}s, attempt {attempt})")
            return dur, mdl
        except Exception as e:
            if os.path.exists(raw_wav):
                os.remove(raw_wav)
            wait_s = 3 if attempt <= len(MODELS) else 10
            print(f"  [retry {attempt}/8 model={mdl}] {beat_id}: {e} (wait {wait_s}s)")
            time.sleep(wait_s)
    raise RuntimeError(f"Failed to generate Gacrux VO for {beat_id}")


def main():
    api_key = load_api_key()
    style = load_style()
    os.makedirs(RAW_DIR, exist_ok=True)
    os.makedirs(VO_DIR, exist_ok=True)

    cursor = 0.35
    cues = []
    sec_bounds = {}
    print("Generating 7 Gacrux VO beats for 'Alaska — Style Aksi Kontinu'...")
    for idx, (bid, berkas, tag, pause_after, text) in enumerate(BEATS):
        raw_mp3 = os.path.join(RAW_DIR, f"{bid}.mp3")
        dur, mdl = synth_beat(api_key, style, bid, text, raw_mp3)
        start = round(cursor, 3)
        end = round(cursor + dur, 3)
        cues.append({
            "id": bid,
            "berkas": berkas,
            "tag": tag,
            "file": f"vo_gacrux/{bid}.mp3",
            "text": text,
            "start": start,
            "speech_dur": round(dur, 3),
            "end": end,
            "pause_after": pause_after,
        })
        if berkas not in sec_bounds:
            sec_bounds[berkas] = [0.0 if berkas == 0 else start, round(end + pause_after, 3), tag]
        else:
            sec_bounds[berkas][1] = round(end + pause_after, 3)
        cursor = end + pause_after
        if idx < len(BEATS) - 1:
            time.sleep(2.5)

    sections = [
        {"berkas": b, "tag": sec_bounds[b][2], "start": round(sec_bounds[b][0], 3), "end": round(sec_bounds[b][1], 3)}
        for b in sorted(sec_bounds.keys())
    ]
    out_json = {
        "provider": "Google AI Studio (Gemini TTS)",
        "model": MODELS[0],
        "voice": VOICE,
        "style_file": "scripts/gacrux-default-style.txt",
        "style": style,
        "total_duration": round(cursor, 2),
        "sections": sections,
        "cues": cues,
    }
    cues_path = os.path.join(BASE_DIR, "cues.json")
    with open(cues_path, "w", encoding="utf-8") as f:
        json.dump(out_json, f, ensure_ascii=False, indent=2)
    print(f"\nDONE raw VO! Total raw = {cursor:.2f}s. Saved {cues_path}")


if __name__ == "__main__":
    main()
