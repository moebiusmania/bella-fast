import * as THREE from 'three';

/** Runs a fragment shader over a whole render target. */
const triangle = new THREE.BufferGeometry();
triangle.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, -1, 0, 3, -1, 0, -1, 3, 0]), 3));
const camera = new THREE.Camera();
const scene = new THREE.Scene();
const mesh = new THREE.Mesh(triangle);
mesh.frustumCulled = false;
scene.add(mesh);

export class Pass {
  readonly material: THREE.ShaderMaterial;

  constructor(uniforms: Record<string, THREE.IUniform>, fragment: string, set: Partial<THREE.ShaderMaterialParameters> = {}) {
    this.material = new THREE.ShaderMaterial({
      uniforms,
      vertexShader: 'varying vec2 at; void main() { at = position.xy * 0.5 + 0.5; gl_Position = vec4(position.xy, 0.0, 1.0); }',
      fragmentShader: `varying vec2 at;\n${fragment}`,
      depthTest: false,
      depthWrite: false,
      ...set,
    });
  }

  render(renderer: THREE.WebGLRenderer, target: THREE.WebGLRenderTarget | null) {
    mesh.material = this.material;
    renderer.setRenderTarget(target);
    renderer.render(scene, camera);
  }
}
