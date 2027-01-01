export type Cat = 'rage' | 'funny' | 'karma' | 'arguments' | 'fails' | 'unexpected' | 'gameplay'
export interface Adjustment { points: number; text: string }
export interface Clip {
  id: number; recording_id: number; start: number; end: number; auto_start: number; auto_end: number; reaction: number; score: number; base_score: number
  category: Cat; tags: Cat[]; title: string; quote: string; tier: string; reasons: string[]; confidence: number; favorite: number
  status: 'new' | 'approved' | 'rejected'; feedback: string | null; edited: number; manual: number; export_path: string | null; created_at: number
  components: { signals?: Record<string, { value: number; weight: number } | null>; average?: number; base?: number; adjustments?: Adjustment[] }
}
export interface Line { id: number; start: number; end: number; text: string; prob: number | null }
export interface ClipDetail extends Clip {
  window: { start: number; end: number }; recording: { id: number; title: string; duration: number }; transcript: Line[]
  chat: { t: number; user: string; text: string }[]; waveform: number[]
}
export interface Job { id: number; recording_id: number; state: string; stage: string; progress: number; message: string; error: string | null; title?: string }
export interface Rec {
  id: number; title: string; source: string; created_at: number; status: string; duration: number; clips: number; best: number | null; lines: number; chat_messages: number
  notes: { t: number; text: string }[]; error: string | null; job: Job | null; files: string[]; missing: boolean; owned: boolean
  info: { size?: number; video?: { codec: string; width: number; height: number; fps: number }; parts?: number }; stages: { transcript?: string; model?: string; perf?: { seconds: number; speed: number; ram: number; gpu: number | null; vram: number | null; stages: Record<string, { seconds: number; ram: number; gpu: number | null }> } }
}
export interface Past { url: string; title: string; duration: number; start: string; category: string; views: number | null }
export interface Status {
  channel: { name: string; monitoring: boolean; auto_record: boolean; state: string; message: string; checked_at: number | null; title?: string; viewers?: number; category?: string }
  recording: null | { id: number; state: string; message: string; bytes: number; seconds: number; elapsed: number; reconnects: number; chat: null | { state: string; messages: number }; markers: { t: number; strength: number; label: string }[] }
  job: Job | null; queued: number; vod: null | { state: string; bytes: number; message: string }
  disk: { free: number; total: number; min_free: number; path: string }
  system: { cpu: number; cores: number; ram_used: number; ram_total: number; gpu: null | { name: string; percent: number | null; used: number | null; total: number | null } }
}
export interface Engines {
  version: string; speech: { ready: boolean; reason?: string; engine?: string; gpu?: boolean; model?: string | null }; speech_models: { path: string; name: string; size: number }[]
  language: { ready: boolean; reason: string }; language_models: { path: string; name: string; size: number }[]; tagger: boolean; can_browse: boolean; models_dir: string
}
export interface Learning { ratings: number; active: boolean; counts: Record<string, number>; likes: string[]; dislikes: string[]; max_shift: number }
export interface Entry { phrase: string; group: string; severity: number; variants: string[]; ambiguous?: boolean; deny?: string[]; deny_next?: string[] }
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Settings = Record<string, any>

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let r: Response
  try {
    r = await fetch('/api' + path, { method, headers: body === undefined ? undefined : { 'content-type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) })
  } catch {
    throw new Error('ClipFarm is not answering. Check that its window is still open.')
  }
  const j = await r.json().catch(() => null)
  if (!r.ok) throw new Error(typeof j?.detail === 'string' ? j.detail : `That did not work (code ${r.status}).`)
  return j as T
}

export const CATS: { id: Cat | 'best' | 'all'; icon: string; name: string }[] = [
  { id: 'all', icon: '', name: 'All' }, { id: 'best', icon: '🏆', name: 'Best Moments' }, { id: 'rage', icon: '🤬', name: 'Rage' }, { id: 'funny', icon: '😂', name: 'Funny' },
  { id: 'karma', icon: '💀', name: 'Instant Karma' }, { id: 'arguments', icon: '🗣️', name: 'Arguments' }, { id: 'fails', icon: '🤡', name: 'Fails' },
  { id: 'unexpected', icon: '😱', name: 'Unexpected' }, { id: 'gameplay', icon: '🎮', name: 'Gameplay' }]
export const cat = (id: string) => CATS.find((c) => c.id === id) ?? CATS[0]
export const RATINGS = [['perfect', 'Perfect'], ['funny', 'Funny'], ['usable', 'Usable'], ['boring', 'Boring'], ['false_positive', 'False positive'], ['duplicate', 'Duplicate']] as const
export const STAGES: Record<string, string> = { audio: 'Listening for reactions', transcript: 'Transcribing Hebrew', voices: 'Telling voices apart', moments: 'Finding moments', sounds: 'Checking sounds', facecam: 'Reading the facecam', context: 'Judging context', clips: 'Saving clips', done: 'Done' }

export function clock(t: number, tenths = false): string {
  const s = Math.max(0, t), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60)
  const sec = tenths ? (Math.floor((s % 60) * 10) / 10).toFixed(1).padStart(4, '0') : String(Math.floor(s % 60)).padStart(2, '0')
  return (h ? `${h}:${String(m).padStart(2, '0')}` : `${m}`) + `:${sec}`
}
export const size = (b: number) => (b >= 1e12 ? `${(b / 1e12).toFixed(1)} TB` : b >= 1e9 ? `${(b / 1e9).toFixed(b >= 1e11 ? 0 : 1)} GB` : `${Math.round(b / 1e6)} MB`)
