import { lazy, Suspense, useEffect, useState } from 'react'
import { ArrowDown, ArrowUp, FolderOpen, ImagePlus, Play, Plus, RefreshCw, Trash2, Captions } from 'lucide-react'
import { api, type Act, type Avatar, type Bible, type Options, type Project as P, type Scene, type Settings } from '../api'
import { useDesktop } from '../device'
import { FullPlayer, Video, VideoActions } from '../Player'
import { go, link } from '../router'
import { attempt, toast, useProject, useStore, type SaveState } from '../store'
import { personScript, sceneScript } from '../stage/script'
import { Area, clock, Confirm, Field, Progress, Segments, Select, sentence, Sheet, Slider, Switch } from '../ui'

const StageView = lazy(() => import('../stage/View'))
const staged = (p: P) => !!p.scenes[0]?.shot
const NARRATOR = 'Narrator'
const newId = () => Array.from(crypto.getRandomValues(new Uint8Array(6)), (b) => b.toString(16).padStart(2, '0')).join('')
const sceneImg = (p: P, s: Scene) => `/api/projects/${p.id}/scenes/${s.id}.jpg?v=${Math.round((s.image ?? 0) * 1000)}`
const pct = (v: number) => `${Math.round(v * 100)}%`
type Edit = (change: (p: P) => Partial<P>) => void
type Ctx = { p: P; edit: Edit; busy: boolean; settings: Settings | null; flush: () => Promise<boolean>; put: (p: P) => void }

function Saved({ state }: { state: SaveState }) {
  if (typeof state === 'object') return <p className="bad" role="alert">Not saved. {state.error}</p>
  return <p className="saved" aria-live="polite">{state === 'saved' ? 'Saved' : 'Saving'}</p>
}

const changeScene = (edit: Edit, id: string, c: Partial<Scene>) => edit((p) => ({ scenes: p.scenes.map((s) => (s.id === id ? { ...s, ...c } : s)) }))

function Redraw({ c, s }: { c: Ctx; s: Scene }) {
  const job = useStore((st) => (c.p.job ? st.jobs[c.p.job.id] ?? c.p.job : null))
  const mine = job?.params.scene_id === s.id
  const run = () => attempt(async () => { if (await c.flush()) c.put(await api<P>(`/projects/${c.p.id}/scenes/${s.id}/redraw`, 'POST')) })
  if (mine && job && (job.status === 'running' || job.status === 'queued')) return <Progress job={job} />
  return <button className="btn" disabled={c.busy} onClick={run}><ImagePlus />{s.image ? (s.image_stale ? 'Redraw with changes' : 'Redraw picture') : 'Draw picture'}</button>
}

function SceneEditor({ c, s, n }: { c: Ctx; s: Scene; n: number }) {
  const { p, edit, busy, settings } = c
  const up = (x: Partial<Scene>) => changeScene(edit, s.id, x)
  if (s.shot) return <StageEditor c={c} s={s} n={n} />
  return (
    <div className="scene-editor">
      <div className="scene-pic">
        {s.image ? <img src={sceneImg(p, s)} alt={s.visual} /> : <div className="blank">No picture yet</div>}
        {s.image_stale && <span className="tag">Older than your edits</span>}
      </div>
      <div className="scene-form">
        <Field label="Narration" hint={n === 1 ? 'The first scene opens with "In this town".' : undefined}>{(id) => <Area id={id} value={s.text} disabled={busy} maxLength={500} onChange={(text) => up({ text })} />}</Field>
        <Field label="Picture">{(id) => <Area id={id} value={s.visual} disabled={busy} maxLength={800} rows={3} onChange={(visual) => up({ visual })} />}</Field>
        {p.bible && (
          <fieldset className="chips"><legend>In the picture</legend>
            {p.bible.people.map((x) => <label key={x.id}><input type="checkbox" disabled={busy} checked={s.people.includes(x.id)} onChange={(e) => up({ people: e.target.checked ? [...s.people, x.id] : s.people.filter((y) => y !== x.id) })} /><span>{x.id}</span></label>)}
            <label><input type="checkbox" disabled={busy} checked={s.shows_town ?? true} onChange={(e) => up({ shows_town: e.target.checked })} /><span>The town</span></label>
          </fieldset>
        )}
      </div>
      <div className="scene-more">
        {settings && (
          <div className="grid3">
            <Field label="Camera">{(id) => <Select id={id} disabled={busy} value={s.camera} onChange={(camera) => up({ camera })} options={settings.choices.cameras} />}</Field>
            <Field label="Air">{(id) => <Select id={id} disabled={busy} value={s.atmosphere} onChange={(atmosphere) => up({ atmosphere })} options={settings.choices.atmospheres} />}</Field>
            <Field label="Sound effect">{(id) => <Select id={id} disabled={busy} value={s.sfx} onChange={(sfx) => up({ sfx })} options={settings.choices.sfx} />}</Field>
          </div>
        )}
        <Redraw c={c} s={s} />
      </div>
    </div>
  )
}

