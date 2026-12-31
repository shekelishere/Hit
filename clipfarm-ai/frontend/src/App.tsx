import { BookOpenText, Circle, Clapperboard, Library, Settings as Cog, Square } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { STAGES, api, clock, size, type Engines, type Status } from './api'
import { Dictionary } from './Dictionary'
import { Recordings } from './Recordings'
import { Review } from './Review'
import { SettingsPage } from './Settings'
import { Bar, Dialog, Toast, useAct } from './ui'

const PAGES = [['review', 'Review', Clapperboard], ['recordings', 'Recordings', Library], ['dictionary', 'Dictionary', BookOpenText], ['settings', 'Settings', Cog]] as const
type Page = (typeof PAGES)[number][0]
const fromHash = (): Page => PAGES.find((p) => '#' + p[0] === location.hash)?.[0] ?? 'review'

export function App() {
  const [page, setPage] = useState<Page>(fromHash)
  const [st, setSt] = useState<Status | null>(null)
  const [down, setDown] = useState(false)
  const [engines, setEngines] = useState<Engines | null>(null)
  const [toast, setToast] = useState<{ text: string; bad: boolean; n: number } | null>(null)
  const n = useRef(0)
  const say = useCallback((text: string, bad = false) => setToast({ text, bad, n: ++n.current }), [])

  const poll = useCallback(async () => {
    try { setSt(await api<Status>('/status')); setDown(false) } catch { setDown(true) }
  }, [])
  const loadEngines = useCallback(() => { api<Engines>('/engines').then(setEngines).catch(() => {}) }, [])
  useEffect(() => { poll(); loadEngines(); const i = setInterval(poll, 2000); return () => clearInterval(i) }, [poll, loadEngines])
  useEffect(() => { const h = () => setPage(fromHash()); addEventListener('hashchange', h); return () => removeEventListener('hashchange', h) }, [])
  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToast(null), toast.bad ? 9000 : 3500); return () => clearTimeout(t) }, [toast])

  return (
    <Toast.Provider value={say}>
      <div className="flex h-full flex-col">
        <TopBar st={st} poll={poll} />
        {down && <p role="alert" className="border-b border-stop/40 bg-stop/10 px-4 py-2 text-stop">ClipFarm is not answering. Start it again with “Start ClipFarm”, then this page reconnects by itself.</p>}
        {engines && !engines.speech.ready && <p className="border-b border-warn/30 bg-warn/10 px-4 py-2 text-warn">Hebrew transcription is not available: {engines.speech.reason} Until then, moments are found from sound alone.</p>}
        <div className="flex min-h-0 flex-1 max-md:flex-col-reverse">
          <nav aria-label="Main" className="flex shrink-0 gap-1 border-line bg-panel p-2 max-md:justify-around max-md:border-t md:w-24 md:flex-col md:border-r">
            {PAGES.map(([id, name, Icon]) => (
              <a key={id} href={'#' + id} aria-current={page === id ? 'page' : undefined}
                className={`flex flex-col items-center gap-1 rounded-md px-2 py-2.5 text-[12px] transition-colors ${page === id ? 'bg-raise text-go' : 'text-soft hover:bg-raise hover:text-text'}`}>
                <Icon size={20} strokeWidth={1.75} />{name}
              </a>
            ))}
          </nav>
          <main className="min-h-0 min-w-0 flex-1 overflow-auto">
            {page === 'review' && <Review st={st} />}
            {page === 'recordings' && <Recordings st={st} engines={engines} />}
            {page === 'dictionary' && <Dictionary />}
            {page === 'settings' && <SettingsPage engines={engines} reload={() => { loadEngines(); poll() }} />}
          </main>
        </div>
      </div>
      <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-5 z-50 flex justify-center px-4 max-md:bottom-24">
        {toast && <button key={toast.n} onClick={() => setToast(null)} className={`pointer-events-auto max-w-xl rounded-md border bg-raise px-4 py-2.5 text-left shadow-lg shadow-black/50 ${toast.bad ? 'border-stop/60 text-stop' : 'border-edge'}`}>{toast.text}</button>}
      </div>
    </Toast.Provider>
  )
}

const STATE: Record<string, [string, string]> = {
  live: ['Live', 'text-go'], offline: ['Offline', 'text-soft'], blocked: ['Access declined', 'text-warn'], error: ['Check failed', 'text-warn'], unknown: ['Not checked', 'text-dim'] }

