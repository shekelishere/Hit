// Things people hold, and bigger things that stand on the set. Every prop is modelled here, nothing is downloaded.
import * as T from 'three'
import { heart } from './avatar'
import { FONT, PI, at, ball, box, clamp, cone, cyl, group, label, mat, paint, painted, plane, ring, slab, type G } from './kit'

const wood = '#a5683a', dark = '#6e4024', gold = () => mat('#f6c445', { metal: 0.25, rough: 0.35 }), steel = '#b9c2cf'

/** A clock face showing a time in minutes after twelve. `sweep` turns the red second hand. */
export function clock(r: number, minutes = 0, rim = '#d9921f'): G & { tell?: (m: number, s: number) => void } {
  const t = paint('clockface', 512, 512, (c) => {
    c.fillStyle = '#fff8e8'; c.fillRect(0, 0, 512, 512); c.fillStyle = '#2b2326'; c.textAlign = 'center'; c.textBaseline = 'middle'
    for (let i = 0; i < 60; i++) { c.save(); c.translate(256, 256); c.rotate(i * PI / 30); c.fillRect(i % 5 ? -2 : -5, -240, i % 5 ? 4 : 10, i % 5 ? 14 : 26); c.restore() }
    for (let i = 1; i <= 12; i++) { c.font = `900 ${i === 12 ? 66 : 50}px ${FONT}`; c.fillStyle = i === 12 ? '#e0392f' : '#2b2326'; c.fillText(String(i), 256 + Math.sin(i * PI / 6) * 180, 260 - Math.cos(i * PI / 6) * 180) }
  })
  const face = new T.Mesh(new T.CircleGeometry(r, 48), painted(t, { glow: 0.12 }))
  const hand = (w: number, h: number, c: string, z: number) => { const b = box(w, h, 0.03, c, 0.01); b.position.y = h * 0.42; return at(group(b), 0, 0, z) }
  const h = hand(r * 0.1, r * 0.55, '#2b2326', 0.09), m = hand(r * 0.07, r * 0.82, '#2b2326', 0.12), s = hand(r * 0.025, r * 0.86, '#e0392f', 0.15)
  const rimMesh = ring(r, r * 0.1, rim)
  const g: ReturnType<typeof clock> = group(at(cyl(r, r, 0.12, rim), 0, 0, 0, PI / 2), at(face, 0, 0, 0.07), rimMesh, h, m, s, at(ball(r * 0.06, '#e0392f'), 0, 0, 0.15))
  g.tell = (min, sec) => { h.rotation.z = -min * PI / 360; m.rotation.z = -(min % 60) * PI / 30; s.rotation.z = -Math.floor(sec) * PI / 30 }
  g.tell(minutes, 0)
  return g
}
const paper = (text: string, w: number, h: number, color = '#fffaf0') => group(box(w, h, 0.05, color, 0.02), at(label(text, w * 0.94, h * 0.9, '#3a3550', color, text.length > 24 ? 0.62 : 0.42), 0, 0, 0.032))
const petals = (c: string, r = 0.1) => group(...Array.from({ length: 6 }, (_, i) => at(ball(r, c), Math.cos(i * PI / 3) * r * 1.2, Math.sin(i * PI / 3) * r * 1.2, 0)), at(ball(r * 0.9, '#ffd24a'), 0, 0, 0.05))