function Swatch({ label, value, colors, onChange, disabled }: { label: string; value: string; colors: Record<string, string>; onChange: (v: string) => void; disabled?: boolean }) {
  return <fieldset className="swatches"><legend>{label}</legend>
    {Object.entries(colors).map(([name, hex]) => <label key={hex} title={sentence(name)}><input type="radio" name={`${label}-swatch`} disabled={disabled} checked={value.toLowerCase() === hex} onChange={() => onChange(hex)} /><i style={{ background: hex }} /><span className="sr">{sentence(name)}</span></label>)}
  </fieldset>
}

/** A scene on the animated stage: who says what, where, and what everybody is doing. It plays live while you change it. */
function StageEditor({ c, s, n }: { c: Ctx; s: Scene; n: number }) {
  const { p, edit, busy, settings } = c
  const shot = s.shot!, people = p.bible?.people ?? [], list = settings?.choices.stage
  const up = (x: Partial<Scene>) => changeScene(edit, s.id, x)
  const show = (x: Partial<typeof shot>) => up({ shot: { ...shot, ...x } })
  const act = (id: string, x: Partial<Act>) => show({ cast: shot.cast.map((a) => (a.id === id ? { ...a, ...x } : a)) })
  const toggle = (id: string, on: boolean) => show({ cast: on ? [...shot.cast, { id, action: 'idle', emotion: 'happy', hold: 'none' }] : shot.cast.filter((a) => a.id !== id) })
  return (
    <div className="scene-editor">
      <div className="scene-pic live"><Suspense fallback={<div className="blank">Setting the stage</div>}><StageView script={sceneScript(p, s, p.options)} label={`Live preview of scene ${n}`} /></Suspense></div>
      <div className="scene-form">
        <Field label="Who speaks">{(id) => <Select id={id} disabled={busy || n === 1} value={shot.speaker} onChange={(speaker) => show({ speaker, cast: speaker === NARRATOR || shot.cast.some((a) => a.id === speaker) ? shot.cast : [{ id: speaker, action: 'talk', emotion: 'happy', hold: 'none' }, ...shot.cast].slice(0, 3) })} options={[[NARRATOR, 'Narrator'], ...people.map((x) => [x.id, x.id] as [string, string])]} />}</Field>
        <Field label="Line" hint={n === 1 ? 'The first scene opens with "In this town".' : undefined}>{(id) => <Area id={id} value={s.text} disabled={busy} maxLength={500} onChange={(text) => up({ text })} />}</Field>
        {list && <Field label="Place">{(id) => <Select id={id} disabled={busy} value={shot.place} onChange={(place) => show({ place })} options={list.places} />}</Field>}
        <fieldset className="chips"><legend>On screen, up to three</legend>
          {people.map((x) => { const on = shot.cast.some((a) => a.id === x.id); return <label key={x.id}><input type="checkbox" disabled={busy || (!on && shot.cast.length >= 3)} checked={on} onChange={(e) => toggle(x.id, e.target.checked)} /><span>{x.id}</span></label> })}
          <label><input type="checkbox" disabled={busy} checked={shot.crowd} onChange={(e) => show({ crowd: e.target.checked })} /><span>A crowd</span></label>
        </fieldset>
      </div>
      {list && <div className="scene-more">
        {shot.cast.map((a) => <fieldset className="actor" key={a.id}><legend>{a.id}</legend><div className="grid3">
          <Field label="Does">{(id) => <Select id={id} disabled={busy} value={a.action} onChange={(action) => act(a.id, { action })} options={list.actions} />}</Field>
          <Field label="Feels">{(id) => <Select id={id} disabled={busy} value={a.emotion} onChange={(emotion) => act(a.id, { emotion })} options={list.emotions} />}</Field>
          <Field label="Holds">{(id) => <Select id={id} disabled={busy} value={a.hold} onChange={(hold) => act(a.id, { hold })} options={list.props} />}</Field>
        </div></fieldset>)}
        <div className="grid3">
          <Field label="Thing in the scene">{(id) => <Select id={id} disabled={busy} value={shot.feature} onChange={(feature) => show({ feature })} options={list.features} />}</Field>
          <Field label="Camera">{(id) => <Select id={id} disabled={busy} value={s.camera} onChange={(camera) => up({ camera })} options={list.cameras} />}</Field>
          <Field label="Effect">{(id) => <Select id={id} disabled={busy} value={shot.effect} onChange={(effect) => show({ effect })} options={list.effects} />}</Field>
          <Field label="Time">{(id) => <Select id={id} disabled={busy} value={shot.time} onChange={(time) => show({ time })} options={list.times} />}</Field>
          <Field label="Weather">{(id) => <Select id={id} disabled={busy} value={shot.weather} onChange={(weather) => show({ weather })} options={list.weather} />}</Field>
          <Field label="Sound">{(id) => <Select id={id} disabled={busy} value={s.sfx} onChange={(sfx) => up({ sfx })} options={list.sounds} />}</Field>
          <Field label="Big label" hint="Such as One year later">{(id) => <input id={id} disabled={busy} maxLength={24} value={shot.label} onChange={(e) => show({ label: e.target.value })} />}</Field>
          {shot.feature !== 'none' && <Field label="Words on the thing">{(id) => <input id={id} disabled={busy} maxLength={40} value={shot.feature_text} onChange={(e) => show({ feature_text: e.target.value })} />}</Field>}
          {shot.cast.some((a) => a.hold !== 'none') && <Field label="Words on what is held">{(id) => <input id={id} disabled={busy} maxLength={40} value={shot.hold_text} onChange={(e) => show({ hold_text: e.target.value })} />}</Field>}
        </div>
        <Switch label="Party decorations" disabled={busy} checked={shot.party} onChange={(party) => show({ party })} />
      </div>}
    </div>
  )
}

