// Puts a shot together: who stands where, the camera, effects, lettering. Every frame depends only on the time
// asked for, so a render can be cut into pieces or repeated and always comes out the same.
import * as T from 'three'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import { Avatar, heart, pose, type Act, type Look } from './avatar'
import { FONT, PI, at, ball, box, clamp, ease, group, mat, mix, out, paint, pick, pop, rnd, slab, type G } from './kit'
import { armchair, bed, chair, makeFeature, stir } from './props'
import { SETS, type Scenery, type Time } from './sets'

export type Shot = {
  id: string; text: string; speaker: string; place: string; time: Time; weather: string; party?: boolean; crowd?: boolean; minutes?: number
  cast: Act[]; feature: string; feature_text?: string; hold_text?: string; camera: string; effect: string; label?: string
}
export type Person = { id: string; look: Partial<Look>; color?: string }
/** `t0` to `t1` is the whole scene; `start` to `end` is this camera angle on it. */
export type Timed = Shot & { start: number; end: number; t0?: number; t1?: number }
export type Script = { people: Person[]; shots: Timed[]; words: { w: string; s: number; e: number; who?: string }[]; seconds: number; seed: number; subtitles: { on: boolean; size: number; y: number; color: string } }
export const CAMERAS = ['wide', 'medium', 'close', 'over_shoulder', 'low', 'high', 'detail', 'behind', 'push_in', 'pull_out', 'orbit'] as const
export const EFFECTS = ['none', 'glow', 'hearts', 'confetti', 'sparkles', 'music', 'fireworks', 'zzz', 'question', 'surprise', 'anger', 'bubbles', 'steam', 'cold', 'dust', 'flash', 'memory', 'ghost', 'dark', 'rewind'] as const

const SEATED = ['lie', 'sleep']
const WALKS = ['walk', 'run', 'carry', 'push', 'sneak']
type Placed = { act: Act; av: Avatar; x: number; z: number; ry: number; seat: number; solid?: boolean }
type Built = { shot: Timed; scenery: Scenery; people: Placed[]; feature: G | null; fx: (t: number) => void; focus: Placed | null; fxRoot: T.Group; lights: T.Light[]; root: T.Group }

const glowTex = () => paint('softdot', 128, 128, (c) => { const g = c.createRadialGradient(64, 64, 0, 64, 64, 64); g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.35, 'rgba(255,255,255,.45)'); g.addColorStop(1, 'rgba(255,255,255,0)'); c.fillStyle = g; c.fillRect(0, 0, 128, 128) })
const spriteMats = new Map<string, T.SpriteMaterial>()
function glow(color: string, size: number, alpha = 1) {
  const k = color + alpha; let m = spriteMats.get(k)
  if (!m) spriteMats.set(k, m = new T.SpriteMaterial({ map: glowTex(), color, opacity: alpha, blending: T.AdditiveBlending, depthWrite: false, transparent: true, toneMapped: false }))
  const s = new T.Sprite(m); s.scale.setScalar(size); return s
}
const quiet = <O extends G>(g: O): O => { g.traverse((o) => { o.castShadow = false; o.receiveShadow = false }); return g }

export class Stage {
  renderer: T.WebGLRenderer; scene = new T.Scene(); cam = new T.PerspectiveCamera(30, 9 / 16, 0.3, 260)
  private built: Built | null = null; private avatars = new Map<string, Avatar>(); private canvas2d: HTMLCanvasElement; private ctx: CanvasRenderingContext2D; private extras: Avatar[] = []
  private sun = new T.DirectionalLight('#fff', 2); private hemi = new T.HemisphereLight('#fff', '#888', 1); private bulb = new T.PointLight('#fff', 0, 30, 1.6); private acc = document.createElement('canvas')
  constructor(public script: Script, public W: number, public H: number, private quality: 'draft' | 'high' | 'max' = 'high', target?: HTMLCanvasElement) {
    this.canvas2d = target ?? document.createElement('canvas'); this.canvas2d.width = W; this.canvas2d.height = H
    this.ctx = this.canvas2d.getContext('2d', { willReadFrequently: false })!
    this.acc.width = W; this.acc.height = H
    this.renderer = new T.WebGLRenderer({ antialias: quality !== 'draft', preserveDrawingBuffer: true, powerPreference: 'high-performance' })
    this.renderer.setSize(W, H, false)
    this.renderer.shadowMap.enabled = true; this.renderer.shadowMap.type = T.PCFShadowMap
    this.renderer.toneMapping = T.NeutralToneMapping; this.renderer.toneMappingExposure = 0.94
    const pm = new T.PMREMGenerator(this.renderer); this.scene.environment = pm.fromScene(new RoomEnvironment(), 0.04).texture; this.scene.environmentIntensity = 0.28; pm.dispose()
    this.sun.castShadow = true; const s = quality === 'draft' ? 1024 : 2048; this.sun.shadow.mapSize.set(s, s); this.sun.shadow.bias = -0.0006; this.sun.shadow.normalBias = 0.05; this.sun.shadow.radius = 5
    const c = this.sun.shadow.camera; c.left = -13; c.right = 13; c.top = 16; c.bottom = -10; c.near = 1; c.far = 80
    this.scene.add(this.sun, this.sun.target, this.hemi, this.bulb)
    for (const p of script.people) this.avatars.set(p.id, new Avatar(p.id, p.look))
  }
  get canvas() { return this.canvas2d }
  dispose() { this.renderer.dispose(); this.renderer.forceContextLoss() }

