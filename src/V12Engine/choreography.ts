export const V12_FPS = 30;
export const V12_WIDTH = 1920;
export const V12_HEIGHT = 1080;
export const V12_DURATION_SEC = 30;
export const V12_TOTAL_FRAMES = V12_DURATION_SEC * V12_FPS; // 900 frames

export type ShowcasePhaseId =
  | "SHOWROOM"
  | "CUTAWAY"
  | "REDLINE"
  | "EXPLODED"
  | "REASSEMBLY";

export interface V12FrameState {
  timeSec: number;
  phase: ShowcasePhaseId;
  phaseLabel: string;
  phaseSubtitle: string;
  /** Displayed real-world RPM (950 .. 9000) */
  rpm: number;
  /** Visual crank angle in radians (visually legible cadence at 30fps, synced smoothly to RPM) */
  crankAngleRad: number;
  /** 0 = solid showroom exterior, 1 = full glass X-ray cutaway */
  cutaway: number;
  /** 0 = assembled, 1 = full exploded CAD assembly */
  explode: number;
  /** 0 = ambient headers, 1 = glowing redline Inconel headers */
  exhaustGlow: number;
  /** 0..1 intensity of 4-stroke combustion chamber visualization */
  combustionIntensity: number;
  /** Camera position in Three.js world space */
  cameraPos: [number, number, number];
  /** Camera look-at target */
  cameraTarget: [number, number, number];
  /** Telemetry readouts */
  powerPs: number;
  torqueNm: number;
  exhaustTempC: number;
  oilPressureBar: number;
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

function smoothstep(edge0: number, edge1: number, x: number): number {
  const t = clamp((x - edge0) / (edge1 - edge0), 0, 1);
  return t * t * (3 - 2 * t);
}

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

/**
 * Deterministic displayed RPM profile matching both the 3D showcase AND the Python V12 audio synthesizer!
 */
export function getRpmAtTime(t: number): number {
  if (t < 5.0) {
    // Warm Showroom Idle with gentle throttle blip at 3.5s
    const blip = Math.exp(-Math.pow((t - 3.6) / 0.55, 2)) * 950;
    return 950 + Math.sin(t * 2.5) * 35 + blip;
  }
  if (t < 11.5) {
    // Cutaway mechanical study: brisk steady cruise climbing cleanly
    const u = smoothstep(5.0, 11.5, t);
    return lerp(1450, 3400, u);
  }
  if (t < 18.2) {
    // High-RPM Redline Dyno Pull (3400 -> 8950 RPM peak!)
    if (t < 16.4) {
      const u = smoothstep(11.5, 16.4, t);
      return lerp(3400, 8950, Math.pow(u, 0.85));
    }
    // High-RPM hold & sharp downshift overrun
    const d = smoothstep(16.4, 18.2, t);
    return lerp(8950, 2600, d);
  }
  if (t < 24.5) {
    // Exploded CAD slow-motion engineering inspection
    const u = smoothstep(18.2, 20.0, t);
    return lerp(2600, 1050, u);
  }
  // Reassembly + decisive final signature blip & settle
  const blip = Math.exp(-Math.pow((t - 26.8) / 0.65, 2)) * 2800;
  return 1100 + blip;
}

/**
 * Computes visual angular velocity (rad/s) for crisp 30fps mechanical legibility
 * without Nyquist aliasing while clearly accelerating during Redline!
 */
function getVisualAngularVel(rpm: number): number {
  // At 950 RPM -> ~3.6 rad/s (~0.57 rev/s, every piston & valve crystal clear)
  // At 8950 RPM -> ~19.5 rad/s (~3.1 rev/s, thrilling fast cadence with zero aliasing)
  const norm = clamp((rpm - 900) / 8100, 0, 1);
  return 3.4 + norm * 16.2;
}

// Pre-integrate visual crank angle across all frames so rotation is 100% continuous & monotonic
const PRECOMPUTED_CRANK_ANGLES: number[] = (() => {
  const arr: number[] = [0];
  const substeps = 4;
  const dt = 1 / (V12_FPS * substeps);
  let angle = 0;
  for (let f = 1; f <= V12_TOTAL_FRAMES; f++) {
    for (let s = 0; s < substeps; s++) {
      const t = (f - 1 + s / substeps) / V12_FPS;
      angle += getVisualAngularVel(getRpmAtTime(t)) * dt;
    }
    arr.push(angle);
  }
  return arr;
})();

export function getV12FrameState(frame: number): V12FrameState {
  const f = clamp(Math.round(frame), 0, V12_TOTAL_FRAMES);
  const t = f / V12_FPS;
  const rpm = getRpmAtTime(t);
  const crankAngleRad = PRECOMPUTED_CRANK_ANGLES[f];

  // Smooth Cutaway X-Ray envelope (active 5.2s -> 18.8s, partial during exploded)
  const cutawayIn = smoothstep(5.0, 6.4, t);
  const cutawayOut = 1 - smoothstep(17.8, 19.2, t);
  const explodedCutaway =
    smoothstep(18.5, 20.0, t) * (1 - smoothstep(23.8, 25.0, t)) * 0.42;
  const cutaway = clamp(cutawayIn * cutawayOut + explodedCutaway, 0, 1);

  // Smooth Exploded CAD envelope (18.4s -> 25.2s)
  const explodeIn = smoothstep(18.4, 20.4, t);
  const explodeOut = 1 - smoothstep(23.8, 25.6, t);
  const explode = clamp(explodeIn * explodeOut, 0, 1);

  // Inconel Exhaust Thermal Glow rises sharply above 5000 RPM and cools smoothly
  const rawHeat = smoothstep(4500, 8800, rpm);
  const afterglow =
    t > 16.4 && t < 20.5 ? (1 - smoothstep(16.4, 20.5, t)) * 0.55 : 0;
  const exhaustGlow = clamp(Math.max(rawHeat, afterglow), 0, 1);

  // Combustion visualization intensity: brightest in Cutaway, Redline & Exploded
  const combustionIntensity = clamp(
    0.25 + cutaway * 0.75 + explode * 0.55,
    0,
    1,
  );

  // Choreographed Automotive Studio Camera Orbit
  // Smooth continuous sweep hitting all iconic angles: Hero 3/4 -> Front Timing -> Low Cranktrain -> High Intake -> Exploded Wide -> Hero Finale
  let orbitAngle = 0.68;
  let radius = 10.6;
  let camY = 3.2;
  let targetY = 0.65;
  let targetZ = 0.0;

  if (t < 5.5) {
    const u = smoothstep(0, 5.5, t);
    orbitAngle = lerp(0.55, 1.35, u);
    radius = lerp(11.4, 9.8, u);
    camY = lerp(3.4, 2.5, u);
    targetY = lerp(0.75, 0.65, u);
  } else if (t < 12.0) {
    const u = smoothstep(5.5, 12.0, t);
    orbitAngle = lerp(1.35, 2.45, u);
    radius = lerp(9.8, 8.6, u);
    camY = lerp(2.5, 3.6, u);
    targetY = lerp(0.65, 0.8, u);
  } else if (t < 18.5) {
    const u = smoothstep(12.0, 18.5, t);
    orbitAngle = lerp(2.45, 3.85, u);
    radius = lerp(8.6, 8.2, Math.sin(u * Math.PI)) - u * 0.4;
    camY = lerp(3.6, 2.1, u);
    targetY = lerp(0.8, 0.5, u);
    targetZ = Math.sin(u * Math.PI) * 0.6;
  } else if (t < 24.8) {
    const u = smoothstep(18.5, 24.8, t);
    orbitAngle = lerp(3.85, 5.35, u);
    radius = lerp(8.2, 13.4, smoothstep(0, 0.35, u));
    camY = lerp(2.1, 4.4, smoothstep(0, 0.45, u));
    targetY = lerp(0.5, 1.15, smoothstep(0, 0.4, u));
  } else {
    const u = smoothstep(24.8, 30.0, t);
    orbitAngle = lerp(5.35, 6.85, u);
    radius = lerp(13.4, 10.4, u);
    camY = lerp(4.4, 2.85, u);
    targetY = lerp(1.15, 0.72, u);
  }

  const camX = Math.sin(orbitAngle) * radius;
  const camZ = Math.cos(orbitAngle) * radius;

  // Phase metadata for Configurator/Engineering HUD
  let phase: ShowcasePhaseId = "SHOWROOM";
  let phaseLabel = "SHOWROOM EXTERIOR";
  let phaseSubtitle = "6.5L NATURALLY ASPIRATED 60° V12 · CARBON & INCONEL";
  if (t >= 5.2 && t < 11.8) {
    phase = "CUTAWAY";
    phaseLabel = "X-RAY ENGINEERING CUTAWAY";
    phaseSubtitle = "7-BEARING CRANKTRAIN · 48-VALVE DOHC KINEMATICS";
  } else if (t >= 11.8 && t < 18.4) {
    phase = "REDLINE";
    phaseLabel = "FULL-LOAD DYNO REDLINE";
    phaseSubtitle = "FIRING ORDER 1-7-5-11-3-9-6-12-2-8-4-10 · 60° PHASE";
  } else if (t >= 18.4 && t < 24.8) {
    phase = "EXPLODED";
    phaseLabel = "EXPLODED CAD ARCHITECTURE";
    phaseSubtitle = "MODULAR SUB-ASSEMBLY SEPARATION · TITANIUM INTERNALS";
  } else if (t >= 24.8) {
    phase = "REASSEMBLY";
    phaseLabel = "PRECISION REASSEMBLY";
    phaseSubtitle = "830 PS @ 9,250 RPM · 718 NM · DRY-SUMP LUBRICATION";
  }

  // Realistic Naturally Aspirated V12 Torque & Power Curves
  const rpmNorm = clamp((rpm - 900) / 8350, 0, 1);
  const torqueCurve =
    430 + 288 * Math.sin(Math.pow(rpmNorm, 0.72) * Math.PI * 0.78);
  const torqueNm = Math.round(torqueCurve);
  const powerPs = Math.round((torqueNm * rpm) / 7023.5);
  const exhaustTempC = Math.round(310 + exhaustGlow * 595 + rpmNorm * 85);
  const oilPressureBar = Number((2.2 + rpmNorm * 4.4).toFixed(1));

  return {
    timeSec: t,
    phase,
    phaseLabel,
    phaseSubtitle,
    rpm: Math.round(rpm),
    crankAngleRad,
    cutaway,
    explode,
    exhaustGlow,
    combustionIntensity,
    cameraPos: [camX, camY, camZ],
    cameraTarget: [0, targetY, targetZ],
    powerPs,
    torqueNm,
    exhaustTempC,
    oilPressureBar,
  };
}
