import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { api, ApiError, type Job, type Project, type ProjectCard, type Session } from './api'

type State = {
  session: Session | null; online: boolean; offlineReason: string
  jobs: Record<string, Job>; projects: ProjectCard[] | null; toast: { id: number; text: string; bad: boolean } | null
}
let state: State = { session: null, online: true, offlineReason: '', jobs: {}, projects: null, toast: null }
const subs = new Set<() => void>()
export const set = (p: Partial<State>) => { state = { ...state, ...p }; subs.forEach((f) => f()) }
export const get = () => state
export const useStore = <T,>(pick: (s: State) => T): T => useSyncExternalStore((f) => (subs.add(f), () => subs.delete(f)), () => pick(state))

let toastId = 0
export function toast(text: string, bad = false) {
  const id = ++toastId
  set({ toast: { id, text, bad } })
  setTimeout(() => state.toast?.id === id && set({ toast: null }), bad ? 7000 : 3200)
}
/** Runs an action and shows its error, if any. Resolves to undefined on failure. */
export async function attempt<T>(run: () => Promise<T>): Promise<T | undefined> {
  try { return await run() } catch (e) { toast((e as Error).message, true) }
}

type ProjectEvent = { id: string; deleted?: boolean }
const projectSubs = new Set<(e: ProjectEvent) => void>()
const tell = (e: ProjectEvent) => projectSubs.forEach((f) => f(e))

/** Loads everything from the PC. The PC is the source of truth, so this is also how we recover from a lost connection. */
export async function refresh() {
  try {
    const session = await api<Session>('/session')
    if (!session.paired) { set({ session, online: true }); return }
    const [jobs, projects] = await Promise.all([api<Job[]>('/jobs'), api<ProjectCard[]>('/projects')])
    set({ session, online: true, jobs: Object.fromEntries(jobs.map((j) => [j.id, j])), projects })
  } catch (e) {
    const err = e as ApiError
    if (err.status === 0) set({ online: false, offlineReason: err.message })
    else toast(err.message, true)
  }
}
const refreshProjects = async () => { try { set({ projects: await api<ProjectCard[]>('/projects') }) } catch { /* the event stream handles being offline */ } }

let source: EventSource | null = null
let retry = 0
let timer: ReturnType<typeof setTimeout> | undefined
let lastSeen = 0
export function connect() {
  clearTimeout(timer)
  source?.close()
  if (!state.session?.paired) return
  const es = (source = new EventSource('/api/events'))
  es.onopen = () => { retry = 0; lastSeen = Date.now(); if (!state.online) set({ online: true }) }
  es.onmessage = (m) => {
    lastSeen = Date.now()
    const e = JSON.parse(m.data)
    if (e.type === 'job') {
      const old = state.jobs[e.job.id]
      set({ jobs: { ...state.jobs, [e.job.id]: { ...old, ...e.job } } })
      const place = (j?: Job) => j && `${j.status}|${j.stage}|${j.message.split(':')[0]}`
      if (old?.status !== e.job.status) refreshProjects()
      if (e.job.project_id && place(old) !== place(e.job)) tell({ id: e.job.project_id })
    } else if (e.type === 'project') { refreshProjects(); tell({ id: e.id, deleted: e.deleted }) }
  }
  es.onerror = () => {
    es.close()
    if (source !== es) return
    timer = setTimeout(reconnect, Math.min(10000, 800 * 2 ** retry++))
  }
}
async function reconnect() {
  await refresh()
  if (state.online) { connect(); projectSubs.forEach((f) => f({ id: '*' })) }
  else { clearTimeout(timer); timer = setTimeout(reconnect, Math.min(10000, 1000 * 2 ** retry++)) }
}
export async function boot() {
  await refresh()
  if (!state.session && !state.online) timer = setTimeout(boot, 2500)
  else connect()
}
/** Phones freeze background tabs. Coming back always reloads, whatever the old stream claims. */
const wake = () => { if (document.visibilityState === 'visible') { retry = 0; clearTimeout(timer); state.session?.paired ? reconnect() : boot() } }
document.addEventListener('visibilitychange', wake)
window.addEventListener('online', wake)
window.addEventListener('pageshow', (e) => e.persisted && wake())
window.addEventListener('offline', () => set({ online: false, offlineReason: 'This device has no internet connection.' }))
setInterval(() => { // the PC pings every 10 s, but pings are invisible to EventSource, so check by asking
  if (document.visibilityState === 'visible' && state.session?.paired && state.online && Date.now() - lastSeen > 25000) {
    lastSeen = Date.now()
    api('/session').catch(() => { set({ online: false, offlineReason: 'Could not reach your PC.' }); source?.close(); reconnect() })
  }
}, 5000)

