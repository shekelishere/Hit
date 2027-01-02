// Building blocks for the 3D stage: rounded plastic shapes, shared materials, and repeatable randomness.
import * as T from 'three'
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js'

export type G = T.Object3D
export const PI = Math.PI
export const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x))
export const mix = (a: number, b: number, k: number) => a + (b - a) * k
export const ease = (x: number) => { const k = clamp(x); return k * k * (3 - 2 * k) }
export const out = (x: number) => 1 - (1 - clamp(x)) ** 3
export const pop = (x: number) => { const k = clamp(x); return k >= 1 ? 1 : 1 + 2.7 * (k - 1) ** 3 + 1.7 * (k - 1) ** 2 }
export const rnd = (n: number) => { const s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s) }
export const pick = <V,>(list: V[], n: number) => list[Math.floor(rnd(n) * list.length) % list.length]

const mats = new Map<string, T.MeshStandardMaterial>()
export function mat(color: string, o: { glow?: number; alpha?: number; rough?: number; metal?: number } = {}) {
  const key = color + JSON.stringify(o)
  let m = mats.get(key)
  if (!m) {
    m = new T.MeshStandardMaterial({ color, roughness: o.rough ?? 0.58, metalness: o.metal ?? 0 })
    if (o.glow) { m.emissive = new T.Color(color); m.emissiveIntensity = o.glow }
    if (o.alpha !== undefined) { m.transparent = true; m.opacity = o.alpha; m.depthWrite = o.alpha > 0.9 }
    mats.set(key, m)
  }
  return m
}
const geos = new Map<string, T.BufferGeometry>()
const geo = (key: string, make: () => T.BufferGeometry) => { let g = geos.get(key); if (!g) geos.set(key, g = make()); return g }
type M = string | T.Material
const mesh = (g: T.BufferGeometry, m: M) => {
  const x = new T.Mesh(g, typeof m === 'string' ? mat(m) : m)
  x.castShadow = !(x.material as T.Material).transparent
  x.receiveShadow = true
  return x
}
export const box = (w: number, h: number, d: number, m: M, r = 0.08) => {
  const k = Math.min(r, w / 2.01, h / 2.01, d / 2.01)
  return mesh(geo(`b${w},${h},${d},${k}`, () => new RoundedBoxGeometry(w, h, d, 4, k)), m)
}
export const cyl = (r1: number, r2: number, h: number, m: M, seg = 28) => mesh(geo(`c${r1},${r2},${h},${seg}`, () => new T.CylinderGeometry(r1, r2, h, seg)), m)
export const ball = (r: number, m: M) => mesh(geo(`s${r}`, () => new T.SphereGeometry(r, 28, 20)), m)
export const cone = (r: number, h: number, m: M, seg = 28) => mesh(geo(`k${r},${h},${seg}`, () => new T.ConeGeometry(r, h, seg)), m)
export const ring = (r: number, t: number, m: M) => mesh(geo(`t${r},${t}`, () => new T.TorusGeometry(r, t, 12, 48)), m)
export const plane = (w: number, h: number, m: M) => mesh(geo(`p${w},${h}`, () => new T.PlaneGeometry(w, h)), m)
/** A flat shape with soft edges, from an outline. */
export function slab(points: [number, number][] | T.Shape, depth: number, m: M, bevel = 0.04) {
  const s = points instanceof T.Shape ? points : new T.Shape(points.map(([x, y]) => new T.Vector2(x, y)))
  const g = new T.ExtrudeGeometry(s, { depth, bevelEnabled: bevel > 0, bevelSize: bevel, bevelThickness: bevel, bevelSegments: 3, curveSegments: 20 })
  g.translate(0, 0, -depth / 2)
  return mesh(g, m)
}
export const at = <O extends G>(o: O, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0) => { o.position.set(x, y, z); o.rotation.set(rx, ry, rz); return o }
export const group = (...kids: (G | null | undefined | false)[]) => { const g = new T.Group(); for (const k of kids) if (k) g.add(k); return g }

const tex = new Map<string, T.CanvasTexture>()
/** A picture drawn in 2D and used on a surface. Same key, same picture. */
export function paint(key: string, w: number, h: number, draw: (c: CanvasRenderingContext2D) => void) {
  let t = tex.get(key)
  if (!t) {
    const c = document.createElement('canvas'); c.width = w; c.height = h
    draw(c.getContext('2d')!)
    t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 8
    tex.set(key, t)
  }
  return t
}
export const painted = (t: T.Texture, o: { glow?: number; alpha?: boolean } = {}) =>
  new T.MeshStandardMaterial({ map: t, roughness: 0.6, transparent: !!o.alpha, alphaTest: o.alpha ? 0.02 : 0, ...(o.glow ? { emissive: new T.Color('#ffffff'), emissiveMap: t, emissiveIntensity: o.glow } : {}) })
export const FONT = '"Nunito", sans-serif'
export const label = (text: string, w: number, h: number, ink = '#2b2f4a', paper = '#fffaf0', size = 0.5) => {
  const pw = 512, ph = Math.round(512 * h / w)
  return at(plane(w, h, painted(paint(`l${text}${w}${h}${ink}${paper}${size}`, pw, ph, (c) => {
    c.fillStyle = paper; c.fillRect(0, 0, pw, ph); c.fillStyle = ink; c.textAlign = 'center'; c.textBaseline = 'middle'
    const lines = text.split('\n'); let px = ph * size / lines.length
    c.font = `900 ${px}px ${FONT}`
    const widest = Math.max(...lines.map((l) => c.measureText(l).width)); if (widest > pw * 0.9) { px *= pw * 0.9 / widest; c.font = `900 ${px}px ${FONT}` }
    lines.forEach((l, i) => c.fillText(l, pw / 2, ph / 2 + (i - (lines.length - 1) / 2) * px * 1.15))
  }))))
}
/** A lighter or darker version of a color. */
export function shade(hex: string, k: number) {
  const c = new T.Color(hex); const h = { h: 0, s: 0, l: 0 }; c.getHSL(h); c.setHSL(h.h, h.s, clamp(h.l * k)); return '#' + c.getHexString()
}
