export type Job = {
  id: string; project_id: string | null; type: 'generate' | 'models'; params: { target?: string; animated?: boolean; scene_id?: string }
  status: 'queued' | 'running' | 'done' | 'failed' | 'cancelled'; stage: string; progress: number; message: string
  error: string | null; created: number; started: number | null; finished: number | null; updated: number; title?: string | null
}
export type VideoInfo = { duration: number; bytes: number; version: number; stale: boolean; width: number; height: number; fps: number }
export type Avatar = {
  skin: string; hair: string; hair_color: string; top: string; pattern: string; pattern_color: string
  bottom: string; bottom_color: string; extra: string[]; build: string
}
export type Act = { id: string; action: string; emotion: string; hold: string }
/** What the animated stage shows for one scene. */
export type Shot = {
  speaker: string; place: string; time: string; weather: string; crowd: boolean; party: boolean; cast: Act[]
  feature: string; feature_text: string; hold_text: string; effect: string; label: string
}
export type Scene = {
  id: string; text: string; visual: string; people: string[]; shows_town?: boolean; camera: string; atmosphere: string; sfx: string; seed: number
  shot?: Shot | null; image?: number | null; image_stale?: boolean; start?: number | null; end?: number | null
}
export type Person = { id: string; look: string; seed: number; kind?: string | null; avatar?: Avatar | null; color?: string | null }
export type Bible = { people: Person[]; setting: string; palette: string; mood: string; seed: number; turn?: string | null }
export type Options = {
  voice: string; voice_speed: number; voice_pitch: number; target_seconds: number; image_quality: string; image_style?: string; tone?: string
  music_mood: string; music_file?: string | null; music_volume: number; sfx_volume: number
  subtitles: boolean; subtitle_color: string; subtitle_size: number; subtitle_position: number
  fog: number; grain: number; motion: number; encoder: string; video_quality: string
}
export type Project = {
  id: string; rev: number; title: string; topic: string; premise: string; created: number; updated: number
  seed: number; bible: Bible | null; scenes: Scene[]; options: Options; job: Job | null; video: VideoInfo | null
  seconds?: number | null; words: number; estimate: number | null
}
export type ProjectCard = Pick<Project, 'id' | 'title' | 'topic' | 'premise' | 'created' | 'updated' | 'job' | 'video' | 'seconds' | 'words'> & {
  scene_count: number; cover: string | null
}
export type Settings = {
  values: Options & { story_model: string; review_story: boolean }
  voices: { id: string; label: string }[]; music_files: string[]
  story_models: { id: string; label: string; ready: boolean }[]
  choices: { cameras: string[]; atmospheres: string[]; sfx: string[]; moods: string[]; stage: StageLists }
}
export type StageLists = Record<'places' | 'times' | 'weather' | 'actions' | 'emotions' | 'props' | 'features' | 'cameras' | 'effects' | 'sounds' | 'kinds' | 'hair' | 'patterns' | 'bottoms' | 'extras', string[]>
  & Record<'colors' | 'hair_colors' | 'skins', Record<string, string>>
export type Tailscale = { state: 'missing' | 'stopped' | 'no_https' | 'off' | 'on'; url: string | null; approve_url?: string | null; detail?: string }
export type System = {
  free: number; needed: number; models: { label: string; ready: boolean; size: number; license: string }[]
  engines: { label: string; ready: boolean }[]; devices: string[]; gpu: boolean; ready: boolean; tailscale: Tailscale; version: string; data: string
}
export type Session = { paired: boolean; local: boolean; device: string | null; version: string }

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}
/** status 0 means the PC could not be reached at all. */
export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let r: Response
  try {
    r = await fetch('/api' + path, {
      method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(40000),
    })
  } catch {
    throw new ApiError(0, 'Could not reach your PC.')
  }
  if (r.status === 502 || r.status === 504) throw new ApiError(0, 'Your PC is on, but TownTales AI is not running. Open Start.bat on it.')
  if (!r.ok) {
    let msg = `The PC answered with error ${r.status}.`
    try {
      const d = (await r.json()).detail
      if (typeof d === 'string') msg = d
      else if (Array.isArray(d) && d[0]) msg = `${String(d[0].loc?.at(-1) ?? 'A field').replaceAll('_', ' ')}: ${d[0].msg}.`
    } catch { /* not JSON */ }
    throw new ApiError(r.status, msg)
  }
  return r.json()
}
