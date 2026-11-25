import React from "react";
import {
  Audio,
  Img,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { ROME_TIMELINE } from "./types";
import { CameraShake } from "./CameraShake";
import { ParticleVFX } from "./ParticleVFX";
import { AtmosphericGrading } from "./AtmosphericGrading";
import { StudioTitleCard } from "./StudioTitleCard";
import { ChronometerHUD } from "./ChronometerHUD";

const CROSSFADE_FRAMES = 48; // 2-second smooth latent-style optical cross-dissolve

export const RomeTimelapse: React.FC = () => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();

  const activeIndex = ROME_TIMELINE.findIndex(
    (e) => frame >= e.startFrame && frame < e.endFrame
  );
  const currentIdx = activeIndex === -1 ? ROME_TIMELINE.length - 1 : activeIndex;
  const activeEra = ROME_TIMELINE[currentIdx];
  const prevEra = currentIdx > 0 ? ROME_TIMELINE[currentIdx - 1] : null;

  // Compute smooth cross-dissolve weight from previous era into active era
  // Except right after blackout (hard/clean emergence per desain1.md)
  const framesIntoEra = frame - activeEra.startFrame;
  const isHardBoundary =
    activeEra.id === "blackout" || activeEra.id === "buried_medieval";
  const fadeDuration = isHardBoundary ? 12 : CROSSFADE_FRAMES;

  const currentOpacity =
    prevEra && framesIntoEra < fadeDuration
      ? interpolate(framesIntoEra, [0, fadeDuration], [0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        })
      : 1;

  // Smoothly interpolate shake intensity near transitions
  const shakeIntensity =
    prevEra && framesIntoEra < fadeDuration
      ? interpolate(
          framesIntoEra,
          [0, fadeDuration],
          [prevEra.shakeIntensity, activeEra.shakeIntensity],
          { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
        )
      : activeEra.shakeIntensity;

  // Ultra-subtle locked-camera breathing (max 0.8% scale drift over 5 mins to keep lens feeling alive yet locked)
  const microBreath = 1 + Math.sin(frame * 0.004) * 0.004;

  return (
    <div
      style={{
        width,
        height,
        backgroundColor: "#010101",
        position: "relative",
        overflow: "hidden",
      }}
    >
      {/* 4-Layer Procedural Soundtrack & SFX */}
      <Audio src={staticFile("rome/rome_soundtrack.mp3")} volume={0.92} />

      {/* Locked-Camera Scene Container with Procedural Seismic Shake */}
      <CameraShake intensity={shakeIntensity}>
        <div
          style={{
            position: "absolute",
            inset: 0,
            transform: `scale(${microBreath.toFixed(5)})`,
            transformOrigin: "50% 48%",
          }}
        >
          {/* Previous Era Plate (during cross-dissolve) */}
          {prevEra && framesIntoEra < fadeDuration && (
            <Img
              src={staticFile(prevEra.imageFile)}
              style={{
                position: "absolute",
                inset: 0,
                width: "100%",
                height: "100%",
                objectFit: "cover",
              }}
            />
          )}

          {/* Active Era Plate */}
          <Img
            src={staticFile(activeEra.imageFile)}
            style={{
              position: "absolute",
              inset: 0,
              width: "100%",
              height: "100%",
              objectFit: "cover",
              opacity: currentOpacity,
            }}
          />

          {/* Procedural Particle & Atmospheric VFX (Embers, Smoke, Ash, Rain, Lightning, Birds, Sunbeams) */}
          <ParticleVFX era={activeEra} />
        </div>
      </CameraShake>

      {/* Atmospheric Color Grading, Vignette, Lightning Flash & Blackout Cut */}
      <AtmosphericGrading
        era={activeEra}
        lightningIntensity={activeEra.vfx.lightning}
      />

      {/* Studio Title Card (00:18 - 00:25) */}
      <StudioTitleCard />

      {/* Documentary Chronometer HUD (Bottom-Right) */}
      <ChronometerHUD />
    </div>
  );
};
