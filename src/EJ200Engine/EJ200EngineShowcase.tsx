import React, { useEffect, useMemo, useRef } from "react";
import {
  AbsoluteFill,
  Audio,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import * as THREE from "three";
import { buildEJ200Scene, EJ200SceneHandle } from "./buildEJ200Scene";
import {
  EJ200_TOTAL_FRAMES,
  EJ200PhaseId,
  getEJ200FrameState,
} from "./choreography";

const PHASE_STEPS: Array<{ id: EJ200PhaseId; num: string; name: string }> = [
  { id: "SHOWROOM", num: "01", name: "SHOWROOM" },
  { id: "CUTAWAY", num: "02", name: "CUTAWAY" },
  { id: "AFTERBURNER", num: "03", name: "REHEAT 90kN" },
  { id: "EXPLODED", num: "04", name: "EXPLODED" },
  { id: "REASSEMBLY", num: "05", name: "ASSEMBLY" },
];

export const EJ200EngineShowcase: React.FC = () => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const sceneHandleRef = useRef<EJ200SceneHandle | null>(null);

  const state = useMemo(() => getEJ200FrameState(frame), [frame]);

  // Fast crisp 1280x720 WebGL buffer displayed full-bleed inside 1920x1080 native HUD
  const webglWidth = 1280;
  const webglHeight = 720;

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
    renderer.toneMappingExposure = 1.24;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.shadowMap.enabled = false;

    const handle = buildEJ200Scene(renderer, width / height);
    rendererRef.current = renderer;
    sceneHandleRef.current = handle;

    return () => {
      handle.dispose();
      renderer.dispose();
      sceneHandleRef.current = null;
      rendererRef.current = null;
    };
  }, [width, height]);

  useEffect(() => {
    const renderer = rendererRef.current;
    const handle = sceneHandleRef.current;
    if (!renderer || !handle) return;

    handle.update({
      lpAngleRad: state.lpAngleRad,
      hpAngleRad: state.hpAngleRad,
      throttle: state.throttle,
      cutaway: state.cutaway,
      explode: state.explode,
      afterburner: state.afterburner,
      nozzleAperture: state.nozzleAperture,
      timeSec: state.timeSec,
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

  const thrustSegs = 36;
  const activeThrustSegs = Math.round((state.thrustKn / 92) * thrustSegs);
  const overallProgress = (frame / EJ200_TOTAL_FRAMES) * 100;
  const isReheat = state.afterburner > 0.12;

  const axialStations = [
    {
      code: "STG 1–3",
      name: "LP FAN",
      val: `${state.n1Pct.toFixed(0)}% N1`,
      color: "#38bdf8",
      hot: false,
    },
    {
      code: "STG 4–8",
      name: "HP COMP",
      val: `${state.opr.toFixed(1)}:1`,
      color: "#e0b354",
      hot: false,
    },
    {
      code: "COMBUST",
      name: "ANNULAR",
      val: `${state.tetKelvin}K`,
      color: "#ff8c28",
      hot: state.throttle > 0.5,
    },
    {
      code: "HPT/LPT",
      name: "TURBINE",
      val: `${state.n2Pct.toFixed(0)}% N2`,
      color: "#f59e2d",
      hot: state.throttle > 0.6,
    },
    {
      code: "CON-DI",
      name: isReheat ? "REHEAT" : "DRY JET",
      val: `${Math.round(state.nozzleAperture * 100)}% AREA`,
      color: isReheat ? "#ff3b28" : "#94a3b8",
      hot: isReheat,
    },
  ];

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#06080d",
        fontFamily:
          "'Inter', 'SF Pro Display', 'Segoe UI', 'Helvetica Neue', Arial, sans-serif",
        color: "#eef2f7",
        overflow: "hidden",
      }}
    >
      <Audio src={staticFile("ej200/ej200_engine_audio.wav")} />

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

      {/* Subtle Aerospace Studio Vignette */}
      <AbsoluteFill
        style={{
          pointerEvents: "none",
          background:
            "radial-gradient(ellipse at center, rgba(6,8,13,0) 58%, rgba(3,5,9,0.62) 100%)",
        }}
      />

      {/* ================================================================= */}
      {/* TOP-LEFT: ROLLS-ROYCE / EUROJET EJ200 MARQUE HEADER               */}
      {/* ================================================================= */}
      <div
        style={{
          position: "absolute",
          top: 40,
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
              background: isReheat
                ? "linear-gradient(180deg, #ff7e28, #ff2a1f)"
                : "linear-gradient(180deg, #38bdf8, #d9a949)",
              borderRadius: 2,
            }}
          />
          <div>
            <div
              style={{
                fontSize: 12,
                letterSpacing: "0.26em",
                color: "#38bdf8",
                fontWeight: 700,
              }}
            >
              ROLLS-ROYCE · EUROJET PROPULSION VISUALISER
            </div>
            <div
              style={{
                fontSize: 34,
                fontWeight: 800,
                letterSpacing: "0.05em",
                lineHeight: 1.08,
                color: "#f6f8fb",
              }}
            >
              EJ200{" "}
              <span style={{ color: "#90a0b8", fontWeight: 400, fontSize: 22 }}>
                TWIN-SPOOL TURBOFAN
              </span>
            </div>
          </div>
        </div>

        {/* Active Mode Configurator Badge */}
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 10,
            padding: "8px 16px",
            backgroundColor: "rgba(9, 13, 21, 0.88)",
            border: isReheat
              ? "1px solid rgba(255, 72, 40, 0.65)"
              : "1px solid rgba(56, 189, 248, 0.42)",
            borderRadius: 4,
            width: "fit-content",
          }}
        >
          <span
            style={{
              width: 9,
              height: 9,
              borderRadius: "50%",
              backgroundColor: isReheat ? "#ff3b28" : "#38bdf8",
              boxShadow: isReheat
                ? "0 0 12px #ff3b28"
                : "0 0 10px #38bdf8",
            }}
          />
          <span
            style={{
              fontSize: 13,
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
            fontSize: 11,
            letterSpacing: "0.14em",
            color: "#899ab2",
            fontWeight: 600,
          }}
        >
          {state.phaseSubtitle}
        </div>
      </div>

      {/* ================================================================= */}
      {/* TOP-RIGHT: TWIN-SPOOL N1/N2 & AXIAL STATION TELEMETRY MONITOR     */}
      {/* ================================================================= */}
      <div
        style={{
          position: "absolute",
          top: 40,
          right: 52,
          width: 420,
          padding: "16px 20px",
          backgroundColor: "rgba(9, 13, 21, 0.88)",
          border: "1px solid rgba(130, 165, 215, 0.24)",
          borderRadius: 6,
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "baseline",
            marginBottom: 12,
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
            TWIN-SPOOL SPOOL TELEMETRY
          </span>
          <span
            style={{
              fontSize: 11,
              fontWeight: 700,
              letterSpacing: "0.12em",
              color: isReheat ? "#ff5a36" : "#38bdf8",
            }}
          >
            {isReheat ? "REHEAT ENGAGED" : "DRY OPERATION"}
          </span>
        </div>

        {/* Dual Spool Bars: N1 (LP Fan) & N2 (HP Core) */}
        {[
          {
            label: "N1 LP FAN (3-STG)",
            val: state.n1Pct,
            color: "#38bdf8",
          },
          {
            label: "N2 HP CORE (5-STG)",
            val: state.n2Pct,
            color: "#e0b354",
          },
        ].map((sp) => (
          <div key={sp.label} style={{ marginBottom: 10 }}>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                fontSize: 11,
                fontWeight: 700,
                letterSpacing: "0.1em",
                marginBottom: 4,
              }}
            >
              <span style={{ color: "#93a5be" }}>{sp.label}</span>
              <span
                style={{
                  color: sp.color,
                  fontVariantNumeric: "tabular-nums",
                }}
              >
                {sp.val.toFixed(1)}%
              </span>
            </div>
            <div
              style={{
                height: 7,
                backgroundColor: "rgba(140, 170, 210, 0.14)",
                borderRadius: 3,
                overflow: "hidden",
              }}
            >
              <div
                style={{
                  width: `${Math.min(100, sp.val)}%`,
                  height: "100%",
                  backgroundColor: sp.color,
                }}
              />
            </div>
          </div>
        ))}

        {/* 5-Station Axial Thermodynamic Flow Bar */}
        <div
          style={{
            marginTop: 12,
            paddingTop: 10,
            borderTop: "1px solid rgba(135, 165, 205, 0.16)",
            display: "grid",
            gridTemplateColumns: "repeat(5, 1fr)",
            gap: 6,
          }}
        >
          {axialStations.map((st) => (
            <div
              key={st.code}
              style={{
                padding: "6px 4px",
                borderRadius: 4,
                textAlign: "center",
                backgroundColor: st.hot
                  ? "rgba(255, 82, 24, 0.16)"
                  : "rgba(18, 25, 36, 0.85)",
                border: `1px solid ${st.color}`,
              }}
            >
              <div
                style={{
                  fontSize: 8,
                  letterSpacing: "0.08em",
                  color: "#889ab3",
                  fontWeight: 700,
                }}
              >
                {st.name}
              </div>
              <div
                style={{
                  fontSize: 10,
                  fontWeight: 800,
                  color: st.color,
                  fontVariantNumeric: "tabular-nums",
                  marginTop: 2,
                }}
              >
                {st.val}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* ================================================================= */}
      {/* BOTTOM-LEFT: DIGITAL THRUST METER & TEST-CELL TELEMETRY           */}
      {/* ================================================================= */}
      <div
        style={{
          position: "absolute",
          bottom: 42,
          left: 52,
          width: 600,
          padding: "18px 22px",
          backgroundColor: "rgba(9, 13, 21, 0.88)",
          border: "1px solid rgba(130, 165, 215, 0.24)",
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
                color: isReheat ? "#ff5a36" : "#f7f9fc",
              }}
            >
              {state.thrustKn.toFixed(1)}
            </span>
            <span
              style={{
                fontSize: 15,
                fontWeight: 700,
                letterSpacing: "0.18em",
                color: isReheat ? "#ff7e46" : "#8b9cb5",
              }}
            >
              kN {isReheat ? "REHEAT" : "THRUST"}
            </span>
          </div>

          <div style={{ display: "flex", gap: 20 }}>
            {[
              { label: "TET", val: `${state.tetKelvin} K`, accent: "#ff9b3d" },
              {
                label: "EGT",
                val: `${state.egtCelsius}°C`,
                accent: isReheat ? "#ff4e2a" : "#d7e2f2",
              },
              { label: "OPR", val: `${state.opr.toFixed(1)}:1`, accent: "#e0b354" },
              {
                label: "AIRFLOW",
                val: `${state.massFlowKgS} KG/S`,
                accent: "#38bdf8",
              },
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

        {/* 36-Segment Thrust Bar (Cyan Idle -> Gold Mil Dry 60 kN -> Crimson Reheat 90 kN) */}
        <div style={{ display: "flex", gap: 4, height: 14 }}>
          {Array.from({ length: thrustSegs }).map((_, idx) => {
            const isLit = idx < activeThrustSegs;
            const isReheatZone = idx >= 24;
            const isMilZone = idx >= 15 && idx < 24;
            const segColor = isReheatZone
              ? "#ff3b28"
              : isMilZone
                ? "#e0b354"
                : "#38bdf8";
            return (
              <div
                key={idx}
                style={{
                  flex: 1,
                  borderRadius: 2,
                  backgroundColor: isLit
                    ? segColor
                    : isReheatZone
                      ? "rgba(255, 59, 40, 0.16)"
                      : "rgba(140, 165, 200, 0.14)",
                }}
              />
            );
          })}
        </div>
      </div>

      {/* ================================================================= */}
      {/* BOTTOM-RIGHT: CONFIGURATOR MODE STEPPER & CAD STATE               */}
      {/* ================================================================= */}
      <div
        style={{
          position: "absolute",
          bottom: 42,
          right: 52,
          display: "flex",
          flexDirection: "column",
          alignItems: "flex-end",
          gap: 10,
        }}
      >
        <div
          style={{
            display: "flex",
            gap: 16,
            padding: "8px 16px",
            backgroundColor: "rgba(9, 13, 21, 0.88)",
            border: "1px solid rgba(130, 165, 215, 0.2)",
            borderRadius: 4,
            fontSize: 11,
            letterSpacing: "0.14em",
            fontWeight: 700,
            fontVariantNumeric: "tabular-nums",
          }}
        >
          <span style={{ color: "#8e9fb7" }}>
            X-RAY:{" "}
            <strong style={{ color: "#38bdf8" }}>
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
            BPR <strong style={{ color: "#eef2f7" }}>0.4:1 · 989 KG</strong>
          </span>
        </div>

        <div style={{ display: "flex", gap: 8 }}>
          {PHASE_STEPS.map((step) => {
            const active = step.id === state.phase;
            const activeColor =
              step.id === "AFTERBURNER" ? "#ff5a36" : "#38bdf8";
            return (
              <div
                key={step.id}
                style={{
                  padding: "6px 12px",
                  borderRadius: 4,
                  backgroundColor: active
                    ? step.id === "AFTERBURNER"
                      ? "rgba(255, 59, 40, 0.22)"
                      : "rgba(56, 189, 248, 0.18)"
                    : "rgba(9, 13, 21, 0.72)",
                  border: active
                    ? `1px solid ${activeColor}`
                    : "1px solid rgba(130, 165, 215, 0.16)",
                  fontSize: 10,
                  fontWeight: 700,
                  letterSpacing: "0.13em",
                  color: active ? "#f4f8ff" : "#6f8098",
                }}
              >
                {step.num} {step.name}
              </div>
            );
          })}
        </div>

        <div
          style={{
            width: 530,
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
              background: "linear-gradient(90deg, #38bdf8, #e0b354, #ff3b28)",
            }}
          />
        </div>
      </div>
    </AbsoluteFill>
  );
};
