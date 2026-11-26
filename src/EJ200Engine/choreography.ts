export const EJ200_FPS = 30;
export const EJ200_WIDTH = 1920;
export const EJ200_HEIGHT = 1080;
export const EJ200_DURATION_SEC = 30;
export const EJ200_TOTAL_FRAMES = EJ200_DURATION_SEC * EJ200_FPS; // 900 frames

export type EJ200PhaseId =
  | "SHOWROOM"
  | "CUTAWAY"
  | "AFTERBURNER"
  | "EXPLODED"
  | "REASSEMBLY";

export interface EJ200FrameState {
  timeSec: number;
  phase: EJ200PhaseId;
  phaseLabel: string;
  phaseSubtitle: string;
  /** Throttle command 0..1 (0 = Ground Idle, 0.67 = Military Dry 60 kN, 1.0 = Max Reheat 90 kN) */
  throttle: number;
  /** Low-Pressure Fan Spool speed (% of max ~12,500 RPM) */
  n1Pct: number;
  /** High-Pressure Core Spool speed (% of max ~17,800 RPM) */
  n2Pct: number;
  /** Integrated visual rotation angles (rad) */
  lpAngleRad: number;
  hpAngleRad: number;
  /** 0 = solid exterior nacelle, 1 = full X-Ray twin-spool cutaway */
  cutaway: number;
  /** 0 = assembled, 1 = full axial modular CAD explosion */
  explode: number;
  /** 0 = dry thrust, 1 = full 90 kN afterburner/reheat Mach shock diamonds */
  afterburner: number;
  /** Variable-area Con-Di nozzle aperture 0 (converged dry) .. 1 (flared max reheat) */
  nozzleAperture: number;
  /** Camera position & look-at target */
  cameraPos: [number, number, number];
  cameraTarget: [number, number, number];
  /** Live aerospace test-cell telemetry */
  thrustKn: number;
  tetKelvin: number;
  egtCelsius: number;
  opr: number;
  massFlowKgS: number;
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
 * Deterministic throttle profile shared identically with `scripts/ej200-audio/synth_ej200_audio.py`!
 * 0.00 = Ground Idle (4.2 kN)
 * 0.67 = Military Max Dry (60.0 kN)
 * 1.00 = Max Afterburner / Reheat (90.0 kN)
 */
export function getThrottleAtTime(t: number): number {
  if (t < 5.0) {
    // Ground Idle with gentle spool-check blip at 3.2s
    const blip = Math.exp(-Math.pow((t - 3.3) / 0.65, 2)) * 0.22;
    return 0.08 + blip;
  }
  if (t < 11.6) {
    // Cutaway core study: smooth acceleration up to Military Max Dry (60 kN)
    const u = smoothstep(5.0, 11.4, t);
    return lerp(0.14, 0.67, u);
  }
  if (t < 18.4) {
    // MAX AFTERBURNER / REHEAT ENGAGEMENT (60 kN -> 90 kN supersonic plume!)
    if (t < 13.0) {
      return lerp(0.67, 1.0, smoothstep(11.6, 13.0, t));
    }
    if (t < 16.8) {
      return 1.0;
    }
    // Crisp afterburner cutoff & spool down
    return lerp(1.0, 0.32, smoothstep(16.8, 18.4, t));
  }
  if (t < 24.8) {
    // Exploded CAD modular inspection at clean steady turbine speed
    return lerp(0.32, 0.16, smoothstep(18.4, 20.2, t));
  }
  // Reassembly + signature dry power surge & settle
  const surge = Math.exp(-Math.pow((t - 27.0) / 0.7, 2)) * 0.42;
  return 0.16 + surge;
}

// Pre-integrate N1 (LP) & N2 (HP) visual rotation angles so blade rotation is 100% monotonic & smooth
const PRECOMPUTED_ANGLES: Array<{ lp: number; hp: number }> = (() => {
  const arr: Array<{ lp: number; hp: number }> = [{ lp: 0, hp: 0 }];
  const substeps = 4;
  const dt = 1 / (EJ200_FPS * substeps);
  let lp = 0;
  let hp = 0;
  for (let f = 1; f <= EJ200_TOTAL_FRAMES; f++) {
    for (let s = 0; s < substeps; s++) {
      const t = (f - 1 + s / substeps) / EJ200_FPS;
      const thr = getThrottleAtTime(t);
      const dryNorm = clamp(thr / 0.67, 0, 1);
      // Visually crisp blade speed (avoids stroboscopic aliasing at 30fps while feeling fiercely fast at Mil/Reheat)
      const lpVel = 2.6 + dryNorm * 9.8 + Math.max(0, thr - 0.67) * 4.5;
      const hpVel = lpVel * 1.42; // HP core spool turns ~1.42x faster than LP fan!
      lp += lpVel * dt;
      hp += hpVel * dt;
    }
    arr.push({ lp, hp });
  }
  return arr;
})();

export function getEJ200FrameState(frame: number): EJ200FrameState {
  const f = clamp(Math.round(frame), 0, EJ200_TOTAL_FRAMES);
  const t = f / EJ200_FPS;
  const throttle = getThrottleAtTime(t);
  const { lp: lpAngleRad, hp: hpAngleRad } = PRECOMPUTED_ANGLES[f];

  // Afterburner envelope (lights cleanly above throttle 0.69)
  const afterburner = smoothstep(0.68, 0.92, throttle);
  const dryNorm = clamp(throttle / 0.67, 0, 1);

  // Authentic EJ200 N1/N2 spool percentages
  const n1Pct = Number((24 + dryNorm * 72 + afterburner * 4).toFixed(1));
  const n2Pct = Number((58 + dryNorm * 39 + afterburner * 2.6).toFixed(1));

  // Cutaway X-Ray envelope (active 5.0s -> 18.6s, mild translucent core during exploded view)
  const cutIn = smoothstep(5.0, 6.4, t);
  const cutOut = 1 - smoothstep(17.6, 19.0, t);
  const expCut =
    smoothstep(18.5, 20.0, t) * (1 - smoothstep(23.8, 25.2, t)) * 0.35;
  const cutaway = clamp(cutIn * cutOut + expCut, 0, 1);

  // Exploded Axial CAD envelope (18.4s -> 25.4s)
  const expIn = smoothstep(18.4, 20.4, t);
  const expOut = 1 - smoothstep(23.8, 25.6, t);
  const explode = clamp(expIn * expOut, 0, 1);

  // Variable-Area Con-Di Nozzle Aperture:
  // Idle: medium-open (0.45), Dry Military: tightly converged for max dry jet velocity (0.12),
  // Max Reheat / Afterburner: flared wide open (1.0) to pass expanded supersonic reheat flow!
  const dryConverge = lerp(0.42, 0.12, dryNorm);
  const nozzleAperture = lerp(dryConverge, 1.0, afterburner);

  // Generously framed Aerospace Studio Camera Choreography (never clips HUD margins!)
  // Engine runs along Z-axis: +Z = Front Intake Fan (+4.2), -Z = Rear Exhaust Nozzle (-4.6)
  let orbitAngle = 0.65;
  let radius = 12.2;
  let camY = 2.6;
  let targetY = 0.1;
  let targetZ = -0.15;

  if (t < 5.4) {
    // 01 SHOWROOM: Front-3/4 sweeping smoothly across the titanium intake fan & external plumbing
    const u = smoothstep(0, 5.4, t);
    orbitAngle = lerp(0.55, 1.25, u);
    radius = lerp(12.6, 11.4, u);
    camY = lerp(2.7, 2.0, u);
    targetZ = lerp(0.25, 0.0, u);
  } else if (t < 11.8) {
    // 02 CUTAWAY: Broadside axial engineering view inspecting 3-stage fan -> 5-stage HPC -> Combustor -> Turbines
    const u = smoothstep(5.4, 11.8, t);
    orbitAngle = lerp(1.25, 1.85, u);
    radius = lerp(11.4, 10.6, u);
    camY = lerp(2.0, 2.4, u);
    targetZ = lerp(0.0, -0.35, u);
  } else if (t < 18.4) {
    // 03 MAX AFTERBURNER: Dramatic aft-quarter orbit showcasing 16 flaring Con-Di petals & Mach shock-diamond plume!
    const u = smoothstep(11.8, 18.4, t);
    orbitAngle = lerp(1.85, 2.58, u);
    radius = lerp(10.6, 12.8, smoothstep(0.0, 0.45, u));
    camY = lerp(2.4, 1.85, u);
    targetZ = lerp(-0.35, -2.15, smoothstep(0.0, 0.45, u));
  } else if (t < 24.8) {
    // 04 EXPLODED CAD: Pull back wide to frame all 7 axially separated aerospace modules cleanly!
    const u = smoothstep(18.4, 24.8, t);
    orbitAngle = lerp(2.58, 4.52, u);
    radius = lerp(12.8, 15.8, smoothstep(0.0, 0.35, u));
    camY = lerp(1.85, 3.6, smoothstep(0.0, 0.4, u));
    targetZ = lerp(-2.15, -0.1, smoothstep(0.0, 0.35, u));
    targetY = lerp(0.1, 0.2, u);
  } else {
    // 05 PRECISION REASSEMBLY: Sweeping back to iconic front-3/4 Typhoon intake hero angle
    const u = smoothstep(24.8, 30.0, t);
    orbitAngle = lerp(4.52, 5.75, u);
    radius = lerp(15.8, 11.6, u);
    camY = lerp(3.6, 2.35, u);
    targetZ = lerp(-0.1, 0.15, u);
    targetY = lerp(0.2, 0.12, u);
  }

  const camX = Math.sin(orbitAngle) * radius;
  const camZ = Math.cos(orbitAngle) * radius + targetZ * 0.25;

  // Phase Metadata
  let phase: EJ200PhaseId = "SHOWROOM";
  let phaseLabel = "AEROSPACE SHOWROOM";
  let phaseSubtitle = "EUROJET / ROLLS-ROYCE EJ200 · LOW-BYPASS TURBOFAN";
  if (t >= 5.2 && t < 11.8) {
    phase = "CUTAWAY";
    phaseLabel = "X-RAY TWIN-SPOOL CUTAWAY";
    phaseSubtitle = "3-STAGE LP BLISK FAN · 5-STAGE HP CORE · ANNULAR COMBUSTOR";
  } else if (t >= 11.8 && t < 18.4) {
    phase = "AFTERBURNER";
    phaseLabel = "MAX REHEAT · 90 kN AFTERBURNER";
    phaseSubtitle = "VARIABLE CON-DI NOZZLE · MACH SHOCK-DIAMOND EXHAUST";
  } else if (t >= 18.4 && t < 24.8) {
    phase = "EXPLODED";
    phaseLabel = "MODULAR AXIAL CAD ARCHITECTURE";
    phaseSubtitle = "7 INTERCHANGEABLE MODULES · SINGLE-CRYSTAL TURBINE BLADES";
  } else if (t >= 24.8) {
    phase = "REASSEMBLY";
    phaseLabel = "PRECISION MODULE LOCK";
    phaseSubtitle = "60 kN DRY · 90 kN REHEAT · 26:1 OPR · 0.4:1 BYPASS RATIO";
  }

  // Real EJ200 Thermodynamic Telemetry
  const thrustKn = Number((4.2 + Math.pow(dryNorm, 1.85) * 55.8 + afterburner * 30.0).toFixed(1));
  const tetKelvin = Math.round(920 + dryNorm * 880 + afterburner * 35);
  const egtCelsius = Math.round(410 + dryNorm * 470 + afterburner * 940);
  const opr = Number((2.4 + Math.pow(dryNorm, 1.5) * 23.6).toFixed(1));
  const massFlowKgS = Number((18 + dryNorm * 58 + afterburner * 1.5).toFixed(1));

  return {
    timeSec: t,
    phase,
    phaseLabel,
    phaseSubtitle,
    throttle,
    n1Pct,
    n2Pct,
    lpAngleRad,
    hpAngleRad,
    cutaway,
    explode,
    afterburner,
    nozzleAperture,
    cameraPos: [camX, camY, camZ],
    cameraTarget: [0, targetY, targetZ],
    thrustKn,
    tetKelvin,
    egtCelsius,
    opr,
    massFlowKgS,
  };
}
