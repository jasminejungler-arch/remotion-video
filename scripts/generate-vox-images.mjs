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

async function generateSceneImage({
  apiKey,
  model,
  prompt,
  refImagePath,
  outPath,
}) {
  const parts = [];
  if (refImagePath && fs.existsSync(refImagePath)) {
    const refData = fs.readFileSync(refImagePath).toString("base64");
    parts.push({
      inlineData: {
        mimeType: "image/png",
        data: refData,
      },
    });
    parts.push({
      text: `Use the attached image ONLY as a visual style reference (same warm vintage cream paper texture, same flat editorial typography print quality, same muted VOX paper-collage color palette, same subtle paper drop shadows, same vertical 9:16 framing). Do NOT copy its subject or text. Create a brand new scene strictly following this prompt:\n\n${prompt}`,
    });
  } else {
    parts.push({ text: prompt });
  }

  const url = `${GEMINI_API_BASE}/models/${encodeURIComponent(model)}:generateContent`;
  const body = {
    contents: [{ role: "user", parts }],
    generationConfig: {
      responseModalities: ["IMAGE"],
      imageConfig: {
        aspectRatio: "9:16",
      },
    },
  };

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

  const respParts = data.candidates?.[0]?.content?.parts || [];
  const imgPart = respParts.find((p) => p.inlineData?.data);
  if (!imgPart) {
    throw new Error(
      `Model ${model} tidak mengembalikan gambar. Response: ${JSON.stringify(data).slice(0, 300)}`,
    );
  }

  const buf = Buffer.from(imgPart.inlineData.data, "base64");
  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  fs.writeFileSync(outPath, buf);
  return { bytes: buf.length, mimeType: imgPart.inlineData.mimeType };
}

async function main() {
  loadDotEnv(path.resolve(process.cwd(), ".env"));
  const apiKey = process.env.GEMINI_API_KEY?.trim();
  if (!apiKey) throw new Error("GEMINI_API_KEY tidak ditemukan di .env");

  const args = process.argv.slice(2);
  const model =
    args.find((a) => a.startsWith("--model="))?.split("=")[1] ||
    "gemini-3.1-flash-image-preview";
  const onlyArg = args.find((a) => a.startsWith("--only="))?.split("=")[1];
  const fromArg = Number(
    args.find((a) => a.startsWith("--from="))?.split("=")[1] || 1,
  );
  const toArg = Number(
    args.find((a) => a.startsWith("--to="))?.split("=")[1] || 999,
  );
  const noRef = args.includes("--no-ref");
  const extraInstruction =
    args.find((a) => a.startsWith("--extra="))?.split("=")[1] || "";

  const scenesPath = path.resolve(process.cwd(), "vox-project/scenes.json");
  const scenes = JSON.parse(fs.readFileSync(scenesPath, "utf8"));
  const outDir = path.resolve(process.cwd(), "vox-project/images");
  const refPath = path.join(outDir, "scene-001.png");

  const targets = onlyArg
    ? onlyArg
        .split(",")
        .map((n) => Number(n.trim()))
        .filter(Boolean)
    : scenes
        .map((s) => s.scene)
        .filter((n) => n >= fromArg && n <= toArg);

  for (const sceneNum of targets) {
    const scene = scenes.find((s) => s.scene === sceneNum);
    if (!scene) continue;
    const filename = `scene-${String(sceneNum).padStart(3, "0")}.png`;
    const outPath = path.join(outDir, filename);
    const useRef = !noRef && sceneNum > 1 && fs.existsSync(refPath);
    const prompt = extraInstruction
      ? `${scene.image_prompt}\n\nAdditional quality note: ${extraInstruction}`
      : scene.image_prompt;

    process.stdout.write(
      `Generating ${filename} (${scene.editorial_title})${useRef ? " [with style ref]" : ""}... `,
    );
    const result = await generateSceneImage({
      apiKey,
      model,
      prompt,
      refImagePath: useRef ? refPath : null,
      outPath,
    });
    console.log(`OK (${result.bytes} bytes, ${result.mimeType})`);
  }
}

main().catch((err) => {
  console.error("\nError:", err.message);
  process.exit(1);
});
