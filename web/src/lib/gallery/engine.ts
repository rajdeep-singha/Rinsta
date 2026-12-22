import * as THREE from "three";
import { BG_FRAG, CARD_FRAG, CARD_VERT, GLASS_FRAG, QUAD_VERT } from "./shaders";

export type GalleryItem = {
  id: string;
  /** Small code above the card. */
  label: string;
  /** Big title shown when this card is in the centre. */
  title: string;
  /** Poster picture. Loaded only when the card comes near the screen. */
  image?: string;
  /** A short clip instead of a picture. It plays while its card is in the centre. */
  video?: string;
};

type Hooks = {
  onCenter?: (index: number) => void;
  onOpen?: (index: number) => void;
};

type Card = {
  item: number;
  mesh: THREE.Mesh;
  u: Record<string, THREE.IUniform>;
  label: HTMLSpanElement;
  x: number;
  seen: boolean;
  revAt: number;
  asked: boolean;
  aspect: number;
  video?: HTMLVideoElement;
};

const CODE = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
const smooth = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};
const pick = (n: number) => Array.from({ length: n }, () => CODE[Math.floor(Math.random() * CODE.length)]).join("");
const code = () => `${pick(2 + Math.floor(Math.random() * 2))} ${pick(3 + Math.floor(Math.random() * 2))}`;

/**
 * A strip of poster cards bent into a smile, drawn behind a glass slab.
 * Nothing moves by itself except the edge lights: the strip follows the wheel,
 * a drag or the arrow keys, with eased inertia.
 */
export class Gallery {
  private renderer: THREE.WebGLRenderer;
  private target: THREE.WebGLRenderTarget;
  private camera = new THREE.Camera();
  private bgScene = new THREE.Scene();
  private cardScene = new THREE.Scene();
  private glassScene = new THREE.Scene();
  private bg: THREE.ShaderMaterial;
  private glass: THREE.ShaderMaterial;
  private quad = new THREE.PlaneGeometry(1, 1);
  private plane = new THREE.PlaneGeometry(1, 1, 48, 1);
  private loader = new THREE.TextureLoader();
  private cards: Card[] = [];
  private items: GalleryItem[] = [];
  private wrap = false;
  private W = 1;
  private H = 1;
  private mob = false;
  private cw = 0.174;
  private pitch = 0.1786;
  private pos = 0;
  private goal = 0;
  private grid = false;
  private gridMix = 0;
  private gridScroll = 0;
  private gridGoal = 0;
  private center = -1;
  private hover = -1;
  private frame = 0;
  private raf = 0;
  private last = 0;
  private t0 = performance.now();
  private drag: { x: number; start: number; moved: boolean } | null = null;
  private off: (() => void)[] = [];

  private canvas: HTMLCanvasElement;
  private labels: HTMLElement;
  private title: HTMLElement | null;
  private hooks: Hooks;

  constructor(canvas: HTMLCanvasElement, labels: HTMLElement, title: HTMLElement | null, hooks: Hooks = {}) {
    this.canvas = canvas;
    this.labels = labels;
    this.title = title;
    this.hooks = hooks;
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
    this.renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
    this.renderer.autoClear = false;
    this.target = new THREE.WebGLRenderTarget(2, 2, { depthBuffer: false });
    this.loader.setCrossOrigin("anonymous");

    this.bg = new THREE.ShaderMaterial({
      vertexShader: QUAD_VERT,
      fragmentShader: BG_FRAG,
      depthTest: false,
      uniforms: { uBase: { value: new THREE.Vector3(0.016, 0.02, 0.018) }, uRes: { value: new THREE.Vector2(1, 1) } },
    });
    this.glass = new THREE.ShaderMaterial({
      vertexShader: QUAD_VERT,
      fragmentShader: GLASS_FRAG,
      depthTest: false,
      uniforms: { uScene: { value: this.target.texture }, uRes: { value: new THREE.Vector2(1, 1) }, uT: { value: 0 } },
    });
    for (const [scene, material] of [[this.bgScene, this.bg], [this.glassScene, this.glass]] as const) {
      const mesh = new THREE.Mesh(this.quad, material);
      mesh.frustumCulled = false;
      scene.add(mesh);
    }

    this.resize();
    this.listen();
    document.fonts.ready.then(() => {
      this.last = performance.now();
      this.raf = requestAnimationFrame(this.tick);
    });
  }

