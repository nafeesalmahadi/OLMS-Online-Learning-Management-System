/*
 * OLMS 3D glass background.
 *
 * Floating iridescent glass shapes (torus, knot, gems, capsules) refract a soft
 * aurora backdrop that follows the light/dark theme. The camera drifts with the
 * pointer and the page scroll.
 *
 * Performance & accessibility:
 *  - three.js is loaded lazily after the page is interactive.
 *  - Fewer shapes and a lower pixel ratio on phones; capped at ~30 fps on low-end devices.
 *  - Pauses while the tab is hidden; renders a single still frame for prefers-reduced-motion.
 *  - If WebGL is unavailable the CSS gradient (.bg-fallback) simply stays visible.
 */
const canvas = document.getElementById("bg3d");

if (canvas) {
  const start = () => boot().catch((err) => {
    canvas.remove();
    console.warn("[olms] 3D background disabled:", err && err.message);
  });
  if ("requestIdleCallback" in window) requestIdleCallback(start, { timeout: 1200 });
  else setTimeout(start, 300);
}

async function boot() {
  const testCtx = canvas.getContext("webgl2", { failIfMajorPerformanceCaveat: false }) ||
                  canvas.getContext("webgl");
  if (!testCtx) throw new Error("WebGL not available");

  const base = canvas.dataset.three;
  const THREE = await import(base);

  // Software GPUs (no hardware acceleration) can draw one frame fine but not animate glass refraction.
  let softwareGPU = false;
  try {
    const dbg = testCtx.getExtension("WEBGL_debug_renderer_info");
    const name = dbg ? String(testCtx.getParameter(dbg.UNMASKED_RENDERER_WEBGL)) : "";
    softwareGPU = /swiftshader|llvmpipe|software|basic render/i.test(name);
  } catch (e) { /* extension blocked: assume hardware */ }
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const isSmall = () => window.innerWidth < 768;
  const lowEnd = (navigator.hardwareConcurrency || 8) <= 4 || /Mobi|Android/i.test(navigator.userAgent);
  const isHero = document.body.dataset.scene === "hero";

  const renderer = new THREE.WebGLRenderer({ canvas, context: testCtx, antialias: !lowEnd, alpha: false, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, lowEnd ? 0.85 : 1.25));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 100);
  camera.position.set(0, 0, 14);

  // Studio reflections for the glass
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(studioRoom(THREE), 0.04).texture;

  // ---------------------------------------------------------------- backdrop
  // A painted aurora texture is the scene background, so the glass has something to refract.
  const bgCanvas = document.createElement("canvas");
  bgCanvas.width = 1024; bgCanvas.height = 1024;
  const bgTexture = new THREE.CanvasTexture(bgCanvas);
  bgTexture.colorSpace = THREE.SRGBColorSpace;
  scene.background = bgTexture;

  const palettes = {
    dark: { base: ["#050716", "#0b0d2a"], blobs: [["#4f46e5", 0.85], ["#0ea5e9", 0.55], ["#a855f7", 0.6], ["#ec4899", 0.28]] },
    light: { base: ["#f3f4ff", "#e4e9fb"], blobs: [["#818cf8", 0.55], ["#38bdf8", 0.45], ["#c084fc", 0.45], ["#f9a8d4", 0.35]] },
  };
  const blobSpots = [[0.18, 0.22, 0.55], [0.86, 0.16, 0.45], [0.72, 0.88, 0.6], [0.1, 0.85, 0.35]];

  function paintBackdrop(mode) {
    const p = palettes[mode];
    const g = bgCanvas.getContext("2d", { willReadFrequently: true });
    const lin = g.createLinearGradient(0, 0, 1024, 1024);
    lin.addColorStop(0, p.base[0]); lin.addColorStop(1, p.base[1]);
    g.globalCompositeOperation = "source-over";
    g.fillStyle = lin; g.fillRect(0, 0, 1024, 1024);
    g.globalCompositeOperation = mode === "dark" ? "lighter" : "source-over";
    p.blobs.forEach(([color, alpha], i) => {
      const [x, y, r] = blobSpots[i];
      const rad = g.createRadialGradient(x * 1024, y * 1024, 0, x * 1024, y * 1024, r * 1024);
      rad.addColorStop(0, hexA(color, alpha));
      rad.addColorStop(1, hexA(color, 0));
      g.fillStyle = rad; g.fillRect(0, 0, 1024, 1024);
    });
    // fine grain so gradients never band
    const img = g.getImageData(0, 0, 1024, 1024), d = img.data;
    for (let i = 0; i < d.length; i += 4) { const n = (Math.random() - 0.5) * 6; d[i] += n; d[i + 1] += n; d[i + 2] += n; }
    g.putImageData(img, 0, 0);
    bgTexture.needsUpdate = true;
  }

  // ------------------------------------------------------------------ lights
  const key = new THREE.DirectionalLight(0xffffff, 1.6); key.position.set(5, 6, 8); scene.add(key);
  const rimA = new THREE.PointLight(0x6366f1, 60, 40); rimA.position.set(-8, 4, 4); scene.add(rimA);
  const rimB = new THREE.PointLight(0x0ea5e9, 50, 40); rimB.position.set(8, -5, 3); scene.add(rimB);
  scene.add(new THREE.AmbientLight(0xffffff, 0.35));

  // ------------------------------------------------------------------ shapes
  const glass = (tint, opts = {}) => new THREE.MeshPhysicalMaterial({
    color: new THREE.Color(tint), metalness: 0, roughness: opts.roughness ?? 0.06,
    transmission: 1, thickness: opts.thickness ?? 1.2, ior: 1.45,
    iridescence: 1, iridescenceIOR: 1.3, iridescenceThicknessRange: [120, 480],
    clearcoat: 1, clearcoatRoughness: 0.05, specularIntensity: 1,
    attenuationColor: new THREE.Color(tint), attenuationDistance: opts.att ?? 2.6,
    envMapIntensity: 0.85, transparent: false,
  });

  const defs = [
    // geometry factory, tint, base position [x,y,z] (view units), scale, spin speed.
    // Positions hug the viewport edges so the content column stays clear and readable.
    [() => new THREE.TorusGeometry(1.25, 0.46, 48, 128), "#a5b4fc", [-8.4, 3.9, -2], 1.1, 0.22],
    [() => new THREE.TorusKnotGeometry(0.9, 0.3, 200, 32), "#c4b5fd", [7.6, 3.1, -2.5], 1.0, 0.18],
    [() => new THREE.IcosahedronGeometry(1.1, 0), "#7dd3fc", [7.2, -3.4, -0.5], 0.95, 0.3],
    [() => new THREE.OctahedronGeometry(0.95, 0), "#f0abfc", [-7.9, -3.6, -0.5], 0.9, 0.35],
    [() => new THREE.CapsuleGeometry(0.42, 1.3, 12, 32), "#93c5fd", [1.2, 5.6, -5], 0.85, 0.25],
    [() => new THREE.SphereGeometry(0.7, 48, 48), "#ddd6fe", [2.6, -5.4, -3.5], 0.95, 0.2],
    [() => new THREE.TorusGeometry(0.75, 0.22, 32, 96), "#67e8f9", [-2.6, -5.6, -5], 1.0, 0.28],
    [() => new THREE.DodecahedronGeometry(0.8, 0), "#a78bfa", [-3.4, 5.4, -6], 1.0, 0.24],
  ];
  const meshes = defs.map(([geo, tint, pos, scale, speed], i) => {
    const m = new THREE.Mesh(geo(), glass(tint, { thickness: 1 + (i % 3) * 0.4 }));
    m.userData = { base: new THREE.Vector3(...pos), scale, speed, phase: i * 1.7 };
    m.rotation.set(Math.random() * Math.PI, Math.random() * Math.PI, 0);
    scene.add(m);
    return m;
  });

  // Tiny glowing particles for depth
  const pCount = lowEnd ? 90 : 180;
  const pGeo = new THREE.BufferGeometry();
  const pPos = new Float32Array(pCount * 3);
  for (let i = 0; i < pCount; i++) {
    pPos[i * 3] = (Math.random() - 0.5) * 30;
    pPos[i * 3 + 1] = (Math.random() - 0.5) * 18;
    pPos[i * 3 + 2] = -Math.random() * 12;
  }
  pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
  const pMat = new THREE.PointsMaterial({ size: 0.05, color: 0xc7d2fe, transparent: true, opacity: 0.7, depthWrite: false });
  const particles = new THREE.Points(pGeo, pMat);
  scene.add(particles);

  // ------------------------------------------------------------- theming
  function applyTheme(mode) {
    const dark = mode ? mode === "dark" : document.documentElement.classList.contains("dark");
    paintBackdrop(dark ? "dark" : "light");
    renderer.toneMappingExposure = dark ? 1.05 : 0.95;
    pMat.color.set(dark ? 0xc7d2fe : 0x6366f1);
    pMat.opacity = dark ? 0.7 : 0.35;
    meshes.forEach((m) => { m.material.attenuationDistance = dark ? 2.6 : 1.4; });
    requestRender();
  }
  let disposed = false;
  const themeObserver = new MutationObserver(() => { if (!disposed) applyTheme(); });
  themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });

  // ------------------------------------------------------------- layout
  let visibleCount = meshes.length;
  function layout() {
    if (disposed) return;
    const w = window.innerWidth, h = window.innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    // Spread shapes to the edges of the viewport so they frame the content.
    const halfH = Math.tan((camera.fov * Math.PI) / 360) * camera.position.z;
    const halfW = halfH * camera.aspect;
    const sx = Math.max(0.55, Math.min(1.25, halfW / 7.5));
    visibleCount = isSmall() ? 5 : meshes.length;
    meshes.forEach((m, i) => {
      m.visible = i < visibleCount;
      const s = m.userData.scale * (isSmall() ? 0.7 : 1) * (isHero ? 1.05 : 0.95);
      m.scale.setScalar(s);
      m.userData.pos = new THREE.Vector3(m.userData.base.x * sx, m.userData.base.y * (isSmall() ? 1.15 : 1), m.userData.base.z);
    });
    requestRender();
  }
  window.addEventListener("resize", layout, { passive: true });

  // ------------------------------------------------------------- interaction
  const pointer = { x: 0, y: 0, tx: 0, ty: 0 };
  window.addEventListener("pointermove", (e) => {
    pointer.tx = (e.clientX / window.innerWidth - 0.5) * 2;
    pointer.ty = (e.clientY / window.innerHeight - 0.5) * 2;
  }, { passive: true });
  let scrollY = window.scrollY;
  window.addEventListener("scroll", () => { scrollY = window.scrollY; }, { passive: true });

  // ------------------------------------------------------------- loop
  const clock = new THREE.Clock();
  let running = !reduceMotion, frameRequested = false, last = 0;
  // A background never needs 60 fps: 30 fps (24 on low-end devices) keeps it smooth and cheap.
  const minFrame = 1000 / (lowEnd ? 24 : 30);
  // Adaptive safety net: watch the real time between frames (this includes GPU time).
  // If the device can't hold ~15 fps, freeze on a still frame instead of slowing the page down.
  const gaps = [];
  let prevStamp = 0;
  function watchPerformance(stamp) {
    if (prevStamp && !document.hidden) gaps.push(stamp - prevStamp);
    prevStamp = stamp;
    if (gaps.length < 45) return;
    const sorted = gaps.slice().sort((a, b) => a - b);
    const median = sorted[Math.floor(sorted.length / 2)];
    gaps.length = 0;
    if (median > 66) {
      running = false;
      document.documentElement.classList.add("bg3d-static");
      console.info("[olms] 3D background switched to a still frame for performance");
    }
  }
  canvas.addEventListener("webglcontextlost", (e) => {
    e.preventDefault();
    running = false;
    canvas.remove();                      // CSS gradient fallback takes over
  });

  function draw(time) {
    const t = clock.getElapsedTime();
    pointer.x += (pointer.tx - pointer.x) * 0.04;
    pointer.y += (pointer.ty - pointer.y) * 0.04;
    const scroll = Math.min(scrollY / Math.max(window.innerHeight, 1), 3);

    camera.position.x = pointer.x * 0.8;
    camera.position.y = -pointer.y * 0.5 - scroll * 0.6;
    camera.lookAt(0, -scroll * 0.6, 0);

    meshes.forEach((m) => {
      if (!m.visible) return;
      const { pos, speed, phase } = m.userData;
      m.position.set(
        pos.x + Math.sin(t * 0.3 + phase) * 0.35,
        pos.y + Math.cos(t * 0.4 + phase) * 0.45,
        pos.z + Math.sin(t * 0.25 + phase) * 0.4
      );
      m.rotation.x += speed * 0.006;
      m.rotation.y += speed * 0.009;
    });
    particles.rotation.y = t * 0.01;
    particles.position.y = Math.sin(t * 0.2) * 0.2;
    renderer.render(scene, camera);
  }

  function loop(time) {
    frameRequested = false;
    if (!running) return;
    if (time - last >= minFrame) {
      last = time;
      draw(time);
      watchPerformance(time);
    }
    frameRequested = true;
    requestAnimationFrame(loop);
  }
  function requestRender() {
    if (disposed) return;
    if (running) { if (!frameRequested) { frameRequested = true; requestAnimationFrame(loop); } }
    else requestAnimationFrame(() => draw(0));
  }
  document.addEventListener("visibilitychange", () => {
    prevStamp = 0;
    if (reduceMotion || document.documentElement.classList.contains("bg3d-static")) return;
    running = !document.hidden;
    if (running) { clock.getDelta(); requestRender(); }
  });

  if (softwareGPU) {
    // Render one still frame per theme, keep them as images, then release WebGL entirely.
    layout();
    const root = document.documentElement;
    ["dark", "light"].forEach((mode) => {
      applyTheme(mode);
      draw(0);
      root.style.setProperty(`--bg3d-${mode}`, `url(${canvas.toDataURL("image/jpeg", 0.88)})`);
    });
    root.classList.add("has-3d-still");
    disposed = true;
    running = false;
    themeObserver.disconnect();
    window.removeEventListener("resize", layout);
    const lose = testCtx.getExtension("WEBGL_lose_context");
    if (lose) lose.loseContext();
    canvas.remove();
    return;
  }

  applyTheme();
  layout();
  draw(0);
  canvas.classList.add("is-ready");
  document.documentElement.classList.add("has-3d");
  if (running) requestRender();
}

