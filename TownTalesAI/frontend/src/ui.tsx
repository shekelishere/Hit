import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { X } from 'lucide-react'
import type { Job } from './api'

export const mb = (n: number) => (n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : `${Math.max(1, Math.round(n / 1e6))} MB`)
export const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.round(s) % 60).padStart(2, '0')}`
export const sentence = (s: string) => { const t = s.replaceAll('_', ' '); return t[0].toUpperCase() + t.slice(1) }
export function ago(ts: number) {
  const s = Date.now() / 1000 - ts
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return new Date(ts * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
}
function span(s: number) { return s < 60 ? `${Math.round(s)} s` : s < 3600 ? `${Math.floor(s / 60)} min` : `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min` }

const STAGES: [string, string][] = [['story', 'Story'], ['voice', 'Voice'], ['images', 'Pictures'], ['depth', 'Depth'], ['sound', 'Sound'], ['video', 'Video']]

/** A street at night: one lamp per stage, lit as the work really passes it. */
export function Street({ job }: { job: Job }) {
  const only = job.params.animated && (job.params.target ?? 'video') === 'video' ? ['story', 'voice', 'sound', 'video'] : job.params.target === 'scene' ? ['images'] : job.params.target === 'story' ? ['story'] : job.params.target === 'images' ? ['story', 'voice', 'images'] : STAGES.map((s) => s[0])
  const list = STAGES.filter(([k]) => only.includes(k))
  const at = list.findIndex(([k]) => k === job.stage)
  if (list.length < 2) return null
  return (
    <ol className="street" aria-label="Stages">
      {list.map(([k, name], i) => {
        const s = job.status === 'done' || i < at ? 'lit' : i === at && job.status === 'running' ? 'now' : 'dark'
        return (
          <li key={k} className={s} aria-current={s === 'now' ? 'step' : undefined}>
            <svg viewBox="0 0 40 46" aria-hidden="true"><path className="cone" d="M23 13 8 46h30z" /><path className="pole" d="M8 46V12q0-7 7-7h6" /><path className="lamp" d="M16 12q1-7 7-8 6 1 7 8z" /></svg>
            <span>{name}</span>
          </li>
        )
      })}
    </ol>
  )
}

export function Progress({ job, street = false }: { job: Job; street?: boolean }) {
  const [, tick] = useState(0)
  const running = job.status === 'running'
  useEffect(() => { if (!running) return; const t = setInterval(() => tick((n) => n + 1), 1000); return () => clearInterval(t) }, [running])
  const pct = Math.floor(job.progress * 100)
  return (
    <div className="progress">
      {street && <Street job={job} />}
      <div className="bar" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label={job.message || 'Waiting'}><i style={{ transform: `scaleX(${job.progress})` }} /></div>
      <div className="progress-text">
        <span>{job.status === 'queued' ? job.message || 'Waiting for its turn' : job.message}</span>
        <span className="num">{running && job.started ? `${pct}%, ${span(Date.now() / 1000 - job.started)}` : ''}</span>
      </div>
    </div>
  )
}

export function Field({ label, hint, children, error }: { label: string; hint?: ReactNode; error?: string; children: (id: string) => ReactNode }) {
  const id = useId()
  return <div className="field"><label htmlFor={id}>{label}</label>{children(id)}{error ? <p className="bad" role="alert">{error}</p> : hint && <p className="hint">{hint}</p>}</div>
}

export function Area({ value, onChange, rows = 2, ...rest }: { value: string; onChange: (v: string) => void; rows?: number } & Omit<React.ComponentProps<'textarea'>, 'onChange' | 'value'>) {
  const ref = useRef<HTMLTextAreaElement>(null)
  const grow = () => {
    const el = ref.current
    if (!el || !el.clientWidth) return
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight + 2}px`
  }
  useEffect(grow, [value])
  useEffect(() => { // also when it first becomes visible or changes width
    let width = 0
    const o = new ResizeObserver(([e]) => { if (e.contentRect.width !== width) { width = e.contentRect.width; grow() } })
    o.observe(ref.current!)
    return () => o.disconnect()
  }, [])
  return <textarea ref={ref} rows={rows} value={value} onChange={(e) => onChange(e.target.value)} {...rest} />
}

