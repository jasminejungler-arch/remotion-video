import React from "react";
import {
  AbsoluteFill,
  Audio,
  Easing,
  Img,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {
  MAJAPAHIT_FPS,
  MAJAPAHIT_LEAD_SEC,
  MAJAPAHIT_SCENES,
  MAJAPAHIT_TOTAL_FRAMES,
  VoxSceneTiming,
} from "./timelineData";

function splitIntoCaptionChunks(sentence: string): string[] {
  const words = sentence.split(/\s+/);
  if (words.length <= 7) return [sentence];
  const mid = Math.ceil(words.length / 2);
  return [words.slice(0, mid).join(" "), words.slice(mid).join(" ")];
}

const PaperGrainOverlay: React.FC = () => {
  const frame = useCurrentFrame();
  // Subtle film/paper grain shift every 3 frames (10fps tactile editorial feel)
  const step = Math.floor(frame / 3);
  const shiftX = ((step * 37) % 19) - 9;
  const shiftY = ((step * 53) % 19) - 9;

  return (
    <AbsoluteFill
      style={{
        pointerEvents: "none",
        opacity: 0.045,
        backgroundImage:
          "radial-gradient(#2a241d 0.7px, transparent 0.7px), radial-gradient(#5a4b38 0.5px, transparent 0.5px)",
        backgroundSize: "18px 18px, 29px 29px",
        backgroundPosition: `${shiftX}px ${shiftY}px, ${-shiftY}px ${shiftX}px`,
        mixBlendMode: "multiply",
      }}
    />
  );
};

interface SceneLayerProps {
  scene: VoxSceneTiming;
  durationInFrames: number;
  voOffsetFrames: number;
  voDurationFrames: number;
}

const VoxSceneLayer: React.FC<SceneLayerProps> = ({
  scene,
  durationInFrames,
  voOffsetFrames,
  voDurationFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Tactile paper-collage entry animation (~0.45s = 14 frames), then firmly LOCKED in place
  const enterProgress = spring({
    frame,
    fps,
    config: {
      damping: 22,
      stiffness: 185,
      mass: 0.85,
    },
    durationInFrames: 16,
  });

  // Handcrafted mask/paper reveal matching Prompt 3 & Prompt 4 rules
  let translateX = 0;
  let translateY = 0;
  let scale = 1;
  let rotateDeg = 0;
  let clipPath = "inset(0% 0% 0% 0%)";
  let opacity = 1;

  if (scene.transition === "paper-drop") {
    scale = interpolate(enterProgress, [0, 1], [0.965, 1.0]);
    translateY = interpolate(enterProgress, [0, 1], [22, 0]);
    rotateDeg = interpolate(enterProgress, [0, 1], [scene.n % 2 === 0 ? -1.1 : 1.1, 0]);
    opacity = interpolate(frame, [0, 6], [0.25, 1], { extrapolateRight: "clamp" });
  } else if (scene.transition === "paper-wipe-left") {
    const wipe = interpolate(frame, [0, 13], [100, 0], {
      extrapolateRight: "clamp",
      easing: Easing.out(Easing.cubic),
    });
    clipPath = `inset(0% 0% 0% ${wipe}%)`;
    translateX = interpolate(enterProgress, [0, 1], [34, 0]);
  } else if (scene.transition === "paper-wipe-right") {
    const wipe = interpolate(frame, [0, 13], [100, 0], {
      extrapolateRight: "clamp",
      easing: Easing.out(Easing.cubic),
    });
    clipPath = `inset(0% ${wipe}% 0% 0%)`;
    translateX = interpolate(enterProgress, [0, 1], [-34, 0]);
  } else if (scene.transition === "paper-slide-up") {
    const wipe = interpolate(frame, [0, 13], [100, 0], {
      extrapolateRight: "clamp",
      easing: Easing.out(Easing.cubic),
    });
    clipPath = `inset(${wipe}% 0% 0% 0%)`;
    translateY = interpolate(enterProgress, [0, 1], [48, 0]);
  } else if (scene.transition === "paper-unfold") {
    const wipe = interpolate(frame, [0, 14], [48, 0], {
      extrapolateRight: "clamp",
      easing: Easing.out(Easing.cubic),
    });
    clipPath = `inset(${wipe}% 0% ${wipe}% 0%)`;
    scale = interpolate(enterProgress, [0, 1], [0.975, 1.0]);
  }

  // Once locked (after frame 16), ONLY micro-animation <= 2.5px & <= 0.8% scale breathing
  const holdFrame = Math.max(0, frame - 16);
  const microScale = 1 + Math.sin(holdFrame * 0.045) * 0.0045 + Math.min(holdFrame / durationInFrames, 1) * 0.008;
  const microY = Math.sin(holdFrame * 0.038 + scene.n) * 2.0;

  // Editorial bottom caption synced to this scene's VO window
  const chunks = splitIntoCaptionChunks(scene.sentence);
  const voElapsed = frame - voOffsetFrames;
  const chunkIndex =
    chunks.length === 1
      ? 0
      : voElapsed < voDurationFrames * 0.5
        ? 0
        : 1;
  const captionOpacity = interpolate(
    frame,
    [
      Math.max(0, voOffsetFrames - 2),
      voOffsetFrames + 4,
      Math.max(voOffsetFrames + 6, durationInFrames - 5),
      durationInFrames,
    ],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );

  // Paper shadow depth during entry wipe/slide, settling smoothly once placed
  const shadowAlpha = interpolate(enterProgress, [0, 1], [0.24, 0.0], {
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill
      style={{
        clipPath,
        opacity,
        boxShadow:
          shadowAlpha > 0.01
            ? `0 20px 55px rgba(24, 18, 12, ${shadowAlpha.toFixed(3)})`
            : undefined,
      }}
    >
      <AbsoluteFill
        style={{
          transform: `translate3d(${translateX}px, ${translateY + microY}px, 0) scale(${(scale * microScale).toFixed(4)}) rotate(${rotateDeg.toFixed(3)}deg)`,
          transformOrigin: "center center",
        }}
      >
        <Img
          src={staticFile(scene.image)}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
          }}
        />
      </AbsoluteFill>

      {/* Clean VOX editorial subtitle placed in lower paper negative space */}
      <div
        style={{
          position: "absolute",
          left: 72,
          right: 72,
          bottom: 138,
          display: "flex",
          justifyContent: "center",
          opacity: captionOpacity,
          pointerEvents: "none",
        }}
      >
        <div
          style={{
            backgroundColor: "rgba(24, 21, 18, 0.88)",
            color: "#F8F4EA",
            padding: "16px 26px",
            borderRadius: 6,
            borderLeft: "6px solid #D4A942",
            boxShadow: "0 8px 24px rgba(0, 0, 0, 0.16)",
            fontFamily:
              "'Inter', 'Helvetica Neue', 'Arial', system-ui, sans-serif",
            fontSize: 33,
            fontWeight: 700,
            lineHeight: 1.32,
            textAlign: "center",
            letterSpacing: "0.01em",
            maxWidth: 920,
          }}
        >
          {chunks[chunkIndex]}
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const MajapahitVoxShort: React.FC = () => {
  const frame = useCurrentFrame();
  const progressPct = Math.min(
    100,
    Math.max(0, (frame / MAJAPAHIT_TOTAL_FRAMES) * 100),
  );

  // Precompute frame slots: visual starts 0.10s before VO (except Scene 1 at frame 0)
  const slots = MAJAPAHIT_SCENES.map((scene, idx) => {
    const startFrame =
      idx === 0
        ? 0
        : Math.max(0, Math.round((scene.start - MAJAPAHIT_LEAD_SEC) * MAJAPAHIT_FPS));
    const nextScene = MAJAPAHIT_SCENES[idx + 1];
    const endFrame = nextScene
      ? Math.round((nextScene.start - MAJAPAHIT_LEAD_SEC) * MAJAPAHIT_FPS)
      : MAJAPAHIT_TOTAL_FRAMES;
    const durationInFrames = Math.max(1, endFrame - startFrame);
    const voStartFrame = Math.round(scene.start * MAJAPAHIT_FPS);
    const voDurationFrames = Math.max(1, Math.round(scene.duration * MAJAPAHIT_FPS));

    return {
      scene,
      startFrame,
      durationInFrames,
      voOffsetFrames: Math.max(0, voStartFrame - startFrame),
      voDurationFrames,
    };
  });

  // Slight overlap (+14 frames) underneath incoming paper wipe/slide so prior sheet stays visible beneath
  return (
    <AbsoluteFill style={{ backgroundColor: "#F6F1E5" }}>
      <Audio src={staticFile("majapahit/audio/mix.wav")} />

      {slots.map((slot, idx) => {
        const isLast = idx === slots.length - 1;
        const holdUnderlayFrames = isLast ? 0 : 15;
        return (
          <Sequence
            key={slot.scene.n}
            from={slot.startFrame}
            durationInFrames={slot.durationInFrames + holdUnderlayFrames}
          >
            <VoxSceneLayer
              scene={slot.scene}
              durationInFrames={slot.durationInFrames}
              voOffsetFrames={slot.voOffsetFrames}
              voDurationFrames={slot.voDurationFrames}
            />
          </Sequence>
        );
      })}

      <PaperGrainOverlay />

      {/* Minimal VOX editorial top timeline progress hairline */}
      <div
        style={{
          position: "absolute",
          top: 52,
          left: 56,
          right: 56,
          height: 5,
          backgroundColor: "rgba(35, 30, 24, 0.12)",
          borderRadius: 3,
          overflow: "hidden",
          pointerEvents: "none",
        }}
      >
        <div
          style={{
            width: `${progressPct.toFixed(2)}%`,
            height: "100%",
            backgroundColor: "#C89B3C",
          }}
        />
      </div>
    </AbsoluteFill>
  );
};
