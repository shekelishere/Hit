// The block characters: body, clothes, hair, printed faces, and everything they can do.
import * as T from 'three'
import { FONT, PI, at, ball, box, clamp, cone, cyl, ease, group, mat, mix, out, painted, plane, rnd, ring, shade, slab, type G } from './kit'
import { makeProp } from './props'

export type Look = {
  skin: string; hair: string; hair_color: string; top: string; pattern: string; pattern_color: string; bottom: string; bottom_color: string
  extra: string[]; build: string
}
export type Act = { id: string; action: string; emotion: string; with?: string; hold?: string; face?: string; at?: number[]; seat?: number; costume?: string[] }
export const ACTIONS = ['idle', 'talk', 'walk', 'run', 'wave', 'point', 'cheer', 'dance', 'jump', 'cartwheel', 'hug', 'run_hug', 'hold_up', 'carry', 'offer', 'cry', 'kneel', 'sit', 'lie',
  'look_up', 'look_down', 'shock', 'shrug', 'no', 'nod', 'think', 'write', 'knock', 'push', 'sneak', 'float', 'fall', 'sleep', 'shiver', 'laugh', 'bow', 'clap', 'open_arms', 'pet'] as const
export const EMOTIONS = ['happy', 'laugh', 'calm', 'neutral', 'sad', 'cry', 'shock', 'worried', 'angry', 'love', 'sleepy', 'smug', 'wink', 'tender', 'scared', 'blank'] as const

