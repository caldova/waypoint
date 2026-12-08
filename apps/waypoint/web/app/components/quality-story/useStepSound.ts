import { useEffect, useRef } from "react";
import { playSound, preloadSound, stopSound } from "../../../lib/demoAudio";

const STEP_SRC = "/sounds/kazoo-step.mp3";

/**
 * Plays a short kazoo each time the story moves forward a step, like the seatbelt chime on Alaska's page. Not on first
 * load, going back, or a re-render at the same step. `?sound=0` mutes it.
 */
export function useStepSound(step: number, enabled: boolean) {
  const shown = useRef(step);

  useEffect(() => {
    if (!enabled) return;
    preloadSound(STEP_SRC);
    return () => stopSound(STEP_SRC);
  }, [enabled]);

  useEffect(() => {
    const prev = shown.current;
    shown.current = step;
    if (!enabled || step <= prev) return;
    playSound(STEP_SRC);
  }, [step, enabled]);
}
