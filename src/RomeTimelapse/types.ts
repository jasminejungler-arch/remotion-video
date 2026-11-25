export type RomePhaseId =
  | "origin"
  | "imperial"
  | "fire_crisis"
  | "dark_collapse"
  | "climax_surge"
  | "blackout"
  | "buried_medieval"
  | "renaissance"
  | "modern";

export interface EraKeyframe {
  id: RomePhaseId;
  imageFile: string;
  startFrame: number; // inclusive
  endFrame: number; // exclusive
  startYear: number; // negative = BCE, positive = CE
  endYear: number;
  eraLabel: string;
  gradingColors: {
    sky: string;
    vignette: string;
    tint: string;
    contrast: number;
    saturate: number;
    brightness: number;
    sepia: number;
  };
  shakeIntensity: number;
  vfx: {
    embers: number; // 0..1
    smoke: number; // 0..1
    ash: number; // 0..1
    rain: number; // 0..1
    lightning: number; // 0..1
    birds: number; // 0..1
    sunbeams: number; // 0..1
  };
}

// 5 minutes = 300 seconds @ 24 fps = 7200 frames
export const TOTAL_DURATION_FRAMES = 7200;
export const VIDEO_FPS = 24;
export const VIDEO_WIDTH = 1280;
export const VIDEO_HEIGHT = 720;