  /** Replace the cards. The strip goes back to the first one. */
  setItems(items: GalleryItem[]) {
    for (const card of this.cards) {
      this.cardScene.remove(card.mesh);
      (card.mesh.material as THREE.ShaderMaterial).dispose();
      (card.u.uMap.value as THREE.Texture | null)?.dispose();
      card.video?.pause();
      card.video?.removeAttribute("src");
      card.label.remove();
    }
    this.items = items;
    this.cards = [];
    this.wrap = items.length >= 8;
    const copies = this.wrap ? Math.max(1, Math.ceil(14 / items.length)) : 1;
    for (let i = 0; i < items.length * copies; i++) {
      const u: Record<string, THREE.IUniform> = {
        uX: { value: 0 }, uRes: { value: new THREE.Vector2(this.W, this.H) }, uS: { value: 1 },
        uCW: { value: this.cw }, uMob: { value: this.mob ? 1 : 0 }, uGrid: { value: 0 },
        uGR: { value: new THREE.Vector4() }, uMap: { value: null }, uSize: { value: new THREE.Vector2(1, 1) },
        uCover: { value: new THREE.Vector2(1, 1) }, uReady: { value: 0 }, uRev: { value: 0 },
        uSeed: { value: Math.random() * 40 }, uHov: { value: 0 }, uAlpha: { value: 1 },
      };
      const material = new THREE.ShaderMaterial({
        vertexShader: CARD_VERT, fragmentShader: CARD_FRAG, uniforms: u, transparent: true, depthTest: false,
      });
      const mesh = new THREE.Mesh(this.plane, material);
      mesh.frustumCulled = false;
      this.cardScene.add(mesh);
      const label = document.createElement("span");
      label.textContent = items[i % items.length].label;
      this.labels.appendChild(label);
      this.cards.push({ item: i % items.length, mesh, u, label, x: 9, seen: false, revAt: -1, asked: false, aspect: 16 / 9 });
    }
    this.pos = this.goal = 0;
    this.gridScroll = this.gridGoal = 0;
    this.center = -1;
    this.t0 = performance.now();
    if (this.title) this.title.textContent = items.length ? items[0].title : "";
  }

  setGrid(on: boolean) {
    if (this.grid === on) return;
    this.grid = on;
    const now = performance.now();
    for (const card of this.cards) card.revAt = now + Math.random() * 120;
  }

  /** Move the strip so that this item sits in the centre. */
  focus(index: number) {
    if (!this.items.length) return;
    const span = this.cards.length * this.pitch;
    let delta = index * this.pitch - this.goal;
    if (this.wrap) delta -= Math.round(delta / span) * span;
    this.goal += delta;
  }

  step(by: number) {
    this.goal = this.limit(Math.round(this.goal / this.pitch + by) * this.pitch);
  }

  destroy() {
    cancelAnimationFrame(this.raf);
    this.off.forEach((stop) => stop());
    this.setItems([]);
    this.quad.dispose();
    this.plane.dispose();
    this.bg.dispose();
    this.glass.dispose();
    this.target.dispose();
    this.renderer.dispose();
  }

  private limit(value: number) {
    if (this.wrap) return value;
    return Math.min(Math.max(0, (this.items.length - 1) * this.pitch), Math.max(0, value));
  }

  private resize = () => {
    this.W = window.innerWidth;
    this.H = window.innerHeight;
    this.mob = this.W < 760;
    this.cw = this.mob ? 0.46 : 0.174;
    this.pitch = this.cw + 0.0046;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.renderer.setPixelRatio(dpr);
    this.renderer.setSize(this.W, this.H, false);
    this.target.setSize(Math.round(this.W * dpr), Math.round(this.H * dpr));
    this.bg.uniforms.uRes.value.set(this.W, this.H);
    this.glass.uniforms.uRes.value.set(this.W, this.H);
    for (const card of this.cards) {
      card.u.uRes.value.set(this.W, this.H);
      card.u.uCW.value = this.cw;
      card.u.uMob.value = this.mob ? 1 : 0;
    }
  };

  /** The strip rect of a card whose centre is at x: the same maths as the vertex shader. */
  private stripRect(x: number, scale = 1) {
    const k = this.mob ? 1.6 : 1;
    const top = (dx: number) => this.H * ((this.mob ? 0.26 : 0.217) - 0.03 * smooth(0.3, 0.45, Math.abs(dx) * k));
    const left = x - (this.cw * scale) / 2;
    const right = x + (this.cw * scale) / 2;
    const bottom = this.H * ((this.mob ? 0.6 : 0.659) - 0.135 * smooth(0.12, 0.39, Math.abs(x) * k));
    return { left: (0.5 + left) * this.W, right: (0.5 + right) * this.W, topL: top(left), topR: top(right), bottom };
  }

