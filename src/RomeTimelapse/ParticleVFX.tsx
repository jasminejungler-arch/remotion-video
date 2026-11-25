import React from "react";
import { useCurrentFrame } from "remotion";
import { EraKeyframe, VIDEO_WIDTH, VIDEO_HEIGHT } from "./types";

interface ParticleVFXProps {
  era: EraKeyframe;
}

// Deterministic pseudo-random helper
function hash01(n: number): number {
  const x = Math.sin(n * 127.1 + 311.7) * 43758.5453123;
  return x - Math.floor(x);
}

export const ParticleVFX: React.FC<ParticleVFXProps> = ({ era }) => {
  const frame = useCurrentFrame();
  const { embers, smoke, ash, rain, lightning, birds, sunbeams } = era.vfx;

  // Lightning bolt trigger (deterministic 2-frame jagged strike)
  const boltSeed = Math.floor(frame / 2);
  const boltRand = hash01(boltSeed * 19.37);
  const showBolt = lightning > 0.1 && boltRand > 1 - 0.05 * lightning;
  const boltX = 280 + hash01(boltSeed * 7.13) * 720;

  return (
    <svg
      width={VIDEO_WIDTH}
      height={VIDEO_HEIGHT}
      viewBox={`0 0 ${VIDEO_WIDTH} ${VIDEO_HEIGHT}`}
      style={{
        position: "absolute",
        inset: 0,
        width: "100%",
        height: "100%",
        pointerEvents: "none",
        zIndex: 30,
      }}
    >
      <defs>
        <linearGradient id="sunbeamGrad" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#FFF5DC" stopOpacity="0.24" />
          <stop offset="100%" stopColor="#FFF5DC" stopOpacity="0" />
        </linearGradient>
        <radialGradient id="smokePuff" cx="50%" cy="50%" r="50%">
          <stop
            offset="0%"
            stopColor={era.id === "buried_medieval" ? "#9C9FA5" : "#2A2420"}
            stopOpacity="0.55"
          />
          <stop offset="100%" stopColor="#1A1614" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="fireGlow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#FF7A18" stopOpacity="0.85" />
          <stop offset="45%" stopColor="#FF4500" stopOpacity="0.45" />
          <stop offset="100%" stopColor="#FF4500" stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* 1. Golden Mediterranean Sunbeams / God Rays (Acts 1, 2, 7, 8) */}
      {sunbeams > 0.05 && (
        <g opacity={sunbeams * (0.65 + 0.15 * Math.sin(frame * 0.02))}>
          <polygon
            points={`140,0 420,0 ${760 + Math.sin(frame * 0.01) * 30},720 340,720`}
            fill="url(#sunbeamGrad)"
          />
          <polygon
            points={`540,0 760,0 ${1060 + Math.cos(frame * 0.012) * 25},720 780,720`}
            fill="url(#sunbeamGrad)"
          />
        </g>
      )}

      {/* 2. Drifting Mediterranean Clouds / Atmospheric Mist */}
      {(sunbeams > 0.2 || era.id === "buried_medieval") && (
        <g opacity={era.id === "buried_medieval" ? 0.35 : 0.22}>
          {[0, 1, 2, 3].map((i) => {
            const speed = 0.35 + i * 0.12;
            const cx = ((hash01(i * 11.3) * 1600 + frame * speed) % 1680) - 200;
            const cy = 65 + i * 38;
            return (
              <ellipse
                key={`cloud-${i}`}
                cx={cx}
                cy={cy}
                rx={160 + i * 35}
                ry={26 + i * 6}
                fill="#FFFFFF"
                opacity={0.45}
              />
            );
          })}
        </g>
      )}

      {/* 3. Soaring Mediterranean Birds (Acts 1, 2, 6, 7, 8) */}
      {birds > 0.05 && (
        <g opacity={birds * 0.75} stroke="#2B241E" strokeWidth="1.6" fill="none">
          {[0, 1, 2, 3, 4, 5].map((i) => {
            const speed = 1.1 + hash01(i * 4.7) * 0.9;
            const bx = ((hash01(i * 23.1) * 1400 + frame * speed) % 1440) - 80;
            const by =
              70 +
              hash01(i * 9.2) * 150 +
              Math.sin(frame * 0.06 + i * 2.1) * 12;
            const wing = Math.sin(frame * 0.38 + i * 1.9) * 5;
            const s = 0.75 + hash01(i * 3.1) * 0.55;
            return (
              <path
                key={`bird-${i}`}
                d={`M ${bx - 8 * s} ${by + wing} Q ${bx - 3 * s} ${by - 4 * s}, ${bx} ${by} Q ${bx + 3 * s} ${by - 4 * s}, ${bx + 8 * s} ${by + wing}`}
              />
            );
          })}
        </g>
      )}

      {/* 4. Medieval Overgrowth & Vines Silhouette (Act 6: Campo Vaccino) */}
      {era.id === "buried_medieval" && (
        <g opacity={0.55}>
          {/* Creeping moss/grass along bottom stone edges */}
          <path
            d="M 0 720 L 0 650 Q 90 635 170 675 Q 260 650 350 695 L 430 720 Z"
            fill="#373223"
          />
          <path
            d="M 1280 720 L 1280 640 Q 1160 620 1070 670 Q 970 655 890 698 L 810 720 Z"
            fill="#373223"
          />
          <path
            d="M 0 720 L 0 680 Q 110 660 220 705 L 280 720 Z"
            fill="#5B533E"
          />
          <path
            d="M 1280 720 L 1280 675 Q 1140 655 1030 702 L 960 720 Z"
            fill="#5B533E"
          />
        </g>
      )}

      {/* 5. Flickering Horizon & Rooftop Fires (Acts 3 & 5) */}
      {embers > 0.35 && (
        <g opacity={embers * 0.85}>
          {[
            { cx: 180, cy: 310, r: 150 },
            { cx: 460, cy: 360, r: 130 },
            { cx: 640, cy: 340, r: 170 },
            { cx: 880, cy: 350, r: 140 },
            { cx: 1120, cy: 300, r: 160 },
          ].map((f, idx) => {
            const flicker = 0.78 + 0.22 * Math.sin(frame * 0.45 + idx * 1.7);
            return (
              <ellipse
                key={`fire-${idx}`}
                cx={f.cx + Math.sin(frame * 0.3 + idx) * 8}
                cy={f.cy - Math.abs(Math.cos(frame * 0.35 + idx)) * 14}
                rx={f.r * flicker}
                ry={f.r * 0.65 * flicker}
                fill="url(#fireGlow)"
              />
            );
          })}
        </g>
      )}

      {/* 6. Volumetric Rising Smoke Plumes & Ash Clouds */}
      {smoke > 0.05 && (
        <g opacity={smoke * 0.85}>
          {Array.from({ length: 14 }).map((_, i) => {
            const life = ((frame * (0.008 + hash01(i * 3.3) * 0.006) + hash01(i * 8.1)) % 1);
            const sx =
              hash01(i * 5.7) * 1280 +
              Math.sin(life * 5 + i) * 70 +
              life * 90;
            const sy = 620 - life * 720;
            const sr = 90 + life * 190;
            const op = Math.sin(life * Math.PI) * 0.65;
            return (
              <circle
                key={`smoke-${i}`}
                cx={sx}
                cy={sy}
                r={sr}
                fill="url(#smokePuff)"
                opacity={op}
              />
            );
          })}
        </g>
      )}

      {/* 7. Falling Ash / Volcanic Tephra & Dust */}
      {ash > 0.05 && (
        <g opacity={ash * 0.9}>
          {Array.from({ length: 65 }).map((_, i) => {
            const speedY = 2.4 + hash01(i * 2.9) * 3.8;
            const speedX = 0.8 + hash01(i * 6.1) * 1.4;
            const px = (hash01(i * 13.7) * 1360 + frame * speedX) % 1320 - 20;
            const py = (hash01(i * 17.3) * 760 + frame * speedY) % 740 - 10;
            const r = 1.2 + hash01(i * 4.3) * 2.4;
            return (
              <circle
                key={`ash-${i}`}
                cx={px}
                cy={py}
                r={r}
                fill={i % 3 === 0 ? "#E8DDC9" : "#C3B69F"}
                opacity={0.45 + hash01(i * 9.1) * 0.45}
              />
            );
          })}
        </g>
      )}

      {/* 8. Glowing Rising Embers (#FF4500 / #FFA834) */}
      {embers > 0.05 && (
        <g opacity={embers}>
          {Array.from({ length: 55 }).map((_, i) => {
            const speedY = 2.2 + hash01(i * 3.7) * 4.2;
            const driftX = Math.sin(frame * 0.08 + i * 2.3) * 35;
            const ex = (hash01(i * 19.1) * 1280 + frame * 0.7 + driftX + 1280) % 1280;
            const ey = 740 - ((hash01(i * 29.3) * 740 + frame * speedY) % 760);
            const r = 1.2 + hash01(i * 7.9) * 2.5;
            return (
              <circle
                key={`ember-${i}`}
                cx={ex}
                cy={ey}
                r={r}
                fill={i % 2 === 0 ? "#FF4500" : "#FFB347"}
                opacity={0.65 + 0.35 * Math.sin(frame * 0.5 + i)}
              />
            );
          })}
        </g>
      )}

      {/* 9. Storm Rain Streaks (Acts 4 & 5) */}
      {rain > 0.05 && (
        <g stroke="#B8C4D0" strokeWidth="1.2" opacity={rain * 0.42}>
          {Array.from({ length: 70 }).map((_, i) => {
            const rx = (hash01(i * 15.3) * 1400 - frame * 6 + 14000) % 1360;
            const ry = (hash01(i * 21.7) * 760 + frame * 26) % 760 - 20;
            return (
              <line
                key={`rain-${i}`}
                x1={rx}
                y1={ry}
                x2={rx - 7}
                y2={ry + 24}
              />
            );
          })}
        </g>
      )}

      {/* 10. Dirty Lightning Bolt (Acts 4 & 5) */}
      {showBolt && (
        <g>
          <polyline
            points={`${boltX},0 ${boltX - 24},75 ${boltX + 18},140 ${boltX - 32},230 ${boltX + 12},310`}
            fill="none"
            stroke="#E8F1FA"
            strokeWidth="3.5"
            opacity="0.92"
          />
          <polyline
            points={`${boltX - 24},75 ${boltX - 65},135 ${boltX - 50},185`}
            fill="none"
            stroke="#B8C8D8"
            strokeWidth="1.8"
            opacity="0.7"
          />
        </g>
      )}
    </svg>
  );
};
