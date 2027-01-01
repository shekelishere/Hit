import { FolderOpen, MessageSquareText, Play, Square, Trash2, Upload } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { STAGES, api, clock, size, type Engines, type Past, type Rec, type Status } from './api'
import { Bar, Dialog, useAct, useToast } from './ui'

const SOURCE: Record<string, string> = { live: 'Recorded live', import: 'Imported', watch: 'Watch folder', vod: 'Kick video' }

export function Recordings({ st, engines }: { st: Status | null; engines: Engines | null }) {
  const act = useAct(), say = useToast()
  const [rows, setRows] = useState<Rec[] | null>(null)
  const [path, setPath] = useState('')
  const [url, setUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const [remove, setRemove] = useState<Rec | null>(null)
  const [chat, setChat] = useState<Rec | null>(null)
  const load = useCallback(() => api<Rec[]>('/recordings').then(setRows).catch((e) => { setRows((r) => r ?? []); say(e.message, true) }), [say])
  useEffect(() => { load(); const i = setInterval(load, 3000); return () => clearInterval(i) }, [load])

  const add = async (p: string) => {
    if (!p.trim()) { say('Paste the full path of a video file first.', true); return }
    setBusy(true)
    if (await act(() => api('/recordings/import', 'POST', { path: p }), 'Added. The original file stays where it is.')) setPath('')
    setBusy(false); load()
  }
  const browse = async () => { const r = await act(() => api<{ path: string }>('/pick', 'POST', { kind: 'video' })); if (r?.path) { setPath(r.path); add(r.path) } }
  const vod = async (u = url) => { if (await act(() => api('/recordings/vod', 'POST', { url: u }), 'Download started.')) { setUrl(''); setPast(null) } }
  const [past, setPast] = useState<Past[] | null>(null)
  const [looking, setLooking] = useState(false)
  const find = async () => { setLooking(true); const r = await act(() => api<Past[]>('/channel/videos')); setLooking(false); if (r) setPast(r) }

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6 max-md:p-4">
      <div className="grid gap-4 lg:grid-cols-2">
        <form className="panel p-4" onSubmit={(e) => { e.preventDefault(); add(path) }}>
          <label htmlFor="path" className="mb-1 block font-semibold">Import a video</label>
          <p className="mb-3 text-[13px] text-soft">MP4, MKV, MOV, WebM, TS or FLV. The file is read in place and never changed.</p>
          <div className="flex gap-2"><input id="path" className="field" placeholder="D:\Videos\stream.mkv" value={path} onChange={(e) => setPath(e.target.value)} />
            {engines?.can_browse && <button type="button" className="btn" onClick={browse}><FolderOpen size={16} />Browse</button>}
            <button className="btn btn-go" disabled={busy}><Upload size={16} />{busy ? 'Reading…' : 'Import'}</button></div>
        </form>
        <form className="panel p-4" onSubmit={(e) => { e.preventDefault(); vod() }}>
          <label htmlFor="vod" className="mb-1 block font-semibold">Download a Kick video</label>
          <p className="mb-3 text-[13px] text-soft">Public past broadcasts only. Kick may decline automated access; the app will say so.</p>
          {st?.vod?.state === 'running' ? (
            <div className="flex h-9 items-center gap-3"><span className="num flex-1">{st.vod.message} · {size(st.vod.bytes)}</span><button type="button" className="btn btn-stop" onClick={() => act(() => api('/recordings/vod', 'DELETE'))}>Stop download</button></div>
          ) : <div className="flex gap-2"><input id="vod" className="field" placeholder="https://kick.com/kimi093/videos/…" value={url} onChange={(e) => setUrl(e.target.value)} /><button className="btn">Download</button><button type="button" className="btn" disabled={looking} onClick={find}>{looking ? 'Looking…' : 'Past streams'}</button></div>}
          {past && st?.vod?.state !== 'running' && (past.length ? <ul className="mt-3 max-h-56 divide-y divide-line overflow-y-auto">{past.map((v) => <li key={v.url} className="flex items-center gap-3 py-2"><span className="min-w-0 flex-1"><span dir="auto" className="block truncate">{v.title || 'Untitled stream'}</span><span className="num text-[12px] text-dim">{new Date(v.start).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })} · {clock(v.duration)}{v.category && ` · ${v.category}`}</span></span><button type="button" className="btn h-8" aria-label={`Download ${v.title}`} onClick={() => vod(v.url)}>Download</button></li>)}</ul> : <p className="mt-3 text-[13px] text-soft">This channel has no public past streams.</p>)}
          {st?.vod?.state === 'failed' && <p className="mt-2 text-[13px] text-warn">{st.vod.message}</p>}
        </form>
      </div>
      <section aria-label="Recording history">
        <h2 className="mb-3 text-lg font-semibold">History</h2>
        {rows && !rows.length && <p className="text-soft">Nothing here yet. Import a video above, or start recording from the top bar.</p>}
        <ul className="space-y-3">
          {rows?.map((r) => <Row key={r.id} r={r} load={load} onRemove={() => setRemove(r)} onChat={() => setChat(r)} />)}
        </ul>
      </section>
      {remove && <Remove r={remove} close={() => { setRemove(null); load() }} />}
      {chat && <ChatImport r={chat} canBrowse={!!engines?.can_browse} close={() => { setChat(null); load() }} />}
    </div>
  )
}