  private crowd(n: number) {
    while (this.extras.length < n) {
      const i = this.extras.length + this.script.seed % 50
      this.extras.push(new Avatar('extra' + i, { skin: pick(['#f3b98b', '#c98a5b', '#8a5a3c', '#ffd2ae'], i), hair: pick(['short', 'bob', 'curly', 'side', 'long', 'spiky', 'bun'], i * 3), hair_color: pick(['#5b3424', '#2b2024', '#d98a3a', '#8c8f9e'], i * 5), top: pick(['#e0a12e', '#5aa9f0', '#c94f6d', '#56a86a', '#8f6bc0'], i * 7), pattern: pick(['plain', 'stripes', 'plain', 'buttons'], i * 11), bottom_color: pick(['#2e3f77', '#5a4636', '#39404e'], i * 13) }))
    }
    return this.extras.slice(0, n)
  }

  private build(i: number): Built {
    const shot = this.script.shots[i], root = new T.Group(), fxRoot = new T.Group()
    const place = SETS[shot.place] ?? SETS.street
    const scenery = place({ time: shot.time ?? 'day', weather: shot.weather ?? 'none', party: !!shot.party, minutes: shot.minutes ?? 130, seed: this.script.seed % 97 })
    root.add(scenery.root, fxRoot)
    // who stands where
    const acts = shot.cast.filter((a) => this.avatars.has(a.id)).slice(0, 4), n = acts.length
    let feature: G | null = shot.feature && shot.feature !== 'none' ? makeFeature(shot.feature, shot.feature_text) : null
    const big = ['ice_cream_truck', 'bus', 'car', 'rocket'].includes(shot.feature)
    const hugger = acts.find((a) => a.action.endsWith('hug')), pairHug = !!hugger && n >= 2 && !(hugger.with && hugger.with === shot.feature)
    const people: Placed[] = acts.map((act, k) => {
      const av = this.avatars.get(act.id)!
      let x = n === 1 ? 0 : (k - (n - 1) / 2) * (n === 2 ? 3.9 : 3.3), z = n > 2 && k % 2 ? -1.3 : 0, ry = n === 1 ? 0 : -Math.sign(x) * (n === 2 ? 0.5 : 0.3)
      if (pairHug && k < 2) { x = k ? 0.82 : -0.82; ry = k ? -1.12 : 1.12; if (k === 1 && !act.action.endsWith('hug') && act.action !== 'lie') act = { ...act, action: act.action === 'idle' || act.action === 'talk' ? 'hug' : act.action } }
      if (feature && n === 1) { x = big ? -2.2 : -1.75; ry = hugger ? 1.25 : 0.42; if (hugger) x = -1.0 }
      if (WALKS.includes(act.action) && n === 1) { ry = act.face === 'away' ? PI - 0.25 : 0.55; x = act.face === 'away' ? 0 : -0.6 }
      if (act.face === 'away') ry = PI + (n === 1 ? 0 : Math.sign(x) * 0.25)
      if (act.face === 'camera') ry = 0
      if (feature && n >= 2) x = x * 0.86 - 0.9
      return { act, av, x, z, ry, seat: 0 }
    })
    for (const p of people) {
      const a = p.act.action
      if (SEATED.includes(a)) {
        const b = bed(shot.place === 'hospital' ? '#5b9fd6' : '#e57f70'); if (shot.feature === 'bed') feature = null
        at(b, 0.5, 0, -1.9, 0, PI / 2 - 0.25); root.add(b); p.x = -0.9; p.z = -1.6; p.ry = PI / 2 - 0.25; p.seat = 1.72; const q = group(at(box(3.4, 1.15, 3.5, shot.place === 'hospital' ? '#8fc4ea' : '#f2a28f', 0.4), 0, 1.95, 1.9)); at(q, 0.5, 0, -1.9, 0, PI / 2 - 0.25); root.add(q)
        for (const o of people) if (o !== p && !SEATED.includes(o.act.action)) { o.x = o.x < 0 || n === 2 ? 2.6 : 3.2; o.z = 1.35; o.ry = -1.25 }
      } else if (a === 'sit' || (p.act.seat ?? 0) > 0) {
        const s = shot.feature === 'armchair' || ['living_room', 'attic'].includes(shot.place) ? armchair() : shot.feature === 'bench' ? makeFeature('bench') : chair()
        if (['armchair', 'bench', 'empty_chair'].includes(shot.feature) && n === 1) feature = null
        at(s, p.x, 0, p.z - 0.25, 0, p.ry); root.add(s); p.seat = s.children.length > 5 ? 1.55 : 1.3; if (p.act.action === 'write') root.add(at(box(3.6, 0.2, 1.7, '#a5683a', 0.06), p.x, 2.55, p.z + 1.75))
      }
      p.av.carry(p.act.hold && p.act.hold !== 'none' ? p.act.hold : '', shot.hold_text ?? ''); p.av.wear(p.act.costume)
      root.add(p.av.root)
    }
    if (feature) { const fx = n === 0 ? 0 : hugger && !pairHug ? 1.5 : big ? 3.4 : n === 1 ? 2.3 : 3.5; const h = group(feature); at(h, fx, 0, big ? -4.2 : n === 0 ? 0 : n === 1 ? -0.9 : -1.6, 0, n ? -0.28 : 0); if (scenery.inside && big) h.position.z = -1.5; root.add(h); h.name = 'featureHolder' }
    if (shot.crowd) this.crowd(6).forEach((av, k) => { av.carry(''); av.wear(shot.party ? ['party_hat'] : []); const act: Act = { id: av.id, action: shot.party ? pick(['cheer', 'wave', 'clap', 'dance'], k + i) : pick(['idle', 'talk', 'idle', 'look_up'], k + i), emotion: shot.party ? 'laugh' : 'neutral' }; people.push({ act, av, x: (k - 2.5) * 3.1, z: -5.2 - (k % 2) * 2.2, ry: (rnd(k) - 0.5) * 0.9, seat: 0, solid: true }); root.add(av.root) })
    const speaker = people.find((p) => p.act.id === shot.speaker), active = people.find((p) => !['idle', 'sit'].includes(p.act.action) && !p.solid)
    const focus = speaker ?? active ?? people.find((p) => !p.solid) ?? null
    const b: Built = { shot, scenery, people, feature, focus, fxRoot, fx: () => {}, lights: [], root }
    b.fx = this.effects(b)
    return b
  }

