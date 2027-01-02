// The places a story can happen in. Each returns its scenery plus the light that belongs to it.
import * as T from 'three'
import { PI, at, ball, box, cone, cyl, group, label, mat, paint, painted, plane, rnd, slab, type G } from './kit'
import { star } from './avatar'
import { armchair, chair, clock, house, lamp, makeFeature, oak, table, tree } from './props'

export type Time = 'day' | 'sunset' | 'night'
export type SetOpts = { time: Time; weather: string; party: boolean; minutes: number; seed: number }
export type Scenery = { root: T.Group; inside: boolean; sky: T.Texture | T.Color; fog: [string, number, number]; key: [string, number]; fill: [string, string, number]; lamp?: [string, number, number, number, number]; live: ((t: number) => void)[] }
type Theme = { wall: string; low?: string; floor: string; tiles?: boolean; curtain?: string; rug?: [string, string]; picture?: boolean; warm?: string }

const sky = (top: string, low: string) => paint(`sky${top}${low}`, 8, 512, (c) => { const g = c.createLinearGradient(0, 0, 0, 512); g.addColorStop(0, top); g.addColorStop(0.72, low); c.fillStyle = g; c.fillRect(0, 0, 8, 512) })
const floorTex = (color: string, tiles: boolean) => paint(`floor${color}${tiles}`, 512, 512, (c) => {
  c.fillStyle = color; c.fillRect(0, 0, 512, 512)
  if (tiles) { c.strokeStyle = 'rgba(0,0,0,.13)'; c.lineWidth = 5; for (let i = 0; i <= 2; i++) { c.beginPath(); c.moveTo(i * 256, 0); c.lineTo(i * 256, 512); c.moveTo(0, i * 256); c.lineTo(512, i * 256); c.stroke() } }
  else for (let i = 0; i < 5; i++) { c.fillStyle = `rgba(${i % 2 ? '0,0,0' : '255,220,170'},${0.03 + 0.05 * rnd(i)})`; c.fillRect(i * 102.4, 0, 102.4, 512); c.fillStyle = 'rgba(0,0,0,.28)'; c.fillRect(i * 102.4, 0, 4, 512); c.fillRect(i * 102.4, 512 * rnd(i + 9), 102.4, 4) }
})
function ground(t: T.Texture, rx: number, ry: number) { const c = t.clone(); c.wrapS = c.wrapT = T.RepeatWrapping; c.repeat.set(rx, ry); c.needsUpdate = true; const p = plane(40, 30, painted(c)); p.castShadow = false; return at(p, 0, 0, 6, -PI / 2) }

