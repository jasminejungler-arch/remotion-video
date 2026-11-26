import React, { useEffect, useMemo, useRef } from "react";
import {
  AbsoluteFill,
  Audio,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import * as THREE from "three";
import {
  buildV12Scene,
  CYLINDER_SPECS,
  CylinderTelemetry,
  getCylinderCycleState,
  StrokePhase,
  V12SceneHandle,
} from "./buildV12Scene";
import {
  getV12FrameState,
  ShowcasePhaseId,
  V12_TOTAL_FRAMES,
} from "./choreography";

const STROKE_COLORS: Record<StrokePhase, { fill: string; glow: string; label: string }> = {
  INTAKE: { fill: "#2ec7ff", glow: "rgba(46, 199, 255, 0.55)", label: "INT" },
  COMPRESSION: { fill: "#629dff", glow: "rgba(98, 157, 255, 0.45)", label: "CMP" },
  POWER: { fill: "#ff7b1c", glow: "rgba(255, 123, 28, 0.85)", label: "PWR" },
  EXHAUST: { fill: "#d93226", glow: "rgba(217, 50, 38, 0.55)", label: "EXH" },
};

const PHASE_STEPS: Array<{ id: ShowcasePhaseId; num: string; name: string }> = [
  { id: "SHOWROOM", num: "01", name: "SHOWROOM" },
  { id: "CUTAWAY", num: "02", name: "CUTAWAY" },
  { id: "REDLINE", num: "03", name: "REDLINE" },
  { id: "EXPLODED", num: "04", name: "EXPLODED" },
  { id: "REASSEMBLY", num: "05", name: "ASSEMBLY" },
];

export const V12EngineShowcase: React.FC = () => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const sceneHandleRef = useRef<V12SceneHandle | null>(null);

  const state = useMemo(() => getV12FrameState(frame), [frame]);

  // Precompute deterministic cylinder telemetry for the React Engineering HUD
  const hudCylinders: CylinderTelemetry[] = useMemo(() => {
    return CYLINDER_SPECS.map((spec) =>
      getCylinderCycleState(spec, state.crankAngleRad),
    ).sort((a, b) => a.id - b.id);
  }, [state.crankAngleRad]);

  // Internal 3D WebGL buffer sized for fast, crisp software-WebGL cloud rendering (upscaled cleanly to 1920x1080 while HUD stays native 1080p)
  const webglWidth = 1280;
  const webglHeight = 720;

  // Initialize Three.js WebGLRenderer + full procedural 60° V12 scene once
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: false,
      alpha: false,
      powerPreference: "high-performance",
      preserveDrawingBuffer: true,
    });
    renderer.setPixelRatio(1);
    renderer.setSize(webglWidth, webglHeight, false);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.22;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.shadowMap.enabled = false;

    const handle = buildV12Scene(renderer, width / height);
    rendererRef.current = renderer;
    sceneHandleRef.current = handle;

    return () => {
      handle.dispose();
      renderer.dispose();
      sceneHandleRef.current = null;
      rendererRef.current = null;
    };
  }, [width, height]);

  // Synchronously update V12 kinematics, cutaway, explode & camera and render exact frame
  useEffect(() => {
    const renderer = rendererRef.current;
    const handle = sceneHandleRef.current;
    if (!renderer || !handle) return;

    handle.update({
      crankAngleRad: state.crankAngleRad,
      cutaway: state.cutaway,
      explode: state.explode,
      exhaustGlow: state.exhaustGlow,
      combustionIntensity: state.combustionIntensity,
    });

    handle.camera.position.set(
      state.cameraPos[0],
      state.cameraPos[1],
      state.cameraPos[2],
    );
    handle.camera.lookAt(
      state.cameraTarget[0],
      state.cameraTarget[1],
      state.cameraTarget[2],
    );
    handle.camera.updateMatrixWorld();

    renderer.render(handle.scene, handle.camera);
  }, [state]);

  const crankDeg = Math.round(
    (((state.crankAngleRad * 180) / Math.PI) % 720 + 720) % 720,
  );
  const rpmSegments = 36;
  const activeRpmSegments = Math.round((state.rpm / 9500) * rpmSegments);
  const bankLeft = hudCylinders.filter((c) => c.bank === "L");
  const bankRight = hudCylinders.filter((c) => c.bank === "R");
  const overallProgress = (frame / V12_TOTAL_FRAMES) * 100;

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#07090d",
        fontFamily:
          "'Inter', 'SF Pro Display', 'Segoe UI', 'Helvetica Neue', Arial, sans-serif",
        color: "#eef2f7",
        overflow: "hidden",
      }}
    >
      <Audio src={staticFile("v12/v12_engine_audio.wav")} />

      {/* Three.js Real-Time 3D WebGL Viewport */}
      <canvas
        ref={canvasRef}
        width={webglWidth}
        height={webglHeight}
        style={{
          width: "100%",
          height: "100%",
          display: "block",
        }}
      />

      {/* Subtle studio vignette framing the HUD without muddying the 3D metal highlights */}
      <AbsoluteFill
        style={{
          pointerEvents: "none",
          background:
            "radial-gradient(ellipse at center, rgba(7,9,13,0) 56%, rgba(4,6,10,0.62) 100%)",
        }}
      />

      {/* ================================================================= */}
      {/* TOP-LEFT: PREMIUM AUTOMOTIVE CONFIGURATOR HEADER & MODE INDICATOR */}
      {/* ================================================================= */}
      <div
        style={{
          position: "absolute",
          top: 42,
          left: 52,
          display: "flex",
          flexDirection: "column",
          gap: 10,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
          <div
            style={{
              width: 4,
              height: 44,
              background: "linear-gradient(180deg, #e0b354, #c92228)",
              borderRadius: 2,
            }}
          />
          <div>
            <div
              style={{
                fontSize: 13,
                letterSpacing: "0.26em",
                color: "#d9b05a",
                fontWeight: 700,
              }}
            >
              ATELIER POWERTRAIN VISUALISER · THREE.JS 3D
            </div>
            <div
              style={{
                fontSize: 34,
                fontWeight: 800,
                letterSpacing: "0.04em",
                lineHeight: 1.08,
                color: "#f6f8fb",
              }}
            >
              V12-65R <span style={{ color: "#97a3b4", fontWeight: 400 }}>6.5L NA</span>
            </div>
          </div>
        </div>

        {/* Active Mode Configurator Pill */}
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 10,
            padding: "8px 16px",
            backgroundColor: "rgba(11, 15, 22, 0.88)",
            border: "1px solid rgba(217, 176, 90, 0.35)",
            borderRadius: 4,
            width: "fit-content",
          }}
        >
          <span
            style={{
              width: 9,
              height: 9,
              borderRadius: "50%",
              backgroundColor:
                state.phase === "REDLINE" ? "#ff3b28" : "#e0b354",
              boxShadow:
                state.phase === "REDLINE"
                  ? "0 0 12px #ff3b28"
                  : "0 0 10px #e0b354",
            }}
          />
          <span
            style={{
              fontSize: 14,
              fontWeight: 700,
              letterSpacing: "0.16em",
              color: "#f4f6fa",
            }}
          >
            {state.phaseLabel}
          </span>
        </div>

        <div
          style={{
            fontSize: 12,
            letterSpacing: "0.14em",
            color: "#8e9bb0",
            fontWeight: 500,
          }}
        >
          {state.phaseSubtitle}
        </div>
      </div>

      {/* ================================================================= */}
      {/* TOP-RIGHT: LIVE 12-CYLINDER FIRING ORDER ENGINEERING VISUALISER   */}
      {/* ================================================================= */}
      <div
        style={{
          position: "absolute",
          top: 42,
          right: 52,
          width: 356,
          padding: "16px 20px",
          backgroundColor: "rgba(10, 14, 21, 0.88)",
          border: "1px solid rgba(135, 165, 210, 0.22)",
          borderRadius: 6,
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "baseline",
            marginBottom: 10,
          }}
        >
          <span
            style={{
              fontSize: 11,
              fontWeight: 700,
              letterSpacing: "0.2em",
              color: "#9db0c9",
            }}
          >
            FIRING ORDER MONITOR
          </span>
          <span
            style={{
              fontSize: 13,
              fontWeight: 700,
              fontVariantNumeric: "tabular-nums",
              color: "#e0b354",
            }}
          >
            {("000" + crankDeg).slice(-3)}° / 720°
          </span>
        </div>

        {/* Left Bank (1-6) & Right Bank (7-12) Cylinder Status Grid */}
        {[
          { label: "BANK L", list: bankLeft },
          { label: "BANK R", list: bankRight },
        ].map((row) => (
          <div
            key={row.label}
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              marginBottom: 8,
            }}
          >
            <span
              style={{
                fontSize: 11,
                fontWeight: 700,
                letterSpacing: "0.12em",
                color: "#77879e",
                width: 56,
              }}
            >
              {row.label}
            </span>
            <div style={{ display: "flex", gap: 8 }}>
              {row.list.map((cyl) => {
                const sc = STROKE_COLORS[cyl.stroke];
                const isFiring = cyl.stroke === "POWER" && cyl.firingIntensity > 0.35;
                return (
                  <div
                    key={cyl.id}
                    style={{
                      width: 36,
                      height: 36,
                      borderRadius: "50%",
                      border: `2px solid ${sc.fill}`,
                      backgroundColor: isFiring
                        ? sc.fill
                        : "rgba(18, 24, 34, 0.9)",
                      boxShadow: isFiring
                        ? `0 0 14px ${sc.glow}`
                        : `inset 0 0 8px ${sc.glow}`,
                      display: "flex",
                      flexDirection: "column",
                      alignItems: "center",
                      justifyContent: "center",
                      color: isFiring ? "#0b0d11" : "#eef2f7",
                    }}
                  >
                    <span style={{ fontSize: 12, fontWeight: 800, lineHeight: 1 }}>
                      {cyl.id}
                    </span>
                    <span
                      style={{
                        fontSize: 7,
                        fontWeight: 700,
                        letterSpacing: "0.05em",
                        opacity: 0.9,
                      }}
                    >
                      {sc.label}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        ))}

        {/* Stroke Color Legend + Sequence String */}
        <div
          style={{
            marginTop: 8,
            paddingTop: 8,
            borderTop: "1px solid rgba(140, 165, 200, 0.14)",
            display: "flex",
            justifyContent: "space-between",
            fontSize: 10,
            letterSpacing: "0.08em",
            color: "#899ab2",
          }}
        >
          <span>
            <strong style={{ color: "#2ec7ff" }}>●</strong> INT{" "}
            <strong style={{ color: "#629dff" }}>●</strong> CMP{" "}
            <strong style={{ color: "#ff7b1c" }}>●</strong> PWR{" "}
            <strong style={{ color: "#d93226" }}>●</strong> EXH
          </span>
          <span style={{ color: "#c2cfdf", fontWeight: 600 }}>
            1-7-5-11-3-9-6-12-2-8-4-10
          </span>
        </div>
      </div>

      {/* ================================================================= */}
      {/* BOTTOM-LEFT: DIGITAL TACHOMETER & LIVE DYNO TELEMETRY             */}
      {/* ================================================================= */}
      <div
        style={{
          position: "absolute",
          bottom: 44,
          left: 52,
          width: 560,
          padding: "18px 22px",
          backgroundColor: "rgba(10, 14, 21, 0.88)",
          border: "1px solid rgba(135, 165, 210, 0.22)",
          borderRadius: 6,
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "baseline",
            justifyContent: "space-between",
            marginBottom: 10,
          }}
        >
          <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
            <span
              style={{
                fontSize: 48,
                fontWeight: 800,
                fontVariantNumeric: "tabular-nums",
                lineHeight: 0.95,
                color: state.rpm > 7800 ? "#ff5a36" : "#f7f9fc",
              }}
            >
              {state.rpm.toLocaleString("en-US")}
            </span>
            <span
              style={{
                fontSize: 14,
                fontWeight: 700,
                letterSpacing: "0.18em",
                color: "#8b9cb5",
              }}
            >
              RPM
            </span>
          </div>

          <div style={{ display: "flex", gap: 22 }}>
            {[
              { label: "OUTPUT", val: `${state.powerPs} PS`, accent: "#e0b354" },
              { label: "TORQUE", val: `${state.torqueNm} NM`, accent: "#d7e2f2" },
              {
                label: "HEADERS",
                val: `${state.exhaustTempC}°C`,
                accent: state.exhaustGlow > 0.35 ? "#ff6830" : "#d7e2f2",
              },
              { label: "OIL", val: `${state.oilPressureBar} BAR`, accent: "#2ec7ff" },
            ].map((item) => (
              <div key={item.label} style={{ textAlign: "right" }}>
                <div
                  style={{
                    fontSize: 9,
                    letterSpacing: "0.16em",
                    color: "#7687a0",
                    fontWeight: 700,
                  }}
                >
                  {item.label}
                </div>
                <div
                  style={{
                    fontSize: 15,
                    fontWeight: 700,
                    fontVariantNumeric: "tabular-nums",
                    color: item.accent,
                  }}
                >
                  {item.val}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* 36-Segment Automotive LED Tachometer Strip */}
        <div style={{ display: "flex", gap: 4, height: 14 }}>
          {Array.from({ length: rpmSegments }).map((_, idx) => {
            const isLit = idx < activeRpmSegments;
            const isRedlineZone = idx >= 29;
            const isAmberZone = idx >= 23 && idx < 29;
            const segColor = isRedlineZone
              ? "#ff3826"
              : isAmberZone
                ? "#f59e2d"
                : "#e0b354";
            return (
              <div
                key={idx}
                style={{
                  flex: 1,
                  borderRadius: 2,
                  backgroundColor: isLit
                    ? segColor
                    : isRedlineZone
                      ? "rgba(255, 56, 38, 0.16)"
                      : "rgba(140, 165, 200, 0.14)",
                  boxShadow: isLit ? `0 0 8px ${segColor}` : "none",
                }}
              />
            );
          })}
        </div>
      </div>

      {/* ================================================================= */}
      {/* BOTTOM-RIGHT: CONFIGURATOR MODE BAR & CAD STATE READOUT           */}
      {/* ================================================================= */}
      <div
        style={{
          position: "absolute",
          bottom: 44,
          right: 52,
          display: "flex",
          flexDirection: "column",
          alignItems: "flex-end",
          gap: 10,
        }}
      >
        {/* Cutaway & Explode live gauges */}
        <div
          style={{
            display: "flex",
            gap: 16,
            padding: "8px 16px",
            backgroundColor: "rgba(11, 15, 22, 0.78)",
            border: "1px solid rgba(135, 165, 210, 0.2)",
            borderRadius: 4,
            fontSize: 11,
            letterSpacing: "0.14em",
            fontWeight: 700,
            fontVariantNumeric: "tabular-nums",
          }}
        >
          <span style={{ color: "#8e9fb7" }}>
            X-RAY:{" "}
            <strong style={{ color: "#2ec7ff" }}>
              {Math.round(state.cutaway * 100)}%
            </strong>
          </span>
          <span style={{ color: "#4b596d" }}>|</span>
          <span style={{ color: "#8e9fb7" }}>
            EXPLODE:{" "}
            <strong style={{ color: "#e0b354" }}>
              {Math.round(state.explode * 100)}%
            </strong>
          </span>
          <span style={{ color: "#4b596d" }}>|</span>
          <span style={{ color: "#8e9fb7" }}>
            60° BANK · <strong style={{ color: "#eef2f7" }}>48V DOHC</strong>
          </span>
        </div>

        {/* 5-Stage Configurator Stepper */}
        <div style={{ display: "flex", gap: 8 }}>
          {PHASE_STEPS.map((step) => {
            const active = step.id === state.phase;
            return (
              <div
                key={step.id}
                style={{
                  padding: "6px 12px",
                  borderRadius: 4,
                  backgroundColor: active
                    ? "rgba(224, 179, 84, 0.18)"
                    : "rgba(11, 15, 22, 0.65)",
                  border: active
                    ? "1px solid rgba(224, 179, 84, 0.8)"
                    : "1px solid rgba(135, 165, 210, 0.16)",
                  fontSize: 10,
                  fontWeight: 700,
                  letterSpacing: "0.14em",
                  color: active ? "#f6d88c" : "#6f8098",
                }}
              >
                {step.num} {step.name}
              </div>
            );
          })}
        </div>

        {/* Hairline sequence progress bar */}
        <div
          style={{
            width: 492,
            height: 3,
            backgroundColor: "rgba(150, 175, 210, 0.16)",
            borderRadius: 2,
            overflow: "hidden",
          }}
        >
          <div
            style={{
              width: `${overallProgress.toFixed(2)}%`,
              height: "100%",
              background: "linear-gradient(90deg, #2ec7ff, #e0b354, #ff4526)",
            }}
          />
        </div>
      </div>
    </AbsoluteFill>
  );
};
