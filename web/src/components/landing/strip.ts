/**
 * The strip of reels on the landing page: tall cards on a curve, drifting past, each playing a shot.
 * It can be dragged, and coasts when let go. The cards are plain elements, cut to their shape with a clip path.
 */
export type Reel = { src: string; poster: string };

type Pt = { x: number; y: number };

const add = (a: Pt, b: Pt): Pt => ({ x: a.x + b.x, y: a.y + b.y });
const sub = (a: Pt, b: Pt): Pt => ({ x: a.x - b.x, y: a.y - b.y });
const mul = (a: Pt, s: number): Pt => ({ x: a.x * s, y: a.y * s });
function unit(a: Pt): Pt {
  const l = Math.hypot(a.x, a.y) || 1;
  return { x: a.x / l, y: a.y / l };
}

/** A four-cornered shape with its corners rounded, as an SVG path. */
function rounded(pts: Pt[], r: number) {
  let d = "";
  for (let i = 0; i < 4; i++) {
    const cur = pts[i];
    const prev = pts[(i + 3) % 4];
    const next = pts[(i + 1) % 4];
    const rad = Math.min(r, Math.hypot(prev.x - cur.x, prev.y - cur.y) / 2.5, Math.hypot(next.x - cur.x, next.y - cur.y) / 2.5);
    const a = add(cur, mul(unit(sub(prev, cur)), rad));
    const b = add(cur, mul(unit(sub(next, cur)), rad));
    d += `${i === 0 ? "M" : "L"}${a.x.toFixed(1)} ${a.y.toFixed(1)}`;
    d += `Q${cur.x.toFixed(1)} ${cur.y.toFixed(1)} ${b.x.toFixed(1)} ${b.y.toFixed(1)}`;
  }
  return d + "Z";
}

/** Under this width the page is a phone's: the strip is a band of its own, and sized by its width alone. */
export const PHONE = "(max-width: 820px)";

/**
 * Puts the cards in the stage and keeps them moving. hit is the part of the stage that is dragged.
 * Returns what stops it and takes the cards out again.
 */