export const ROME_TIMELINE: EraKeyframe[] = [
  {
    id: "origin",
    imageFile: "rome/era1_origin.jpg",
    startFrame: 0, // 00:00
    endFrame: 960, // 00:40
    startYear: -753,
    endYear: -509,
    eraLabel: "FOUNDING OF ROME",
    gradingColors: {
      sky: "#D0DCE9",
      vignette: "rgba(70, 50, 34, 0.25)",
      tint: "rgba(208, 220, 233, 0.06)",
      contrast: 105,
      saturate: 108,
      brightness: 102,
      sepia: 8,
    },
    shakeIntensity: 0,
    vfx: {
      embers: 0,
      smoke: 0.08,
      ash: 0,
      rain: 0,
      lightning: 0,
      birds: 0.8,
      sunbeams: 0.7,
    },
  },
  {
    id: "imperial",
    imageFile: "rome/era2_imperial.jpg",
    startFrame: 960, // 00:40
    endFrame: 2040, // 01:25
    startYear: -100,
    endYear: 80,
    eraLabel: "PAX ROMANA",
    gradingColors: {
      sky: "#D0DCE9",
      vignette: "rgba(70, 50, 34, 0.22)",
      tint: "rgba(195, 172, 152, 0.08)",
      contrast: 108,
      saturate: 112,
      brightness: 104,
      sepia: 5,
    },
    shakeIntensity: 0,
    vfx: {
      embers: 0,
      smoke: 0.05,
      ash: 0,
      rain: 0,
      lightning: 0,
      birds: 0.6,
      sunbeams: 0.9,
    },
  },
  {
    id: "fire_crisis",
    imageFile: "rome/era3_fire.jpg",
    startFrame: 2040, // 01:25
    endFrame: 3120, // 02:10
    startYear: 64,
    endYear: 410,
    eraLabel: "FIRE & SACK OF ROME",
    gradingColors: {
      sky: "#CCA17B",
      vignette: "rgba(33, 14, 5, 0.55)",
      tint: "rgba(204, 161, 123, 0.18)",
      contrast: 118,
      saturate: 115,
      brightness: 92,
      sepia: 22,
    },
    shakeIntensity: 1.2,
    vfx: {
      embers: 0.85,
      smoke: 0.75,
      ash: 0.45,
      rain: 0,
      lightning: 0.15,
      birds: 0,
      sunbeams: 0,
    },
  },
  {
    id: "dark_collapse",
    imageFile: "rome/era4_collapse.jpg",
    startFrame: 3120, // 02:10
    endFrame: 4200, // 02:55
    startYear: 455,
    endYear: 536,
    eraLabel: "FALL OF THE WEST",
    gradingColors: {
      sky: "#080A0C",
      vignette: "rgba(8, 10, 12, 0.82)",
      tint: "rgba(37, 43, 48, 0.25)",
      contrast: 135,
      saturate: 65,
      brightness: 68,
      sepia: 10,
    },
    shakeIntensity: 1.8,
    vfx: {
      embers: 0.3,
      smoke: 0.85,
      ash: 0.8,
      rain: 0.75,
      lightning: 0.85,
      birds: 0,
      sunbeams: 0,
    },
  },
  {
    id: "climax_surge",
    imageFile: "rome/era5_climax.jpg",
    startFrame: 4200, // 02:55
    endFrame: 4680, // 03:15
    startYear: 537,
    endYear: 552,
    eraLabel: "TOTAL DEVASTATION",
    gradingColors: {
      sky: "#2A2A2D",
      vignette: "rgba(1, 1, 1, 0.88)",
      tint: "rgba(255, 69, 0, 0.22)",
      contrast: 150,
      saturate: 85,
      brightness: 78,
      sepia: 15,
    },
    shakeIntensity: 4.5,
    vfx: {
      embers: 1.0,
      smoke: 1.0,
      ash: 1.0,
      rain: 0.4,
      lightning: 1.0,
      birds: 0,
      sunbeams: 0,
    },
  },
  {
    id: "blackout",
    imageFile: "rome/era6_medieval.jpg",
    startFrame: 4680, // 03:15
    endFrame: 4800, // 03:20 (5 seconds total blackout / audio vacuum)
    startYear: 552,
    endYear: 600,
    eraLabel: "AFTERMATH",
    gradingColors: {
      sky: "#010101",
      vignette: "rgba(0, 0, 0, 1)",
      tint: "rgba(0, 0, 0, 1)",
      contrast: 100,
      saturate: 0,
      brightness: 0,
      sepia: 0,
    },
    shakeIntensity: 0,
    vfx: {
      embers: 0,
      smoke: 0,
      ash: 0,
      rain: 0,
      lightning: 0,
      birds: 0,
      sunbeams: 0,
    },
  },
  {
    id: "buried_medieval",
    imageFile: "rome/era6_medieval.jpg",
    startFrame: 4800, // 03:20
    endFrame: 5640, // 03:55
    startYear: 600,
    endYear: 1350,
    eraLabel: "CAMPO VACCINO",
    gradingColors: {
      sky: "#9C9FA5",
      vignette: "rgba(65, 66, 63, 0.45)",
      tint: "rgba(156, 159, 165, 0.14)",
      contrast: 108,
      saturate: 48,
      brightness: 95,
      sepia: 12,
    },
    shakeIntensity: 0,
    vfx: {
      embers: 0,
      smoke: 0.25,
      ash: 0.15,
      rain: 0,
      lightning: 0,
      birds: 0.35,
      sunbeams: 0.25,
    },
  },
  {
    id: "renaissance",
    imageFile: "rome/era7_renaissance.jpg",
    startFrame: 5640, // 03:55
    endFrame: 6480, // 04:30
    startYear: 1450,
    endYear: 1870,
    eraLabel: "RENAISSANCE & EXCAVATION",
    gradingColors: {
      sky: "#A4B9C9",
      vignette: "rgba(55, 50, 35, 0.30)",
      tint: "rgba(164, 185, 201, 0.10)",
      contrast: 106,
      saturate: 92,
      brightness: 100,
      sepia: 10,
    },
    shakeIntensity: 0,
    vfx: {
      embers: 0,
      smoke: 0.08,
      ash: 0,
      rain: 0,
      lightning: 0,
      birds: 0.55,
      sunbeams: 0.65,
    },
  },
  {
    id: "modern",
    imageFile: "rome/era8_modern.jpg",
    startFrame: 6480, // 04:30
    endFrame: 7200, // 05:00
    startYear: 1920,
    endYear: 2024,
    eraLabel: "ETERNAL CITY",
    gradingColors: {
      sky: "#CFDCE9",
      vignette: "rgba(71, 51, 35, 0.20)",
      tint: "rgba(207, 220, 233, 0.05)",
      contrast: 106,
      saturate: 110,
      brightness: 104,
      sepia: 0,
    },
    shakeIntensity: 0,
    vfx: {
      embers: 0,
      smoke: 0,
      ash: 0,
      rain: 0,
      lightning: 0,
      birds: 0.75,
      sunbeams: 0.85,
    },
  },
];

export function formatHistoricalYear(yearFloat: number): string {
  const y = Math.round(yearFloat);
  if (y < 0) {
    return `${Math.abs(y)} BCE`;
  }
  if (y === 0) {
    return "1 CE";
  }
  if (y >= 1700) {
    return `${y}`;
  }
  return `${y} CE`;
}
