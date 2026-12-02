#!/usr/bin/env python3
"""Measure exact spoken durations for 'Rahasia Dunia yang Tersembunyi di Dasar Laut'
using edge-tts (id-ID-ArdiNeural) and write pinned timestamps to cues.json."""
import asyncio
import json
import os
import subprocess
import edge_tts

VOICE = "id-ID-ArdiNeural"
RATE = "+3%"
PITCH = "-3Hz"

SCRIPT_CUES = [
    # BERKAS 00 — VIRAL HOOK (Luar Angkasa vs Dasar Laut)
    {"id": "hook_1", "berkas": 0, "tag": "DASAR LAUT", "pause_after": 0.55,
     "text": "Manusia telah menjelajahi luar angkasa, tetapi sebagian besar dasar laut Bumi justru masih menjadi misteri."},
    {"id": "hook_2", "berkas": 0, "tag": "DASAR LAUT", "pause_after": 0.85,
     "text": "Di bawah permukaan samudra, terdapat pegunungan raksasa, gunung berapi, makhluk aneh, bahkan ekosistem yang mampu bertahan tanpa sinar matahari."},

    # BERKAS 01 — INTRODUCTION (70% Permukaan Bumi)
    {"id": "intro_1", "berkas": 1, "tag": "SKALA 70%", "pause_after": 0.45,
     "text": "Laut menutupi lebih dari 70 persen permukaan Bumi."},
    {"id": "intro_2", "berkas": 1, "tag": "SKALA 70%", "pause_after": 0.85,
     "text": "Namun, kedalaman samudra menyimpan dunia yang jauh berbeda dari kehidupan yang kita kenal."},

    # BERKAS 02 — MAIN STORY A (Lubang Hidrotermal & Kemosintesis)
    {"id": "vent_1", "berkas": 2, "tag": "HIDROTERMAL", "pause_after": 0.45,
     "text": "Di dasar laut terdapat lubang hidrotermal yang mengeluarkan air panas kaya mineral dari dalam kerak Bumi."},
    {"id": "vent_2", "berkas": 2, "tag": "HIDROTERMAL", "pause_after": 0.45,
     "text": "Di sekitarnya, kehidupan berkembang tanpa bergantung langsung pada cahaya matahari."},
    {"id": "vent_3", "berkas": 2, "tag": "HIDROTERMAL", "pause_after": 0.85,
     "text": "Mikroorganisme menggunakan energi kimia untuk bertahan hidup."},

    # BERKAS 03 — MAIN STORY B (Makhluk Ekstrem Laut Dalam)
    {"id": "life_1", "berkas": 3, "tag": "EKOSISTEM EKSTREM", "pause_after": 0.90,
     "text": "Lebih mengejutkan lagi, para ilmuwan menemukan makhluk yang mampu hidup di tekanan ekstrem, dalam kegelapan total, dan suhu yang sangat rendah."},

    # BERKAS 04 — TURNING POINT (Tekanan Ekstrem & Penghancuran Peralatan)
    {"id": "turn_1", "berkas": 4, "tag": "TEKANAN EKSTREM", "pause_after": 0.50,
     "text": "Tetapi misteri terbesarnya adalah seberapa banyak yang belum kita ketahui."},
    {"id": "turn_2", "berkas": 4, "tag": "TEKANAN EKSTREM", "pause_after": 0.50,
     "text": "Menjelajahi dasar laut sangat sulit karena tekanan air meningkat drastis seiring kedalaman."},
    {"id": "turn_3", "berkas": 4, "tag": "TEKANAN EKSTREM", "pause_after": 0.95,
     "text": "Peralatan biasa bisa hancur sebelum mencapai bagian terdalam samudra."},

    # BERKAS 05 — BIG PICTURE (Spesies Baru, Sumber Daya, Asal-Usul Kehidupan)
    {"id": "big_1", "berkas": 5, "tag": "GAMBARAN BESAR", "pause_after": 0.45,
     "text": "Dasar laut bukan sekadar tempat gelap yang kosong."},
    {"id": "big_2", "berkas": 5, "tag": "GAMBARAN BESAR", "pause_after": 0.90,
     "text": "Di sana mungkin masih terdapat spesies baru, sumber daya alam, dan petunjuk penting tentang asal-usul kehidupan di Bumi."},

    # BERKAS 06 — ENDING (Tepat di Bawah Kaki Kita)
    {"id": "end_1", "berkas": 6, "tag": "RAHASIA TERBESAR", "pause_after": 0.45,
     "text": "Kita sering melihat laut sebagai sesuatu yang sudah kita kenal."},
    {"id": "end_2", "berkas": 6, "tag": "RAHASIA TERBESAR", "pause_after": 0.65,
     "text": "Padahal, tepat di bawah permukaannya, terdapat dunia yang sebagian besarnya masih belum terungkap."},
    {"id": "end_3", "berkas": 6, "tag": "RAHASIA TERBESAR", "pause_after": 2.10,
     "text": "Dan mungkin, salah satu penemuan terbesar dalam sejarah manusia bukan berada di luar angkasa, melainkan tersembunyi tepat di bawah kaki kita."},
]


def mp3_duration_sec(path: str) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path],
        text=True,
    ).strip()
    return float(out)


async def synth_one(cue, tmp_dir):
    mp3_path = os.path.join(tmp_dir, f"{cue['id']}.mp3")
    if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 1000:
        return mp3_duration_sec(mp3_path)
    last_err = None
    for attempt in range(6):
        try:
            comm = edge_tts.Communicate(cue["text"], VOICE, rate=RATE, pitch=PITCH)
            await comm.save(mp3_path)
            if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 1000:
                return mp3_duration_sec(mp3_path)
        except Exception as e:
            last_err = e
            await asyncio.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"Failed TTS for {cue['id']}: {last_err}")


async def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    tmp_dir = os.path.join(base_dir, ".tmp_vo")
    os.makedirs(tmp_dir, exist_ok=True)

    results = []
    t = 0.65
    for cue in SCRIPT_CUES:
        dur = await synth_one(cue, tmp_dir)
        entry = {
            "id": cue["id"],
            "berkas": cue["berkas"],
            "tag": cue["tag"],
            "text": cue["text"],
            "start": round(t, 3),
            "speech_dur": round(dur, 3),
            "end": round(t + dur, 3),
            "pause_after": cue["pause_after"],
        }
        results.append(entry)
        print(f"  [BERKAS 0{entry['berkas']}] {entry['id']:8s}  {entry['start']:6.2f}s -> {entry['end']:6.2f}s  ({dur:.2f}s)")
        t += dur + cue["pause_after"]

    total_dur = round(t, 2)
    sections = {}
    for r in results:
        b = r["berkas"]
        if b not in sections:
            sections[b] = {"berkas": b, "tag": r["tag"], "start": r["start"], "end": round(r["end"] + r["pause_after"], 3)}
        else:
            sections[b]["end"] = round(r["end"] + r["pause_after"], 3)
    sections[0]["start"] = 0.0

    out_data = {
        "voice": VOICE,
        "rate": RATE,
        "pitch": PITCH,
        "total_duration": total_dur,
        "sections": [sections[k] for k in sorted(sections)],
        "cues": results,
    }
    out_json = os.path.join(base_dir, "cues.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(out_data, f, indent=2, ensure_ascii=False)
    print(f"\nSaved {out_json} — Total duration: {total_dur:.2f}s ({total_dur/60:.2f} min)")


if __name__ == "__main__":
    asyncio.run(main())