  private use(i: number) {
    if (this.built?.shot === this.script.shots[i]) return this.built
    if (this.built) { this.scene.remove(this.built.root); this.built.scenery.root.traverse((o) => { if ((o as T.Mesh).geometry?.type === 'ExtrudeGeometry') (o as T.Mesh).geometry.dispose() }) }
    for (const a of [...this.avatars.values(), ...this.extras]) a.root.removeFromParent()
    const b = this.built = this.build(i), s = b.scenery
    this.scene.add(b.root); this.scene.background = s.sky
    const dark = b.shot.effect === 'dark' ? 0.42 : 1
    this.scene.fog = new T.Fog(s.fog[0], s.fog[1], s.fog[2])
    this.sun.color.set(s.key[0]); this.sun.intensity = s.key[1] * dark; this.hemi.color.set(s.fill[0]); this.hemi.groundColor.set(s.fill[1]); this.hemi.intensity = s.fill[2] * dark * 0.8
    this.scene.environmentIntensity = 0.2 * dark
    this.sun.position.set(s.inside ? 5 : 9, s.inside ? 15 : 19, s.inside ? 15 : 13); this.sun.target.position.set(0, 2, -1)
    this.bulb.intensity = s.lamp?.[1] ?? 0; if (s.lamp) { this.bulb.color.set(s.lamp[0]); this.bulb.position.set(s.lamp[2], s.lamp[3], s.lamp[4]) }
    return b
  }