/** What a hand can hold. The grip is at the origin. */
const HAND: Record<string, (text: string) => G> = {
  letter: (t) => at(paper(t || 'For you', 1.35, 1.0), 0, 0.3, 0.45),
  photo: () => at(group(box(1.0, 1.15, 0.06, '#fffaf0', 0.02), at(box(0.8, 0.75, 0.07, '#8fc6e8', 0.02), 0, 0.1, 0.01), at(box(0.3, 0.3, 0.05, '#f3b98b', 0.06), -0.14, 0.06, 0.06), at(box(0.3, 0.3, 0.05, '#e3a173', 0.06), 0.2, 0.02, 0.06)), 0, 0.35, 0.45),
  phone: () => at(group(box(0.5, 0.95, 0.09, '#23232b', 0.05), at(box(0.43, 0.8, 0.02, mat('#8fd8ff', { glow: 0.7 }), 0.02), 0, 0, 0.05)), 0, 0.3, 0.42),
  book: (t) => at(group(box(0.95, 1.2, 0.24, '#b23a48', 0.05), at(box(0.9, 1.1, 0.18, '#fffaf0', 0.02), 0.05, 0, 0), t ? at(label(t, 0.7, 0.4, '#ffe9b8', '#b23a48'), 0, 0.2, 0.125) : null), 0, 0.35, 0.42),
  flower: () => at(group(cyl(0.035, 0.035, 1.1, '#3d9a50'), at(petals('#ff6f91', 0.16), 0, 0.62, 0.02)), 0, 0.35, 0.4),
  flowers: () => at(group(at(cone(0.42, 0.95, '#fbe3c2'), 0, 0, 0, PI), ...[['#ff6f91', -0.25, 0.55], ['#ffd24a', 0.05, 0.72], ['#8f7bff', 0.3, 0.52], ['#ff9d5c', 0.02, 0.45]].map(([c, x, y]) => at(petals(c as string, 0.13), x as number, y as number, 0.15))), 0, 0.3, 0.45),
  cup: () => at(group(cyl(0.3, 0.24, 0.5, '#f4f0ff'), at(ring(0.15, 0.045, '#f4f0ff'), 0.34, 0, 0), at(cyl(0.26, 0.26, 0.03, '#7a4a2a'), 0, 0.25, 0)), 0, 0.3, 0.4),
  candle: () => at(group(cyl(0.13, 0.13, 0.7, '#fff3da'), at(cone(0.1, 0.3, mat('#ffb327', { glow: 2 })), 0, 0.55, 0), at(cyl(0.3, 0.3, 0.06, gold()), 0, -0.36, 0)), 0, 0.3, 0.4),
  lantern: () => at(group(at(ring(0.24, 0.035, '#39404e'), 0, 0.02, 0), at(cone(0.38, 0.26, '#39404e'), 0, -0.28, 0), at(cyl(0.26, 0.26, 0.55, mat('#ffcf66', { glow: 1.5 })), 0, -0.68, 0), at(cyl(0.36, 0.36, 0.1, '#39404e'), 0, -1.0, 0)), 0, 0, 0.35),
  key: () => at(group(ring(0.22, 0.065, gold()), at(box(0.11, 0.7, 0.1, gold(), 0.03), 0, 0.52, 0), at(box(0.26, 0.1, 0.1, gold(), 0.02), 0.14, 0.8, 0), at(box(0.2, 0.1, 0.1, gold(), 0.02), 0.12, 0.62, 0)), 0, 0.15, 0.4),
  gift: () => at(group(box(0.95, 0.8, 0.95, '#ef5350', 0.06), box(0.99, 0.84, 0.2, '#ffe08a', 0.02), box(0.2, 0.84, 0.99, '#ffe08a', 0.02), at(ball(0.16, '#ffe08a'), -0.16, 0.5, 0), at(ball(0.16, '#ffe08a'), 0.16, 0.5, 0)), 0, 0.3, 0.5),
  cake: () => at(group(at(cyl(0.72, 0.72, 0.08, '#fff'), 0, -0.28, 0), cyl(0.6, 0.6, 0.48, '#ffb3c7'), at(cyl(0.62, 0.62, 0.14, '#fff6ea'), 0, 0.22, 0), ...[0, 1, 2, 3, 4].map((i) => at(group(cyl(0.035, 0.035, 0.3, '#7fc6ff'), at(ball(0.065, mat('#ffb327', { glow: 2 })), 0, 0.2, 0)), Math.cos(i * 1.257) * 0.36, 0.42, Math.sin(i * 1.257) * 0.36))), 0, 0.3, 0.55),
  balloon: () => at(group(cyl(0.015, 0.015, 2.0, '#ffffff'), at(ball(0.55, mat('#ff4d5e', { rough: 0.25 })), 0, 1.5, 0)), 0, 1.0, 0.2),
  umbrella: () => at(group(at(cyl(0.05, 0.05, 2.6, '#5a4634'), 0, 1.0, 0), at(cone(1.75, 0.85, '#e5484d', 10), 0, 2.45, 0)), 0, 0, 0.3),
  teddy: () => at(group(at(ball(0.36, '#b07a48'), 0, 0, 0), at(ball(0.3, '#b07a48'), 0, 0.5, 0), ...[-1, 1].flatMap((s) => [at(ball(0.12, '#b07a48'), s * 0.22, 0.75, 0), at(ball(0.14, '#c08a58'), s * 0.32, 0.08, 0.1), at(ball(0.15, '#c08a58'), s * 0.2, -0.3, 0.16), at(ball(0.04, '#241a16'), s * 0.1, 0.55, 0.27)]), at(ball(0.11, '#e2bb8c'), 0, 0.45, 0.25)), 0, 0.3, 0.45),
  pizza: () => at(slab([[-0.45, 0.45], [0.45, 0.45], [0, -0.6]], 0.1, '#ffc94d', 0.05).add(at(box(1.05, 0.2, 0.24, '#c98032', 0.1), 0, 0.5, 0), ...[[-0.15, 0.2], [0.18, 0.1], [0, -0.2]].map(([x, y]) => at(cyl(0.11, 0.11, 0.05, '#d4402f'), x, y, 0.1, PI / 2))) as unknown as G, 0, 0.4, 0.4),
  ice_cream: () => at(group(at(cone(0.26, 0.75, '#d99a52'), 0, 0, 0, PI), at(ball(0.3, '#ff9fbd'), 0, 0.48, 0), at(ball(0.24, '#fff3da'), 0, 0.82, 0)), 0, 0.25, 0.4),
  apple: () => at(group(ball(0.3, '#e0392f'), at(cyl(0.03, 0.03, 0.2, dark), 0, 0.34, 0)), 0, 0.3, 0.4),
  bread: () => at(box(0.4, 1.9, 0.38, '#d9964a', 0.19), 0, 0.6, 0.25, 0, 0, 0.2),
  broom: () => at(group(cyl(0.05, 0.05, 3.0, wood), at(box(0.8, 0.6, 0.3, '#e3b657', 0.08), 0, -1.6, 0)), 0, 0.2, 0.25),
  suitcase: (t) => at(group(box(1.5, 1.15, 0.5, '#f0813a', 0.09), ...[-0.45, 0.45].map((x) => at(box(0.16, 1.18, 0.53, '#ffe3b5', 0.02), x, 0, 0)), at(box(0.5, 0.16, 0.14, dark, 0.05), 0, 0.66, 0), at(cyl(0.3, 0.3, 0.03, '#8fd0ee'), 0, 0, 0.26, PI / 2), t ? at(label(t, 0.5, 0.2, '#27386e', '#8fd0ee', 0.7), 0, 0, 0.285) : null), 0, -0.72, 0.1),
  bag: () => at(group(box(0.9, 1.0, 0.45, '#8a5a9e', 0.14), at(ring(0.28, 0.05, '#6b4480'), 0, 0.55, 0)), 0, -0.72, 0.1),
  sign: (t) => at(group(at(cyl(0.06, 0.06, 1.8, wood), 0, 0, -0.06), at(paper(t || 'HELLO', 2.0, 1.15), 0, 1.25, 0)), 0, 0.1, 0.4),
  calendar: (t) => at(group(box(1.55, 1.6, 0.08, '#fffaf0', 0.03), at(label(t || 'JANUARY', 1.5, 0.45, '#fffaf0', '#d9362f', 0.66), 0, 0.55, 0.05), ...Array.from({ length: 15 }, (_, i) => at(box(0.24, 0.24, 0.02, i % 7 ? '#dfe6ee' : '#ffc7bd', 0.02), -0.56 + (i % 5) * 0.28, 0.1 - Math.floor(i / 5) * 0.31, 0.05))), 0, 0.4, 0.5),
  bell: () => at(group(cyl(0.06, 0.06, 0.4, dark), at(cyl(0.14, 0.36, 0.45, gold()), 0, -0.4, 0), at(ball(0.09, dark), 0, -0.66, 0)), 0, 0.2, 0.4),
  camera: () => at(group(box(0.9, 0.6, 0.35, '#2c2c36', 0.06), at(cyl(0.22, 0.24, 0.3, '#4b4f5e'), 0, 0, 0.28, PI / 2), at(box(0.2, 0.12, 0.1, mat('#fff6cf', { glow: 0.5 }), 0.02), 0.28, 0.34, 0.08)), 0, 0.3, 0.45),
  watch: () => at(group(clock(0.36, 0, '#f6c445'), at(ring(0.1, 0.035, gold()), 0, 0.5, 0)), 0, 0.35, 0.5),
  clock: () => at(clock(0.75), 0, 0.5, 0.5),
  radio: () => at(group(box(1.1, 0.7, 0.4, '#3e9c93', 0.1), at(cyl(0.22, 0.22, 0.05, '#dff5ef'), -0.28, 0, 0.2, PI / 2), at(box(0.35, 0.14, 0.05, '#ffe08a', 0.02), 0.26, 0.12, 0.2), at(cyl(0.02, 0.02, 0.8, steel), 0.45, 0.65, 0, 0, 0, -0.3)), 0, 0.3, 0.45),
  coin: () => at(at(cyl(0.26, 0.26, 0.07, gold()), 0, 0, 0, PI / 2), 0, 0.3, 0.45),
  medicine: () => at(group(cyl(0.25, 0.25, 0.55, '#f08a32'), at(cyl(0.28, 0.28, 0.16, '#fff'), 0, 0.35, 0), at(box(0.44, 0.26, 0.1, '#fff', 0.02), 0, -0.02, 0.2)), 0, 0.3, 0.4),
  map: (t) => at(paper(t || 'MAP', 1.5, 1.0, '#f0dcae'), 0, 0.3, 0.45),
  microphone: () => at(group(cyl(0.07, 0.09, 0.8, '#2c2c36'), at(ball(0.18, steel), 0, 0.48, 0)), 0, 0.2, 0.4),
  hammer: () => at(group(cyl(0.06, 0.06, 1.3, wood), at(box(0.7, 0.28, 0.28, steel, 0.05), 0, 0.65, 0)), 0, 0.35, 0.35),
  fish: () => at(group(ball(0.34, '#64a7d8'), at(cone(0.26, 0.4, '#4b8cbd'), -0.45, 0, 0, 0, 0, -PI / 2), at(ball(0.05, '#1c1c22'), 0.18, 0.1, 0.27)), 0, 0.35, 0.4),
  egg: () => at(ball(0.28, '#fff3da'), 0, 0.3, 0.4),
  crown: () => at(group(cyl(0.45, 0.4, 0.25, gold()), ...Array.from({ length: 6 }, (_, i) => at(cone(0.1, 0.28, gold()), Math.cos(i * PI / 3) * 0.38, 0.24, Math.sin(i * PI / 3) * 0.38))), 0, 0.35, 0.45),
  heart: () => at(slab(heart(0.5), 0.2, mat('#ff3d5a', { glow: 0.35 }), 0.08), 0, 0.5, 0.5),
}
export const PROPS = Object.keys(HAND)
export const makeProp = (name: string, text = '') => (HAND[name] ?? HAND.letter)(text)

