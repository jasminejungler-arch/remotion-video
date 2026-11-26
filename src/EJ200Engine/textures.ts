import * as THREE from "three";

export interface EJ200Textures {
  titaniumBump: THREE.CanvasTexture;
  compositeAlbedo: THREE.CanvasTexture;
  compositeBump: THREE.CanvasTexture;
  spinnerStripe: THREE.CanvasTexture;
  combustorLiner: THREE.CanvasTexture;
  hangarFloor: THREE.CanvasTexture;
  contactShadow: THREE.CanvasTexture;
  dispose: () => void;
}

function makeCanvas(w: number, h: number): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  return c;
}

function createBrushedTitaniumBump(): THREE.CanvasTexture {
  const size = 256;
  const canvas = makeCanvas(size, size);
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "#808080";
  ctx.fillRect(0, 0, size, size);

  let seed = 9182;
  const rand = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 0xffffffff;
  };
  for (let y = 0; y < size; y++) {
    const v = Math.floor(105 + rand() * 48);
    ctx.fillStyle = `rgb(${v},${v},${v})`;
    ctx.fillRect(0, y, size, 1);
  }
  // Subtle machined panel seam lines
  ctx.fillStyle = "#484848";
  ctx.fillRect(0, 64, size, 2);
  ctx.fillRect(0, 192, size, 2);

  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(4, 2);
  return tex;
}

function createCompositeTextures(): {
  albedo: THREE.CanvasTexture;
  bump: THREE.CanvasTexture;
} {
  const size = 128;
  const cA = makeCanvas(size, size);
  const ctxA = cA.getContext("2d")!;
  const cB = makeCanvas(size, size);
  const ctxB = cB.getContext("2d")!;

  ctxA.fillStyle = "#171c24";
  ctxA.fillRect(0, 0, size, size);
  ctxB.fillStyle = "#505050";
  ctxB.fillRect(0, 0, size, size);

  const cell = 16;
  for (let y = 0; y < size; y += cell) {
    for (let x = 0; x < size; x += cell) {
      const warp = (x / cell + y / cell) % 4 < 2;
      const gA = warp
        ? ctxA.createLinearGradient(x, y, x + cell, y)
        : ctxA.createLinearGradient(x, y, x, y + cell);
      gA.addColorStop(0, "#171c24");
      gA.addColorStop(0.5, warp ? "#2d3644" : "#222936");
      gA.addColorStop(1, "#161b22");
      ctxA.fillStyle = gA;
      ctxA.fillRect(x + 1, y + 1, cell - 2, cell - 2);

      ctxB.fillStyle = warp ? "#b8b8b8" : "#787878";
      ctxB.fillRect(x + 1, y + 1, cell - 2, cell - 2);
    }
  }

  const albedo = new THREE.CanvasTexture(cA);
  albedo.wrapS = THREE.RepeatWrapping;
  albedo.wrapT = THREE.RepeatWrapping;
  albedo.repeat.set(8, 4);
  albedo.colorSpace = THREE.SRGBColorSpace;

  const bump = new THREE.CanvasTexture(cB);
  bump.wrapS = THREE.RepeatWrapping;
  bump.wrapT = THREE.RepeatWrapping;
  bump.repeat.set(8, 4);

  return { albedo, bump };
}

/**
 * Iconic jet-engine safety rotation spiral on the front titanium nose cone!
 */
