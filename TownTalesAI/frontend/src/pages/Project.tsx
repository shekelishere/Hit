import { useEffect, useState } from 'react'
import { ArrowDown, ArrowUp, FolderOpen, ImagePlus, Play, Plus, RefreshCw, Trash2, Captions } from 'lucide-react'
import { api, type Options, type Project as P, type Scene, type Settings } from '../api'
import { useDesktop } from '../device'
import { FullPlayer, Video, VideoActions } from '../Player'
import { go, link } from '../router'
import { attempt, toast, useProject, useStore, type SaveState } from '../store'
import { Area, clock, Confirm, Field, Progress, Segments, Select, sentence, Sheet, Slider, Switch } from '../ui'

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

function SceneTools({ c, s, i, onGone }: { c: Ctx; s: Scene; i: number; onGone: (next: string | null) => void }) {
  const { p, edit, busy } = c
  const [ask, setAsk] = useState(false)
  const move = (d: number) => edit((q) => { const l = [...q.scenes]; const at = l.findIndex((x) => x.id === s.id); [l[at], l[at + d]] = [l[at + d], l[at]]; return { scenes: l } })
  const add = () => {
    const scene: Scene = { id: newId(), text: 'Write what the narrator says here.', visual: s.visual, people: s.people, shows_town: s.shows_town, camera: s.camera === 'push_in' ? 'pull_out' : 'push_in', atmosphere: s.atmosphere, sfx: 'none', seed: 0 }
    edit((q) => { const l = [...q.scenes]; l.splice(l.findIndex((x) => x.id === s.id) + 1, 0, scene); return { scenes: l } })
    onGone(scene.id)
  }
  const last = p.scenes.length - 1
  return (
    <div className="scene-tools">
      <button className="icon" aria-label="Move scene earlier" title="Move earlier" disabled={busy || i <= 1} onClick={() => move(-1)}><ArrowUp /></button>
      <button className="icon" aria-label="Move scene later" title="Move later" disabled={busy || i === 0 || i === last} onClick={() => move(1)}><ArrowDown /></button>
      <button className="icon" aria-label="Add a scene after this one" title="Add a scene after" disabled={busy || p.scenes.length >= 24} onClick={add}><Plus /></button>
      <button className="icon" aria-label="Delete scene" title="Delete scene" disabled={busy || i === 0 || p.scenes.length < 3} onClick={() => setAsk(true)}><Trash2 /></button>
      {ask && <Confirm title={`Delete scene ${i + 1}?`} body={`"${s.text}" will be cut from the story.`} action="Delete scene" onClose={() => setAsk(false)}
        onYes={() => { onGone(p.scenes[i - 1]?.id ?? null); edit((q) => ({ scenes: q.scenes.filter((x) => x.id !== s.id) })) }} />}
    </div>
  )
}

