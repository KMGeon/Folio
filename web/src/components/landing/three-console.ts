import { getConsoleFunction, setConsoleFunction } from "three";

/**
 * R3F 9.8 still creates a `THREE.Clock` for every canvas store, and three
 * r183+ warns that Clock is deprecated each time. Our own code uses R3F's
 * frame delta, not Clock, so drop exactly that warning and pass everything
 * else through unchanged.
 */
const CLOCK_WARNING = "THREE.Clock: This module has been deprecated";

const previous = getConsoleFunction();
setConsoleFunction((type, message, ...params) => {
  if (type === "warn" && message.startsWith(CLOCK_WARNING)) return;
  if (previous) previous(type, message, ...params);
  else console[type](message, ...params);
});