  private effects(b: Built): (t: number) => void {
    const g = b.fxRoot, e = b.shot.effect, f = b.focus, seed = this.script.seed % 91, hug = b.people.find((p) => p.act.action.endsWith('hug'))
    const runs: ((t: number) => void)[] = [], cx = f?.x ?? 0, top = (f?.av.height ?? 5) * (f && SEATED.includes(f.act.action) ? 0.6 : 1)
    const many = (n: number, make: (i: number) => G, move: (o: G, i: number, t: number) => void) => { const all = Array.from({ length: n }, (_, i) => { const o = quiet(make(i)); g.add(o); return o }); runs.push((t) => all.forEach((o, i) => move(o, i, t))) }
    const halo = (x: number, y: number, r: number, z: number, from: number, color = '#ffc54d') => {
      const rg = quiet(at(new T.Mesh(new T.TorusGeometry(r, 0.07, 10, 64), new T.MeshBasicMaterial({ color, toneMapped: false, transparent: true, opacity: 0.95 })), x, y, z, PI / 2)), rg2 = rg.clone(); rg2.material = rg.material.clone(); g.add(rg, rg2)
      const light = glow(color, 7, 0.5); g.add(at(light, x, y, z + 1.4))
      runs.push((t) => { const k = t - from, on = k > 0; rg.visible = rg2.visible = light.visible = on; if (!on) return; const q = pop(k / 0.5); rg.scale.setScalar(Math.max(0.01, q * (1 + 0.03 * Math.sin(t * 5)))); rg2.scale.setScalar(1 + ease(k / 0.9) * 0.75); (rg2.material as T.MeshBasicMaterial).opacity = Math.max(0, 0.6 - k * 0.7); rg.position.y = y + Math.sin(t * 2.6) * 0.12; rg.rotation.x = PI / 2 + Math.sin(t * 2) * 0.05; light.scale.setScalar(5 + 4 * Math.exp(-k * 3)) })
      many(16, () => box(0.2, 0.2, 0.2, mat('#fff3c4', { glow: 1.6 }), 0.03), (o, i, t) => { const k = t - from, u = clamp(k / 1.2); o.visible = k > 0 && u < 1; const a = rnd(i + seed) * 2 * PI, d = out(u) * (1.2 + rnd(i) * 2.2); o.position.set(x + Math.cos(a) * d, y + Math.sin(a) * d * 0.7 + u, z + 1.3); o.rotation.set(t * 4 + i, t * 3, 0); o.scale.setScalar(1.1 - u) })
    }
    if (hug) { const fh = b.feature && !(b.people.length > 1); halo(fh ? 0.2 : 0, 2.6, fh ? 2.7 : 2.5, 0.1, hug.act.action === 'run_hug' ? 0.5 : 0.05) }
    if (e === 'glow' && !hug) halo(cx, 2.4, 2.3, f?.z ?? 0, 0.05)
    if (e === 'hearts') many(8, (i) => slab(heart(0.3 + rnd(i) * 0.16), 0.14, mat('#ff4766', { glow: 0.55 }), 0.05), (o, i, t) => { const u = ((t * 0.42 + rnd(i + 3)) % 1); o.position.set(cx + (rnd(i) - 0.5) * 3.6 + Math.sin(t * 2 + i) * 0.25, top - 0.4 + u * 3.6, 0.9); o.scale.setScalar(Math.max(0.01, Math.sin(u * PI) * 1.15)); o.rotation.y = Math.sin(t * 2 + i) * 0.5 })
    if (e === 'confetti' || (b.shot.party && e === 'none')) many(54, (i) => box(0.2, 0.28, 0.02, mat(['#ff6b5e', '#ffd24a', '#56c785', '#5aa9f0', '#c48bff'][i % 5], { glow: 0.25 }), 0.005), (o, i, t) => { o.position.set((rnd(i) - 0.5) * 9, 11 - ((rnd(i + 20) * 12 + t * (2 + rnd(i + 5) * 1.6)) % 12), (rnd(i + 9) - 0.3) * 5); o.rotation.set(t * 3 + i, t * 2.3 + i, i) })
    if (e === 'sparkles' || e === 'memory') many(24, () => glow('#ffe6a0', 0.5, 0.95), (o, i, t) => { const u = (t * (0.18 + rnd(i) * 0.14) + rnd(i + 8)) % 1; o.position.set((rnd(i + 1) - 0.5) * 7.5, 0.6 + u * 8, (rnd(i + 2) - 0.2) * 4); o.scale.setScalar(0.12 + 0.55 * Math.abs(Math.sin(t * 2.4 + i)) * Math.sin(u * PI)) })
    if (e === 'music') many(9, (i) => { const m = mat(['#ffd24a', '#ff6fa0', '#6fd0ff', '#8fe06a'][i % 4], { glow: 0.6 }); return group(at(ball(0.24, m), 0, 0, 0), at(box(0.1, 0.95, 0.1, m, 0.03), 0.19, 0.48, 0), i % 2 ? at(ball(0.24, m), 0.72, 0.1, 0) : null, i % 2 ? at(box(0.1, 0.95, 0.1, m, 0.03), 0.91, 0.58, 0) : null, at(box(i % 2 ? 0.8 : 0.4, 0.16, 0.1, m, 0.04), i % 2 ? 0.55 : 0.36, 0.95, 0, 0, 0, i % 2 ? 0.13 : -0.5)) }, (o, i, t) => { const u = (t * 0.4 + rnd(i + 3)) % 1; o.position.set((i % 2 ? 1 : -1) * (1.2 + rnd(i) * 1.7) + Math.sin(t * 3 + i) * 0.3, 4.2 + u * 5, 0.2); o.rotation.z = Math.sin(t * 4 + i) * 0.3; o.scale.setScalar(Math.max(0.01, Math.sin(u * PI) * 1.05)) })
    if (e === 'fireworks') for (let k = 0; k < 7; k++) { const c = ['#ff5f8a', '#ffd24a', '#6fe0ff', '#9dff8a', '#c99bff'][k % 5], fx = (k % 2 ? 1 : -1) * (3 + rnd(k) * 6), fy = 15 + rnd(k + 4) * 8
      many(34, () => glow(c, 1, 1), (o, i, t) => { const T0 = k * 0.42, u = ((t + 1.1 - T0 + 20 * 2.9) % 2.9) / 1.5; o.visible = u < 1; const a = i * 2.39996, r = 3.6 * out(u) * (0.55 + 0.45 * ((i % 3) / 2)); o.position.set(fx + Math.cos(a) * r, fy + Math.sin(a) * r - u * u * 1.6, -30); o.scale.setScalar(Math.max(0.01, 1.5 * (1 - u) + 0.3 * Math.sin(t * 30 + i))) }) }
    const letter = (ch: string, color: string, size: number) => { const s = new T.Sprite(new T.SpriteMaterial({ map: paint(`ch${ch}${color}`, 256, 256, (c) => { c.font = `900 210px ${FONT}`; c.textAlign = 'center'; c.textBaseline = 'middle'; c.lineJoin = 'round'; c.lineWidth = 34; c.strokeStyle = '#1d2250'; c.strokeText(ch, 128, 140); c.fillStyle = color; c.fillText(ch, 128, 140) }), transparent: true, toneMapped: false, depthTest: false })); s.scale.setScalar(size); return s }
    if (e === 'zzz') many(4, () => letter('z', '#dbe8ff', 1), (o, i, t) => { const u = (t * 0.35 + i / 4) % 1; o.position.set(cx + 1 + u * 1.6, top + 0.2 + u * 2.6, 1); o.scale.setScalar(Math.sin(u * PI) * (0.7 + u)) })
    if (e === 'question') many(3, () => letter('?', '#ffd24a', 1.5), (o, i, t) => { o.position.set(cx + (i - 1) * 1.5, top + 1.0 + (i === 1 ? 0.7 : 0) + Math.sin(t * 4 + i) * 0.12, 0.8); o.scale.setScalar(this.see * 0.14 * Math.max(0.01, pop((t - i * 0.13) / 0.3))) })
    if (e === 'surprise') many(1, () => letter('!', '#ff5d5d', 2), (o, _, t) => { o.position.set(cx + 0.2, top + 1.35, 0.8); o.scale.setScalar(this.see * 0.19 * Math.max(0.01, pop(t / 0.25))); o.position.y = top + this.see * 0.1 })
    if (e === 'anger') many(3, () => letter('#', '#ff5d5d', 1), (o, i, t) => { o.position.set(cx + 0.9 + (i - 1) * 0.5, top + 0.3 + i * 0.35, 1); o.scale.setScalar(0.8 + 0.2 * Math.sin(t * 14 + i)) })
    if (e === 'bubbles') many(22, (i) => ball(0.16 + rnd(i) * 0.22, mat('#dff6ff', { alpha: 0.55, rough: 0.1 })), (o, i, t) => { const u = (t * 0.22 + rnd(i)) % 1; o.position.set((rnd(i + 4) - 0.5) * 7 + Math.sin(t * 2 + i) * 0.3, 1.5 + u * 8, 0.5 + rnd(i) * 1.5) })
    if (e === 'steam' || e === 'dust' || e === 'cold') many(16, () => glow(e === 'dust' ? '#8a6a48' : e === 'cold' ? '#8fc8e8' : '#9a9aa2', 2, 0.32), (o, i, t) => { const u = (t * 0.3 + rnd(i)) % 1; o.position.set(cx + (rnd(i + 2) - 0.5) * 6, e === 'steam' ? 2 + u * 6 : 0.3 + u * 3.4, 1 + rnd(i) * 1.6); o.scale.setScalar(1.6 + u * 3.2) })
    if (e === 'ghost') { for (const p of b.people) if (p === f) p.av.root.traverse((o) => { const m = o as T.Mesh; if (m.isMesh) { m.userData.solid ??= m.material; const c = (m.material as T.MeshStandardMaterial).clone(); c.transparent = true; c.opacity = 0.55; c.emissive = new T.Color('#9fd8ff'); c.emissiveIntensity = (m.material as T.MeshStandardMaterial).map ? 0 : 0.35; m.material = c; m.castShadow = false } }); const l = glow('#9fd8ff', 9, 0.4); g.add(at(l, cx, 3, -0.8)) }
    else for (const p of b.people) p.av.root.traverse((o) => { const m = o as T.Mesh; if (m.userData.solid) { m.material = m.userData.solid; m.castShadow = true; delete m.userData.solid } })
    const w = b.shot.weather
    if (w === 'snow' && !b.scenery.inside) many(120, (i) => ball(0.06 + rnd(i) * 0.08, mat('#ffffff', { glow: 0.7 })), (o, i, t) => { o.position.set((rnd(i) - 0.5) * 20 + Math.sin(t * 0.9 + i) * 0.5, 15 - ((rnd(i + 31) * 16 + t * (1.4 + rnd(i + 3) * 1.3)) % 16), 9 - rnd(i + 77) * 26) })
    if (w === 'rain' && !b.scenery.inside) many(150, () => box(0.035, 1.1, 0.035, mat('#cfe6ff', { alpha: 0.55 }), 0.01), (o, i, t) => { o.position.set((rnd(i) - 0.5) * 20, 16 - ((rnd(i + 31) * 17 + t * (19 + rnd(i) * 6)) % 17), 9 - rnd(i + 77) * 24); o.rotation.z = 0.08 })
    if (w === 'leaves' && !b.scenery.inside) many(34, (i) => box(0.26, 0.2, 0.03, ['#e08a2e', '#d9552f', '#e0b53a'][i % 3], 0.01), (o, i, t) => { o.position.set((((rnd(i) * 18 + t * 1.8) % 18) - 9), 11 - ((rnd(i + 31) * 12 + t * (1.1 + rnd(i))) % 12), 6 - rnd(i + 7) * 16); o.rotation.set(t * 2 + i, t + i, t * 1.5) })
    return (t) => runs.forEach((r) => r(t))
  }

