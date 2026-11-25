import React from "react";
import { interpolate, useCurrentFrame, Easing } from "remotion";
import { ROME_TIMELINE, formatHistoricalYear } from "./types";

export const ChronometerHUD: React.FC = () => {
  const frame = useCurrentFrame();

  // Hide HUD during Studio Title Card (00:18 - 00:25 = frames 432..600) and Blackout (4680..4800)
  const titleCardFade =
    frame >= 420 && frame <= 612
      ? interpolate(frame, [420, 444, 588, 612], [1, 0, 0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        })
      : 1;

  const blackoutFade =
    frame >= 4668 && frame <= 4824
      ? interpolate(frame, [4668, 4680, 4800, 4824], [1, 0, 0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        })
      : 1;

  // Fade in at start and fade out at very end
  const edgeFade = interpolate(
    frame,
    [0, 36, 7140, 7200],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  const opacity = titleCardFade * blackoutFade * edgeFade;

  const activeEra =
    ROME_TIMELINE.find(
      (e) => frame >= e.startFrame && frame < e.endFrame
    ) || ROME_TIMELINE[ROME_TIMELINE.length - 1];

  // Speed ramping curve per desain1.md:
  // Medieval & Renaissance use exponential/accelerated ramp, Modern uses easeOutQuint
  let easingFn = (t: number) => t;
  if (activeEra.id === "fire_crisis") {
    easingFn = Easing.in(Easing.quad);
  } else if (activeEra.id === "dark_collapse") {
    easingFn = Easing.inOut(Easing.cubic);
  } else if (activeEra.id === "buried_medieval") {
    easingFn = Easing.inOut(Easing.exp);
  } else if (activeEra.id === "modern") {
    easingFn = Easing.out(Easing.cubic);
  }

  const rawProgress = Math.max(
    0,
    Math.min(
      1,
      (frame - activeEra.startFrame) /
        Math.max(1, activeEra.endFrame - activeEra.startFrame)
    )
  );
  const easedProgress = easingFn(rawProgress);

  const currentYear =
    activeEra.startYear +
    (activeEra.endYear - activeEra.startYear) * easedProgress;

  const yearDisplay = formatHistoricalYear(currentYear);

  // Subtle fade when era label changes
  const eraTransitionOpacity = interpolate(
    frame - activeEra.startFrame,
    [0, 18],
    [0.25, 1],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  return (
    <div
      style={{
        position: "absolute",
        right: 36,
        bottom: 28,
        textAlign: "right",
        color: "#FFFFFF",
        fontFamily: "'Inter', 'Montserrat', 'Roboto', 'Helvetica Neue', sans-serif",
        userSelect: "none",
        zIndex: 60,
        opacity,
        display: "flex",
        flexDirection: "column",
        alignItems: "flex-end",
        gap: 4,
      }}
    >
      {/* Main Year & Era Chronometer */}
      <div
        style={{
          fontWeight: 600,
          fontSize: 26,
          letterSpacing: "0.18em",
          textTransform: "uppercase",
          textShadow:
            "0 2px 6px rgba(0, 0, 0, 0.92), 0 0 14px rgba(0, 0, 0, 0.65)",
          fontVariantNumeric: "tabular-nums",
        }}
      >
        <span>{yearDisplay}</span>
        <span
          style={{
            marginLeft: 12,
            color: "#DCDCDC",
            fontWeight: 500,
            fontSize: 20,
            opacity: eraTransitionOpacity,
          }}
        >
          — {activeEra.eraLabel}
        </span>
      </div>

      {/* Minimalist Documentary Accent Bar */}
      <div
        style={{
          width: 180,
          height: 2,
          background:
            "linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(229,169,60,0.85) 100%)",
          opacity: 0.75,
        }}
      />
    </div>
  );
};
