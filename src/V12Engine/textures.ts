import * as THREE from "three";

export interface V12ProceduralTextures {
  carbonAlbedo: THREE.CanvasTexture;
  carbonBump: THREE.CanvasTexture;
  crinkleBump: THREE.CanvasTexture;
  brushedBump: THREE.CanvasTexture;
  floorGrid: THREE.CanvasTexture;
  dispose: () => void;
}

function makeCanvas(width: number, height: number): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  return canvas;
}

function createCarbonTextures(): {
  albedo: THREE.CanvasTexture;
  bump: THREE.CanvasTexture;
} {
  const size = 128;
  const cAlb = makeCanvas(size, size);
  const ctxA = cAlb.getContext("2d")!;
  const cBump = makeCanvas(size, size);
  const ctxB = cBump.getContext("2d")!;

  ctxA.fillStyle = "#111317";
  ctxA.fillRect(0, 0, size, size);
  ctxB.fillStyle = "#404040";
  ctxB.fillRect(0, 0, size, size);

  const cell = 16;
  for (let y = 0; y < size; y += cell) {
    for (let x = 0; x < size; x += cell) {
      const idx = (x / cell + y / cell) % 4;
      const isWarp = idx === 0 || idx === 1;

      const gradA = isWarp
        ? ctxA.createLinearGradient(x, y, x + cell, y)
        : ctxA.createLinearGradient(x, y, x, y + cell);
      gradA.addColorStop(0, "#14171c");
      gradA.addColorStop(0.5, isWarp ? "#2f353f" : "#252a32");
      gradA.addColorStop(1, "#121519");
      ctxA.fillStyle = gradA;
      ctxA.fillRect(x + 1, y + 1, cell - 2, cell - 2);

      const gradB = isWarp
        ? ctxB.createLinearGradient(x, y, x + cell, y)
        : ctxB.createLinearGradient(x, y, x, y + cell);
      gradB.addColorStop(0, "#303030");
      gradB.addColorStop(0.5, "#d8d8d8");
      gradB.addColorStop(1, "#303030");
      ctxB.fillStyle = gradB;
      ctxB.fillRect(x + 1, y + 1, cell - 2, cell - 2);
    }
  }

  const albedo = new THREE.CanvasTexture(cAlb);
  albedo.wrapS = THREE.RepeatWrapping;
  albedo.wrapT = THREE.RepeatWrapping;
  albedo.repeat.set(8, 8);
  albedo.colorSpace = THREE.SRGBColorSpace;

  const bump = new THREE.CanvasTexture(cBump);
  bump.wrapS = THREE.RepeatWrapping;
  bump.wrapT = THREE.RepeatWrapping;
  bump.repeat.set(8, 8);

  return { albedo, bump };
}

function createCrinkleBump(): THREE.CanvasTexture {
  const size = 256;
  const canvas = makeCanvas(size, size);
  const ctx = canvas.getContext("2d")!;
  const img = ctx.createImageData(size, size);
  let seed = 1337;
  const rand = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 0xffffffff;
  };
  for (let i = 0; i < img.data.length; i += 4) {
    const v = Math.floor(80 + rand() * 165);
    img.data[i] = v;
    img.data[i + 1] = v;
    img.data[i + 2] = v;
    img.data[i + 3] = 255;
  }
  ctx.putImageData(img, 0, 0);

  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(6, 6);
  return tex;
}

function createBrushedBump(): THREE.CanvasTexture {
  const size = 256;
  const canvas = makeCanvas(size, size);
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "#808080";
  ctx.fillRect(0, 0, size, size);

  let seed = 4242;
  const rand = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 0xffffffff;
  };

  for (let y = 0; y < size; y++) {
    const shade = Math.floor(96 + rand() * 64);
    ctx.fillStyle = `rgb(${shade},${shade},${shade})`;
    ctx.fillRect(0, y, size, 1);
  }
  for (let i = 0; i < 400; i++) {
    const y = Math.floor(rand() * size);
    const x = Math.floor(rand() * size);
    const w = 24 + Math.floor(rand() * 90);
    const s = rand() > 0.5 ? 200 : 55;
    ctx.fillStyle = `rgba(${s},${s},${s},0.35)`;
    ctx.fillRect(x, y, w, 1);
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(3, 3);
  return tex;
}

function createFloorGridTexture(): THREE.CanvasTexture {
  const size = 1024;
  const canvas = makeCanvas(size, size);
  const ctx = canvas.getContext("2d")!;
  const half = size / 2;

  // Radial studio gradient on obsidian floor
  const bg = ctx.createRadialGradient(half, half, 40, half, half, half);
  bg.addColorStop(0, "#171c24");
  bg.addColorStop(0.45, "#0d1016");
  bg.addColorStop(1, "#06080b");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, size, size);

  // Subtle orthogonal engineering CAD grid
  ctx.strokeStyle = "rgba(120, 165, 220, 0.09)";
  ctx.lineWidth = 1;
  const step = 32;
  for (let i = 0; i <= size; i += step) {
    ctx.beginPath();
    ctx.moveTo(i, 0);
    ctx.lineTo(i, size);
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(0, i);
    ctx.lineTo(size, i);
    ctx.stroke();
  }

  // Major crosshairs
  ctx.strokeStyle = "rgba(218, 178, 92, 0.22)";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(half, 36);
  ctx.lineTo(half, size - 36);
  ctx.moveTo(36, half);
  ctx.lineTo(size - 36, half);
  ctx.stroke();

  // Turntable concentric precision calibration rings
  const radii = [165, 255, 345, 425];
  radii.forEach((r, idx) => {
    ctx.strokeStyle =
      idx === 1
        ? "rgba(220, 180, 95, 0.38)"
        : "rgba(140, 180, 230, 0.16)";
    ctx.lineWidth = idx === 1 ? 2 : 1.25;
    ctx.beginPath();
    ctx.arc(half, half, r, 0, Math.PI * 2);
    ctx.stroke();
  });

  // 360-degree tick marks around main calibration ring
  for (let deg = 0; deg < 360; deg += 5) {
    const rad = (deg * Math.PI) / 180;
    const isMajor = deg % 30 === 0;
    const r0 = 255;
    const r1 = isMajor ? 275 : 264;
    ctx.strokeStyle = isMajor
      ? "rgba(235, 195, 110, 0.55)"
      : "rgba(160, 195, 235, 0.24)";
    ctx.lineWidth = isMajor ? 2 : 1;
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

export function createV12ProceduralTextures(): V12ProceduralTextures {
  const { albedo: carbonAlbedo, bump: carbonBump } = createCarbonTextures();
  const crinkleBump = createCrinkleBump();
  const brushedBump = createBrushedBump();
  const floorGrid = createFloorGridTexture();

  return {
    carbonAlbedo,
    carbonBump,
    crinkleBump,
    brushedBump,
    floorGrid,
    dispose: () => {
      carbonAlbedo.dispose();
      carbonBump.dispose();
      crinkleBump.dispose();
      brushedBump.dispose();
      floorGrid.dispose();
    },
  };
}
