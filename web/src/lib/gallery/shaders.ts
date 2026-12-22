/** GLSL for the gallery. Every shader works in CSS pixels with y running down. */

export const CARD_VERT = /* glsl */ `
uniform float uX;      // card centre, in viewport widths from the screen centre
uniform vec2 uRes;     // viewport in CSS pixels
uniform float uS;      // hover scale
uniform float uCW;     // card width, in viewport widths
uniform float uMob;    // 1 on a narrow screen
uniform float uGrid;   // 0 strip, 1 grid
uniform vec4 uGR;      // grid rect: x, y, w, h in pixels
varying vec2 vUv;
void main() {
  vUv = uv;
  float W = uRes.x, H = uRes.y;
  float k = mix(1.0, 1.6, uMob);
  float px = (0.5 + uX + position.x * uCW * uS) * W;
  float dxn = abs(px / W - 0.5) * k;
  float topY = H * (mix(0.217, 0.26, uMob) - 0.03 * smoothstep(0.30, 0.45, dxn));
  float botY = H * (mix(0.659, 0.60, uMob) - 0.135 * smoothstep(0.12, 0.39, abs(uX) * k));
  float mid = (topY + botY) * 0.5;
  float half_ = (botY - topY) * 0.5 * uS;
  vec2 strip = vec2(px, mid - position.y * 2.0 * half_);
  vec2 grid = uGR.xy + vec2(position.x + 0.5, 0.5 - position.y) * uGR.zw;
  vec2 p = mix(strip, grid, uGrid);
  gl_Position = vec4(p.x / W * 2.0 - 1.0, 1.0 - p.y / H * 2.0, 0.0, 1.0);
}`;

export const CARD_FRAG = /* glsl */ `
precision highp float;
uniform sampler2D uMap;
uniform vec2 uSize;    // card size on screen, pixels
uniform vec2 uCover;   // texture scale that fills the card without stretching
uniform float uReady;  // 1 once the picture has loaded
uniform float uRev;    // block reveal, 0 to 1
uniform float uSeed;
uniform float uHov;
uniform float uAlpha;
varying vec2 vUv;
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
vec3 pic(vec2 uv) { return texture2D(uMap, (uv - 0.5) * uCover + 0.5).rgb; }
void main() {
  vec2 p = (vUv - 0.5) * uSize;
  float r = uSize.x * 0.048;
  vec2 q = abs(p) - uSize * 0.5 + r;
  float d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
  float a = 1.0 - smoothstep(-0.8, 0.8, d);
  if (a < 0.01) discard;
  vec3 dark = vec3(0.043, 0.047, 0.045);
  vec3 col = mix(vec3(0.05), pic(vUv), uReady);
  vec2 cells = vec2(5.0, 7.0);
  vec2 cell = floor(vUv * cells);
  float th = hash(cell + uSeed) * 0.92 + 0.04;
  float open = uRev * 1.12;   // past 1 so that the last blocks finish opening
  if (th > open) col = dark;
  else if (th > open - 0.12) col = mix(col, mix(vec3(0.05), pic((cell + 0.5) / cells), uReady) * 0.8, 0.85);
  col *= 1.0 + 0.08 * uHov;
  gl_FragColor = vec4(col, a * uAlpha);
}`;

export const QUAD_VERT = /* glsl */ `
varying vec2 vUv;
void main() { vUv = uv; gl_Position = vec4(position.xy * 2.0, 0.0, 1.0); }`;

export const BG_FRAG = /* glsl */ `
precision highp float;
uniform vec3 uBase;
uniform vec2 uRes;
varying vec2 vUv;
float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
void main() {
  float rad = length((vUv - 0.5) * vec2(uRes.x / uRes.y, 1.0));
  vec3 col = uBase * (1.0 + 0.25 * (1.0 - clamp(rad, 0.0, 1.0)));
  col += (hash(vUv * uRes) - 0.5) * 0.012;
  gl_FragColor = vec4(col, 1.0);
}`;

/**
 * The glass slab. The screen edge refracts and splits the scene like a rounded
 * lens, and three light patches drift round the border on a mint carrier.
 */
export const GLASS_FRAG = /* glsl */ `
precision highp float;
uniform sampler2D uScene;
uniform vec2 uRes;
uniform float uT;
varying vec2 vUv;
float inside(vec2 px, float rad) {
  vec2 q = abs(px - uRes * 0.5) - uRes * 0.5 + rad;
  return -(length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - rad);
}
vec3 scene(vec2 px) { return texture2D(uScene, clamp(px / uRes, 0.0, 1.0)).rgb; }
void main() {
  vec2 px = vUv * uRes;
  float m = min(uRes.x, uRes.y);
  float rad = 0.22 * m;
  float d = inside(px, rad);
  float rim = 0.17 * m * (1.0 + 0.3 * smoothstep(0.25, 0.0, vUv.y));
  float t = clamp(1.0 - d / rim, 0.0, 1.0);
  vec2 e = vec2(1.0, 0.0);
  vec2 n = -vec2(inside(px + e.xy, rad) - inside(px - e.xy, rad),
                 inside(px + e.yx, rad) - inside(px - e.yx, rad));
  n = length(n) > 0.0 ? normalize(n) : vec2(0.0);
  vec2 tan_ = vec2(-n.y, n.x);
  vec2 off = n * t * t * rim * 0.46;
  float spread = t * t * t * 0.003 * m;
  vec3 col = vec3(0.0);
  for (int i = -2; i <= 2; i++) {
    vec2 s = tan_ * float(i) * spread;
    col.r += scene(px - off * 1.06 + s).r;
    col.g += scene(px - off + s).g;
    col.b += scene(px - off * 0.94 + s).b;
  }
  col /= 5.0;

  vec2 c = (px - uRes * 0.5) / uRes;
  float ang = atan(c.y, c.x);
  float lr = 0.5 + 0.5 * (0.62 * sin(2.0 * ang + 0.55 * uT) + 0.38 * sin(3.0 * ang - 0.41 * uT + 1.7));
  float lg = 0.5 + 0.5 * (0.62 * sin(2.0 * ang - 0.47 * uT + 2.3) + 0.38 * sin(ang - 0.33 * uT + 4.1));
  float lb = 0.5 + 0.5 * (0.62 * sin(ang + 0.38 * uT + 4.6) + 0.38 * sin(3.0 * ang + 0.52 * uT + 0.9));
  vec3 L = smoothstep(0.32, 0.9, vec3(lr, lg, lb));
  L.g *= 1.0 - 0.65 * L.r;
  float xe = min(px.x, uRes.x - px.x) / (0.12 * uRes.x);
  float k = clamp(min(xe, min(px.y / (0.19 * uRes.y), (uRes.y - px.y) / (0.09 * uRes.y))), 0.0, 1.0);
  float mask = pow(1.0 - k, 1.7);
  vec3 light = L * vec3(0.55, 0.8, 0.7) + vec3(0.2, 0.34, 0.2);
  light = mix(light, vec3(dot(light, vec3(0.333))), 0.12);
  col += light * mask * 0.34;
  gl_FragColor = vec4(col, 1.0);
}`;