function StoryTab({ c }: { c: Ctx }) {
  const { p, edit, busy, settings } = c
  const full = p.scenes.map((s) => s.text).join(' ')
  const [text, setText] = useState<string | null>(null)
  const [ask, setAsk] = useState(false)
  const gen = (body: object, done: string) => attempt(async () => { if (await c.flush()) { c.put(await api<P>(`/projects/${p.id}/generate`, 'POST', body)); setText(null); toast(done) } })
  const bible = p.bible
  return (
    <div className="stack">
      <Field label="Title">{(id) => <input id={id} value={p.title} disabled={busy} maxLength={120} onChange={(e) => edit(() => ({ title: e.target.value }))} />}</Field>
      <Field label="Whole story" hint={text !== null && text !== full ? 'Cutting new scenes replaces the current scenes and their pictures.' : `${p.words} words. Small fixes are quicker scene by scene.`}>
        {(id) => <Area id={id} rows={6} maxLength={2800} disabled={busy} value={text ?? full} onChange={setText} />}
      </Field>
      <div className="actions">
        {text !== null && text !== full && <><button className="btn primary" disabled={busy} onClick={() => gen({ target: 'story', text }, 'Cutting new scenes')}>Cut new scenes</button><button className="btn" onClick={() => setText(null)}>Undo changes</button></>}
        {(text === null || text === full) && <button className="btn" disabled={busy} onClick={() => setAsk(true)}><RefreshCw />Write a different story</button>}
      </div>
      {ask && <Confirm title="Write a different story?" body="The current story, its scenes and pictures are replaced. The idea and settings stay." action="Replace story" onClose={() => setAsk(false)} onYes={() => gen({ target: 'story', rewrite: true }, 'Writing a different story')} />}
      {bible && (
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

/** Shared by a project and by Settings, where it edits the defaults. */
export function LookAndSound({ o, set, settings, disabled }: { o: Options; set: (x: Partial<Options>) => void; settings: Settings; disabled?: boolean }) {
  return (
    <div className="stack">
      <section className="stack"><h2>Narration</h2>
        <Field label="Narrator">{(id) => <Select id={id} disabled={disabled} value={o.voice} onChange={(voice) => set({ voice })} options={settings.voices.map((x) => [x.id, x.label])} />}</Field>
        <Slider label="Pace" disabled={disabled} value={o.voice_speed} min={0.75} max={1.2} step={0.01} show={pct} onChange={(voice_speed) => set({ voice_speed })} />
        <Slider label="Depth" disabled={disabled} value={o.voice_pitch} min={-4} max={1} step={0.5} show={(v) => (v === 0 ? 'Natural' : `${v > 0 ? '+' : ''}${v} semitones`)} onChange={(voice_pitch) => set({ voice_pitch })} />
      </section>
      <section className="stack"><h2>Music and effects</h2>
        <Field label="Music" hint={settings.music_files.length ? undefined : 'To use your own track, put an audio file in the data/music folder on the PC.'}>
          {(id) => <Select id={id} disabled={disabled} value={o.music_file ? `file:${o.music_file}` : o.music_mood} onChange={(v) => set(v.startsWith('file:') ? { music_file: v.slice(5) } : { music_mood: v, music_file: null })}
            options={[['auto', 'Match the story'], 'dread', 'sorrow', 'ritual', 'static', ...settings.music_files.map((f) => [`file:${f}`, f] as [string, string])]} />}
        </Field>
        <Slider label="Music volume" disabled={disabled} value={o.music_volume} min={0} max={1} step={0.05} show={pct} onChange={(music_volume) => set({ music_volume })} />
        <Slider label="Effects volume" disabled={disabled} value={o.sfx_volume} min={0} max={1} step={0.05} show={pct} onChange={(sfx_volume) => set({ sfx_volume })} />
      </section>
      <section className="stack"><h2>Captions</h2>
        <Switch label="Show captions" disabled={disabled} checked={o.subtitles} onChange={(subtitles) => set({ subtitles })} />
        {o.subtitles && <>
          <div className="caption-demo" aria-hidden="true"><span>NOBODY</span> <span style={{ color: o.subtitle_color }}>ANSWERS</span></div>
          <div className="swatches" role="radiogroup" aria-label="Highlight color">
            {[['#FFD23F', 'Lamp yellow'], ['#FF5A4E', 'Brake red'], ['#7CF29A', 'Exit green'], ['#6FD3FF', 'Ice blue'], ['#FF9EDB', 'Neon pink']].map(([h, l]) => <label key={h} title={l}><input type="radio" name="sub" disabled={disabled} checked={o.subtitle_color.toUpperCase() === h} onChange={() => set({ subtitle_color: h })} /><i style={{ background: h }} /><span className="sr">{l}</span></label>)}
          </div>
          <Slider label="Size" disabled={disabled} value={o.subtitle_size} min={56} max={140} step={4} show={(v) => `${v} px`} onChange={(subtitle_size) => set({ subtitle_size })} />
          <Slider label="Height on screen" disabled={disabled} value={o.subtitle_position} min={0.25} max={0.8} step={0.01} show={(v) => `${pct(v)} down`} onChange={(subtitle_position) => set({ subtitle_position })} />
        </>}
      </section>
      <section className="stack"><h2>Picture and motion</h2>
        <Field label="Picture style" hint="Changing this redraws every picture.">{(id) => <Select id={id} disabled={disabled} value={o.image_style ?? 'film'} onChange={(image_style) => set({ image_style })} options={[['roblox', 'Roblox'], ['film', 'Realistic film']]} />}</Field>
        <Field label="Picture size" hint="Changing this redraws every picture.">{(id) => <Select id={id} disabled={disabled} value={o.image_quality} onChange={(image_quality) => set({ image_quality })} options={[['draft', 'Draft, fastest'], ['standard', 'Standard'], ['high', 'High, slowest']]} />}</Field>
        <Slider label="Camera movement" disabled={disabled} value={o.motion} min={0} max={1.5} step={0.1} show={pct} onChange={(motion) => set({ motion })} />
        <Slider label="Fog" disabled={disabled} value={o.fog} min={0} max={1} step={0.05} show={pct} onChange={(fog) => set({ fog })} />
        <Slider label="Film grain" disabled={disabled} value={o.grain} min={0} max={1} step={0.05} show={pct} onChange={(grain) => set({ grain })} />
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
  const length = p.seconds ?? p.estimate
  const facts = <p className="facts">{length ? `${p.seconds ? '' : 'About '}${Math.round(length)} seconds` : 'Length not known yet'}{length && (length > 60.4 || length < 29.5) ? <span className="bad"> {length > 60 ? 'Over 60 seconds. Trim some lines.' : 'Under 30 seconds. Add some lines.'}</span> : null}</p>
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
