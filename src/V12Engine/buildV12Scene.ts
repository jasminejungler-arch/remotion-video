import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { createV12ProceduralTextures, V12ProceduralTextures } from "./textures";

export const CRANK_RADIUS = 0.42;
export const ROD_LENGTH = 1.48;
export const BORE_RADIUS = 0.36;
export const BORE_PITCH = 1.06;
export const BANK_HALF_ANGLE = Math.PI / 6; // 30 deg -> 60 deg V12

export type StrokePhase = "INTAKE" | "COMPRESSION" | "POWER" | "EXHAUST";

export interface CylinderSpec {
  id: number; // 1..6 Left Bank, 7..12 Right Bank
  pairIndex: number; // 0..5 front-to-rear
  bank: "L" | "R";
  side: -1 | 1; // -1 Left (-X), +1 Right (+X)
  bankRotZ: number; // +30deg Left, -30deg Right
  z: number;
  pinAngleRad: number;
  /** Crank angle (deg in 0..720) at which this cylinder fires at TDC */
  fireAngleDeg: number;
}

// Mirror-symmetric 120-deg 6-throw V12 crankshaft (Pairs 0..5)
const PAIR_PIN_DEGREES = [0, 240, 120, 120, 240, 0];

// True 60° V12 Firing Order: 1 - 7 - 5 - 11 - 3 - 9 - 6 - 12 - 2 - 8 - 4 - 10
// Verified against bank tilt (±30°) + crankpin angles so every firing occurs at exact physical TDC!
const FIRE_ANGLE_BY_CYL: Record<number, number> = {
  1: 330,
  7: 390,
  5: 450,
  11: 510,
  3: 570,
  9: 630,
  6: 690,
  12: 30,
  2: 90,
  8: 150,
  4: 210,
  10: 270,
};

export const CYLINDER_SPECS: CylinderSpec[] = (() => {
  const specs: CylinderSpec[] = [];
  for (let p = 0; p < 6; p++) {
    const zBase = (2.5 - p) * BORE_PITCH;
    const pinRad = (PAIR_PIN_DEGREES[p] * Math.PI) / 180;
    // Left Bank: Cyl 1..6
    const idL = p + 1;
    specs.push({
      id: idL,
      pairIndex: p,
      bank: "L",
      side: -1,
      bankRotZ: BANK_HALF_ANGLE,
      z: zBase + 0.13,
      pinAngleRad: pinRad,
      fireAngleDeg: FIRE_ANGLE_BY_CYL[idL],
    });
    // Right Bank: Cyl 7..12
    const idR = p + 7;
    specs.push({
      id: idR,
      pairIndex: p,
      bank: "R",
      side: 1,
      bankRotZ: -BANK_HALF_ANGLE,
      z: zBase - 0.13,
      pinAngleRad: pinRad,
      fireAngleDeg: FIRE_ANGLE_BY_CYL[idR],
    });
  }
  return specs;
})();

export interface CylinderTelemetry {
  id: number;
  bank: "L" | "R";
  stroke: StrokePhase;
  strokeProgress: number; // 0..1 within current 180° stroke
  firingIntensity: number; // 0..1 peak at ignition/power
}

export function getCylinderCycleState(
  spec: CylinderSpec,
  crankAngleRad: number,
): CylinderTelemetry {
  const crankDeg = (((crankAngleRad * 180) / Math.PI) % 720 + 720) % 720;
  const cycleDeg = ((crankDeg - spec.fireAngleDeg) % 720 + 720) % 720;

  let stroke: StrokePhase;
  let strokeProgress: number;
  let firingIntensity = 0;

  if (cycleDeg < 180) {
    stroke = "POWER";
    strokeProgress = cycleDeg / 180;
    // Intense ignition flash right after TDC, decaying across expansion
    firingIntensity = Math.exp(-cycleDeg / 48);
  } else if (cycleDeg < 360) {
    stroke = "EXHAUST";
    strokeProgress = (cycleDeg - 180) / 180;
  } else if (cycleDeg < 540) {
    stroke = "INTAKE";
    strokeProgress = (cycleDeg - 360) / 180;
  } else {
    stroke = "COMPRESSION";
    strokeProgress = (cycleDeg - 540) / 180;
  }

  return {
    id: spec.id,
    bank: spec.bank,
    stroke,
    strokeProgress,
    firingIntensity,
  };
}

export interface V12UpdateParams {
  crankAngleRad: number;
  cutaway: number; // 0..1
  explode: number; // 0..1
  exhaustGlow: number; // 0..1
  combustionIntensity: number; // 0..1
  wireframe?: boolean;
}

export interface V12SceneHandle {
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  engineRoot: THREE.Group;
  update: (params: V12UpdateParams) => CylinderTelemetry[];
  dispose: () => void;
}

interface ValveRef {
  group: THREE.Group;
  springMesh: THREE.Mesh;
  basePos: THREE.Vector3;
  axisDir: THREE.Vector3;
  isIntake: boolean;
}

interface CylinderRuntime {
  spec: CylinderSpec;
  pistonGroup: THREE.Group;
  conrodGroup: THREE.Group;
  combustionMesh: THREE.Mesh;
  combustionMat: THREE.MeshBasicMaterial;
  sparkGlowMesh: THREE.Mesh;
  sparkGlowMat: THREE.MeshBasicMaterial;
  valves: ValveRef[];
}

interface ExplodablePart {
  group: THREE.Object3D;
  basePos: THREE.Vector3;
  offset: THREE.Vector3;
}

/**
 * Helper to create an egg-shaped cam lobe profile extruded along Z.
 */
function createCamLobeGeometry(): THREE.ExtrudeGeometry {
  const shape = new THREE.Shape();
  const baseR = 0.095;
  const nose = 0.085;
  const segs = 28;
  for (let i = 0; i <= segs; i++) {
    const a = (i / segs) * Math.PI * 2;
    // Nose points along -Y (down toward valve bucket)
    const lobeLift = Math.pow(Math.max(0, -Math.sin(a)), 3.2) * nose;
    const r = baseR + lobeLift;
    const x = Math.cos(a) * r;
    const y = Math.sin(a) * r;
    if (i === 0) shape.moveTo(x, y);
    else shape.lineTo(x, y);
  }
  const geo = new THREE.ExtrudeGeometry(shape, {
    depth: 0.11,
    bevelEnabled: true,
    bevelThickness: 0.012,
    bevelSize: 0.01,
    bevelSegments: 2,
  });
  geo.center();
  return geo;
}

/**
 * Helper to create a sculpted crankshaft counterweight web.
 */
function createCounterweightGeometry(): THREE.ExtrudeGeometry {
  const shape = new THREE.Shape();
  shape.absarc(0, 0, 0.22, -Math.PI * 0.2, Math.PI * 1.2, false);
  // Broad heavy counterweight lobe opposite the crankpin (-Y)
  shape.lineTo(-0.56, -0.35);
  shape.absarc(0, -0.14, 0.62, Math.PI * 1.15, Math.PI * 1.85, false);
  shape.lineTo(0.22, 0.56);
  shape.absarc(0, 0.42, 0.22, 0, Math.PI, false);
  shape.closePath();

  const geo = new THREE.ExtrudeGeometry(shape, {
    depth: 0.12,
    bevelEnabled: true,
    bevelThickness: 0.018,
    bevelSize: 0.016,
    bevelSegments: 2,
  });
  geo.center();
  return geo;
}

