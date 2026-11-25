import React from "react";
import { interpolate, useCurrentFrame } from "remotion";
import { EraKeyframe } from "./types";

interface AtmosphericGradingProps {
  era: EraKeyframe;
  lightningIntensity: number;
}

export const AtmosphericGrading: React.FC<AtmosphericGradingProps> = ({
  era,
  lightningIntensity,
}) => {
  const frame = useCurrentFrame();

  // Deterministic dirty lightning strobe flash (1-2 frames) per desain1.md Section 5.1
  let flashOpacity = 0;
  if (lightningIntensity > 0) {
    const hash = Math.abs(Math.sin(frame * 12.9898 + 78.233) * 43758.5453) % 1;
    const threshold = 1 - 0.045 * lightningIntensity;
    if (hash > threshold) {
      flashOpacity = (0.35 + (hash - threshold) * 12) * lightningIntensity;
    }
  }

  // Hard blackout during Act 5 -> Act 6 transition (03:15 - 03:20 = frames 4680..4800)
  const blackoutOpacity =
    frame >= 4668 && frame <= 4824
      ? interpolate(frame, [4668, 4680, 4800, 4824], [0, 1, 1, 0], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        })
      : 0;

  // Opening & Closing Cinema Fade
  const bookendBlack =
    frame < 30
      ? interpolate(frame, [0, 30], [1, 0], { extrapolateRight: "clamp" })
      : frame > 7140
        ? interpolate(frame, [7140, 7200], [0, 1], { extrapolateLeft: "clamp" })
        : 0;

  return (
    <>
      {/* Color Vignette & Mood Tint (desain1.md Section 8.3) */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          pointerEvents: "none",
          zIndex: 40,
          background: `radial-gradient(circle at 50% 48%, ${era.gradingColors.tint} 0%, ${era.gradingColors.vignette} 100%)`,
          mixBlendMode: "multiply",
        }}
      />

      {/* Subtle Warm/Ember Screen Glow during Fire & Surge */}
      {(era.id === "fire_crisis" || era.id === "climax_surge") && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            pointerEvents: "none",
            zIndex: 41,
            background:
              "radial-gradient(ellipse at 50% 75%, rgba(255,69,0,0.22) 0%, rgba(255,69,0,0) 70%)",
            mixBlendMode: "screen",
            opacity: 0.75 + 0.25 * Math.sin(frame * 0.25),
          }}
        />
      )}

      {/* Dirty Volcanic/Storm Lightning Flash */}
      {flashOpacity > 0 && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            pointerEvents: "none",
            zIndex: 45,
            backgroundColor: "#DCE4EC",
            opacity: Math.min(0.65, flashOpacity),
            mixBlendMode: "screen",
          }}
        />
      )}

      {/* Instant Blackout Cut (03:15 - 03:20) & Opening/Closing Fade */}
      {(blackoutOpacity > 0 || bookendBlack > 0) && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            pointerEvents: "none",
            zIndex: 55,
            backgroundColor: "#010101",
            opacity: Math.max(blackoutOpacity, bookendBlack),
          }}
        />
      )}
    </>
  );
};
