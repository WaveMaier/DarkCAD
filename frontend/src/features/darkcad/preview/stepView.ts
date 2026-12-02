import occtimportjs, { type Occt, type OcctMesh } from "occt-import-js";
import wasmUrl from "occt-import-js/dist/occt-import-js.wasm?url";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

// The 3D preview of the template: OpenCascade reads the STEP file in the browser, three.js
// shows it, to turn and to zoom. Both libraries lie in the app; nothing is loaded from the
// internet. The picture is drawn when something changes, not in a running loop.

const BODY = 0xc9d3cf;
const EDGES = 0x1a2124;
// From where the model is looked at first: from the front right, a little from above.
const VIEW_FROM = new THREE.Vector3(1, -1.2, 0.9).normalize();

let occt: Promise<Occt> | null = null;
const reader = () => (occt ??= occtimportjs({ locateFile: () => wasmUrl }));

function modelOf(meshes: OcctMesh[]): THREE.Group {
  const model = new THREE.Group();
  for (const mesh of meshes) {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(mesh.attributes.position.array, 3));
    if (mesh.index) geometry.setIndex(mesh.index.array);
    if (mesh.attributes.normal) geometry.setAttribute("normal", new THREE.Float32BufferAttribute(mesh.attributes.normal.array, 3));
    else geometry.computeVertexNormals();
    const color = mesh.color ? new THREE.Color(...mesh.color) : new THREE.Color(BODY);
    const surface = new THREE.MeshStandardMaterial({ color, metalness: 0.1, roughness: 0.65, side: THREE.DoubleSide });
    model.add(new THREE.Mesh(geometry, surface));
    model.add(new THREE.LineSegments(new THREE.EdgesGeometry(geometry, 25), new THREE.LineBasicMaterial({ color: EDGES })));
  }
  return model;
}

/** Shows a STEP file in `host`. Resolves to what ends the view and frees its memory. */
export async function showStep(content: ArrayBuffer, host: HTMLElement): Promise<() => void> {
  const read = (await reader()).ReadStepFile(new Uint8Array(content), null);
  if (!read.success || read.meshes.length === 0) throw new Error("STEP-Datei nicht lesbar");
  const model = modelOf(read.meshes);
  const scene = new THREE.Scene();
  scene.add(model, new THREE.HemisphereLight(0xffffff, 0x445055, 1.6));
  const box = new THREE.Box3().setFromObject(model);
  const centre = box.getCenter(new THREE.Vector3());
  const radius = Math.max(box.getSize(new THREE.Vector3()).length() / 2, 1e-3);
  const camera = new THREE.PerspectiveCamera(35, 1, radius / 100, radius * 100);
  camera.up.set(0, 0, 1);
  camera.position.copy(centre).addScaledVector(VIEW_FROM, radius * 3);
  camera.add(new THREE.DirectionalLight(0xffffff, 1.4));
  scene.add(camera);
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(window.devicePixelRatio);
  host.appendChild(renderer.domElement);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.copy(centre);
  const draw = () => renderer.render(scene, camera);
  controls.addEventListener("change", draw);
  // Until the user turns or zooms, the whole model fits the window in width and height.
  let moved = false;
  controls.addEventListener("start", () => {
    moved = true;
  });
  const fit = () => {
    const width = host.clientWidth;
    const height = Math.max(host.clientHeight, 1);
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    if (!moved) {
      const vertical = THREE.MathUtils.degToRad(camera.fov) / 2;
      const horizontal = Math.atan(Math.tan(vertical) * camera.aspect);
      camera.position.copy(centre).addScaledVector(VIEW_FROM, radius / Math.sin(Math.min(vertical, horizontal)));
    }
    controls.update();
    draw();
  };
  const resized = new ResizeObserver(fit);
  resized.observe(host);
  fit();
  return () => {
    resized.disconnect();
    controls.dispose();
    renderer.dispose();
    renderer.domElement.remove();
  };
}
