import { useEffect, useRef, useState } from 'react'
import { clock, type ClipDetail } from './api'

interface P { clip: ClipDetail; start: number; end: number; time: number; onSeek: (t: number) => void; onChange: (s: number, e: number) => void; onCommit: () => void }

/** Loudness of the clip and its surroundings, with draggable in and out points. */
export function Waveform({ clip, start, end, time, onSeek, onChange, onCommit }: P) {
  const box = useRef<HTMLDivElement>(null)
  const cv = useRef<HTMLCanvasElement>(null)
  const [w, setW] = useState(0)
  const drag = useRef<'s' | 'e' | 'seek' | null>(null)
  const { start: a, end: b } = clip.window
  const x = (t: number) => ((t - a) / (b - a)) * 100

  useEffect(() => {
    const o = new ResizeObserver(([e]) => setW(Math.round(e.contentRect.width)))
    if (box.current) o.observe(box.current)
    return () => o.disconnect()
  }, [])
  useEffect(() => {
    const c = cv.current
    if (!c || !w) return
    const d = devicePixelRatio || 1, H = 96
    c.width = w * d; c.height = H * d
    const g = c.getContext('2d')!
    g.scale(d, d)
    const n = Math.floor(w / 3), src = clip.waveform
    if (!src.length) return
    const top = Math.max(0.05, ...src)
    for (let i = 0; i < n; i++) {
      const v = Math.max(...src.slice(Math.floor((i * src.length) / n), Math.max(Math.floor(((i + 1) * src.length) / n), Math.floor((i * src.length) / n) + 1)))
      const t = a + ((i + 0.5) / n) * (b - a), h = Math.max(2, (v / top) * (H - 12))
      g.fillStyle = t >= start && t <= end ? '#46d98a' : '#3a4540'
      g.fillRect(i * 3, (H - h) / 2, 2, h)
    }
  }, [clip, w, a, b, start, end])

  const at = (e: React.PointerEvent) => {
    const r = box.current!.getBoundingClientRect()
    return a + Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * (b - a)
  }
  const set = (which: 's' | 'e', t: number) => {
    if (which === 's') onChange(Math.max(a, Math.min(Math.max(t, end - 120), end - 3)), end)
    else onChange(start, Math.min(b, Math.max(Math.min(t, start + 120), start + 3)))
  }
  const handle = (which: 's' | 'e') => {
    const v = which === 's' ? start : end
    return (
      <div role="slider" tabIndex={0} aria-label={which === 's' ? 'Clip start' : 'Clip end'} aria-valuemin={a} aria-valuemax={b} aria-valuenow={+v.toFixed(1)} aria-valuetext={clock(v, true)}
        onPointerDown={(e) => { e.stopPropagation(); drag.current = which; box.current!.setPointerCapture(e.pointerId) }}
        onKeyDown={(e) => { const d = { ArrowLeft: -0.1, ArrowRight: 0.1, PageDown: -1, PageUp: 1 }[e.key]; if (d) { e.preventDefault(); e.stopPropagation(); set(which, v + d * (e.shiftKey ? 10 : 1)) } }} onKeyUp={(e) => { if (/Arrow|Page/.test(e.key)) onCommit() }}
        className="absolute inset-y-0 z-10 flex w-5 -translate-x-1/2 cursor-ew-resize justify-center" style={{ left: `${x(v)}%` }}>
        <span className="h-full w-0.5 bg-go" /><span className="absolute top-1/2 h-8 w-2 -translate-y-1/2 rounded-sm bg-go" />
      </div>
    )
  }
  return (
    <div ref={box} className="relative h-24 touch-none rounded-md bg-ink select-none"
      onPointerDown={(e) => { drag.current = 'seek'; box.current!.setPointerCapture(e.pointerId); onSeek(at(e)) }}
      onPointerMove={(e) => { if (drag.current === 'seek') onSeek(at(e)); else if (drag.current) set(drag.current, at(e)) }}
      onPointerUp={() => { if (drag.current && drag.current !== 'seek') onCommit(); drag.current = null }}>
      <canvas ref={cv} className="absolute inset-0 h-full w-full" />
      {!clip.waveform.length && <p className="absolute inset-0 flex items-center justify-center text-dim">Process this recording to see its waveform.</p>}
      <span className="pointer-events-none absolute inset-y-0 bg-go/8" style={{ left: `${x(start)}%`, width: `${x(end) - x(start)}%` }} />
      <span className="pointer-events-none absolute top-0 h-full border-l border-dashed border-warn/80" style={{ left: `${x(clip.reaction)}%` }}><i className="absolute top-0 left-1 text-[11px] text-warn not-italic">reaction</i></span>
      <span className="pointer-events-none absolute inset-y-0 z-20 w-px bg-white" style={{ left: `${Math.min(100, Math.max(0, x(time)))}%` }} />
      {handle('s')}{handle('e')}
    </div>
  )
}