function Row({ r, load, onRemove, onChat }: { r: Rec; load: () => void; onRemove: () => void; onChat: () => void }) {
  const act = useAct()
  const [title, setTitle] = useState(r.title)
  useEffect(() => setTitle(r.title), [r.title])
  const j = r.job, active = j && ['queued', 'running', 'waiting'].includes(j.state)
  const process = (redo: boolean) => act(() => api(`/recordings/${r.id}/process`, 'POST', { redo_transcript: redo })).then(load)
  return (
    <li className="panel p-4">
      <div className="flex flex-wrap items-start gap-x-6 gap-y-3">
        <div className="min-w-60 flex-1">
          <input dir="auto" aria-label="Recording name" className="-ml-2 w-full rounded border border-transparent bg-transparent px-2 py-0.5 font-medium hover:border-line focus:border-edge" value={title} onChange={(e) => setTitle(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
            onBlur={() => title.trim() && title !== r.title ? act(() => api(`/recordings/${r.id}`, 'PATCH', { title })).then(load) : setTitle(r.title)} />
          <p className="num mt-1 text-[13px] text-soft">{SOURCE[r.source] ?? r.source} · {new Date(r.created_at * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })} · {clock(r.duration)}{r.info.video && ` · ${r.info.video.width}×${r.info.video.height} ${Math.round(r.info.video.fps)} fps`}{r.info.size ? ` · ${size(r.info.size)}` : ''}{(r.info.parts ?? 0) > 1 ? ` · ${r.info.parts} files` : ''}</p>
          <p className="mt-1 truncate text-[13px] text-dim" title={r.files.join('\n')}>{r.files[0]}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {r.status === 'ready' && !active && <button className="btn" onClick={() => process(false)}><Play size={15} />{j?.state === 'done' ? 'Find moments again' : j ? 'Continue processing' : 'Find moments'}</button>}
          {active && <button className="btn btn-stop" onClick={() => act(() => api(`/jobs/${j.id}/stop`, 'POST')).then(load)}><Square size={14} fill="currentColor" />Stop processing</button>}
          {r.status === 'ready' && <button className="btn" onClick={onChat}><MessageSquareText size={16} />Add chat log</button>}
          {r.status !== 'recording' && !active && <button className="btn btn-icon" aria-label={`Remove ${r.title}`} title="Remove" onClick={onRemove}><Trash2 size={16} /></button>}
        </div>
      </div>
      {active && <div className="mt-3 max-w-xl"><div className="mb-1 flex justify-between gap-4 text-[13px]"><span className={j.state === 'waiting' ? 'text-warn' : 'text-soft'}>{j.state === 'queued' ? 'Waiting in line' : j.state === 'waiting' ? j.message : STAGES[j.stage] ?? 'Starting'}{j.state === 'running' && j.message && <span className="text-dim"> · {j.message}</span>}</span><span className="num">{Math.round(j.progress * 100)}%</span></div><Bar value={j.progress * 100} tone={j.state === 'waiting' ? 'warn' : 'go'} /></div>}
      {!active && r.status === 'ready' && <p className="mt-3 text-[13px] text-soft">{j?.state === 'done' ? <><a className="text-go underline-offset-2 hover:underline" href="#review">{r.clips} {r.clips === 1 ? 'clip' : 'clips'}</a>{r.best != null && ` · best score ${Math.round(r.best)}`}{r.lines > 0 && ` · ${r.lines} transcript lines${r.stages.transcript === 'partial' ? ' (around loud moments only)' : ''}`}{r.chat_messages > 0 && ` · ${r.chat_messages} chat messages`}{r.stages.perf && <span className="num block text-dim" title={Object.entries(r.stages.perf.stages).map(([k, v]) => `${STAGES[k] ?? k}: ${Math.round(v.seconds)} s, ${size(v.ram)}${v.gpu != null ? `, GPU ${v.gpu}%` : ''}`).join('\n')}>Processed in {clock(r.stages.perf.seconds)} · {r.stages.perf.speed.toFixed(1)}× real time · memory up to {size(r.stages.perf.ram)}{r.stages.perf.gpu != null && ` · GPU average ${r.stages.perf.gpu}%`}{r.stages.perf.vram ? `, graphics memory up to ${size(r.stages.perf.vram)}` : ''}</span>}</> : j?.state === 'cancelled' ? 'Processing was stopped. Finished steps are kept.' : !j ? 'Not processed yet.' : null}</p>}
      {j?.state === 'failed' && <p className="mt-3 text-[13px] text-stop">Processing stopped: {j.error}</p>}
      {r.status === 'recording' && <p className="mt-3 text-[13px] text-go">Recording now</p>}
      {r.error && <p className="mt-2 text-[13px] text-stop">{r.error}</p>}
      {r.missing && <p className="mt-2 text-[13px] text-warn">The video file cannot be found. Reconnect the drive or put it back.</p>}
      {r.notes.length > 0 && <details className="mt-2 text-[13px] text-dim"><summary className="cursor-pointer">{r.notes.length} {r.notes.length === 1 ? 'note' : 'notes'}</summary><ul className="mt-1 space-y-1 pl-4">{r.notes.map((n) => <li key={n.t + n.text}>{n.text}</li>)}</ul></details>}
    </li>
  )
}

function Remove({ r, close }: { r: Rec; close: () => void }) {
  const act = useAct()
  const [files, setFiles] = useState(false)
  const [name, setName] = useState('')
  const go = async () => { if (await act(() => api(`/recordings/${r.id}`, 'DELETE', { delete_files: files, confirm: name }), files ? 'Recording and video files deleted.' : 'Removed from the list.')) close() }
  return (
    <Dialog title="Remove this recording?" onClose={close}>
      <p className="text-soft"><bdi className="text-text">{r.title}</bdi> and its clip suggestions leave the list. Exported clips stay in the output folder, and {r.owned ? 'the video files stay on disk unless you choose otherwise.' : 'your original video is not touched.'}</p>
      {r.owned && <label className="mt-4 flex items-start gap-2"><input type="checkbox" className="mt-0.5 size-4 accent-stop" checked={files} onChange={(e) => setFiles(e.target.checked)} />Also delete the recorded video permanently ({r.files.length} {r.files.length === 1 ? 'file' : 'files'}, {size(r.info.size ?? 0)})</label>}
      {files && <label className="mt-3 block"><span className="label">Type <b dir="auto" className="text-text">{r.title}</b> to confirm</span><input dir="auto" className="field" value={name} onChange={(e) => setName(e.target.value)} /></label>}
      <div className="mt-5 flex justify-end gap-2"><button className="btn" onClick={close}>Keep it</button><button className="btn btn-stop" onClick={go}>{files ? 'Delete video files' : 'Remove from list'}</button></div>
    </Dialog>
  )
}

function ChatImport({ r, canBrowse, close }: { r: Rec; canBrowse: boolean; close: () => void }) {
  const act = useAct(), say = useToast()
  const [path, setPath] = useState('')
  const go = async () => { const x = await act(() => api<{ messages: number }>(`/recordings/${r.id}/chat`, 'POST', { path })); if (x) { say(`${x.messages} messages added. Moments are being scored again.`); close() } }
  return (
    <Dialog title="Add a chat log" onClose={close}>
      <p className="mb-3 text-soft">JSON, JSON Lines, CSV with a header, or text lines like <code className="text-text">[0:12:05] name: message</code>. Times count from the start of the video.</p>
      <label><span className="label">Chat file</span><span className="flex gap-2"><input className="field" value={path} onChange={(e) => setPath(e.target.value)} placeholder="D:\Videos\chat.json" />{canBrowse && <button className="btn" onClick={async () => { const p = await act(() => api<{ path: string }>('/pick', 'POST', { kind: 'chat' })); if (p?.path) setPath(p.path) }}>Browse</button>}</span></label>
      <div className="mt-5 flex justify-end gap-2"><button className="btn" onClick={close}>Cancel</button><button className="btn btn-go" onClick={go}>Add chat</button></div>
    </Dialog>
  )
}