const legs = (w: number, d: number, h: number, c: string) => [[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([x, z]) => at(box(0.18, h, 0.18, c, 0.05), x * (w / 2 - 0.2), h / 2, z * (d / 2 - 0.2)))
export const table = (w = 3.4, d = 1.9, h = 1.9, c = wood, cloth = '') => group(at(box(w, 0.2, d, cloth || c, 0.07), 0, h, 0), cloth ? at(box(w + 0.06, 0.6, d + 0.06, cloth, 0.08), 0, h - 0.24, 0) : null, ...legs(w, d, h, dark))
export const chair = (c = '#d99a52') => group(at(box(1.5, 0.2, 1.4, c, 0.06), 0, 1.5, 0), at(box(1.5, 2.1, 0.2, c, 0.08), 0, 2.5, -0.65), ...legs(1.5, 1.4, 1.5, dark))
export const armchair = (c = '#dba02c') => group(at(box(3.0, 1.1, 2.2, c, 0.25), 0, 0.75, 0), at(box(3.0, 3.0, 0.7, c, 0.28), 0, 2.2, -0.95), ...[-1, 1].map((s) => at(box(0.65, 1.1, 2.2, c, 0.25), s * 1.45, 1.55, 0)))
export const bed = (c = '#5b9fd6', w = 3.6) => group(at(box(w, 0.9, 6.4, '#f5f2ee', 0.16), 0, 0.95, 0), at(box(w + 0.12, 0.5, 4.4, c, 0.18), 0, 1.3, 1.0), ...[-0.6, 0.7, 2.0].map((z) => at(box(w + 0.18, 0.12, 0.7, '#8fc4ea', 0.05), 0, 1.53, z)), at(box(2.4, 0.5, 1.2, '#ffffff', 0.22), 0, 1.5, -2.3), at(box(w + 0.3, 3.0, 0.3, '#eee7de', 0.14), 0, 1.5, -3.3), at(box(w + 0.3, 1.9, 0.3, '#eee7de', 0.14), 0, 0.95, 3.3))
export const tree = (c = '#3f9a55', snow = false) => group(at(cyl(0.3, 0.38, 1.4, dark), 0, 0.7, 0), ...[0, 1, 2].flatMap((i) => [at(cone(1.7 - i * 0.4, 1.9, c, 9), 0, 2.1 + i * 1.1, 0), snow ? at(cone(1.25 - i * 0.36, 1.0, '#f4f8ff', 9), 0, 2.66 + i * 1.1, 0) : null].filter(Boolean) as G[]))
export const oak = (c = '#55a84c', bare = false) => group(at(cyl(0.34, 0.5, 3.2, dark), 0, 1.6, 0), ...(bare ? [-0.9, -0.3, 0.4, 1.0].map((r) => at(cyl(0.08, 0.16, 2.4, dark), -Math.sin(r) * 1.1, 3.9, 0, 0, 0, r)) : [[0, 4.4, 0, 1.6], [-1.1, 3.8, 0.2, 1.15], [1.1, 3.9, 0, 1.2], [0.2, 3.7, 0.9, 1.1]].map(([x, y, z, r]) => at(ball(r, c), x, y, z))))
export const lamp = (lit: boolean) => group(at(cyl(0.1, 0.14, 4.6, '#333a4c'), 0, 2.3, 0), at(cyl(0.3, 0.3, 0.16, '#333a4c'), 0, 0.08, 0), at(box(0.62, 0.8, 0.62, mat('#ffd98a', { glow: lit ? 1.5 : 0.1 }), 0.08), 0, 4.95, 0), at(cone(0.6, 0.42, '#333a4c', 4), 0, 5.55, 0, 0, PI / 4))
export function house(c: string, roof: string, o: { lit: boolean; snow: boolean; seed: number }): G {
  const win = (x: number, y: number) => group(at(box(1.25, 1.45, 0.14, '#fff6e6', 0.04), x, y, 2.52), at(box(0.98, 1.18, 0.16, mat(o.lit ? '#ffd27a' : '#9fd0ee', { glow: o.lit ? 0.9 : 0.1 }), 0.02), x, y, 2.54), at(box(0.08, 1.2, 0.2, '#fff6e6', 0.01), x, y, 2.54), at(box(1.0, 0.08, 0.2, '#fff6e6', 0.01), x, y, 2.54))
  const gable = slab([[-3.3, 0], [3.3, 0], [0, 2.9]], 5.4, roof, 0.08)
  const door = o.seed % 3 - 1
  return group(at(box(6, 5.2, 5, c, 0.1), 0, 2.6, 0), at(gable, 0, 5.1, 0), o.snow ? at(slab([[-3.5, 0], [-3.2, 0], [0, 2.85], [3.2, 0], [3.5, 0], [0, 3.35]], 5.6, '#f4f8ff', 0.1), 0, 5.12, 0) : null,
    at(box(1.4, 2.6, 0.16, '#fff6e6', 0.04), door * 1.8, 1.3, 2.5), at(box(1.14, 2.4, 0.2, ['#d9483b', '#2f7f8f', '#e0a12e'][o.seed % 3], 0.04), door * 1.8, 1.2, 2.53), at(ball(0.08, gold()), door * 1.8 + 0.4, 1.2, 2.68),
    ...[-1.8, 0, 1.8].filter((x) => x !== door * 1.8).map((x) => win(x, 1.9)), win(-1.5, 4.1), win(1.5, 4.1), at(box(0.8, 1.9, 0.8, '#a04b3c', 0.05), 1.9, 7.1, -0.6))
}
export const car = (c = '#e5484d') => group(at(box(3.0, 1.1, 5.6, c, 0.3), 0, 1.05, 0), at(box(2.6, 1.1, 2.9, '#cfe9f7', 0.3), 0, 2.0, -0.2), at(box(2.64, 0.24, 2.7, c, 0.12), 0, 2.6, -0.2), ...[[-1, -1.7], [1, -1.7], [-1, 1.7], [1, 1.7]].map(([x, z]) => at(cyl(0.58, 0.58, 0.4, '#26262e'), x * 1.4, 0.58, z, 0, 0, PI / 2)), ...[-1, 1].map((x) => at(ball(0.22, mat('#fff3b8', { glow: 1 })), x * 1.0, 1.15, 2.75)))
export const van = (c: string, text: string) => group(at(box(7.2, 4.0, 3.0, c, 0.35), 0, 2.9, 0), at(box(1.6, 1.5, 3.04, '#bfe4f7', 0.15), -2.5, 3.4, 0), at(box(3.0, 1.6, 0.14, '#3a3550', 0.05), 1.0, 3.5, 1.48), at(box(3.4, 0.2, 1.1, '#fff6e6', 0.05), 1.0, 2.6, 1.8), at(slab([[-1.9, 0], [1.9, 0], [1.7, 0.5], [-1.7, 0.5]], 1.2, '#ff6f91', 0.03), 1.0, 4.35, 1.9), at(label(text || 'ICE CREAM', 3.4, 0.7, '#ffffff', '#ef5d84', 0.7), 1.0, 1.75, 1.53), ...[-2.3, 2.3].map((x) => at(cyl(0.72, 0.72, 3.1, '#26262e'), x, 0.75, 0, PI / 2)), at(cone(0.5, 1.2, '#d99a52'), 1.8, 5.5, 0, PI), at(ball(0.62, '#ff9fbd'), 1.8, 6.3, 0))
function pet(kind: 'dog' | 'cat', c: string): G {
  const g = group(at(box(1.0, 0.9, 1.7, c, 0.25), 0, 1.0, 0), at(box(0.95, 0.85, 0.85, c, 0.24), 0, 1.85, 0.85), ...[[-1, -0.6], [1, -0.6], [-1, 0.6], [1, 0.6]].map(([x, z]) => at(box(0.28, 0.7, 0.28, c, 0.1), x * 0.32, 0.35, z)),
    ...[-1, 1].map((s) => kind === 'dog' ? at(box(0.22, 0.6, 0.34, '#7a4a2a', 0.09), s * 0.52, 1.85, 0.8) : at(cone(0.2, 0.36, c, 4), s * 0.28, 2.38, 0.85, 0, PI / 4)), ...[-1, 1].map((s) => at(ball(0.08, '#1e1a1c'), s * 0.22, 1.95, 1.26)), at(box(0.46, 0.3, 0.3, '#fff0dc', 0.12), 0, 1.65, 1.3), at(ball(0.09, '#1e1a1c'), 0, 1.78, 1.46))
  const tail = at(group(at(box(0.18, 0.95, 0.18, c, 0.08), 0, 0.42, 0)), 0, 1.3, -0.85, -0.5); tail.name = 'tail'; g.add(tail)
  return g
}
/** Bigger things that can stand beside the people in a shot. */
const BIG: Record<string, (text: string) => G> = {
  none: () => group(),
  fridge: () => group(at(box(2.5, 1.7, 2.1, '#74cf9d', 0.18), 0, 4.3, 0), at(box(2.5, 3.2, 2.1, '#74cf9d', 0.18), 0, 1.8, 0), at(box(0.12, 0.8, 0.16, '#fffaf0', 0.05), 0.95, 4.2, 1.12), at(box(0.12, 1.1, 0.16, '#fffaf0', 0.05), 0.95, 2.6, 1.12), at(slab(heart(0.22), 0.05, '#ef4050', 0.02), 0.2, 2.6, 1.08), at(box(0.5, 0.55, 0.03, '#fffaf0', 0.01), -0.55, 2.6, 1.08)),
  tv: () => group(at(table(3.2, 1.4, 1.1), 0, 0, 0), at(box(2.9, 2.1, 1.0, '#8a5a34', 0.16), 0, 2.3, 0), at(box(2.1, 1.6, 0.1, mat('#a9e4ff', { glow: 0.8 }), 0.14), -0.24, 2.3, 0.5), ...[2.7, 2.1].map((y) => at(cyl(0.15, 0.15, 0.1, '#ffe08a'), 1.12, y, 0.52, PI / 2)), ...[-0.4, 0.4].map((r) => at(cyl(0.03, 0.03, 1.3, steel), -r * 1.1, 3.9, 0, 0, 0, r))),
  piano: () => group(at(box(4.4, 3.4, 1.5, '#4b2c20', 0.1), 0, 1.7, -0.3), at(box(4.4, 0.3, 1.2, '#4b2c20', 0.06), 0, 1.9, 0.9), at(box(4.0, 0.12, 0.8, '#fffaf0', 0.02), 0, 2.1, 0.95), ...Array.from({ length: 11 }, (_, i) => at(box(0.13, 0.12, 0.46, '#1e1a1c', 0.02), -1.8 + i * 0.36, 2.2, 0.8))),
  record_player: () => group(at(box(3.0, 2.0, 1.7, wood, 0.08), 0, 1.0, 0), at(box(2.1, 0.35, 1.5, '#2f9488', 0.08), 0, 2.18, 0), at(cyl(0.64, 0.64, 0.06, '#1e1a1c'), -0.2, 2.4, 0), at(cyl(0.2, 0.2, 0.08, '#e0392f'), -0.2, 2.41, 0), at(box(0.06, 0.06, 0.9, steel, 0.02), 0.6, 2.5, 0.1, 0, 0.6)),
  mirror: () => group(at(box(2.3, 5.0, 0.3, '#c98f2e', 0.14), 0, 2.7, 0), at(box(1.9, 4.5, 0.1, mat('#cfeaf5', { rough: 0.08, metal: 0.5 }), 0.1), 0, 2.7, 0.14)),
  bathtub: () => group(at(box(4.6, 1.6, 2.4, '#ffffff', 0.5), 0, 1.2, 0), ...Array.from({ length: 14 }, (_, i) => at(ball(0.3 + (i % 3) * 0.1, '#eaf7ff'), -1.8 + (i % 7) * 0.6, 2.05, -0.5 + Math.floor(i / 7) * 0.9)), at(group(at(ball(0.34, '#ffd42e'), 0, 0, 0), at(ball(0.24, '#ffd42e'), 0.1, 0.4, 0), at(cone(0.1, 0.2, '#f08a32'), 0.38, 0.38, 0, 0, 0, -PI / 2)), 1.5, 2.45, 0.6)),
  door: () => group(at(box(3.0, 6.0, 0.3, '#fff3dd', 0.06), 0, 3.0, -0.1), at(box(2.5, 5.6, 0.3, '#c9452f', 0.06), 0, 2.8, 0), ...[1.5, 4.0].map((y) => at(box(1.7, 1.9, 0.12, '#b53a26', 0.05), 0, y, 0.15)), at(ball(0.16, gold()), 0.95, 2.7, 0.25)),
  grave: (t) => group(at(slab((() => { const s = new T.Shape(); s.moveTo(-1.1, 0); s.lineTo(-1.1, 1.9); s.absarc(0, 1.9, 1.1, PI, 0, true); s.lineTo(1.1, 0); return s })(), 0.45, '#8d94a5', 0.06), 0, 0, 0), at(label(t || 'IN LOVING\nMEMORY', 1.6, 0.9, '#3d4252', '#8d94a5', 0.62), 0, 1.7, 0.3), at(box(2.4, 0.16, 3.0, '#6a8f58', 0.07), 0, 0.06, 1.6), at(petals('#ff6f91', 0.13), -0.6, 0.35, 0.6), at(petals('#ffd24a', 0.13), 0.5, 0.35, 0.7)),
  tree: () => oak(), christmas_tree: () => { const g = tree('#2f8a4a'); for (let i = 0; i < 22; i++) { const y = 1.5 + i * 0.16, r = 1.5 * (1 - (y - 1.5) / 4.1) + 0.12; g.add(at(ball(0.13, mat(['#ff4d5e', '#ffd24a', '#6fc3ff'][i % 3], { glow: 0.7 })), Math.cos(i * 2.4) * r, y, Math.sin(i * 2.4) * r)) } g.add(at(ball(0.26, mat('#ffe27a', { glow: 1.6 })), 0, 5.4, 0)); return g },
  car: () => at(car(), 0, 0, 0), ice_cream_truck: (t) => van('#fff3e0', t), bus: (t) => group(at(box(9, 4.4, 3.0, '#f5b62e', 0.35), 0, 3.1, 0), ...[-3.2, -1.5, 0.2, 1.9].map((x) => at(box(1.3, 1.3, 3.06, '#bfe4f7', 0.1), x, 3.9, 0)), at(box(1.2, 3.2, 3.06, '#3a3550', 0.08), 3.6, 2.7, 0), at(label(t || 'TOWN BUS', 3.4, 0.6, '#3a3550', '#f5b62e', 0.8), -0.8, 2.3, 1.53), ...[-2.8, 2.4].map((x) => at(cyl(0.75, 0.75, 3.1, '#26262e'), x, 0.78, 0, PI / 2))),
  phone_booth: () => group(at(box(2.3, 0.5, 2.3, '#d9362f', 0.08), 0, 5.9, 0), at(box(2.2, 0.3, 2.2, '#d9362f', 0.06), 0, 0.15, 0), ...[[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([x, z]) => at(box(0.2, 5.6, 0.2, '#d9362f', 0.04), x, 3, z)), at(box(1.9, 5.3, 0.06, mat('#cdeeff', { alpha: 0.3 }), 0.02), 0, 3, -1), at(box(0.8, 1.1, 0.4, '#2c2c36', 0.08), 0, 3.3, -0.7), at(label('TELEPHONE', 1.9, 0.34, '#3a2020', '#fff6e6', 0.8), 0, 5.9, 1.16)),
  telephone: () => group(at(table(1.8, 1.4, 2.4), 0, 0, 0), at(box(1.0, 0.45, 0.8, '#d9362f', 0.15), 0, 2.74, 0), at(cyl(0.25, 0.25, 0.06, '#fffaf0'), 0, 2.9, 0.32, 0.9), at(box(1.3, 0.25, 0.3, '#b52a24', 0.12), 0, 3.15, 0)),
  well: () => group(at(cyl(1.5, 1.6, 1.8, '#9aa1b0', 14), 0, 0.9, 0), at(cyl(1.2, 1.2, 0.06, '#1e2436'), 0, 1.81, 0), ...[-1, 1].map((s) => at(box(0.22, 3.4, 0.22, dark, 0.05), s * 1.3, 2.6, 0)), at(slab([[-2, 0], [2, 0], [0, 1.2]], 2.4, '#c9452f', 0.06), 0, 4.2, 0), at(cyl(0.05, 0.05, 2.6, '#d9b27a'), 0, 3.6, 0, 0, 0, PI / 2)),
  statue: (t) => group(at(box(2.6, 1.6, 2.6, '#9aa1b0', 0.1), 0, 0.8, 0), at(box(1.4, 2.0, 0.9, '#b7bdc9', 0.14), 0, 4.0, 0), at(box(1.0, 0.95, 0.95, '#b7bdc9', 0.2), 0, 5.5, 0), at(box(1.3, 1.5, 0.8, '#b7bdc9', 0.1), 0, 2.3, 0), ...[-1, 1].map((s) => at(box(0.5, 1.8, 0.6, '#b7bdc9', 0.12), s * 0.98, 4.1, 0)), at(label(t || 'OUR HERO', 1.9, 0.6, '#3d4252', '#9aa1b0', 0.7), 0, 0.85, 1.32)),
  table: () => group(table(3.4, 1.9, 1.9, wood, '#c9362c'), ...[-0.9, 0.9].map((x) => at(cyl(0.45, 0.4, 0.08, '#fffaf0'), x, 2.14, 0.2)), at(HAND.candle(''), 0, 2.15, -0.5)),
  birthday_table: () => group(table(3.6, 1.9, 1.9, wood, '#5b8def'), at(at(HAND.cake(''), 0, 0, 0), 0, 2.42, 0.1)),
  empty_chair: () => chair(), armchair: () => armchair(), bed: () => bed(), crib: () => group(at(box(3.0, 0.5, 1.8, '#fff6e6', 0.1), 0, 1.2, 0), at(box(2.7, 0.4, 1.5, '#9fd6ef', 0.15), 0, 1.5, 0), ...Array.from({ length: 9 }, (_, i) => at(box(0.12, 2.0, 0.12, '#fff6e6', 0.04), -1.44 + i * 0.36, 2.0, 0.86)), at(box(3.0, 0.16, 0.16, '#fff6e6', 0.05), 0, 3.0, 0.86)),
  dog: () => pet('dog', '#d9964a'), cat: () => pet('cat', '#8c8f9e'), snowman: () => group(at(ball(1.3, '#f7fbff'), 0, 1.1, 0), at(ball(0.95, '#f7fbff'), 0, 2.9, 0), at(ball(0.7, '#f7fbff'), 0, 4.3, 0), at(cone(0.12, 0.6, '#f08a32'), 0, 4.3, 0.9, PI / 2), ...[-1, 1].map((s) => at(ball(0.09, '#1e1a1c'), s * 0.25, 4.5, 0.62)), ...[2.6, 3.0, 3.4].map((y) => at(ball(0.09, '#1e1a1c'), 0, y, 0.92)), at(cyl(0.5, 0.5, 0.7, '#2c2c36'), 0, 5.2, 0), at(cyl(0.8, 0.8, 0.1, '#2c2c36'), 0, 4.86, 0)),
  scarecrow: () => group(at(cyl(0.1, 0.1, 5, dark), 0, 2.5, 0), at(box(3.6, 0.6, 0.6, '#b3553a', 0.14), 0, 3.5, 0), at(box(1.3, 1.7, 0.8, '#b3553a', 0.14), 0, 3.0, 0), at(box(1.0, 1.0, 0.95, '#e8c687', 0.25), 0, 4.6, 0), ...[-1, 1].map((s) => at(ball(0.1, '#1e1a1c'), s * 0.24, 4.7, 0.48)), at(cyl(0.95, 0.95, 0.1, '#b98a3f'), 0, 5.05, 0), at(cone(0.55, 0.9, '#b98a3f'), 0, 5.5, 0)),
  boat: () => group(at(slab([[-2.6, 1.2], [-1.9, 0], [1.9, 0], [2.6, 1.2]], 1.7, '#c9452f', 0.1), 0, 0.1, 0), at(box(4.4, 0.16, 1.9, '#fff3dd', 0.05), 0, 1.3, 0), at(cyl(0.08, 0.08, 4, dark), 0, 3.2, 0), at(slab([[0, 0], [2.0, 0], [0, 3]], 0.06, '#fffaf0', 0.02), 0.15, 1.9, 0)),
  rocket: () => group(at(cyl(0.9, 1.1, 4.4, '#f4f6fb'), 0, 3.2, 0), at(cone(0.9, 1.7, '#e5484d'), 0, 6.2, 0), at(cyl(0.45, 0.45, 0.2, '#8fd0ee'), 0, 4.2, 0.95, PI / 2), ...[0, 1, 2].map((i) => at(box(0.2, 1.7, 1.2, '#e5484d', 0.08), Math.sin(i * 2.09) * 1.2, 1.3, Math.cos(i * 2.09) * 1.2, 0, i * 2.09))),
  mailbox: () => group(at(cyl(0.12, 0.12, 2.6, wood), 0, 1.3, 0), at(box(1.1, 1.0, 1.8, '#3f7fd0', 0.35), 0, 3.0, 0), at(box(0.1, 0.8, 0.3, '#e5484d', 0.03), 0.62, 3.4, 0.2)),
  candles: () => group(...Array.from({ length: 9 }, (_, i) => at(HAND.candle(''), (i % 5 - 2) * 0.7, 0.5 + (i % 2) * 0.1, Math.floor(i / 5) * 0.8))),
  boxes: () => group(at(box(2, 1.7, 1.8, '#c99a62', 0.05), 0, 0.85, 0), at(box(1.5, 1.3, 1.4, '#d9ae78', 0.05), 0.2, 2.35, 0, 0, 0.3), at(box(1.3, 1.2, 1.3, '#c99a62', 0.05), 1.8, 0.6, 0.3, 0, -0.3)),
  gifts: () => group(...[[0, 0, 0, 1.5], [1.4, 0, 0.3, 1.1], [-1.3, 0, 0.3, 1.2], [0.2, 1.24, 0, 1.0]].map(([x, y, z, s]) => { const g = HAND.gift(''); g.position.set(x, y + 0.42 * s, z); g.scale.setScalar(s); return g })),
  flower_patch: () => group(...Array.from({ length: 34 }, (_, i) => { const r = 0.35 + Math.sqrt(i) * 0.42, a = i * 2.4, h = 0.7 + (i * 7 % 5) * 0.17; return at(group(at(cyl(0.05, 0.05, h, '#3f9a55'), 0, h / 2, 0), at(petals(['#ff6f91', '#ffd24a', '#8a6fe0', '#ff8f4a', '#ffffff'][i % 5], 0.17), 0, h, 0)), Math.cos(a) * r, 0, Math.sin(a) * r * 0.6) })),
  rock: () => group(at(box(3.6, 2.2, 2.6, '#3b4050', 0.6), 0, 0.9, 0, 0, 0.3, 0.06), at(box(2.2, 2.0, 2.0, '#4a5063', 0.55), 0.7, 2.2, -0.2, 0, -0.4, -0.1), at(box(1.6, 1.0, 1.4, '#333847', 0.4), -1.9, 0.4, 0.8, 0, 0.7)),
  vines: () => group(...Array.from({ length: 5 }, (_, k) => Array.from({ length: 13 }, (_, i) => at(ball(0.3 + (i % 3) * 0.07, ['#2f9a4f', '#3fb061', '#27823f'][(i + k) % 3]), (k - 2) * 0.85 + Math.sin(i * 0.9 + k) * 0.36, 0.3 + i * 0.42, Math.cos(i * 1.1 + k) * 0.3))).flat(), ...Array.from({ length: 9 }, (_, i) => at(petals(['#ff6f91', '#ffd24a', '#ffffff'][i % 3], 0.17), (i * 1.7) % 4 - 1.9, 1 + i * 0.5, 0.55))),
  ladder: () => at(group(...[-1, 1].map((s) => at(box(0.18, 7.4, 0.18, wood, 0.05), s * 0.7, 3.7, 0)), ...Array.from({ length: 9 }, (_, i) => at(box(1.4, 0.14, 0.16, wood, 0.04), 0, 0.6 + i * 0.78, 0))), 0, 0, 0, -0.12),
  lamp_post: () => group(at(cyl(0.14, 0.2, 5.2, '#2f3548'), 0, 2.6, 0), at(box(0.9, 1.1, 0.9, mat('#ffd98a', { glow: 1.1 }), 0.1), 0, 5.6, 0), at(cone(0.75, 0.5, '#2f3548', 4), 0, 6.4, 0, 0, PI / 4)),
  star: () => at(slab(Array.from({ length: 10 }, (_, i) => { const r = i % 2 ? 0.62 : 1.4, a = PI / 2 + i * PI / 5; return [Math.cos(a) * r, Math.sin(a) * r] as [number, number] }), 0.5, mat('#ffe27a', { glow: 0.9 }), 0.1), 0, 1.5, 0, -0.15, 0.25, 0.12),
  moon: () => at(ball(1.5, mat('#fff3c4', { glow: 0.7 })), 0, 4.6, -0.6),
  wall_clock: () => at(clock(1.3), 0, 6, 0), bench: () => group(at(box(4.4, 0.2, 1.3, wood, 0.05), 0, 1.5, 0), at(box(4.4, 1.1, 0.2, wood, 0.05), 0, 2.5, -0.6), ...[-1.8, 1.8].map((x) => at(box(0.25, 1.5, 1.2, '#39404e', 0.05), x, 0.75, 0))),
}
export const FEATURES = Object.keys(BIG)
export const makeFeature = (name: string, text = '') => { const g = (BIG[name] ?? BIG.none)(text); g.name = name; return g }
/** Small life in things that move on their own. */
export function stir(g: G, t: number) {
  const tail = g.getObjectByName('tail'); if (tail) tail.rotation.z = Math.sin(t * 11) * 0.5
  if (g.name === 'rocket') { const k = clamp(t - 0.3, 0, 9); g.position.y = k * k * 2.2 }
  if (g.name === 'boat') { g.rotation.z = Math.sin(t * 1.6) * 0.06 }
}
export { plane }
