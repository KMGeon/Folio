"use client";

import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";

import type { StarCloud } from "@/lib/landing/decor";

import "./three-console";

/** World size of a star of size 1. */
const STAR_SIZE = 1.0;

const vertexShader = /* glsl */ `
  uniform float uTime;
  uniform float uScale;
  uniform float uPixelRatio;
  uniform float uSize;
  attribute vec3 aColor;
  attribute float aSize;
  varying vec3 vColor;
  varying float vAlpha;

  float hash(float n) { return fract(sin(n * 12.9898) * 43758.5453); }

  void main() {
    float id = float(gl_VertexID);
    float phase = hash(id) * 6.2831853;
    vec3 p = position + 0.16 * vec3(
      sin(uTime * 0.37 + phase),
      sin(uTime * 0.29 + phase * 1.7),
      cos(uTime * 0.33 + phase * 2.3)
    );
    vec4 mv = modelViewMatrix * vec4(p, 1.0);
    float size = aSize * uSize;
    float twinkle = 0.82 + 0.18 * sin(uTime * 1.1 + phase * 3.0);
    vColor = aColor;
    vAlpha = twinkle;
    float depth = max(-mv.z, 0.001);
    float px = size * uScale / depth;
    // Stars smaller than ~2px keep their size and fade instead, so far
    // stars stay soft rather than flickering.
    vAlpha *= clamp(px / 2.5, 0.35, 1.0);
    gl_PointSize = clamp(px, 2.0, 72.0) * uPixelRatio;
    gl_Position = projectionMatrix * mv;
  }
`;

const fragmentShader = /* glsl */ `
  varying vec3 vColor;
  varying float vAlpha;

  void main() {
    float d = length(gl_PointCoord - 0.5) * 2.0;
    if (d > 1.0) discard;
    float core = smoothstep(0.32, 0.0, d);
    float glow = pow(1.0 - d, 2.6);
    float a = (glow * 0.85 + core * 0.75) * vAlpha;
    gl_FragColor = vec4(mix(vColor, vec3(1.0), core * 0.55), a);
  }
`;

/** Pixels per world unit at distance 1, for a perspective camera. */
function focalLength(camera: THREE.Camera, height: number): number {
  const fov = (camera as THREE.PerspectiveCamera).fov ?? 50;
  return height / (2 * Math.tan(THREE.MathUtils.degToRad(fov) / 2));
}

/** Per-frame values, written without allocating (three.js objects are mutable by design). */
function setFrameUniforms(points: THREE.Points | null, time: number, scale: number, dpr: number) {
  const uniforms = (points?.material as THREE.ShaderMaterial | undefined)?.uniforms;
  if (!uniforms) return;
  uniforms.uTime.value = time;
  uniforms.uScale.value = scale;
  uniforms.uPixelRatio.value = dpr;
}

/**
 * Every star in one `THREE.Points` draw call, with a soft glow and a slow
 * drift (only while `motion` is on). Decoration only: no picking, no labels.
 * Render inside an R3F `<Canvas>`.
 */
export function StarField({ cloud, motion = true }: { cloud: StarCloud; motion?: boolean }) {
  const points = useRef<THREE.Points>(null);
  const camera = useThree((state) => state.camera);

  const geometry = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(cloud.positions, 3));
    g.setAttribute("aColor", new THREE.BufferAttribute(cloud.colors, 3));
    g.setAttribute("aSize", new THREE.BufferAttribute(cloud.sizes, 1));
    g.computeBoundingSphere();
    return g;
  }, [cloud]);
  useEffect(() => () => geometry.dispose(), [geometry]);

  const material = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader,
        fragmentShader,
        uniforms: {
          uTime: { value: 0 },
          uScale: { value: 1 },
          uPixelRatio: { value: 1 },
          uSize: { value: STAR_SIZE },
        },
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    [],
  );
  useEffect(() => () => material.dispose(), [material]);

  const time = useRef(0);
  useFrame((state, delta) => {
    if (motion) time.current += Math.min(delta, 0.1);
    setFrameUniforms(points.current, time.current, focalLength(camera, state.size.height), state.viewport.dpr);
  });

  return <points ref={points} geometry={geometry} material={material} frustumCulled={false} />;
}
