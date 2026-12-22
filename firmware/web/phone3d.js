import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { SSAOPass } from 'three/addons/postprocessing/SSAOPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

// Coordinate in mm: origine al centro della cover 2D, x a destra, y in alto, z verso il fronte (retro a z=0, fronte a z=18).
const KEYS = [
  ['1', 'e', 180, 1320, 85, 55, -8], ['2', 'e', 410, 1345, 85, 52, 0], ['3', 'e', 650, 1320, 85, 55, 8],
  ['4', 'e', 185, 1445, 85, 55, -8], ['5', 'e', 410, 1480, 85, 52, 0], ['6', 'e', 640, 1445, 85, 55, 8],
  ['7', 'e', 190, 1600, 85, 55, -8], ['8', 'e', 410, 1620, 85, 52, 0], ['9', 'e', 635, 1600, 85, 55, 8],
  ['*', 'e', 205, 1730, 85, 55, -8], ['0', 'e', 410, 1760, 85, 52, 0], ['#', 'e', 625, 1730, 85, 55, 8],
  ['navi', 'e', 420, 1058, 160, 48, 0],
  ['c', 'p', 'M140,1090 L185,1048 L292,1110 L238,1190 Z'],
  ['up', 'p', 'M585,1110 L640,1072 L700,1085 L690,1140 L615,1175 Z'],
  ['down', 'p', 'M470,1150 L585,1110 L615,1175 L560,1210 L490,1245 Z'],
];
// masse stimate dei pezzi in grammi (batteria e chassis i piu' pesanti)
const MASS = { 'Coperchio': 14, 'Batteria': 30, 'Chassis': 25, 'Viti Torx': 1.5, 'Scheda (PCB)': 15, 'Display': 9, 'Tastierino': 5, 'Cover frontale': 16 };
const CW = 49.8, CH = 116.8, FACE = 18, FOV = 20;
// mediana dei pixel blu delle scansioni (faccia #161f37, retro #1c253d): pareti e facce devono combaciare
const BLUE = 0x1a2239;

const hitCtx = document.createElement('canvas').getContext('2d');
const keyAt = (x, y) => {
  for (const [k, kind, ...v] of KEYS) {
    if (kind === 'e') {
      const a = -v[4] * Math.PI / 180, dx = x - v[0], dy = y - v[1];
      const rx = dx * Math.cos(a) - dy * Math.sin(a), ry = dx * Math.sin(a) + dy * Math.cos(a);
      if ((rx / v[2]) ** 2 + (ry / v[3]) ** 2 <= 1) return k;
    } else if (hitCtx.isPointInPath(new Path2D(v[0]), x, y)) return k;
  }
  return null;
};

const toPath = (pts, sx = 1, sy = 1, cx = 0, cy = 0, P = THREE.Shape) => {
  const s = new P();
  for (let i = 0; i < pts.length; i += 2) s[i ? 'lineTo' : 'moveTo'](cx + (pts[i] - cx) * sx, cy + (pts[i + 1] - cy) * sy);
  return s;
};
const bbox = pts => {
  let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
  for (let i = 0; i < pts.length; i += 2) { x0 = Math.min(x0, pts[i]); x1 = Math.max(x1, pts[i]); y0 = Math.min(y0, pts[i + 1]); y1 = Math.max(y1, pts[i + 1]); }
  return { x0, x1, y0, y1, cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, w: x1 - x0, h: y1 - y0 };
};
// I contorni scansionati hanno scalini di pochi decimi: ricampionati a passo costante e mediati diventano lisci.
const smooth = (pts, n = 240, win = 4, passes = 3) => {
  const P = [];
  for (let i = 0; i < pts.length; i += 2) P.push([pts[i], pts[i + 1]]);
  const L = [0];
  for (let i = 1; i <= P.length; i++) { const a = P[i - 1], b = P[i % P.length]; L.push(L[i - 1] + Math.hypot(b[0] - a[0], b[1] - a[1])); }
  let R = [], j = 0;
  for (let k = 0; k < n; k++) {
    const s = L[L.length - 1] * k / n;
    while (L[j + 1] < s) j++;
    const a = P[j], b = P[(j + 1) % P.length], t = (s - L[j]) / (L[j + 1] - L[j] || 1);
    R.push([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]);
  }
  for (let p = 0; p < passes; p++) R = R.map((_, i) => { let x = 0, y = 0; for (let d = -win; d <= win; d++) { const q = R[(i + d + n) % n]; x += q[0]; y += q[1]; } return [x / (2 * win + 1), y / (2 * win + 1)]; });
  return R.flat();
};
// contorno rimpicciolito di d mm per lato (abbastanza preciso per profili convessi)
const inset = (pts, d, P) => { const b = bbox(pts); return toPath(pts, (b.w - 2 * d) / b.w, (b.h - 2 * d) / b.h, b.cx, b.cy, P); };

// Ambiente da studio fotografico: stanza scura con pannelli luminosi, che nella plastica diventano riflessi lunghi e morbidi.
function studio() {
  const s = new THREE.Scene();
  s.add(new THREE.Mesh(new THREE.SphereGeometry(40, 24, 16), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.34, 0.35, 0.38), side: THREE.BackSide })));
  const p = (x, y, z, w, h, l, c = [1, 1, 1]) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(c[0] * l, c[1] * l, c[2] * l), side: THREE.DoubleSide })); m.position.set(x, y, z); m.lookAt(0, 0, 0); s.add(m); };
  p(0, 18, 6, 22, 12, 5, [1, 0.98, 0.95]); p(-17, 5, 11, 5, 22, 4.5, [0.93, 0.97, 1]); p(18, 4, 7, 4, 20, 5.5, [1, 0.97, 0.93]);
  p(-12, 7, -16, 7, 18, 4, [0.9, 0.95, 1]); p(13, 6, -17, 5, 18, 4.5); p(0, -18, 0, 30, 30, 0.35);
  return s;
}

