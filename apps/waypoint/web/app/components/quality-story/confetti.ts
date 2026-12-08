// Confetti and cheers for the cheapest monthly cost figure, ported from the Alaska agent-improvements page.
import { playSound, preloadSound, stopSound } from "../../../lib/demoAudio";

const CHEERS_SRC = "/sounds/audience-cheers.mp3";

/** Fetches and decodes once; a user gesture unlocks playback without an audible warmup. */
export function preloadCheers() {
  preloadSound(CHEERS_SRC);
}

export function playCheers() {
  playSound(CHEERS_SRC);
}

export function stopCheers() {
  stopSound(CHEERS_SRC);
}

const COLORS = ["#1e3a8a", "#2563eb", "#0ea5e9", "#14b8a6", "#f59e0b", "#d97706", "#10b981"];
const DURATION_MS = 2200;

type Piece = { x: number; y: number; vx: number; vy: number; w: number; h: number; rot: number; vr: number; color: string };

/** A short canvas confetti burst from (x, y) in viewport pixels; the canvas removes itself when done. */
export function confettiBurst(x: number, y: number, count = 160) {
  const canvas = document.createElement("canvas");
  canvas.dataset.testid = "confetti";
  canvas.setAttribute("aria-hidden", "true");
  Object.assign(canvas.style, { position: "fixed", inset: "0", width: "100vw", height: "100vh", pointerEvents: "none", zIndex: "60" });
  const dpr = window.devicePixelRatio || 1;
  canvas.width = window.innerWidth * dpr;
  canvas.height = window.innerHeight * dpr;
  document.body.appendChild(canvas);
  const ctx = canvas.getContext("2d");
  if (!ctx) return canvas.remove();
  ctx.scale(dpr, dpr);

  const pieces: Piece[] = Array.from({ length: count }, () => {
    const angle = -Math.PI / 2 + (Math.random() - 0.5) * Math.PI * 0.9;
    const speed = 8 + Math.random() * 10;
    return {
      x,
      y,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      w: 6 + Math.random() * 6,
      h: 8 + Math.random() * 8,
      rot: Math.random() * Math.PI,
      vr: (Math.random() - 0.5) * 0.4,
      color: COLORS[Math.floor(Math.random() * COLORS.length)],
    };
  });

  const start = performance.now();
  const frame = (now: number) => {
    const t = now - start;
    ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
    ctx.globalAlpha = Math.max(0, 1 - Math.max(0, t - DURATION_MS * 0.6) / (DURATION_MS * 0.4));
    for (const p of pieces) {
      p.vx *= 0.985;
      p.vy = p.vy * 0.985 + 0.35;
      p.x += p.vx;
      p.y += p.vy;
      p.rot += p.vr;
      ctx.save();
      ctx.translate(p.x, p.y);
      ctx.rotate(p.rot);
      ctx.fillStyle = p.color;
      ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h * Math.abs(Math.cos(p.rot)));
      ctx.restore();
    }
    if (t < DURATION_MS) requestAnimationFrame(frame);
    else canvas.remove();
  };
  requestAnimationFrame(frame);
}