function TopBar({ st, poll }: { st: Status | null; poll: () => void }) {
  const act = useAct()
  const [busy, setBusy] = useState(false)
  const [ask, setAsk] = useState(false)
  const [info, setInfo] = useState(false)
  const r = st?.recording
  const [label, tone] = STATE[st?.channel.state ?? 'unknown'] ?? STATE.unknown
  const go = async (path: string) => { setBusy(true); await act(() => api('/recorder/' + path, 'POST')); setBusy(false); poll() }
  const low = st && st.disk.free < st.disk.min_free * 1.5
  return (
    <header className="flex shrink-0 flex-wrap items-center gap-x-5 gap-y-2 border-b border-line bg-panel px-4 py-2">
      <h1 className="text-[15px] font-semibold tracking-tight">ClipFarm <span className="text-go">AI</span></h1>
      <button className="flex items-center gap-2 rounded-md px-2 py-1 text-left hover:bg-raise" onClick={() => setInfo(true)}>
        <span className={`size-2 rounded-full bg-current ${tone}`} />
        <span>{st?.channel.name ?? '…'}</span><span className={tone}>{label}</span>
      </button>
      {r ? (
        <div className="flex items-center gap-3">
          <button className="btn btn-stop" disabled={busy} onClick={() => setAsk(true)}><Square size={14} fill="currentColor" />Stop recording</button>
          <span className="num">{r.state === 'recording' ? clock(r.elapsed) : r.state === 'connecting' ? 'Connecting…' : 'Reconnecting…'}</span>
          <span className="num text-soft">{size(r.bytes)}{r.markers.length > 0 && ` · last reaction at ${clock(r.markers[0].t)}`}</span>
        </div>
      ) : (
        <button className="btn" disabled={busy || !st} onClick={() => go('start')}><Circle size={13} className="text-stop" fill="currentColor" />{busy ? 'Starting…' : 'Start recording'}</button>
      )}
      {st?.job && (
        <a href="#recordings" className="flex min-w-0 max-w-72 flex-col gap-1 max-lg:hidden" title={st.job.message}>
          <span className="truncate text-[13px] text-soft">{st.job.state === 'waiting' ? st.job.message : `${STAGES[st.job.stage] ?? 'Starting'} · ${Math.round(st.job.progress * 100)}%`}</span>
          <Bar value={st.job.progress * 100} tone={st.job.state === 'waiting' ? 'warn' : 'go'} />
        </a>
      )}
      {st && (
        <dl className="ml-auto flex gap-5 text-[13px] max-md:hidden">
          <Meter name="CPU" v={st.system.cpu} text={`${Math.round(st.system.cpu)}%`} />
          <Meter name="GPU" v={st.system.gpu?.percent ?? null} text={st.system.gpu?.percent != null ? `${Math.round(st.system.gpu.percent)}%${st.system.gpu.used ? ` · ${size(st.system.gpu.used)}` : ''}` : 'n/a'} title={st.system.gpu?.name ?? 'Graphics usage can only be read on Windows'} />
          <Meter name="RAM" v={(100 * st.system.ram_used) / st.system.ram_total} text={`${(st.system.ram_used / 1e9).toFixed(1)} of ${Math.round(st.system.ram_total / 1e9)} GB`} />
          <Meter name="Disk" v={100 - (100 * st.disk.free) / st.disk.total} text={`${size(st.disk.free)} free`} title={st.disk.path} warn={!!low} />
        </dl>
      )}
      {ask && (
        <Dialog title="Stop recording?" onClose={() => setAsk(false)}>
          <p className="text-soft">Everything recorded so far is kept and processed. Automatic recording stays off until the next stream.</p>
          <div className="mt-5 flex justify-end gap-2"><button className="btn" onClick={() => setAsk(false)}>Keep recording</button><button className="btn btn-stop" onClick={() => { setAsk(false); go('stop') }}>Stop recording</button></div>
        </Dialog>
      )}
      {info && st && (
        <Dialog title={`kick.com/${st.channel.name}`} onClose={() => setInfo(false)}>
          <p className={tone}>{label}{st.channel.title && <bdi className="text-text"> · {st.channel.title}</bdi>}</p>
          {st.channel.message && <p className="mt-2 text-soft">{st.channel.message}</p>}
          <p className="mt-2 text-soft">{st.channel.monitoring ? 'Checked automatically.' : 'Automatic checks are off. Turn them on in Settings.'} {st.channel.checked_at && `Last checked at ${new Date(st.channel.checked_at * 1000).toLocaleTimeString()}.`}</p>
          <div className="mt-5 flex justify-end"><button className="btn" disabled={busy} onClick={async () => { setBusy(true); await act(() => api('/channel/check', 'POST')); setBusy(false); poll() }}>{busy ? 'Checking…' : 'Check now'}</button></div>
        </Dialog>
      )}
    </header>
  )
}

function Meter({ name, v, text, title, warn }: { name: string; v: number | null; text: string; title?: string; warn?: boolean }) {
  return (
    <div className="w-26" title={title}>
      <div className="mb-1 flex justify-between gap-2 whitespace-nowrap"><dt className="text-dim">{name}</dt><dd className={`num ${warn ? 'text-warn' : 'text-soft'}`}>{text}</dd></div>
      <Bar value={v ?? 0} tone={warn || (v ?? 0) > 90 ? 'warn' : 'soft'} />
    </div>
  )
}
