#!/usr/bin/env python3
"""Generate Indonesian documentary VO using Google AI Studio Gemini TTS (Gacrux)
with user's exact calm authoritative female documentary style prompt, and output
millisecond-accurate cues.json + vo_gacrux/*.mp3 clips."""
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
VO_DIR = os.path.join(BASE_DIR, "vo_gacrux")

MODEL = "gemini-2.5-flash-preview-tts"
FALLBACK_MODELS = [
    "gemini-2.5-flash-preview-tts",
    "gemini-3.1-flash-tts-preview",
    "gemini-3.8-flash-tts",
    "gemini-2.5-pro-preview-tts",
]
VOICE = "Gacrux"
STYLE = (
    "Berbicaralah dengan gaya dokumenter wanita dewasa, tenang, dan berwibawa. "
    "Gunakan tempo yang terkendali dan cenderung lambat, dengan pelafalan bahasa Indonesia yang jelas. "
    "Ciptakan suasana yang misterius dan penuh ketegangan, disertai jeda dramatis yang halus serta penekanan pada pengungkapan hal-hal penting. "
    "Tampilkan kesan yang alami, serius, dan sinematik. "
    "Hindari emosi yang berlebihan maupun cara penyampaian yang terdengar kaku seperti robot."
)

# 12 cohesive visual-beat script segments (100% verbatim Indonesian script!)
BEATS = [
    ("hook_1", 0, "DASAR LAUT", 0.55,
     "Manusia telah menjelajahi luar angkasa, tetapi sebagian besar dasar laut Bumi justru masih menjadi misteri."),
    ("hook_2", 0, "DASAR LAUT", 0.85,
     "Di bawah permukaan samudra, terdapat pegunungan raksasa, gunung berapi, makhluk aneh, bahkan ekosistem yang mampu bertahan tanpa sinar matahari."),
    ("intro_1", 1, "SKALA 70%", 0.85,
     "Laut menutupi lebih dari 70 persen permukaan Bumi. Namun, kedalaman samudra menyimpan dunia yang jauh berbeda dari kehidupan yang kita kenal."),
    ("vent_1", 2, "HIDROTERMAL", 0.48,
     "Di dasar laut terdapat lubang hidrotermal yang mengeluarkan air panas kaya mineral dari dalam kerak Bumi."),
    ("vent_2", 2, "HIDROTERMAL", 0.85,
     "Di sekitarnya, kehidupan berkembang tanpa bergantung langsung pada cahaya matahari. Mikroorganisme menggunakan energi kimia untuk bertahan hidup."),
    ("life_1", 3, "EKOSISTEM EKSTREM", 0.90,
     "Lebih mengejutkan lagi, para ilmuwan menemukan makhluk yang mampu hidup di tekanan ekstrem, dalam kegelapan total, dan suhu yang sangat rendah."),
    ("turn_1", 4, "TEKANAN EKSTREM", 0.50,
     "Tetapi misteri terbesarnya adalah seberapa banyak yang belum kita ketahui."),
    ("turn_2", 4, "TEKANAN EKSTREM", 0.52,
     "Menjelajahi dasar laut sangat sulit karena tekanan air meningkat drastis seiring kedalaman."),
    ("turn_3", 4, "TEKANAN EKSTREM", 0.95,
     "Peralatan biasa bisa hancur sebelum mencapai bagian terdalam samudra."),
    ("big_1", 5, "GAMBARAN BESAR", 0.90,
     "Dasar laut bukan sekadar tempat gelap yang kosong. Di sana mungkin masih terdapat spesies baru, sumber daya alam, dan petunjuk penting tentang asal-usul kehidupan di Bumi."),
    ("end_1", 6, "RAHASIA TERBESAR", 0.65,
     "Kita sering melihat laut sebagai sesuatu yang sudah kita kenal. Padahal, tepat di bawah permukaannya, terdapat dunia yang sebagian besarnya masih belum terungkap."),
    ("end_2", 6, "RAHASIA TERBESAR", 2.20,
     "Dan mungkin, salah satu penemuan terbesar dalam sejarah manusia bukan berada di luar angkasa, melainkan tersembunyi tepat di bawah kaki kita."),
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


def update_env_defaults():
    if not os.path.exists(ENV_PATH):
        return
    with open(ENV_PATH, "r", encoding="utf-8") as f:
        lines = f.readlines()
    updates = {
        "GEMINI_TTS_MODEL": MODEL,
        "GEMINI_TTS_VOICE": VOICE,
        "GEMINI_TTS_STYLE": f'"{STYLE}"',
    }
    seen = set()
    out = []
    for line in lines:
        s = line.strip()
        replaced = False
        for k, v in updates.items():
            if s.startswith(f"{k}="):
                out.append(f"{k}={v}\n")
                seen.add(k)
                replaced = True
                break
        if not replaced:
            out.append(line)
    for k, v in updates.items():
        if k not in seen:
            out.append(f"{k}={v}\n")
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        f.writelines(out)
    print("Updated .env default TTS voice -> Gacrux + revised documentary style.")


def ffprobe_dur(path: str) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path],
        text=True,
    ).strip()
    return float(out)


