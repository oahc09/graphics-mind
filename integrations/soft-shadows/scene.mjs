import * as T from './three.module.js';

const width = 1280, height = 720, size = 1024;
const modes = {
  hard: {search: 0, filter: 1},
  pcf: {search: 0, filter: 16},
  pcss: {search: 16, filter: 32},
};

// The orthographic light gives a linear depth difference over 29 world units.
function ground(texture, lightCamera, {search, filter}) {
  return new T.ShaderMaterial({
    uniforms: {
      mapDepth: {value: texture},
      lightSpace: {value: new T.Matrix4().multiplyMatrices(
        lightCamera.projectionMatrix, lightCamera.matrixWorldInverse)},
    },
    defines: {SEARCH: search, FILTER: filter, SIZE: size},
    vertexShader: `
      uniform mat4 lightSpace;
      varying vec3 shadow;
      void main() {
        vec4 world = modelMatrix * vec4(position, 1.);
        shadow = 0.5 + 0.5 * (lightSpace * world).xyz;
        gl_Position = projectionMatrix * viewMatrix * world;
      }`,
    fragmentShader: `
      uniform sampler2D mapDepth;
      varying vec3 shadow;
      vec2 disk(int i, int n) {
        float a = float(i) * 2.39996323;
        return vec2(cos(a), sin(a)) * sqrt((float(i) + .5) / float(n));
      }
      float visibility() {
        float z = shadow.z - .0006;
        #if FILTER == 1
          return step(z, texture2D(mapDepth, shadow.xy).r);
        #else
          float radius = 4.;
          #if SEARCH > 0
            float count = 0., sum = 0.;
            for (int i = 0; i < SEARCH; ++i) {
              float d = texture2D(mapDepth, shadow.xy + disk(i, SEARCH) * (18. / float(SIZE))).r;
              if (d < z) { count += 1.; sum += d; }
            }
            if (count == 0.) return 1.;
            radius = clamp((z - sum / count) * 29. * .065 * float(SIZE) / 14., 1., 18.);
          #endif
          float v = 0.;
          for (int i = 0; i < FILTER; ++i) {
            v += step(z, texture2D(mapDepth, shadow.xy + disk(i, FILTER) * radius / float(SIZE)).r);
          }
          return v / float(FILTER);
        #endif
      }
      void main() {
        gl_FragColor = vec4(mix(vec3(.11,.16,.22), vec3(.78,.74,.64), visibility()), 1.);
        #include <colorspace_fragment>
      }`,
  });
}

export function measure() {
  const renderer = new T.WebGLRenderer({antialias: false, powerPreference: 'high-performance'});
  renderer.setSize(width, height);
  const gl = renderer.getContext();
  const ext = gl.getExtension('WEBGL_debug_renderer_info');
  const gpu = ext && gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
  if (!gpu || /swiftshader|llvmpipe|software|WARP/i.test(gpu)) throw Error('Hardware GPU required: ' + gpu);
  const scene = new T.Scene();
  scene.background = new T.Color(0xbed1db);
  const camera = new T.PerspectiveCamera(42, width / height, .1, 50);
  camera.position.set(5, 5, 7);
  camera.lookAt(0, .85, 0);
  const sun = new T.DirectionalLight(0xffefd6, 3);
  sun.position.set(-6, 10, -4);
  scene.add(sun, new T.HemisphereLight(0xddeaff, 0xb5aec0, 1.2));
  const light = new T.OrthographicCamera(-7, 7, 7, -7, 1, 30);
  light.position.copy(sun.position);
  light.lookAt(0, 0, 0);
  light.updateMatrixWorld();
  const target = new T.WebGLRenderTarget(size, size, {
    depthTexture: new T.DepthTexture(size, size, T.UnsignedIntType),
  });
  const depth = new T.MeshDepthMaterial();
  const box = new T.BoxGeometry();
  const stone = new T.MeshStandardMaterial({color: 0x39667c});
  const wood = new T.MeshStandardMaterial({color: 0xcd6937});
  function beam(material, x, y, z, w, h, d) {
    const mesh = new T.Mesh(box, material);
    mesh.position.set(x, y, z);
    mesh.scale.set(w, h, d);
    scene.add(mesh);
  }
  for (const x of [-2.4, .6]) for (const z of [-1.8, .6]) {
    beam(stone, x, 1.2, z, .25, 2.4, .25);
  }
  for (const z of [-1.8, .6]) beam(stone, -.9, 2.48, z, 3.6, .16, .25);
  for (let i = 0; i < 8; i++) beam(wood, -2.65 + .5 * i, 2.64, -.6, .2, .16, 3.4);
  for (let i = 0; i < 5; i++) beam(wood, -2 + i, .3, 2, .6, .6, .6);
  const materials = Object.values(modes).map(mode => ground(target.depthTexture, light, mode));
  const floor = new T.Mesh(new T.PlaneGeometry(12, 10), materials[0]);
  floor.rotation.x = -Math.PI / 2;
  scene.add(floor);
  const names = Object.keys(modes);
  const timings = Object.fromEntries(names.map(name => [name, []]));
  const pixel = new Uint8Array(4);
  const images = {};
  const warmup = 18, samples = 120;
  const frame = i => {
    floor.visible = false;
    scene.overrideMaterial = depth;
    renderer.setRenderTarget(target);
    renderer.render(scene, light);
    floor.visible = true;
    floor.material = materials[i];
    scene.overrideMaterial = null;
    renderer.setRenderTarget(null);
    renderer.render(scene, camera);
    gl.readPixels(width >> 1, height >> 1, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
  };
  try {
    for (let round = -warmup; round < samples; round++) {
      for (let j = 0; j < names.length; j++) {
        const i = (round + warmup + j) % names.length;
        const start = performance.now();
        frame(i);
        const elapsed = performance.now() - start;
        if (gl.isContextLost() || gl.getError() !== gl.NO_ERROR) throw Error('WebGL frame failed');
        if (round >= 0) timings[names[i]].push(elapsed);
      }
    }
    for (const [i, name] of names.entries()) {
      frame(i);
      images[name] = renderer.domElement.toDataURL().split(',')[1];
    }
    return {engine: 'Three.js r' + T.REVISION, gpu, api: gl.getParameter(gl.VERSION),
      width, height, shadowSize: size, modes, warmup, samples, timings, images};
  } finally {
    [floor.geometry, ...materials, target, depth, box, stone, wood, renderer].forEach(x => x.dispose());
  }
}
