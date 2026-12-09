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

function getArgValue(args, flag, fallback) {
  const index = args.indexOf(flag);
  if (index !== -1 && args[index + 1]) {
    return args[index + 1];
  }
  return fallback;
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

async function callGemini(apiKey, model, body) {
  const cleanModel = model.replace(/^models\//, "");
  const url = `${GEMINI_API_BASE}/models/${encodeURIComponent(cleanModel)}:generateContent`;
  const res = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-goog-api-key": apiKey,
    },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok || data.error) {
    throw new Error(data.error?.message || `HTTP ${res.status}`);
  }
  return data;
}

async function main() {
  loadDotEnv(path.resolve(process.cwd(), ".env"));
  const apiKey = process.env.GEMINI_API_KEY?.trim();

  const [, , command, ...rest] = process.argv;
  if (!command || command === "--help" || command === "-h") {
    console.log(`Google AI Studio Connector CLI
Usage:
  node scripts/ai-studio-cli.mjs check
  node scripts/ai-studio-cli.mjs text "<prompt>" [--model gemini-2.5-flash] [--system "<instruction>"]
  node scripts/ai-studio-cli.mjs tts "<text>" [--out public/vo.wav] [--voice Charon] [--model gemini-2.5-flash-preview-tts] [--style "<gaya/aksen>"]
`);
    process.exit(0);
  }

  if (!apiKey || apiKey === "your_google_ai_studio_api_key_here") {
    console.error(
      "Error: GEMINI_API_KEY belum diset. Isi di file .env terlebih dahulu.",
    );
    process.exit(1);
  }

  if (command === "check") {
    const res = await fetch(`${GEMINI_API_BASE}/models?pageSize=100`, {
      headers: { "x-goog-api-key": apiKey },
    });
    const data = await res.json();
    if (!res.ok || data.error) {
      throw new Error(data.error?.message || `HTTP ${res.status}`);
    }
    const models = (data.models || []).map((m) => m.name.replace(/^models\//, ""));
    const ttsModels = models.filter((m) => m.includes("tts"));
    const flashModels = models.filter((m) => m.includes("flash")).slice(0, 10);
    console.log("Koneksi Google AI Studio berhasil!");
    console.log("Total model tersedia:", models.length);
    console.log("Model TTS ditemukan:", ttsModels.length ? ttsModels.join(", ") : "(tidak ada dengan nama 'tts')");
    console.log("Contoh model Flash:", flashModels.join(", "));
    return;
  }

  if (command === "text") {
    const prompt = rest[0];
    if (!prompt) throw new Error("Prompt teks wajib diisi.");
    const model = getArgValue(
      rest,
      "--model",
      process.env.GEMINI_TEXT_MODEL || "gemini-2.5-flash",
    );
    const system = getArgValue(rest, "--system", "");
    const body = {
      contents: [{ role: "user", parts: [{ text: prompt }] }],
    };
    if (system) {
      body.systemInstruction = { parts: [{ text: system }] };
    }
    const data = await callGemini(apiKey, model, body);
    const text =
      data.candidates?.[0]?.content?.parts?.map((p) => p.text || "").join("") ||
      "";
    console.log(text.trim());
    return;
  }

  if (command === "tts") {
    const text = rest[0];
    if (!text) throw new Error("Teks VO wajib diisi.");
    const model = getArgValue(
      rest,
      "--model",
      process.env.GEMINI_TTS_MODEL || "gemini-2.5-flash-preview-tts",
    );
    const voice = getArgValue(
      rest,
      "--voice",
      process.env.GEMINI_TTS_VOICE || "Charon",
    );
    const lang = getArgValue(
      rest,
      "--lang",
      process.env.GEMINI_TTS_LANG || "id-ID",
    );
    const styleFile = path.resolve(
      process.cwd(),
      process.env.GEMINI_TTS_STYLE_FILE || "scripts/charon-default-style.txt",
    );
    const defaultStyle = fs.existsSync(styleFile)
      ? fs.readFileSync(styleFile, "utf8").trim()
      : (process.env.GEMINI_TTS_STYLE || "").trim();
    const style = getArgValue(rest, "--style", defaultStyle);
    const outPath = getArgValue(rest, "--out", "public/vo.wav");
    const promptText = style
      ? `Instruksi gaya suara:\n${style}\n\nBacakan naskah berikut dengan tepat kata demi kata tanpa menambah kata apa pun:\n${text}`
      : text;

    const data = await callGemini(apiKey, model, {
      contents: [{ role: "user", parts: [{ text: promptText }] }],
      generationConfig: {
        responseModalities: ["AUDIO"],
        speechConfig: {
          languageCode: lang,
          voiceConfig: {
            prebuiltVoiceConfig: {
              voiceName: voice,
            },
          },
        },
      },
    });

    const parts = data.candidates?.[0]?.content?.parts || [];
    const audioPart = parts.find((p) => p.inlineData?.data);
    if (!audioPart) {
      throw new Error(`Model ${model} tidak mengembalikan audio.`);
    }

    const rawBuffer = Buffer.from(audioPart.inlineData.data, "base64");
    const mimeType = audioPart.inlineData.mimeType || "audio/L16;rate=24000";
    const wavBuffer = wrapPcmAsWav(rawBuffer, mimeType);

    const resolvedOut = path.resolve(process.cwd(), outPath);
    fs.mkdirSync(path.dirname(resolvedOut), { recursive: true });
    fs.writeFileSync(resolvedOut, wavBuffer);
    console.log(
      `VO berhasil disimpan ke ${outPath} (${wavBuffer.length} bytes, model: ${model}, voice: ${voice})`,
    );
    return;
  }

  throw new Error(`Command tidak dikenal: ${command}`);
}

main().catch((err) => {
  console.error("Gagal:", err.message);
  process.exit(1);
});