def synth_beat(api_key: str, beat_id: str, text: str, out_mp3: str) -> float:
    if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 8000:
        d = ffprobe_dur(out_mp3)
        print(f"  [cached] {beat_id}: {d:.3f}s")
        return d

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": f"Instruksi gaya suara: {STYLE}\n\nBacakan naskah berikut dengan tepat kata demi kata tanpa menambah kata apa pun:\n{text}"}]}],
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
        mdl = FALLBACK_MODELS[(attempt - 1) % len(FALLBACK_MODELS)]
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

            # Trim ONLY leading & trailing dead air cleanly (preserving Gacrux's internal dramatic pauses!)
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error", "-i", raw_wav,
                    "-af", "silenceremove=start_periods=1:start_silence=0.05:start_threshold=-40dB,areverse,silenceremove=start_periods=1:start_silence=0.06:start_threshold=-40dB,areverse",
                    "-ar", "48000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "192k",
                    out_mp3,
                ],
                check=True,
            )
            os.remove(raw_wav)
            dur = ffprobe_dur(out_mp3)
            print(f"  [ok] {beat_id}: {dur:.3f}s (model={mdl}, gen {time.time()-t0:.1f}s, attempt {attempt})")
            return dur
        except Exception as e:
            if os.path.exists(raw_wav):
                os.remove(raw_wav)
            wait_s = 3 if attempt <= len(FALLBACK_MODELS) else 10
            print(f"  [retry {attempt}/8 model={mdl}] {beat_id}: {e} (wait {wait_s}s)")
            time.sleep(wait_s)
    raise RuntimeError(f"Failed to generate Gacrux VO for {beat_id}")


def main():
    api_key = load_api_key()
    update_env_defaults()
    os.makedirs(VO_DIR, exist_ok=True)

    cursor = 0.65
    cues = []
    sec_bounds = {}

    print(f"Generating 12 Gacrux VO beats via Google AI Studio ({MODEL})...")
    for idx, (bid, berkas, tag, pause_after, text) in enumerate(BEATS):
        out_mp3 = os.path.join(VO_DIR, f"{bid}.mp3")
        dur = synth_beat(api_key, bid, text, out_mp3)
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
            time.sleep(1.2)

    sections = []
    for b in sorted(sec_bounds.keys()):
        st, en, tg = sec_bounds[b]
        sections.append({"berkas": b, "tag": tg, "start": round(st, 3), "end": round(en, 3)})

    total_dur = round(cursor, 2)
    out_json = {
        "provider": "Google AI Studio (Gemini TTS)",
        "model": MODEL,
        "voice": VOICE,
        "style": STYLE,
        "total_duration": total_dur,
        "sections": sections,
        "cues": cues,
    }
    cues_path = os.path.join(BASE_DIR, "cues.json")
    with open(cues_path, "w", encoding="utf-8") as f:
        json.dump(out_json, f, ensure_ascii=False, indent=2)
    print(f"\nDONE! Saved {cues_path} -> total_duration = {total_dur:.2f}s across {len(cues)} Gacrux beats.")
    for s in sections:
        print(f"  BERKAS {s['berkas']:02d} ({s['tag']}): {s['start']:.2f}s .. {s['end']:.2f}s")


if __name__ == "__main__":
    main()