const freshLook: Avatar = { skin: '#f3b98b', hair: 'short', hair_color: '#5b3424', top: '#3f7fd0', pattern: 'plain', pattern_color: '#fbf6ec', bottom: 'trousers', bottom_color: '#2b3f7c', extra: [], build: 'adult' }
const BUILD: Record<string, string> = { boy: 'child', girl: 'child', man: 'adult', woman: 'adult', old_man: 'old', old_woman: 'old', creature: 'round' }

function CastEditor({ c, bible }: { c: Ctx; bible: Bible }) {
  const { p, edit, busy, settings } = c
  const [open, setOpen] = useState(0)
  const [name, setName] = useState('')
  const list = settings?.choices.stage
  const x = bible.people[Math.min(open, bible.people.length - 1)]
  const change = (id: string, v: Partial<(typeof bible.people)[0]>) => edit((q) => ({ bible: { ...q.bible!, people: q.bible!.people.map((y) => (y.id === id ? { ...y, ...v } : y)) } }))
  const wear = (v: Partial<Avatar>) => change(x.id, { avatar: { ...x.avatar!, ...v } })
  const clean = name.trim(), taken = clean.toLowerCase() === 'narrator' || bible.people.some((y) => y.id.toLowerCase() === clean.toLowerCase())
  const used = x && p.scenes.some((s) => s.shot?.speaker === x.id || s.shot?.cast.some((a) => a.id === x.id))
  const add = () => {
    edit((q) => ({ bible: { ...q.bible!, people: [...q.bible!.people, { id: clean, look: '', seed: 0, kind: 'man', color: '#8fd4ff', avatar: freshLook }] } }))
    setOpen(bible.people.length); setName('')
  }
  return (
    <section className="stack">
      <h2>Cast</h2>
      {bible.people.length > 0 && <Field label="Character">{(id) => <Select id={id} value={String(Math.min(open, bible.people.length - 1))} onChange={(v) => setOpen(Number(v))} options={bible.people.map((y, i) => [String(i), y.id])} />}</Field>}
      {x?.avatar && list && <div className="cast">
        <div className="scene-pic live"><Suspense fallback={<div className="blank">Setting the stage</div>}><StageView script={personScript(bible, x.id)} label={`${x.id}, as they look in the video`} /></Suspense></div>
        <div className="stack">
          <div className="grid2">
            <Field label="Voice and size">{(id) => <Select id={id} disabled={busy} value={x.kind ?? 'man'} onChange={(kind) => change(x.id, { kind, avatar: { ...x.avatar!, build: BUILD[kind] } })} options={list.kinds} />}</Field>
            <Field label="Hair">{(id) => <Select id={id} disabled={busy} value={x.avatar!.hair} onChange={(hair) => wear({ hair })} options={list.hair} />}</Field>
            <Field label="Pattern">{(id) => <Select id={id} disabled={busy} value={x.avatar!.pattern} onChange={(pattern) => wear({ pattern })} options={list.patterns} />}</Field>
            <Field label="Bottoms">{(id) => <Select id={id} disabled={busy} value={x.avatar!.bottom} onChange={(bottom) => wear({ bottom })} options={list.bottoms} />}</Field>
          </div>
          <Swatch label="Skin" disabled={busy} value={x.avatar.skin} colors={list.skins} onChange={(skin) => wear({ skin })} />
          <Swatch label="Hair color" disabled={busy} value={x.avatar.hair_color} colors={list.hair_colors} onChange={(hair_color) => wear({ hair_color })} />
          <Swatch label="Top color" disabled={busy} value={x.avatar.top} colors={list.colors} onChange={(top) => wear({ top })} />
          <Swatch label="Bottoms color" disabled={busy} value={x.avatar.bottom_color} colors={list.colors} onChange={(bottom_color) => wear({ bottom_color })} />
          <fieldset className="chips"><legend>Extras, up to six</legend>
            {list.extras.map((e) => { const on = x.avatar!.extra.includes(e); return <label key={e}><input type="checkbox" disabled={busy || (!on && x.avatar!.extra.length >= 6)} checked={on} onChange={(ev) => wear({ extra: ev.target.checked ? [...x.avatar!.extra, e] : x.avatar!.extra.filter((y) => y !== e) })} /><span>{sentence(e)}</span></label> })}
          </fieldset>
          {!used && <button className="quiet danger" disabled={busy} onClick={() => { edit((q) => ({ bible: { ...q.bible!, people: q.bible!.people.filter((y) => y.id !== x.id) } })); setOpen(0) }}><Trash2 />Remove {x.id}</button>}
        </div>
      </div>}
      {bible.people.length < 8 && <div className="add-person">
        <Field label="New character's name" hint={clean && taken ? 'That name is already used.' : undefined}>{(id) => <input id={id} disabled={busy} maxLength={20} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
        <button className="btn" disabled={busy || !clean || taken} onClick={add}><Plus />Add character</button>
      </div>}
    </section>
  )
}

function SceneTools({ c, s, i, onGone }: { c: Ctx; s: Scene; i: number; onGone: (next: string | null) => void }) {
  const { p, edit, busy } = c
  const [ask, setAsk] = useState(false)
  const move = (d: number) => edit((q) => { const l = [...q.scenes]; const at = l.findIndex((x) => x.id === s.id); [l[at], l[at + d]] = [l[at + d], l[at]]; return { scenes: l } })
  const add = () => {
    const scene: Scene = { id: newId(), ...(s.shot ? { shot: { ...s.shot, speaker: NARRATOR, label: '' } } : {}), text: 'Write what the narrator says here.', visual: s.visual, people: s.people, shows_town: s.shows_town, camera: s.shot ? (s.camera === 'medium' ? 'close' : 'medium') : s.camera === 'push_in' ? 'pull_out' : 'push_in', atmosphere: s.atmosphere, sfx: 'none', seed: 0 }
    edit((q) => { const l = [...q.scenes]; l.splice(l.findIndex((x) => x.id === s.id) + 1, 0, scene); return { scenes: l } })
    onGone(scene.id)
  }
  const last = p.scenes.length - 1
  return (
    <div className="scene-tools">
      <button className="icon" aria-label="Move scene earlier" title="Move earlier" disabled={busy || i <= 1} onClick={() => move(-1)}><ArrowUp /></button>
      <button className="icon" aria-label="Move scene later" title="Move later" disabled={busy || i === 0 || i === last} onClick={() => move(1)}><ArrowDown /></button>
      <button className="icon" aria-label="Add a scene after this one" title="Add a scene after" disabled={busy || p.scenes.length >= 60} onClick={add}><Plus /></button>
      <button className="icon" aria-label="Delete scene" title="Delete scene" disabled={busy || i === 0 || p.scenes.length < 3} onClick={() => setAsk(true)}><Trash2 /></button>
      {ask && <Confirm title={`Delete scene ${i + 1}?`} body={`"${s.text}" will be cut from the story.`} action="Delete scene" onClose={() => setAsk(false)}
        onYes={() => { onGone(p.scenes[i - 1]?.id ?? null); edit((q) => ({ scenes: q.scenes.filter((x) => x.id !== s.id) })) }} />}
    </div>
  )
}

function StoryTab({ c }: { c: Ctx }) {
  const { p, edit, busy, settings } = c
  const stage = staged(p)
  const full = stage ? p.scenes.map((s) => (s.shot?.speaker && s.shot.speaker !== NARRATOR ? `${s.shot.speaker}: ${s.text}` : s.text)).join('\n') : p.scenes.map((s) => s.text).join(' ')
  const [text, setText] = useState<string | null>(null)
  const [ask, setAsk] = useState(false)
  const gen = (body: object, done: string) => attempt(async () => { if (await c.flush()) { c.put(await api<P>(`/projects/${p.id}/generate`, 'POST', body)); setText(null); toast(done) } })
  const bible = p.bible
  return (
    <div className="stack">
      <Field label="Title">{(id) => <input id={id} value={p.title} disabled={busy} maxLength={120} onChange={(e) => edit(() => ({ title: e.target.value }))} />}</Field>
      <Field label="Whole story" hint={text !== null && text !== full ? 'Cutting new scenes replaces the current scenes and their pictures.' : stage ? `${p.words} words. One line for each scene. Start a line with a name and a colon to let that character say it.` : `${p.words} words. Small fixes are quicker scene by scene.`}>
        {(id) => <Area id={id} rows={stage ? 12 : 6} maxLength={3000} disabled={busy} value={text ?? full} onChange={setText} />}
      </Field>
      <div className="actions">
        {text !== null && text !== full && <><button className="btn primary" disabled={busy} onClick={() => gen({ target: 'story', text }, 'Cutting new scenes')}>Cut new scenes</button><button className="btn" onClick={() => setText(null)}>Undo changes</button></>}
        {(text === null || text === full) && <button className="btn" disabled={busy} onClick={() => setAsk(true)}><RefreshCw />Write a different story</button>}
      </div>
      {ask && <Confirm title="Write a different story?" body="The current story, its scenes and pictures are replaced. The idea and settings stay." action="Replace story" onClose={() => setAsk(false)} onYes={() => gen({ target: 'story', rewrite: true }, 'Writing a different story')} />}
      {bible && stage && <CastEditor c={c} bible={bible} />}
      {bible && !stage && (
        <section className="stack">
          <h2>Cast and town</h2>
          <p className="hint">Every picture is drawn from these, so changing one redraws the scenes that use it.</p>
          {bible.people.map((x, i) => <Field key={i} label={x.id}>{(id) => <Area id={id} disabled={busy} maxLength={500} value={x.look} onChange={(look) => edit((q) => ({ bible: { ...q.bible!, people: q.bible!.people.map((y, k) => (k === i ? { ...y, look } : y)) } }))} />}</Field>)}
          <Field label="Town">{(id) => <Area id={id} disabled={busy} maxLength={600} value={bible.setting} onChange={(setting) => edit((q) => ({ bible: { ...q.bible!, setting } }))} />}</Field>
          <Field label="Colors and light">{(id) => <Area id={id} disabled={busy} maxLength={300} rows={1} value={bible.palette} onChange={(palette) => edit((q) => ({ bible: { ...q.bible!, palette } }))} />}</Field>
          {settings && <Field label="Story mood" hint="Picks the score when Music is set to match the story.">{(id) => <Select id={id} disabled={busy} value={bible.mood} onChange={(mood) => edit((q) => ({ bible: { ...q.bible!, mood } }))} options={settings.choices.moods} />}</Field>}
        </section>
      )}
    </div>
  )
}

export const STYLES: [string, string][] = [['stage', 'Animated blocky characters'], ['roblox', 'Blocky still pictures'], ['film', 'Realistic still pictures']]
export const LENGTHS: [string, string][] = [['32', 'About 30 seconds'], ['45', 'About 45 seconds'], ['60', 'Up to 60 seconds'], ['90', 'About 90 seconds'], ['120', 'About 2 minutes']]
export const TONES: [string, string][] = [['heart', 'Funny, then moving'], ['creepy', 'Creepy']]

const near = (v: number) => LENGTHS.map(([x]) => Number(x)).reduce((a, b) => (Math.abs(b - v) < Math.abs(a - v) ? b : a))

/** Shared by a project and by Settings, where it edits the defaults. */
export function LookAndSound({ o, set, settings, disabled }: { o: Options; set: (x: Partial<Options>) => void; settings: Settings; disabled?: boolean }) {
  const stage = o.image_style === 'stage'
  return (
    <div className="stack">
      <section className="stack"><h2>Story</h2><div className="grid2">
        <Field label="Kind of story">{(id) => <Select id={id} disabled={disabled} value={o.tone ?? 'heart'} onChange={(tone) => set({ tone })} options={TONES} />}</Field>
        <Field label="Length">{(id) => <Select id={id} disabled={disabled} value={String(near(o.target_seconds))} onChange={(x) => set({ target_seconds: Number(x) })} options={LENGTHS} />}</Field>
      </div><p className="hint">These shape the next story that is written.</p></section>
      <section className="stack"><h2>Narration</h2>
        <Field label="Narrator" hint={stage ? 'The characters have voices of their own.' : undefined}>{(id) => <Select id={id} disabled={disabled} value={o.voice} onChange={(voice) => set({ voice })} options={settings.voices.map((x) => [x.id, x.label])} />}</Field>
        <Slider label="Pace" disabled={disabled} value={o.voice_speed} min={0.75} max={1.2} step={0.01} show={pct} onChange={(voice_speed) => set({ voice_speed })} />
        <Slider label="Depth" disabled={disabled} value={o.voice_pitch} min={-4} max={1} step={0.5} show={(v) => (v === 0 ? 'Natural' : `${v > 0 ? '+' : ''}${v} semitones`)} onChange={(voice_pitch) => set({ voice_pitch })} />
      </section>
      <section className="stack"><h2>Music and effects</h2>
        <Field label="Music" hint={settings.music_files.length ? undefined : 'To use your own track, put an audio file in the data/music folder on the PC.'}>
          {(id) => <Select id={id} disabled={disabled} value={o.music_file ? `file:${o.music_file}` : o.music_mood} onChange={(v) => set(v.startsWith('file:') ? { music_file: v.slice(5) } : { music_mood: v, music_file: null })}
            options={[['auto', 'Light, then a warm swell'], 'playful', 'dread', 'sorrow', 'ritual', 'static', ...settings.music_files.map((f) => [`file:${f}`, f] as [string, string])]} />}
        </Field>
        <Slider label="Music volume" disabled={disabled} value={o.music_volume} min={0} max={1} step={0.05} show={pct} onChange={(music_volume) => set({ music_volume })} />
        <Slider label="Effects volume" disabled={disabled} value={o.sfx_volume} min={0} max={1} step={0.05} show={pct} onChange={(sfx_volume) => set({ sfx_volume })} />
      </section>
      <section className="stack"><h2>Captions</h2>
        <Switch label="Show captions" disabled={disabled} checked={o.subtitles} onChange={(subtitles) => set({ subtitles })} />
        {o.subtitles && <>
          <div className={stage ? 'caption-demo toy' : 'caption-demo'} aria-hidden="true">{stage ? <span style={{ color: o.subtitle_color }}>stars</span> : <><span>NOBODY</span> <span style={{ color: o.subtitle_color }}>ANSWERS</span></>}</div>
          <div className="swatches" role="radiogroup" aria-label="Caption color">
            {[['#FFFFFF', 'White'], ['#FFD23F', 'Lamp yellow'], ['#FF5A4E', 'Brake red'], ['#7CF29A', 'Exit green'], ['#6FD3FF', 'Ice blue'], ['#FF9EDB', 'Neon pink']].map(([h, l]) => <label key={h} title={l}><input type="radio" name="sub" disabled={disabled} checked={o.subtitle_color.toUpperCase() === h} onChange={() => set({ subtitle_color: h })} /><i style={{ background: h }} /><span className="sr">{l}</span></label>)}
          </div>
          <Slider label="Size" disabled={disabled} value={o.subtitle_size} min={56} max={140} step={4} show={(v) => `${v} px`} onChange={(subtitle_size) => set({ subtitle_size })} />
          <Slider label="Height on screen" disabled={disabled} value={o.subtitle_position} min={0.25} max={0.8} step={0.01} show={(v) => `${pct(v)} down`} onChange={(subtitle_position) => set({ subtitle_position })} />
        </>}
      </section>
      <section className="stack"><h2>Picture and motion</h2>
        <Field label="Picture style" hint={stage ? 'Moving blocky characters, drawn live on the PC.' : 'Still pictures. These need the picture model, about 5 GB.'}>{(id) => <Select id={id} disabled={disabled} value={o.image_style ?? 'film'} onChange={(image_style) => set({ image_style })} options={STYLES} />}</Field>
        {!stage && <>
        <Field label="Picture size" hint="Changing this redraws every picture.">{(id) => <Select id={id} disabled={disabled} value={o.image_quality} onChange={(image_quality) => set({ image_quality })} options={[['draft', 'Draft, fastest'], ['standard', 'Standard'], ['high', 'High, slowest']]} />}</Field>
        <Slider label="Camera movement" disabled={disabled} value={o.motion} min={0} max={1.5} step={0.1} show={pct} onChange={(motion) => set({ motion })} />
        <Slider label="Fog" disabled={disabled} value={o.fog} min={0} max={1} step={0.05} show={pct} onChange={(fog) => set({ fog })} />
        <Slider label="Film grain" disabled={disabled} value={o.grain} min={0} max={1} step={0.05} show={pct} onChange={(grain) => set({ grain })} /></>}
      </section>
      <section className="stack"><h2>Export</h2>
        <Field label="Quality">{(id) => <Select id={id} disabled={disabled} value={o.video_quality} onChange={(video_quality) => set({ video_quality })} options={[['draft', 'Draft, small file'], ['high', 'High'], ['max', 'Maximum, large file']]} />}</Field>
        <Field label="Encoder">{(id) => <Select id={id} disabled={disabled} value={o.encoder} onChange={(encoder) => set({ encoder })} options={[['auto', 'Automatic'], ['amf', 'AMD graphics card'], ['x264', 'Processor']]} />}</Field>
        <p className="hint">Always 1080 by 1920 at 30 frames per second, MP4.</p>
      </section>
    </div>
  )
}

function Export({ c, play }: { c: Ctx; play?: () => void }) {
  const { p, busy } = c
  const local = useStore((s) => s.session?.local)
  const job = useStore((s) => (p.job ? s.jobs[p.job.id] ?? p.job : null))
  const live = job && (job.status === 'running' || job.status === 'queued')
  const last = useStore((s) => Object.values(s.jobs).filter((j) => j.project_id === p.id).sort((a, b) => b.updated - a.updated)[0])
  const run = (target: string) => attempt(async () => { if (await c.flush()) c.put(await api<P>(`/projects/${p.id}/generate`, 'POST', { target })) })
  const ready = p.video && !p.video.stale
  return (
    <div className="export">
      {live ? <><Progress job={job} street /><button className="btn" disabled={job.message === 'Stopping'} onClick={() => attempt(() => api(`/jobs/${job.id}/cancel`, 'POST'))}>Stop</button></> : <>
        {last?.status === 'failed' && <p className="bad" role="alert">{last.error}</p>}
        {!ready && <button className="btn primary big" disabled={busy} onClick={() => run('video')}>{p.video ? 'Update the video' : p.scenes.length ? 'Make the video' : 'Write and make the video'}</button>}
        {p.video && p.video.stale && <p className="hint">You changed something since this video was made. Only the changed parts are redone.</p>}
      </>}
      {play && p.video && <button className="btn" onClick={play}><Play />Watch full screen</button>}
      {p.video && <VideoActions p={p} />}
      {p.video && <div className="minor">
        <a className="quiet" href={`/api/projects/${p.id}/captions.srt`} download><Captions />Captions file</a>
        {local && <button className="quiet" onClick={() => attempt(async () => { const r = await api<{ path: string }>(`/projects/${p.id}/reveal`, 'POST'); toast(`Copied to ${r.path}`) })}><FolderOpen />Show in folder</button>}
      </div>}
    </div>
  )
}

export default function Project({ pid }: { pid: string }) {
  const { project: p, missing, save, edit, flush, put } = useProject(pid)
  const jobState = useStore((s) => (p?.job ? s.jobs[p.job.id]?.status : undefined))
  const desktop = useDesktop()
  const [settings, setSettings] = useState<Settings | null>(null)
  const [tab, setTab] = useState<'scenes' | 'story' | 'look'>('scenes')
  const [sel, setSel] = useState<string | null>(null)
  const [full, setFull] = useState(false)
  const [ask, setAsk] = useState(false)
  useEffect(() => { attempt(async () => setSettings(await api<Settings>('/settings'))) }, [])
  useEffect(() => { document.title = p?.title ? `${p.title}, TownTales AI` : 'TownTales AI'; return () => { document.title = 'TownTales AI' } }, [p?.title])
  if (missing) return <div className="page"><div className="empty"><h2>This story is gone</h2><p>It was deleted, perhaps from another device.</p><a className="btn" {...link('/library')}>Open library</a></div></div>
  if (!p) return <div className="page"><div className="frame loading solo" /></div>

  const busy = !!p.job && (jobState ?? p.job.status) !== 'done' && (jobState ?? p.job.status) !== 'failed' && (jobState ?? p.job.status) !== 'cancelled'
  const c: Ctx = { p, edit, busy, settings, flush, put }
  const open = p.scenes.find((s) => s.id === sel) ?? (desktop ? p.scenes[0] : undefined)
  const at = open ? p.scenes.indexOf(open) : -1
  const title = p.title || (p.topic ? `In this town, ${p.topic}` : 'New story')

  const list = (
    <ol className="scenes">
      {p.scenes.map((s, i) => (
        <li key={s.id}><button className="scene" aria-current={desktop && open?.id === s.id ? 'true' : undefined} onClick={() => setSel(s.id)}>
          <span className="thumb">{s.image ? <img src={sceneImg(p, s)} alt="" loading="lazy" /> : <i />}</span>
          <span className="scene-text"><b>{s.text}</b><small>{s.start != null ? `${clock(s.start)}, ` : ''}{sentence(s.camera)}{s.image_stale ? ', needs redraw' : ''}</small></span>
        </button></li>
      ))}
    </ol>
  )
  const empty = <div className="empty"><h2>{busy ? 'The story is being written' : 'No story yet'}</h2><p>{busy ? 'Scenes appear here as soon as it is done.' : 'Writing stopped before there was a story.'}</p></div>
  const tabs = <Segments label="Part of the project" value={tab} onChange={setTab} options={[['scenes', `Scenes${p.scenes.length ? ` (${p.scenes.length})` : ''}`], ['story', 'Story'], ['look', 'Look and sound']]} />
  const look = settings && <LookAndSound o={p.options} settings={settings} disabled={busy} set={(x) => edit((q) => ({ options: { ...q.options, ...x } }))} />
  const length = p.seconds ?? p.estimate, limit = p.options.target_seconds > 60 ? p.options.target_seconds * 1.2 : 60
  const facts = <p className="facts">{length ? `${p.seconds ? '' : 'About '}${Math.round(length)} seconds` : 'Length not known yet'}{length && (length > limit + 0.4 || length < 29.5) ? <span className="bad"> {length > limit ? `Over ${Math.round(limit)} seconds. Trim some lines.` : 'Under 30 seconds. Add some lines.'}</span> : null}</p>
  const remove = <button className="quiet danger" disabled={busy} onClick={() => setAsk(true)}><Trash2 />Delete story</button>
  const dialogs = <>
    {full && p.video && <FullPlayer p={p} onClose={() => setFull(false)} />}
    {ask && <Confirm title="Delete this story?" body="The text, pictures and video are removed from your PC. This cannot be undone." action="Delete" onClose={() => setAsk(false)} onYes={() => attempt(async () => { await api(`/projects/${p.id}`, 'DELETE'); toast('Story deleted'); go('/library', true) })} />}
  </>

  if (desktop) return (
    <div className="studio">
      <div className="studio-main">
        <header className="studio-head"><div><h1>{title}</h1>{facts}</div><Saved state={save} /></header>
        {p.scenes.length ? <>{tabs}
          {tab === 'scenes' ? <div className="studio-scenes">{list}{open && <div className="studio-edit"><div className="row"><h2>Scene {at + 1}</h2><SceneTools c={c} s={open} i={at} onGone={setSel} /></div><SceneEditor key={open.id} c={c} s={open} n={at + 1} /></div>}</div>
            : <div className="studio-form">{tab === 'story' ? <StoryTab c={c} /> : look}</div>}</> : empty}
      </div>
      <aside className="studio-side">
        <div className="screen">{p.video ? <Video p={p} /> : p.scenes.find((s) => s.image) ? <img src={sceneImg(p, p.scenes.find((s) => s.image)!)} alt="" /> : <div className="blank">The video plays here</div>}</div>
        <Export c={c} />{remove}
      </aside>{dialogs}
    </div>
  )
  return (
    <div className="page project">
      <header><h1>{title}</h1><div className="row">{facts}<Saved state={save} /></div></header>
      {p.video && <button className="hero" onClick={() => setFull(true)} aria-label="Watch full screen"><img src={`/api/projects/${p.id}/poster.jpg?v=${Math.round(p.video.version * 1000)}`} alt="" /><span className="play"><svg viewBox="0 0 24 24"><path d="M7 4.5v15l12-7.5z" /></svg></span></button>}
      <Export c={c} />
      {p.scenes.length ? <>{tabs}{tab === 'scenes' ? list : tab === 'story' ? <StoryTab c={c} /> : look}</> : empty}
      {remove}
      {open && <Sheet tall title={`Scene ${at + 1} of ${p.scenes.length}`} onClose={() => { setSel(null); flush() }} footer={<><SceneTools c={c} s={open} i={at} onGone={setSel} /><Saved state={save} /></>}><SceneEditor key={open.id} c={c} s={open} n={at + 1} /></Sheet>}
      {dialogs}
    </div>
  )
}