function createSpinnerStripeTexture(): THREE.CanvasTexture {
  const w = 512;
  const h = 256;
  const canvas = makeCanvas(w, h);
  const ctx = canvas.getContext("2d")!;

  ctx.fillStyle = "#1c2129";
  ctx.fillRect(0, 0, w, h);

  // Diagonal white safety spiral wrapping cleanly around cone UV
  ctx.strokeStyle = "#f2f5fa";
  ctx.lineWidth = 26;
  ctx.lineCap = "round";
  ctx.beginPath();
  ctx.moveTo(40, h - 18);
  ctx.bezierCurveTo(180, h * 0.65, 310, h * 0.35, w - 30, 14);
  ctx.stroke();

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

/**
 * Perforated aerospace dilution-hole pattern for the annular combustor liner.
 */
function createCombustorLinerTexture(): THREE.CanvasTexture {
  const w = 512;
  const h = 256;
  const canvas = makeCanvas(w, h);
  const ctx = canvas.getContext("2d")!;

  ctx.fillStyle = "#48423c";
  ctx.fillRect(0, 0, w, h);

  // Cooling louvers & primary dilution air ports
  for (let row = 0; row < 5; row++) {
    const y = 32 + row * 48;
    const cols = row % 2 === 0 ? 18 : 36;
    const r = row % 2 === 0 ? 7.5 : 3.5;
    for (let c = 0; c < cols; c++) {
      const x = ((c + 0.5) / cols) * w;
      ctx.fillStyle = "#140e0a";
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = "#7a7066";
      ctx.lineWidth = 1;
      ctx.stroke();
    }
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function createHangarFloorTexture(): THREE.CanvasTexture {
  const size = 1024;
  const canvas = makeCanvas(size, size);
  const ctx = canvas.getContext("2d")!;
  const half = size / 2;

  const grad = ctx.createRadialGradient(half, half, 40, half, half, half);
  grad.addColorStop(0, "#151c27");
  grad.addColorStop(0.45, "#0b0f17");
  grad.addColorStop(1, "#05070b");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, size, size);

  // Precision aviation CAD grid
  ctx.strokeStyle = "rgba(80, 155, 235, 0.09)";
  ctx.lineWidth = 1;
  for (let i = 0; i <= size; i += 32) {
    ctx.beginPath();
    ctx.moveTo(i, 0);
    ctx.lineTo(i, size);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(0, i);
    ctx.lineTo(size, i);
    ctx.stroke();
  }

  // Longitudinal engine thrust-axis datum line
  ctx.strokeStyle = "rgba(56, 189, 248, 0.34)";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(half, 36);
  ctx.lineTo(half, size - 36);
  ctx.stroke();

  ctx.strokeStyle = "rgba(224, 179, 84, 0.22)";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(36, half);
  ctx.lineTo(size - 36, half);
  ctx.stroke();

  // Concentric test-cell azimuth rings
  [185, 290, 395].forEach((r, idx) => {
    ctx.strokeStyle =
      idx === 1 ? "rgba(56, 189, 248, 0.35)" : "rgba(130, 170, 220, 0.14)";
    ctx.lineWidth = idx === 1 ? 2 : 1.2;
    ctx.beginPath();
    ctx.arc(half, half, r, 0, Math.PI * 2);
    ctx.stroke();
  });

  // 360° degree ticks on primary ring
  for (let deg = 0; deg < 360; deg += 5) {
    const rad = (deg * Math.PI) / 180;
    const major = deg % 30 === 0;
    const r0 = 290;
    const r1 = major ? 312 : 299;
    ctx.strokeStyle = major
      ? "rgba(56, 189, 248, 0.52)"
      : "rgba(130, 170, 220, 0.22)";
    ctx.lineWidth = major ? 2 : 1;
    ctx.beginPath();
    ctx.moveTo(half + Math.cos(rad) * r0, half + Math.sin(rad) * r0);
    ctx.lineTo(half + Math.cos(rad) * r1, half + Math.sin(rad) * r1);
    ctx.stroke();
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  return tex;
}

function createContactShadowTexture(): THREE.CanvasTexture {
  const canvas = makeCanvas(256, 256);
  const ctx = canvas.getContext("2d")!;
  const grad = ctx.createRadialGradient(128, 128, 12, 128, 128, 124);
  grad.addColorStop(0, "rgba(0, 0, 0, 0.80)");
  grad.addColorStop(0.55, "rgba(0, 0, 0, 0.36)");
  grad.addColorStop(1, "rgba(0, 0, 0, 0.0)");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 256, 256);
  return new THREE.CanvasTexture(canvas);
}

export function createEJ200Textures(): EJ200Textures {
  const titaniumBump = createBrushedTitaniumBump();
  const { albedo: compositeAlbedo, bump: compositeBump } =
    createCompositeTextures();
  const spinnerStripe = createSpinnerStripeTexture();
  const combustorLiner = createCombustorLinerTexture();
  const hangarFloor = createHangarFloorTexture();
  const contactShadow = createContactShadowTexture();

  return {
    titaniumBump,
    compositeAlbedo,
    compositeBump,
    spinnerStripe,
    combustorLiner,
    hangarFloor,
    contactShadow,
    dispose: () => {
      titaniumBump.dispose();
      compositeAlbedo.dispose();
      compositeBump.dispose();
      spinnerStripe.dispose();
      combustorLiner.dispose();
      hangarFloor.dispose();
      contactShadow.dispose();
    },
  };
}