// opzioni per il banco ESP32 (banco3d.html): lcdCanvas = display da mostrare, noMap = senza mappa,
// auri = scheda NUOVA di AurI al posto del lato componenti originale, onPick(nome, info) al tocco di un pezzo.
export function createPhone3D(container, { press, release, lcdCanvas = null, noMap = false, auri = false, onPick = null, conBase = true }) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(2, devicePixelRatio));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.1;
  // ombre morbide (skill threejs-lighting): PCFSoft e' ancora valido nella 0.160
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate = false;   // le ombre si rifanno solo quando un pezzo si muove
  container.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(studio(), 0.015).texture;
  // near/far stretti sulla scena in mm: piu' precisione di profondita' per l'occlusione ambientale
  const camera = new THREE.PerspectiveCamera(FOV, 1, 20, 3000);
  const controls = new OrbitControls(camera, renderer.domElement);
  const TARGET = new THREE.Vector3(0, 0, FACE / 2);
  controls.target.copy(TARGET);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  // niente spostamento del centro: con due dita si fa solo zoom e rotazione, il telefono resta al centro
  controls.enablePan = false;
  controls.touches = { ONE: THREE.TOUCH.ROTATE, TWO: THREE.TOUCH.DOLLY_ROTATE };
  controls.rotateSpeed = 0.9;
  // giro lento da vetrina quando nessuno tocca
  controls.autoRotate = true;
  controls.autoRotateSpeed = 0.7;

  // luci da studio: i riflessi li fanno i pannelli dell'ambiente, la chiave da' forma e ombra
  const key = new THREE.DirectionalLight(0xfff3e4, 1.5);
  key.position.set(110, 210, 230);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  Object.assign(key.shadow.camera, { left: -150, right: 150, top: 150, bottom: -150, near: 50, far: 800 });
  key.shadow.radius = 5;
  key.shadow.bias = -0.0004;
  key.shadow.normalBias = 0.25;
  scene.add(key);
  const rim = new THREE.DirectionalLight(0xc9dcff, 0.9); rim.position.set(-200, 120, -220); scene.add(rim);

  // post-produzione (skill threejs-postprocessing): RenderPass, SSAO nelle fessure, OutputPass; bordi lisci con 4 campioni per pixel
  const composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(256, 256, { type: THREE.HalfFloatType, samples: 4 }));
  composer.addPass(new RenderPass(scene, camera));
  const ssao = new SSAOPass(scene, camera, 256, 256, 16);
  ssao.kernelRadius = 6;
  ssao.minDistance = 0.0004;
  ssao.maxDistance = 0.012;
  composer.addPass(ssao);
  composer.addPass(new OutputPass());

  let explode = 0, explodeTarget = 0, needs = true, visible = false, lastLcd = 0, ultimo = 0, anim = null, dist = 400;
  const invalidate = () => { needs = true; };
  let pending = 0;
  // Immagini scaricate una volta sola e ritentate: se ne manca una il pezzo resterebbe invisibile (la trasparenza dei fori e' nella texture)
  const riprova = async (fai, n = 5) => { for (let i = 0; ; i++) { try { return await fai(i); } catch (e) { if (i >= n) throw e; await new Promise(r => setTimeout(r, 300 * 2 ** i)); } } };
  const imgs = new Map(), falliti = [];
  const immagine = name => {
    if (!imgs.has(name)) imgs.set(name, riprova(i => new Promise((si, no) => { const im = new Image(); im.onload = () => si(im); im.onerror = () => no(new Error(name)); im.src = 'tex/' + name + (i ? '?r=' + i : ''); })));
    return imgs.get(name);
  };
  const carica = (name, t) => {
    pending++;
    immagine(name).then(im => { t.image = im; t.needsUpdate = true; }, () => { falliti.push(name); }).then(() => { pending--; mostra(); invalidate(); });
    return t;
  };
  const tex = (name, W, H, flip = false, srgb = true) => {
    const t = carica(name, new THREE.Texture());
    if (srgb) t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = renderer.capabilities.getMaxAnisotropy();
    t.repeat.set((flip ? -1 : 1) / W, 1 / H); t.offset.set(0.5, 0.5);
    return t;
  };
  const mat = o => new THREE.MeshStandardMaterial({ roughness: 0.6, metalness: 0, envMapIntensity: 0.6, ...o });
  // plastica satinata del 3310: micro-rilievo fine nel velo lucido, come lo stampo vero
  const grana = r => { const t = carica('v2_grana.webp', new THREE.Texture()); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(1 / r, 1 / r); t.anisotropy = 8; return t; };
  const plastica = o => new THREE.MeshPhysicalMaterial({ roughness: 0.43, metalness: 0, clearcoat: 0.35, clearcoatRoughness: 0.3, clearcoatNormalMap: grana(7), clearcoatNormalScale: new THREE.Vector2(0.55, 0.55), envMapIntensity: 0.62, ...o });
  const blue = plastica({ color: 0x2a3347 });

  // il telefono compare tutto insieme, quando geometrie e texture ci sono: mai mezzo nudo su reti lente
  const telefono = new THREE.Group(); telefono.visible = false; scene.add(telefono);
  const avviso = document.createElement('div'); avviso.textContent = 'Carico il telefono\u2026';
  Object.assign(avviso.style, { position: 'absolute', left: '50%', top: '46%', transform: 'translate(-50%,-50%)', font: '14px system-ui, sans-serif', color: '#9aa3b2', pointerEvents: 'none', transition: 'opacity .4s' }); container.appendChild(avviso);
  let costruito = false;
  const tempi = { t0: performance.now() };
  let compila = false;
  const mostra = () => {
    if (compila || !costruito || pending > 0) return;
    compila = true; tempi.texture = Math.round(performance.now() - tempi.t0);
    // prima si compilano i materiali (nello stesso buffer in cui verranno disegnati), poi si mostra
    const appare = () => { tempi.materiali = Math.round(performance.now() - tempi.t0); telefono.visible = true; renderer.shadowMap.needsUpdate = true; avviso.style.opacity = 0; invalidate(); };
    renderer.setRenderTarget(composer.renderTarget1);
    const c = renderer.compileAsync(telefono, camera, scene); renderer.setRenderTarget(null);
    c.then(appare, appare);
  };
  // qualita' che si adatta: se i fotogrammi sono lenti si scende di risoluzione, per ultima si toglie l'occlusione
  let lenti = 0, contati = 0, livello = 0;
  const adatta = dt => {
    if (dt > 250 || !telefono.visible) return;
    contati++; lenti += dt;
    if (contati < 45) return;
    const m = lenti / contati; contati = lenti = 0;
    if (m < 30 || livello > 3) return;
    livello++;
    const pr = renderer.getPixelRatio();
    if (pr > 1) { renderer.setPixelRatio(Math.max(1, pr - 0.5)); composer.setPixelRatio(renderer.getPixelRatio()); resize(); } else ssao.enabled = false;
  };

  const layers = [];
  const layer = (z, spread, name) => { const g = new THREE.Group(); g.userData = { z, spread, name, off: new THREE.Vector3(), vel: new THREE.Vector3(), mass: MASS[name] || 10 }; g.position.z = z; telefono.add(g); layers.push(g); return g; };
  const meshes = [];
  const add = (g, m) => { m.castShadow = true; m.receiveShadow = true; g.add(m); meshes.push(m); return m; };

  // Pezzo piatto: bordo estruso dal contorno reale, facce con le scansioni dei due lati.
  function slab(g, P, name, depth, edge, opts = {}) {
    const bev = Math.min(0.3, depth / 4);
    const side = new THREE.ExtrudeGeometry(inset(P.outline, bev), { depth: depth - 2 * bev, bevelEnabled: true, bevelThickness: bev, bevelSize: bev, bevelSegments: 3, curveSegments: 1 });
    side.translate(0, 0, bev);
    add(g, new THREE.Mesh(side, mat({ color: edge, roughness: 0.7 })));
    // facce appena dentro il bordo smussato, cosi' il contorno lo disegna la geometria e non l'alpha della scansione
    const f = new THREE.ShapeGeometry(inset(P.outline, bev));
    const front = new THREE.Mesh(f, mat({ map: tex('v2_' + name + '_front.webp', P.w, P.h), alphaTest: 0.1, polygonOffset: true, polygonOffsetFactor: -2, ...opts }));
    front.position.z = depth + 0.01; add(g, front);
    const back = new THREE.Mesh(f, mat({ map: tex('v2_' + name + '_back.webp', P.w, P.h, true), alphaTest: 0.1, polygonOffset: true, polygonOffsetFactor: -2, side: THREE.BackSide, ...opts }));
    back.position.z = -0.01; add(g, back);
  }

  let power, lcdTex, coverFace;
  const keyMeshes = [], viti = [];
  const ready = Promise.all(['tex/parts.json', 'tex/v2.json'].map(u => riprova(() => fetch(u).then(r => { if (!r.ok) throw new Error(u); return r.json(); })))).then(([P, V]) => build(P, V));

  // Anello (parete di un contenitore) dal contorno: spessore wall, bordi arrotondati di bev.
  function ring(pts, wall, z0, z1, bev, P) {
    const s = inset(pts, bev);
    s.holes.push(inset(pts, wall - bev, THREE.Path));
    for (const h of P || []) s.holes.push(h);
    const g = new THREE.ExtrudeGeometry(s, { depth: z1 - z0 - 2 * bev, bevelEnabled: bev > 0, steps: 1, bevelThickness: bev, bevelSize: bev, bevelSegments: 4, curveSegments: 2 });
    g.translate(0, 0, z0 + bev);
    return g;
  }
  const sstep = (a, b, v) => { const t = Math.min(1, Math.max(0, (v - a) / (b - a))); return t * t * (3 - 2 * t); };
  function bend(g, b, f) {
    const p = g.attributes.position;
    for (let i = 0; i < p.count; i++) p.setZ(i, f((p.getX(i) - b.cx) / (b.w / 2), (p.getY(i) - b.cy) / (b.h / 2), p.getZ(i)));
    g.computeVertexNormals();
    return g;
  }
  // Profili misurati sulla ripresa dei pezzi in mano (docs/riprese/componenti_rotazione.mp4), nx e ny in -1..1.
  // fronte: quasi piano sulla tastiera, scende curvando verso l'altoparlante; dorso: arco lungo, piu' alto al centro
  const fronteZ = (nx, ny) => FACE - 0.8 * nx * nx - (ny > 0 ? 3.2 * ny * ny : 2 * sstep(0.7, 1.02, -ny));
  const dorsoZ = (nx, ny) => -3.4 + 0.9 * nx * nx + 2.7 * Math.abs(ny) ** 2.6;
  // giunzione tra le due cover: diritta in alto, incavo rotondo a meta' fianco, ala piu' profonda accanto ai tasti
  const arco = ny => 5.6 + 6.6 * Math.sqrt(Math.max(0, 1 - ((ny + 0.35) / 0.2) ** 2));   // sede della levetta ovale
  const giuntoF = ny => Math.max(ny > -0.35 ? 5.6 + 2.4 * sstep(-0.2, -0.13, ny) : 5.6, arco(ny)) + (ny > 0 ? 1.6 * sstep(0.88, 0.99, ny) : 5 * sstep(0.9, 0.985, -ny));
  const giuntoD = ny => 5.6 + 2.4 * sstep(-0.2, -0.13, ny) + 1.6 * sstep(0.88, 0.99, ny) - 2.6 * sstep(0.975, 0.995, -ny);
  // Guscio di plastica: faccia (z = topo), raccordo ellittico sul bordo, parete fino al giunto. verso = +1 fronte, -1 dorso.
  // Faccia e fianco condividono le normali, cosi' il passaggio tra i due materiali non si vede.
  function guscio(pts, b, topo, verso, { rx = 4, rz = 4.4, dentro = 0 } = {}) {
    const n = pts.length / 2, X = i => pts[2 * ((i + n) % n)], Y = i => pts[2 * ((i + n) % n) + 1];
    const N = []; for (let i = 0; i < n; i++) { const a = X(i + 1) - X(i - 1), c = Y(i + 1) - Y(i - 1), l = Math.hypot(a, c) || 1; N.push([-c / l, a / l]); }
    if (N[0][0] * (b.cx - X(0)) + N[0][1] * (b.cy - Y(0)) < 0) N.forEach(v => { v[0] *= -1; v[1] *= -1; });
    const pos = [], uvF = [], uvW = [], per = [0]; for (let i = 1; i <= n; i++) per.push(per[i - 1] + Math.hypot(X(i) - X(i - 1), Y(i) - Y(i - 1)));
    const riga = (d, z, w) => { for (let i = 0; i <= n; i++) { const k = i % n, x = X(k) + N[k][0] * d, y = Y(k) + N[k][1] * d; pos.push(x, y, z(x, y)); uvF.push(x, y); uvW.push(per[i], w); } };
    const q = (x, y) => [(x - b.cx) / (b.w / 2), (y - b.cy) / (b.h / 2)], t = (x, y) => topo(...q(x, y)), g = (x, y) => (verso > 0 ? giuntoF : giuntoD)(q(x, y)[1]) + verso * 0.05;
    const Rz = (x, y) => Math.min(rz, Math.abs(t(x, y) - g(x, y)) * 0.85) - dentro * 0.3;
    const righe = []; let fine = 0;
    // parete, dal giunto (con un piccolo smusso che disegna la fessura) al raccordo
    for (const [d, k] of [[0.55, 0], [0.16, 0], [0, 0.16], [0, 0.3], [0, 0.6], [0, 1]]) { righe.push([d, k]); riga(d + dentro, (x, y) => { const a = g(x, y), c = t(x, y) - verso * (Rz(x, y) + dentro); return k <= 0.3 ? a + verso * (d ? 0 : k === 0.16 ? 0.18 : 0.8) : a + (c - a) * k; }, k * 8); }
    const M = 10; for (let j = 1; j <= M; j++) { const a = j / M * Math.PI / 2, d = rx * (1 - Math.cos(a)); riga(d + dentro, (x, y) => t(x, y) - verso * (dentro + Rz(x, y) * (1 - Math.sin(a))), 8 + a * 4); if (j === 6) fine = righe.length; righe.push([d, 1]); }
    // interno della faccia: si stringe verso il centro
    const base = (righe.length - 1) * (n + 1), J = 22;
    for (let j = 1; j <= J; j++) { const f = 1 - (j / J) ** 0.9; for (let i = 0; i <= n; i++) { const x = b.cx + (pos[(base + i) * 3] - b.cx) * f, y = b.cy + (pos[(base + i) * 3 + 1] - b.cy) * f; pos.push(x, y, t(x, y) - verso * dentro); uvF.push(x, y); uvW.push(0, 0); } righe.push([99, 1]); }
    const ccw = per.length && pts.reduce((s, _, i) => i % 2 ? s : s + X(i / 2) * Y(i / 2 + 1) - X(i / 2 + 1) * Y(i / 2), 0) > 0, gira = (ccw ? 1 : -1) * verso > 0;
    const idx = (r0, r1) => { const o = []; for (let r = r0; r < r1; r++) for (let i = 0; i < n; i++) { const a = r * (n + 1) + i, c = a + n + 1; gira ? o.push(a, a + 1, c, a + 1, c + 1, c) : o.push(a, c, a + 1, a + 1, c, c + 1); } return o; };
    const tutto = new THREE.BufferGeometry(); tutto.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); tutto.setIndex(idx(0, righe.length - 1)); tutto.computeVertexNormals();
    const no = tutto.attributes.normal; for (let r = 0; r < righe.length; r++) { const a = r * (n + 1), c = a + n, v = new THREE.Vector3(no.getX(a) + no.getX(c), no.getY(a) + no.getY(c), no.getZ(a) + no.getZ(c)).normalize(); no.setXYZ(a, v.x, v.y, v.z); no.setXYZ(c, v.x, v.y, v.z); }
    const pezzo = (uv, r0, r1) => { const o = new THREE.BufferGeometry(); o.setAttribute('position', tutto.attributes.position); o.setAttribute('normal', no); o.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); o.setIndex(idx(r0, r1)); return o; };
    return { faccia: pezzo(uvF, fine, righe.length - 1), fianco: pezzo(uvW, 0, fine) };
  }
  // bordo verticale di un foro: striscia che segue la faccia curva
  function bordo(pts, b, topo, su, giu) {
    const n = pts.length / 2, pos = [], ix = [];
    for (let i = 0; i <= n; i++) { const x = pts[2 * (i % n)], y = pts[2 * (i % n) + 1], z = topo((x - b.cx) / (b.w / 2), (y - b.cy) / (b.h / 2)); pos.push(x, y, z - su, x, y, z - giu); if (i < n) { const a = 2 * i; ix.push(a, a + 1, a + 2, a + 2, a + 1, a + 3); } }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(ix); g.computeVertexNormals(); return g;
  }
  // il telefono vero e' simmetrico: si mediano i due lati della scansione, passo costante
  const simmetrico = pts => {
    const b = bbox(pts), N = 360, r = [], m = pts.length / 2;
    for (let k = 0; k < N; k++) { const a = k / N * 2 * Math.PI, dx = Math.cos(a), dy = Math.sin(a); let best = 0; for (let i = 0; i < m; i++) { const j = (i + 1) % m, x1 = pts[2 * i] - b.cx, y1 = pts[2 * i + 1] - b.cy, ex = pts[2 * j] - b.cx - x1, ey = pts[2 * j + 1] - b.cy - y1, D = dx * ey - dy * ex; if (Math.abs(D) < 1e-9) continue; const t = (x1 * ey - y1 * ex) / D, u = (x1 * dy - y1 * dx) / D; if (t > 0 && u >= 0 && u <= 1) best = Math.max(best, t); } r.push(best); }
    const o = []; for (let k = 0; k < N; k++) { const a = k / N * 2 * Math.PI, q = (r[k] + r[(N / 2 - k + N) % N]) / 2; o.push(b.cx + Math.cos(a) * q, b.cy + Math.sin(a) * q); }
    return smooth(o, 260, 2, 2);
  };
  // tiene solo i triangoli di una griglia che cadono dentro il contorno pts
  const inside = (pts, x, y) => { let c = false; for (let i = 0, j = pts.length - 2; i < pts.length; j = i, i += 2) { const xi = pts[i], yi = pts[i + 1], xj = pts[j], yj = pts[j + 1]; if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) c = !c; } return c; };
  const clip = (g, pts) => {
    const p = g.attributes.position, idx = g.index.array, keep = [];
    for (let i = 0; i < idx.length; i += 3) {
      const a = idx[i], b = idx[i + 1], c = idx[i + 2];
      if (inside(pts, (p.getX(a) + p.getX(b) + p.getX(c)) / 3, (p.getY(a) + p.getY(b) + p.getY(c)) / 3)) keep.push(a, b, c);
    }
    g.setIndex(keep); return g;
  };
  const insetPts = (pts, d) => { const b = bbox(pts), sx = (b.w - 2 * d) / b.w, sy = (b.h - 2 * d) / b.h; return pts.map((v, i) => i % 2 ? b.cy + (v - b.cy) * sy : b.cx + (v - b.cx) * sx); };
  // fronte: faccia che scende verso i fianchi e verso le due estremita'
  const frontZ = (nx, ny, z) => { const d = 2.2 * nx ** 6 + 2.2 * sstep(0.68, 1, Math.abs(ny)); return z <= 9 ? z : 9 + (z - 9) * (9 - d) / 9; };
  // pareti laterali della cover: scavate di 3,5 mm lungo i fianchi della tastiera (dal video)
  // giunzione tra le cover (foto laterali del telefono chiuso): nella meta' alta il coperchio forma quasi tutto
  // il fianco (16 mm), dalla tastiera in giu' la cover frontale scende fino a 6 mm dal retro
  const seamZ = (nx, ny) => 6 + 8 * sstep(-0.12, 0.06, ny);
  const backWallZ = (nx, ny, z) => { const b = backZ(nx, ny, z), s = seamZ(nx, ny); return z > 8 ? b + (s - 9) * (z - 8) : b; };
  const wallZ = (nx, ny, z) => {
    const top = frontZ(nx, ny, FACE);
    const base = seamZ(nx, ny);
    return base + (Math.max(9, z) - 9) * (top - base) / 9;
  };
  // griglia con uv = posizione in mm, come le ShapeGeometry su cui sono tarate le texture
  const grid = (b, nx = 100, ny = 240) => {
    const g = new THREE.PlaneGeometry(b.w, b.h, nx, ny).translate(b.cx, b.cy, 0), p = g.attributes.position, uv = g.attributes.uv;
    for (let i = 0; i < p.count; i++) uv.setXY(i, p.getX(i), p.getY(i));
    return g;
  };
  const shift = (pts, dx, dy) => pts.map((v, i) => v + (i % 2 ? dy : dx));
  const grow = (pts, d, P = THREE.Path) => { const b = bbox(pts); return toPath(pts, (b.w + 2 * d) / b.w, (b.h + 2 * d) / b.h, b.cx, b.cy, P); };

  // Pila reale (mm, z dal retro): coperchio 0-9 (pareti e fondo 1), chassis 1-15 con vano batteria
  // 1-7 sul retro e vano PCB 13-15 sul fronte, display 15-17, tappetino 16-17, tasti 17-19, cover 9-18.
  function build(P, V2) {
    for (const k in P) P[k].outline = smooth(P[k].outline);
    const C = P.cover; C.outline = simmetrico(C.outline); const cb = bbox(C.outline);
    const off = (part, dy = 0) => { const b = bbox(part.outline); return [cb.cx - b.cx, cb.cy - b.cy + dy]; };
    const center = (g, part, dy = 0) => { const [x, y] = off(part, dy); g.position.x = x; g.position.y = y; };
    const local = (part, of, dy = 0) => { const [ax, ay] = off(of, dy), [bx, by] = off(part); return shift(of.outline, ax - bx, ay - by); };

    // Coperchio posteriore: scatola profonda 9 mm, pareti e fondo da 1 mm, aperta verso il fronte.
    const back = layer(0, -60, 'Coperchio'), bg = new THREE.Group(); back.add(bg);
    const BP = P.back_cover, bb = cb;
    const gd = guscio(C.outline, cb, dorsoZ, -1, { rx: 4.2, rz: 5 }), gdi = guscio(C.outline, cb, dorsoZ, -1, { rx: 3.6, rz: 4.4, dentro: 1.1 });
    const dt = (n, srgb) => { const t = tex(n, CW, 116.4, true, srgb); return t; };
    const dm = plastica({ map: dt('v2_retro.webp', true), normalMap: dt('v2_retro_n.webp', false), roughnessMap: dt('v2_retro_rm.webp', false), roughness: 1 });
    add(bg, new THREE.Mesh(gd.faccia, dm)); add(bg, new THREE.Mesh(gd.fianco, blue));
    const interno = mat({ color: 0x1d2639, roughness: 0.55, side: THREE.BackSide, envMapIntensity: 0.4 });
    add(bg, new THREE.Mesh(gdi.faccia, interno)); add(bg, new THREE.Mesh(gdi.fianco, interno));
    // labbro interno che chiude la fessura tra le due cover
    { const n = C.outline.length / 2, pos = [], ix = [], q = insetPts(C.outline, 0.75);
      for (let i = 0; i <= n; i++) { const x = q[2 * (i % n)], y = q[2 * (i % n) + 1], z = giuntoD((y - cb.cy) / (cb.h / 2)); pos.push(x, y, z - 1.2, x, y, z + (y < cb.y0 + 6 ? -0.15 : 1)); if (i < n) { const a = 2 * i; ix.push(a, a + 1, a + 2, a + 2, a + 1, a + 3); } }
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(ix); g.computeVertexNormals(); add(bg, new THREE.Mesh(g, mat({ color: 0x151c2e, side: THREE.DoubleSide, envMapIntensity: 0.3 }))); }
    // ganci: due in alto e uno a L in basso, che entrano nella cover frontale
    const hook = (x, y, w, up) => {
      const g = new THREE.Group();
      const a = new THREE.Mesh(new THREE.BoxGeometry(w, 1, 3.2), blue); a.position.z = 9.4; g.add(a);
      const b = new THREE.Mesh(new THREE.BoxGeometry(w, 1.6, 0.9), blue); b.position.set(0, up ? -0.8 : 0.8, 10.6); g.add(b);
      g.position.set(x, y, 0); bg.add(g);
    };
    hook(-9, bb.y1 - 1.6, 4, true); hook(9, bb.y1 - 1.6, 4, true); hook(-15, bb.y0 + 6.5, 2.4, false); hook(15, bb.y0 + 6.5, 2.4, false);
    // dentro il coperchio, misure stimate dalle riprese: ganci laterali, rilievo in alto, molla metallica in basso
    for (const sx of [-1, 1]) for (const y of [15, -5]) {
      const t = new THREE.Mesh(new THREE.BoxGeometry(1.2, 3.5, 2.4), blue);
      t.position.set(sx > 0 ? bb.x1 - 1.6 : bb.x0 + 1.6, bb.cy + y, 7); bg.add(t);
    }
    const boss = new THREE.Mesh(new THREE.BoxGeometry(11, 5, 1.6), blue); boss.position.set(bb.cx, bb.y1 - 11, -0.6); bg.add(boss);
    const steel = mat({ color: 0xc9ccd0, metalness: 0.9, roughness: 0.3 });
    const spring = new THREE.Mesh(new THREE.BoxGeometry(13, 11, 0.4), steel); spring.position.set(bb.cx, bb.y0 + 10, -0.9); bg.add(spring);
    for (const sx of [-1, 1]) { const o = new THREE.Mesh(new THREE.CylinderGeometry(1.6, 1.6, 0.5, 24).rotateX(Math.PI / 2), mat({ color: 0x2a2d33 })); o.position.set(bb.cx + sx * 3.2, bb.y0 + 12, -0.7); bg.add(o); }

    // Batteria BLC-1: 6 mm, appoggiata sul fondo del coperchio dentro il vano dello chassis.
    const bat = layer(-1.3, -40, 'Batteria'), batg = new THREE.Group(); bat.add(batg);
    // corpo crema a spigoli tondi, etichetta dalla scansione sul lato in vista, contatti dorati sul bordo alto
    const BW = 37.4, BH = 52.4, BD = 6, BY = 2.6, bq = new THREE.Shape(), br = 1.2;
    bq.moveTo(-BW / 2 + br, -BH / 2); bq.lineTo(BW / 2 - br, -BH / 2); bq.quadraticCurveTo(BW / 2, -BH / 2, BW / 2, -BH / 2 + br); bq.lineTo(BW / 2, BH / 2 - br); bq.quadraticCurveTo(BW / 2, BH / 2, BW / 2 - br, BH / 2); bq.lineTo(-BW / 2 + br, BH / 2); bq.quadraticCurveTo(-BW / 2, BH / 2, -BW / 2, BH / 2 - br); bq.lineTo(-BW / 2, -BH / 2 + br); bq.quadraticCurveTo(-BW / 2, -BH / 2, -BW / 2 + br, -BH / 2);
    const crema = mat({ color: 0xd9d3c4, roughness: 0.5 }), bgeo = new THREE.ExtrudeGeometry(bq, { depth: BD - 0.8, bevelEnabled: true, bevelThickness: 0.4, bevelSize: 0.4, bevelOffset: -0.4, bevelSegments: 4 }).translate(0, 0, 0.4);
    add(batg, new THREE.Mesh(bgeo, crema));
    // scansione 400 x 628 px: la batteria occupa x 14-368, y 10-520, il resto e' ombra dello scanner
    const bt = tex('battery_back.webp', 1, 1); bt.repeat.set(342 / 400, 498 / 628); bt.offset.set(20 / 400, 1 - 516 / 628);
    const be = new THREE.Mesh(new THREE.PlaneGeometry(BW - 1, BH - 1).rotateY(Math.PI), mat({ map: bt, roughness: 0.5 })); be.position.z = -0.015; add(batg, be);
    const oro = mat({ color: 0xe0b45c, metalness: 0.95, roughness: 0.28, envMapIntensity: 1.1 }), linea = mat({ color: 0x8f8a7e, roughness: 0.8 });
    for (const [x, w] of [[-9.6, 3.6], [-3.6, 2.1], [-1.3, 2.1], [4, 3.6]]) { const o = new THREE.Mesh(new THREE.BoxGeometry(w, 0.12, 3.4), oro); o.position.set(x, BH / 2 + 0.01, BD / 2); batg.add(o); }
    const rosa = new THREE.Mesh(new THREE.BoxGeometry(6, 0.08, 1.8), mat({ color: 0xd8174f, roughness: 0.6 })); rosa.position.set(10.6, BH / 2 + 0.01, BD / 2); batg.add(rosa);
    for (const [w, h, x, y] of [[BW + 0.04, 0.02, 0, 0], [0.02, BH + 0.04, 0, 0]]) { const o = new THREE.Mesh(new THREE.BoxGeometry(w, h ? (w > 1 ? BH + 0.04 : h) : h, 0.09), linea); o.position.set(x, y, BD * 0.66); if (w > 1) batg.add(o); }
    batg.position.set(cb.cx, cb.cy + BY, 0);

    // Chassis bianco 14 mm: anello posteriore col vano batteria, piano centrale, anello frontale col vano PCB.
    const ch = layer(-0.6, -22, 'Chassis'), chg = new THREE.Group(); ch.add(chg);
    const CP = P.chassis, white = mat({ color: 0xc2c4c8, roughness: 0.5 });
    const cpc = bbox(CP.outline), hx = cpc.cx, hy = cpc.cy + BY, hw = BW / 2 + 0.5, hh = BH / 2 + 0.5, batHole = toPath([hx - hw, hy - hh, hx - hw, hy + hh, hx + hw, hy + hh, hx + hw, hy - hh], 1, 1, 0, 0, THREE.Path);
    // le facce degli anelli portano le scansioni dello chassis (uv delle ExtrudeGeometry = posizione in mm)
    const chBack = mat({ map: tex('v2_chassis_back.webp', CP.w, CP.h, true), roughness: 0.6 });
    const chFront = mat({ map: tex('v2_chassis_front.webp', CP.w, CP.h), roughness: 0.6 });
    const rear = toPath(CP.outline); rear.holes.push(batHole);
    add(chg, new THREE.Mesh(new THREE.ExtrudeGeometry(rear, { depth: 6, bevelEnabled: false, curveSegments: 2 }), [chBack, white]));
    const mid = new THREE.Group(); mid.position.z = 6; chg.add(mid);
    slab(mid, CP, 'chassis', 4, 0xc2c4c8, { roughness: 0.6 });
    // il contorno del PCB sfiora quello dello chassis: il vano usa una parete fissa da 0,8 mm
    add(chg, new THREE.Mesh(ring(CP.outline, 0.8, 10, 14, 0), [chFront, white]));
    // linguette laterali dello chassis che si incastrano nelle pareti delle cover
    const cpb = bbox(CP.outline);
    // posizioni stimate dalle riprese del retro dello chassis
    for (const [sx, y] of [[-1, 12], [-1, -8], [1, 20], [1, -15]]) {
      const lug = new THREE.Mesh(new THREE.BoxGeometry(1.2, 4, 2.2), white);
      lug.position.set(sx > 0 ? cpb.x1 + 0.2 : cpb.x0 - 0.2, cpb.cy + y, 8); chg.add(lug);
    }
    center(chg, CP);
    // levette ovali grigie: spuntano dai fianchi del telefono chiuso, si premono per staccare la cover
    const bordoX = y => { let m = 0; for (let i = 0; i < C.outline.length; i += 2) if (Math.abs(C.outline[i + 1] - y) < 1) m = Math.max(m, C.outline[i] - cb.cx); return m; };
    const nero = mat({ color: 0x15161a, roughness: 0.35 });
    for (const sx of [-1, 1]) {
      const R0 = 0.2 * cb.h / 2 - 0.35, yc = cb.cy - 0.35 * cb.h / 2, sh = new THREE.Shape(); sh.moveTo(-R0, 0);
      for (let i = 0; i <= 40; i++) { const t = -1 + i / 20; sh.lineTo(t * R0, 6.25 * Math.sqrt(1 - t * t)); }
      const g = new THREE.ExtrudeGeometry(sh, { depth: 2.4, bevelEnabled: true, bevelThickness: 0.5, bevelSize: 0.35, bevelOffset: -0.35, bevelSegments: 5 }), p = g.attributes.position;
      // (lungo, alto, spessore) -> (y, z, x) seguendo la curva del fianco
      for (let i = 0; i < p.count; i++) { const a = p.getX(i), z = p.getY(i), w = p.getZ(i), y = yc + a; p.setXYZ(i, cb.cx + sx * (bordoX(y) - 3.05 + w), y, z + 5.75 + 0.6); }
      if (sx < 0) { const ix = g.index; if (!ix) { const q = p.array; for (let i = 0; i < q.length; i += 9) for (let k = 0; k < 3; k++) [q[i + 3 + k], q[i + 6 + k]] = [q[i + 6 + k], q[i + 3 + k]]; } }
      g.computeVertexNormals(); add(ch, new THREE.Mesh(g, mat({ color: 0x969ba2, roughness: 0.5 })));
      const f = new THREE.Shape(); f.moveTo(-2.6, -0.8); f.lineTo(-2.6, 0.8); f.lineTo(0.6, 0.8); f.quadraticCurveTo(2.2, 0.5, 2.8, 0); f.quadraticCurveTo(2.2, -0.5, 0.6, -0.8);
      const fi = new THREE.Mesh(new THREE.ShapeGeometry(f, 10), new THREE.MeshStandardMaterial({ color: 0x15161a, roughness: 0.3, side: THREE.DoubleSide })); fi.rotation.set(0, Math.PI / 2, 0); fi.rotation.order = 'YXZ'; fi.rotation.set(0, sx * Math.PI / 2, Math.PI / 2 * 1);
      fi.position.set(cb.cx + sx * (bordoX(yc) - 0.1), yc, 8.9 + 0.6); ch.add(fi);
    }
    // fondo: pannello con presa del caricatore, due contatti dorati e fori di auricolare e microfono
    const pan = new THREE.Group(); pan.position.set(cb.cx, 0, 6.6 + 0.6); ch.add(pan);
    const fondoY = x => { let b = 1e9, y = 0; for (let i = 0; i < C.outline.length; i += 2) { const d = Math.abs(C.outline[i] - cb.cx - x); if (C.outline[i + 1] < cb.cy && d < b) { b = d; y = C.outline[i + 1]; } } return y + 0.7; };
    const pg2 = new THREE.BoxGeometry(37, 3, 7, 60, 1, 1); { const q = pg2.attributes.position; for (let i = 0; i < q.count; i++) q.setY(i, fondoY(q.getX(i)) + (q.getY(i) > 0 ? 3 : 0)); pg2.computeVertexNormals(); }
    add(pan, new THREE.Mesh(pg2, mat({ color: 0xb4b2b0, roughness: 0.55 })));
    if (!auri) {
      const tondo = (x, r, m, y = -0.06) => { const o = new THREE.Mesh(new THREE.CircleGeometry(r, 32).rotateX(Math.PI / 2), m); o.position.set(x, fondoY(x) + y, 0); pan.add(o); };
      const cromo = mat({ color: 0xd2d5d8, metalness: 1, roughness: 0.2, envMapIntensity: 1.2 });
      tondo(-8.6, 1.95, cromo, -0.3); tondo(-8.6, 1.6, nero, -0.33); tondo(-8.6, 0.55, cromo, -0.36); tondo(2.6, 1.4, cromo); tondo(2.6, 1.15, nero, -0.09); tondo(8.8, 0.6, nero, -0.12);
      for (const x of [-4.4, -1.7]) { const o = new THREE.Mesh(new THREE.BoxGeometry(2.1, 0.2, 4.6), oro); o.position.set(x, fondoY(x) + 0.02, 0); pan.add(o); }
    }
    // contatti a molla della SIM in rilievo sul retro dello chassis
    for (const x of [-2.5, 0, 2.5]) for (const y of [-29, -36.6]) { const o = new THREE.Mesh(new THREE.CapsuleGeometry(0.55, 1.5, 4, 10), oro); o.position.set(cb.cx + x + 1, cb.cy + y, 0.05); o.scale.z = 0.55; ch.add(o); }

    // Viti Torx T6 lunghe 7 mm: entrano dal davanti, sotto la tastiera, e stringono telaio del display e scheda sullo chassis.
    const sw = layer(14.6, 22.5, 'Viti Torx');
    const screwMat = mat({ color: 0xb9bcc0, metalness: 1, roughness: 0.27, envMapIntensity: 1.1 });
    const head = new THREE.LatheGeometry([[0, 0], [0.62, 0], [0.62, 0.42], [0.7, 0.5], [1.12, 0.42], [1.35, 0.12], [1.35, -0.25], [0, -0.25]].map(([x, y]) => new THREE.Vector2(x, y - 0.5)), 36).rotateX(Math.PI / 2).translate(0, 0, 0.5);
    const shank = new THREE.CylinderGeometry(0.62, 0.62, 6.1, 20).rotateX(Math.PI / 2);
    // filetto elicoidale vero
    const giri = 13, elica = new THREE.TubeGeometry(new (class extends THREE.Curve { getPoint(t, o = new THREE.Vector3()) { const a = t * giri * 2 * Math.PI; return o.set(Math.cos(a) * 0.68, Math.sin(a) * 0.68, -0.8 - t * 5.3); } })(), giri * 18, 0.1, 5);
    const stella = new THREE.Shape(); for (let i = 0; i <= 72; i++) { const a = i / 72 * 2 * Math.PI, q = 0.56 + 0.1 * Math.cos(6 * a); stella[i ? 'lineTo' : 'moveTo'](Math.cos(a) * q, Math.sin(a) * q); }
    const incavo = new THREE.ShapeGeometry(stella), buio = new THREE.MeshBasicMaterial({ color: 0x0b0b0d });
    for (const [x, y] of [[-16.9, 47.9], [16.9, 47.9], [-18.6, -30.2], [18.6, -30.2], [-13.9, -49.8], [13.9, -49.8]]) {
      const s = new THREE.Group(); s.position.set(cb.cx + x, cb.cy + y, 0.25);
      add(s, new THREE.Mesh(head, screwMat)); const sh = new THREE.Mesh(shank, screwMat); sh.position.z = -3.3; s.add(sh); s.add(new THREE.Mesh(elica, screwMat));
      const st = new THREE.Mesh(incavo, buio); st.position.z = 0.36; s.add(st); sw.add(s); viti.push(s);
    }

    // PCB verde 2 mm, a filo nel vano frontale dello chassis.
    const pcb = layer(11.4, 6, 'Scheda (PCB)'), pg = new THREE.Group(); pcb.add(pg);
    slab(pg, P.pcb, 'pcb', 2, 0x2c4a2e, { roughness: 0.45, metalness: 0.15 });
    if (auri) schedaAuri(pg, P.pcb);
    else {   // schermi in lamiera forata, alti 1,6 mm: portano la loro parte di scansione
      const u = v => v / 415 * P.pcb.w, sm = new THREE.MeshStandardMaterial({ map: tex('v2_pcb_back.webp', P.pcb.w, P.pcb.h, true), color: 0xffffff, metalness: 0.55, roughness: 0.38, envMapIntensity: 1.1, side: THREE.BackSide }), lam = mat({ color: 0x9c9a92, metalness: 0.9, roughness: 0.38, envMapIntensity: 1 });
      for (const q of [[[60, 40], [84, 18], [336, 18], [360, 48], [370, 156], [56, 156]], [[18, 164], [122, 164], [128, 222], [330, 222], [332, 172], [374, 172], [374, 400], [16, 400]], [[16, 412], [366, 412], [364, 700], [338, 730], [40, 726], [18, 700]]]) {
        const f = toPath(q.flatMap(([x, y]) => [P.pcb.w / 2 - u(x), P.pcb.h / 2 - u(y)]));
        const gq = new THREE.ExtrudeGeometry(f, { depth: 1.6, bevelEnabled: false }); gq.translate(0, 0, -1.6); add(pg, new THREE.Mesh(gq, [new THREE.MeshBasicMaterial({ visible: false }), lam]));
        const c = new THREE.Mesh(new THREE.ShapeGeometry(f), sm); c.position.z = -1.62; add(pg, c);
      }
    }
    center(pg, P.pcb);

    // Display 2 mm: telaio UI che lo regge e modulo LCD vivo.
    const ui = layer(13.4, 17, 'Display'), ug = new THREE.Group(); ui.add(ug);
    slab(ug, P.ui_frame, 'ui_frame', 1, 0xe8e8e8, { roughness: 0.55 });
    center(ug, P.ui_frame);
    lcdTex = new THREE.CanvasTexture(lcdCanvas || document.getElementById('lcd'));
    lcdTex.colorSpace = THREE.SRGBColorSpace;
    const lw = CW * 0.6846, lh = CH * 0.2101, lx = -CW / 2 + CW * (0.1524 + 0.6846 / 2), ly = CH / 2 - CH * (0.2601 + 0.2101 / 2);
    // modulo LCD: cornice metallica, vetro col margine verde-grigio attorno ai punti, tutto sotto la finestra della cover
    const metal = mat({ color: 0xc4c8cd, metalness: 0.9, roughness: 0.32, envMapIntensity: 1 }), dark = mat({ color: 0x0c0d0f, roughness: 0.6 });
    const lcdBox = new THREE.Mesh(new THREE.BoxGeometry(lw + 3.4, lh + 3.4, 2), [metal, metal, metal, metal, dark, dark]);
    lcdBox.position.set(lx, ly, 1.6); add(ui, lcdBox);
    const vetro = new THREE.Mesh(new THREE.PlaneGeometry(lw + 1.6, lh + 1.6), new THREE.MeshBasicMaterial({ map: lcdTex }));
    // tutto il margine pesca il pixel d'angolo del display: stesso verde e stessa retroilluminazione, anche nelle copie sul banco
    for (let i = 0; i < 4; i++) vetro.geometry.attributes.uv.setXY(i, 0.003, 0.997);
    vetro.position.set(lx, ly, 2.62); ui.add(vetro);
    const lcd = new THREE.Mesh(new THREE.PlaneGeometry(lw * 0.945, lh * 0.945), new THREE.MeshBasicMaterial({ map: lcdTex }));
    lcd.position.set(lx, ly, 2.68); ui.add(lcd);

    // Tappetino in gomma 1 mm e tasti rialzati di 2 mm che escono di 1 mm dai fori della cover.
    const km = layer(14.4, 28, 'Tastierino');
    // foglio di silicone traslucido con un'ombra attorno ai tasti, e due spalline laterali che lo centrano
    const TK = Object.entries(V2.tasti), cresci = (p, d) => { const n = p.length / 2, o = []; for (let i = 0; i < n; i++) { const a = (i + n - 1) % n, c = (i + 1) % n, x = p[2 * c] - p[2 * a], y = p[2 * c + 1] - p[2 * a + 1], l = Math.hypot(x, y) || 1; o.push(p[2 * i] - y / l * d, p[2 * i + 1] + x / l * d); } return o; };
    const mm = TK.map(([, h]) => bbox(h)).reduce((a, b) => ({ x0: Math.min(a.x0, b.x0), x1: Math.max(a.x1, b.x1), y0: Math.min(a.y0, b.y0), y1: Math.max(a.y1, b.y1) }));
    const mx0 = mm.x0 - 1.6, mx1 = mm.x1 + 1.6, my0 = mm.y0 - 2.4, my1 = mm.y1 + 1, mr = 4, film = new THREE.Shape();
    film.moveTo(mx0 + mr, my0); film.lineTo(mx1 - mr, my0); film.quadraticCurveTo(mx1, my0, mx1, my0 + mr); film.lineTo(mx1, my1 - 14); film.quadraticCurveTo(mx1 - 1, my1 - 2, mx1 - 12, my1);
    film.lineTo(mx0 + 12, my1); film.quadraticCurveTo(mx0 + 1, my1 - 2, mx0, my1 - 14); film.lineTo(mx0, my0 + mr); film.quadraticCurveTo(mx0, my0, mx0 + mr, my0);
    const fw = mx1 - mx0, fh = my1 - my0, fc = document.createElement('canvas'); fc.width = Math.round(fw * 12); fc.height = Math.round(fh * 12);
    { const x = fc.getContext('2d'); x.fillStyle = '#c3cbd4'; x.fillRect(0, 0, fc.width, fc.height); x.filter = 'blur(5px)'; x.fillStyle = '#0b0d11';
      for (const [, h] of TK) { x.beginPath(); for (let i = 0; i < h.length; i += 2) x.lineTo((h[i] - mx0) * 12, (my1 - h[i + 1]) * 12); x.closePath(); x.fill(); x.lineWidth = 14; x.strokeStyle = '#0b0d11'; x.stroke(); } }
    const ft = new THREE.CanvasTexture(fc); ft.colorSpace = THREE.SRGBColorSpace; ft.repeat.set(1 / fw, 1 / fh); ft.offset.set(-mx0 / fw, -my0 / fh); ft.anisotropy = 8;
    const gomma = { roughness: 0.38, transparent: true, opacity: 0.94, clearcoat: 0.3 };
    add(km, new THREE.Mesh(new THREE.ExtrudeGeometry(film, { depth: 0.9, bevelEnabled: false, curveSegments: 8 }), [new THREE.MeshPhysicalMaterial({ map: ft, ...gomma, envMapIntensity: 0.5 }), new THREE.MeshPhysicalMaterial({ color: 0xb9c3cf, ...gomma })]));
    // sotto ogni tasto il pistoncino che schiaccia la cupola del PCB
    const pist = new THREE.CylinderGeometry(1.5, 1.7, 0.8, 24).rotateX(Math.PI / 2), pm = new THREE.MeshPhysicalMaterial({ color: 0xd5dde6, ...gomma });
    const faceTex = tex('v2_fronte.webp', CW, CH);
    const ty = V2.tastiY, kt = tex('v2_tasti.webp', CW, ty[1] - ty[0]); kt.offset.set(0.5, (ty[1] - CH / 2) / (ty[1] - ty[0]));
    // argento perlato: vernice metallizzata sotto un trasparente. Il colore 0xbfc4cb identifica i tasti anche in banco3d.js
    const keyMat = new THREE.MeshPhysicalMaterial({ color: 0xbfc4cb, map: kt, roughness: 0.36, metalness: 0.3, clearcoat: 0.3, clearcoatRoughness: 0.2, envMapIntensity: 0.72 });
    // tasto = anelli dal contorno alla cima: fianco dritto, spalla tonda, cupola che segue la curva della cover
    const tasto = (p, alto, cupola, spalla) => {
      const b = bbox(p), n = p.length / 2, pos = [], uv = [], ix = [], J = 14;
      const zf = (x, y) => fronteZ((x - cb.cx) / (cb.w / 2), (y - cb.cy) / (cb.h / 2)) - 14.4 + alto;
      const riga = (f, z) => { for (let i = 0; i < n; i++) { const x = b.cx + (p[2 * i] - b.cx) * f, y = b.cy + (p[2 * i + 1] - b.cy) * f; pos.push(x, y, z(x, y)); uv.push(x, y); } };
      riga(1.02, () => 0.8); riga(1, (x, y) => zf(x, y) - spalla);
      for (let j = 0; j <= J; j++) { const t = j / J, f = 1 - t; riga(f, (x, y) => zf(x, y) + cupola * (1 - f * f) - spalla * (1 - Math.sqrt(1 - Math.max(0, (f - 0.72) / 0.28) ** 2))); }
      const R = pos.length / 3 / n; for (let r = 0; r < R - 1; r++) for (let i = 0; i < n; i++) { const a = r * n + i, c = r * n + (i + 1) % n; ix.push(a, a + n, c, c, a + n, c + n); }
      if (p.reduce((s, _, i) => i % 2 ? s : s + p[i] * p[(i + 3) % p.length] - p[(i + 2) % p.length] * p[i + 1], 0) > 0) for (let i = 0; i < ix.length; i += 3) [ix[i + 1], ix[i + 2]] = [ix[i + 2], ix[i + 1]];
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(ix); g.computeVertexNormals(); return g;
    };
    for (const [k, h] of TK) {
      const cor = k === 'navi' || k === 'c' || k === 'updown', b = bbox(h);
      keyMeshes.push(add(km, new THREE.Mesh(tasto(h, cor ? 0.25 : 0.35, cor ? 0.35 : 0.75, cor ? 0.45 : 0.6), keyMat)));
      const q = new THREE.Mesh(pist, pm); q.position.set(b.cx, b.cy, -0.35); km.add(q);
    }

    // Cover frontale: scatola da 9 mm con fori dei tasti, finestra LCD e targhetta AurI, tasto Power in alto.
    const front = layer(0, 48, 'Cover frontale');
    const T = 1.1, rmTex = tex('v2_fronte_rm.webp', CW, CH, false, false);
    const gf = guscio(C.outline, cb, fronteZ, 1), gfi = guscio(C.outline, cb, fronteZ, 1, { rx: 3.4, rz: 3.8, dentro: T });
    const faceMat = plastica({ map: faceTex, normalMap: tex('v2_fronte_n.webp', CW, CH, false, false), roughnessMap: rmTex, metalnessMap: rmTex, roughness: 1, metalness: 1, alphaTest: 0.5, alphaToCoverage: true });
    coverFace = add(front, new THREE.Mesh(gf.faccia, faceMat)); add(front, new THREE.Mesh(gf.fianco, blue));
    const dentroM = o => mat({ color: 0x1d2639, roughness: 0.55, side: THREE.BackSide, envMapIntensity: 0.4, ...o });
    const maschera = tex('v2_fronte.webp', CW, CH), internoF = dentroM({ map: maschera, color: 0x8894ad, alphaTest: 0.5, alphaToCoverage: true });
    // dentro la cornice non e' argento: si usa solo la trasparenza dei fori
    internoF.onBeforeCompile = sh => { sh.fragmentShader = sh.fragmentShader.replace('#include <map_fragment>', '#ifdef USE_MAP\n diffuseColor = vec4(vec3(0.013, 0.02, 0.043), texture2D(map, vMapUv).a);\n#endif'); };
    add(front, new THREE.Mesh(gfi.faccia, internoF)); add(front, new THREE.Mesh(gfi.fianco, dentroM()));
    const fessura = new THREE.MeshStandardMaterial({ color: 0x141b2d, roughness: 0.6, side: THREE.DoubleSide, envMapIntensity: 0.4 }), argento = new THREE.MeshStandardMaterial({ color: 0xa9abab, roughness: 0.4, side: THREE.DoubleSide, envMapIntensity: 0.4 });
    for (const [k, h] of Object.entries(V2.fori)) add(front, new THREE.Mesh(bordo(h, cb, fronteZ, 0.02, T), k === 'c' || k === 'updown' ? argento : fessura));
    add(front, new THREE.Mesh(bordo(V2.finestra, cb, fronteZ, 0.02, T + 0.5), fessura));
    // sui fianchi della cover: incavo ovale chiaro e sotto tre feritoie orizzontali (dalle foto laterali)
    const edgeX = y => { let m = 0; for (let i = 0; i < C.outline.length; i += 2) if (Math.abs(C.outline[i + 1] - y) < 2) m = Math.max(m, Math.abs(C.outline[i])); return m; };
    // tre tacche vere sull'ala della cover, accanto ai tasti in basso
    const slotMat = mat({ color: 0x05060a, roughness: 0.9, envMapIntensity: 0.1 });
    for (const sx of [-1, 1]) for (let i = 0; i < 3; i++) {
      const y = cb.cy - (0.63 + i * 0.045) * cb.h / 2, slot = new THREE.Mesh(new THREE.BoxGeometry(0.3, 0.7, 3.7), slotMat);
      slot.position.set(cb.cx + sx * (edgeX(y) - 0.1), y, 7.65); front.add(slot);
    }
    // vetro della finestra: segue la curva della cover, aggiunge solo i riflessi
    const gb = bbox(V2.finestra), vg = grid({ ...gb }, 24, 24);
    const glass = new THREE.Mesh(bend(clip(vg, V2.finestra), cb, (x, y) => fronteZ(x, y) - 0.5), new THREE.MeshPhysicalMaterial({ color: 0x000000, transparent: true, blending: THREE.AdditiveBlending, roughness: 0.06, envMapIntensity: 0.55, depthWrite: false }));
    front.add(glass);
    // Power: ovale di gomma nera montato in testa allo chassis, esce tra le due cover
    power = new THREE.Mesh(new THREE.CapsuleGeometry(2.3, 10, 8, 28).rotateZ(Math.PI / 2).scale(1, 0.62, 1), mat({ color: 0x17181b, roughness: 0.75 }));
    power.position.set(0, cb.y1 - 0.75, 8.6 + 0.6); add(ch, power);
    applyExplode(); costruito = true; tempi.geometria = Math.round(performance.now() - tempi.t0); mostra(); invalidate();
  }

  // ---- Scheda NUOVA di AurI (lato componenti, verso lo chassis): stessa sagoma dell'originale, lato tasti identico.
  // Maschera verde lucida, bordo dorato, piste, vie, serigrafia e componenti veri in scala (mm).
  function schedaAuri(pg, PP) {
    const W = PP.w, H = PP.h, S = 22, cw = Math.round(W * S), ch = Math.round(H * S);
    const cv = document.createElement('canvas'); cv.width = cw; cv.height = ch;
    const c = cv.getContext('2d');
    // mm (vista da davanti) -> pixel della texture del lato dietro (specchiata)
    const X = x => (0.5 - x / W) * cw, Y = y => (0.5 - y / H) * ch, M = v => v * S;
    const gr = c.createLinearGradient(0, 0, cw, ch); gr.addColorStop(0, '#0f5c30'); gr.addColorStop(1, '#0a4826');
    c.fillStyle = gr; c.fillRect(0, 0, cw, ch);
    for (let i = 0; i < 2600; i++) { c.fillStyle = `rgba(255,255,255,${Math.random() * 0.025})`; c.fillRect(Math.random() * cw, Math.random() * ch, 2, 2); }
    // piste di rame sotto la maschera (verde piu' chiaro), ortogonali e a 45 gradi
    const pista = (pts, w = 0.25) => { c.strokeStyle = '#1f8a48'; c.lineWidth = M(w); c.lineJoin = 'round'; c.lineCap = 'round'; c.beginPath(); pts.forEach(([x, y], i) => i ? c.lineTo(X(x), Y(y)) : c.moveTo(X(x), Y(y))); c.stroke(); };
    const via = (x, y) => { c.fillStyle = '#d9b45a'; c.beginPath(); c.arc(X(x), Y(y), M(0.35), 0, 7); c.fill(); c.fillStyle = '#2a2a1a'; c.beginPath(); c.arc(X(x), Y(y), M(0.15), 0, 7); c.fill(); };
    let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    for (let k = 0; k < 46; k++) {
      let x = -16 + rnd() * 32, y = -46 + rnd() * 88; const pts = [[x, y]];
      for (let j = 0; j < 3; j++) { const d = rnd() * 9 + 2, a = Math.floor(rnd() * 8) * Math.PI / 4; x = Math.max(-19, Math.min(19, x + Math.cos(a) * d)); y = Math.max(-50, Math.min(48, y + Math.sin(a) * d)); pts.push([x, y]); }
      pista(pts, 0.18 + rnd() * 0.22); via(...pts[pts.length - 1]); if (k % 3 === 0) via(...pts[0]);
    }
    for (let i = 0; i < 8; i++) pista([[-6 + i * 1.2, 34], [-6 + i * 1.2, 44], [-9 + i * 1.2, 50]], 0.2);
    for (let i = 0; i < 8; i++) pista([[14, 10 - i * 1.3], [4, 10 - i * 1.3], [-2, 4 - i * 1.3], [-2, -30 - i * 0.4]], 0.18);
    // fori di fissaggio dorati, dove passano le viti originali
    for (const [x, y] of [[-17.5, 47], [17.5, 47], [-18, -24], [18, -24], [-15, -50], [15, -50]]) {
      c.fillStyle = '#e2bf62'; c.beginPath(); c.arc(X(x), Y(y), M(2), 0, 7); c.fill();
      c.fillStyle = '#0d0d0d'; c.beginPath(); c.arc(X(x), Y(y), M(1.05), 0, 7); c.fill();
    }
    // serigrafia bianca (scritta a specchio rispetto ai mm: si legge guardando il retro della scheda)
    const silk = (t, x, y, sz = 1.4) => { c.fillStyle = '#f2f2ea'; c.font = `600 ${M(sz)}px system-ui, sans-serif`; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(t, X(x), Y(y)); };
    const sbox = (x, y, w, h) => { c.strokeStyle = '#f2f2ea'; c.lineWidth = M(0.15); c.strokeRect(X(x) - M(w) / 2, Y(y) - M(h) / 2, M(w), M(h)); };
    silk('AurI-3310', 0, -38.5, 3.2); silk('rev A · 2026', 0, -42.3, 1.5);
    sbox(3.5, 30, 18.8, 26.3); silk('U1', 3.5 + 11, 30, 1.3);
    sbox(-9, 4, 14.8, 15.8); silk('J2 microSD', -9, -5.4, 1.2);
    sbox(12, 6, 3.8, 3.8); silk('U2', 12, 9, 1.1); sbox(12, -2, 3.6, 2.4); silk('U3', 12, -4.2, 1.1);
    silk('BZ1', -10, -34, 1.2); silk('M1', 10, -35, 1.2); silk('MK1', -4, -44.2, 1.1); silk('J1 USB-C', 7, -48.5, 1.2);
    // contorno dorato (bordo ENIG) lungo la sagoma vera
    c.strokeStyle = '#e2bf62'; c.lineWidth = M(1.1); c.beginPath();
    for (let i = 0; i < PP.outline.length; i += 2) { const px = X(PP.outline[i]), py = Y(PP.outline[i + 1]); i ? c.lineTo(px, py) : c.moveTo(px, py); }
    c.closePath(); c.stroke();
    const tex2 = new THREE.CanvasTexture(cv); tex2.colorSpace = THREE.SRGBColorSpace; tex2.anisotropy = renderer.capabilities.getMaxAnisotropy();
    tex2.repeat.set(-1 / W, 1 / H); tex2.offset.set(0.5, 0.5);
    const back = pg.children[pg.children.length - 1];
    back.material = new THREE.MeshPhysicalMaterial({ map: tex2, roughness: 0.32, metalness: 0.05, clearcoat: 0.8, clearcoatRoughness: 0.18, envMapIntensity: 0.6, side: THREE.BackSide, polygonOffset: true, polygonOffsetFactor: -2 });

    // ---- componenti sul lato dietro (z negativo: la scheda va da z=0 a z=2) ----
    const comp = new THREE.Group(); pg.add(comp);
    const steel = new THREE.MeshPhysicalMaterial({ color: 0xe4e8ec, metalness: 0.7, roughness: 0.28, envMapIntensity: 2.2, clearcoat: 0.4 });
    const steelS = new THREE.MeshPhysicalMaterial({ color: 0xd0d5da, metalness: 0.65, roughness: 0.4, envMapIntensity: 2 });
    const gold = new THREE.MeshPhysicalMaterial({ color: 0xf0cc70, metalness: 0.75, roughness: 0.28, envMapIntensity: 2 });
    const black = new THREE.MeshPhysicalMaterial({ color: 0x141416, roughness: 0.45, clearcoat: 0.3 });
    const blk2 = new THREE.MeshStandardMaterial({ color: 0x1c1c1f, roughness: 0.7 });
    const info = (o, k) => { o.userData.info = k; return o; };
    const bxm = (w, h, d, m, x, y, z = 0, par = comp) => { const o = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); o.position.set(x, y, z - d / 2 - 0.01); o.castShadow = o.receiveShadow = true; par.add(o); meshes.push(o); return o; };
    const lbl = (txts, w, h, x, y, z, col = '#2b2f33') => {
      const k = 40, cv2 = document.createElement('canvas'); cv2.width = w * k; cv2.height = h * k; const g = cv2.getContext('2d');
      g.fillStyle = col; g.textAlign = 'center'; g.textBaseline = 'middle';
      txts.forEach(([t, sz, dy, wt]) => { g.font = `${wt || 600} ${sz * k}px system-ui, sans-serif`; g.fillText(t, cv2.width / 2, cv2.height / 2 + dy * k); });
      const t = new THREE.CanvasTexture(cv2); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
      const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false }));
      m.rotation.y = Math.PI; m.position.set(x, y, z - 0.03); comp.add(m); return m;
    };
    // ESP32-S3-WROOM-1: basetta con antenna stampata verso il bordo alto, schermatura lucida, piazzole dorate
    const ex = 3.5, ey = 30;
    const mod = info(new THREE.Group(), 'esp'); comp.add(mod);
    bxm(18, 25.5, 0.8, new THREE.MeshPhysicalMaterial({ color: 0x0f3a24, roughness: 0.35, clearcoat: 0.6 }), ex, ey, 0, mod);
    const ant = document.createElement('canvas'); ant.width = 360; ant.height = 120;
    { const g = ant.getContext('2d'); g.fillStyle = '#0f3a24'; g.fillRect(0, 0, 360, 120); g.strokeStyle = '#d9b45a'; g.lineWidth = 9; g.beginPath(); let x = 30; g.moveTo(x, 100); for (let i = 0; i < 6; i++) { g.lineTo(x, 22); x += 24; g.lineTo(x, 22); g.lineTo(x, 100); x += 24; g.lineTo(x, 100); } g.stroke(); }
    const at = new THREE.CanvasTexture(ant); at.colorSpace = THREE.SRGBColorSpace;
    const antM = new THREE.Mesh(new THREE.PlaneGeometry(18, 6), new THREE.MeshStandardMaterial({ map: at, roughness: 0.4 })); antM.rotation.y = Math.PI; antM.position.set(ex, ey + 9.6, -0.83); mod.add(antM);
    bxm(15.8, 17.6, 2.3, steel, ex, ey - 3.2, -0.8, mod);
    lbl([['ESP32-S3-WROOM-1', 1.35, -3.2, 700], ['N8R8', 1.2, -1.2], ['AurI · 8 MB', 1, 1.2, 500]], 15, 15, ex, ey - 3.2, -3.1);
    for (let i = 0; i < 13; i++) for (const sx of [-1, 1]) bxm(0.9, 0.7, 0.3, gold, ex + sx * 9.1, ey - 11.5 + i * 1.27, 0, mod);
    // slot microSD a molla: lamiera con nervature e scritta stampata
    const sd = info(new THREE.Group(), 'sd'); comp.add(sd);
    bxm(14, 15, 1.8, steelS, -9, 4, 0, sd);
    for (let i = 0; i < 3; i++) bxm(10, 0.6, 0.12, steel, -9, i * 3, -1.8, sd);
    bxm(11, 2.5, 1.5, blk2, -9, -4.6, 0, sd);
    lbl([['PUSH', 1.2, 0, 700]], 8, 2.5, -9, 9, -1.95, '#555b62');
    // MAX98357A (QFN 3x3) con piedini, LDO SOT-23-5, condensatori grossi
    const amp = info(new THREE.Group(), 'amp'); comp.add(amp);
    bxm(3, 3, 0.8, black, 12, 6, 0, amp);
    for (let i = 0; i < 4; i++) for (const s2 of [-1, 1]) { bxm(0.3, 0.5, 0.2, steel, 12 + s2 * 1.6, 4.8 + i * 0.8, 0, amp); bxm(0.5, 0.3, 0.2, steel, 10.8 + i * 0.8, 6 + s2 * 1.6, 0, amp); }
    const ldo = info(new THREE.Group(), 'ldo'); comp.add(ldo);
    bxm(2.9, 1.6, 1.1, black, 12, -2, 0, ldo);
    for (let i = 0; i < 3; i++) bxm(0.4, 0.7, 0.25, steel, 11 + i * 0.95, -3.1, 0, ldo);
    for (let i = 0; i < 2; i++) bxm(0.4, 0.7, 0.25, steel, 11.5 + i * 1.9, -0.9, 0, ldo);
    const cerB = new THREE.MeshStandardMaterial({ color: 0xc9a46a, roughness: 0.55 });
    for (const [x, y] of [[15.5, -2], [15.5, 2], [8.5, -6]]) { bxm(2, 1.25, 1.2, cerB, x, y, 0); bxm(0.35, 1.25, 1.22, steel, x - 0.85, y, 0); bxm(0.35, 1.25, 1.22, steel, x + 0.85, y, 0); }
    // passivi 0402: ceramici beige e resistenze nere, con terminali stagnati
    const cer = new THREE.MeshStandardMaterial({ color: 0xb08a5c, roughness: 0.6 });
    let sd2 = 3; const r2 = () => (sd2 = (sd2 * 48271) % 2147483647) / 2147483647;
    for (let i = 0; i < 60; i++) {
      const x = -16 + r2() * 32, y = -40 + r2() * 72, rot = r2() > 0.5, m = r2() > 0.45 ? cer : black;
      if (Math.abs(x - ex) < 10.5 && y > 16) continue;
      if (x < -1 && x > -17 && y > -5 && y < 13) continue;
      if (Math.hypot(x + 10, y + 26) < 7.5 || Math.hypot(x - 10, y + 28) < 6) continue;
      const g = new THREE.Group(); g.position.set(x, y, 0); if (rot) g.rotation.z = Math.PI / 2; comp.add(g);
      bxm(0.6, 0.5, 0.35, m, 0, 0, 0, g); bxm(0.2, 0.5, 0.36, steel, -0.4, 0, 0, g); bxm(0.2, 0.5, 0.36, steel, 0.4, 0, 0, g);
    }
    // cicalino e motorino ORIGINALI riusati
    const buzz = info(new THREE.Group(), 'buzz'); comp.add(buzz);
    const bz = new THREE.Mesh(new THREE.CylinderGeometry(6.5, 6.5, 3, 48).rotateX(Math.PI / 2), black); bz.position.set(-10, -26, -1.5); buzz.add(bz); meshes.push(bz);
    const bzh = new THREE.Mesh(new THREE.CircleGeometry(1.2, 24), new THREE.MeshBasicMaterial({ color: 0x050505 })); bzh.rotation.y = Math.PI; bzh.position.set(-10, -26, -3.02); buzz.add(bzh);
    const vib = info(new THREE.Group(), 'vibra'); comp.add(vib);
    const vb = new THREE.Mesh(new THREE.CylinderGeometry(5, 5, 2.7, 48).rotateX(Math.PI / 2), steel); vb.position.set(10, -28, -1.35); vib.add(vb); meshes.push(vb);
    lbl([['VIBRA', 1.2, 0, 700]], 7, 2, 10, -28, -2.72, '#6a7078');
    // microfono MEMS: coperchio metallico col foro, vicino al foro del microfono in basso
    const mic = info(new THREE.Group(), 'mic'); comp.add(mic);
    bxm(4.72, 3.76, 1, steel, -4, -47, 0, mic);
    const mh = new THREE.Mesh(new THREE.CircleGeometry(0.4, 20), new THREE.MeshBasicMaterial({ color: 0x050505 })); mh.rotation.y = Math.PI; mh.position.set(-4, -47, -1.04); mic.add(mh);
    // USB-C sul bordo basso, bocca verso il basso (dove c'era la presa del caricatore)
    const usb = info(new THREE.Group(), 'usb'); comp.add(usb);
    const rr = new THREE.Shape(), uw = 8.94, uh = 3.26, ur = 1.6;
    rr.moveTo(-uw / 2 + ur, -uh / 2); rr.lineTo(uw / 2 - ur, -uh / 2); rr.absarc(uw / 2 - ur, 0, ur, -Math.PI / 2, Math.PI / 2); rr.lineTo(-uw / 2 + ur, uh / 2); rr.absarc(-uw / 2 + ur, 0, ur, Math.PI / 2, Math.PI * 1.5);
    const ugeo = new THREE.ExtrudeGeometry(rr, { depth: 7.35, bevelEnabled: false, curveSegments: 16 }); ugeo.rotateX(Math.PI / 2);
    const yb = bbox(PP.outline).y0;
    const um = new THREE.Mesh(ugeo, steel); um.position.set(0, yb + 6.6, -uh / 2 - 0.05); usb.add(um); meshes.push(um);
    const mouth = new THREE.Mesh(new THREE.PlaneGeometry(uw - 0.7, uh - 0.6), new THREE.MeshBasicMaterial({ color: 0x0a0a0a })); mouth.rotation.x = Math.PI / 2; mouth.position.set(0, yb - 0.76, -uh / 2 - 0.05); usb.add(mouth);
    const tongue = new THREE.Mesh(new THREE.BoxGeometry(6.6, 3, 0.7), black); tongue.position.set(0, yb + 0.9, -uh / 2 - 0.05); usb.add(tongue);
  }

  // Base: piatto girevole da still-life, feltro scuro e ghiera d'alluminio, con l'ombra di contatto sotto il telefono.
  const base = new THREE.Group(); let ombra;
  if (conBase) {
    const Y = -CH / 2 + 0.3, felt = document.createElement('canvas'); felt.width = felt.height = 1024;
    { const x = felt.getContext('2d'); x.fillStyle = '#3b4048'; x.fillRect(0, 0, 1024, 1024); const im = x.getImageData(0, 0, 1024, 1024), a = im.data; for (let i = 0; i < a.length; i += 4) { const n = (Math.random() - 0.5) * 26; a[i] += n; a[i + 1] += n; a[i + 2] += n; } x.putImageData(im, 0, 0);
      x.globalAlpha = 0.1; for (let i = 0; i < 9000; i++) { const X = Math.random() * 1024, Z = Math.random() * 1024, t = Math.random() * 7; x.strokeStyle = i % 2 ? '#8b929c' : '#0c0e12'; x.beginPath(); x.moveTo(X, Z); x.quadraticCurveTo(X + 6 * Math.cos(t), Z + 6 * Math.sin(t), X + 11 * Math.cos(t + 0.8), Z + 11 * Math.sin(t + 0.8)); x.stroke(); } }
    const ft = new THREE.CanvasTexture(felt); ft.colorSpace = THREE.SRGBColorSpace; ft.anisotropy = 8;
    const piano = new THREE.Mesh(new THREE.CircleGeometry(84, 128).rotateX(-Math.PI / 2), new THREE.MeshStandardMaterial({ map: ft, bumpMap: ft, bumpScale: 0.6, roughness: 0.96, envMapIntensity: 0.55, transparent: true })); piano.position.y = Y; piano.receiveShadow = true; base.add(piano);
    const pr = [[84, -0.3], [84.2, 0.5], [84.8, 0.8], [87.2, 0.8], [88, 0.3], [88.2, -0.4], [88.2, -5], [87.6, -5.8], [70, -6]].map(([a, b]) => new THREE.Vector2(a, b));
    const ghiera = new THREE.Mesh(new THREE.LatheGeometry(pr.reverse(), 160), new THREE.MeshStandardMaterial({ color: 0x9da2a8, metalness: 1, roughness: 0.3, envMapIntensity: 0.9, transparent: true, side: THREE.DoubleSide })); ghiera.position.y = Y; ghiera.castShadow = ghiera.receiveShadow = true; base.add(ghiera);
    const oc = document.createElement('canvas'); oc.width = 256; oc.height = 256; { const x = oc.getContext('2d'); x.filter = 'blur(16px)'; x.fillStyle = '#000'; x.beginPath(); x.roundRect(52, 60, 152, 136, 40); x.fill(); x.filter = 'blur(5px)'; x.globalAlpha = 0.75; x.beginPath(); x.roundRect(70, 82, 116, 92, 30); x.fill(); }
    ombra = new THREE.Mesh(new THREE.PlaneGeometry(72, 38).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(oc), transparent: true, depthWrite: false })); ombra.position.set(0, Y + 0.05, 7); base.add(ombra);
    scene.add(base);
  }
  // guardando da sotto la base svanisce, cosi' non copre il telefono
  function sfumaBase() {
    if (!conBase) return;
    const d = camera.position.clone().sub(controls.target).normalize().y, a = Math.min(1, Math.max(0, (d + 0.16) / 0.12));
    base.visible = a > 0.01; for (const m of base.children) m.material.opacity = m === ombra ? !telefono.visible ? 0 : a * (1 - 0.75 * Math.min(1, explode * 4)) : a;
  }

  // Smontaggio nell'ordine vero. Ogni pezzo ha il suo tempo [inizio, fine] dentro lo 0-1 del cursore:
  // il coperchio scorre verso il basso e si apre, esce la batteria; poi cover, tastierino, viti che si svitano, display, scheda, chassis.
  const TEMPI = { 'Coperchio': [0, 0.34], 'Batteria': [0.18, 0.5], 'Cover frontale': [0.3, 0.66], 'Tastierino': [0.42, 0.76], 'Viti Torx': [0.52, 0.86], 'Display': [0.64, 0.93], 'Scheda (PCB)': [0.74, 1], 'Chassis': [0.5, 0.9] };
  const quanto = (g, e) => { const [a, b] = TEMPI[g.userData.name] || [0, 1]; return sstep(a, b, e); };
  const posa = (g, e, v = new THREE.Vector3()) => {
    const t = quanto(g, e), n = g.userData.name; v.set(0, 0, g.userData.z + g.userData.spread * t);
    if (n === 'Coperchio') { v.z = g.userData.z + g.userData.spread * sstep(0.22, 1, t); v.y = -9 * sstep(0, 0.3, t) * (1 - sstep(0.55, 1, t)); }
    if (n === 'Batteria') v.y = -5 * Math.sin(Math.PI * Math.min(1, t * 1.15)) * (t < 0.87 ? 1 : 0);
    return v;
  };

  // posizione = livello nella pila + smontaggio + spostamento a mano del singolo pezzo
  const applyExplode = () => { renderer.shadowMap.needsUpdate = true; for (const g of layers) posa(g, explode, g.position).add(g.userData.off); const giro = quanto({ userData: { name: 'Viti Torx' } }, explode) * Math.PI * 14; for (const s of viti) s.rotation.z = giro; };

  // Il canvas riempie lo stage, centrato come #phone: a Smonta 0 la faccia frontale coincide col box 2D.
  const phoneEl = document.getElementById('phone'), stageEl = document.getElementById('stage');
  let placed = false;
  function resize() {
    let r, s;
    if (phoneEl && stageEl && !lcdCanvas) { r = phoneEl.getBoundingClientRect(); s = stageEl.getBoundingClientRect(); }
    else {   // nel banco: il telefono riempie l'80% dello spazio del contenitore
      s = container.getBoundingClientRect();
      r = { width: 1, height: Math.min(s.height * (s.width < 600 ? 0.66 : 0.78), s.width * (s.width < 600 ? 0.62 : 0.8) * CH / CW) };
    }
    if (!r.width || !s.width) return;
    const w = s.width, h = s.height;
    renderer.setSize(w, h);
    composer.setPixelRatio(renderer.getPixelRatio());
    composer.setSize(w, h);
    camera.aspect = w / h;
    // distanza perche' CH mm sul piano z=FACE valgano r.height px
    dist = (h * CH / r.height) / 2 / Math.tan(FOV * Math.PI / 360) + FACE - TARGET.z;
    camera.updateProjectionMatrix();
    if (!placed) { camera.position.set(0, 0, TARGET.z + dist); camera.up.set(0, 1, 0); placed = true; }
    else camera.position.sub(TARGET).setLength(dist).add(TARGET);
    controls.minDistance = dist * 0.15; controls.maxDistance = dist * 5;
    invalidate();
  }
  addEventListener('resize', resize);
  new ResizeObserver(resize).observe(lcdCanvas || !stageEl ? container : stageEl);
  controls.addEventListener('change', invalidate);

  function loop(now) {
    requestAnimationFrame(loop);
    if (!visible) return;
    if (anim) {
      const t = Math.min(1, (now - anim.t0) / (anim.k !== 1 ? 1300 : 650)), e = t * t * (3 - 2 * t);
      camera.quaternion.slerpQuaternions(anim.q0, anim.q1, e);
      camera.position.set(0, 0, 1).applyQuaternion(camera.quaternion).multiplyScalar(dist * (anim.k0 + (anim.k - anim.k0) * e)).add(TARGET);
      camera.up.set(0, 1, 0).applyQuaternion(camera.quaternion);
      if (t === 1) { anim = null; controls.enabled = true; controls.update(); }
      needs = true;
    } else if (controls.update()) needs = true;
    if (physics(now)) needs = true;
    if (homing.size) {
      for (const [g, h] of homing) {
        const t = Math.min(1, (now - h.t0) / 550), e = 1 - (1 - t) ** 3;
        g.userData.off.copy(h.off).multiplyScalar(1 - e);
        g.quaternion.slerpQuaternions(h.q, Q0, e);
        if (t === 1) homing.delete(g);
      }
      applyExplode(); needs = true;
    }
    // il pezzo preso si solleva leggermente: unico segnale visivo, niente riquadri
    for (const g of layers) {
      const want = grab && grab.g === g && grab.mode === 'move' ? 1.04 : 1;
      if (Math.abs(g.scale.x - want) > 1e-3) { g.scale.setScalar(g.scale.x + (want - g.scale.x) * 0.25); needs = true; }
    }
    if (explode !== explodeTarget) {
      { const d = explodeTarget - explode, p = Math.max(0.0004, Math.min(0.05, (now - (ultimo || now)) / 1000) / 2.6); explode = Math.abs(d) <= p ? explodeTarget : explode + Math.sign(d) * p; }
      applyExplode(); needs = true;
    }
    if (lcdTex && now - lastLcd > 66) { lastLcd = now; lcdTex.needsUpdate = true; needs = true; }
    if (needs && ultimo) adatta(now - ultimo);
    ultimo = now;
    if (needs) { needs = false; sfumaBase(); composer.render(); drawMap(); }
  }
  requestAnimationFrame(loop);

  // direzione della camera e vettore "su" per ogni vista
  const VIEWS = { fronte: [[0, 0, 1], [0, 1, 0]], retro: [[0, 0, -1], [0, 1, 0]], destra: [[1, 0, 0], [0, 1, 0]], sinistra: [[-1, 0, 0], [0, 1, 0]], alto: [[0, 1, 0], [0, 0, -1]], sotto: [[0, -1, 0], [0, 0, 1]], tre4: [[0.62, 0.32, 0.72], [0, 1, 0]], dietro34: [[-0.55, 0.3, -0.78], [0, 1, 0]] };
  // smontando da davanti (o da dietro) i pezzi si coprono: la vista gira di tre quarti e arretra quanto basta
  VIEWS.smontato = [[0.8, 0.34, 0.5], [0, 1, 0]]; VIEWS.smontatoR = [[0.8, 0.3, -0.5], [0, 1, 0]];
  function smonta(v) {
    const prima = explodeTarget; explodeTarget = v;
    const d = camera.position.clone().sub(controls.target).normalize();
    if (v > 0.45 && prima <= 0.45 && Math.abs(d.z) > 0.72) view(d.z > 0 ? 'smontato' : 'smontatoR', Math.max(1.15, 1.32 / Math.max(0.3, camera.aspect) * 0.76));
    else if (v < 0.05 && prima >= 0.05 && camera.position.distanceTo(controls.target) > dist * 1.05) view('tre4');
    invalidate();
  }
  function view(name, k = 1) {
    const [dir, up] = VIEWS[name];
    const m = new THREE.Matrix4().lookAt(new THREE.Vector3(...dir), new THREE.Vector3(), new THREE.Vector3(...up));
    controls.target.copy(TARGET);
    controls.enabled = false;
    anim = { t0: performance.now(), k0: camera.position.distanceTo(controls.target) / dist, k, q0: camera.quaternion.clone(), q1: new THREE.Quaternion().setFromRotationMatrix(m) };
  }

  const ray = new THREE.Raycaster(), ptr = new THREE.Vector2();
  let downKey = null;
  const pick = e => {
    const r = renderer.domElement.getBoundingClientRect();
    ptr.set((e.clientX - r.left) / r.width * 2 - 1, -(e.clientY - r.top) / r.height * 2 + 1);
    ray.setFromCamera(ptr, camera);
    const hit = ray.intersectObjects(meshes, false)[0];
    if (!hit) return null;
    if (hit.object === power) return 'power';
    if (hit.object === coverFace || keyMeshes.includes(hit.object)) {
      const p = hit.object.worldToLocal(hit.point.clone());
      return keyAt((p.x / CW + 0.5) * 853, (0.5 - p.y / CH) * 1999);
    }
    return null;
  };

  // --- Mappa dall'alto (piano x-z): dove sono i pezzi e, in rosso, la zona inquadrata. Tocca un pezzo per centrarlo.
  const MAPC = { 'Coperchio': '#4a5a86', 'Batteria': '#222', 'Chassis': '#c9ccd2', 'Viti Torx': '#999', 'Scheda (PCB)': '#2f7d3a', 'Display': '#9fe06a', 'Tastierino': '#9fc6ee', 'Cover frontale': '#6f86c4' };
  const map = document.createElement('canvas');
  map.width = map.height = 132 * 2;
  Object.assign(map.style, { position: 'absolute', right: '12px', top: '12px', width: '132px', height: '132px', borderRadius: '12px', background: 'rgba(12,15,22,.78)', border: '1px solid rgba(255,255,255,.12)', touchAction: 'none', zIndex: 3 });
  container.appendChild(map);
  if (noMap) map.style.display = 'none';
  const mctx = map.getContext('2d');
  let mapView = null;
  const tmpBox = new THREE.Box3();
  function drawMap() {
    if (noMap || !layers.length) return;
    const boxes2 = layers.filter(g => g.visible).map(g => ({ g, b: tmpBox.setFromObject(g).clone() }));
    let x0 = Infinity, x1 = -Infinity, z0 = Infinity, z1 = -Infinity;
    for (const { b } of boxes2) { x0 = Math.min(x0, b.min.x); x1 = Math.max(x1, b.max.x); z0 = Math.min(z0, b.min.z); z1 = Math.max(z1, b.max.z); }
    const t = controls.target;
    // zona inquadrata (in mm): larghezza visibile alla distanza del centro, orientata come la camera
    const dd = camera.position.distanceTo(t), vh = 2 * dd * Math.tan(camera.fov * Math.PI / 360), vw = vh * camera.aspect;
    const right = new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion); right.y = 0;
    const fwd = camera.getWorldDirection(new THREE.Vector3()); fwd.y = 0;
    if (right.lengthSq() < 1e-6) right.set(1, 0, 0);
    right.normalize(); if (fwd.lengthSq() < 1e-6) fwd.set(0, 0, -1); fwd.normalize();
    const hw = vw / 2, hd = Math.min(vh, vw) / 2;
    const vcw = [[-hw, -hd], [hw, -hd], [hw, hd], [-hw, hd]].map(([a, b]) => [t.x + right.x * a + fwd.x * b, t.z + right.z * a + fwd.z * b]);
    for (const [x, z] of vcw) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); z0 = Math.min(z0, z); z1 = Math.max(z1, z); }
    const W2 = map.width, pad = 16, sc = (W2 - 2 * pad) / Math.max(x1 - x0, z1 - z0, 120);
    const cx = (x0 + x1) / 2, cz = (z0 + z1) / 2;
    const P = (x, z) => [W2 / 2 + (x - cx) * sc, W2 / 2 + (z - cz) * sc];
    mapView = { P, sc, cx, cz, boxes2 };
    mctx.clearRect(0, 0, W2, W2);
    mctx.strokeStyle = 'rgba(255,255,255,.06)'; mctx.lineWidth = 1;
    for (let i = 1; i < 6; i++) { const v = i * W2 / 6; mctx.beginPath(); mctx.moveTo(v, 0); mctx.lineTo(v, W2); mctx.moveTo(0, v); mctx.lineTo(W2, v); mctx.stroke(); }
    for (const { g, b } of boxes2) {
      const [ax, az] = P(b.min.x, b.min.z), [bx, bz] = P(b.max.x, b.max.z);
      mctx.fillStyle = MAPC[g.userData.name] || '#888';
      mctx.globalAlpha = 0.9; mctx.fillRect(ax, az, Math.max(2, bx - ax), Math.max(2, bz - az)); mctx.globalAlpha = 1;
    }
    const corners = vcw.map(([x, z]) => P(x, z));
    mctx.strokeStyle = '#ff4d4d'; mctx.lineWidth = 3; mctx.beginPath();
    corners.forEach(([x, y], i) => i ? mctx.lineTo(x, y) : mctx.moveTo(x, y)); mctx.closePath(); mctx.stroke();
    const [ccx, ccz] = P(camera.position.x, camera.position.z);
    mctx.fillStyle = '#ff4d4d'; mctx.beginPath(); mctx.arc(Math.max(6, Math.min(W2 - 6, ccx)), Math.max(6, Math.min(W2 - 6, ccz)), 5, 0, 7); mctx.fill();
    mctx.fillStyle = 'rgba(230,232,235,.6)'; mctx.font = '18px system-ui'; mctx.fillText('mappa', 10, W2 - 10);
  }
  map.addEventListener('pointerdown', e => {
    e.stopPropagation(); e.preventDefault();
    if (!mapView) return;
    const r = map.getBoundingClientRect(), mx = (e.clientX - r.left) / r.width * map.width, mz = (e.clientY - r.top) / r.height * map.height;
    let best = null, bd = Infinity;
    for (const { g, b } of mapView.boxes2) {
      const c = b.getCenter(new THREE.Vector3()), [px, pz] = mapView.P(c.x, c.z), dd = Math.hypot(px - mx, pz - mz);
      if (dd < bd) { bd = dd; best = c; }
    }
    if (best) {
      // sposta la vista sul pezzo piu' vicino al tocco, mantenendo l'orientamento
      const off = camera.position.clone().sub(controls.target);
      controls.target.copy(best); camera.position.copy(best).add(off);
      controls.update(); invalidate();
      window.auriTrack?.('3d/mappa');
    }
  });
  // Interazione a gesti (skill threejs-interaction: un solo set di pointer event per mouse e dita).
  // Trascina lo sfondo = gira la vista; tieni premuto un pezzo = lo stacchi e lo sposti;
  // trascina un pezzo gia' staccato = lo ruoti; doppio tocco su un pezzo = torna a posto;
  // doppio tocco sullo sfondo = smonta / ricomponi tutto.
  const partOf = o => { while (o && !layers.includes(o)) o = o.parent; return o; };
  const setPtr = e => { const r = renderer.domElement.getBoundingClientRect(); ptr.set((e.clientX - r.left) / r.width * 2 - 1, -(e.clientY - r.top) / r.height * 2 + 1); ray.setFromCamera(ptr, camera); };
  const hitPart = e => {
    setPtr(e);
    for (const h of ray.intersectObjects(meshes, false)) { const g = partOf(h.object); if (g && g.visible) return { g, point: h.point, obj: h.object }; }
    return null;
  };
  const Q0 = new THREE.Quaternion();
  const displaced = g => g.userData.off.lengthSq() > 0.01 || !g.quaternion.equals(Q0);
  const keysLive = () => explode < 0.01 && !layers.some(displaced);
  const homing = new Map(); // pezzo -> {t0, off, q}
  const sendHome = g => (g.userData.vel.set(0, 0, 0), homing.set(g, { t0: performance.now(), off: g.userData.off.clone(), q: g.quaternion.clone() }));

  // --- Fisica degli urti -------------------------------------------------------------------
  // Ogni pezzo ha massa m e velocita' v (mm/s). Urto lungo l'asse di minima compenetrazione dei
  // box: conservazione della quantita' di moto con coefficiente di restituzione e,
  //   v1' = (m1 v1 + m2 v2 + m2 e (v2 - v1)) / (m1 + m2),  v2' = (m1 v1 + m2 v2 + m1 e (v1 - v2)) / (m1 + m2)
  // Il pezzo tenuto in mano ha massa infinita: v2' = v1 + e (v1 - v2). Attrito viscoso: v *= exp(-k dt).
  // Le coppie che si compenetrano gia' a riposo (pezzi incastrati) si ignorano finche' non si separano.
  const E = 0.35, K = 3.2, VMIN = 2, STEP = 0.8;
  const boxes = []; // creati al primo uso: i pezzi arrivano dopo, quando il modello e' caricato
  // Box di ogni pezzo nella sua posa di riposo (senza spostamenti ne' rotazioni): due pezzi che a
  // riposo si compenetrano sono incastrati per costruzione (es. PCB nel vano dello chassis) e non si urtano.
  const localBox = new Map();
  const restBox = g => {
    if (!localBox.has(g)) {
      const p = g.position.clone(), q = g.quaternion.clone(), sc = g.scale.clone();
      g.position.set(0, 0, 0); g.quaternion.identity(); g.scale.setScalar(1); g.updateMatrixWorld(true);
      localBox.set(g, new THREE.Box3().setFromObject(g).expandByScalar(-0.3));
      g.position.copy(p); g.quaternion.copy(q); g.scale.copy(sc); g.updateMatrixWorld(true);
    }
    return localBox.get(g).clone().translate(posa(g, explode));
  };
  const nested = (A, B) => restBox(A).intersectsBox(restBox(B));
  let lastPhys = 0;
  const resetPairs = () => {};
  let unsettled = false;
  // risolutore iterativo: ripete finche' nessuna coppia si compenetra (o 10 giri), cosi' le catene A->B->C si chiudono
  function collide(held) {
    for (let it = 0; it < 10; it++) if (!collideOnce(held)) { unsettled = false; return; }
    unsettled = true;
  }
  function collideOnce(held) {
    let hit = false;
    applyExplode();
    layers.forEach((g, i) => (boxes[i] ||= new THREE.Box3()).setFromObject(g));
    for (let i = 0; i < layers.length; i++) for (let j = i + 1; j < layers.length; j++) {
      const A = layers[i], B = layers[j];
      if (!A.visible || !B.visible || homing.has(A) || homing.has(B)) continue;
      const a = boxes[i], b = boxes[j];
      if (!a.intersectsBox(b) || nested(A, B)) continue;
      // asse e profondita' di compenetrazione minima
      const ov = [Math.min(a.max.x, b.max.x) - Math.max(a.min.x, b.min.x),
                  Math.min(a.max.y, b.max.y) - Math.max(a.min.y, b.min.y),
                  Math.min(a.max.z, b.max.z) - Math.max(a.min.z, b.min.z)];
      const ax = ov.indexOf(Math.min(...ov)), depth = ov[ax];
      if (depth < 0.05) continue;
      hit = true;
      const ca = a.getCenter(new THREE.Vector3()), cb = b.getCenter(new THREE.Vector3());
      const n = new THREE.Vector3().setComponent(ax, Math.sign(cb.getComponent(ax) - ca.getComponent(ax)) || 1);
      const ua = A.userData, ub = B.userData;
      const kinA = A === held, kinB = B === held;
      const ma = kinA ? Infinity : ua.mass, mb = kinB ? Infinity : ub.mass;
      // separazione proporzionale alle masse inverse
      const ia = kinA ? 0 : 1 / ma, ib = kinB ? 0 : 1 / mb;
      ua.off.addScaledVector(n, -depth * ia / (ia + ib));
      ub.off.addScaledVector(n, depth * ib / (ia + ib));
      const va = ua.vel.dot(n), vb = ub.vel.dot(n);
      if (va - vb <= 0) continue; // si stanno gia' allontanando
      let na, nb;
      if (kinA) { na = va; nb = va + E * (va - vb); }
      else if (kinB) { nb = vb; na = vb + E * (vb - va); }
      else { na = (ma * va + mb * vb + mb * E * (vb - va)) / (ma + mb); nb = (ma * va + mb * vb + ma * E * (va - vb)) / (ma + mb); }
      if (!kinA) ua.vel.addScaledVector(n, na - va);
      if (!kinB) ub.vel.addScaledVector(n, nb - vb);
      if (navigator.vibrate && Math.abs(na - va) + Math.abs(nb - vb) > 120) navigator.vibrate(8);
    }
    applyExplode();
    return hit;
  }
  function physics(now) {
    const dt = Math.min(0.05, (now - (lastPhys || now)) / 1000);
    lastPhys = now;
    const held = grab && grab.mode === 'move' ? grab.g : null;
    // mano ferma: il pezzo tenuto non spinge e non verra' lanciato
    if (held && now - grab.lt > 80) held.userData.vel.set(0, 0, 0);
    const moving = layers.some(g => g.userData.vel.lengthSq() > VMIN * VMIN) || held;
    if (!moving && unsettled) { collide(null); applyExplode(); return true; }
    if (!moving || !dt) return false;
    // passi da massimo STEP mm, cosi' un pezzo veloce non attraversa quelli sottili (effetto tunnel)
    let vmax = 0;
    for (const g of layers) if (g !== held) vmax = Math.max(vmax, g.userData.vel.length());
    const n = Math.min(40, Math.max(1, Math.ceil(vmax * dt / STEP)));
    for (let k = 0; k < n; k++) {
      for (const g of layers) {
        if (g === held || homing.has(g)) continue;
        g.userData.off.addScaledVector(g.userData.vel, dt / n);
      }
      collide(held);
    }
    for (const g of layers) {
      const v = g.userData.vel;
      if (g === held) continue;
      v.multiplyScalar(Math.exp(-K * dt));
      if (v.lengthSq() < VMIN * VMIN) v.set(0, 0, 0);
    }
    applyExplode();
    return true;
  }
  function reassemble() { controls.target.copy(TARGET); resetPairs(); for (const g of layers) if (displaced(g)) sendHome(g); smonta(0); }
  let grab = null, lastTap = { t: 0, g: undefined }, idleTimer = 0;
  const plane = new THREE.Plane(), hitP = new THREE.Vector3();
  const pause = () => { controls.autoRotate = false; clearTimeout(idleTimer); idleTimer = setTimeout(() => { controls.autoRotate = true; }, 9000); };
  controls.addEventListener('start', pause);

  function startMove(gr) {
    gr.mode = 'move';
    controls.enabled = false;
    plane.setFromNormalAndCoplanarPoint(camera.getWorldDirection(new THREE.Vector3()), gr.point);
    gr.last = gr.point.clone();
    gr.lt = performance.now();
    gr.g.userData.vel.set(0, 0, 0);
    homing.delete(gr.g);
    if (navigator.vibrate) navigator.vibrate(12);
    window.auriTrack?.('3d/stacca/' + gr.g.userData.name);
    invalidate();
  }

  renderer.domElement.addEventListener('pointerdown', e => {
    pause();
    if (!e.isPrimary) { if (grab) { clearTimeout(grab.timer); grab = null; controls.enabled = true; } return; }
    if (keysLive()) {
      const k = pick(e);
      if (k) {
        e.stopImmediatePropagation(); e.preventDefault();
        controls.enabled = false; downKey = k;
        renderer.domElement.setPointerCapture(e.pointerId);
        if (k === 'power') power.position.y -= 0.6;
        invalidate(); press(k);
        return;
      }
    }
    const h = hitPart(e);
    grab = { x: e.clientX, y: e.clientY, t: performance.now(), g: h && h.g, point: h && h.point, obj: h && h.obj, mode: null, moved: false };
    if (!h) return;
    const free = explode > 0.01 || displaced(h.g);
    if (free) {
      // pezzo staccato: il trascinamento gira il pezzo, non la vista
      e.stopImmediatePropagation();
      renderer.domElement.setPointerCapture(e.pointerId);
      grab.freeze = true;
    }
    const gr = grab;
    gr.timer = setTimeout(() => { if (grab === gr && !gr.moved) startMove(gr); }, 320);
  }, { capture: true });

  const end = e => {
    if (downKey) {
      release(downKey); if (downKey === 'power') power.position.y += 0.6;
      downKey = null; controls.enabled = true; invalidate();
      return;
    }
    if (!grab) return;
    clearTimeout(grab.timer);
    const g = grab.g, wasTap = !grab.moved && !grab.mode && performance.now() - grab.t < 300;
    if (wasTap && g && onPick) { let o = grab.obj; while (o && !o.userData.info && o !== g) o = o.parent; onPick(g.userData.name, o && o.userData.info); }
    controls.enabled = true;
    grab = null;
    if (!wasTap) return;
    const now = performance.now();
    if (now - lastTap.t < 320 && lastTap.g === (g || null)) {
      if (g && displaced(g)) sendHome(g);
      else if (layers.some(displaced) || explode > 0.01) { reassemble(); window.auriTrack?.('3d/ricomponi'); }
      else { resetPairs(); smonta(1); window.auriTrack?.('3d/smonta'); }
      lastTap = { t: 0, g: undefined };
    } else lastTap = { t: now, g: g || null };
    invalidate();
  };
  renderer.domElement.addEventListener('pointerup', end);
  renderer.domElement.addEventListener('pointercancel', end);
  renderer.domElement.addEventListener('pointermove', e => {
    if (downKey || !grab || !e.isPrimary) return;
    const dx = e.clientX - grab.x, dy = e.clientY - grab.y;
    if (!grab.mode && Math.hypot(dx, dy) > 6) {
      grab.moved = true;
      clearTimeout(grab.timer);
      if (grab.freeze) { grab.mode = 'rotate'; controls.enabled = false; homing.delete(grab.g); window.auriTrack?.('3d/ruota/' + grab.g.userData.name); }
    }
    if (grab.mode === 'move') {
      setPtr(e);
      if (ray.ray.intersectPlane(plane, hitP)) {
        const d = hitP.clone().sub(grab.last), t = performance.now(), dt = Math.max(8, t - grab.lt) / 1000;
        // velocita' della mano (media mobile): serve agli urti e al lancio quando si lascia il pezzo
        grab.g.userData.vel.lerp(d.clone().divideScalar(dt), 0.5);
        grab.lt = t;
        const n = Math.min(60, Math.max(1, Math.ceil(d.length() / STEP)));
        for (let k = 0; k < n; k++) { grab.g.userData.off.addScaledVector(d, 1 / n); collide(grab.g); }
        grab.last.copy(hitP); applyExplode(); invalidate();
      }
    } else if (grab.mode === 'rotate') {
      const up = new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion), right = new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion);
      grab.g.rotateOnWorldAxis(up, dx * 0.012);
      grab.g.rotateOnWorldAxis(right, dy * 0.012);
      grab.x = e.clientX; grab.y = e.clientY;
      // anche girando un pezzo, se urta gli altri li sposta
      collide(grab.g);
      invalidate();
    }
  });
  renderer.domElement.addEventListener('pointerover', e => { if (e.pointerType === 'mouse') renderer.domElement.style.cursor = 'grab'; });

  return {
    show(on) { visible = on; if (on) { resize(); invalidate(); } },
    view,
    setExplode(v) { resetPairs(); smonta(v); },
    get explodeTarget() { return explodeTarget; },
    // per i test: posizione sullo schermo del centro di un pezzo, distanza e centro della camera
    where(name) {
      const g = layers.find(l => l.userData.name === name); if (!g) return null;
      const c = new THREE.Box3().setFromObject(g).getCenter(new THREE.Vector3()).project(camera);
      const r = renderer.domElement.getBoundingClientRect();
      return { x: r.left + (c.x + 1) / 2 * r.width, y: r.top + (1 - c.y) / 2 * r.height };
    },
    camera: () => ({ dist: camera.position.distanceTo(controls.target), target: controls.target.toArray().map(v => +v.toFixed(2)), pos: camera.position.toArray().map(v => +v.toFixed(1)) }),
    displacedNames: () => layers.filter(displaced).map(g => g.userData.name),
    // per i test: coppie di pezzi non incastrati che si compenetrano oltre 0,5 mm
    penetrations() {
      layers.forEach((g, i) => (boxes[i] ||= new THREE.Box3()).setFromObject(g));
      const out = [];
      for (let i = 0; i < layers.length; i++) for (let j = i + 1; j < layers.length; j++) {
        const a = boxes[i], b = boxes[j];
        if (!layers[i].visible || !layers[j].visible || nested(layers[i], layers[j]) || !a.intersectsBox(b)) continue;
        const d = Math.min(Math.min(a.max.x, b.max.x) - Math.max(a.min.x, b.min.x), Math.min(a.max.y, b.max.y) - Math.max(a.min.y, b.min.y), Math.min(a.max.z, b.max.z) - Math.max(a.min.z, b.min.z));
        if (d > 0.5) out.push(layers[i].userData.name + ' / ' + layers[j].userData.name + ' ' + d.toFixed(1));
      }
      return out;
    },
    reassemble,
    setVisible(name, on) { const g = layers.find(l => l.userData.name === name); if (g) { g.visible = on; invalidate(); } },
    // copia di un pezzo (stesse geometrie, materiali e texture, LCD vivo compreso) da mettere in un'altra scena
    parte(name) { const g = layers.find(l => l.userData.name === name); if (!g) return null; const c = g.clone(true); c.position.set(0, 0, 0); c.visible = true; return c; },
    invalidate, tempi, falliti,
    // per i test: scena ferma da una direzione, senza aspettare il ciclo
    foto(dir, e = 0, zoom = 1, su = [0, 1, 0], c = [0, 0, 0]) {
      controls.autoRotate = false; explode = explodeTarget = e; applyExplode();
      const t = TARGET.clone().add(new THREE.Vector3(...c)); camera.up.set(...su); camera.position.set(...dir).normalize().multiplyScalar(dist / zoom).add(t); camera.lookAt(t);
      if (lcdTex) lcdTex.needsUpdate = true; sfumaBase();
      composer.render(); return renderer.domElement.toDataURL('image/jpeg', 0.92);
    },
    get loading() { return !telefono.visible; },
    ready,
  };
}
