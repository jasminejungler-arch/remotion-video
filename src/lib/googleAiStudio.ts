const GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta";

export const DEFAULT_TEXT_MODEL = "gemini-2.5-flash";
export const DEFAULT_TTS_MODEL = "gemini-3.8-flash-tts";
export const DEFAULT_TTS_VOICE = "Charon";

export interface GeminiClientConfig {
  apiKey: string;
  baseUrl?: string;
}

export interface GenerateTextOptions {
  model?: string;
  systemInstruction?: string;
  temperature?: number;
  maxOutputTokens?: number;
  responseMimeType?: "text/plain" | "application/json";
}

export interface GenerateTextResult {
  text: string;
  model: string;
  finishReason?: string;
}

export interface GenerateVoiceOverOptions {
  model?: string;
  voiceName?: string;
  languageCode?: string;
}

export interface GenerateVoiceOverResult {
  audioBytes: Uint8Array;
  mimeType: string;
  model: string;
  voiceName: string;
}

export interface GeminiModelInfo {
  name: string;
  displayName?: string;
  supportedGenerationMethods?: string[];
}

interface GeminiInlineData {
  mimeType?: string;
  data?: string;
}

interface GeminiPart {
  text?: string;
  inlineData?: GeminiInlineData;
}

interface GeminiResponse {
  candidates?: Array<{
    content?: {
      parts?: GeminiPart[];
    };
    finishReason?: string;
  }>;
  error?: {
    code?: number;
    message?: string;
    status?: string;
  };
}

function getApiUrl(
  baseUrl: string,
  model: string,
  action: "generateContent",
): string {
  const cleanModel = model.replace(/^models\//, "");
  return `${baseUrl}/models/${encodeURIComponent(cleanModel)}:${action}`;
}

function decodeBase64ToBytes(base64: string): Uint8Array {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes;
}

function parseSampleRate(mimeType: string): number {
  const match = /rate=(\d+)/i.exec(mimeType);
  return match ? Number(match[1]) : 24000;
}

/**
 * Wraps raw signed 16-bit little-endian PCM into a standard WAV container
 * when the Gemini TTS endpoint returns audio/L16 or audio/pcm.
 */
export function ensureWavContainer(
  audioBytes: Uint8Array,
  mimeType: string,
): { bytes: Uint8Array; mimeType: string } {
  const lower = mimeType.toLowerCase();
  if (lower.includes("wav")) {
    return { bytes: audioBytes, mimeType: "audio/wav" };
  }

  if (!lower.includes("pcm") && !lower.includes("l16")) {
    return { bytes: audioBytes, mimeType };
  }

  const sampleRate = parseSampleRate(mimeType);
  const numChannels = 1;
  const bitsPerSample = 16;
  const byteRate = (sampleRate * numChannels * bitsPerSample) / 8;
  const blockAlign = (numChannels * bitsPerSample) / 8;
  const dataSize = audioBytes.byteLength;

  const wavBuffer = new ArrayBuffer(44 + dataSize);
  const view = new DataView(wavBuffer);

  const writeString = (offset: number, value: string) => {
    for (let i = 0; i < value.length; i += 1) {
      view.setUint8(offset + i, value.charCodeAt(i));
    }
  };

  writeString(0, "RIFF");
  view.setUint32(4, 36 + dataSize, true);
  writeString(8, "WAVE");
  writeString(12, "fmt ");
  view.setUint32(16, 16, true); // PCM chunk size
  view.setUint16(20, 1, true); // PCM format
  view.setUint16(22, numChannels, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, byteRate, true);
  view.setUint16(32, blockAlign, true);
  view.setUint16(34, bitsPerSample, true);
  writeString(36, "data");
  view.setUint32(40, dataSize, true);

  const output = new Uint8Array(wavBuffer);
  output.set(audioBytes, 44);

  return { bytes: output, mimeType: "audio/wav" };
}

async function postGemini<T>(
  config: GeminiClientConfig,
  url: string,
  body: Record<string, unknown>,
): Promise<T> {
  if (!config.apiKey.trim()) {
    throw new Error(
      "GEMINI_API_KEY belum diisi. Set di file .env atau kirimkan melalui config.apiKey.",
    );
  }

  const response = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-goog-api-key": config.apiKey.trim(),
    },
    body: JSON.stringify(body),
  });

  const payload = (await response.json()) as GeminiResponse;

  if (!response.ok || payload.error) {
    const errMsg =
      payload.error?.message ?? `HTTP ${response.status} ${response.statusText}`;
    throw new Error(`Google AI Studio API error: ${errMsg}`);
  }

  return payload as T;
}

