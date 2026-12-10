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
export async function view(host, m) {
  const renderer = new WebGLRenderer({ alpha: true, antialias: true, preserveDrawingBuffer: true });
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = SRGBColorSpace;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  host.appendChild(renderer.domElement);
  const scene = new Scene();
  lights(scene);
  // Muhit aksi faqat metall materiallarga: usiz metall modellar (dvigatel, asboblar) WebGL'da qop-qora chiqardi, saqlashda
  // esa shu qora holatning rasmi zaxira rasm bo'lib qolardi. Metall bo'lmagan modellar ilgarigidek (PowerPoint'ga yaqin).
  const pmrem = new PMREMGenerator(renderer);
  const env = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  pmrem.dispose();
  const cam = m.camera || { x: 0, y: 0, z: 2, fov: 45 };
  const camera = new PerspectiveCamera(cam.fov || 45, 1, 0.01, 1000);
  camera.position.set(cam.x || 0, cam.y || 0, cam.z || 2);
  camera.up.set(0, 1, 0);
  camera.lookAt(0, 0, 0);
  const outer = new Group();               // burilish va postTrans
  const mid = new Group();                 // am3d:scale
  const inner = new Group();               // meterPerModelUnit va preTrans
  outer.position.set(...(m.post || [0, 0, 0]));
  mid.scale.set(...(m.scale || [1, 1, 1]));
  inner.position.set(...(m.pre || [0, 0, 0]));
  inner.scale.setScalar(m.mpu || 1);
  outer.add(mid); mid.add(inner); scene.add(outer);
  const model = (await load(m.url)).clone(true);
  // Material keshdagi model bilan umumiy, muhit teksturasi esa shu oynaning WebGL kontekstiga tegishli — nusxasiga beriladi.
  const metal = (mat) => {
    if (!mat || !((mat.metalness || 0) > 0.3 || mat.metalnessMap)) return mat;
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

  let size = 0;
  function fit() {
    const px = Math.max(16, Math.round(host.clientWidth));
    if (px !== size) { size = px; renderer.setSize(px, px, true); }
  }
  function draw() { fit(); renderer.render(scene, camera); }
  function setRot(rot) {
    outer.rotation.set(MathUtils.degToRad(rot[0]), MathUtils.degToRad(rot[1]), MathUtils.degToRad(rot[2]), 'XYZ');
    draw();
  }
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
    env.dispose();
    renderer.dispose();
    renderer.domElement.remove();
  }
  setRot(m.rot || [0, 0, 0]);
  return { setRot, draw, snapshot, dispose };
}
