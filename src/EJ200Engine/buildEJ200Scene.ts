import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { createEJ200Textures, EJ200Textures } from "./textures";

export interface EJ200UpdateParams {
  lpAngleRad: number;
  hpAngleRad: number;
  throttle: number; // 0..1
  cutaway: number; // 0..1
  explode: number; // 0..1
  afterburner: number; // 0..1
  nozzleAperture: number; // 0..1
  timeSec: number;
  wireframe?: boolean;
}

export interface EJ200SceneHandle {
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  engineRoot: THREE.Group;
  update: (params: EJ200UpdateParams) => void;
  dispose: () => void;
}

interface ExplodableModule {
  group: THREE.Object3D;
  basePos: THREE.Vector3;
  offset: THREE.Vector3;
}

interface NozzlePetalRef {
  pivot: THREE.Group;
  baseRadius: number;
  angle: number;
  isPrimary: boolean;
}

interface ActuatorRodRef {
  mesh: THREE.Mesh;
  baseZ: number;
}

/**
 * Helper to create a curved, cambered aerospace airfoil blade geometry along +Y (radial).
 */
function createAirfoilBladeGeometry(
  chord: number,
  thickness: number,
  span: number,
  twistRad: number,
): THREE.BufferGeometry {
  const geo = new THREE.BoxGeometry(chord, span, thickness, 2, 4, 1);
  const pos = geo.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i); // -span/2 .. +span/2
    const z = pos.getZ(i);
    const spanT = (y + span * 0.5) / span; // 0 at root -> 1 at tip

    // Subtle taper & aerodynamic camber + twist from root to tip
    const taper = 1.0 - spanT * 0.14;
    const xT = x * taper;
    const camber = Math.cos((x / (chord * 0.5)) * (Math.PI * 0.5)) * thickness * 0.65;
    const zC = z * (1.0 - Math.abs(x / (chord * 0.5)) * 0.55) + camber;

    const ang = twistRad * (0.35 + spanT * 0.65);
    const cosA = Math.cos(ang);
    const sinA = Math.sin(ang);

    pos.setXYZ(
      i,
      xT * cosA - zC * sinA,
      y + span * 0.5, // anchor root at y = 0
      xT * sinA + zC * cosA,
    );
  }
  geo.computeVertexNormals();
  return geo;
}

/**
 * Builds an axial rotor blisk stage (hub disc + radial array of twisted airfoil blades).
 */
function createBliskStage(
  bladeCount: number,
  hubRadius: number,
  tipRadius: number,
  chord: number,
  thickness: number,
  twistRad: number,
  hubMat: THREE.Material,
  bladeMat: THREE.Material,
): THREE.Group {
  const group = new THREE.Group();
  const span = tipRadius - hubRadius;

  const hub = new THREE.Mesh(
    new THREE.CylinderGeometry(hubRadius, hubRadius * 1.02, chord * 0.72, 28).rotateX(
      Math.PI / 2,
    ),
    hubMat,
  );
  group.add(hub);

  const bladeGeo = createAirfoilBladeGeometry(chord, thickness, span, twistRad);
  const inst = new THREE.InstancedMesh(bladeGeo, bladeMat, bladeCount);
  const dummy = new THREE.Object3D();
  for (let i = 0; i < bladeCount; i++) {
    const a = (i / bladeCount) * Math.PI * 2;
    dummy.position.set(
      Math.cos(a) * (hubRadius - 0.02),
      Math.sin(a) * (hubRadius - 0.02),
      0,
    );
    dummy.rotation.set(0, 0, a - Math.PI / 2);
    dummy.updateMatrix();
    inst.setMatrixAt(i, dummy.matrix);
  }
  inst.instanceMatrix.needsUpdate = true;
  group.add(inst);

  return group;
}

/**
 * Builds the complete Rolls-Royce / Eurojet EJ200 Afterburning Military Turbofan in pure Three.js.
 */