function hexA(hex, a) {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
}

/* A small "photo studio" (soft box lights in a dim room) used only to generate
   reflections for the glass. Based on the idea of three.js' RoomEnvironment. */
function studioRoom(THREE) {
  const room = new THREE.Scene();
  const box = new THREE.BoxGeometry();
  box.deleteAttribute("uv");
  const walls = new THREE.Mesh(box, new THREE.MeshStandardMaterial({ side: THREE.BackSide, color: 0x9aa3c7 }));
  walls.position.set(-0.75, 7.6, 0.5);
  walls.scale.set(31, 15.5, 27);
  room.add(walls);
  room.add(new THREE.PointLight(0xffffff, 900, 28, 2).translateY(12));
  const lights = [
    // [x, y, z, sx, sy, sz, intensity]
    [-16.1, 2.5, 7, 0.1, 2.4, 2.4, 50],
    [14, 4.5, -5, 0.1, 4, 6, 50],
    [-2.5, 15, 2, 1.6, 0.1, 1.6, 20],
    [0, 7, -15, 6, 4, 0.1, 30],
    [10, 9, 10, 4, 0.1, 4, 25],
  ];
  lights.forEach(([x, y, z, sx, sy, sz, i]) => {
    const m = new THREE.Mesh(box, new THREE.MeshBasicMaterial({ color: new THREE.Color(1, 1, 1).multiplyScalar(i) }));
    m.position.set(x, y, z);
    m.scale.set(sx, sy, sz);
    room.add(m);
  });
  return room;
}