  private see = 10
  private aim(b: Built, t: number, dur: number, n: number, into: number, span: number) {
    const u = clamp(into / Math.max(0.5, span)), c = b.shot.camera, f = b.focus, real = b.people.filter((p) => !p.solid), hug = real.some((p) => p.act.action.endsWith('hug')), lying = f && SEATED.includes(f.act.action)
    const tall = Math.max(4.6, ...real.map((p) => p.av.height)), mid = real.length ? real.reduce((a, p) => a + p.x, 0) / real.length : 0
    const wideX = real.length ? Math.max(...real.map((p) => p.x)) - Math.min(...real.map((p) => p.x)) : 0
    const V = 2 * Math.tan(this.cam.fov * PI / 360), side = (b.shot.id.charCodeAt(0) + n) % 2 ? 1 : -1
    let see = 12, x = mid, y = 4.6, yaw = side * 0.1, pitch = 0.07, z = 0     // `see` is how many units tall the picture is
    const need = (wideX + (real.length > 2 ? 2.9 : 3.3) + (b.feature ? 3.3 : 0)) / 0.5625
    const headY = f ? (f.seat ? f.seat + 0.48 + 2.75 : f.act.action === 'kneel' ? 3.9 : f.act.action === 'sit' ? 3.4 : tall * 0.845) - (['look_down', 'bow', 'cry'].includes(f.act.action) ? 0.55 : 0) : 4
    if (b.feature && real.length) x = mid + (real.length > 1 ? 1.15 : 1.2)
    if (c === 'wide' || c === 'pull_out') { see = Math.max(12.6, need * 1.05); y = see * 0.34 }
    else if (c === 'medium' || c === 'push_in' || c === 'orbit') { see = Math.max(real.length > 1 ? 9.6 : 8.4, real.length > 1 || b.feature ? need * 0.9 : 0); y = see * 0.31 + 0.75 }
    else if (c === 'close') { see = hug ? 6.4 : 5.3; x = hug ? mid : f?.x ?? 0; y = headY - see * 0.05; yaw = (f?.ry ?? 0) * 0.45 + side * 0.06; z = f?.z ?? 0 }
    else if (c === 'over_shoulder' && real.length > 1 && f) { const o = real.find((p) => p !== f)!; see = 7.6; x = f.x; y = headY - 0.7; yaw = Math.sign(o.x - f.x) * 0.72 }
    else if (c === 'low') { see = Math.max(9.4, need * 0.9); y = see * 0.42; pitch = -0.2 }
    else if (c === 'high') { see = Math.max(12, need); y = 3.2; pitch = 0.5 }
    else if (c === 'behind') { see = 11; y = 4.3; yaw = PI + side * 0.22; if (b.scenery.inside) { yaw = side * 0.8; } }
    else if (c === 'detail') {
      if (b.feature) { const s = new T.Box3().setFromObject(b.feature), q = s.getCenter(new T.Vector3()), d = s.getSize(new T.Vector3()); see = Math.max(d.y * 1.5, d.x / 0.5625 * 1.12, 2.5); x = q.x; y = q.y; z = q.z }
      else if (f?.act.hold && f.act.hold !== 'none') { const q = f.av.hand.getWorldPosition(new T.Vector3()); see = 4.3; x = q.x * 0.9; y = q.y + 0.25; z = q.z }
      else { see = 4.6; x = f?.x ?? 0; y = headY; z = f?.z ?? 0 }
    } else { see = 9.4; y = 4 }
    if (lying) { see = Math.max(see, c === 'close' ? 6.5 : 10.5); if (c === 'close') { x = f!.x + 0.1; y = 4.0 } else { x = real.length > 1 ? 0 : -0.5; y = 3.7; pitch = Math.max(pitch, 0.16) } yaw = 0.05 }
    // follow someone who is going somewhere
    const mover = f && WALKS.includes(f.act.action) && f.act.action !== 'push' ? f : null
    if (mover) { const p = pose(mover.act, mover, t, dur, 0, 0); x += (p.x - mover.x) * 0.85; z += (p.z - mover.z) * 0.85 }
    const e = mix(u, ease(u), 0.5)
    see *= c === 'push_in' ? mix(1.06, 0.72, e) : c === 'pull_out' ? mix(0.66, 1.0, e) : mix(1.0, 0.93, e)
    if (c === 'push_in' && f) { y = mix(y, headY - 0.5, e); x = mix(x, hug ? mid : f.x, e) }
    if (c === 'orbit') yaw += mix(-0.38, 0.38, e)
    if (into < 0.22 && c !== 'pull_out') see *= 1 + 0.05 * (1 - into / 0.22) ** 2 // each cut lands with a small settle
    yaw += Math.sin(t * 0.9 + n) * 0.008; x += Math.sin(t * 1.3 + n) * 0.025; y += Math.sin(t * 1.1 + n * 2) * 0.03
    const cap = this.script.subtitles
    if (cap.on && cap.y > 0.45 && !lying && (f || b.shot.crowd) && !['high', 'detail', 'behind'].includes(c)) { // keep the faces above the caption
      const face = clamp(cap.y - 0.035 - 0.9 / see, 0.2, 0.5)
      y = Math.min(y, headY - (0.5 - face) * see)
    }
    this.see = see; const dist = see / V; const cp = Math.cos(pitch)
    this.cam.position.set(x + Math.sin(yaw) * dist * cp, Math.max(0.5, y + Math.sin(pitch) * dist), z + Math.cos(yaw) * dist * cp); this.cam.lookAt(x, y, z)
    if (b.scenery.inside) this.cam.position.z = Math.max(-3.6, this.cam.position.z)
  }