const INK = '#2a211f'
function face(c: CanvasRenderingContext2D, e: string, o: { blink: boolean; talk: number; look: number; freckles: boolean; lashes: boolean; cheeks: boolean; old: boolean; t: number }) {
  const S = 512
  c.clearRect(0, 0, S, S)
  c.lineCap = c.lineJoin = 'round'; c.strokeStyle = c.fillStyle = INK
  const ex = 92, ey = 236, cx = S / 2
  const line = (w: number, f: () => void, col = INK) => { c.strokeStyle = col; c.lineWidth = w; c.beginPath(); f(); c.stroke() }
  if (o.cheeks || ['love', 'tender', 'happy', 'laugh'].includes(e)) { c.fillStyle = 'rgba(244,96,96,.42)'; for (const s of [-1, 1]) { c.beginPath(); c.ellipse(cx + s * 158, 306, 34, 24, 0, 0, 7); c.fill() } }
  if (o.freckles) { c.fillStyle = 'rgba(190,96,50,.75)'; for (const s of [-1, 1]) for (const [x, y] of [[128, 292], [152, 280], [148, 310]]) { c.beginPath(); c.arc(cx + s * x, y, 6.5, 0, 7); c.fill() } }
  const shut = o.blink ? 'flat' : ({ laugh: 'up', happy: o.talk > 0 ? '' : '', love: 'up', tender: 'down', sleepy: 'half', blank: '', cry: 'sad' } as Record<string, string>)[e] ?? ''
  for (const s of [-1, 1]) {
    const x = cx + s * ex + o.look * 10
    const wink = e === 'wink' && s > 0
    if (shut === 'up' || wink) line(13, () => c.arc(x, ey + 14, 30, PI * 1.12, PI * 1.88))
    else if (shut === 'down') line(13, () => c.arc(x, ey - 14, 30, PI * 0.14, PI * 0.86))
    else if (shut === 'flat') line(12, () => { c.moveTo(x - 27, ey); c.quadraticCurveTo(x, ey + 14, x + 27, ey) })
    else if (e === 'shock' || e === 'scared') {
      c.fillStyle = '#fff'; c.beginPath(); c.arc(x, ey, 42, 0, 7); c.fill(); line(8, () => c.arc(x, ey, 42, 0, 7)); c.fillStyle = INK; c.beginPath(); c.arc(x + o.look * 8, ey, e === 'scared' ? 10 : 14, 0, 7); c.fill()
    } else {
      const big = ['sad', 'cry', 'worried', 'tender'].includes(e)
      c.fillStyle = INK; c.beginPath(); c.ellipse(x, ey, big ? 27 : 23, big ? 36 : 32, 0, 0, 7); c.fill()
      c.fillStyle = '#fff'; c.beginPath(); c.arc(x + 8, ey - 13, big ? 10 : 8.5, 0, 7); c.fill(); c.beginPath(); c.arc(x - 7, ey + 11, big ? 6 : 4, 0, 7); c.fill()
      if (shut === 'half' || e === 'smug') { c.globalCompositeOperation = 'destination-out'; c.fillRect(x - 46, ey - 50, 92, e === 'smug' ? 38 : 44); c.globalCompositeOperation = 'source-over'; line(11, () => { c.moveTo(x - 31, ey - 10); c.lineTo(x + 31, ey - 10) }) }
      if (o.lashes) line(8, () => { c.moveTo(x + s * 21, ey - 23); c.lineTo(x + s * 37, ey - 36); c.moveTo(x + s * 26, ey - 10); c.lineTo(x + s * 42, ey - 18) })
    }
    // brows
    const b = ({ sad: -17, cry: -20, worried: -16, scared: -13, angry: 20, smug: 7, shock: 0, tender: -7 } as Record<string, number>)[e] ?? -2
    const up = ['shock', 'scared'].includes(e) ? 78 : 62
    line(o.old ? 17 : 10, () => { c.moveTo(cx + s * (ex - 28), ey - up + b); c.quadraticCurveTo(cx + s * ex, ey - up - 9 + b * 0.2, cx + s * (ex + 28), ey - up - b * 0.6) }, o.old ? '#f4efe6' : '#4a3028')
  }
  // mouth
  const my = 342
  const open = (w: number, h: number, tongue = true) => {
    c.fillStyle = '#6d1f26'; c.beginPath(); c.moveTo(cx - w, my - 4); c.quadraticCurveTo(cx, my + 8, cx + w, my - 4); c.quadraticCurveTo(cx + w * 0.8, my + h, cx, my + h); c.quadraticCurveTo(cx - w * 0.8, my + h, cx - w, my - 4); c.fill()
    if (tongue) { c.save(); c.clip(); c.fillStyle = '#ef7077'; c.beginPath(); c.ellipse(cx, my + h, w * 0.62, h * 0.45, 0, 0, 7); c.fill(); c.restore() }
  }
  const low = ['sad', 'cry', 'worried', 'scared'].includes(e)
  if (o.talk > 0.12) { if (low || e === 'angry' || e === 'shock') { c.fillStyle = '#6d1f26'; c.beginPath(); c.ellipse(cx, my + 8, 17 + 13 * o.talk, 7 + 24 * o.talk, 0, 0, 7); c.fill() } else open(30 + 12 * o.talk, 12 + 40 * o.talk) }
  else if (e === 'laugh') open(52, 58)
  else if (e === 'happy' || e === 'love' || e === 'wink') line(11, () => c.arc(cx, my - 30, 42, PI * 0.18, PI * 0.82))
  else if (e === 'shock') { c.fillStyle = '#6d1f26'; c.beginPath(); c.ellipse(cx, my + 12, 20, 28, 0, 0, 7); c.fill() }
  else if (e === 'scared') { c.fillStyle = '#fff'; c.fillRect(cx - 42, my - 8, 84, 28); line(8, () => { c.roundRect(cx - 42, my - 8, 84, 28, 8); for (const k of [-21, 0, 21]) { c.moveTo(cx + k, my - 8); c.lineTo(cx + k, my + 20) } }) }
  else if (e === 'cry') line(10, () => { c.moveTo(cx - 40, my + 10); for (let i = 1; i <= 8; i++) c.lineTo(cx - 40 + i * 10, my + 10 + (i % 2 ? -11 : 3)) })
  else if (e === 'sad' || e === 'worried') line(11, () => c.arc(cx, my + 42, 36, PI * 1.2, PI * 1.8))
  else if (e === 'angry') line(12, () => { c.moveTo(cx - 32, my + 12); c.quadraticCurveTo(cx, my - 12, cx + 32, my + 12) })
  else if (e === 'smug') line(11, () => { c.moveTo(cx - 26, my + 2); c.quadraticCurveTo(cx + 14, my + 18, cx + 40, my - 10) })
  else if (e === 'calm' || e === 'tender' || e === 'sleepy') line(10, () => c.arc(cx, my - 20, 28, PI * 0.24, PI * 0.76))
  else line(10, () => { c.moveTo(cx - 24, my + 2); c.lineTo(cx + 24, my + 2) })
  // tears
  if (e === 'cry') for (const s of [-1, 1]) for (let k = 0; k < 3; k++) {
    const y = ey + 44 + ((o.t * 1.3 + k / 3) % 1) * 130, r = 10 + 7 * ((o.t * 1.3 + k / 3) % 1)
    c.fillStyle = '#8fd3ee'; c.beginPath(); c.arc(cx + s * ex, y, r, 0, 7); c.fill(); c.fillStyle = '#d8f3ff'; c.beginPath(); c.arc(cx + s * ex - 3, y - 4, r * 0.35, 0, 7); c.fill()
  }
}

