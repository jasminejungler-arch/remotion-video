import React from "react";
import { interpolate, useCurrentFrame, Easing } from "remotion";

// Per desain1.md Section 3.3:
// Studio Title Card appears at 00:18 - 00:25 (frames 432 - 600 @ 24fps)
// Circular emblem icon + "TIMELAPSE STUDIO" with letter-spacing 0.28em
export const StudioTitleCard: React.FC = () => {
  const frame = useCurrentFrame();

  const start = 432; // 00:18
  const end = 600; // 00:25

  if (frame < start || frame > end) {
    return null;
  }

  const localFrame = frame - start;
  const total = end - start; // 168 frames (7s)

  const opacity = interpolate(
    localFrame,
    [0, 24, total - 24, total],
    [0, 1, 1, 0],
    {
      easing: Easing.inOut(Easing.quad),
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }
  );

  const bgOpacity = interpolate(
    localFrame,
    [0, 20, total - 20, total],
    [0, 0.88, 0.88, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  const scale = interpolate(localFrame, [0, total], [0.97, 1.02], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const hourglassRot = interpolate(localFrame, [0, total], [0, 18]);

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        zIndex: 70,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        backgroundColor: `rgba(18, 16, 15, ${bgOpacity})`,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          opacity,
          transform: `scale(${scale})`,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 18,
        }}
      >
        {/* Top Brand Row: Circular Emblem + TIMELAPSE STUDIO */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 20,
          }}
        >
          <svg
            width="54"
            height="54"
            viewBox="0 0 64 64"
            style={{ transform: `rotate(${hourglassRot}deg)` }}
          >
            <circle
              cx="32"
              cy="32"
              r="28"
              fill="none"
              stroke="#FFFFFF"
              strokeWidth="2.5"
              strokeDasharray="130 22"
            />
            <circle
              cx="32"
              cy="32"
              r="21"
              fill="none"
              stroke="#E5A93C"
              strokeWidth="1.5"
              opacity="0.85"
            />
            {/* Minimalist Hourglass / Time Aperture */}
            <path
              d="M 24 20 L 40 20 L 32 32 L 40 44 L 24 44 L 32 32 Z"
              fill="none"
              stroke="#FFFFFF"
              strokeWidth="2"
              strokeLinejoin="round"
            />
          </svg>

          <div
            style={{
              color: "#FFFFFF",
              fontFamily: "'Inter', 'Montserrat', 'Roboto', sans-serif",
              fontSize: 32,
              fontWeight: 500,
              letterSpacing: "0.28em",
              textTransform: "uppercase",
              textShadow: "0 2px 10px rgba(0,0,0,0.8)",
            }}
          >
            TIMELAPSE STUDIO
          </div>
        </div>

        {/* Divider */}
        <div
          style={{
            width: 220,
            height: 1,
            background:
              "linear-gradient(90deg, transparent, rgba(229,169,60,0.9), transparent)",
          }}
        />

        {/* Episode Title */}
        <div
          style={{
            color: "#E0DCD5",
            fontFamily: "'Inter', 'Montserrat', sans-serif",
            fontSize: 18,
            fontWeight: 400,
            letterSpacing: "0.34em",
            textTransform: "uppercase",
          }}
        >
          ROME: ETERNAL EVOLUTION &nbsp;|&nbsp; 753 BCE – 2024
        </div>
      </div>
    </div>
  );
};
