#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";

const GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta";

function loadDotEnv(envPath) {
  if (!fs.existsSync(envPath)) return;
  const lines = fs.readFileSync(envPath, "utf8").split(/\r?\n/);
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    const eqIndex = trimmed.indexOf("=");
    if (eqIndex === -1) continue;
    const key = trimmed.slice(0, eqIndex).trim();
    let value = trimmed.slice(eqIndex + 1).trim();
    if (
      (value.startsWith('"') && value.endsWith('"')) ||
      (value.startsWith("'") && value.endsWith("'"))
    ) {
      value = value.slice(1, -1);
    }
    if (!process.env[key]) {
      process.env[key] = value;
    }
  }
}

function wrapPcmAsWav(pcmBuffer, mimeType) {
  const lower = mimeType.toLowerCase();
  if (lower.includes("wav")) return pcmBuffer;

  const rateMatch = /rate=(\d+)/i.exec(mimeType);
  const sampleRate = rateMatch ? Number(rateMatch[1]) : 24000;
  const numChannels = 1;
  const bitsPerSample = 16;
  const byteRate = (sampleRate * numChannels * bitsPerSample) / 8;
  const blockAlign = (numChannels * bitsPerSample) / 8;
  const dataSize = pcmBuffer.length;

  const header = Buffer.alloc(44);
  header.write("RIFF", 0);
  header.writeUInt32LE(36 + dataSize, 4);
  header.write("WAVE", 8);
  header.write("fmt ", 12);
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20);
  header.writeUInt16LE(numChannels, 22);
  header.writeUInt32LE(sampleRate, 24);
  header.writeUInt32LE(byteRate, 28);
  header.writeUInt16LE(blockAlign, 32);
  header.writeUInt16LE(bitsPerSample, 34);
  header.write("data", 36);
  header.writeUInt32LE(dataSize, 40);

  return Buffer.concat([header, pcmBuffer]);
}

/**
 * Trims leading/trailing near-silence from 16-bit mono PCM WAV buffer (lightweight pure JS)
 * and returns { wavBuffer, durationSec }.
 */
function trimWavSilence(wavBuf, padSec = 0.04) {
  const sampleRate = wavBuf.readUInt32LE(24);
  const channels = wavBuf.readUInt16LE(22);
  const dataOffset = 44;
  const totalSamples = Math.floor((wavBuf.length - dataOffset) / (2 * channels));

  let peak = 0;
  for (let i = 0; i < totalSamples; i++) {
    const val = Math.abs(wavBuf.readInt16LE(dataOffset + i * 2 * channels));
    if (val > peak) peak = val;
  }
  const thresh = Math.max(peak * 0.025, 220);

  let first = 0;
  while (
    first < totalSamples &&
    Math.abs(wavBuf.readInt16LE(dataOffset + first * 2 * channels)) < thresh
  ) {
    first++;
  }
  let last = totalSamples - 1;
  while (
    last > first &&
    Math.abs(wavBuf.readInt16LE(dataOffset + last * 2 * channels)) < thresh
  ) {
    last--;
  }

  const pad = Math.floor(padSec * sampleRate);
  const startSample = Math.max(0, first - pad);
  const endSample = Math.min(totalSamples, last + pad);
  const pcmSlice = wavBuf.subarray(
    dataOffset + startSample * 2 * channels,
    dataOffset + endSample * 2 * channels,
  );
  const durationSec = (endSample - startSample) / sampleRate;
  const trimmedWav = wrapPcmAsWav(pcmSlice, `audio/L16;rate=${sampleRate}`);
  return { wavBuffer: trimmedWav, durationSec };
}

async function generateTTS(apiKey, model, voice, style, text) {
  const url = `${GEMINI_API_BASE}/models/${encodeURIComponent(model)}:generateContent`;
  const inputText = style ? `${style}\n\n${text}` : text;
  const res = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-goog-api-key": apiKey,
    },
    body: JSON.stringify({
      contents: [{ role: "user", parts: [{ text: inputText }] }],
      generationConfig: {
        responseModalities: ["AUDIO"],
        speechConfig: {
          voiceConfig: {
            prebuiltVoiceConfig: {
              voiceName: voice,
            },
          },
        },
      },
    }),
  });
  const data = await res.json();
  if (!res.ok || data.error) {
    throw new Error(data.error?.message || `HTTP ${res.status}`);
  }
  const audioPart = (data.candidates?.[0]?.content?.parts || []).find(
    (p) => p.inlineData?.data,
  );
  if (!audioPart) throw new Error("No audio returned");
  const raw = Buffer.from(audioPart.inlineData.data, "base64");
  const mime = audioPart.inlineData.mimeType || "audio/L16;rate=24000";
  return wrapPcmAsWav(raw, mime);
}

async function main() {
  loadDotEnv(path.resolve(process.cwd(), ".env"));
  const apiKey = process.env.GEMINI_API_KEY?.trim();
  if (!apiKey) throw new Error("GEMINI_API_KEY missing");

  const model = process.env.GEMINI_TTS_MODEL || "gemini-3.8-flash-tts";
  const voice = process.env.GEMINI_TTS_VOICE || "Charon";
  const style =
    "Ucapkan dalam bahasa Indonesia dengan aksen Indonesia yang natural, tegas, dan berwibawa seperti narator dokumenter Vox, dengan tempo agak cepat, lugas, dan padat untuk YouTube Shorts (jangan terlalu lambat).";

  const scenes = JSON.parse(
    fs.readFileSync(path.resolve(process.cwd(), "vox-project/scenes.json"), "utf8"),
  );
  const outDir = path.resolve(process.cwd(), "public/majapahit/vo");
  fs.mkdirSync(outDir, { recursive: true });

  const lead = 0.25;
  const gap = 0.22;
  let cursor = lead;
  const timings = [];

  for (const s of scenes) {
    const numStr = String(s.scene).padStart(3, "0");
    const outFile = path.join(outDir, `scene-${numStr}.wav`);
    process.stdout.write(`TTS scene-${numStr}... `);
    let wavBuf;
    for (let attempt = 1; attempt <= 3; attempt++) {
      try {
        wavBuf = await generateTTS(apiKey, model, voice, style, s.sentence);
        break;
      } catch (err) {
        if (attempt === 3) throw err;
        await new Promise((r) => setTimeout(r, 2000 * attempt));
      }
    }
    const { wavBuffer, durationSec } = trimWavSilence(wavBuf, 0.04);
    fs.writeFileSync(outFile, wavBuffer);

    const start = Number(cursor.toFixed(3));
    const end = Number((cursor + durationSec).toFixed(3));
    timings.push({
      n: s.scene,
      start,
      end,
      duration: Number(durationSec.toFixed(3)),
      file: `public/majapahit/vo/scene-${numStr}.wav`,
    });
    cursor += durationSec + (s.scene < scenes.length ? gap : 0);
    console.log(`${durationSec.toFixed(2)}s (${start.toFixed(2)}s -> ${end.toFixed(2)}s)`);
  }

  const tail = 0.8;
  const totalSec = Number((cursor + tail).toFixed(3));
  const outMeta = {
    lead,
    gap,
    tail,
    total: totalSec,
    scenes: timings,
  };
  fs.writeFileSync(
    path.resolve(process.cwd(), "vox-project/vo_times.json"),
    JSON.stringify(outMeta, null, 2),
  );
  console.log(`\nTotal VO + lead/tail: ${totalSec.toFixed(2)}s (${timings.length} scenes)`);
}

main().catch((err) => {
  console.error("\nError:", err.message);
  process.exit(1);
});
