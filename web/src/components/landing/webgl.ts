/**
 * True when this browser can create a WebGL 2 context (three.js needs 2).
 * The probe context is released at once so it does not count against the
 * browser's context limit.
 */
export function canUseWebGL(): boolean {
  try {
    const gl = document.createElement("canvas").getContext("webgl2");
    if (!gl) return false;
    gl.getExtension("WEBGL_lose_context")?.loseContext();
    return true;
  } catch {
    return false;
  }
}