  /** Poses everything and draws the 3D picture at `time`. */
  private draw3d(time: number) {
    const shots = this.script.shots; let i = shots.findIndex((s) => time < s.end); if (i < 0) i = shots.length - 1
    const b = this.use(i), from = b.shot.t0 ?? b.shot.start, t = Math.max(0, time - from), dur = Math.max(0.5, (b.shot.t1 ?? b.shot.end) - from), T0 = t + 0.06
    const said = this.script.words.find((w) => time >= w.s && time < w.e), aloud = b.shot.speaker !== 'Narrator'
    const mouth = said ? 0.35 + 0.65 * Math.abs(Math.sin((time - said.s) * 17)) * Math.min(1, (said.e - time) / 0.06) : 0
    for (const p of b.people) {
      const talking = aloud && p.act.id === b.shot.speaker
      const q = pose(p.act, p, T0, dur, rnd(p.av.seed) * 6, p.seat)
      if (SEATED.includes(p.act.action) && p.seat) { q.tip = -1.05; q.y = p.seat - 1.76 * p.av.scale + 0.5; q.ll.x = q.rl.x = -0.5; q.head.y = -0.95; q.la.x = q.ra.x = -0.75 }
      p.av.set(q)
      p.av.express(p.act.emotion, T0, talking ? mouth : 0)
    }
    b.scenery.live.forEach((f) => f(t)); if (b.feature) stir(b.feature, t); b.fx(t)
    b.root.updateMatrixWorld(true)
    this.aim(b, t, dur, i, time - b.shot.start, b.shot.end - b.shot.start)
    this.renderer.render(this.scene, this.cam)
    return { b, t, dur, i }
  }

