#!/usr/bin/env python3
"""Measure exact spoken durations of every line using edge-tts (en-US-ChristopherNeural)
and write pinned cue timestamps to cues.json so HTML animation & Cloud Audio stay 100% locked."""
import asyncio
import json
import os
import subprocess
import edge_tts

VOICE = "en-US-ChristopherNeural"
RATE = "+3%"
PITCH = "-2Hz"

# 18 narrative beats grouped into 8 seamless visual scenes (6 acts)
SCRIPT_CUES = [
    # SCENE 1 — VIRAL HOOK A (Pyramids & Golden Pharaoh)
    {"id": "hook_1", "scene": 1, "act": "VIRAL HOOK", "pause_after": 0.65,
     "text": "What if the greatest monuments in human history were built on a system of suffering, inequality, and unimaginable human sacrifice?"},
    {"id": "hook_2", "scene": 1, "act": "VIRAL HOOK", "pause_after": 0.55,
     "text": "Ancient Egypt is remembered for its golden treasures, powerful pharaohs, and magnificent pyramids."},
    {"id": "hook_3", "scene": 1, "act": "VIRAL HOOK", "pause_after": 0.90,
     "text": "But behind this glorious civilization was a much darker reality."},

    # SCENE 2 — INTRODUCTION (3,000 Years Along the Nile)
    {"id": "intro_1", "scene": 2, "act": "INTRODUCTION", "pause_after": 0.50,
     "text": "For more than 3,000 years, ancient Egypt was one of the most powerful civilizations on Earth."},
    {"id": "intro_2", "scene": 2, "act": "INTRODUCTION", "pause_after": 0.55,
     "text": "Its rulers commanded enormous wealth and built monuments designed to survive forever."},
    {"id": "intro_3", "scene": 2, "act": "INTRODUCTION", "pause_after": 0.85,
     "text": "But not everyone shared in that glory."},

    # SCENE 3 — MAIN STORY A (Monumental Pyramid Labor)
    {"id": "labor_1", "scene": 3, "act": "MAIN STORY", "pause_after": 0.45,
     "text": "The pyramids required extraordinary amounts of labor."},
    {"id": "labor_2", "scene": 3, "act": "MAIN STORY", "pause_after": 0.65,
     "text": "Thousands of workers spent years cutting stone, transporting massive blocks, and constructing enormous structures under the burning Egyptian sun."},

    # SCENE 4 — MAIN STORY B (Myth vs Archaeology: Rations, Medicine & Brutal Conditions)
    {"id": "myth_1", "scene": 4, "act": "MAIN STORY", "pause_after": 0.50,
     "text": "But here is something surprising."},
    {"id": "myth_2", "scene": 4, "act": "MAIN STORY", "pause_after": 0.45,
     "text": "Archaeological discoveries suggest that many pyramid workers were not slaves, as popular movies often portray them."},
    {"id": "myth_3", "scene": 4, "act": "MAIN STORY", "pause_after": 0.55,
     "text": "They included organized laborers who received food, shelter, and medical treatment."},
    {"id": "myth_4", "scene": 4, "act": "MAIN STORY", "pause_after": 0.45,
     "text": "However, life was far from easy."},
    {"id": "myth_5", "scene": 4, "act": "MAIN STORY", "pause_after": 0.80,
     "text": "Workers faced exhausting conditions, dangerous construction sites, injuries, and sometimes death."},

    # SCENE 5 — MAIN STORY C (Social Inequality: Elite vs Nile Farmers)
    {"id": "divide_1", "scene": 5, "act": "MAIN STORY", "pause_after": 0.50,
     "text": "Meanwhile, ordinary Egyptians lived in a society with enormous differences between the wealthy elite and the poor."},
    {"id": "divide_2", "scene": 5, "act": "MAIN STORY", "pause_after": 0.90,
     "text": "Pharaohs controlled vast resources, while farmers struggled with taxes, harvests, and floods."},

    # SCENE 6 — TURNING POINT (The Darkest Discovery: Royal Tombs, Retainer Sacrifice & Shabtis)
    {"id": "turn_1", "scene": 6, "act": "TURNING POINT", "pause_after": 0.60,
     "text": "But perhaps the darkest discovery came from the royal tombs."},
    {"id": "turn_2", "scene": 6, "act": "TURNING POINT", "pause_after": 0.55,
     "text": "Ancient Egyptian rulers believed they needed servants, possessions, and protection in the afterlife."},
    {"id": "turn_3", "scene": 6, "act": "TURNING POINT", "pause_after": 0.70,
     "text": "During some early dynasties, servants were actually buried alongside deceased kings."},
    {"id": "turn_4", "scene": 6, "act": "TURNING POINT", "pause_after": 0.55,
     "text": "Later, Egyptians increasingly used statues called shabtis to serve the dead in the afterlife."},
    {"id": "turn_5", "scene": 6, "act": "TURNING POINT", "pause_after": 0.45,
     "text": "This reveals something disturbing:"},
    {"id": "turn_6", "scene": 6, "act": "TURNING POINT", "pause_after": 0.95,
     "text": "The power of the pharaoh did not necessarily end with death."},

    # SCENE 7 — BIG PICTURE (Golden Achievement vs Human Cost)
    {"id": "big_1", "scene": 7, "act": "BIG PICTURE", "pause_after": 0.50,
     "text": "Ancient Egypt was not simply a civilization of beautiful temples and golden treasures."},
    {"id": "big_2", "scene": 7, "act": "BIG PICTURE", "pause_after": 0.50,
     "text": "It was a complex society built on powerful rulers, enormous labor forces, religious beliefs, and deep social inequality."},
    {"id": "big_3", "scene": 7, "act": "BIG PICTURE", "pause_after": 0.45,
     "text": "Its achievements were extraordinary."},
    {"id": "big_4", "scene": 7, "act": "BIG PICTURE", "pause_after": 0.90,
     "text": "But they came with human costs that history should never ignore."},

    # SCENE 8 — POWERFUL ENDING (The Eternal Question)
    {"id": "end_1", "scene": 8, "act": "POWERFUL ENDING", "pause_after": 0.50,
     "text": "Today, the pyramids still stand after thousands of years."},
    {"id": "end_2", "scene": 8, "act": "POWERFUL ENDING", "pause_after": 0.55,
     "text": "They remind us of human intelligence, ambition, and engineering."},
    {"id": "end_3", "scene": 8, "act": "POWERFUL ENDING", "pause_after": 0.65,
     "text": "But they also leave us with an uncomfortable question:"},
    {"id": "end_4", "scene": 8, "act": "POWERFUL ENDING", "pause_after": 2.20,
     "text": "When history celebrates the people who built the greatest monuments, how often do we remember the ordinary people whose lives made those monuments possible?"},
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
    for attempt in range(5):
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

    # Synthesize sequentially or small batches to avoid rate limits
    results = []
    t = 0.70  # 0.70s atmospheric opening breath before first spoken word
    for cue in SCRIPT_CUES:
        dur = await synth_one(cue, tmp_dir)
        entry = {
            "id": cue["id"],
            "scene": cue["scene"],
            "act": cue["act"],
            "text": cue["text"],
            "start": round(t, 3),
            "speech_dur": round(dur, 3),
            "end": round(t + dur, 3),
            "pause_after": cue["pause_after"],
        }
        results.append(entry)
        print(f"  [{entry['scene']}] {entry['id']:10s}  {entry['start']:6.2f}s -> {entry['end']:6.2f}s  ({dur:.2f}s)")
        t += dur + cue["pause_after"]

    total_dur = round(t, 2)
    scenes = {}
    for r in results:
        s = r["scene"]
        if s not in scenes:
            scenes[s] = {"scene": s, "act": r["act"], "start": r["start"], "end": r["end"] + r["pause_after"]}
        else:
            scenes[s]["end"] = round(r["end"] + r["pause_after"], 3)

    # Scene 1 begins at 0.0
    scenes[1]["start"] = 0.0
    out_data = {
        "voice": VOICE,
        "rate": RATE,
        "pitch": PITCH,
        "total_duration": total_dur,
        "scenes": [scenes[k] for k in sorted(scenes)],
        "cues": results,
    }
    out_json = os.path.join(base_dir, "cues.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(out_data, f, indent=2)
    print(f"\nSaved {out_json} — Total duration: {total_dur:.2f}s ({total_dur/60:.2f} min)")


if __name__ == "__main__":
    asyncio.run(main())