  private gridRect(index: number) {
    const cols = this.mob ? 2 : 6;
    const w = (this.mob ? 0.4 : 0.115) * this.W;
    const h = w / 0.68;
    const gap = 0.012 * this.W;
    const total = cols * w + (cols - 1) * gap;
    const col = index % cols;
    const row = Math.floor(index / cols);
    return {
      x: (this.W - total) / 2 + col * (w + gap),
      y: this.H * 0.15 + row * (h + gap * 2.4) - this.gridScroll,
      w, h,
      rows: Math.ceil(this.items.length / cols),
    };
  }

  private hit(px: number, py: number): number {
    for (let i = 0; i < this.cards.length; i++) {
      const card = this.cards[i];
      if (this.gridMix > 0.5) {
        if (i >= this.items.length) continue;
        const r = this.gridRect(i);
        if (px >= r.x && px <= r.x + r.w && py >= r.y && py <= r.y + r.h) return i;
      } else if (Math.abs(card.x) < 0.7) {
        const r = this.stripRect(card.x);
        if (px >= r.left && px <= r.right && py >= Math.min(r.topL, r.topR) && py <= r.bottom) return i;
      }
    }
    return -1;
  }

  private listen() {
    const on = <K extends keyof WindowEventMap>(el: Window | HTMLElement, type: K, fn: (e: WindowEventMap[K]) => void, opts?: AddEventListenerOptions) => {
      el.addEventListener(type, fn as EventListener, opts);
      this.off.push(() => el.removeEventListener(type, fn as EventListener, opts));
    };
    on(window, "resize", this.resize);
    on(this.canvas, "wheel", (e) => {
      e.preventDefault();
      const delta = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
      if (this.grid) {
        const r = this.gridRect(0);
        const max = Math.max(0, r.rows * (r.h + 0.0288 * this.W) - this.H * 0.7);
        this.gridGoal = Math.min(max, Math.max(0, this.gridGoal + delta));
      } else {
        this.goal = this.limit(this.goal + delta * 0.00042 * (this.mob ? 2 : 1));
      }
    }, { passive: false });
    on(this.canvas, "pointerdown", (e) => {
      this.canvas.setPointerCapture(e.pointerId);
      this.drag = { x: e.clientX, start: this.goal, moved: false };
    });
    on(this.canvas, "pointermove", (e) => {
      if (this.drag) {
        const dx = e.clientX - this.drag.x;
        if (Math.abs(dx) > 5) this.drag.moved = true;
        if (!this.grid) this.goal = this.limit(this.drag.start - (dx / this.W) * 1.1);
        return;
      }
      this.hover = this.hit(e.clientX, e.clientY);
      this.canvas.style.cursor = this.hover >= 0 ? "pointer" : "";
    });
    on(this.canvas, "pointerup", (e) => {
      const drag = this.drag;
      this.drag = null;
      if (!drag || drag.moved) return;
      const found = this.hit(e.clientX, e.clientY);
      if (found >= 0) this.hooks.onOpen?.(this.cards[found].item);
    });
    on(this.canvas, "pointerleave", () => { this.hover = -1; });
    on(window, "keydown", (e) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || this.grid) return;
      if (e.key === "ArrowRight") this.step(1);
      if (e.key === "ArrowLeft") this.step(-1);
      if (e.key === "Enter" && this.center >= 0) this.hooks.onOpen?.(this.center);
    });
  }

  private load(card: Card) {
    card.asked = true;
    const clip = this.items[card.item]?.video;
    if (clip) {
      const video = document.createElement("video");
      Object.assign(video, { muted: true, loop: true, playsInline: true, preload: "auto", crossOrigin: "anonymous", src: clip });
      video.addEventListener("loadeddata", () => {
        if (!this.cards.includes(card)) return;
        const texture = new THREE.VideoTexture(video);
        texture.colorSpace = THREE.NoColorSpace;
        card.aspect = video.videoWidth / video.videoHeight;
        card.u.uMap.value = texture;
        card.u.uReady.value = 1;
      }, { once: true });
      card.video = video;
      return;
    }
    const src = this.items[card.item]?.image;
    if (!src) return;
    this.loader.load(src, (texture) => {
      if (!this.cards.includes(card)) return texture.dispose();
      texture.minFilter = THREE.LinearFilter;
      texture.generateMipmaps = false;
      texture.colorSpace = THREE.NoColorSpace;
      card.aspect = texture.image.width / texture.image.height;
      card.u.uMap.value = texture;
      card.u.uReady.value = 1;
    });
  }

  private tick = (now: number) => {
    this.raf = requestAnimationFrame(this.tick);
    const dt = Math.min(0.1, (now - this.last) / 1000);
    this.last = now;
    this.frame++;
    const time = (now - this.t0) / 1000;

    this.pos += (this.goal - this.pos) * (1 - Math.pow(1 - 0.12, dt * 30));
    this.gridScroll += (this.gridGoal - this.gridScroll) * (1 - Math.pow(0.88, dt * 60));
    this.gridMix += ((this.grid ? 1 : 0) - this.gridMix) * (1 - Math.pow(0.88, dt * 60));
    const moving = Math.abs(this.goal - this.pos) > 0.004;

    const span = this.cards.length * this.pitch;
    let best = -1;
    let bestX = 9;
    this.cards.forEach((card, i) => {
      let x = i * this.pitch - this.pos;
      if (this.wrap) x -= Math.round(x / span) * span;
      card.x = x;
      const near = Math.abs(x) < 0.62;
      if (near && !card.seen && card.revAt < 0 && time > 1.2) card.revAt = now + Math.random() * 120;
      card.seen = near;
      if (!card.asked && (Math.abs(x) < 1.1 || this.grid)) this.load(card);
      if (Math.abs(x) < bestX) { bestX = Math.abs(x); best = i; }

      const intro = Math.min(1, Math.max(0, (time - 0.2 - Math.abs(x) * 0.8) / 0.9));
      const rev = card.revAt < 0 ? intro : Math.min(1, Math.max(0, (now - card.revAt) / 750));
      if (card.revAt >= 0 && rev >= 1 && intro >= 1) card.revAt = -1;
      const hov = this.hover === i ? 1 : 0;
      card.u.uHov.value += (hov - card.u.uHov.value) * 0.2;
      card.u.uS.value = 1 + 0.015 * card.u.uHov.value;
      card.u.uX.value = x;
      card.u.uRev.value = rev;
      card.u.uGrid.value = this.gridMix;
      card.u.uAlpha.value = i < this.items.length ? 1 : 1 - this.gridMix;
      const g = this.gridRect(Math.min(i, this.items.length - 1));
      card.u.uGR.value.set(g.x, g.y, g.w, g.h);
      const r = this.stripRect(x);
      const w = r.right - r.left + (g.w - (r.right - r.left)) * this.gridMix;
      const h = r.bottom - r.topL + (g.h - (r.bottom - r.topL)) * this.gridMix;
      card.u.uSize.value.set(w, h);
      const shape = w / h / card.aspect;
      card.u.uCover.value.set(Math.min(1, shape), Math.min(1, 1 / shape));
      card.mesh.visible = Math.abs(x) < 0.8 || this.gridMix > 0.01;
      if (card.video) {
        const play = Math.abs(x) < 0.7 || this.gridMix > 0.5;
        if (play && card.video.paused) card.video.play().catch(() => undefined);
        if (!play && !card.video.paused) card.video.pause();
      }

      const show = Math.abs(x) < 0.66 && this.gridMix < 0.5;
      card.label.style.opacity = show ? String(1 - this.gridMix * 2) : "0";
      if (show) {
        const angle = Math.atan2(r.topR - r.topL, r.right - r.left);
        card.label.style.transform =
          `translate(${r.left + 2}px, ${r.topL - this.H * 0.006}px) translateY(-100%) rotate(${angle}rad)`;
      }
    });

    const item = best >= 0 ? this.cards[best].item : -1;
    if (item !== this.center) {
      this.center = item;
      if (item >= 0) this.hooks.onCenter?.(item);
    }
    if (this.title && item >= 0) {
      if (moving && !this.grid) {
        if (this.frame % 3 === 0) this.title.textContent = code();
      } else if (this.title.textContent !== this.items[item].title) {
        this.title.textContent = this.items[item].title;
      }
    }

    this.glass.uniforms.uT.value = time;
    this.renderer.setRenderTarget(this.target);
    this.renderer.clear();
    this.renderer.render(this.bgScene, this.camera);
    this.renderer.render(this.cardScene, this.camera);
    this.renderer.setRenderTarget(null);
    this.renderer.render(this.glassScene, this.camera);
  };
}