function hair(style: string, color: string): G {
  const g = new T.Group(), m = mat(color, { rough: 0.5 }), W = 1.56, add = (o: G) => g.add(o)
  const cap = (drop = 0.5, back = 1.0) => { add(at(box(W, 0.5, 1.5, m, 0.2), 0, 1.16, -0.02)); add(at(box(W, back, 0.42, m, 0.16), 0, 1.2 - back / 2, -0.56)); for (const s of [-1, 1]) add(at(box(0.16, drop, 1.0, m, 0.07), s * 0.74, 1.14 - drop / 2, -0.22)) }
  const fringe = (n: number, y: number, size: number, seed: number) => { for (let i = 0; i < n; i++) add(at(box(W / n + 0.12, size * (0.8 + 0.5 * rnd(i + seed)), 0.2, m, 0.09), (i - (n - 1) / 2) * (W / n), y, 0.69, 0, 0, (rnd(i * 3 + seed) - 0.5) * 0.5)) }
  if (style === 'spiky') { cap(0.55); fringe(5, 1.08, 0.34, 3); for (let i = 0; i < 11; i++) { const a = i / 11 * 2 * PI, r = i % 2 ? 0.52 : 0.3; add(at(cone(0.24, 0.62, m, 10), Math.cos(a) * r, 1.5, Math.sin(a) * r * 0.9, Math.sin(a) * 0.75, 0, -Math.cos(a) * 0.75)) } }
  else if (style === 'short') { cap(0.5); fringe(4, 1.1, 0.28, 8) }
  else if (style === 'side') { cap(0.5); for (let i = 0; i < 4; i++) add(at(box(0.62, 0.3, 0.26, m, 0.12), -0.5 + i * 0.32, 1.14 + i * 0.05, 0.64, 0, 0, -0.32)) }
  else if (style === 'long') { cap(1.5, 1.95); fringe(3, 1.1, 0.3, 5); for (const s of [-1, 1]) add(at(box(0.3, 1.75, 0.62, m, 0.13), s * 0.78, 0.42, 0.14, 0, 0, s * 0.03)) }
  else if (style === 'bob') { cap(0.95, 1.1); fringe(4, 1.1, 0.34, 11); for (const s of [-1, 1]) add(at(box(0.26, 1.05, 0.9, m, 0.12), s * 0.76, 0.72, 0.06)) }
  else if (style === 'ponytail') { cap(0.6); fringe(3, 1.1, 0.3, 2); add(at(ball(0.24, m), 0, 1.26, -0.9)); add(at(box(0.44, 1.25, 0.4, m, 0.19), 0, 0.62, -1.08, 0.18)) }
  else if (style === 'pigtails') { cap(0.6); fringe(4, 1.1, 0.3, 7); for (const s of [-1, 1]) { add(at(ball(0.16, '#ff5d73'), s * 0.86, 0.95, -0.1)); add(at(box(0.36, 0.95, 0.36, m, 0.17), s * 1.04, 0.5, -0.1, 0, 0, s * 0.28)) } }
  else if (style === 'bun') { cap(0.6); fringe(2, 1.14, 0.24, 4); add(at(ball(0.42, m), 0, 1.72, -0.18)) }
  else if (style === 'curly') { cap(0.6); for (let i = 0; i < 26; i++) { const a = i * 2.4, r = 0.78 * Math.sqrt(i / 26); add(at(ball(0.27, m), Math.cos(a) * r, 1.42 - r * 0.22, Math.sin(a) * r * 0.95)) } for (const s of [-1, 1]) for (let i = 0; i < 4; i++) add(at(ball(0.23, m), s * 0.76, 1.05 - i * 0.2, -0.3 + 0.2 * (i % 2))) }
  else if (style === 'balding') { for (const s of [-1, 1]) add(at(box(0.18, 0.5, 1.1, m, 0.08), s * 0.74, 0.85, -0.16)); add(at(box(1.5, 0.5, 0.22, m, 0.1), 0, 0.85, -0.66)) }
  return g
}

