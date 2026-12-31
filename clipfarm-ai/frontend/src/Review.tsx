import { Check, Download, FolderOpen, Pause, Play, RotateCcw, Star, X } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { CATS, RATINGS, api, cat, clock, type Clip, type ClipDetail, type Learning, type Rec, type Settings, type Status } from './api'
import { Bar, Empty, useAct, useToast } from './ui'
import { Waveform } from './Waveform'

type Sort = 'score' | 'time' | 'new'
const TIER: Record<string, string> = { S: 'text-go', A: 'text-go', B: 'text-text', Review: 'text-soft', Hidden: 'text-dim' }
const SIGNAL: Record<string, string> = { emotion: 'Emotional intensity', profanity: 'Profanity', humor: 'Humor and buildup', unexpected: 'Unexpectedness', chat: 'Chat reaction', visible: 'Facecam', gameplay: 'Gameplay' }
interface Exported { exported: { id: number; lead_in: number }[]; failed: { id: number; error: string }[]; folder: string }

export function Review({ st }: { st: Status | null }) {
  const act = useAct(), say = useToast()
  const [clips, setClips] = useState<Clip[] | null>(null)
  const [recs, setRecs] = useState<Rec[]>([])
  const [hiddenBelow, setHiddenBelow] = useState(55)
  const [mode, setMode] = useState('copy')
  const [group, setGroup] = useState<string>('all')
  const [rec, setRec] = useState(0)
  const [sort, setSort] = useState<Sort>('score')
  const [show, setShow] = useState<'open' | 'approved' | 'favorites' | 'rejected' | 'all'>('open')
  const [low, setLow] = useState(false)
  const [sel, setSel] = useState<number | null>(null)
  const [picked, setPicked] = useState<Set<number>>(new Set())
  const [exporting, setExporting] = useState(false)
  const list = useRef<HTMLUListElement>(null)

  const load = useCallback(async () => {
    const [c, r] = await Promise.all([api<Clip[]>('/clips'), api<Rec[]>('/recordings')])
    setClips(c); setRecs(r)
  }, [])
  const working = st?.job?.id ?? 0
  useEffect(() => { load().catch((e) => { setClips([]); say(e.message, true) }) }, [load, say, working])
  useEffect(() => { api<Settings>('/settings').then((s) => { setHiddenBelow(s.hidden_below); setMode(s.export_mode) }).catch(() => {}) }, [])

  const pool = useMemo(() => (clips ?? []).filter((c) => (!rec || c.recording_id === rec)
    && (low || c.score >= hiddenBelow || c.favorite || c.status === 'approved' || c.manual)
    && (show === 'all' || (show === 'open' ? c.status !== 'rejected' : show === 'favorites' ? c.favorite : c.status === show))), [clips, rec, low, hiddenBelow, show])
  const inGroup = useCallback((c: Clip, g: string) => g === 'all' || (g === 'best' ? c.score >= 80 : c.tags.includes(g as never)), [])
  const view = useMemo(() => pool.filter((c) => inGroup(c, group)).sort((a, b) => sort === 'score' ? b.score - a.score : sort === 'new' ? b.created_at - a.created_at : a.recording_id - b.recording_id || a.start - b.start), [pool, group, sort, inGroup])
  const hiddenCount = (clips ?? []).filter((c) => (!rec || c.recording_id === rec) && c.score < hiddenBelow && !c.favorite && c.status === 'new' && !c.manual).length
  const current = view.find((c) => c.id === sel) ?? view[0] ?? null

  const patch = useCallback((c: Clip) => setClips((o) => o?.map((x) => (x.id === c.id ? { ...x, ...c } : x)) ?? null), [])
  const update = useCallback(async (id: number, b: object) => { const c = await act(() => api<Clip>(`/clips/${id}`, 'PATCH', b)); if (c) patch(c); return c }, [act, patch])
  const exp = async (body: object) => {
    setExporting(true)
    const r = await act(() => api<Exported>('/export', 'POST', { ...body, mode }))
    setExporting(false)
    if (!r) return
    if (r.failed.length) say(`${r.exported.length} exported, ${r.failed.length} failed: ${r.failed[0].error}`, true)
    else if (!r.exported.length) say('There are no favorites to export yet.', true)
    else say(`${r.exported.length === 1 ? 'Clip' : r.exported.length + ' clips'} saved to ${r.folder}`)
    load().catch(() => {})
  }
  const open = async () => { const r = await act(() => api<{ opened: boolean; path: string }>('/open/exports', 'POST')); if (r && !r.opened) say(`Clips are in ${r.path}`) }
  const move = useCallback((d: number) => {
    const i = view.findIndex((c) => c.id === current?.id), n = view[Math.min(view.length - 1, Math.max(0, i + d))]
    if (n) { setSel(n.id); list.current?.querySelector(`[data-id="${n.id}"]`)?.scrollIntoView({ block: 'nearest' }) }
  }, [view, current])
  const decide = useCallback(async (c: Clip, status: string) => {
    const i = view.findIndex((x) => x.id === c.id), next = view[i + 1] ?? view[i - 1]
    if (await update(c.id, { status: c.status === status ? 'new' : status }) && c.status !== status && next) setSel(next.id)
  }, [view, update])

  if (!clips) return <div className="grid h-full grid-cols-[340px_1fr] gap-4 p-4 max-md:grid-cols-1" aria-busy="true"><div className="space-y-2">{[...Array(7)].map((_, i) => <div key={i} className="h-20 rounded-md bg-panel" />)}</div><div className="rounded-lg bg-panel" /></div>
  if (!clips.length) return (
    <Empty title={st?.job ? 'Looking for moments' : 'No clips yet'}>
      <p>{st?.job ? 'Clips appear here as soon as processing finishes.' : 'Import a stream recording, or record the channel live. ClipFarm finds the moments and lists them here.'}</p>
      <a href="#recordings" className="btn btn-go mt-5">{st?.job ? 'View progress' : 'Import a video'}</a>
    </Empty>
  )
  return (
    <div className="flex h-full flex-col max-lg:h-auto">
      <div className="flex shrink-0 flex-wrap items-center gap-2 border-b border-line px-4 py-2">
        <div role="group" aria-label="Category" className="flex flex-wrap gap-1">
          {CATS.map((c) => {
            const n = pool.filter((x) => inGroup(x, c.id)).length
            return <button key={c.id} aria-pressed={group === c.id} onClick={() => setGroup(c.id)} className={`flex h-8 items-center gap-1.5 rounded-md px-2.5 whitespace-nowrap transition-colors ${group === c.id ? 'bg-go-deep text-go' : 'text-soft hover:bg-raise hover:text-text'}`}>{c.icon && <span aria-hidden>{c.icon}</span>}{c.name}<span className="num text-[12px] opacity-75">{n}</span></button>
          })}
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          <button className="btn" onClick={open}><FolderOpen size={16} />Open folder</button>
          {picked.size > 0 && <button className="btn" disabled={exporting} onClick={() => exp({ ids: [...picked] })}><Download size={16} />Export {picked.size} selected</button>}
          <button className="btn" disabled={exporting} onClick={() => exp({ favorites: true })}><Star size={16} />{exporting ? 'Exporting…' : 'Export all favorites'}</button>
        </div>
      </div>
      <div className="grid min-h-0 flex-1 grid-cols-[330px_minmax(0,1fr)] max-lg:grid-cols-1">
        <aside className="flex min-h-0 flex-col border-r border-line max-lg:max-h-[50vh] max-lg:border-b" aria-label="Clips">
          <div className="grid grid-cols-2 gap-2 border-b border-line p-3">
            <select className="field" aria-label="Recording" value={rec} onChange={(e) => setRec(+e.target.value)}><option value={0}>All recordings</option>{recs.filter((r) => clips.some((c) => c.recording_id === r.id)).map((r) => <option key={r.id} value={r.id}>{r.title}</option>)}</select>
            <select className="field" aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value as Sort)}><option value="score">Highest score</option><option value="time">Stream order</option><option value="new">Newest</option></select>
            <select className="field" aria-label="Show" value={show} onChange={(e) => setShow(e.target.value as typeof show)}><option value="open">Not rejected</option><option value="favorites">Favorites</option><option value="approved">Approved</option><option value="rejected">Rejected</option><option value="all">Everything</option></select>
            <label className="flex items-center gap-2 text-[13px] text-soft"><input type="checkbox" className="size-4 accent-go" checked={low} onChange={(e) => setLow(e.target.checked)} />Low scores ({hiddenCount})</label>
          </div>
          <ul ref={list} className="min-h-0 flex-1 overflow-y-auto">
            {view.map((c) => (
              <li key={c.id} data-id={c.id} className={`relative flex border-b border-line [contain-intrinsic-size:auto_88px] [content-visibility:auto] ${current?.id === c.id ? 'bg-raise' : 'hover:bg-panel'}`}>
                <label className="flex w-9 shrink-0 items-center justify-center"><input type="checkbox" aria-label={`Select ${c.title}`} className="size-4 accent-go" checked={picked.has(c.id)} onChange={() => setPicked((p) => { const n = new Set(p); if (!n.delete(c.id)) n.add(c.id); return n })} /></label>
                <button className="flex min-w-0 flex-1 gap-3 py-2.5 pr-3 text-left" aria-current={current?.id === c.id} onClick={() => setSel(c.id)}>
                  <span className="relative h-16 w-24 shrink-0 overflow-hidden rounded bg-raise"><img src={`/api/clips/${c.id}/thumb`} alt="" loading="lazy" className="h-full w-full object-cover" onError={(e) => { e.currentTarget.style.visibility = 'hidden' }} /><span className="num absolute right-1 bottom-1 rounded-sm bg-black/80 px-1 text-[11px]">{Math.round(c.end - c.start)}s</span></span>
                  <span className="flex min-w-0 flex-1 flex-col justify-between">
                    <span dir="auto" className="line-clamp-2 leading-snug">{c.title}</span>
                    <span className="flex items-center gap-1.5 text-[12px] text-dim"><span aria-hidden>{cat(c.category).icon}</span><span className="num">{clock(c.reaction)}</span>
                      {!!c.favorite && <Star size={12} className="text-go" fill="currentColor" aria-label="Favorite" />}{c.status === 'approved' && <Check size={13} className="text-go" aria-label="Approved" />}{c.status === 'rejected' && <X size={13} className="text-stop" aria-label="Rejected" />}{c.export_path && <Download size={12} aria-label="Exported" />}</span>
                  </span>
                  <span className={`num shrink-0 text-right text-xl leading-none font-semibold ${TIER[c.tier]}`}>{Math.round(c.score)}<span className="mt-1 block text-[11px] font-normal">{c.tier === 'Review' || c.tier === 'Hidden' ? c.tier : `${c.tier} tier`}</span></span>
                </button>
              </li>
            ))}
          </ul>
          {!view.length && <Empty title="Nothing matches"><button className="btn" onClick={() => { setGroup('all'); setShow('all'); setRec(0); setLow(true) }}>Clear filters</button></Empty>}
        </aside>
        {current ? <Editor key={current.id} clip={current} update={update} patch={patch} move={move} decide={decide} exporting={exporting} mode={mode} setMode={setMode} exp={(id) => exp({ ids: [id] })} /> : <Empty title="Pick a clip to review" />}
      </div>
    </div>
  )
}