export const activeJobs = (jobs: Record<string, Job>) =>
  Object.values(jobs).filter((j) => j.status === 'running' || j.status === 'queued')
    .sort((a, b) => (a.status === 'running' ? 0 : 1) - (b.status === 'running' ? 0 : 1) || a.created - b.created)

/* ---- one open project, with autosave ---- */
export type SaveState = 'saved' | 'dirty' | 'saving' | { error: string }
const editable = (p: Project) => ({ title: p.title, bible: p.bible, scenes: p.scenes, options: p.options })

export function useProject(pid: string) {
  const [project, setProject] = useState<Project | null>(null)
  const [missing, setMissing] = useState(false)
  const [save, setSave] = useState<SaveState>('saved')
  const ref = useRef<Project | null>(null)
  const dirty = useRef(false)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  const inflight = useRef<Promise<boolean> | null>(null)
  const put = (p: Project) => { ref.current = p; setProject(p) }

  const load = useCallback(async () => {
    try {
      const p = await api<Project>(`/projects/${pid}`)
      if (!dirty.current) put(p)
      else if (ref.current) put({ ...ref.current, job: p.job, video: p.video, rev: p.rev })
    } catch (e) { if ((e as ApiError).status === 404) setMissing(true) }
  }, [pid])

  useEffect(() => {
    load()
    const f = (e: ProjectEvent) => { if (e.id === pid || e.id === '*') e.deleted ? setMissing(true) : load() }
    projectSubs.add(f)
    return () => { projectSubs.delete(f); if (dirty.current) void flush() }
  }, [pid])

  const flush = useCallback(async (): Promise<boolean> => {
    clearTimeout(timer.current)
    if (inflight.current) await inflight.current
    if (!dirty.current || !ref.current) return true
    const sent = ref.current
    dirty.current = false
    setSave('saving')
    const run = (async () => {
      try {
        const p = await api<Project>(`/projects/${pid}`, 'PATCH', { rev: sent.rev, ...editable(sent) })
        // Typing may have continued while this was in flight, so keep local text and take only what the PC decides.
        if (dirty.current && ref.current) {
          const by = new Map(p.scenes.map((s) => [s.id, s]))
          put({ ...ref.current, rev: p.rev, video: p.video, scenes: ref.current.scenes.map((s) => ({ ...s, image_stale: by.get(s.id)?.image_stale, seed: by.get(s.id)?.seed ?? s.seed })) })
        } else { put(p); setSave('saved') }
        return true
      } catch (e) {
        const err = e as ApiError
        if (err.status === 409) { dirty.current = false; await load(); setSave('saved'); toast(err.message, true) }
        else { dirty.current = true; setSave({ error: err.message }) }
        return false
      }
    })()
    inflight.current = run
    const ok = await run
    inflight.current = null
    return ok
  }, [pid, load])

  const edit = useCallback((change: (p: Project) => Partial<Project>) => {
    if (!ref.current) return
    put({ ...ref.current, ...change(ref.current) })
    dirty.current = true
    setSave('dirty')
    clearTimeout(timer.current)
    timer.current = setTimeout(flush, 900)
  }, [flush])

  return { project, missing, save, edit, flush, put, reload: load }
}