function extras(list: string[], o: Look): { head: G; body: G } {
  const head = new T.Group(), body = new T.Group(), h = (x: G) => head.add(x), b = (x: G) => body.add(x), fur = mat(o.hair_color, { rough: 0.5 })
  for (const e of list) {
    if (e === 'glasses') { for (const s of [-1, 1]) h(at(ring(0.25, 0.035, '#232026'), s * 0.27, 0.66, 0.69)); h(at(box(0.1, 0.05, 0.05, '#232026', 0.02), 0, 0.68, 0.7)) }
    if (e === 'sunglasses') { for (const s of [-1, 1]) h(at(box(0.48, 0.3, 0.08, '#17171c', 0.05), s * 0.28, 0.66, 0.7)); h(at(box(0.2, 0.07, 0.06, '#17171c', 0.02), 0, 0.73, 0.7)) }
    if (e === 'mustache') for (const s of [-1, 1]) h(at(box(0.36, 0.17, 0.16, fur, 0.08), s * 0.16, 0.41, 0.72, 0, 0, s * -0.22))
    if (e === 'beard') { h(at(box(1.5, 0.52, 0.5, fur, 0.2), 0, 0.12, 0.5)); for (const s of [-1, 1]) h(at(box(0.16, 0.7, 0.5, fur, 0.07), s * 0.74, 0.45, 0.35)); for (const s of [-1, 1]) h(at(box(0.36, 0.16, 0.14, fur, 0.07), s * 0.17, 0.42, 0.74, 0, 0, s * -0.16)) }
    if (e === 'cap' || e === 'chef_hat' || e === 'sailor_hat' || e === 'police_hat') {
      const c = { cap: '#e5484d', chef_hat: '#ffffff', sailor_hat: '#ffffff', police_hat: '#27386e' }[e]
      if (e === 'chef_hat') { h(at(cyl(0.72, 0.7, 0.45, c), 0, 1.5, 0)); for (let i = 0; i < 6; i++) h(at(ball(0.4, c), Math.cos(i) * 0.42, 1.88, Math.sin(i) * 0.42)) }
      else if (e === 'sailor_hat') { h(at(cyl(0.82, 0.76, 0.22, '#27386e'), 0, 1.4, 0)); h(at(cyl(0.98, 0.84, 0.3, c), 0, 1.62, 0)); h(at(box(1.0, 0.07, 0.5, '#1b2340', 0.03), 0, 1.34, 0.78, 0.25)); h(at(ball(0.11, '#f5c542'), 0, 1.46, 0.8)) }
      else { h(at(box(1.64, 0.5, 1.56, c, 0.24), 0, 1.3, 0)); h(at(box(1.2, 0.09, 0.7, shade(c, 0.8), 0.04), 0, 1.16, 0.95, 0.1)) }
    }
    if (e === 'beanie' || e === 'santa_hat') { const c = e === 'beanie' ? '#3f7fd0' : '#e23b3b'; h(at(box(1.66, 0.3, 1.58, '#fbf7ee', 0.14), 0, 1.16, 0)); h(at(cyl(0.44, 0.8, 0.5, c), 0, 1.5, 0)); h(at(ball(0.2, '#fbf7ee'), 0, 1.84, 0)) }
    if (e === 'party_hat') { h(at(cone(0.5, 1.0, '#5b8def'), 0, 1.85, 0)); h(at(ball(0.14, '#ffd24a'), 0, 2.36, 0)); for (let i = 0; i < 5; i++) h(at(ball(0.07, '#ffd24a'), Math.cos(i * 2.4) * (0.42 - i * 0.05), 1.5 + i * 0.16, Math.sin(i * 2.4) * (0.42 - i * 0.05))) }
    if (e === 'crown') { h(at(cyl(0.66, 0.6, 0.3, mat('#f6c445', { metal: 0.3, rough: 0.35 })), 0, 1.5, 0)); for (let i = 0; i < 7; i++) h(at(cone(0.14, 0.34, mat('#f6c445', { metal: 0.3, rough: 0.35 })), Math.cos(i / 7 * 2 * PI) * 0.56, 1.78, Math.sin(i / 7 * 2 * PI) * 0.56)) }
    if (e === 'bow') { for (const s of [-1, 1]) h(at(cone(0.24, 0.42, '#ff6b9a'), s * 0.24 + 0.4, 1.5, 0.3, 0, 0, s * PI / 2)); h(at(ball(0.12, '#ff4d86'), 0.4, 1.5, 0.3)) }
    if (e === 'headphones') { h(at(ring(0.84, 0.07, '#2c2c36'), 0, 0.72, 0)); for (const s of [-1, 1]) h(at(cyl(0.28, 0.28, 0.2, '#ff5d73'), s * 0.88, 0.66, 0, 0, 0, PI / 2)) }
    if (e === 'halo') h(at(ring(0.55, 0.06, mat('#ffe9a0', { glow: 1.4 })), 0, 1.95, 0, PI / 2))
    if (e === 'scarf') { const c = '#e23b3b'; b(at(box(1.75, 0.42, 1.25, c, 0.18), 0, 1.96, 0)); b(at(box(0.46, 1.15, 0.16, c, 0.06), 0.34, 1.35, 0.6)); b(at(box(0.44, 0.12, 0.17, '#fbf7ee', 0.03), 0.34, 0.9, 0.6)) }
    if (e === 'apron') { b(at(box(1.5, 1.55, 0.06, '#fbf7ee', 0.03), 0, 0.72, 0.54)); b(at(box(0.7, 0.34, 0.08, '#f1e6d2', 0.03), 0, 0.5, 0.57)) }
    if (e === 'tie') b(at(box(0.26, 1.15, 0.07, '#d93f4c', 0.03), 0, 1.15, 0.54))
    if (e === 'suspenders') for (const s of [-1, 1]) b(at(box(0.18, 1.78, 1.08, '#c9372c', 0.05), s * 0.55, 0.92, 0))
    if (e === 'backpack') { b(at(box(1.3, 1.35, 0.55, '#3e8e7e', 0.18), 0, 1.05, -0.78)); b(at(box(0.9, 0.5, 0.2, '#327467', 0.08), 0, 0.7, -1.08)) }
    if (e === 'stethoscope') { b(at(ring(0.45, 0.05, '#2c2c36'), 0, 1.6, 0.36, 0.5)); b(at(ball(0.13, '#aab3c0'), 0.1, 1.0, 0.58)) }
    if (e === 'badge') b(at(cyl(0.16, 0.16, 0.06, mat('#f6c445', { metal: 0.3, rough: 0.35 }), 5), 0.5, 1.35, 0.54, PI / 2))
    if (e === 'wings') for (const s of [-1, 1]) for (let i = 0; i < 4; i++) b(at(box(0.32, 1.3 - i * 0.18, 0.12, mat('#ffffff', { glow: 0.25 }), 0.06), s * (0.7 + i * 0.3), 1.5 - i * 0.08, -0.65, 0, 0, s * (-0.4 - i * 0.18)))
  }
  return { head, body }
}

