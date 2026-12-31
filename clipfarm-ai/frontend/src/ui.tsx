import { X } from 'lucide-react'
import { createContext, useContext, useEffect, useRef, type ReactNode } from 'react'

export type Notify = (text: string, bad?: boolean) => void
export const Toast = createContext<Notify>(() => {})
export const useToast = () => useContext(Toast)

/** Runs an action and shows its error, so no button fails silently. */
export function useAct() {
  const say = useToast()
  return async <T,>(f: () => Promise<T>, ok?: string): Promise<T | undefined> => {
    try {
      const r = await f()
      if (ok) say(ok)
      return r
    } catch (e) {
      say((e as Error).message, true)
    }
  }
}

export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const d = ref.current
    d?.showModal()
    return () => d?.close()
  }, [])
  return (
    <dialog ref={ref} onCancel={(e) => { e.preventDefault(); onClose() }} aria-label={title}
      className="m-auto w-[min(480px,92vw)] rounded-lg border border-edge bg-panel p-5 text-text backdrop:bg-black/70">
      <div className="mb-3 flex items-start justify-between gap-4">
        <h2 className="text-lg font-semibold">{title}</h2>
        <button className="btn btn-icon -mt-1 -mr-1 border-transparent bg-transparent" onClick={onClose} aria-label="Close"><X size={18} /></button>
      </div>
      {children}
    </dialog>
  )
}

export function Switch({ on, set, label, hint, disabled }: { on: boolean; set: (v: boolean) => void; label: string; hint?: string; disabled?: boolean }) {
  return (
    <label className="flex items-start gap-3 py-1.5">
      <input type="checkbox" role="switch" className="peer sr-only" checked={on} disabled={disabled} onChange={(e) => set(e.target.checked)} />
      <span className="mt-0.5 flex h-5 w-9 shrink-0 cursor-pointer items-center rounded-full border border-edge bg-ink p-0.5 transition-colors peer-checked:border-go peer-checked:bg-go-deep peer-focus-visible:outline-2 peer-focus-visible:outline-go [&>i]:peer-checked:translate-x-4 [&>i]:peer-checked:bg-go">
        <i className="block size-3.5 rounded-full bg-dim transition-transform" />
      </span>
      <span><span className="block">{label}</span>{hint && <span className="block text-[13px] text-dim">{hint}</span>}</span>
    </label>
  )
}

export function Bar({ value, tone = 'go' }: { value: number; tone?: 'go' | 'warn' | 'stop' | 'soft' }) {
  const c = { go: 'bg-go', warn: 'bg-warn', stop: 'bg-stop', soft: 'bg-soft' }[tone]
  return <span className="block h-1 w-full overflow-hidden rounded-full bg-line"><span className={`block h-full rounded-full ${c}`} style={{ width: `${Math.min(100, Math.max(0, value))}%` }} /></span>
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="flex h-full min-h-60 flex-col items-center justify-center gap-3 p-8 text-center"><h2 className="text-lg font-semibold">{title}</h2><div className="max-w-md text-soft">{children}</div></div>
}