/**
 * Generates text, documentary scripts, or JSON storyboards via Gemini.
 */
export async function generateText(
  config: GeminiClientConfig,
  prompt: string,
  options: GenerateTextOptions = {},
): Promise<GenerateTextResult> {
  const model = options.model ?? DEFAULT_TEXT_MODEL;
  const baseUrl = config.baseUrl ?? GEMINI_API_BASE;
  const url = getApiUrl(baseUrl, model, "generateContent");

  const generationConfig: Record<string, unknown> = {};
  if (options.temperature !== undefined) {
    generationConfig.temperature = options.temperature;
  }
  if (options.maxOutputTokens !== undefined) {
    generationConfig.maxOutputTokens = options.maxOutputTokens;
  }
  if (options.responseMimeType) {
    generationConfig.responseMimeType = options.responseMimeType;
  }

  const body: Record<string, unknown> = {
    contents: [
      {
        role: "user",
        parts: [{ text: prompt }],
      },
    ],
  };

  if (options.systemInstruction) {
    body.systemInstruction = {
      parts: [{ text: options.systemInstruction }],
    };
  }

  if (Object.keys(generationConfig).length > 0) {
    body.generationConfig = generationConfig;
  }

  const data = await postGemini<GeminiResponse>(config, url, body);
  const candidate = data.candidates?.[0];
  const text =
    candidate?.content?.parts
      ?.map((part) => part.text ?? "")
      .join("")
      .trim() ?? "";

  if (!text) {
    throw new Error("Gemini tidak mengembalikan output teks.");
  }

  return {
    text,
    model,
    finishReason: candidate?.finishReason,
  };
}

/**
 * Generates Voice Over (VO) audio using Gemini Flash TTS (default: gemini-3.8-flash-tts).
 */
export async function generateVoiceOver(
  config: GeminiClientConfig,
  text: string,
  options: GenerateVoiceOverOptions = {},
): Promise<GenerateVoiceOverResult> {
  const model = options.model ?? DEFAULT_TTS_MODEL;
  const voiceName = options.voiceName ?? DEFAULT_TTS_VOICE;
  const languageCode = options.languageCode ?? "id-ID";
  const baseUrl = config.baseUrl ?? GEMINI_API_BASE;
  const url = getApiUrl(baseUrl, model, "generateContent");

  const body: Record<string, unknown> = {
    contents: [
      {
        role: "user",
        parts: [{ text }],
      },
    ],
    generationConfig: {
      responseModalities: ["AUDIO"],
      speechConfig: {
        languageCode,
        voiceConfig: {
          prebuiltVoiceConfig: {
            voiceName,
          },
        },
      },
    },
  };

  const data = await postGemini<GeminiResponse>(config, url, body);
  const parts = data.candidates?.[0]?.content?.parts ?? [];
  const audioPart = parts.find((part) => Boolean(part.inlineData?.data));

  if (!audioPart?.inlineData?.data) {
    throw new Error(
      `Model ${model} tidak mengembalikan data audio. Pastikan model mendukung responseModalities: ["AUDIO"].`,
    );
  }

  const rawBytes = decodeBase64ToBytes(audioPart.inlineData.data);
  const rawMime = audioPart.inlineData.mimeType ?? "audio/L16;rate=24000";
  const wav = ensureWavContainer(rawBytes, rawMime);

  return {
    audioBytes: wav.bytes,
    mimeType: wav.mimeType,
    model,
    voiceName,
  };
}

/**
 * Lists available models in Google AI Studio to verify API key & model access.
 */
export async function listModels(
  config: GeminiClientConfig,
): Promise<GeminiModelInfo[]> {
  if (!config.apiKey.trim()) {
    throw new Error("GEMINI_API_KEY belum diisi.");
  }

  const baseUrl = config.baseUrl ?? GEMINI_API_BASE;
  const response = await fetch(`${baseUrl}/models?pageSize=100`, {
    headers: {
      "x-goog-api-key": config.apiKey.trim(),
    },
  });

  const payload = (await response.json()) as {
    models?: GeminiModelInfo[];
    error?: { message?: string };
  };

  if (!response.ok || payload.error) {
    throw new Error(
      `Gagal mengambil daftar model: ${payload.error?.message ?? response.statusText}`,
    );
  }

  return payload.models ?? [];
}