type Limb = { x: number; y: number; z: number }
const limb = (x = 0, y = 0, z = 0): Limb => ({ x, y, z })
export type Pose = { x: number; y: number; z: number; ry: number; rx: number; rz: number; head: Limb; la: Limb; ra: Limb; ll: Limb; rl: Limb; squash: number; spin?: number; tip?: number }

export class Avatar {
  root = new T.Group(); body = new T.Group(); head = new T.Group(); la = new T.Group(); ra = new T.Group(); ll = new T.Group(); rl = new T.Group(); hand = new T.Group()
  private canvas = document.createElement('canvas'); private tex: T.CanvasTexture; private last = ''; private costume = new T.Group(); private costumeBody = new T.Group(); private held: G | null = null; private heldName = ''
  look: Look; seed: number; scale = 1; hairPiece: G
  constructor(public id: string, look: Partial<Look>) {
    const o: Look = this.look = { skin: '#f3b98b', hair: 'short', hair_color: '#5b3424', top: '#3f7fd0', pattern: 'plain', pattern_color: '#fbf7ee', bottom: 'trousers', bottom_color: '#2e3f77', extra: [], build: 'adult', ...look }
    this.seed = [...id].reduce((a, c) => a * 31 + c.charCodeAt(0), 7) % 997
    const skin = mat(o.skin), top = mat(o.top), trim = mat(o.pattern_color), pants = mat(o.bottom_color), shoe = mat(shade(o.bottom === 'skirt' || o.bottom === 'dress' ? o.top : o.bottom_color, 0.45))
    // torso, hips at y 0
    this.body.add(at(box(1.95, 1.9, 1.02, top, 0.13), 0, 0.95, 0))
    if (o.build === 'round') this.body.add(at(ball(0.98, top), 0, 0.72, 0.28).translateZ(0))
    this.body.add(at(box(2.0, 0.16, 1.07, o.pattern === 'plain' ? mat(shade(o.top, 0.82)) : trim, 0.06), 0, 0.08, 0))
    if (o.pattern === 'stripes') for (const y of [0.55, 1.0, 1.45]) this.body.add(at(box(1.98, 0.2, 1.05, trim, 0.05), 0, y, 0))
    if (o.pattern === 'band') this.body.add(at(box(1.98, 0.56, 1.05, trim, 0.05), 0, 0.95, 0), ...[-2, -1, 0, 1, 2].map((i) => at(box(0.24, 0.24, 0.05, top, 0.03), i * 0.37, 0.95, 0.525, 0, 0, PI / 4)))
    if (o.pattern === 'star') this.body.add(at(slab(star(0.42, 0.19), 0.05, trim, 0.02), 0, 1.0, 0.55))
    if (o.pattern === 'heart') this.body.add(at(slab(heart(0.38), 0.05, trim, 0.02), 0, 0.98, 0.55))
    if (o.pattern === 'buttons') this.body.add(...[0.5, 0.95, 1.4].map((y) => at(ball(0.08, trim), 0, y, 0.52)), at(box(0.42, 0.36, 0.05, mat(shade(o.top, 0.86)), 0.03), 0.5, 1.32, 0.52))
    if (o.pattern === 'vest') this.body.add(at(box(0.5, 1.7, 0.06, trim, 0.03), 0, 1.0, 0.51))
    if (o.bottom === 'skirt' || o.bottom === 'dress') { const c = o.bottom === 'dress' ? top : pants; const k = new T.Mesh(new T.CylinderGeometry(1.05, 1.5, 1.15, 4, 1), c); k.rotation.y = PI / 4; const w = group(k); w.scale.set(1.0, 1, 0.66); k.castShadow = k.receiveShadow = true; this.body.add(at(w, 0, -0.45, 0)) }
    const arm = (g: T.Group, s: number) => {
      const sleeve = o.pattern === 'vest' ? trim : top
      g.add(at(box(0.84, 1.18, 0.88, sleeve, 0.13), 0, -0.44, 0), at(box(0.9, 0.16, 0.94, o.pattern === 'plain' ? mat(shade(o.top, 0.82)) : trim, 0.06), 0, -1.04, 0), at(box(0.8, 0.66, 0.84, skin, 0.15), 0, -1.38, 0))
      if (o.pattern === 'stripes' || o.pattern === 'band') g.add(at(box(0.87, 0.2, 0.91, trim, 0.05), 0, -0.48, 0))
      this.body.add(at(g, s * 1.41, 1.68, 0))
    }
    arm(this.la, 1); arm(this.ra, -1)
    this.ra.add(at(this.hand, 0, -1.72, 0))
    const leg = (g: T.Group, s: number) => {
      const bare = o.bottom === 'skirt' || o.bottom === 'dress' || o.bottom === 'shorts'
      g.add(at(box(0.93, 1.72, 0.96, bare ? skin : pants, 0.12), 0, -0.86, 0), at(box(0.97, 0.42, 1.08, shoe, 0.13), 0, -1.55, 0.05))
      if (o.bottom === 'shorts') g.add(at(box(0.98, 0.75, 1.0, pants, 0.1), 0, -0.4, 0))
      at(g, s * 0.49, 0, 0)
    }
    leg(this.ll, 1); leg(this.rl, -1)
    // head, chin at y 0
    this.head.add(at(box(1.46, 1.32, 1.36, skin, 0.27), 0, 0.66, 0))
    if (o.extra.includes('big_nose')) this.head.add(at(ball(0.15, mat(shade(o.skin, 0.93))), 0, 0.5, 0.74))
    this.hairPiece = hair(o.hair, o.hair_color); this.head.add(this.hairPiece)
    const ex = extras(o.extra, o); this.head.add(ex.head, this.costume); this.body.add(ex.body, this.costumeBody, at(this.head, 0, 1.97, 0))
    this.hatCheck(o.extra)
    this.canvas.width = this.canvas.height = 512
    this.tex = new T.CanvasTexture(this.canvas); this.tex.colorSpace = T.SRGBColorSpace; this.tex.anisotropy = 8
    const fm = painted(this.tex, { alpha: true }); fm.polygonOffset = true; fm.polygonOffsetFactor = -2
    const f = plane(1.3, 1.3, fm); f.castShadow = false; this.head.add(at(f, 0, 0.64, 0.686))
    this.root.add(this.body, this.ll, this.rl)
    this.scale = { child: 0.74, teen: 0.9, adult: 1, tall: 1.1, round: 1.02, old: 0.95, baby: 0.5 }[o.build] ?? 1
    this.root.scale.setScalar(this.scale)
    if (o.build === 'child' || o.build === 'baby') this.head.scale.setScalar(1.18)
  }
  private hatCheck(list: string[]) { const covers = ['cap', 'chef_hat', 'sailor_hat', 'police_hat', 'beanie', 'santa_hat']; this.hairPiece.scale.y = list.some((x) => covers.includes(x)) ? 0.86 : 1 }
  wear(list: string[] = []) {
    this.costume.clear(); this.costumeBody.clear()
    const e = extras(list, this.look); this.costume.add(e.head); this.costumeBody.add(e.body); this.hatCheck([...this.look.extra, ...list])
  }
  carry(name = '', text = '') {
    if (name === this.heldName) return
    this.hand.clear(); this.held = null; this.heldName = name
    if (!name) return
    this.held = makeProp(name, text); this.hand.add(this.held)
  }
  get height() { return (1.72 + 1.97 + 1.55) * this.scale }
  express(emotion: string, t: number, talk: number, look = 0) {
    const blink = ((t * 0.9 + rnd(this.seed) * 5) % 3.1) < 0.11 && !['shock', 'scared'].includes(emotion)
    const mouth = Math.round(talk * 5) / 5, key = [emotion, blink, mouth, look, emotion === 'cry' ? Math.round(t * 30) : 0].join()
    if (key === this.last) return
    this.last = key
    const o = this.look
    face(this.canvas.getContext('2d')!, emotion, { blink, talk: mouth, look, t, freckles: o.extra.includes('freckles'), lashes: o.extra.includes('lashes'), cheeks: o.extra.includes('blush'), old: o.build === 'old' })
    this.tex.needsUpdate = true
  }
  set(p: Pose) {
    this.root.position.set(p.x, p.y + 1.76 * this.scale, p.z); this.root.rotation.set(p.tip ?? 0, p.ry, p.spin ?? 0, 'YXZ')
    this.body.rotation.set(p.rx, 0, p.rz)
    this.head.rotation.set(p.head.x, p.head.y, p.head.z)
    const l = (g: T.Group, v: Limb) => g.rotation.set(v.x, v.y, v.z, 'ZXY')
    l(this.la, p.la); l(this.ra, p.ra); l(this.ll, p.ll); l(this.rl, p.rl)
    this.body.scale.set(1 / Math.sqrt(p.squash), p.squash, 1 / Math.sqrt(p.squash))
    // the thing in the hand stays upright unless it is meant to follow the arm
    if (this.held) { this.hand.rotation.set(-p.ra.x - p.rx, 0, -p.ra.z) }
  }
}
export const star = (R: number, r: number) => Array.from({ length: 10 }, (_, i) => { const a = i * PI / 5 + PI / 2, k = i % 2 ? r : R; return [Math.cos(a) * k, Math.sin(a) * k] as [number, number] })
export function heart(s: number) { const h = new T.Shape(); h.moveTo(0, -s); h.bezierCurveTo(-s * 1.5, 0, -s * 1.1, s * 1.05, 0, s * 0.42); h.bezierCurveTo(s * 1.1, s * 1.05, s * 1.5, 0, 0, -s); return h }