export function buildEJ200Scene(
  renderer: THREE.WebGLRenderer,
  aspect: number,
): EJ200SceneHandle {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color("#06080d");
  scene.fog = new THREE.FogExp2("#06080d", 0.017);

  // Studio IBL Reflections via RoomEnvironment
  const pmrem = new THREE.PMREMGenerator(renderer);
  const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environment = envTex;

  const camera = new THREE.PerspectiveCamera(34, aspect, 0.1, 140);
  camera.position.set(7.5, 2.5, 9.6);
  camera.lookAt(0, 0.1, -0.15);

  // Aerospace Hangar / Configurator Studio Lighting
  const hemiLight = new THREE.HemisphereLight("#c4e0ff", "#1a1714", 0.55);
  scene.add(hemiLight);

  const keyLight = new THREE.DirectionalLight("#fff8f0", 2.35);
  keyLight.position.set(8, 12, 9);
  scene.add(keyLight);

  const rimCyan = new THREE.DirectionalLight("#6bc0ff", 1.75);
  rimCyan.position.set(-10, 6, -8);
  scene.add(rimCyan);

  const warmUnderside = new THREE.DirectionalLight("#ffae66", 0.75);
  warmUnderside.position.set(5, -5, -4);
  scene.add(warmUnderside);

  // Dynamic thermal point lights for Combustor & Afterburner Plume
  const combustorLight = new THREE.PointLight("#ff8c28", 1.2, 8, 1.8);
  combustorLight.position.set(0, 0, -0.35);
  scene.add(combustorLight);

  const reheatLight = new THREE.PointLight("#ff6820", 0.0, 14, 1.5);
  reheatLight.position.set(0, 0, -5.2);
  scene.add(reheatLight);

  // Procedural PBR Textures
  const textures: EJ200Textures = createEJ200Textures();

  // --- Premium Aerospace PBR Materials (MeshStandardMaterial for crisp fast IBL) ---
  const matTitaniumBright = new THREE.MeshStandardMaterial({
    color: "#c4ccd6",
    metalness: 0.94,
    roughness: 0.2,
    bumpMap: textures.titaniumBump,
    bumpScale: 0.005,
  });
  const matTitaniumDark = new THREE.MeshStandardMaterial({
    color: "#6b7582",
    metalness: 0.9,
    roughness: 0.28,
    bumpMap: textures.titaniumBump,
    bumpScale: 0.006,
  });
  const matNickelCore = new THREE.MeshStandardMaterial({
    color: "#b4a488",
    metalness: 0.92,
    roughness: 0.24,
    bumpMap: textures.titaniumBump,
    bumpScale: 0.004,
  });
  const matSingleCrystalHPT = new THREE.MeshStandardMaterial({
    color: "#b59d82",
    metalness: 0.9,
    roughness: 0.26,
    emissive: new THREE.Color("#ff440a"),
    emissiveIntensity: 0.12,
  });
  const matSpinner = new THREE.MeshStandardMaterial({
    map: textures.spinnerStripe,
    metalness: 0.55,
    roughness: 0.28,
  });
  const matAnodizedGold = new THREE.MeshStandardMaterial({
    color: "#d9a949",
    metalness: 0.92,
    roughness: 0.22,
  });
  const matAnodizedBlue = new THREE.MeshStandardMaterial({
    color: "#2278b8",
    metalness: 0.85,
    roughness: 0.24,
  });
  const matCarbonPetal = new THREE.MeshStandardMaterial({
    map: textures.compositeAlbedo,
    bumpMap: textures.compositeBump,
    bumpScale: 0.01,
    color: "#38414e",
    metalness: 0.62,
    roughness: 0.3,
  });
  const matPetalInner = new THREE.MeshStandardMaterial({
    color: "#76695e",
    metalness: 0.86,
    roughness: 0.34,
    emissive: new THREE.Color("#ff480a"),
    emissiveIntensity: 0.0,
  });
  const matFlameholder = new THREE.MeshStandardMaterial({
    color: "#7a7068",
    metalness: 0.88,
    roughness: 0.32,
    emissive: new THREE.Color("#ff5210"),
    emissiveIntensity: 0.0,
  });
  const matStainlessPipe = new THREE.MeshStandardMaterial({
    color: "#dde4ec",
    metalness: 0.98,
    roughness: 0.12,
  });
  const matAGB = new THREE.MeshStandardMaterial({
    color: "#252b34",
    metalness: 0.72,
    roughness: 0.38,
  });

  // Cutaway-reactive exterior aerospace nacelle & duct casings
  const matOuterNacelle = new THREE.MeshStandardMaterial({
    color: "#7e8a98",
    metalness: 0.86,
    roughness: 0.28,
    bumpMap: textures.titaniumBump,
    bumpScale: 0.007,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 1.0,
    depthWrite: true,
  });
  const matCompositeWrap = new THREE.MeshStandardMaterial({
    map: textures.compositeAlbedo,
    bumpMap: textures.compositeBump,
    bumpScale: 0.01,
    metalness: 0.45,
    roughness: 0.28,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 1.0,
    depthWrite: true,
  });
  const matAugmenterCasing = new THREE.MeshStandardMaterial({
    color: "#6b655e",
    metalness: 0.88,
    roughness: 0.3,
    bumpMap: textures.titaniumBump,
    bumpScale: 0.006,
    emissive: new THREE.Color("#ff3a08"),
    emissiveIntensity: 0.0,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 1.0,
    depthWrite: true,
  });
  const matCombustorLiner = new THREE.MeshStandardMaterial({
    map: textures.combustorLiner,
    metalness: 0.72,
    roughness: 0.42,
    emissive: new THREE.Color("#ff5410"),
    emissiveIntensity: 0.18,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0.95,
  });

  const wireMaterials = [
    matOuterNacelle,
    matCompositeWrap,
    matAugmenterCasing,
    matCombustorLiner,
    matCarbonPetal,
    matAGB,
  ];

  // --- Dark Obsidian Aerospace Hangar Stage & Baked Contact AO ---
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(40, 40),
    new THREE.MeshStandardMaterial({
      map: textures.hangarFloor,
      metalness: 0.32,
      roughness: 0.44,
    }),
  );
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -2.35;
  scene.add(floor);

  const contactShadow = new THREE.Mesh(
    new THREE.PlaneGeometry(6.8, 12.6),
    new THREE.MeshBasicMaterial({
      map: textures.contactShadow,
      transparent: true,
      depthWrite: false,
    }),
  );
  contactShadow.rotation.x = -Math.PI / 2;
  contactShadow.position.set(0, -2.34, -0.35);
  scene.add(contactShadow);

  const plinthRing = new THREE.Mesh(
    new THREE.TorusGeometry(5.2, 0.022, 10, 96),
    new THREE.MeshBasicMaterial({
      color: "#38bdf8",
      transparent: true,
      opacity: 0.32,
    }),
  );
  plinthRing.rotation.x = Math.PI / 2;
  plinthRing.position.y = -2.33;
  scene.add(plinthRing);

  // --- Engine Root Assembly ---
  const engineRoot = new THREE.Group();
  engineRoot.position.y = 0.25;
  scene.add(engineRoot);

  const explodables: ExplodableModule[] = [];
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
  // MODULE 1: FRONT INTAKE RING & 3-STAGE WIDE-CHORD LP BLISK FAN (N1 SPOOL)
  // =========================================================================
  const fanModule = new THREE.Group();
  engineRoot.add(fanModule);
  registerExplode(fanModule, 0, 0, 2.35);

  // Rolled Titanium Supersonic Intake Lip (+Z = +4.12)
  const intakeLip = new THREE.Mesh(
    new THREE.TorusGeometry(1.18, 0.095, 16, 48),
    matTitaniumBright,
  );
  intakeLip.position.z = 4.12;
  fanModule.add(intakeLip);

  const intakeShroud = new THREE.Mesh(
    new THREE.CylinderGeometry(1.24, 1.24, 0.72, 44, 1, true).rotateX(Math.PI / 2),
    matOuterNacelle,
  );
  intakeShroud.position.z = 3.76;
  fanModule.add(intakeShroud);

  // Rotating 3-Stage LP Fan Rotor Group (rotates at N1!)
  const lpFanRotor = new THREE.Group();
  fanModule.add(lpFanRotor);

  // Iconic Nose Spinner Cone with white safety balance spiral
  const spinnerCone = new THREE.Mesh(
    new THREE.ConeGeometry(0.41, 0.92, 32).rotateX(Math.PI / 2),
    matSpinner,
  );
  spinnerCone.position.z = 4.02;
  lpFanRotor.add(spinnerCone);

  // Stage 1 Fan: 18 Broad Wide-Chord Swept Titanium Blades
  const fanStage1 = createBliskStage(
    18,
    0.4,
    1.13,
    0.34,
    0.042,
    0.58,
    matTitaniumDark,
    matTitaniumBright,
  );
  fanStage1.position.z = 3.42;
  lpFanRotor.add(fanStage1);

  // Stage 2 Fan: 24 Titanium Blades
  const fanStage2 = createBliskStage(
    24,
    0.45,
    1.09,
    0.26,
    0.034,
    0.52,
    matTitaniumDark,
    matTitaniumBright,
  );
  fanStage2.position.z = 2.86;
  lpFanRotor.add(fanStage2);

  // Stage 3 Fan: 30 Titanium Blades
  const fanStage3 = createBliskStage(
    30,
    0.5,
    1.04,
    0.22,
    0.03,
    0.46,
    matTitaniumDark,
    matTitaniumBright,
  );
  fanStage3.position.z = 2.34;
  lpFanRotor.add(fanStage3);

  // Fixed Fan Interstage Stator Rings (Stationary)
  for (const [sz, cnt, rIn, rOut] of [
    [3.14, 28, 0.44, 1.12],
    [2.6, 32, 0.49, 1.07],
  ] as const) {
    const stator = createBliskStage(
      cnt,
      rIn,
      rOut,
      0.14,
      0.022,
      -0.42,
      matAGB,
      matTitaniumDark,
    );
    stator.position.z = sz;
    fanModule.add(stator);
  }

  // Front Bypass Flow Splitter Fairing Ring (separates 0.4:1 bypass air from core!)
  const splitterRing = new THREE.Mesh(
    new THREE.TorusGeometry(0.84, 0.04, 12, 40),
    matAnodizedBlue,
  );
  splitterRing.position.z = 2.12;
  fanModule.add(splitterRing);

  // =========================================================================
  // MODULE 2: OUTER BYPASS NACELLE CASING & EXTERNAL AEROSPACE PLUMBING
  // =========================================================================
  const bypassCasingModule = new THREE.Group();
  engineRoot.add(bypassCasingModule);
  registerExplode(bypassCasingModule, 0, 1.95, 0.45);

  // Main Carbon-Composite / Titanium Fan & Bypass Duct Outer Shell
  const bypassDuctFront = new THREE.Mesh(
    new THREE.CylinderGeometry(1.24, 1.18, 1.65, 44, 1, true).rotateX(Math.PI / 2),
    matCompositeWrap,
  );
  bypassDuctFront.position.z = 2.58;
  bypassCasingModule.add(bypassDuctFront);

  const bypassDuctMid = new THREE.Mesh(
    new THREE.CylinderGeometry(1.18, 1.12, 2.75, 44, 1, true).rotateX(Math.PI / 2),
    matOuterNacelle,
  );
  bypassDuctMid.position.z = 0.38;
  bypassCasingModule.add(bypassDuctMid);

  // Machined Circumferential Flange Rings with Titanium Bolts
  const flangeBoltGeo = new THREE.CylinderGeometry(0.024, 0.024, 0.09, 6).rotateX(
    Math.PI / 2,
  );
  for (const [fz, fr] of [
    [3.4, 1.27],
    [1.76, 1.21],
    [0.25, 1.18],
    [-0.98, 1.14],
  ] as const) {
    const flange = new THREE.Mesh(
      new THREE.TorusGeometry(fr, 0.045, 10, 44),
      matTitaniumBright,
    );
    flange.position.z = fz;
    bypassCasingModule.add(flange);

    const bolts = new THREE.InstancedMesh(flangeBoltGeo, matAnodizedGold, 24);
    const dummy = new THREE.Object3D();
    for (let b = 0; b < 24; b++) {
      const a = (b / 24) * Math.PI * 2;
      dummy.position.set(Math.cos(a) * (fr + 0.03), Math.sin(a) * (fr + 0.03), fz);
      dummy.updateMatrix();
      bolts.setMatrixAt(b, dummy.matrix);
    }
    bolts.instanceMatrix.needsUpdate = true;
    bypassCasingModule.add(bolts);
  }

  // External Swept Stainless-Steel Bleed-Air & High-Pressure Fuel Plumbing Lines
  for (const side of [-1, 1] as const) {
    const pCurve1 = new THREE.CatmullRomCurve3([
      new THREE.Vector3(side * 1.18, 0.42, 2.15),
      new THREE.Vector3(side * 1.24, 0.56, 1.1),
      new THREE.Vector3(side * 1.22, 0.38, -0.25),
      new THREE.Vector3(side * 1.16, 0.15, -1.35),
    ]);
    bypassCasingModule.add(
      new THREE.Mesh(
        new THREE.TubeGeometry(pCurve1, 24, 0.038, 8, false),
        matStainlessPipe,
      ),
    );

    const pCurve2 = new THREE.CatmullRomCurve3([
      new THREE.Vector3(side * 1.12, -0.58, 1.9),
      new THREE.Vector3(side * 1.22, -0.35, 0.65),
      new THREE.Vector3(side * 1.2, -0.18, -0.65),
      new THREE.Vector3(side * 1.15, -0.42, -1.85),
    ]);
    bypassCasingModule.add(
      new THREE.Mesh(
        new THREE.TubeGeometry(pCurve2, 24, 0.028, 8, false),
        matAnodizedGold,
      ),
    );
  }

  // Top Engine Mounting Trunnion Lugs (Eurofighter Typhoon airframe mounts!)
  for (const tz of [1.75, -0.98]) {
    const mount = new THREE.Mesh(
      new THREE.BoxGeometry(0.46, 0.24, 0.34),
      matTitaniumDark,
    );
    mount.position.set(0, 1.32, tz);
    bypassCasingModule.add(mount);
  }

  // =========================================================================
  // MODULE 3: 5-STAGE AXIAL HIGH-PRESSURE COMPRESSOR (N2 SPOOL) + COAXIAL SHAFTS
  // =========================================================================
  const hpcModule = new THREE.Group();
  engineRoot.add(hpcModule);
  registerExplode(hpcModule, 0, 0, 0.95);

  // Inner Convergent Core Compressor Casing (fades cleanly in Cutaway!)
  const coreCasing = new THREE.Mesh(
    new THREE.CylinderGeometry(0.84, 0.72, 1.9, 36, 1, true).rotateX(Math.PI / 2),
    matOuterNacelle,
  );
  coreCasing.position.z = 1.12;
  hpcModule.add(coreCasing);

  // Rotating 5-Stage HP Compressor Blisk Assembly (rotates at N2 = 1.42x N1!)
  const hpCompressorRotor = new THREE.Group();
  hpcModule.add(hpCompressorRotor);

  // Concentric Hollow HP Drive Shaft (Titanium-Gold) connecting 5-stage HPC to HPT!
  const hpShaft = new THREE.Mesh(
    new THREE.CylinderGeometry(0.28, 0.28, 3.35, 24).rotateX(Math.PI / 2),
    matAnodizedGold,
  );
  hpShaft.position.z = 0.25;
  hpCompressorRotor.add(hpShaft);

  // 5 Progressive High-Pressure Compressor Blisk Stages
  const hpcStages: Array<[number, number, number, number]> = [
    [1.86, 32, 0.47, 0.82],
    [1.5, 36, 0.49, 0.79],
    [1.14, 40, 0.51, 0.76],
    [0.78, 44, 0.53, 0.74],
    [0.42, 48, 0.55, 0.72],
  ];
  for (const [sz, count, rHub, rTip] of hpcStages) {
    const stage = createBliskStage(
      count,
      rHub,
      rTip,
      0.16,
      0.022,
      0.48,
      matNickelCore,
      matNickelCore,
    );
    stage.position.z = sz;
    hpCompressorRotor.add(stage);
  }

  // Long Centerline LP Titanium Drive Shaft (N1 Spool) running straight through hollow HP shaft!
  const lpShaftGroup = new THREE.Group();
  engineRoot.add(lpShaftGroup);
  const lpCenterShaft = new THREE.Mesh(
    new THREE.CylinderGeometry(0.15, 0.15, 5.45, 20).rotateX(Math.PI / 2),
    matAnodizedBlue,
  );
  lpCenterShaft.position.z = 0.72;
  lpShaftGroup.add(lpCenterShaft);

  // =========================================================================
  // MODULE 4: ANNULAR HIGH-INTENSITY COMBUSTOR & 18 FUEL INJECTORS (CORE ANCHOR)
  // =========================================================================
  const combustorModule = new THREE.Group();
  engineRoot.add(combustorModule);

  // Perforated Annular Outer & Inner Thermal-Barrier Combustor Liner
  const combOuterLiner = new THREE.Mesh(
    new THREE.CylinderGeometry(0.76, 0.78, 1.05, 36, 1, true).rotateX(Math.PI / 2),
    matCombustorLiner,
  );
  combOuterLiner.position.z = -0.35;
  combustorModule.add(combOuterLiner);

  const combInnerLiner = new THREE.Mesh(
    new THREE.CylinderGeometry(0.42, 0.44, 1.02, 28, 1, true).rotateX(Math.PI / 2),
    matCombustorLiner,
  );
  combInnerLiner.position.z = -0.35;
  combustorModule.add(combInnerLiner);

  // External Stainless Fuel Manifold Halo Ring + 18 Radial Fuel Injector Nozzles
  const fuelHalo = new THREE.Mesh(
    new THREE.TorusGeometry(0.92, 0.032, 10, 44),
    matStainlessPipe,
  );
  fuelHalo.position.z = 0.14;
  combustorModule.add(fuelHalo);

  const injectorGeo = new THREE.CylinderGeometry(0.028, 0.022, 0.34, 8);
  const injectorInst = new THREE.InstancedMesh(injectorGeo, matAnodizedGold, 18);
  const injDummy = new THREE.Object3D();
  for (let i = 0; i < 18; i++) {
    const a = (i / 18) * Math.PI * 2;
    injDummy.position.set(Math.cos(a) * 0.76, Math.sin(a) * 0.76, 0.12);
    injDummy.rotation.set(0, 0, a - Math.PI / 2);
    injDummy.updateMatrix();
    injectorInst.setMatrixAt(i, injDummy.matrix);
  }
  injectorInst.instanceMatrix.needsUpdate = true;
  combustorModule.add(injectorInst);

  // Volumetric Annular Toroidal Combustion Plasma (Primary Flame Core + Blue Swirler Mist)
  const combFlameOuterMat = new THREE.MeshBasicMaterial({
    color: "#ff7e18",
    transparent: true,
    opacity: 0.45,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const combFlameOuter = new THREE.Mesh(
    new THREE.TorusGeometry(0.6, 0.16, 14, 36),
    combFlameOuterMat,
  );
  combFlameOuter.scale.set(1, 1, 2.5);
  combFlameOuter.position.z = -0.36;
  combustorModule.add(combFlameOuter);

  const combFlameCoreMat = new THREE.MeshBasicMaterial({
    color: "#fff2c2",
    transparent: true,
    opacity: 0.4,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const combFlameCore = new THREE.Mesh(
    new THREE.TorusGeometry(0.6, 0.09, 12, 32),
    combFlameCoreMat,
  );
  combFlameCore.scale.set(1, 1, 1.9);
  combFlameCore.position.z = -0.22;
  combustorModule.add(combFlameCore);

  // =========================================================================
  // MODULE 5: SINGLE-STAGE HPT (N2) & SINGLE-STAGE LPT (N1) TURBINES
  // =========================================================================
  const turbineModule = new THREE.Group();
  engineRoot.add(turbineModule);
  registerExplode(turbineModule, 0, 0, -1.05);

  const turbineCase = new THREE.Mesh(
    new THREE.CylinderGeometry(0.88, 0.96, 1.05, 36, 1, true).rotateX(Math.PI / 2),
    matOuterNacelle,
  );
  turbineCase.position.z = -1.42;
  turbineModule.add(turbineCase);

  // High-Pressure Turbine (Single-Stage Single-Crystal Nickel Blades, rotates at N2!)
  const hptRotor = createBliskStage(
    38,
    0.46,
    0.82,
    0.2,
    0.032,
    -0.55,
    matNickelCore,
    matSingleCrystalHPT,
  );
  hptRotor.position.z = -1.14;
  turbineModule.add(hptRotor);

  // Inter-Turbine Stator Guide Vanes (Stationary)
  const itvStator = createBliskStage(
    34,
    0.46,
    0.86,
    0.15,
    0.026,
    0.45,
    matAGB,
    matSingleCrystalHPT,
  );
  itvStator.position.z = -1.42;
  turbineModule.add(itvStator);

  // Low-Pressure Turbine (Single-Stage Larger-Diameter Rotor, rotates at N1!)
  const lptRotor = createBliskStage(
    44,
    0.48,
    0.92,
    0.22,
    0.03,
    -0.52,
    matTitaniumDark,
    matSingleCrystalHPT,
  );
  lptRotor.position.z = -1.72;
  turbineModule.add(lptRotor);

  // =========================================================================
  // MODULE 6: AFTERBURNER (REHEAT) AUGMENTER DUCT, SPRAYBARS & V-GUTTER FLAMEHOLDERS
  // =========================================================================
  const augmenterModule = new THREE.Group();
  engineRoot.add(augmenterModule);
  registerExplode(augmenterModule, 0, 0, -2.05);

  // Outer Thermal-Shielded Augmenter Jetpipe Casing
  const augmenterShell = new THREE.Mesh(
    new THREE.CylinderGeometry(1.12, 1.06, 1.78, 40, 1, true).rotateX(Math.PI / 2),
    matAugmenterCasing,
  );
  augmenterShell.position.z = -2.84;
  augmenterModule.add(augmenterShell);

  // Exhaust Diffuser Tailcone Center Bullet
  const tailCone = new THREE.Mesh(
    new THREE.ConeGeometry(0.46, 1.15, 28).rotateX(-Math.PI / 2),
    matTitaniumDark,
  );
  tailCone.position.z = -2.42;
  augmenterModule.add(tailCone);

  // 12 Radial Afterburner Fuel Spraybars
  const sprayBarGeo = new THREE.CylinderGeometry(0.022, 0.022, 0.88, 8);
  const sprayBars = new THREE.InstancedMesh(sprayBarGeo, matStainlessPipe, 12);
  const sbDummy = new THREE.Object3D();
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2;
    sbDummy.position.set(Math.cos(a) * 0.58, Math.sin(a) * 0.58, -2.55);
    sbDummy.rotation.set(0, 0, a - Math.PI / 2);
    sbDummy.updateMatrix();
    sprayBars.setMatrixAt(i, sbDummy.matrix);
  }
  sprayBars.instanceMatrix.needsUpdate = true;
  augmenterModule.add(sprayBars);

  // 3 Concentric Titanium V-Gutter Flameholder Rings (glow hot amber under Reheat!)
  for (const r of [0.42, 0.66, 0.88]) {
    const gutter = new THREE.Mesh(
      new THREE.TorusGeometry(r, 0.042, 8, 36),
      matFlameholder,
    );
    gutter.position.z = -2.74;
    augmenterModule.add(gutter);
  }

  // External Afterburner Fuel Ring Manifold
  const reheatManifold = new THREE.Mesh(
    new THREE.TorusGeometry(1.16, 0.036, 10, 44),
    matStainlessPipe,
  );
  reheatManifold.position.z = -2.55;
  augmenterModule.add(reheatManifold);

  // Internal Afterburner Core Glow Chamber
  const reheatCoreMat = new THREE.MeshBasicMaterial({
    color: "#ff6e14",
    transparent: true,
    opacity: 0.0,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const reheatCoreMesh = new THREE.Mesh(
    new THREE.CylinderGeometry(0.82, 0.94, 1.35, 28, 1, true).rotateX(Math.PI / 2),
    reheatCoreMat,
  );
  reheatCoreMesh.position.z = -3.22;
  augmenterModule.add(reheatCoreMesh);

  // =========================================================================
  // MODULE 7: 16-PETAL VARIABLE-AREA CON-DI EXHAUST NOZZLE & MACH SHOCK DIAMONDS
  // =========================================================================
  const nozzleModule = new THREE.Group();
  engineRoot.add(nozzleModule);
  registerExplode(nozzleModule, 0, 0, -3.15);

  // Master Nozzle Unison Ring + 8 Hydraulic Actuator Cylinders & Piston Rods
  const unisonRing = new THREE.Mesh(
    new THREE.TorusGeometry(1.08, 0.052, 12, 40),
    matAnodizedGold,
  );
  unisonRing.position.z = -3.76;
  nozzleModule.add(unisonRing);

  const actuatorRods: ActuatorRodRef[] = [];
  const cylGeo = new THREE.CylinderGeometry(0.055, 0.055, 0.56, 12).rotateX(
    Math.PI / 2,
  );
  const rodGeo = new THREE.CylinderGeometry(0.026, 0.026, 0.52, 10).rotateX(
    Math.PI / 2,
  );
  for (let aIdx = 0; aIdx < 8; aIdx++) {
    const ang = (aIdx / 8) * Math.PI * 2 + Math.PI / 8;
    const ax = Math.cos(ang) * 1.15;
    const ay = Math.sin(ang) * 1.15;

    const actCyl = new THREE.Mesh(cylGeo, matTitaniumDark);
    actCyl.position.set(ax, ay, -3.42);
    nozzleModule.add(actCyl);

    const rod = new THREE.Mesh(rodGeo, matStainlessPipe);
    rod.position.set(ax, ay, -3.72);
    nozzleModule.add(rod);
    actuatorRods.push({ mesh: rod, baseZ: -3.72 });
  }

  // 16 Articulated Overlapping Variable-Area Con-Di Nozzle Petals
  const nozzlePetals: NozzlePetalRef[] = [];
  const petalOuterGeo = new THREE.BoxGeometry(0.38, 0.048, 1.04);
  petalOuterGeo.translate(0, 0, -0.52); // pivot sits at front hinge z = 0
  const petalInnerGeo = new THREE.BoxGeometry(0.32, 0.032, 0.96);
  petalInnerGeo.translate(0, -0.04, -0.5);

  for (let p = 0; p < 16; p++) {
    const ang = (p / 16) * Math.PI * 2;
    const isPrimary = p % 2 === 0;
    const r = isPrimary ? 1.04 : 0.99;

    const pivot = new THREE.Group();
    pivot.position.set(Math.cos(ang) * r, Math.sin(ang) * r, -3.76);
    // Align local +Y radially outward, local -Z pointing aft along exhaust direction
    pivot.rotation.z = ang - Math.PI / 2;

    const outerMesh = new THREE.Mesh(petalOuterGeo, matCarbonPetal);
    pivot.add(outerMesh);

    const innerMesh = new THREE.Mesh(petalInnerGeo, matPetalInner);
    pivot.add(innerMesh);

    nozzleModule.add(pivot);
    nozzlePetals.push({ pivot, baseRadius: r, angle: ang, isPrimary });
  }

  // Supersonic Afterburner Exhaust Plume + 5 Luminous Mach Shock Diamonds!
  const plumeGroup = new THREE.Group();
  plumeGroup.position.z = -4.35;
  nozzleModule.add(plumeGroup);

  const outerPlumeMat = new THREE.MeshBasicMaterial({
    color: "#ff6614",
    transparent: true,
    opacity: 0.0,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
  const outerPlume = new THREE.Mesh(
    new THREE.ConeGeometry(0.86, 4.4, 28, 1, true).rotateX(-Math.PI / 2),
    outerPlumeMat,
  );
  outerPlume.position.z = -2.2;
  plumeGroup.add(outerPlume);

  const innerBluePlumeMat = new THREE.MeshBasicMaterial({
    color: "#52b8ff",
    transparent: true,
    opacity: 0.0,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
  const innerBluePlume = new THREE.Mesh(
    new THREE.ConeGeometry(0.62, 3.6, 24, 1, true).rotateX(-Math.PI / 2),
    innerBluePlumeMat,
  );
  innerBluePlume.position.z = -1.75;
  plumeGroup.add(innerBluePlume);

  // 5 Iconic Supersonic Mach Shock Diamonds (Octahedral glowing plasma nodes!)
  const shockDiamonds: Array<{
    mesh: THREE.Mesh;
    mat: THREE.MeshBasicMaterial;
    idx: number;
  }> = [];
  const diamondGeo = new THREE.OctahedronGeometry(0.36, 1);
  for (let d = 0; d < 5; d++) {
    const dMat = new THREE.MeshBasicMaterial({
      color: d < 2 ? "#e8f6ff" : "#ffbb55",
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const dMesh = new THREE.Mesh(diamondGeo, dMat);
    dMesh.position.z = -(0.55 + d * 0.72);
    const scaleBase = Math.max(0.38, 1.0 - d * 0.14);
    dMesh.scale.set(scaleBase * 0.9, scaleBase * 0.9, scaleBase * 1.65);
    plumeGroup.add(dMesh);
    shockDiamonds.push({ mesh: dMesh, mat: dMat, idx: d });
  }

  // =========================================================================
  // MODULE 8: LOWER ACCESSORY GEARBOX (AGB) & DECU AVIONICS UNIT
  // =========================================================================
  const agbModule = new THREE.Group();
  engineRoot.add(agbModule);
  registerExplode(agbModule, 0, -1.55, 0.45);

  const agbHousing = new THREE.Mesh(
    new THREE.BoxGeometry(1.18, 0.54, 1.68),
    matAGB,
  );
  agbHousing.position.set(0, -1.48, 1.15);
  agbModule.add(agbHousing);

  // Radial Tower Drive Shaft connecting HP core down to AGB
  const towerShaft = new THREE.Mesh(
    new THREE.CylinderGeometry(0.11, 0.13, 0.78, 16),
    matTitaniumDark,
  );
  towerShaft.position.set(0, -1.0, 1.15);
  agbModule.add(towerShaft);

  // DECU Digital Engine Control Unit Finned Black Box + Gold MIL-SPEC Connectors
  const decuBox = new THREE.Mesh(
    new THREE.BoxGeometry(0.68, 0.34, 0.92),
    matCarbonPetal,
  );
  decuBox.position.set(0.74, -1.24, 1.25);
  decuBox.rotation.z = 0.42;
  agbModule.add(decuBox);

  for (const cz of [0.98, 1.25, 1.52]) {
    const conn = new THREE.Mesh(
      new THREE.CylinderGeometry(0.055, 0.055, 0.16, 12).rotateZ(Math.PI / 2),
      matAnodizedGold,
    );
    conn.position.set(1.06, -1.14, cz);
    agbModule.add(conn);
  }

  // Hydraulic / Fuel Metering Pump Cylinder (Left Lower AGB)
  const fuelPump = new THREE.Mesh(
    new THREE.CylinderGeometry(0.22, 0.22, 0.78, 20).rotateX(Math.PI / 2),
    matAnodizedBlue,
  );
  fuelPump.position.set(-0.66, -1.36, 1.15);
  agbModule.add(fuelPump);

  // =========================================================================
  // REAL-TIME DETERMINISTIC UPDATE FUNCTION
  // =========================================================================
  const update = (params: EJ200UpdateParams) => {
    const {
      lpAngleRad,
      hpAngleRad,
      throttle,
      cutaway,
      explode,
      afterburner,
      nozzleAperture,
      timeSec,
      wireframe = false,
    } = params;

    // 1. Twin-Spool Independent Differential Rotation (LP N1 vs faster HP N2!)
    lpFanRotor.rotation.z = -lpAngleRad;
    lpShaftGroup.rotation.z = -lpAngleRad;
    lptRotor.rotation.z = -lpAngleRad;

    hpCompressorRotor.rotation.z = -hpAngleRad;
    hptRotor.rotation.z = -hpAngleRad;

    // 2. Smooth Axial Modular CAD Exploded View
    for (const mod of explodables) {
      mod.group.position.set(
        mod.basePos.x + mod.offset.x * explode,
        mod.basePos.y + mod.offset.y * explode,
        mod.basePos.z + mod.offset.z * explode,
      );
    }

    // 3. Smooth X-Ray Cutaway Transparency on Outer Casings
    const shellAlpha = 1.0 - cutaway * 0.88;
    matOuterNacelle.opacity = shellAlpha;
    matOuterNacelle.depthWrite = shellAlpha > 0.85;
    matCompositeWrap.opacity = 1.0 - cutaway * 0.9;
    matCompositeWrap.depthWrite = matCompositeWrap.opacity > 0.85;
    matAugmenterCasing.opacity = 1.0 - cutaway * 0.84;
    matAugmenterCasing.depthWrite = matAugmenterCasing.opacity > 0.85;
    matCombustorLiner.opacity = 0.96 - cutaway * 0.52;

    for (const m of wireMaterials) {
      m.wireframe = wireframe;
    }

    // 4. Variable-Area Con-Di 16-Petal Exhaust Nozzle Kinematics!
    // aperture = 0 -> petals converge inward (-0.24 rad); aperture = 1 -> flare wide open (+0.14 rad)
    const petalPitch = -0.24 + nozzleAperture * 0.38;
    for (const p of nozzlePetals) {
      p.pivot.rotation.x = petalPitch;
    }
    // Hydraulic actuator pushrods & unison ring stroke cleanly with nozzle aperture
    const strokeZ = nozzleAperture * 0.18;
    unisonRing.position.z = -3.76 + strokeZ;
    for (const rod of actuatorRods) {
      rod.mesh.position.z = rod.baseZ + strokeZ;
    }

    // 5. Annular Combustor Flame & HPT Thermal Glow
    const combPulse = 0.92 + 0.08 * Math.sin(timeSec * 38.0);
    const combPower = (0.35 + throttle * 0.65) * combPulse;
    const combVis = 0.3 + cutaway * 0.7 + explode * 0.45;
    combFlameOuterMat.opacity = Math.min(0.92, combPower * 0.72 * combVis);
    combFlameCoreMat.opacity = Math.min(0.95, combPower * 0.82 * combVis);
    combustorLight.intensity = 0.8 + throttle * 2.2;
    matCombustorLiner.emissiveIntensity = 0.12 + throttle * 0.72;
    matSingleCrystalHPT.emissiveIntensity = 0.06 + throttle * 0.55 + afterburner * 0.35;

    // 6. Afterburner (Reheat) V-Gutter Glow, Inner Nozzle Heat & Supersonic Mach Shock Diamonds!
    const flicker =
      0.92 +
      0.05 * Math.sin(timeSec * 57.0) +
      0.03 * Math.cos(timeSec * 91.0);
    const ab = afterburner * flicker;

    matFlameholder.emissiveIntensity = ab * 1.9;
    matPetalInner.emissiveIntensity = throttle * 0.25 + ab * 1.5;
    matAugmenterCasing.emissiveIntensity = ab * 0.45;
    reheatCoreMat.opacity = ab * 0.65;
    reheatLight.intensity = ab * 6.5;

    // Supersonic Plume Visibility & Mach Shock Diamonds
    plumeGroup.visible = afterburner > 0.02;
    if (plumeGroup.visible) {
      const plumeLen = 0.35 + afterburner * 0.85 * flicker;
      plumeGroup.scale.set(
        0.75 + afterburner * 0.28,
        0.75 + afterburner * 0.28,
        plumeLen,
      );
      outerPlumeMat.opacity = ab * 0.48;
      innerBluePlumeMat.opacity = ab * 0.62;
      for (const sd of shockDiamonds) {
        const wave = 0.85 + 0.15 * Math.sin(timeSec * 44.0 - sd.idx * 1.3);
        sd.mat.opacity = Math.max(0, (1 - sd.idx * 0.15) * ab * 0.88 * wave);
      }
    }
  };

  const dispose = () => {
    textures.dispose();
    envTex.dispose();
    pmrem.dispose();
    scene.traverse((obj) => {
      if (obj instanceof THREE.Mesh || obj instanceof THREE.InstancedMesh) {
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