function window_(o: SetOpts, live: Scenery['live'], curtain?: string): G {
  const night = o.time === 'night', snow = o.weather === 'snow'
  const view = paint(`view${o.time}${snow}`, 384, 448, (c) => {
    const g = c.createLinearGradient(0, 0, 0, 448); const [a, b] = night ? ['#141d55', '#3b4fa6'] : o.time === 'sunset' ? ['#f58d54', '#ffd596'] : ['#7cc7f2', '#dff3fd']
    g.addColorStop(0, a); g.addColorStop(1, b); c.fillStyle = g; c.fillRect(0, 0, 384, 448)
    for (let i = 0; i < 5; i++) { const x = i * 88 - 20, h = 90 + rnd(i) * 50; c.fillStyle = night ? '#27357a' : '#e5b58d'; c.fillRect(x, 448 - h, 78, h); c.fillStyle = snow ? '#eef4ff' : night ? '#1b2560' : '#b8644a'; c.beginPath(); c.moveTo(x - 10, 448 - h); c.lineTo(x + 39, 448 - h - 46); c.lineTo(x + 88, 448 - h); c.fill(); c.fillStyle = night ? '#ffd27a' : '#bfe4f7'; c.fillRect(x + 16, 448 - h + 24, 18, 24); c.fillRect(x + 46, 448 - h + 24, 18, 24) }
    if (night) { c.fillStyle = '#fff6d8'; c.beginPath(); c.arc(300, 82, 30, 0, 7); c.fill(); for (let i = 0; i < 22; i++) c.fillRect(rnd(i) * 384, rnd(i + 40) * 230, 4, 4) }
  })
  const g = group(at(plane(2.6, 3.1, painted(view, { glow: night ? 0.55 : 0.75 })), 0, 0, 0.03), ...[-1, 1].map((s) => at(box(0.24, 3.7, 0.24, '#fff8ea', 0.05), s * 1.42, 0, 0.06)), ...[-1, 1].map((s) => at(box(3.1, 0.24, 0.26, '#fff8ea', 0.05), 0, s * 1.72, 0.06)), at(box(0.12, 3.3, 0.14, '#fff8ea', 0.03), 0, 0, 0.08), at(box(2.8, 0.12, 0.14, '#fff8ea', 0.03), 0, 0.1, 0.08), at(box(3.4, 0.18, 0.5, '#fff8ea', 0.05), 0, -1.86, 0.16))
  if (snow) { const f = Array.from({ length: 16 }, (_, i) => { const b = ball(0.05, mat('#ffffff', { glow: 0.5 })); b.castShadow = false; g.add(b); return { b, i } }); live.push((t) => f.forEach(({ b, i }) => b.position.set((rnd(i) - 0.5) * 2.4 + Math.sin(t + i) * 0.1, 1.5 - ((rnd(i + 7) * 3 + t * (0.5 + rnd(i + 3) * 0.4)) % 3), 0.1))) }
  if (curtain) { g.add(at(cyl(0.08, 0.08, 6.0, '#8a5a34'), 0, 2.35, 0.34, 0, 0, PI / 2), ...[-1, 1].map((s) => at(ball(0.18, '#8a5a34'), s * 3, 2.35, 0.34)))
    for (const s of [-1, 1]) for (let i = 0; i < 4; i++) g.add(at(cyl(0.2, 0.22, 6.2, curtain, 12), s * (1.55 + i * 0.33), -0.85, 0.34 + (i % 2) * 0.09))
    const st = mat('#ffc94d', { glow: 0.2 }); for (const s of [-1, 1]) for (let i = 0; i < 6; i++) g.add(at(slab(star(0.14, 0.06), 0.02, st, 0), s * (1.5 + rnd(i) * 1.0), 1.7 - i * 0.95, 0.62)) }
  return g
}
function bunting(w = 13, y = 8.5, z = -4.2): G {
  const cs = ['#ff6b5e', '#ffd24a', '#56c785', '#5aa9f0', '#ff9a4d'], n = 15
  return group(...Array.from({ length: n }, (_, i) => { const u = i / (n - 1), x = (u - 0.5) * w, sag = Math.abs(((u * 3) % 1) - 0.5) * 1.4; return at(slab([[-0.3, 0], [0.3, 0], [0, -0.62]], 0.04, cs[i % 5], 0.01), x, y + sag - 0.5, z) }))
}
function room(o: SetOpts, th: Theme): Scenery {
  const live: Scenery['live'] = [], root = group(), night = o.time === 'night', cosy = th.warm ?? '#ffb066'
  const wall = at(box(30, 18, 0.4, th.wall, 0.02), 0, 8.6, -4.7)
  root.add(wall, ground(floorTex(th.floor, !!th.tiles), th.tiles ? 9 : 5, th.tiles ? 7 : 3))
  if (th.low) { root.add(at(box(26, 2.7, 0.12, th.low, 0.02), 0, 1.35, -4.46), at(box(26, 0.22, 0.24, '#fff8ea', 0.06), 0, 2.75, -4.42)); for (let i = -9; i <= 9; i++) root.add(at(box(0.06, 2.3, 0.05, 'rgb(190,170,150)', 0.01), i * 1.3, 1.4, -4.38)) }
  root.add(at(box(26, 0.45, 0.2, '#fff8ea', 0.05), 0, 0.22, -4.38), at(box(30, 0.6, 0.5, '#fff8ea', 0.14), 0, 13.2, -4.4), at(box(30, 0.3, 14, '#efe3cf', 0.02), 0, 13.6, 2))
  if (th.rug) root.add(at(cyl(4.3, 4.3, 0.05, th.rug[0], 48), 0, 0.03, 0.4), at(cyl(3.3, 3.3, 0.06, th.rug[1], 48), 0, 0.035, 0.4))
  if (th.curtain !== undefined) root.add(at(window_(o, live, th.curtain || undefined), -2.9, 5.9, -4.4))
  const c = clock(0.95, o.minutes); root.add(at(c, 2.3, 7.4, -4.35)); live.push((t) => c.tell!(o.minutes + Math.floor(t / 60), t))
  if (th.picture) root.add(at(box(1.5, 1.7, 0.14, '#d98a3a', 0.05), 4.9, 5.6, -4.4), at(box(1.2, 1.4, 0.16, '#8fc6e8', 0.02), 4.9, 5.6, -4.38), at(ball(0.32, '#f3b98b'), 4.9, 5.75, -4.35), at(box(0.8, 0.5, 0.2, '#4a78c0', 0.1), 4.9, 5.2, -4.3))
  if (o.party) root.add(bunting(13, 9.6))
  return { root, inside: true, sky: new T.Color(th.wall), fog: [th.wall, 60, 120], key: night ? ['#ffd9a8', 1.9] : ['#fff1da', 2.5], fill: night ? ['#ffd6a6', '#6a4a5e', 1.25] : ['#ffffff', '#c9a68a', 1.7], lamp: [cosy, night ? 34 : 12, -4, 6.5, 1.5], live }
}
function outside(o: SetOpts, floor = '', road = true): Scenery {
  const live: Scenery['live'] = [], snow = o.weather === 'snow', n = o.time === 'night'
  const grass = floor || (snow ? '#e8effb' : n ? '#4f8a5c' : '#7cc462')
  const g = plane(160, 160, mat(grass)); g.castShadow = false
  const root = group(at(g, 0, 0, 0, -PI / 2))
  if (road) { const r = plane(7.5, 160, mat(snow ? '#cfd8ea' : '#5b6072')); r.castShadow = false; root.add(at(r, 0, 0.02, 0, -PI / 2), ...[-1, 1].map((s) => at(box(1.8, 0.22, 90, snow ? '#f3f7ff' : '#c3c6d0', 0.08), s * 4.7, 0.1, -36)), ...Array.from({ length: 14 }, (_, i) => at(box(0.24, 0.03, 1.7, '#f6f2e4', 0.01), 0, 0.035, 8 - i * 4))) }
  if (n) for (let i = 0; i < 70; i++) { const s = ball(0.12 + rnd(i) * 0.12, mat('#ffffff', { glow: 1.2 })); s.castShadow = false; root.add(at(s, (rnd(i + 1) - 0.5) * 90, 22 + rnd(i + 2) * 45, -75)) }
  else for (let i = 0; i < 6; i++) root.add(at(group(...[0, 1, 2].map((k) => { const b = ball(2.6 - k * 0.6, mat('#ffffff', { glow: 0.35 })); b.castShadow = false; return at(b, (k - 1) * 2.7, 0, 0) })), (i - 2.5) * 13, 27 + rnd(i) * 9, -62))
  const a: Scenery = n ? { root, inside: false, sky: sky('#0b1440', '#3a4fb0'), fog: ['#2c3b8c', 34, 130], key: ['#b9c8ff', 1.7], fill: ['#8ea6ff', '#3c3a6c', 1.5], lamp: ['#ffb45c', 60, 3.4, 5.4, 2], live }
    : o.time === 'sunset' ? { root, inside: false, sky: sky('#7d5fb5', '#ffb37a'), fog: ['#ffb98a', 42, 150], key: ['#ffb878', 2.9], fill: ['#ffd0b0', '#8a6a8a', 1.4], live }
      : { root, inside: false, sky: snow ? sky('#8fb4d8', '#e6eff8') : sky('#3f9df0', '#c9ecff'), fog: [snow ? '#dfeaf5' : '#c6e6fa', 48, 170], key: ['#fff3dc', 3.1], fill: ['#eaf5ff', snow ? '#cdd8ec' : '#9dbb80', 1.7], live }
  if (o.weather === 'fog') a.fog = [n ? '#4a5793' : '#ccd5df', 9, 46]
  return a
}
const HOUSES = ['#e9b26b', '#d9776a', '#7fb6c9', '#9ac08a', '#e6d3a8', '#b79bcf'], ROOFS = ['#8a4a3a', '#4f5f86', '#6b4a6e', '#3f6b66']
function village(a: Scenery, o: SetOpts) {
  for (let i = 0; i < 5; i++) for (const s of [-1, 1]) { const k = o.seed + i * 2 + (s > 0 ? 1 : 0); a.root.add(at(house(HOUSES[k % 6], ROOFS[k % 4], { lit: o.time !== 'day', snow: o.weather === 'snow', seed: k }), s * 10.2, 0, -8 - i * 9, 0, -s * 0.9)); if (i < 4) a.root.add(at(lamp(o.time !== 'day'), s * 4.6, 0, -4 - i * 9), at(tree(o.weather === 'snow' ? '#3d7f6a' : '#4aa05a', o.weather === 'snow'), s * 6.9, 0, -3 - i * 9)) }
  return a
}
function tower(o: SetOpts, live: Scenery['live']): G {
  const c = clock(2.0, o.minutes, '#6b7285'); live.push((t) => c.tell!(o.minutes, t))
  return group(at(box(5.4, 15, 5, '#7d86a0', 0.14), 0, 7.5, 0), at(box(6.2, 0.7, 5.8, '#99a2ba', 0.15), 0, 10.2, 0), at(box(6.2, 0.7, 5.8, '#99a2ba', 0.15), 0, 15.4, 0), at(cone(4.6, 6, '#4467a8', 4), 0, 18.6, 0, 0, PI / 4), at(ball(0.4, mat('#ffd24a', { glow: 0.5 })), 0, 21.8, 0), at(c, 0, 12.8, 2.6), at(box(1.3, 2.3, 0.2, mat('#ffd27a', { glow: 0.9 }), 0.08), 0, 7, 2.5), at(box(2.2, 3.8, 0.3, '#5a3a28', 0.1), 0, 1.9, 2.5))
}
const shelf = (x: number, colors: string[], seed: number) => group(...[0, 1, 2, 3].map((i) => at(box(4.0, 0.16, 1.0, '#a5683a', 0.03), 0, 1.3 + i * 1.7, 0)), ...[-1, 1].map((s) => at(box(0.18, 7, 1.0, '#a5683a', 0.03), s * 2, 3.5, 0)), ...Array.from({ length: 28 }, (_, i) => { const h = 0.7 + rnd(i + seed) * 0.6; return at(box(0.34, h, 0.6, colors[Math.floor(rnd(i * 3 + seed) * colors.length)], 0.06), -1.7 + (i % 7) * 0.56, 1.4 + Math.floor(i / 7) * 1.7 + h / 2, 0.05) })).translateX(x).translateZ(-3.8)