/** Where a character's body is, `t` seconds into a shot that lasts `dur`. */
export function pose(act: Act, base: { x: number; z: number; ry: number }, t: number, dur: number, seed: number, seated: number): Pose {
  const s = (f: number, ph = 0) => Math.sin(t * f + ph + seed), b = s(2.2) * 0.02
  const p: Pose = { x: base.x, y: 0, z: base.z, ry: base.ry, rx: 0, rz: 0, head: limb(b * 1.2, s(0.8) * 0.06), la: limb(0, 0, 0.1 + b), ra: limb(0, 0, -0.1 - b), ll: limb(), rl: limb(), squash: 1 + s(2.2) * 0.006 }
  const go = (amp: number, f: number) => { const k = Math.sin(t * f); p.ll.x = k * amp; p.rl.x = -k * amp; p.la.x = -k * amp * 0.9; p.ra.x = k * amp * 0.9; p.y = Math.abs(Math.cos(t * f)) * 0.13 * amp }
  const fwd = (d: number) => { p.x += Math.sin(base.ry) * d; p.z += Math.cos(base.ry) * d }
  const a = act.action, k = ease(t / 0.35), loop = Math.sin(t * 9)
  if (a === 'talk') { p.ra.x = -0.5 - 0.35 * Math.max(0, s(3.4)); p.la.x = -0.25 - 0.3 * Math.max(0, s(2.7, 2)); p.head.x = s(5) * 0.05; p.head.z = s(2.1) * 0.05 }
  else if (a === 'walk' || a === 'carry') { go(0.62, 7); fwd((t - dur * 0.55) * 1.7); if (a === 'carry') { p.la.x = p.ra.x = -1.25; p.la.z = -0.12; p.ra.z = 0.12 } }
  else if (a === 'run') { go(1.05, 13); p.rx = 0.2; fwd((t - dur * 0.55) * 4.4) }
  else if (a === 'sneak') { go(0.5, 4); p.rx = 0.28; p.head.x = -0.25; p.la.x = p.ra.x = -0.9; fwd((t - dur * 0.5) * 0.9) }
  else if (a === 'wave') { p.ra.z = -2.5 * k + Math.sin(t * 10) * 0.28; p.ra.x = 0; p.head.z = 0.08 }
  else if (a === 'point') { p.ra.x = -1.5 * k; p.ra.z = 0.06; p.rx = 0.05 * k }
  else if (a === 'cheer') { p.la.z = 2.6 + loop * 0.16; p.ra.z = -2.6 - loop * 0.16; p.y = Math.abs(Math.sin(t * 7)) * 0.34; p.head.x = -0.14; p.ll.z = 0.07; p.rl.z = -0.07 }
  else if (a === 'dance') { const q = Math.sin(t * 7.5), w = Math.sin(t * 3.75); p.rz = w * 0.13; p.ry += w * 0.35; p.la.z = 1.5 + q * 1.1; p.ra.z = -1.5 + q * 1.1; p.la.x = p.ra.x = -0.5; p.ll.x = Math.max(0, q) * -0.7; p.rl.x = Math.max(0, -q) * -0.7; p.y = Math.abs(q) * 0.2; p.head.z = -w * 0.16 }
  else if (a === 'jump') { const q = (t * 1.5) % 1, h = Math.sin(q * PI); p.y = h * 1.25; p.squash = 1 + (h - 0.35) * 0.13; p.la.z = 0.4 + h * 2; p.ra.z = -0.4 - h * 2; p.ll.x = -h * 0.45; p.rl.x = h * 0.3 }
  else if (a === 'cartwheel') { const q = clamp((t - 0.15) / Math.min(1.25, dur * 0.8)), e = ease(q), r = e * 2 * PI; p.rz = 0; p.x += mix(-1.5, 1.5, e); p.la.z = 2.75; p.ra.z = -2.75; p.ll.z = 0.5; p.rl.z = -0.5; p.y = Math.sin(e * PI) * 0.75; p.spin = -r }
  else if (a === 'hug' || a === 'run_hug') {
    const d = a === 'run_hug' ? clamp(t / 0.5) : 1, e = ease((t - (a === 'run_hug' ? 0.32 : -0.4)) / 0.28)
    if (d < 1) { go(1.0, 15); fwd(-(1 - out(d)) * 3.6); p.y += Math.sin(d * PI) * 0.25 }
    p.la = limb(mix(p.la.x, -1.28, e), 0, mix(0.35, -0.42, e)); p.ra = limb(mix(p.ra.x, -1.36, e), 0, mix(-0.35, 0.42, e)); p.head.z = mix(0, 0.17 * Math.sign(base.ry || 1), e); p.head.y = -0.1 * e; p.rx = 0.05 * e + s(1.6) * 0.012
  }
  else if (a === 'hold_up') { p.ra.x = -2.5 * k; p.head.x = -0.15 * k; p.ra.z = 0.05 }
  else if (a === 'offer') { p.la.x = p.ra.x = -1.3 * k; p.la.z = -0.18; p.ra.z = 0.18; p.rx = 0.06 * k }
  else if (a === 'open_arms') { p.la.z = 1.25 * k; p.ra.z = -1.25 * k; p.la.x = p.ra.x = -0.5 * k; p.head.x = -0.06 }
  else if (a === 'cry') { const j = Math.sin(t * 11) * 0.035; p.la.x = p.ra.x = -2.15; p.la.z = -0.42; p.ra.z = 0.42; p.head.x = 0.24 + j; p.rx = 0.12 + j }
  else if (a === 'kneel') { p.y = -0.95; p.ll.x = 0.05; p.rl.x = -1.5; p.ll.x = 1.45; p.rx = 0.05 }
  else if (a === 'look_up') { p.head.x = -0.42 * k; p.rx = -0.05 * k }
  else if (a === 'look_down') { p.head.x = 0.42 * k; p.rx = 0.06 * k }
  else if (a === 'shock') { const e = out(t / 0.18); p.y = Math.sin(clamp(t / 0.3) * PI) * 0.4; p.la.z = 1.0 * e; p.ra.z = -1.0 * e; p.la.x = p.ra.x = -0.7 * e; p.head.x = -0.12 * e; p.rx = -0.1 * e; p.head.y = 0 }
  else if (a === 'shrug') { p.la.z = 0.75 * k; p.ra.z = -0.75 * k; p.la.x = p.ra.x = -0.75 * k; p.head.z = 0.18 * k }
  else if (a === 'no') { p.head.y = Math.sin(t * 8.5) * 0.4 }
  else if (a === 'nod') { p.head.x = Math.sin(t * 8) * 0.17 + 0.05 }
  else if (a === 'think') { p.ra.x = -2.05 * k; p.ra.z = 0.35 * k; p.head.z = -0.14 * k; p.head.x = -0.1 }
  else if (a === 'write') { p.ra.x = -1.15 + Math.sin(t * 13) * 0.05; p.ra.z = 0.2 + Math.sin(t * 7) * 0.09; p.la.x = -1.1; p.la.z = -0.2; p.head.x = 0.3; p.rx = 0.12 }
  else if (a === 'knock') { p.ra.x = -1.7 + Math.max(0, Math.sin(t * 15)) * 0.3; p.rx = 0.05 }
  else if (a === 'push') { p.la.x = p.ra.x = -1.5; p.rx = 0.32; go(0.5, 6); p.la.x = p.ra.x = -1.7; fwd((t - dur / 2) * 0.7) }
  else if (a === 'float') { p.y = 1.1 + Math.sin(t * 1.5) * 0.25 + t * 0.12; p.la.z = 0.7 + s(1.4) * 0.2; p.ra.z = -0.7 - s(1.4) * 0.2; p.ll.x = s(1.3) * 0.25; p.rl.x = -s(1.3) * 0.25; p.rz = s(0.9) * 0.08 }
  else if (a === 'fall') { const e = ease(t / 0.55); p.rx = 0; p.y = -1.2 * e; p.tip = -1.5 * e; p.la.z = 0.9 * e; p.ra.z = -0.9 * e }
  else if (a === 'lie' || a === 'sleep') { p.tip = -PI / 2; p.y = -1.2; p.la = limb(-0.2, 0, 0.05); p.ra = limb(-0.2, 0, -0.05); p.head.x = 0.15 + b }
  else if (a === 'shiver') { p.x += Math.sin(t * 60) * 0.02; p.la.x = p.ra.x = -1.0; p.la.z = -0.5; p.ra.z = 0.5; p.head.x = 0.1; p.rx = 0.08 }
  else if (a === 'laugh') { p.rx = -0.08 + Math.abs(Math.sin(t * 9)) * 0.1; p.head.x = -0.16; p.la.x = p.ra.x = -0.85; p.la.z = -0.4; p.ra.z = 0.4; p.y = Math.abs(Math.sin(t * 9)) * 0.05 }
  else if (a === 'bow') { p.rx = 0.75 * k; p.head.x = 0.2 * k; p.ra.x = -0.5; p.ra.z = 0.5 }
  else if (a === 'clap') { const q = Math.abs(Math.sin(t * 12)) * 0.4; p.la.x = p.ra.x = -1.3; p.la.z = -0.55 + q; p.ra.z = 0.55 - q }
  else if (a === 'pet') { p.ra.x = -0.85; p.ra.z = Math.sin(t * 6) * 0.22; p.rx = 0.3; p.head.x = 0.25 }
  if (seated > 0 && !['lie', 'sleep', 'float', 'cartwheel', 'jump', 'run', 'walk', 'kneel'].includes(a)) { p.y = seated - 1.76 + 0.48; p.ll = limb(-1.52, 0, 0.06); p.rl = limb(-1.52, 0, -0.06) }
  if (a === 'sit' && !seated) { p.y = -1.28; p.ll = limb(-1.5, 0, 0.16); p.rl = limb(-1.5, 0, -0.16); p.la.x = p.ra.x = -0.35 }
  return p
}
export { FONT }
