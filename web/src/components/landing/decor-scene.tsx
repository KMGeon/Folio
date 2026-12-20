"use client";

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Component, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type * as THREE from "three";

import { decorStars } from "@/lib/landing/decor";

import { useMotionAllowed, usePageVisible } from "./hooks";
import { StarField } from "./star-field";

const STAR_COUNT = 2400;
const SEED = 20261118;
/** Radians per second: one full turn takes about seven minutes. */
const TURN_SPEED = 0.015;
/** The disc leans towards the viewer so its spiral arms show. */
const TILT = 0.42;
const CAMERA_HEIGHT = 0.36;
/** The camera stands far back here, so the stars are drawn larger. */
const STAR_SCALE = 2;
const DISTANCE = 200;
/** Looking a little below the centre lifts the bright core up behind the logo. */
const LOOK_DOWN = 24;

/**
 * Pulls the camera back on tall, narrow screens so the galaxy is not only its
 * bright core, and moves the picture `shift` of the width to the right.
 */
function Framing({ shift }: { shift: number }) {
  const camera = useThree((state) => state.camera);
  const invalidate = useThree((state) => state.invalidate);
  const { width, height } = useThree((state) => state.size);
  useLayoutEffect(() => {
    const aspect = width / Math.max(height, 1);
    const distance = aspect >= 1 ? DISTANCE : DISTANCE + 150 * (1 - aspect);
    camera.position.set(0, distance * CAMERA_HEIGHT, distance);
    camera.lookAt(0, -LOOK_DOWN, 0);
    if (shift) camera.setViewOffset(width, height, -shift * width, 0, width, height);
    invalidate();
  }, [camera, width, height, shift, invalidate]);
  return null;
}

function Galaxy({ motion }: { motion: boolean }) {
  const group = useRef<THREE.Group>(null);
  const cloud = useMemo(() => {
    const stars = decorStars(STAR_COUNT, SEED);
    for (let i = 0; i < stars.sizes.length; i++) stars.sizes[i] *= STAR_SCALE;
    return stars;
  }, []);
  useFrame((_, delta) => {
    if (motion && group.current) group.current.rotation.y += Math.min(delta, 0.1) * TURN_SPEED;
  });
  return (
    <group rotation={[TILT, 0, 0.12]}>
      <group ref={group}>
        <StarField cloud={cloud} motion={motion} />
      </group>
    </group>
  );
}

class Boundary extends Component<{ fallback: ReactNode; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

/**
 * A made-up galaxy that turns very slowly behind the landing page. No server
 * data, no interaction, no labels. Stops drawing while the tab is hidden and
 * stands still when the visitor asked for less motion. Loaded with
 * `next/dynamic` (`ssr: false`) so three.js stays out of the first load.
 * `shift` moves the galaxy right by that share of the width, away from text on the left.
 */
export default function DecorScene({
  fallback = null,
  shift = 0,
}: {
  fallback?: ReactNode;
  shift?: number;
}) {
  // One source for the backdrop colour: the `--space` variable the page itself paints.
  const [background] = useState(
    () => getComputedStyle(document.documentElement).getPropertyValue("--space").trim() || "black",
  );
  const motion = useMotionAllowed();
  const visible = usePageVisible();
  const [shown, setShown] = useState(false);

  return (
    <Boundary fallback={fallback}>
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-0 data-[shown=true]:opacity-100 motion-safe:transition-opacity motion-safe:duration-[2400ms]"
        data-shown={shown}
      >
        <Canvas
          frameloop={visible ? (motion ? "always" : "demand") : "never"}
          dpr={[1, 2]}
          flat
          camera={{ fov: 52, near: 1, far: 2000 }}
          gl={{ antialias: false, alpha: false, powerPreference: "low-power" }}
          onCreated={() => setShown(true)}
        >
          <color attach="background" args={[background]} />
          <Framing shift={shift} />
          <Galaxy motion={motion} />
        </Canvas>
      </div>
    </Boundary>
  );
}