  /** The finished frame, lettering included. Fast movement gets real motion blur from extra exposures. */
  frame(time: number, o: { text?: boolean } = {}) {
    const c = this.ctx, { b, t, dur, i } = this.draw3d(time), { W, H } = this
    c.globalAlpha = 1; c.globalCompositeOperation = 'source-over'; c.drawImage(this.renderer.domElement, 0, 0, W, H)
    const quick = b.people.some((p) => ['run', 'run_hug', 'cartwheel', 'dance', 'jump', 'cheer'].includes(p.act.action) && !(p.act.action === 'run_hug' && t > 0.65))
    if (quick && this.quality !== 'draft') { const n = this.quality === 'max' ? 5 : 3; for (let k = 1; k < n; k++) { const at_ = Math.min(time + k / n / 48, b.shot.end - 1e-4); this.draw3d(at_); c.globalAlpha = 1 / (k + 1); c.drawImage(this.renderer.domElement, 0, 0, W, H) } c.globalAlpha = 1 }
    // soft light bleeding off bright areas
    if (this.quality !== 'draft') { const a = this.acc.getContext('2d')!, w = W >> 3, h = H >> 3; a.globalCompositeOperation = 'copy'; a.filter = 'brightness(0.62) contrast(3) blur(5px)'; a.drawImage(this.canvas2d, 0, 0, w, h); a.filter = 'none'; c.globalCompositeOperation = 'screen'; c.globalAlpha = 0.2; c.drawImage(this.acc, 0, 0, w, h, 0, 0, W, H); c.globalAlpha = 1; c.globalCompositeOperation = 'source-over' }
    if (this.quality !== 'draft') { c.globalCompositeOperation = 'soft-light'; c.globalAlpha = 0.3; c.drawImage(this.canvas2d, 0, 0); c.globalAlpha = 1; c.globalCompositeOperation = 'source-over' }
    const wash = (color: string, a: number) => { if (a > 0.003) { c.globalAlpha = clamp(a); c.fillStyle = color; c.fillRect(0, 0, W, H); c.globalAlpha = 1 } }
    const g = c.createRadialGradient(W / 2, H * 0.48, H * 0.34, W / 2, H * 0.5, H * 0.66); g.addColorStop(0, 'rgba(10,8,30,0)'); g.addColorStop(1, 'rgba(10,8,30,.34)'); c.fillStyle = g; c.fillRect(0, 0, W, H)
    const e = b.shot.effect
    if (e === 'memory') { wash('#ffdf9e', 0.16); wash('#fff3d6', 0.95 * (1 - ease(t / 0.55))) }
    if (e === 'flash') wash('#ffffff', 0.95 * (1 - ease(t / 0.4)))
    if (e === 'rewind') { c.fillStyle = 'rgba(255,255,255,.10)'; for (let k = 0; k < 7; k++) c.fillRect(0, ((rnd(k) * H + time * H * (1.4 + rnd(k + 3))) % H), W, 3 + rnd(k + 9) * H * 0.012); wash('#ffe2a8', 0.14) }
    if (i === this.script.shots.length - 1) wash('#05050c', ease((time - (this.script.seconds - 0.55)) / 0.5))
    if (o.text !== false) this.lettering(time, b, t, dur)
    return this.canvas2d
  }