interface EP { clip: Clip; update: (id: number, b: object) => Promise<Clip | undefined>; patch: (c: Clip) => void; move: (d: number) => void; decide: (c: Clip, s: string) => void; exporting: boolean; mode: string; setMode: (m: string) => void; exp: (id: number) => void }

function Editor({ clip, update, patch, move, decide, exporting, mode, setMode, exp }: EP) {
  const act = useAct()
  const [d, setD] = useState<ClipDetail | null>(null)
  const [src, setSrc] = useState<{ url: string; start: number } | null>(null)
  const [err, setErr] = useState('')
  const [range, setRange] = useState<[number, number]>([clip.start, clip.end])
  const [time, setTime] = useState(clip.start)
  const [playing, setPlaying] = useState(false)
  const [title, setTitle] = useState(clip.title)
  const [learn, setLearn] = useState<Learning | null>(null)
  const video = useRef<HTMLVideoElement>(null)
  const rangeRef = useRef(range)
  rangeRef.current = range
  const [s, e] = range

  const loadVideo = useCallback(() => {
    setErr(''); setSrc(null)
    api<{ url: string; start: number }>(`/clips/${clip.id}/preview`, 'POST').then(setSrc).catch((x) => setErr(x.message))
  }, [clip.id])
  useEffect(() => { api<ClipDetail>(`/clips/${clip.id}`).then(setD).catch((x) => setErr(x.message)); const t = setTimeout(loadVideo, 150); return () => clearTimeout(t) }, [clip.id, loadVideo])
  useEffect(() => { // Follow the playhead every frame and stop at the out point.
    let id = 0
    const tick = () => {
      const v = video.current
      if (v && src) {
        const t = v.currentTime + src.start
        setTime(t)
        if (!v.paused && t >= rangeRef.current[1] && t < rangeRef.current[1] + 0.5) v.pause()
      }
      id = requestAnimationFrame(tick)
    }
    if (playing) id = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(id)
  }, [playing, src])
  const seek = useCallback((t: number) => { setTime(t); if (video.current && src) video.current.currentTime = Math.max(0, t - src.start) }, [src])
  const toggle = useCallback(() => {
    const v = video.current
    if (!v || !src) return
    if (!v.paused) return v.pause()
    const t = v.currentTime + src.start
    if (t < rangeRef.current[0] - 0.1 || t >= rangeRef.current[1] - 0.1) seek(rangeRef.current[0])
    v.play().catch(() => {})
  }, [seek, src])
  const save = useCallback(async (a: number, b: number) => { const c = await update(clip.id, { start: a, end: b }); if (c) setRange([c.start, c.end]); else setRange([clip.start, clip.end]) }, [clip, update])
  const rate = useCallback(async (label: string) => {
    const r = await act(() => api<{ clip: Clip; learning: Learning }>(`/clips/${clip.id}/rate`, 'POST', { label: clip.feedback === label ? null : label }))
    if (r) { patch(r.clip); setLearn(r.learning) }
  }, [act, clip, patch])

  useEffect(() => {
    const h = (k: KeyboardEvent) => {
      const el = k.target as HTMLElement
      if (k.ctrlKey || k.metaKey || k.altKey || /INPUT|SELECT|TEXTAREA/.test(el.tagName) || document.querySelector('dialog[open]')) return
      if (k.key === ' ' && el.tagName !== 'BUTTON' && el.tagName !== 'A') { k.preventDefault(); toggle() }
      else if (k.key === 'ArrowDown') { k.preventDefault(); move(1) } else if (k.key === 'ArrowUp') { k.preventDefault(); move(-1) }
      else if (k.code === 'KeyI') { if (time < e - 3) save(time, e) } else if (k.code === 'KeyO') { if (time > s + 3) save(s, time) }
      else if (k.code === 'KeyF') update(clip.id, { favorite: !clip.favorite })
      else if (k.code === 'KeyA') decide(clip, 'approved')
      else if (k.code === 'KeyX') decide(clip, 'rejected')
      else if (k.code === 'KeyE') { if (!exporting) exp(clip.id) } else if (/^[1-6]$/.test(k.key)) rate(RATINGS[+k.key - 1][0])
    }
    addEventListener('keydown', h)
    return () => removeEventListener('keydown', h)
  }, [toggle, move, save, update, decide, rate, exp, exporting, clip, time, s, e])

  const adj = clip.components.adjustments ?? []
  const personal = Math.round((clip.score - clip.base_score) * 10) / 10
  return (
    <div className="grid min-h-0 grid-cols-[minmax(0,1fr)_340px] max-xl:grid-cols-1 max-xl:overflow-y-auto">
      <section className="flex min-h-0 min-w-0 flex-col gap-3 p-4 xl:overflow-y-auto" aria-label="Player">
        <div className="relative flex min-h-52 flex-1 items-center justify-center overflow-hidden rounded-lg bg-black max-xl:aspect-video max-xl:flex-none">
          {src && <video ref={video} src={src.url} className="absolute inset-0 h-full w-full object-contain" onClick={toggle} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onLoadedMetadata={() => seek(clip.start)} onError={() => setErr('The preview could not be played.')} />}
          {!src && !err && <p className="text-soft">Preparing the preview…</p>}
          {err && <div className="p-6 text-center text-soft"><p>{err}</p><button className="btn mt-3" onClick={loadVideo}>Try again</button></div>}
        </div>
        {d ? <Waveform clip={d} start={s} end={e} time={time} onSeek={seek} onChange={(a, b) => setRange([a, b])} onCommit={() => save(...rangeRef.current)} /> : <div className="h-24 rounded-md bg-panel" />}
        <div className="flex flex-wrap items-center gap-2">
          <button className="btn btn-icon" onClick={toggle} disabled={!src} aria-label={playing ? 'Pause' : 'Play'} title="Space">{playing ? <Pause size={17} /> : <Play size={17} />}</button>
          <span className="num w-20 text-soft">{clock(time, true)}</span>
          <TimeBox label="In" value={s} set={(v) => save(v, e)} /><TimeBox label="Out" value={e} set={(v) => save(s, v)} />
          <span className="num text-soft">{(e - s).toFixed(1)} s</span>
          {!!clip.edited && <button className="btn" onClick={() => save(clip.auto_start, clip.auto_end)}><RotateCcw size={15} />Reset cut</button>}
          <div className="ml-auto flex gap-2">
            <button className={`btn btn-icon ${clip.favorite ? 'btn-on' : ''}`} aria-pressed={!!clip.favorite} aria-label="Favorite" title="Favorite (F)" onClick={() => update(clip.id, { favorite: !clip.favorite })}><Star size={17} fill={clip.favorite ? 'currentColor' : 'none'} /></button>
            <button className={`btn ${clip.status === 'rejected' ? 'btn-stop bg-stop/10' : ''}`} aria-pressed={clip.status === 'rejected'} title="X" onClick={() => decide(clip, 'rejected')}><X size={16} />Reject</button>
            <button className={`btn ${clip.status === 'approved' ? 'btn-on' : ''}`} aria-pressed={clip.status === 'approved'} title="A" onClick={() => decide(clip, 'approved')}><Check size={16} />Approve</button>
          </div>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <label className="min-w-52 flex-1"><span className="label">Suggested title</span><input dir="auto" className="field" value={title} onChange={(x) => setTitle(x.target.value)} onBlur={() => title.trim() && title !== clip.title && update(clip.id, { title })} onKeyDown={(x) => x.key === 'Enter' && x.currentTarget.blur()} /></label>
          <label className="w-56"><span className="label">Export quality</span><select className="field" value={mode} onChange={(x) => setMode(x.target.value)}><option value="copy">Original (no re-encoding)</option><option value="precise">Frame-exact (re-encoded)</option></select></label>
          <button className="btn btn-go" disabled={exporting} onClick={() => exp(clip.id)} title="E"><Download size={16} />{exporting ? 'Exporting…' : 'Export clip'}</button>
        </div>
      </section>
      <aside className="min-h-0 space-y-5 border-l border-line p-4 max-xl:border-t max-xl:border-l-0 xl:overflow-y-auto" aria-label="Details">
        <div>
          <div className="flex items-baseline gap-3"><span className={`num text-5xl leading-none font-semibold ${TIER[clip.tier]}`}>{Math.round(clip.score)}</span><span><span className="block font-medium">{clip.tier === 'Review' ? 'Worth a look' : clip.tier === 'Hidden' ? 'Low score' : `${clip.tier} tier`}</span><span className="text-[13px] text-dim">{clip.confidence >= 0.75 ? 'High' : clip.confidence >= 0.55 ? 'Medium' : 'Low'} confidence estimate</span></span></div>
          <p className="mt-2 text-soft">{clip.tags.map((t) => `${cat(t).icon} ${cat(t).name}`).join('  ')}</p>
        </div>
        <div><h3 className="mb-1.5 font-semibold">Why it was picked</h3><ul className="space-y-1 text-soft">{clip.reasons.map((r) => <li key={r} dir="auto" className="[unicode-bidi:plaintext]">{r}</li>)}</ul></div>
        <div>
          <h3 className="mb-2 font-semibold">Score</h3>
          <dl className="space-y-2 text-[13px]">
            {Object.entries(clip.components.signals ?? {}).map(([k, v]) => <div key={k}><div className="mb-1 flex justify-between"><dt className={v ? 'text-soft' : 'text-dim'}>{SIGNAL[k]}</dt><dd className="num text-soft">{v ? `${Math.round(v.value)} · weight ${Math.round(v.weight)}%` : <span className="text-dim">not available</span>}</dd></div>{v && <Bar value={v.value} />}</div>)}
          </dl>
          <ul className="mt-3 space-y-1 text-[13px]">
            {clip.components.base != null && <Points name="From the signals above" v={clip.components.base} plain />}
            {adj.map((a) => <Points key={a.text} name={a.text} v={a.points} />)}
            {personal !== 0 && <Points name="Your taste" v={personal} />}
          </ul>
        </div>
        <div>
          <h3 className="mb-2 font-semibold">Rate it</h3>
          <div className="flex flex-wrap gap-1.5">{RATINGS.map(([id, n], i) => <button key={id} title={`Key ${i + 1}`} aria-pressed={clip.feedback === id} onClick={() => rate(id)} className={`btn h-8 px-2.5 text-[13px] ${clip.feedback === id ? 'btn-on' : ''}`}>{n}</button>)}</div>
          {learn && <p className="mt-2 text-[13px] text-dim">{learn.active ? `Scores now follow ${learn.ratings} ratings.` : `${Math.max(0, 3 - learn.ratings)} more ratings before scores start to follow your taste.`}</p>}
        </div>
        <div>
          <h3 className="mb-2 font-semibold">Transcript</h3>
          {d && !d.transcript.length && <p className="text-dim">No transcript for this part.</p>}
          <ol dir="rtl" lang="he" className="space-y-0.5">{d?.transcript.map((l) => { const on = time >= l.start && time < l.end, inside = l.end > s && l.start < e; return <li key={l.id}><button onClick={() => seek(l.start)} className={`flex w-full gap-3 rounded px-2 py-1 text-right hover:bg-raise ${on ? 'bg-go-deep' : ''} ${inside ? '' : 'text-dim'}`}><span className="num shrink-0 pt-0.5 text-[12px] text-dim" dir="ltr">{clock(l.start)}</span><span dir="auto" className="text-[15px]">{l.text}{l.prob != null && l.prob < 0.45 && <span className="text-[12px] text-warn" title="Low recognition confidence"> (?)</span>}</span></button></li> })}</ol>
        </div>
        {!!d?.chat.length && <div><h3 className="mb-2 font-semibold">Chat</h3><ul className="max-h-60 space-y-1 overflow-y-auto text-[13px]">{d.chat.map((m, i) => <li key={i} dir="auto"><bdi className="text-dim">{m.user}</bdi> {m.text}</li>)}</ul></div>}
        <p className="text-[12px] text-dim">Space play · I/O set in and out · ↑↓ next clip · A approve · X reject · F favorite · E export · 1–6 rate</p>
      </aside>
    </div>
  )
}

function Points({ name, v, plain }: { name: string; v: number; plain?: boolean }) {
  return <li className="flex justify-between gap-3"><span className="text-soft">{name}</span><span className={`num shrink-0 ${plain ? '' : v > 0 ? 'text-go' : v < 0 ? 'text-stop' : 'text-dim'}`}>{!plain && v > 0 ? '+' : ''}{Math.round(v * 10) / 10}</span></li>
}

function TimeBox({ label, value, set }: { label: string; value: number; set: (v: number) => void }) {
  const [t, setT] = useState<string | null>(null)
  const done = () => {
    if (t === null) return
    const p = t.split(':').map(Number)
    if (p.every((x) => Number.isFinite(x))) set(p.reduce((a, x) => a * 60 + x, 0))
    setT(null)
  }
  return <label className="flex items-center gap-1.5 text-[13px] text-soft">{label}<input className="field num w-24 px-2" value={t ?? clock(value, true)} onFocus={(e) => { setT(clock(value, true)); e.target.select() }} onChange={(e) => setT(e.target.value)} onBlur={done} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} /></label>
}