/**
 * Helper to build a helical valve spring geometry around Y-axis.
 */
function createValveSpringGeometry(): THREE.TubeGeometry {
  const pts: THREE.Vector3[] = [];
  const turns = 5.0;
  const steps = 18;
  const r = 0.068;
  const h = 0.34;
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const ang = t * turns * Math.PI * 2;
    pts.push(new THREE.Vector3(Math.cos(ang) * r, t * h, Math.sin(ang) * r));
  }
  const curve = new THREE.CatmullRomCurve3(pts);
  return new THREE.TubeGeometry(curve, 18, 0.014, 4, false);
}

/**
 * Builds the entire interactive / cinematic 60° V12 Engine 3D Scene in pure Three.js.
 */
export function buildV12Scene(
  renderer: THREE.WebGLRenderer,
  aspect: number,
): V12SceneHandle {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color("#07090d");
  scene.fog = new THREE.FogExp2("#07090d", 0.022);

  // Studio IBL reflections via Three.js RoomEnvironment
  const pmrem = new THREE.PMREMGenerator(renderer);
  const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environment = envTex;

  const camera = new THREE.PerspectiveCamera(34, aspect, 0.1, 120);
  camera.position.set(7.5, 3.2, 8.6);
  camera.lookAt(0, 0.7, 0);

  // Automotive Showroom 4-Point Lighting
  const hemiLight = new THREE.HemisphereLight("#c9dcf5", "#1c1814", 0.55);
  scene.add(hemiLight);

  const keyLight = new THREE.DirectionalLight("#fff6eb", 2.4);
  keyLight.position.set(7, 13, 8);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(1024, 1024);
  keyLight.shadow.camera.near = 2;
  keyLight.shadow.camera.far = 32;
  keyLight.shadow.camera.left = -8;
  keyLight.shadow.camera.right = 8;
  keyLight.shadow.camera.top = 8;
  keyLight.shadow.camera.bottom = -8;
  keyLight.shadow.bias = -0.0004;
  scene.add(keyLight);

  const rimLight = new THREE.DirectionalLight("#7cb8ff", 1.55);
  rimLight.position.set(-9, 6, -8);
  scene.add(rimLight);

  const warmBounce = new THREE.DirectionalLight("#ffb06a", 0.85);
  warmBounce.position.set(6, -3, -6);
  scene.add(warmBounce);

  const combustionPointLight = new THREE.PointLight("#ff7b24", 0.0, 9, 1.8);
  combustionPointLight.position.set(0, 1.6, 0);
  scene.add(combustionPointLight);

  // Procedural PBR Textures
  const textures: V12ProceduralTextures = createV12ProceduralTextures();

  // --- Shared Premium Automotive PBR Materials ---
  const matForgedSteel = new THREE.MeshStandardMaterial({
    color: "#9aa2ad",
    metalness: 0.92,
    roughness: 0.24,
    bumpMap: textures.brushedBump,
    bumpScale: 0.006,
  });
  const matChromeJournal = new THREE.MeshStandardMaterial({
    color: "#dce3ec",
    metalness: 0.98,
    roughness: 0.08,
  });
  const matTitaniumRod = new THREE.MeshStandardMaterial({
    color: "#b8b3a8",
    metalness: 0.88,
    roughness: 0.28,
    bumpMap: textures.brushedBump,
    bumpScale: 0.005,
  });
  const matBilletPiston = new THREE.MeshStandardMaterial({
    color: "#cfd5dd",
    metalness: 0.9,
    roughness: 0.22,
    bumpMap: textures.brushedBump,
    bumpScale: 0.004,
  });
  const matDarkRing = new THREE.MeshStandardMaterial({
    color: "#1e2228",
    metalness: 0.85,
    roughness: 0.35,
  });
  const matHonedLiner = new THREE.MeshStandardMaterial({
    color: "#7f8894",
    metalness: 0.92,
    roughness: 0.2,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0.85,
  });

  // Cutaway-reactive exterior materials (MeshStandardMaterial for fast PBR + RoomEnvironment IBL)
  const matCastBlock = new THREE.MeshStandardMaterial({
    color: "#88919c",
    metalness: 0.78,
    roughness: 0.42,
    bumpMap: textures.crinkleBump,
    bumpScale: 0.008,
    transparent: true,
    opacity: 1,
    depthWrite: true,
  });
  const matCylinderHead = new THREE.MeshStandardMaterial({
    color: "#a7b0ba",
    metalness: 0.84,
    roughness: 0.3,
    bumpMap: textures.brushedBump,
    bumpScale: 0.005,
    transparent: true,
    opacity: 1,
    depthWrite: true,
  });
  const matRossoCover = new THREE.MeshStandardMaterial({
    color: "#c4161e",
    metalness: 0.34,
    roughness: 0.38,
    bumpMap: textures.crinkleBump,
    bumpScale: 0.016,
    transparent: true,
    opacity: 1,
    depthWrite: true,
  });
  const matCarbonFiber = new THREE.MeshStandardMaterial({
    map: textures.carbonAlbedo,
    bumpMap: textures.carbonBump,
    bumpScale: 0.012,
    metalness: 0.42,
    roughness: 0.22,
    transparent: true,
    opacity: 1,
    depthWrite: true,
  });
  const matDrySump = new THREE.MeshStandardMaterial({
    color: "#22262e",
    metalness: 0.75,
    roughness: 0.38,
    transparent: true,
    opacity: 1,
  });
  const matAnodizedGold = new THREE.MeshStandardMaterial({
    color: "#d4a648",
    metalness: 0.9,
    roughness: 0.24,
  });
  const matAnodizedRed = new THREE.MeshStandardMaterial({
    color: "#cc222a",
    metalness: 0.85,
    roughness: 0.22,
  });
  const matVelocityTrumpet = new THREE.MeshStandardMaterial({
    color: "#d8dee6",
    metalness: 0.96,
    roughness: 0.12,
    side: THREE.DoubleSide,
  });
  const matInconelExhaust = new THREE.MeshStandardMaterial({
    color: "#a69582",
    metalness: 0.92,
    roughness: 0.24,
    emissive: new THREE.Color("#ff3b08"),
    emissiveIntensity: 0.0,
    bumpMap: textures.brushedBump,
    bumpScale: 0.004,
  });
  const matDarkRubber = new THREE.MeshStandardMaterial({
    color: "#15171b",
    metalness: 0.1,
    roughness: 0.82,
  });
  const matCopperCoil = new THREE.MeshStandardMaterial({
    color: "#b86b3a",
    metalness: 0.9,
    roughness: 0.26,
  });

  const allWireframeMaterials = [
    matCastBlock,
    matCylinderHead,
    matRossoCover,
    matCarbonFiber,
    matInconelExhaust,
    matDrySump,
  ];

  // --- Studio Showroom Stage & CAD Calibration Floor ---
  const floorGeo = new THREE.PlaneGeometry(34, 34);
  const floorMat = new THREE.MeshStandardMaterial({
    map: textures.floorGrid,
    metalness: 0.35,
    roughness: 0.42,
  });
  const floor = new THREE.Mesh(floorGeo, floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -2.25;
  floor.receiveShadow = true;
  scene.add(floor);

  // Subtle studio softbox contact-shadow oval under engine (zero shadow-pass cost!)
  const aoCanvas = document.createElement("canvas");
  aoCanvas.width = 256;
  aoCanvas.height = 256;
  const aoCtx = aoCanvas.getContext("2d")!;
  const aoGrad = aoCtx.createRadialGradient(128, 128, 12, 128, 128, 124);
  aoGrad.addColorStop(0, "rgba(0, 0, 0, 0.78)");
  aoGrad.addColorStop(0.55, "rgba(0, 0, 0, 0.34)");
  aoGrad.addColorStop(1, "rgba(0, 0, 0, 0.0)");
  aoCtx.fillStyle = aoGrad;
  aoCtx.fillRect(0, 0, 256, 256);
  const aoTex = new THREE.CanvasTexture(aoCanvas);
  const contactShadow = new THREE.Mesh(
    new THREE.PlaneGeometry(7.2, 10.6),
    new THREE.MeshBasicMaterial({
      map: aoTex,
      transparent: true,
      depthWrite: false,
    }),
  );
  contactShadow.rotation.x = -Math.PI / 2;
  contactShadow.position.y = -2.24;
  scene.add(contactShadow);

  // Subtle glowing plinth ring beneath engine
  const plinthRing = new THREE.Mesh(
    new THREE.TorusGeometry(4.6, 0.02, 12, 96),
    new THREE.MeshBasicMaterial({
      color: "#d4a648",
      transparent: true,
      opacity: 0.35,
    }),
  );
  plinthRing.rotation.x = Math.PI / 2;
  plinthRing.position.y = -2.23;
  scene.add(plinthRing);

  // --- Engine Root Assembly (elevated cleanly on studio centerline) ---
  const engineRoot = new THREE.Group();
  engineRoot.position.y = 0.0;
  scene.add(engineRoot);

  const explodables: ExplodablePart[] = [];
  const registerExplode = (
    group: THREE.Object3D,
    ox: number,
    oy: number,
    oz: number,
  ) => {
    explodables.push({
      group,
      basePos: group.position.clone(),
      offset: new THREE.Vector3(ox, oy, oz),
    });
  };

  // =========================================================================
  // 1. FORGED 7-MAIN-BEARING 60° V12 CRANKSHAFT ASSEMBLY
  // =========================================================================
  const crankshaftGroup = new THREE.Group();
  engineRoot.add(crankshaftGroup);

  const mainJournalGeo = new THREE.CylinderGeometry(0.24, 0.24, 0.34, 24);
  mainJournalGeo.rotateX(Math.PI / 2);
  const crankpinGeo = new THREE.CylinderGeometry(0.185, 0.185, 0.44, 22);
  crankpinGeo.rotateX(Math.PI / 2);
  const cwGeo = createCounterweightGeometry();

  // 7 Main Journals
  for (let m = 0; m < 7; m++) {
    const zM = (3.0 - m) * BORE_PITCH;
    const journal = new THREE.Mesh(mainJournalGeo, matChromeJournal);
    journal.position.z = zM;
    journal.castShadow = true;
    crankshaftGroup.add(journal);
  }

  // 6 Paired Crankpins + 12 Sculpted Counterweight Webs
  for (let p = 0; p < 6; p++) {
    const zPair = (2.5 - p) * BORE_PITCH;
    const pinRad = (PAIR_PIN_DEGREES[p] * Math.PI) / 180;
    const px = CRANK_RADIUS * Math.sin(pinRad);
    const py = CRANK_RADIUS * Math.cos(pinRad);

    const pin = new THREE.Mesh(crankpinGeo, matChromeJournal);
    pin.position.set(px, py, zPair);
    pin.castShadow = true;
    crankshaftGroup.add(pin);

    // Pair of forged counterweight webs flanking each crankpin
    for (const dz of [-0.28, 0.28]) {
      const web = new THREE.Mesh(cwGeo, matForgedSteel);
      web.position.z = zPair + dz;
      web.rotation.z = -pinRad; // align web's +Y pin eye with (sin(pinRad), cos(pinRad))
      web.castShadow = true;
      crankshaftGroup.add(web);
    }
  }

  // Front Crank Snout, Timing Gear & Harmonic Damper Pulley (+Z)
  const frontSnout = new THREE.Mesh(
    new THREE.CylinderGeometry(0.16, 0.18, 0.95, 24).rotateX(Math.PI / 2),
    matForgedSteel,
  );
  frontSnout.position.z = 3.65;
  crankshaftGroup.add(frontSnout);

  const crankTimingGear = new THREE.Mesh(
    new THREE.CylinderGeometry(0.32, 0.32, 0.18, 24).rotateX(Math.PI / 2),
    matAnodizedGold,
  );
  crankTimingGear.position.z = 3.52;
  crankshaftGroup.add(crankTimingGear);

  const damperPulley = new THREE.Mesh(
    new THREE.CylinderGeometry(0.56, 0.56, 0.24, 32).rotateX(Math.PI / 2),
    matDrySump,
  );
  damperPulley.position.z = 3.92;
  crankshaftGroup.add(damperPulley);

  const damperHub = new THREE.Mesh(
    new THREE.CylinderGeometry(0.32, 0.32, 0.28, 24).rotateX(Math.PI / 2),
    matAnodizedGold,
  );
  damperHub.position.z = 3.95;
  crankshaftGroup.add(damperHub);

  // Radial bolts on damper pulley so rotation is visually unmistakable
  const smallBoltGeo = new THREE.CylinderGeometry(0.035, 0.035, 0.08, 6).rotateX(
    Math.PI / 2,
  );
  for (let b = 0; b < 6; b++) {
    const a = (b / 6) * Math.PI * 2;
    const bolt = new THREE.Mesh(smallBoltGeo, matChromeJournal);
    bolt.position.set(Math.cos(a) * 0.21, Math.sin(a) * 0.21, 4.08);
    crankshaftGroup.add(bolt);
  }

  // Rear Billet Flywheel with Starter Ring Gear Teeth (-Z)
  const flywheelGroup = new THREE.Group();
  flywheelGroup.position.z = -3.62;
  const flywheelDisc = new THREE.Mesh(
    new THREE.CylinderGeometry(1.18, 1.18, 0.18, 40).rotateX(Math.PI / 2),
    matForgedSteel,
  );
  flywheelDisc.castShadow = true;
  flywheelGroup.add(flywheelDisc);

  const flywheelInner = new THREE.Mesh(
    new THREE.CylinderGeometry(0.76, 0.76, 0.22, 32).rotateX(Math.PI / 2),
    matDrySump,
  );
  flywheelGroup.add(flywheelInner);

  const toothGeo = new THREE.BoxGeometry(0.055, 0.08, 0.16);
  for (let t = 0; t < 48; t++) {
    const ang = (t / 48) * Math.PI * 2;
    const tooth = new THREE.Mesh(toothGeo, matAnodizedGold);
    tooth.position.set(Math.cos(ang) * 1.21, Math.sin(ang) * 1.21, 0);
    tooth.rotation.z = ang;
    flywheelGroup.add(tooth);
  }
  for (let h = 0; h < 8; h++) {
    const ang = (h / 8) * Math.PI * 2;
    const lug = new THREE.Mesh(smallBoltGeo, matChromeJournal);
    lug.position.set(Math.cos(ang) * 0.94, Math.sin(ang) * 0.94, -0.09);
    flywheelGroup.add(lug);
  }
  crankshaftGroup.add(flywheelGroup);

  // =========================================================================
  // 2. ENGINE BLOCK, HONED CYLINDER LINERS & DRY-SUMP OIL PAN
  // =========================================================================
  const blockGroup = new THREE.Group();
  engineRoot.add(blockGroup);

  // Lower crankcase skirt & 7 main bearing bulkheads
  const crankcaseLower = new THREE.Mesh(
    new THREE.BoxGeometry(1.75, 1.05, 6.85),
    matCastBlock,
  );
  crankcaseLower.position.set(0, -0.15, 0);
  crankcaseLower.castShadow = true;
  blockGroup.add(crankcaseLower);

  // Left & Right V-bank cylinder block castings + 12 honed liners
  const bankBlockGeo = new THREE.BoxGeometry(1.12, 1.65, 6.72);
  const linerGeo = new THREE.CylinderGeometry(
    BORE_RADIUS + 0.025,
    BORE_RADIUS + 0.025,
    1.36,
    28,
    1,
    true,
  );

  for (const side of [-1, 1] as const) {
    const bankRotZ = side === -1 ? BANK_HALF_ANGLE : -BANK_HALF_ANGLE;
    const bankCasting = new THREE.Group();
    bankCasting.rotation.z = bankRotZ;

    const casing = new THREE.Mesh(bankBlockGeo, matCastBlock);
    casing.position.set(0, 1.44, 0);
    casing.castShadow = true;
    bankCasting.add(casing);

    // Structural external cooling/stiffening ribs on outer block wall
    for (let r = 0; r < 6; r++) {
      const zR = (2.5 - r) * BORE_PITCH;
      const rib = new THREE.Mesh(
        new THREE.BoxGeometry(0.08, 1.38, 0.14),
        matCastBlock,
      );
      rib.position.set(side * 0.58, 1.44, zR);
      bankCasting.add(rib);
    }
    blockGroup.add(bankCasting);
  }

  // Finned Dry-Sump Oil Pan (explodes downward)
  const oilPanGroup = new THREE.Group();
  engineRoot.add(oilPanGroup);
  const panMain = new THREE.Mesh(
    new THREE.BoxGeometry(1.88, 0.52, 6.95),
    matDrySump,
  );
  panMain.position.set(0, -0.96, 0);
  panMain.castShadow = true;
  oilPanGroup.add(panMain);

  const panSump = new THREE.Mesh(
    new THREE.BoxGeometry(1.36, 0.34, 5.9),
    matDrySump,
  );
  panSump.position.set(0, -1.36, -0.15);
  oilPanGroup.add(panSump);

  // Longitudinal cooling fins under dry-sump oil pan
  for (let f = -4; f <= 4; f++) {
    const fin = new THREE.Mesh(
      new THREE.BoxGeometry(0.04, 0.12, 5.7),
      matForgedSteel,
    );
    fin.position.set(f * 0.14, -1.56, -0.15);
    oilPanGroup.add(fin);
  }
  registerExplode(oilPanGroup, 0, -1.65, 0);

  // =========================================================================
  // 3. BANK ASSEMBLIES: 12 PISTONS, 12 H-BEAM CONRODS, LINERS, COMBUSTION,
  //    DUAL DOHC 48-VALVE HEADS, 4 CAMSHAFTS & ROSSO CORSA VALVE COVERS
  // =========================================================================
  const cylinderRuntimes: CylinderRuntime[] = [];
  const camshaftRefs: Array<{
    mesh: THREE.Group;
    side: -1 | 1;
    isIntake: boolean;
  }> = [];

  // Shared geometries for instanced-style mechanical cleanliness
  const pistonCrownGeo = new THREE.CylinderGeometry(
    BORE_RADIUS - 0.015,
    BORE_RADIUS - 0.015,
    0.34,
    24,
  );
  const pistonRingGeo = new THREE.TorusGeometry(
    BORE_RADIUS - 0.012,
    0.012,
    8,
    28,
  ).rotateX(Math.PI / 2);
  const wristPinGeo = new THREE.CylinderGeometry(0.075, 0.075, 0.52, 14).rotateX(
    Math.PI / 2,
  );
  const bigEndGeo = new THREE.CylinderGeometry(0.245, 0.245, 0.19, 20).rotateX(
    Math.PI / 2,
  );
  const smallEndGeo = new THREE.CylinderGeometry(0.115, 0.115, 0.17, 16).rotateX(
    Math.PI / 2,
  );
  const rodShankGeo = new THREE.BoxGeometry(0.13, ROD_LENGTH - 0.24, 0.12);
  const rodFlangeGeo = new THREE.BoxGeometry(0.045, ROD_LENGTH - 0.28, 0.16);
  const camLobeGeo = createCamLobeGeometry();
  const valveSpringGeo = createValveSpringGeometry();
  const valveStemGeo = new THREE.CylinderGeometry(0.02, 0.02, 0.72, 10);
  const valveHeadGeo = new THREE.CylinderGeometry(0.11, 0.085, 0.04, 16);
  const retainerGeo = new THREE.CylinderGeometry(0.075, 0.075, 0.035, 14);
  const combustionGeo = new THREE.CylinderGeometry(
    BORE_RADIUS - 0.035,
    BORE_RADIUS - 0.035,
    1.0,
    20,
  );
  const sparkSphereGeo = new THREE.SphereGeometry(0.14, 14, 12);

  for (const side of [-1, 1] as const) {
    const bankRotZ = side === -1 ? BANK_HALF_ANGLE : -BANK_HALF_ANGLE;
    const bankSpecs = CYLINDER_SPECS.filter((s) => s.side === side);

    // Non-exploding reciprocating group aligned to bank axis
    const recipBankGroup = new THREE.Group();
    recipBankGroup.rotation.z = bankRotZ;
    engineRoot.add(recipBankGroup);

    // Exploding Cylinder Head + Valvetrain group (explodes outward along bank normal!)
    const headBankGroup = new THREE.Group();
    headBankGroup.rotation.z = bankRotZ;
    engineRoot.add(headBankGroup);
    const bankDirX = -Math.sin(bankRotZ);
    const bankDirY = Math.cos(bankRotZ);
    registerExplode(headBankGroup, bankDirX * 1.45, bankDirY * 1.45, 0);

    // Exploding Rosso Corsa Valve Cover group (explodes further along bank normal!)
    const coverBankGroup = new THREE.Group();
    coverBankGroup.rotation.z = bankRotZ;
    engineRoot.add(coverBankGroup);
    registerExplode(coverBankGroup, bankDirX * 2.55, bankDirY * 2.55, 0);

    // Cylinder Head Aluminum Casting
    const headBlock = new THREE.Mesh(
      new THREE.BoxGeometry(1.26, 0.72, 6.76),
      matCylinderHead,
    );
    headBlock.position.set(0, 2.62, 0);
    headBlock.castShadow = true;
    headBankGroup.add(headBlock);

    // 2 Camshafts per bank (Intake = inner valley side, Exhaust = outer side)
    const intakeCamX = -side * 0.31;
    const exhaustCamX = side * 0.31;

    for (const isIntake of [true, false]) {
      const camX = isIntake ? intakeCamX : exhaustCamX;
      const camGroup = new THREE.Group();
      camGroup.position.set(camX, 3.24, 0);

      const shaft = new THREE.Mesh(
        new THREE.CylinderGeometry(0.062, 0.062, 6.95, 16).rotateX(Math.PI / 2),
        matChromeJournal,
      );
      camGroup.add(shaft);

      // 12 Cam Lobes (2 valves per cylinder along this cam)
      for (const spec of bankSpecs) {
        // Peak valve lift crank angle: Intake peaks at fire+450°, Exhaust peaks at fire+270°
        const peakCrankDeg = spec.fireAngleDeg + (isIntake ? 450 : 270);
        // Cam rotates at 0.5x crank speed in same direction (-0.5 * crankAngleRad)
        // Lobe nose starts pointing at -Y (toward valve). Rotate lobe so it hits -Y at peakCrankDeg!
        const lobePhaseRad = ((peakCrankDeg * 0.5) * Math.PI) / 180;
        for (const dz of [-0.15, 0.15]) {
          const lobe = new THREE.Mesh(camLobeGeo, matForgedSteel);
          lobe.position.z = spec.z + dz;
          lobe.rotation.z = lobePhaseRad;
          camGroup.add(lobe);
        }
      }

      // Front Anodized Gold DOHC Cam Sprocket (+Z)
      const sprocket = new THREE.Mesh(
        new THREE.CylinderGeometry(0.28, 0.28, 0.12, 24).rotateX(Math.PI / 2),
        matAnodizedGold,
      );
      sprocket.position.z = 3.52;
      camGroup.add(sprocket);

      const sprocketHub = new THREE.Mesh(
        new THREE.CylinderGeometry(0.11, 0.11, 0.16, 16).rotateX(Math.PI / 2),
        matDrySump,
      );
      sprocketHub.position.z = 3.54;
      camGroup.add(sprocketHub);

      for (let sp = 0; sp < 5; sp++) {
        const a = (sp / 5) * Math.PI * 2;
        const spokeBolt = new THREE.Mesh(smallBoltGeo, matChromeJournal);
        spokeBolt.position.set(Math.cos(a) * 0.18, Math.sin(a) * 0.18, 3.57);
        camGroup.add(spokeBolt);
      }

      headBankGroup.add(camGroup);
      camshaftRefs.push({ mesh: camGroup, side, isIntake });
    }

    // Rosso Corsa Sculpted Crinkle-Coat Valve Cover
    const coverBase = new THREE.Mesh(
      new THREE.BoxGeometry(1.24, 0.44, 6.72),
      matRossoCover,
    );
    coverBase.position.set(0, 3.36, 0);
    coverBase.castShadow = true;
    coverBankGroup.add(coverBase);

    // Twin Cam Humps on Valve Cover
    const humpGeo = new THREE.CylinderGeometry(0.26, 0.28, 6.66, 20).rotateX(
      Math.PI / 2,
    );
    for (const cx of [-0.31, 0.31]) {
      const hump = new THREE.Mesh(humpGeo, matRossoCover);
      hump.position.set(cx, 3.55, 0);
      hump.castShadow = true;
      coverBankGroup.add(hump);

      // Machined Brushed Aluminum Accent Fin Strip along top of each cam hump
      const fin = new THREE.Mesh(
        new THREE.BoxGeometry(0.08, 0.05, 6.45),
        matChromeJournal,
      );
      fin.position.set(cx, 3.81, 0);
      coverBankGroup.add(fin);
    }

    // Center Spark-Plug Valley Cover Plate + Billet Oil Cap (front Left Bank)
    const valleyPlate = new THREE.Mesh(
      new THREE.BoxGeometry(0.32, 0.06, 6.2),
      matCarbonFiber,
    );
    valleyPlate.position.set(0, 3.6, 0);
    coverBankGroup.add(valleyPlate);

    if (side === -1) {
      const oilCap = new THREE.Mesh(
        new THREE.CylinderGeometry(0.16, 0.16, 0.12, 20),
        matAnodizedGold,
      );
      oilCap.position.set(-0.31, 3.88, 2.75);
      coverBankGroup.add(oilCap);
    }

    // Titanium Perimeter Socket Bolts on Valve Cover
    const vBoltGeo = new THREE.CylinderGeometry(0.032, 0.032, 0.08, 6);
    for (let b = 0; b < 7; b++) {
      const zb = (3.0 - b) * BORE_PITCH * 0.96;
      for (const bx of [-0.57, 0.57]) {
        const bolt = new THREE.Mesh(vBoltGeo, matChromeJournal);
        bolt.position.set(bx, 3.59, zb);
        coverBankGroup.add(bolt);
      }
    }

    // Per-Cylinder Components (6 cylinders on this bank)
    for (const spec of bankSpecs) {
      // Honed Steel Cylinder Liner
      const liner = new THREE.Mesh(linerGeo, matHonedLiner);
      liner.position.set(0, 1.56, spec.z);
      recipBankGroup.add(liner);

      // Forged Aluminum Piston Assembly
      const pistonGroup = new THREE.Group();
      pistonGroup.position.set(0, 1.5, spec.z);

      const crown = new THREE.Mesh(pistonCrownGeo, matBilletPiston);
      crown.position.y = 0.1;
      crown.castShadow = true;
      pistonGroup.add(crown);

      // 3 Machined Piston Rings
      for (const ry of [0.22, 0.16, 0.1]) {
        const ring = new THREE.Mesh(pistonRingGeo, matDarkRing);
        ring.position.y = ry;
        pistonGroup.add(ring);
      }

      // Wrist Pin
      const pin = new THREE.Mesh(wristPinGeo, matChromeJournal);
      pistonGroup.add(pin);

      recipBankGroup.add(pistonGroup);

      // Articulated Forged Titanium H-Beam Connecting Rod
      const conrodGroup = new THREE.Group();
      conrodGroup.position.set(0, 0, spec.z);

      const bigEnd = new THREE.Mesh(bigEndGeo, matTitaniumRod);
      bigEnd.castShadow = true;
      conrodGroup.add(bigEnd);

      // Two ARP Big-End Rod Cap Bolts
      for (const bx of [-0.24, 0.24]) {
        const capBolt = new THREE.Mesh(
          new THREE.CylinderGeometry(0.032, 0.032, 0.24, 6),
          matAnodizedGold,
        );
        capBolt.position.set(bx, -0.04, 0);
        conrodGroup.add(capBolt);
      }

      const shank = new THREE.Mesh(rodShankGeo, matTitaniumRod);
      shank.position.y = ROD_LENGTH * 0.5;
      shank.castShadow = true;
      conrodGroup.add(shank);

      for (const fx of [-0.06, 0.06]) {
        const flange = new THREE.Mesh(rodFlangeGeo, matForgedSteel);
        flange.position.set(fx, ROD_LENGTH * 0.5, 0);
        conrodGroup.add(flange);
      }

      const smallEnd = new THREE.Mesh(smallEndGeo, matTitaniumRod);
      smallEnd.position.y = ROD_LENGTH;
      conrodGroup.add(smallEnd);

      recipBankGroup.add(conrodGroup);

      // Dynamic 4-Stroke Combustion Chamber Plasma Volume
      const combustionMat = new THREE.MeshBasicMaterial({
        color: "#ff8822",
        transparent: true,
        opacity: 0.0,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      const combustionMesh = new THREE.Mesh(combustionGeo, combustionMat);
      combustionMesh.position.set(0, 2.0, spec.z);
      recipBankGroup.add(combustionMesh);

      const sparkGlowMat = new THREE.MeshBasicMaterial({
        color: "#fff8d6",
        transparent: true,
        opacity: 0.0,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      const sparkGlowMesh = new THREE.Mesh(sparkSphereGeo, sparkGlowMat);
      sparkGlowMesh.position.set(0, 2.22, spec.z);
      recipBankGroup.add(sparkGlowMesh);

      // Center Spark Plug + Coil-on-Plug Pack in Cylinder Head
      const sparkPlug = new THREE.Mesh(
        new THREE.CylinderGeometry(0.045, 0.045, 0.85, 10),
        matAnodizedRed,
      );
      sparkPlug.position.set(0, 2.86, spec.z);
      headBankGroup.add(sparkPlug);

      // 4 Poppet Valves per Cylinder (2 Intake + 2 Exhaust) = 48 Valves Total!
      const valves: ValveRef[] = [];
      for (const isIntake of [true, false]) {
        const xSign = isIntake ? -side : side;
        const tilt = xSign * -0.26; // Pentroof chamber tilt (~15 deg)
        const baseX = xSign * 0.19;
        const baseY = 2.66;
        // Direction the valve moves when opening (downward along stem into chamber)
        const axisDir = new THREE.Vector3(
          Math.sin(tilt),
          -Math.cos(tilt),
          0,
        ).normalize();

        for (const dz of [-0.15, 0.15]) {
          const vGroup = new THREE.Group();
          const basePos = new THREE.Vector3(baseX, baseY, spec.z + dz);
          vGroup.position.copy(basePos);
          vGroup.rotation.z = tilt;

          const stem = new THREE.Mesh(valveStemGeo, matChromeJournal);
          vGroup.add(stem);

          const head = new THREE.Mesh(valveHeadGeo, matTitaniumRod);
          head.position.y = -0.35;
          vGroup.add(head);

          const retainer = new THREE.Mesh(retainerGeo, matAnodizedGold);
          retainer.position.y = 0.34;
          vGroup.add(retainer);

          // Helical Valve Spring sitting cleanly on head deck
          const springMesh = new THREE.Mesh(valveSpringGeo, matForgedSteel);
          springMesh.position.y = 0.0;
          vGroup.add(springMesh);

          headBankGroup.add(vGroup);
          valves.push({
            group: vGroup,
            springMesh,
            basePos,
            axisDir,
            isIntake,
          });
        }
      }

      cylinderRuntimes.push({
        spec,
        pistonGroup,
        conrodGroup,
        combustionMesh,
        combustionMat,
        sparkGlowMesh,
        sparkGlowMat,
        valves,
      });
    }
  }

  // =========================================================================
  // 4. CARBON-FIBER DUAL-PLENUM INTAKE MANIFOLD, 12 VELOCITY STACKS & FUEL RAILS
  // =========================================================================
  const intakeGroup = new THREE.Group();
  engineRoot.add(intakeGroup);
  registerExplode(intakeGroup, 0, 2.75, 0);

  // Sculpted Dual Carbon-Fiber Plenums seated over the 60° V-Valley
  for (const side of [-1, 1] as const) {
    const plenum = new THREE.Mesh(
      new THREE.CapsuleGeometry(0.46, 5.55, 12, 24).rotateX(Math.PI / 2),
      matCarbonFiber,
    );
    plenum.scale.set(1.08, 0.72, 1.0);
    plenum.position.set(side * 0.74, 3.88, -0.05);
    plenum.castShadow = true;
    intakeGroup.add(plenum);

    // Front CNC Billet Throttle Body (+Z)
    const tb = new THREE.Mesh(
      new THREE.CylinderGeometry(0.32, 0.36, 0.45, 24).rotateX(Math.PI / 2),
      matChromeJournal,
    );
    tb.position.set(side * 0.74, 3.84, 3.36);
    intakeGroup.add(tb);

    // Brass Throttle Butterfly Plate inside Throttle Body
    const butterfly = new THREE.Mesh(
      new THREE.CylinderGeometry(0.28, 0.28, 0.025, 20).rotateX(Math.PI / 2),
      matAnodizedGold,
    );
    butterfly.position.set(side * 0.74, 3.84, 3.52);
    butterfly.rotation.y = 0.28;
    intakeGroup.add(butterfly);

    // Anodized Crimson High-Pressure Fuel Rail
    const rail = new THREE.Mesh(
      new THREE.CylinderGeometry(0.062, 0.062, 6.2, 14).rotateX(Math.PI / 2),
      matAnodizedRed,
    );
    rail.position.set(side * 0.42, 3.05, 0);
    intakeGroup.add(rail);

    // 6 Curved Velocity Stack Intake Runners + 6 Fuel Injectors per bank
    const bankSpecs = CYLINDER_SPECS.filter((s) => s.side === side);
    for (const spec of bankSpecs) {
      // Sweep curved runner from plenum down into opposite bank's inner intake port (cross-ram V12 style!)
      const p0 = new THREE.Vector3(side * 0.72, 3.68, spec.z);
      const p1 = new THREE.Vector3(side * 0.46, 3.22, spec.z);
      const p2 = new THREE.Vector3(side * 0.92, 2.52, spec.z);
      const curve = new THREE.CatmullRomCurve3([p0, p1, p2]);
      const runner = new THREE.Mesh(
        new THREE.TubeGeometry(curve, 14, 0.145, 14, false),
        matVelocityTrumpet,
      );
      runner.castShadow = true;
      intakeGroup.add(runner);

      // Machined Aluminum Trumpet Collar Ring
      const collar = new THREE.Mesh(
        new THREE.TorusGeometry(0.16, 0.028, 10, 20).rotateX(Math.PI / 2),
        matAnodizedGold,
      );
      collar.position.set(side * 0.72, 3.56, spec.z);
      intakeGroup.add(collar);

      // Fuel Injector seated between rail and intake port
      const injector = new THREE.Mesh(
        new THREE.CylinderGeometry(0.036, 0.044, 0.34, 10),
        matDrySump,
      );
      injector.position.set(side * 0.56, 2.86, spec.z);
      injector.rotation.z = side * 0.48;
      intakeGroup.add(injector);
    }
  }

  // Acoustic Balance Crossover Tubes joining Left & Right Carbon Plenums
  for (const cz of [-2.05, 0.0, 2.05]) {
    const bridge = new THREE.Mesh(
      new THREE.CylinderGeometry(0.16, 0.16, 1.35, 18).rotateZ(Math.PI / 2),
      matCarbonFiber,
    );
    bridge.position.set(0, 3.92, cz);
    intakeGroup.add(bridge);
  }

  // =========================================================================
  // 5. EQUAL-LENGTH 6-INTO-1 TUBULAR INCONEL EXHAUST HEADERS (BOTH BANKS)
  // =========================================================================
  for (const side of [-1, 1] as const) {
    const exhaustGroup = new THREE.Group();
    engineRoot.add(exhaustGroup);
    registerExplode(exhaustGroup, side * 2.15, -0.1, 0);

    const bankRotZ = side === -1 ? BANK_HALF_ANGLE : -BANK_HALF_ANGLE;
    const bankSpecs = CYLINDER_SPECS.filter((s) => s.side === side);
    const collectorZ = -3.45;
    const collectorPos = new THREE.Vector3(side * 2.28, 0.35, collectorZ);

    // Exhaust flange strip bolted to cylinder head
    const flange = new THREE.Mesh(
      new THREE.BoxGeometry(0.12, 0.34, 6.4),
      matForgedSteel,
    );
    const fLocal = new THREE.Vector3(side * 0.65, 2.6, 0).applyAxisAngle(
      new THREE.Vector3(0, 0, 1),
      bankRotZ,
    );
    flange.position.copy(fLocal);
    flange.rotation.z = bankRotZ;
    exhaustGroup.add(flange);

    // 6 Individual Swept Equal-Length Primary Tubes
    bankSpecs.forEach((spec, idx) => {
      const portStart = new THREE.Vector3(
        side * 0.68,
        2.58,
        spec.z,
      ).applyAxisAngle(new THREE.Vector3(0, 0, 1), bankRotZ);

      // Sculpted swooping arc outward & downward before sweeping back to the 6-into-1 merge cone
      const archOut = 2.48 + Math.sin((idx / 5) * Math.PI) * 0.38;
      const midY = 1.65 - idx * 0.12;
      const p1 = new THREE.Vector3(
        side * (archOut - 0.15),
        portStart.y - 0.08,
        spec.z - 0.12,
      );
      const p2 = new THREE.Vector3(
        side * archOut,
        midY,
        spec.z - 0.55 - idx * 0.06,
      );
      const p3 = new THREE.Vector3(
        side * (2.32 + (idx % 2 === 0 ? 0.14 : -0.14)),
        0.58 + (idx < 3 ? 0.12 : -0.08),
        collectorZ + 0.85,
      );
      const p4 = new THREE.Vector3(
        collectorPos.x + Math.cos((idx / 6) * Math.PI * 2) * 0.12,
        collectorPos.y + Math.sin((idx / 6) * Math.PI * 2) * 0.12,
        collectorZ + 0.18,
      );

      const tubeCurve = new THREE.CatmullRomCurve3([
        portStart,
        p1,
        p2,
        p3,
        p4,
      ]);
      const tube = new THREE.Mesh(
        new THREE.TubeGeometry(tubeCurve, 22, 0.115, 10, false),
        matInconelExhaust,
      );
      tube.castShadow = true;
      exhaustGroup.add(tube);
    });

    // 6-into-1 Merge Collector Cone + Tailpipe Outlet
    const collectorCone = new THREE.Mesh(
      new THREE.CylinderGeometry(0.24, 0.34, 0.92, 24).rotateX(Math.PI / 2),
      matInconelExhaust,
    );
    collectorCone.position.set(collectorPos.x, collectorPos.y, collectorZ - 0.32);
    collectorCone.castShadow = true;
    exhaustGroup.add(collectorCone);

    const tailPipe = new THREE.Mesh(
      new THREE.CylinderGeometry(0.23, 0.23, 0.72, 24, 1, true).rotateX(
        Math.PI / 2,
      ),
      matInconelExhaust,
    );
    tailPipe.position.set(collectorPos.x, collectorPos.y, collectorZ - 1.05);
    exhaustGroup.add(tailPipe);
  }

  // =========================================================================
  // 6. FRONT TIMING CHAINS, ACCESSORY BELT DRIVE & ALTERNATOR
  // =========================================================================
  const frontDriveGroup = new THREE.Group();
  engineRoot.add(frontDriveGroup);
  registerExplode(frontDriveGroup, 0, 0, 1.35);

  // Timing Chain Loops connecting Crank Timing Gear (0, 0) to all 4 DOHC Cam Sprockets
  for (const side of [-1, 1] as const) {
    const bankRotZ = side === -1 ? BANK_HALF_ANGLE : -BANK_HALF_ANGLE;
    const outerCamPos = new THREE.Vector3(side * 0.31, 3.24, 3.52).applyAxisAngle(
      new THREE.Vector3(0, 0, 1),
      bankRotZ,
    );
    const innerCamPos = new THREE.Vector3(
      -side * 0.31,
      3.24,
      3.52,
    ).applyAxisAngle(new THREE.Vector3(0, 0, 1), bankRotZ);
    const crankPos = new THREE.Vector3(0, 0, 3.52);

    const chainLoop = new THREE.CatmullRomCurve3(
      [
        crankPos.clone().add(new THREE.Vector3(side * 0.28, 0.05, 0)),
        outerCamPos.clone().add(new THREE.Vector3(side * 0.2, 0.16, 0)),
        innerCamPos.clone().add(new THREE.Vector3(-side * 0.16, 0.22, 0)),
        crankPos.clone().add(new THREE.Vector3(-side * 0.18, 0.2, 0)),
      ],
      true,
    );
    const chainMesh = new THREE.Mesh(
      new THREE.TubeGeometry(chainLoop, 48, 0.042, 8, true),
      matDarkRing,
    );
    frontDriveGroup.add(chainMesh);
  }

  // Billet Alternator with visible copper windings (Lower Right Front)
  const altGroup = new THREE.Group();
  altGroup.position.set(1.52, 0.18, 3.15);
  const altBody = new THREE.Mesh(
    new THREE.CylinderGeometry(0.42, 0.42, 0.72, 24).rotateX(Math.PI / 2),
    matBilletPiston,
  );
  altGroup.add(altBody);
  const altCopper = new THREE.Mesh(
    new THREE.CylinderGeometry(0.37, 0.37, 0.38, 20).rotateX(Math.PI / 2),
    matCopperCoil,
  );
  altGroup.add(altCopper);
  const altPulley = new THREE.Mesh(
    new THREE.CylinderGeometry(0.2, 0.2, 0.2, 20).rotateX(Math.PI / 2),
    matAnodizedGold,
  );
  altPulley.position.z = 0.77;
  altGroup.add(altPulley);
  frontDriveGroup.add(altGroup);

  // Water Pump / Idler Pulley (Lower Left Front)
  const waterPulley = new THREE.Mesh(
    new THREE.CylinderGeometry(0.28, 0.28, 0.22, 24).rotateX(Math.PI / 2),
    matAnodizedGold,
  );
  waterPulley.position.set(-1.12, 0.42, 3.92);
  frontDriveGroup.add(waterPulley);

  // Ribbed Serpentine Belt Loop
  const beltCurve = new THREE.CatmullRomCurve3(
    [
      new THREE.Vector3(0, -0.54, 3.92),
      new THREE.Vector3(1.62, 0.02, 3.92),
      new THREE.Vector3(1.52, 0.4, 3.92),
      new THREE.Vector3(0.0, 0.54, 3.92),
      new THREE.Vector3(-1.22, 0.68, 3.92),
      new THREE.Vector3(-1.35, 0.22, 3.92),
    ],
    true,
  );
  const beltMesh = new THREE.Mesh(
    new THREE.TubeGeometry(beltCurve, 56, 0.048, 8, true),
    matDarkRubber,
  );
  frontDriveGroup.add(beltMesh);

  // Reusable colors for 4-stroke combustion chamber shading
  const colIntake = new THREE.Color("#29c7ff");
  const colCompression = new THREE.Color("#4fa3ff");
  const colPower = new THREE.Color("#ff7b14");
  const colExhaust = new THREE.Color("#c92818");

  // =========================================================================
  // REAL-TIME DETERMINISTIC UPDATE FUNCTION (CALLED PER FRAME)
  // =========================================================================
  const update = (params: V12UpdateParams): CylinderTelemetry[] => {
    const {
      crankAngleRad,
      cutaway,
      explode,
      exhaustGlow,
      combustionIntensity,
      wireframe = false,
    } = params;

    // 1. Rotate Crankshaft (clockwise from front +Z)
    crankshaftGroup.rotation.z = -crankAngleRad;

    // Rotate Accessory Pulleys proportionally
    altPulley.rotation.z = -crankAngleRad * 2.4;
    waterPulley.rotation.z = -crankAngleRad * 1.8;

    // 2. Rotate all 4 DOHC Camshafts at exact 0.5x crank speed
    for (const cam of camshaftRefs) {
      cam.mesh.rotation.z = -crankAngleRad * 0.5;
    }

    // 3. Apply Exploded CAD Assembly Offsets smoothly
    for (const part of explodables) {
      part.group.position.set(
        part.basePos.x + part.offset.x * explode,
        part.basePos.y + part.offset.y * explode,
        part.basePos.z + part.offset.z * explode,
      );
    }

    // 4. Apply Cutaway / X-Ray Glass Transitions cleanly
    const blockAlpha = 1 - cutaway * 0.87;
    const headAlpha = 1 - cutaway * 0.78;
    const coverAlpha = 1 - cutaway * 0.9;
    const carbonAlpha = 1 - cutaway * 0.84;

    matCastBlock.opacity = blockAlpha;
    matCastBlock.depthWrite = blockAlpha > 0.85;
    matCylinderHead.opacity = headAlpha;
    matCylinderHead.depthWrite = headAlpha > 0.85;
    matRossoCover.opacity = coverAlpha;
    matRossoCover.depthWrite = coverAlpha > 0.85;
    matCarbonFiber.opacity = carbonAlpha;
    matCarbonFiber.depthWrite = carbonAlpha > 0.85;
    matDrySump.opacity = 1 - cutaway * 0.45;
    matHonedLiner.opacity = 0.88 - cutaway * 0.58;

    for (const m of allWireframeMaterials) {
      m.wireframe = wireframe;
    }

    // 5. Dynamic Inconel Exhaust Thermal Glow
    matInconelExhaust.emissiveIntensity = exhaustGlow * 1.45;

    // 6. Exact Closed-Loop Kinematics + 4-Stroke Valvetrain & Combustion for all 12 Cylinders
    const telemetry: CylinderTelemetry[] = [];
    let totalFirePower = 0;

    for (const rt of cylinderRuntimes) {
      const { spec } = rt;
      // World crankpin XY
      const pinTheta = crankAngleRad + spec.pinAngleRad;
      const worldX = CRANK_RADIUS * Math.sin(pinTheta);
      const worldY = CRANK_RADIUS * Math.cos(pinTheta);

      // Project into bank-local frame (bankGroup.rotation.z = spec.bankRotZ)
      const cosB = Math.cos(spec.bankRotZ);
      const sinB = Math.sin(spec.bankRotZ);
      const localX = worldX * cosB + worldY * sinB;
      const localY = -worldX * sinB + worldY * cosB;

      // Exact wrist-pin height along cylinder bore + exact conrod tilt
      const rodVertical = Math.sqrt(
        Math.max(0.0001, ROD_LENGTH * ROD_LENGTH - localX * localX),
      );
      const yWrist = localY + rodVertical;
      const rodTilt = Math.asin(
        Math.max(-0.99, Math.min(0.99, localX / ROD_LENGTH)),
      );

      rt.pistonGroup.position.y = yWrist;
      rt.conrodGroup.position.x = localX;
      rt.conrodGroup.position.y = localY;
      rt.conrodGroup.rotation.z = rodTilt;

      // 4-Stroke Cycle State
      const cyc = getCylinderCycleState(spec, crankAngleRad);
      telemetry.push(cyc);
      totalFirePower += cyc.firingIntensity;

      // Update 48 Poppet Valves & Springs (2 Intake, 2 Exhaust per cylinder)
      const intakeLift =
        cyc.stroke === "INTAKE"
          ? Math.pow(Math.sin(cyc.strokeProgress * Math.PI), 1.6) * 0.17
          : 0;
      const exhaustLift =
        cyc.stroke === "EXHAUST"
          ? Math.pow(Math.sin(cyc.strokeProgress * Math.PI), 1.6) * 0.17
          : 0;

      for (const v of rt.valves) {
        const lift = v.isIntake ? intakeLift : exhaustLift;
        v.group.position.set(
          v.basePos.x + v.axisDir.x * lift,
          v.basePos.y + v.axisDir.y * lift,
          v.basePos.z,
        );
        // Visually compress coil spring as valve pushes open
        v.springMesh.scale.y = Math.max(0.55, 1.0 - lift * 2.1);
      }

      // Dynamic Combustion Chamber Plasma Glow spanning piston crown to deck (y=2.26)
      const pistonCrownTop = yWrist + 0.25;
      const chamberDeck = 2.26;
      const chamberH = Math.max(0.06, chamberDeck - pistonCrownTop);
      rt.combustionMesh.position.y = pistonCrownTop + chamberH * 0.5;
      rt.combustionMesh.scale.y = chamberH;

      if (cyc.stroke === "POWER") {
        rt.combustionMat.color.copy(colPower);
        rt.combustionMat.opacity =
          (0.18 + cyc.firingIntensity * 0.78) * combustionIntensity;
        const sparkFlash =
          cyc.strokeProgress < 0.14
            ? (1 - cyc.strokeProgress / 0.14) * combustionIntensity
            : 0;
        rt.sparkGlowMat.opacity = sparkFlash * 0.95;
        rt.sparkGlowMesh.scale.setScalar(0.6 + sparkFlash * 1.15);
      } else if (cyc.stroke === "INTAKE") {
        rt.combustionMat.color.copy(colIntake);
        rt.combustionMat.opacity =
          Math.sin(cyc.strokeProgress * Math.PI) * 0.34 * combustionIntensity;
        rt.sparkGlowMat.opacity = 0;
      } else if (cyc.stroke === "COMPRESSION") {
        rt.combustionMat.color
          .copy(colCompression)
          .lerp(colPower, cyc.strokeProgress * 0.45);
        rt.combustionMat.opacity =
          (0.14 + cyc.strokeProgress * 0.34) * combustionIntensity;
        rt.sparkGlowMat.opacity = 0;
      } else {
        // EXHAUST
        rt.combustionMat.color.copy(colExhaust);
        rt.combustionMat.opacity =
          (1 - cyc.strokeProgress) * 0.32 * combustionIntensity;
        rt.sparkGlowMat.opacity = 0;
      }
    }

    // Dynamic ambient orange pulse inside V-valley from active combustion
    combustionPointLight.intensity =
      Math.min(2.6, totalFirePower * 0.65) * combustionIntensity;

    // Sort telemetry by cylinder ID 1..12 for clean HUD display
    telemetry.sort((a, b) => a.id - b.id);
    return telemetry;
  };

  const dispose = () => {
    textures.dispose();
    envTex.dispose();
    pmrem.dispose();
    scene.traverse((obj) => {
      if (obj instanceof THREE.Mesh) {
        obj.geometry.dispose();
        if (Array.isArray(obj.material)) {
          obj.material.forEach((m) => m.dispose());
        } else {
          obj.material.dispose();
        }
      }
    });
  };

  return {
    scene,
    camera,
    engineRoot,
    update,
    dispose,
  };
}