export function Select({ value, onChange, options, ...rest }: { value: string; onChange: (v: string) => void; options: (string | [string, string])[] } & Omit<React.ComponentProps<'select'>, 'onChange' | 'value'>) {
  return <select value={value} onChange={(e) => onChange(e.target.value)} {...rest}>{options.map((o) => { const [v, l] = typeof o === 'string' ? [o, sentence(o)] : o; return <option key={v} value={v}>{l}</option> })}</select>
}

export function Slider({ label, value, min, max, step, show, onChange, disabled }: { label: string; value: number; min: number; max: number; step: number; show: (v: number) => string; onChange: (v: number) => void; disabled?: boolean }) {
  const id = useId()
  return (
    <div className="slider">
      <label htmlFor={id}>{label}</label><output htmlFor={id}>{show(value)}</output>
      <input id={id} type="range" min={min} max={max} step={step} value={value} disabled={disabled} style={{ '--at': `${((value - min) / (max - min)) * 100}%` } as React.CSSProperties} onChange={(e) => onChange(Number(e.target.value))} />
    </div>
  )
}

export function Switch({ label, hint, checked, onChange, disabled }: { label: string; hint?: string; checked: boolean; onChange: (v: boolean) => void; disabled?: boolean }) {
  return (
    <label className="switch">
      <span>{label}{hint && <small>{hint}</small>}</span>
      <input type="checkbox" role="switch" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} /><i aria-hidden="true" />
    </label>
  )
}

export function Segments<T extends string>({ value, onChange, options, label }: { value: T; onChange: (v: T) => void; options: [T, string][]; label: string }) {
  return (
    <div className="segments" role="group" aria-label={label}>
      {options.map(([v, l]) => <button key={v} type="button" aria-pressed={v === value} onClick={() => onChange(v)}>{l}</button>)}
    </div>
  )
}

/** Bottom sheet on phones, centred dialog on desktop. Native dialog gives focus trapping and the back gesture's Escape. */
export function Sheet({ title, onClose, children, footer, tall }: { title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; tall?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null)
  const drag = useRef<{ y: number; dy: number } | null>(null)
  const closing = useRef(onClose)
  closing.current = onClose
  useEffect(() => {
    const d = ref.current!
    d.showModal()
    document.documentElement.classList.add('locked')
    // The phone's back button closes the sheet instead of leaving the page.
    history.pushState({ ...history.state, sheet: true }, '')
    let popped = false
    const pop = () => { popped = true; closing.current() }
    window.addEventListener('popstate', pop, { capture: true, once: true })
    return () => {
      window.removeEventListener('popstate', pop, { capture: true })
      document.documentElement.classList.remove('locked')
      if (!popped && history.state?.sheet) history.back()
    }
  }, [])
  return (
    <dialog ref={ref} className={`sheet ${tall ? 'tall' : ''}`} aria-label={title} onCancel={(e) => { e.preventDefault(); onClose() }} onClick={(e) => e.target === ref.current && onClose()}>
      <div className="sheet-in">
        <header
          onPointerDown={(e) => { if (e.pointerType === 'touch') drag.current = { y: e.clientY, dy: 0 } }}
          onPointerMove={(e) => { if (drag.current) { drag.current.dy = Math.max(0, e.clientY - drag.current.y); ref.current!.style.transform = `translateY(${drag.current.dy}px)` } }}
          onPointerUp={() => { const d = drag.current; drag.current = null; if (d && d.dy > 110) onClose(); else if (ref.current) ref.current.style.transform = '' }}
          onPointerCancel={() => { drag.current = null; if (ref.current) ref.current.style.transform = '' }}
        >
          <h2>{title}</h2><button className="icon" aria-label="Close" onClick={onClose}><X /></button>
        </header>
        <div className="sheet-body">{children}</div>
        {footer && <footer>{footer}</footer>}
      </div>
    </dialog>
  )
}

export function Confirm({ title, body, action, onYes, onClose }: { title: string; body: string; action: string; onYes: () => void; onClose: () => void }) {
  return (
    <Sheet title={title} onClose={onClose} footer={<><button className="btn" onClick={onClose}>Keep it</button><button className="btn danger" onClick={() => { onClose(); onYes() }}>{action}</button></>}>
      <p>{body}</p>
    </Sheet>
  )
}