  private lettering(time: number, b: Built, t: number, dur: number) {
    const c = this.ctx, { W, H } = this, s = this.script.subtitles, k = W / 1080
    c.textAlign = 'center'; c.textBaseline = 'middle'; c.lineJoin = 'round'
    if (b.shot.label) {
      const q = Math.max(0.01, pop(t / 0.32)) * (1 - ease((t - dur + 0.12) / 0.12) * 0.5); let px = 104 * k; c.font = `900 ${px}px ${FONT}`
      const txt = b.shot.label.toUpperCase(), w = c.measureText(txt).width; if (w > W * 0.84) { px *= W * 0.84 / w; c.font = `900 ${px}px ${FONT}` }
      c.save(); c.translate(W / 2, H * 0.155); c.rotate(-0.045); c.scale(q, q); c.lineWidth = px * 0.42; c.strokeStyle = '#2b49a8'; c.strokeText(txt, 0, 0); c.lineWidth = px * 0.22; c.strokeStyle = '#ffffff'; c.strokeText(txt, 0, 0); c.fillStyle = '#e5343a'; c.fillText(txt, 0, 0); c.restore()
    }
    if (!s.on) return
    const ws = this.script.words; let j = -1; for (let n = 0; n < ws.length; n++) if (time >= ws[n].s - 0.03) j = n; else break
    if (j < 0) return
    const w = ws[j], until = Math.min(w.e + 0.28, ws[j + 1]?.s ?? 1e9); if (time > until) return
    const txt = w.w.toLowerCase().replace(/[^\p{L}\p{N}'’%$&-]+/gu, ''); if (!txt) return
    let px = s.size * k; c.font = `900 ${px}px ${FONT}`; const m = c.measureText(txt).width; if (m > W * 0.86) { px *= W * 0.86 / m; c.font = `900 ${px}px ${FONT}` }
    const q = 0.72 + 0.28 * pop((time - w.s + 0.03) / 0.13), who = this.script.people.find((p) => p.id === w.who)
    c.save(); c.translate(W / 2, H * s.y); c.scale(q, q); c.shadowColor = 'rgba(0,0,0,.45)'; c.shadowBlur = 10 * k; c.shadowOffsetY = 5 * k; c.lineWidth = px * 0.25; c.strokeStyle = '#0b0b12'; c.strokeText(txt, 0, 0); c.shadowColor = 'transparent'; c.fillStyle = w.who && w.who !== 'Narrator' ? who?.color ?? '#ffd95a' : s.color; c.fillText(txt, 0, 0); c.restore()
  }
}
