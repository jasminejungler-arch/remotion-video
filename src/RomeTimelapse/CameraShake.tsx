import React from "react";
import { useCurrentFrame } from "remotion";

interface CameraShakeProps {
  children: React.ReactNode;
  intensity: number; // 0: locked static, 1.2: seismic tremor, 4.5: violent collapse surge
}

export const CameraShake: React.FC<CameraShakeProps> = ({
  children,
  intensity,
}) => {
  const frame = useCurrentFrame();

  if (intensity <= 0.01) {
    return (
      <div style={{ width: "100%", height: "100%", position: "relative" }}>
        {children}
      </div>
    );
  }

  // Deterministic multi-harmonic seismic & shockwave shake (per desain1.md Section 4.3 & 8.2)
  const pulse = 0.65 + 0.35 * Math.sin(frame * 0.13);
  const offsetX =
    (Math.sin(frame * 1.1) * Math.cos(frame * 2.3) +
      0.4 * Math.sin(frame * 3.7)) *
    intensity *
    2.2 *
    pulse;
  const offsetY =
    (Math.cos(frame * 1.5) * Math.sin(frame * 0.9) +
      0.5 * Math.cos(frame * 4.1)) *
    intensity *
    2.6 *
    pulse;
  const rot = Math.sin(frame * 0.7) * intensity * 0.14 * pulse;

  // Slightly overscan so edges never reveal black borders during shake
  const overscan = 1 + Math.min(0.06, intensity * 0.012);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        position: "relative",
        transform: `scale(${overscan}) translate3d(${offsetX.toFixed(2)}px, ${offsetY.toFixed(2)}px, 0px) rotate(${rot.toFixed(3)}deg)`,
        transformOrigin: "center center",
      }}
    >
      {children}
    </div>
  );
};
