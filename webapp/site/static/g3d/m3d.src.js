// 3D Slides — tahrirlash oynasida 3D modelni PowerPoint'dagidek chizish (three.js).
//
// Qiymatlar PPTX ning o'zidan keladi (services/pptx_model_edit.py → slide_models): kamera (+Z dan markazga,
// `fov` ko'rish burchagi, kvadrat ramka), `am3d:trans` (meterPerModelUnit → preTrans → scale → rot → postTrans,
// burilish X → Y → Z tartibida — services/med3d/camera.py dagi bilan bir xil). Shuning uchun saytda ko'ringan holat
// PowerPoint'da ochilgandagi bilan bir xil bo'ladi. Saqlashda shu holatning rasmi (PNG) ham olinadi — u 3D
// ko'rsatmaydigan dasturlar uchun zaxira rasm bo'ladi.
//
// Yig'ish (bitta fayl, three.js ichida):
//   npx esbuild webapp/site/static/g3d/m3d.src.js --bundle --format=esm --minify --outfile=webapp/site/static/g3d/m3d.js
import {
  WebGLRenderer, Scene, PerspectiveCamera, Group, AmbientLight, DirectionalLight, HemisphereLight,
  SRGBColorSpace, MathUtils, PMREMGenerator,
} from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

const cache = new Map();
const loader = new GLTFLoader();

export function load(url) {
  if (!cache.has(url)) {
    cache.set(url, new Promise((ok, bad) => loader.load(url, (g) => ok(g.scene), undefined, bad)));
    cache.get(url).catch(() => cache.delete(url));
  }
  return cache.get(url);
}

function lights(scene) {
  // PowerPoint'ning odatiy uch nuqtali yorug'ligiga yaqin: iliq asosiy (o'ng-tepa-old), sovuq to'ldiruvchi, kontur.
  scene.add(new AmbientLight(0xffffff, 0.75));
  scene.add(new HemisphereLight(0xffffff, 0x8a8f9c, 0.55));
  const key = new DirectionalLight(0xfff1dc, 2.1); key.position.set(0.61, 1.97, 0.45 + 1.2); scene.add(key);
  const fill = new DirectionalLight(0xdbe6ff, 0.9); fill.position.set(-1.05, 1.42, 1.6); scene.add(fill);
  const rim = new DirectionalLight(0xffffff, 0.7); rim.position.set(-1.05, 1.61, -0.97); scene.add(rim);
}

// host — ramka (kvadrat div), m — slide_models dagi bitta model (url, rot, camera, mpu, pre, post, scale).
// opts.fill — ko'rish sahifasi (/p/...): canvas ramkani CSS bilan to'ldiradi, chizish o'lchami faqat resize(px) da
// o'zgaradi — Morph paytida ramka har kadrda kattalashsa ham WebGL bufer qayta yaratilmaydi.
export async function view(host, m, opts = {}) {
  const renderer = new WebGLRenderer({ alpha: true, antialias: true, preserveDrawingBuffer: true });
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = SRGBColorSpace;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  if (opts.fill) Object.assign(renderer.domElement.style, { width: '100%', height: '100%', display: 'block' });
  host.appendChild(renderer.domElement);
  const scene = new Scene();
  lights(scene);
  const camera = new PerspectiveCamera(45, 1, 0.01, 1000);
  camera.up.set(0, 1, 0);
  const outer = new Group();               // burilish va postTrans
  const mid = new Group();                 // am3d:scale
  const inner = new Group();               // meterPerModelUnit va preTrans
  function place(p) {
    const cam = p.camera || { x: 0, y: 0, z: 2, fov: 45 };
    camera.fov = cam.fov || 45;
    camera.position.set(cam.x || 0, cam.y || 0, cam.z || 2);
    camera.lookAt(0, 0, 0);
    camera.updateProjectionMatrix();
    outer.position.set(...(p.post || [0, 0, 0]));
    mid.scale.set(...(p.scale || [1, 1, 1]));
    inner.position.set(...(p.pre || [0, 0, 0]));
    inner.scale.setScalar(p.mpu || 1);
  }
  place(m);
  outer.add(mid); mid.add(inner); scene.add(outer);
  const model = (await load(m.url)).clone(true);
  // Muhit aksi faqat metall materiallarga: usiz metall modellar (dvigatel, asboblar) WebGL'da qop-qora chiqardi, saqlashda
  // esa shu qora holatning rasmi zaxira rasm bo'lib qolardi. Metall bo'lmagan modellar ilgarigidek (PowerPoint'ga yaqin).
  // Aks teksturasi faqat metall bo'lsa yasaladi — u qimmat (har oynada alohida), ko'rish sahifasida Morph oldidan kutiladi.
  const isMetal = (mat) => mat && ((mat.metalness || 0) > 0.3 || mat.metalnessMap);
  let hasMetal = false;
  model.traverse((node) => {
    [].concat(node.material || []).forEach((mat) => { if (isMetal(mat)) hasMetal = true; });
  });
  let env = null;
  if (hasMetal) {
    const pmrem = new PMREMGenerator(renderer);
    env = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    pmrem.dispose();
  }
  // Material keshdagi model bilan umumiy, muhit teksturasi esa shu oynaning WebGL kontekstiga tegishli — nusxasiga beriladi.
  const metal = (mat) => {
    if (!isMetal(mat)) return mat;
    const own = mat.clone();
    own.envMap = env;
    own.envMapIntensity = 0.8;
    return own;
  };
  model.traverse((node) => {
    if (Array.isArray(node.material)) node.material = node.material.map(metal);
    else if (node.material) node.material = metal(node.material);
  });
  inner.add(model);

  let size = 0, want = 0;
  function fit() {
    const px = Math.max(16, Math.round(opts.fill ? (want || host.clientWidth) : host.clientWidth));
    if (px !== size) { size = px; renderer.setSize(px, px, !opts.fill); }
  }
  function resize(px) { want = Math.round(px); fit(); renderer.render(scene, camera); }
  function draw() { fit(); renderer.render(scene, camera); }
  function turn(rot) {
    outer.rotation.set(MathUtils.degToRad(rot[0]), MathUtils.degToRad(rot[1]), MathUtils.degToRad(rot[2]), 'XYZ');
  }
  function setRot(rot) { turn(rot); draw(); }
  // Morph: kamera, masshtab, siljish va burilish birdaniga (oraliq qiymatlar ko'rish sahifasida hisoblanadi).
  function setPose(p) { place(p); turn(p.rot || [0, 0, 0]); draw(); }
  function snapshot(px) {
    // Zaxira rasm: o'sha holat, shaffof fon, kvadrat px×px.
    const keep = size, ratio = renderer.getPixelRatio();
    renderer.setPixelRatio(1);
    renderer.setSize(px, px, false);
    renderer.render(scene, camera);
    return new Promise((ok) => renderer.domElement.toBlob((b) => {
      renderer.setPixelRatio(ratio); size = 0; fit(); if (keep) draw();
      ok(b);
    }, 'image/png'));
  }
  function dispose() {
    if (env) env.dispose();
    renderer.dispose();
    if (opts.fill) renderer.forceContextLoss();          // brauzer bir vaqtda ~16 ta WebGL oynasiga ruxsat beradi
    renderer.domElement.remove();
  }
  setRot(m.rot || [0, 0, 0]);
  return { setRot, setPose, resize, draw, snapshot, dispose };
}