export const SETS: Record<string, (o: SetOpts) => Scenery> = {
  street: (o) => village(outside(o), o),
  town_square: (o) => { const a = village(outside(o), o); a.root.add(at(tower(o, a.live), 0, 0, -24)); if (o.party) a.root.add(bunting(12, 9, -5)); return a },
  porch: (o) => { const a = outside(o, '', false); const k = o.seed % 6, lit = o.time !== 'day'
    a.root.add(at(box(22, 12, 0.5, HOUSES[k], 0.05), 0, 6, -4), ...Array.from({ length: 11 }, (_, i) => at(box(22, 0.06, 0.1, 'rgb(90,70,70)', 0.02), 0, 0.9 + i, -3.73)), at(box(9, 0.45, 4.4, o.weather === 'snow' ? '#eef4ff' : '#c9a06c', 0.1), 0, 0.02, -1.6), at(makeFeature('door'), 0, 0.25, -3.55), at(box(0.6, 0.9, 0.5, mat('#ffd98a', { glow: lit ? 1.6 : 0.15 }), 0.1), 2.5, 5.2, -3.4), at(slab([[-4.2, 0], [4.2, 0], [0, 2.4]], 2.6, ROOFS[k % 4], 0.1), 0, 7.2, -2.9), ...[-1, 1].map((s) => at(cyl(0.2, 0.2, 7, '#fff6e6'), s * 3.7, 3.7, -1.7)))
    if (o.weather === 'snow') for (let i = 0; i < 9; i++) a.root.add(at(cone(0.12, 0.5 + rnd(i) * 0.6, mat('#dff2ff', { glow: 0.2 })), -3.6 + i * 0.9, 6.9 - rnd(i) * 0.2, -1.6, PI))
    a.lamp = ['#ffb45c', lit ? 40 : 4, 2.5, 5, -1.5]; return a },
  living_room: (o) => { const a = room(o, { wall: '#d9734a', low: '#f3e3c7', floor: '#a9603a', curtain: '#2b3f9c', rug: ['#2f9488', '#ffeecb'] }); a.root.add(at(armchair('#e0a42c'), -5.2, 0, -1.6, 0, 0.5), at(table(2.0, 1.4, 2.2), 5.2, 0, -3), at(group(cyl(0.3, 0.4, 0.7, '#3e9c93'), at(cyl(0.55, 0.9, 1.0, mat('#ffe3a8', { glow: o.time === 'day' ? 0.2 : 1.1 })), 0, 0.85, 0)), 5.2, 2.65, -3)); return a },
  bedroom: (o) => { const a = room(o, { wall: '#5d76b8', low: '#dfe6f5', floor: '#9a6444', curtain: '#e9a53a', rug: ['#e57f70', '#ffe7d6'], picture: true }); a.root.add(shelf(6.6, ['#ef6b5a', '#ffd24a', '#6fc3ff', '#7fd08a'], 3)); return a },
  kitchen: (o) => { const a = room(o, { wall: '#3e5a92', low: '#f0dfc0', floor: '#a9623f', tiles: true, curtain: '#e39a3b' }); a.root.add(at(box(5.2, 2.6, 2.0, '#fff3dd', 0.08), 6.2, 1.3, -3.4), at(box(5.4, 0.25, 2.2, '#8a5a34', 0.06), 6.2, 2.7, -3.3), at(box(5, 2.2, 1.2, '#fff3dd', 0.08), 6.2, 6.6, -3.9), at(group(cyl(0.5, 0.5, 0.6, '#d9362f'), at(cyl(0.55, 0.55, 0.08, '#f0716a'), 0, 0.33, 0)), 5, 3.1, -3.3)); return a },
  bathroom: (o) => { const a = room(o, { wall: '#58bfc9', floor: '#e9f2f5', tiles: true, curtain: '', picture: true, warm: '#fff2dd' }); return a },
  hospital: (o) => { const a = room(o, { wall: '#7fb2d6', low: '#d8e9f4', floor: '#dfeaf2', tiles: true, curtain: '#3f7fb8', warm: '#e8f4ff' }); const r = mat('#e5343a'); a.root.add(at(box(1.5, 0.5, 0.16, r, 0.05), 4.7, 7.6, -4.35), at(box(0.5, 1.5, 0.16, r, 0.05), 4.7, 7.6, -4.35), at(cyl(0.05, 0.05, 6, '#b9c2cf'), -5.0, 3, -3), at(box(0.8, 1.2, 0.3, mat('#dff4ff', { alpha: 0.75 }), 0.12), -4.7, 5.6, -3)); return a },
  classroom: (o) => { const a = room(o, { wall: '#f0c46a', low: '#c98a4a', floor: '#b87a4b', curtain: '#4fa36c' }); a.root.add(at(box(6.4, 3.6, 0.2, '#a5683a', 0.06), 3.2, 5.0, -4.3), at(box(6.0, 3.2, 0.22, '#2f6b52', 0.03), 3.2, 5.0, -4.28), at(label('A B C\n1 2 3', 3.0, 1.9, '#f3fff6', '#2f6b52', 0.7), 2.4, 5.0, -4.15)); for (const [x, z] of [[-4.6, -2.4], [4.8, -2.4]]) a.root.add(at(table(2.4, 1.5, 1.9), x, 0, z), at(chair(), x, 0, z - 1.3)); return a },
  shop: (o) => { const a = room(o, { wall: '#4f8f7c', low: '#e9d2a5', floor: '#c98f5a' }); for (const [x, s] of [[-4.6, 1], [0, 5], [4.6, 9]]) a.root.add(shelf(x, ['#ef6b5a', '#ffd24a', '#6fc3ff', '#f5f1e6', '#b48be0', '#7fd08a'], s)); return a },
  diner: (o) => { const a = room(o, { wall: '#c94f4f', low: '#f7ead0', floor: '#e6ded2', tiles: true, curtain: '' }); a.root.add(at(box(10, 2.6, 1.6, '#3f8f94', 0.1), 2, 1.3, -3.2), at(box(10.3, 0.24, 2, '#fff6e6', 0.07), 2, 2.7, -3.1), at(label('EAT HERE', 3.6, 1.1, '#fff2b0', '#8f2f38', 0.66), 4.3, 9.3, -4.3), ...[-1, 1, 3, 5].map((x) => at(group(at(cyl(0.1, 0.1, 1.5, '#b9c2cf'), 0, 0.75, 0), at(cyl(0.6, 0.6, 0.3, '#e5484d'), 0, 1.6, 0)), x, 0, -1.9))); return a },
  office: (o) => { const a = room(o, { wall: '#8b9bb5', low: '#cfd6e2', floor: '#7f6a5a', curtain: '#4a5a7a' }); a.root.add(at(table(4, 1.8, 2.3, '#8a5a34'), 4.8, 0, -2.8), at(shelf(0.9, ['#c9452f', '#3f7fd0', '#e0a12e', '#56805e'], 12), 0, 0, 0)); return a },
  attic: (o) => { const a = room(o, { wall: '#7a5540', floor: '#6e4a34', curtain: '' }); a.root.add(at(makeFeature('boxes'), -5, 0, -2.6), at(makeFeature('boxes'), 4.9, 0, -3, 0, 1.2), ...[-1, 1].map((s) => at(box(0.7, 14, 1, '#5a3a2a', 0.06), s * 5.2, 8, -3.4, 0, 0, s * 0.62))); a.fill[2] *= 0.75; return a },
  church: (o) => { const a = room(o, { wall: '#cfc4e0', low: '#a88fc0', floor: '#8a6a5a' }); const cs = ['#ff7b6b', '#ffd24a', '#6fc3ff', '#8fd98a', '#c48bff']; for (const x of [-3.4, 3.6]) { a.root.add(at(box(2.3, 5.2, 0.16, '#6b5a86', 0.3), x, 6.4, -4.4)); for (let i = 0; i < 15; i++) a.root.add(at(box(0.56, 0.84, 0.1, mat(cs[i % 5], { glow: 0.6 }), 0.05), x - 0.63 + (i % 3) * 0.63, 4.6 + Math.floor(i / 3) * 0.92, -4.28)) } for (const s of [-1, 1]) a.root.add(at(makeFeature('bench'), s * 4.6, 0, -1.5), at(makeFeature('candles'), s * 1.9, 2.6, -3.9)); return a },
  school_hall: (o) => { const a = room(o, { wall: '#5fa8c8', low: '#eaf3ee', floor: '#d3bfa0', tiles: true }); for (let i = 0; i < 9; i++) a.root.add(at(box(1.2, 5, 0.9, ['#e5635a', '#f0b23e', '#4b8fd0'][i % 3], 0.07), -5.4 + i * 1.28 - (i > 9 ? 2 : 0), 2.5, -4), at(box(0.1, 0.5, 0.1, '#fff', 0.03), -5.05 + i * 1.28, 2.6, -3.5)); return a },
  stage: (o) => { const a = room(o, { wall: '#3a2350', floor: '#b5733f' }); for (let i = 0; i < 22; i++) a.root.add(at(cyl(0.42, 0.46, 12, i % 2 ? '#c92f3d' : '#a82433', 12), -7 + i * 0.67, 6, -4 + (i % 2) * 0.15)); a.lamp = ['#fff0c8', 90, 0, 9, 5]; return a },
  graveyard: (o) => { const a = outside(o, o.weather === 'snow' ? '' : o.time === 'night' ? '#3f6b56' : '#6da85a', false); for (let i = 0; i < 12; i++) { const g = makeFeature('grave'); g.scale.setScalar(0.62); a.root.add(at(g, (i % 4 - 1.5) * 4.6 + rnd(i) * 1.2, 0, -7 - Math.floor(i / 4) * 5, 0, (rnd(i) - 0.5) * 0.3)) } a.root.add(at(oak('#55a84c', true), -6, 0, -9), at(oak('#55a84c', true), 7, 0, -14)); for (let i = 0; i < 26; i++) a.root.add(at(box(0.16, 2.4, 0.16, '#39404e', 0.04), -16 + i * 1.28, 1.2, -24)); return a },
  forest: (o) => { const a = outside(o, o.weather === 'snow' ? '' : '#5f9a52', false); for (let i = 0; i < 34; i++) { const s = i % 2 ? 1 : -1, g = i % 3 ? tree(['#2f7f4f', '#3f9a55', '#2a6f5a'][i % 3], o.weather === 'snow') : oak('#4c9a48', o.weather === 'snow'); g.scale.setScalar(1.3 + rnd(i) * 0.9); a.root.add(at(g, s * (5 + rnd(i + 5) * 15), 0, -3 - i * 1.3)) } return a },
  park: (o) => { const a = outside(o, '', false); const p = cyl(3.6, 3.6, 0.06, '#e3cfa4', 48); a.root.add(at(p, 0, 0.02, 0)); for (let i = 0; i < 12; i++) a.root.add(at(i % 3 ? oak(['#55a84c', '#79bf52'][i % 2], o.weather === 'snow') : tree('#3f9a55', o.weather === 'snow'), (i % 2 ? 1 : -1) * (6 + rnd(i) * 9), 0, -6 - i * 2.4)); a.root.add(at(makeFeature('bench'), -5.4, 0, -3, 0, 0.5), at(lamp(o.time !== 'day'), 5, 0, -3)); return a },
  beach: (o) => { const a = outside(o, '#f3dca4', false); const w = plane(160, 60, mat(o.time === 'night' ? '#2a4fa0' : '#3fb6dd', { rough: 0.25 })); w.castShadow = false; a.root.add(at(w, 0, 0.05, -44, -PI / 2), at(group(at(cyl(0.1, 0.1, 6, '#fff6e6'), 0, 3, 0), at(cone(3.1, 1.5, '#ff5d5d', 12), 0, 6.3, 0)), 4.8, 0, -4, 0, 0, -0.12)); const f = plane(160, 1.2, mat('#ffffff')); f.castShadow = false; a.root.add(at(f, 0, 0.07, -14, -PI / 2)); a.live.push((t) => { f.position.z = -14 + Math.sin(t * 1.3) * 0.9 }); return a },
  lake: (o) => { const ice = o.weather === 'snow', a = outside(o, '', false); const w = plane(60, 46, mat(ice ? '#bfe2f2' : o.time === 'night' ? '#26468f' : '#4aa7d6', { rough: 0.2 })); w.castShadow = false; a.root.add(at(w, 0, 0.05, -30, -PI / 2)); for (let i = 0; i < 16; i++) a.root.add(at(tree('#3f8a5c', ice), (i - 7.5) * 5, 0, -54 - rnd(i) * 6)); for (let i = 0; i < 7; i++) a.root.add(at(box(3.4, 0.2, 1.1, '#a5683a', 0.05), 0, 0.3, -5 - i * 1.2)); return a },
  farm: (o) => { const a = outside(o, o.weather === 'snow' ? '' : '#c9b455', false); for (let i = 0; i < 90; i++) a.root.add(at(cone(0.3, 2.4 + rnd(i), i % 2 ? '#d9b93e' : '#8fae45', 6), (rnd(i) - 0.5) * 46 + (Math.abs(rnd(i) - 0.5) < 0.1 ? 9 : 0), 1.2, -7 - rnd(i + 50) * 22)); a.root.add(at(house('#c4453a', '#6b2f2f', { lit: o.time !== 'day', snow: o.weather === 'snow', seed: 2 }), 9, 0, -26)); return a },
  station: (o) => { const a = outside(o, '#8d8f9c', false); a.root.add(at(box(60, 0.8, 9, '#b9b2a6', 0.06), 0, -0.4, 0), at(box(60, 0.1, 0.5, '#ffd24a', 0.02), 0, 0.04, -3.9), at(group(at(box(40, 6, 4, '#3f7f9c', 0.3), 0, 3.6, 0), ...Array.from({ length: 12 }, (_, i) => at(box(2.1, 2, 0.1, mat('#ffe3a8', { glow: o.time === 'day' ? 0.1 : 1 }), 0.1), -17 + i * 3.1, 4.5, 2.02)), at(box(40, 0.5, 0.1, '#ffe08a', 0.02), 0, 2.4, 2.03)), 0, -0.4, -7.5), at(label('TOWN', 3, 1, '#ffffff', '#27386e', 0.7), 3.2, 7.8, -3.6), at(lamp(o.time !== 'day'), -4.6, 0, -3)); return a },
  fairground: (o) => { const a = outside(o, '', false), w = group(), cs = ['#ff6b5e', '#ffd24a', '#56c785', '#5aa9f0', '#c48bff']; const r = new T.Mesh(new T.TorusGeometry(8, 0.2, 8, 48), mat('#fff6e6', { glow: 0.4 })); w.add(r); const cabins: G[] = []
    for (let i = 0; i < 10; i++) { const q = i * PI / 5; w.add(at(box(0.16, 16, 0.16, '#fff6e6', 0.04), 0, 0, 0, 0, 0, q / 1)); const c = at(box(1.7, 1.7, 1.4, mat(cs[i % 5], { glow: 0.3 }), 0.3), Math.cos(q) * 8, Math.sin(q) * 8, 0.2); cabins.push(c); w.add(c) }
    at(w, 0, 11, -24); a.root.add(w, at(makeFeature('ice_cream_truck', 'POPCORN'), -9, 0, -12, 0, 0.5)); for (const s of [-1, 1]) a.root.add(at(group(at(cyl(2.6, 2.6, 3.4, '#fff3e0', 10), 0, 1.7, 0), at(cone(3.5, 2.6, cs[s > 0 ? 0 : 3], 10), 0, 4.6, 0)), s * 8.5, 0, -8)); a.live.push((t) => { w.rotation.z = t * 0.16; cabins.forEach((c) => { c.rotation.z = -t * 0.16 }) }); return a },
  rooftop: (o) => { const a = outside(o, '#8d8f9c', false); for (let i = 0; i < 9; i++) { const h = 3 + rnd(i) * 9; a.root.add(at(box(6, h, 5, ['#5a6a9a', '#7a5f8f', '#4f7f93'][i % 3], 0.1), (i - 4) * 7.4, h / 2 - 1, -16 - rnd(i) * 9)); for (let k = 0; k < 6; k++) a.root.add(at(box(0.9, 1.0, 0.1, mat('#ffd27a', { glow: o.time === 'day' ? 0 : 0.9 }), 0.03), (i - 4) * 7.4 - 1.6 + (k % 3) * 1.6, h - 2.4 - Math.floor(k / 3) * 1.6, -13.45 - rnd(i) * 9)) } a.root.add(at(box(40, 1.5, 0.6, '#b9b2a6', 0.06), 0, 0.75, -5)); return a },
  clouds: (o) => { const a = outside({ ...o, weather: 'none' }, '#ffffff', false); for (let i = 0; i < 40; i++) { const b = ball(1.2 + rnd(i) * 1.7, mat('#ffffff', { glow: 0.3 })); a.root.add(at(b, (rnd(i + 3) - 0.5) * 34, -0.9 + rnd(i) * 0.5, -2.5 - rnd(i + 9) * 26)) } a.fog = ['#eaf5ff', 16, 70]; return a },
  black: () => ({ root: group(at(plane(80, 80, mat('#14141c')), 0, 0, 0, -PI / 2)), inside: true, sky: new T.Color('#0c0c12'), fog: ['#0c0c12', 14, 46], key: ['#fff0d6', 2.6], fill: ['#9fb0e0', '#1a1a26', 0.6], live: [] }),
}
export const PLACES = Object.keys(SETS)
