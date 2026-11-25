import React from "react";
import {
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

export const ParisDiorama: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();

  // Subtle continuous push-in camera zoom (1.000 to 1.038)
  const cameraZoom = interpolate(frame, [0, 300], [1.0, 1.038], {
    extrapolateRight: "clamp",
  });

  // --- 0-1s: Sun Assembly ---
  const sunSpring = spring({
    frame: frame - 8,
    fps,
    config: { damping: 14, mass: 0.8, stiffness: 80 },
  });
  const sunY = interpolate(sunSpring, [0, 1], [380, 240]);

  // --- 1-2s: Clouds & Montmartre ---
  const cloud1 = spring({ frame: frame - 30, fps, config: { damping: 16 } });
  const cloud2 = spring({ frame: frame - 38, fps, config: { damping: 16 } });
  const cloud3 = spring({ frame: frame - 45, fps, config: { damping: 16 } });
  const hillProgress = spring({ frame: frame - 40, fps, config: { damping: 15 } });
  const cloudDrift = frame > 240 ? (frame - 240) * 0.45 : 0;

  // --- 2-3s: Haussmannian Skyline Buildings ---
  const bldg1 = spring({ frame: frame - 60, fps, config: { damping: 12, mass: 0.7 } });
  const bldg2 = spring({ frame: frame - 64, fps, config: { damping: 12, mass: 0.7 } });
  const bldg3 = spring({ frame: frame - 68, fps, config: { damping: 12, mass: 0.7 } });
  const bldg4 = spring({ frame: frame - 72, fps, config: { damping: 12, mass: 0.7 } });
  const bldg5 = spring({ frame: frame - 76, fps, config: { damping: 12, mass: 0.7 } });
  const bldg6 = spring({ frame: frame - 80, fps, config: { damping: 12, mass: 0.7 } });

  // --- 3-4s: Eiffel Tower Layers ---
  const eiffelBase = spring({ frame: frame - 90, fps, config: { damping: 14, mass: 0.9 } });
  const eiffelPlat1 = spring({ frame: frame - 98, fps, config: { damping: 13, mass: 0.8 } });
  const eiffelMid = spring({ frame: frame - 106, fps, config: { damping: 13, mass: 0.8 } });
  const eiffelSpire = spring({ frame: frame - 114, fps, config: { damping: 14, mass: 0.8 } });

  // --- 4-5s: Arc de Triomphe & Notre-Dame ---
  const arcSpring = spring({ frame: frame - 120, fps, config: { damping: 13, mass: 0.9 } });
  const ndSpring = spring({ frame: frame - 132, fps, config: { damping: 13, mass: 0.9 } });

  // --- 5-6s: Seine River & Pont Alexandre III ---
  const riverProgress = interpolate(frame, [150, 172], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const bridgeSpring = spring({ frame: frame - 162, fps, config: { damping: 13, mass: 0.8 } });

  // --- 6-7s: Transportation ---
  const boatProgress = interpolate(frame, [180, 208], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const boatX = interpolate(boatProgress, [0, 1], [100, 480]) + (frame > 240 ? (frame - 240) * 0.35 : 0);

  const carSpring = spring({ frame: frame - 188, fps, config: { damping: 14, mass: 0.8 } });
  const carX = interpolate(carSpring, [0, 1], [1350, 1120]);

  const bikeSpring = spring({ frame: frame - 196, fps, config: { damping: 14 } });

  // --- 7-8s: Foreground Elements ---
  const colSpring = spring({ frame: frame - 210, fps, config: { damping: 13, mass: 0.8 } });
  const lamp1Spring = spring({ frame: frame - 216, fps, config: { damping: 13 } });
  const lamp2Spring = spring({ frame: frame - 222, fps, config: { damping: 13 } });
  const tree1Spring = spring({ frame: frame - 220, fps, config: { damping: 13, mass: 0.7 } });
  const tree2Spring = spring({ frame: frame - 226, fps, config: { damping: 13, mass: 0.7 } });
  const tree3Spring = spring({ frame: frame - 224, fps, config: { damping: 13, mass: 0.7 } });
  const tree4Spring = spring({ frame: frame - 230, fps, config: { damping: 13, mass: 0.7 } });

  // --- 8-10s: Living motion birds ---
  const birdT = frame >= 240 ? (frame - 240) / 60 : 0;

  return (
    <div
      style={{
        width,
        height,
        backgroundColor: "#FAF0E0",
        overflow: "hidden",
        position: "relative",
        transform: `scale(${cameraZoom})`,
        transformOrigin: "center center",
      }}
    >
      <svg
        width={width}
        height={height}
        viewBox="0 0 1920 1080"
        style={{ width: "100%", height: "100%", display: "block" }}
      >
        <defs>
          {/* Paper Drop Shadow Filter */}
          <filter id="paper-shadow" x="-20%" y="-20%" width="150%" height="150%">
            <feDropShadow dx="4" dy="6" stdDeviation="4" floodColor="#3B2E24" floodOpacity="0.22" />
          </filter>
          <filter id="soft-shadow" x="-20%" y="-20%" width="150%" height="150%">
            <feDropShadow dx="3" dy="5" stdDeviation="3" floodColor="#2F251D" floodOpacity="0.15" />
          </filter>
          <linearGradient id="skyGrad" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#FAF0E0" />
            <stop offset="65%" stopColor="#F5E3CC" />
            <stop offset="100%" stopColor="#EDD6BD" />
          </linearGradient>
          <linearGradient id="seineGrad" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#3D6170" />
            <stop offset="100%" stopColor="#5C8594" />
          </linearGradient>
        </defs>

        {/* 0-1s: Background Paper Canvas */}
        <rect width="1920" height="1080" fill="url(#skyGrad)" />
        <rect x="4" y="4" width="1912" height="1072" fill="none" stroke="#D9C3A8" strokeWidth="8" opacity="0.35" />

        {/* Golden Paper Sun */}
        {sunSpring > 0 && (
          <g filter="url(#paper-shadow)" opacity={sunSpring}>
            <circle cx="1420" cy={sunY} r="110" fill="#F7E0B8" />
            <circle cx="1420" cy={sunY} r="85" fill="#FAC67A" />
            <circle cx="1420" cy={sunY} r="60" fill="#FCAE47" />
          </g>
        )}

        {/* 1-2s: Distant Montmartre Hill */}
        {hillProgress > 0 && (
          <g
            filter="url(#soft-shadow)"
            transform={`translate(0, ${(1 - hillProgress) * 100})`}
          >
            <path
              d="M 0 650 Q 250 500, 450 470 T 680 650 L 680 680 L 0 680 Z"
              fill="#E0D1BD"
            />
            {/* Sacré-Cœur silhouette */}
            <path
              d="M 406 480 A 14 14 0 0 1 434 480 Z M 406 480 L 434 480 L 434 495 L 406 495 Z"
              fill="#EADCCB"
            />
            <path d="M 402 485 A 8 8 0 0 1 418 485 Z" fill="#EADCCB" />
            <path d="M 422 485 A 8 8 0 0 1 438 485 Z" fill="#EADCCB" />
          </g>
        )}

        {/* Paper Clouds */}
        {cloud1 > 0 && (
          <g
            filter="url(#soft-shadow)"
            transform={`translate(${280 + cloudDrift * 0.8}, ${160 + (1 - cloud1) * 40}) scale(${cloud1})`}
          >
            <circle cx="-50" cy="0" r="35" fill="#FFFDF8" />
            <circle cx="0" cy="-18" r="45" fill="#FFFDF8" />
            <circle cx="55" cy="0" r="38" fill="#FFFDF8" />
            <rect x="-50" y="0" width="105" height="30" fill="#FFFDF8" />
          </g>
        )}
        {cloud2 > 0 && (
          <g
            filter="url(#soft-shadow)"
            transform={`translate(${780 + cloudDrift}, ${110 + (1 - cloud2) * 40}) scale(${cloud2 * 0.9})`}
          >
            <circle cx="-45" cy="0" r="32" fill="#FFFDF8" />
            <circle cx="0" cy="-16" r="40" fill="#FFFDF8" />
            <circle cx="48" cy="0" r="34" fill="#FFFDF8" />
            <rect x="-45" y="0" width="93" height="26" fill="#FFFDF8" />
          </g>
        )}
        {cloud3 > 0 && (
          <g
            filter="url(#soft-shadow)"
            transform={`translate(${1620 + cloudDrift * 0.9}, ${190 + (1 - cloud3) * 40}) scale(${cloud3 * 1.2})`}
          >
            <circle cx="-50" cy="0" r="35" fill="#FFFDF8" />
            <circle cx="0" cy="-18" r="45" fill="#FFFDF8" />
            <circle cx="55" cy="0" r="38" fill="#FFFDF8" />
            <rect x="-50" y="0" width="105" height="30" fill="#FFFDF8" />
          </g>
        )}

        {/* 2-3s: Haussmannian Rooftops & Buildings */}
        {[
          { x: 80, w: 170, h: 150, p: bldg1 },
          { x: 260, w: 190, h: 175, p: bldg2 },
          { x: 460, w: 160, h: 140, p: bldg3 },
          { x: 1120, w: 180, h: 160, p: bldg4 },
          { x: 1310, w: 170, h: 145, p: bldg5 },
          { x: 1490, w: 190, h: 180, p: bldg6 },
        ].map((b, idx) =>
          b.p > 0 ? (
            <g
              key={idx}
              filter="url(#soft-shadow)"
              transform={`translate(0, ${(1 - b.p) * b.h})`}
            >
              {/* Limestone Facade */}
              <rect x={b.x} y={650 - b.h + 35} width={b.w} height={b.h - 35} fill="#E8DEC7" />
              {/* Zinc Mansard Roof */}
              <polygon
                points={`${b.x - 4},${650 - b.h + 35} ${b.x + 18},${650 - b.h} ${b.x + b.w - 18},${650 - b.h} ${b.x + b.w + 4},${650 - b.h + 35}`}
                fill="#758A99"
              />
              {/* Terracotta Chimneys */}
              {Array.from({ length: Math.floor(b.w / 28) }).map((_, ci) => (
                <rect
                  key={ci}
                  x={b.x + 20 + ci * 28}
                  y={650 - b.h - 12}
                  width="8"
                  height="14"
                  fill="#CF6E55"
                />
              ))}
            </g>
          ) : null
        )}

        {/* 3-4s: Tour Eiffel (Eiffel Tower) */}
        {eiffelBase > 0 && (
          <g filter="url(#paper-shadow)">
            {/* Base Arch Tier */}
            <g transform={`translate(0, ${(1 - eiffelBase) * 50})`}>
              <polygon points="765,650 800,650 850,530 825,530" fill="#4E3C32" />
              <polygon points="1075,650 1040,650 990,530 1015,530" fill="#655043" />
              <path
                d="M 800 650 Q 920 565 1040 650 L 1015 565 Q 920 545 825 565 Z"
                fill="#4E3C32"
              />
            </g>

            {/* Platform 1 */}
            {eiffelPlat1 > 0 && (
              <g transform={`translate(0, ${(1 - eiffelPlat1) * -35})`}>
                <rect x="815" y="512" width="210" height="18" fill="#655043" />
                <rect x="822" y="516" width="196" height="4" fill="#F5E0BF" />
              </g>
            )}

            {/* Mid Lattice & Platform 2 */}
            {eiffelMid > 0 && (
              <g transform={`translate(0, ${(1 - eiffelMid) * 45})`}>
                <polygon points="852,512 882,382 958,382 988,512" fill="#4E3C32" />
                <rect x="874" y="368" width="92" height="14" fill="#655043" />
              </g>
            )}

            {/* Upper Spire & Golden Lantern */}
            {eiffelSpire > 0 && (
              <g transform={`translate(0, ${(1 - eiffelSpire) * -70})`}>
                <polygon points="892,368 914,188 926,188 948,368" fill="#4E3C32" />
                <rect x="912" y="176" width="16" height="12" fill="#FAC67A" />
                <polygon points="917,176 920,145 923,176" fill="#FCE299" />
              </g>
            )}
          </g>
        )}

        {/* 4-5s: Arc de Triomphe & Notre-Dame */}
        {arcSpring > 0 && (
          <g
            filter="url(#paper-shadow)"
            transform={`translate(0, ${(1 - arcSpring) * 160})`}
          >
            <rect x="1380" y="490" width="170" height="160" fill="#E8DEC7" />
            <rect x="1374" y="490" width="182" height="32" fill="#DECDB4" />
            <rect x="1370" y="484" width="190" height="8" fill="#DECDB4" />
            <rect x="1433" y="555" width="64" height="95" fill="#C4B49C" />
            <path d="M 1433 555 A 32 32 0 0 1 1497 555 Z" fill="#C4B49C" />
          </g>
        )}

        {ndSpring > 0 && (
          <g
            filter="url(#paper-shadow)"
            transform={`translate(0, ${(1 - ndSpring) * 175})`}
          >
            <rect x="480" y="525" width="140" height="125" fill="#DED2BE" />
            <rect x="480" y="475" width="44" height="70" fill="#DED2BE" />
            <rect x="576" y="475" width="44" height="70" fill="#DED2BE" />
            <circle cx="550" cy="553" r="18" fill="#B8A790" />
            <circle cx="550" cy="553" r="12" fill="#F7DCAC" />
            <polygon points="545,525 550,440 555,525" fill="#72828C" />
          </g>
        )}

        {/* 5-6s: Seine River Ribbon */}
        {riverProgress > 0 && (
          <g>
            <rect x="0" y="650" width="1920" height="160" fill="#DACBB4" />
            <g clipPath="url(#riverClip)">
              <path
                d="M 0 670 Q 500 690, 1100 670 T 1920 705 L 1920 780 Q 1200 775, 600 795 T 0 775 Z"
                fill="url(#seineGrad)"
              />
            </g>
            <clipPath id="riverClip">
              <rect x="0" y="660" width={1920 * riverProgress} height="140" />
            </clipPath>
          </g>
        )}

        {/* Pont Alexandre III Bridge */}
        {bridgeSpring > 0 && (
          <g
            filter="url(#paper-shadow)"
            transform={`translate(0, ${(1 - bridgeSpring) * 40})`}
          >
            <rect x="620" y="684" width="380" height="18" fill="#E0D1BD" />
            <path
              d="M 620 702 Q 715 690, 810 690 Q 905 690, 1000 702 L 1000 720 Q 905 704, 810 704 Q 715 704, 620 720 Z"
              fill="#C9B8A2"
            />
            {/* Monumental Pylons */}
            <rect x="602" y="647" width="26" height="68" fill="#E8DEC7" />
            <rect x="992" y="647" width="26" height="68" fill="#E8DEC7" />
            <circle cx="615" cy="640" r="8" fill="#F7CA59" />
            <circle cx="1005" cy="640" r="8" fill="#F7CA59" />
          </g>
        )}

        {/* 6-7s: Transportation */}
        {/* Bateau-Mouche Boat */}
        {boatProgress > 0 && (
          <g filter="url(#soft-shadow)" transform={`translate(${boatX}, 735)`}>
            <polygon points="-45,0 35,0 50,-8 -40,-8" fill="#F5EFE6" />
            <rect x="32" y="-7" width="5" height="6" fill="#3B5998" />
            <rect x="42" y="-7" width="5" height="6" fill="#D9433B" />
            <rect x="-30" y="-16" width="60" height="8" fill="#DFD2BD" />
          </g>
        )}

        {/* Citroën 2CV */}
        {carSpring > 0 && (
          <g filter="url(#soft-shadow)" transform={`translate(${carX}, 818)`}>
            <rect x="-35" y="-8" width="70" height="16" rx="4" fill="#B8383D" />
            <path d="M -28 -8 A 22 22 0 0 1 16 -8 Z" fill="#B8383D" />
            <path d="M -26 -9 A 20 20 0 0 1 14 -9 Z" fill="#E8DEC7" />
            <rect x="-18" y="-20" width="12" height="10" fill="#BED3DC" />
            <rect x="-2" y="-20" width="12" height="10" fill="#BED3DC" />
            <circle cx="-36" cy="-3" r="4" fill="#FCE299" />
            <circle cx="-24" cy="9" r="7" fill="#333333" />
            <circle cx="22" cy="9" r="7" fill="#333333" />
          </g>
        )}

        {/* Bicycle */}
        {bikeSpring > 0 && (
          <g filter="url(#soft-shadow)" transform={`translate(740, ${836 + (1 - bikeSpring) * 30})`}>
            <circle cx="-16" cy="0" r="8" fill="none" stroke="#444" strokeWidth="2" />
            <circle cx="16" cy="0" r="8" fill="none" stroke="#444" strokeWidth="2" />
            <polyline points="-16,0 0,0 -6,-14 12,-14 16,0" fill="none" stroke="#2B593E" strokeWidth="2" />
            <rect x="10" y="-20" width="6" height="8" fill="#D49959" />
          </g>
        )}

        {/* 7-8s: Foreground Street Elements */}
        {/* Morris Column */}
        {colSpring > 0 && (
          <g filter="url(#paper-shadow)" transform={`translate(1460, ${980 - 140 * colSpring})`}>
            <rect x="-20" y="30" width="40" height="110" fill="#244431" />
            <rect x="-16" y="45" width="32" height="55" fill="#F5E0BF" />
            <rect x="-12" y="52" width="24" height="18" fill="#D95847" />
            <path d="M -26 30 A 26 26 0 0 1 26 30 Z" fill="#244431" />
            <circle cx="0" cy="2" r="6" fill="#244431" />
          </g>
        )}

        {/* Streetlamps */}
        {[
          { x: 460, s: lamp1Spring },
          { x: 1260, s: lamp2Spring },
        ].map((l, idx) =>
          l.s > 0 ? (
            <g
              key={idx}
              filter="url(#soft-shadow)"
              transform={`translate(${l.x}, ${960 - 130 * l.s})`}
            >
              <rect x="-3" y="0" width="6" height="130" fill="#223B2D" />
              <rect x="-10" y="115" width="20" height="15" fill="#223B2D" />
              <rect x="-14" y="-25" width="28" height="25" fill="#223B2D" />
              <rect x="-9" y="-20" width="18" height="18" fill="#FCE299" />
              <polygon points="-14,-25 0,-36 14,-25" fill="#223B2D" />
            </g>
          ) : null
        )}

        {/* Cut-Paper Linden & Plane Trees */}
        {[
          { x: 220, y: 1020, sc: 1.25, s: tree1Spring },
          { x: 340, y: 1040, sc: 1.05, s: tree2Spring },
          { x: 1640, y: 1030, sc: 1.20, s: tree3Spring },
          { x: 1780, y: 1050, sc: 1.10, s: tree4Spring },
        ].map((t, idx) =>
          t.s > 0 ? (
            <g
              key={idx}
              filter="url(#paper-shadow)"
              transform={`translate(${t.x}, ${t.y}) scale(${t.sc * t.s})`}
            >
              <rect x="-7" y="-110" width="14" height="110" fill="#543F33" />
              <circle cx="0" cy="-140" r="52" fill="#5C7043" />
              <circle cx="-12" cy="-150" r="44" fill="#758C4F" />
              <circle cx="14" cy="-165" r="36" fill="#BFA354" />
            </g>
          ) : null
        )}

        {/* 8-10s: Living Motion (Gliding Birds) */}
        {frame >= 240 && (
          <g stroke="#4A3D32" strokeWidth="2.5" fill="none" opacity="0.75">
            <path
              d={`M ${614 + birdT * 90} ${210 - birdT * 18} Q ${620 + birdT * 90} ${202 - birdT * 18} ${626 + birdT * 90} ${210 - birdT * 18} Q ${632 + birdT * 90} ${202 - birdT * 18} ${638 + birdT * 90} ${210 - birdT * 18}`}
            />
            <path
              d={`M ${655 + birdT * 80} ${235 - birdT * 15} Q ${660 + birdT * 80} ${229 - birdT * 15} ${665 + birdT * 80} ${235 - birdT * 15} Q ${670 + birdT * 80} ${229 - birdT * 15} ${675 + birdT * 80} ${235 - birdT * 15}`}
            />
          </g>
        )}
      </svg>
    </div>
  );
};