export function runStrip(stage: HTMLElement, hit: HTMLElement, reels: Reel[]) {
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const count = reels.length;

  const cards = reels.map((reel, index) => {
    const card = document.createElement("div");
    card.className = "lp-card";
    card.style.backgroundImage = `url("${reel.poster}")`;
    const video = document.createElement("video");
    video.muted = true;
    video.loop = true;
    video.playsInline = true;
    video.setAttribute("playsinline", "");
    video.preload = reduce ? "none" : "auto";
    video.poster = reel.poster;
    if (!reduce) video.src = reel.src;
    video.addEventListener("loadeddata", () => card.classList.add("ready"));
    // Each starts a little further in than the one before, so the shots are not all played at the same instant.
    video.addEventListener("loadedmetadata", () => {
      if (video.duration > 0) video.currentTime = (index * 1.3) % video.duration;
    }, { once: true });
    const play = document.createElement("span");
    play.className = "lp-play";
    play.innerHTML = "<i></i>";
    card.append(video, play);
    stage.appendChild(card);
    return { card, play, video, playing: false };
  });

  let scroll = 0;
  let vel = 0;
  let coast = false;
  let dragging = false;
  let lastX = 0;
  const samples: { x: number; t: number }[] = [];
  let alive = true;

  const measure = () => {
    const phone = window.matchMedia(PHONE).matches;
    const width = stage.clientWidth || 1;
    if (!phone) {
      const u = width / 1440;
      return { u, cx: 720 * u, norm: 706 * u, pitch: 196 * u, w0: 170 * u, wK: 48 * u, h0: 280 * u, hK: 92 * u, cy: 687 * u, cyK: 12 * u, radius: 15 * u, speed: 50 * u };
    }
    const u = width / 640;
    return { u, cx: width / 2, norm: width * 0.46, pitch: 184 * u, w0: 160 * u, wK: 42 * u, h0: 250 * u, hK: 70 * u, cy: stage.clientHeight / 2, cyK: 8 * u, radius: 14 * u, speed: 46 * u };
  };

  const place = () => {
    const m = measure();
    const width = stage.clientWidth || 1;
    const period = count * m.pitch;
    const half = period / 2;
    for (let i = 0; i < count; i++) {
      let t = i * m.pitch - scroll;
      t = ((t + half) % period + period) % period - half;
      // Further from the middle a card is wider, taller at its outer edge, and a little higher: the strip bends towards you.
      const x = m.cx + t * (1 + 0.083 * (t / m.norm) ** 2);
      const d = Math.abs(x - m.cx) / m.norm;
      const w = m.w0 + m.wK * d * d;
      const xL = x - w / 2;
      const xR = x + w / 2;
      const hL = m.h0 + m.hK * Math.abs((xL - m.cx) / m.norm) ** 2.6;
      const hR = m.h0 + m.hK * Math.abs((xR - m.cx) / m.norm) ** 2.6;
      const cy = m.cy - m.cyK * d * d;
      const pts = [
        { x: xL, y: cy - hL / 2 },
        { x: xR, y: cy - hR / 2 },
        { x: xR, y: cy + hR / 2 },
        { x: xL, y: cy + hL / 2 },
      ];
      const minX = Math.min(...pts.map((p) => p.x));
      const minY = Math.min(...pts.map((p) => p.y));
      const maxX = Math.max(...pts.map((p) => p.x));
      const maxY = Math.max(...pts.map((p) => p.y));
      const local = pts.map((p) => ({ x: p.x - minX, y: p.y - minY }));
      const row = cards[i];
      row.card.style.left = `${minX}px`;
      row.card.style.top = `${minY}px`;
      row.card.style.width = `${maxX - minX}px`;
      row.card.style.height = `${maxY - minY}px`;
      row.card.style.clipPath = `path('${rounded(local, m.radius)}')`;
      // The play mark sits in the bottom left corner, on the line that halves it.
      const bl = local[3];
      const bis = unit(add(unit(sub(local[0], bl)), unit(sub(local[2], bl))));
      const c = add(bl, mul(bis, 26 * m.u));
      const s = 28 * m.u;
      row.play.style.width = `${s}px`;
      row.play.style.height = `${s}px`;
      row.play.style.left = `${c.x - s / 2}px`;
      row.play.style.top = `${c.y - s / 2}px`;
      // Only a card that can be seen plays: a phone shows three of the ten.
      const seen = maxX > 0 && minX < width;
      if (!reduce && seen !== row.playing) {
        row.playing = seen;
        if (seen) void row.video.play().catch(() => undefined);
        else row.video.pause();
      }
    }
  };

  let prev = performance.now();
  const tick = (now: number) => {
    if (!alive) return;
    const dt = Math.min(0.05, Math.max(0, (now - prev) / 1000));
    prev = now;
    if (!dragging && !reduce) {
      if (coast) {
        scroll += vel * dt;
        vel *= 0.05 ** dt;
        if (Math.abs(vel) < 40) coast = false;
      } else {
        scroll += measure().speed * dt;
      }
    }
    place();
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);

  const down = (event: PointerEvent) => {
    dragging = true;
    coast = false;
    vel = 0;
    lastX = event.clientX;
    samples.length = 0;
    samples.push({ x: event.clientX, t: performance.now() });
    hit.classList.add("grabbing");
    hit.setPointerCapture(event.pointerId);
  };
  const move = (event: PointerEvent) => {
    if (!dragging) return;
    scroll -= event.clientX - lastX;
    lastX = event.clientX;
    const t = performance.now();
    samples.push({ x: event.clientX, t });
    while (samples.length && t - samples[0].t > 80) samples.shift();
  };
  const up = () => {
    if (!dragging) return;
    dragging = false;
    hit.classList.remove("grabbing");
    if (samples.length >= 2) {
      const a = samples[0];
      const b = samples[samples.length - 1];
      const dt = (b.t - a.t) / 1000;
      if (dt > 0) {
        vel = -(b.x - a.x) / dt;
        coast = Math.abs(vel) > 40;
      }
    }
  };
  hit.addEventListener("pointerdown", down);
  hit.addEventListener("pointermove", move);
  hit.addEventListener("pointerup", up);
  hit.addEventListener("pointercancel", up);

  return () => {
    alive = false;
    hit.removeEventListener("pointerdown", down);
    hit.removeEventListener("pointermove", move);
    hit.removeEventListener("pointerup", up);
    hit.removeEventListener("pointercancel", up);
    cards.forEach((row) => {
      row.video.pause();
      row.card.remove();
    });
  };
}

/** The page's parts come in one after another when it opens: the bar, the words, the strip, the button, the notes. */
export function enter(root: HTMLElement) {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const drop = (sel: string, delay: number, from: Keyframe, to: Keyframe) => {
    root.querySelectorAll<HTMLElement>(sel).forEach((node) => {
      node.animate([from, to], { duration: 720, delay, fill: "both", easing: "cubic-bezier(.16,1,.3,1)" });
    });
  };
  const rise = { opacity: 0, transform: "translateY(40%)", filter: "blur(8px)" };
  const there = { opacity: 1, transform: "none", filter: "blur(0)" };
  drop(".lp-bar", 0, { opacity: 0, transform: "translateY(-14px)" }, { opacity: 1, transform: "none" });
  drop(".lp-badge", 120, { opacity: 0, transform: "scale(.92)" }, { opacity: 1, transform: "none" });
  drop(".lp-line-a", 220, rise, there);
  drop(".lp-line-b", 340, rise, there);
  drop(".lp-sub", 480, { opacity: 0, transform: "translateY(10px)" }, { opacity: 1, transform: "none" });
  drop(".lp-stage", 560, { opacity: 0, transform: "translateY(22px)" }, { opacity: 1, transform: "none" });
  drop(".lp-cta", 700, { opacity: 0, transform: "scale(.92)" }, { opacity: 1, transform: "none" });
  drop(".lp-note-a", 900, { opacity: 0, transform: "rotate(16deg) translateY(8px)" }, { opacity: 1, transform: "rotate(16deg)" });
  drop(".lp-note-b", 900, { opacity: 0, transform: "rotate(-24deg)" }, { opacity: 1, transform: "rotate(-24deg)" });
  root.querySelectorAll<SVGPathElement>(".lp-draw").forEach((path, index) => {
    path.style.strokeDasharray = "1";
    path.animate([{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], { duration: 900, delay: 780 + index * 90, fill: "both", easing: "ease-out" });
  });
}
