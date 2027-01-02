// Small scripts for the live previews. Kept apart from the stage so the 3D code only loads when a preview opens.
import type { Bible, Options, Project, Scene } from '../api'
import type { Script, Shot } from './stage'

const people = (b: Bible) => b.people.filter((p) => p.avatar).map((p) => ({ id: p.id, look: p.avatar!, color: p.color ?? undefined }))
const loose = (text: string, seconds: number, who: string) => { const w = text.split(/\s+/).filter(Boolean), step = Math.min(0.42, (seconds - 0.5) / Math.max(1, w.length)); return w.map((x, i) => ({ w: x, s: 0.2 + i * step, e: 0.2 + (i + 0.9) * step, who })) }

/** One scene as a little film of its own. Words are spread evenly until the line has been spoken. */
export function sceneScript(p: Project, s: Scene, o: Options): Script {
  const secs = s.end != null && s.start != null ? Math.max(1.5, s.end - s.start) : Math.max(1.8, s.text.split(/\s+/).length * 0.42 + 0.4)
  return { people: people(p.bible!), shots: [{ ...(s.shot as unknown as Shot), id: s.id, text: s.text, camera: s.camera as Shot['camera'], start: 0, end: secs }], words: loose(s.text, secs, s.shot!.speaker), seconds: secs + 100, seed: p.seed % 100000,
    subtitles: { on: o.subtitles, size: o.subtitle_size, y: o.subtitle_position, color: o.subtitle_color } }
}
export function personScript(b: Bible, id: string): Script {
  return { people: people(b), shots: [{ id: 'cast', text: '', speaker: 'Narrator', place: 'living_room', time: 'day', weather: 'none', cast: [{ id, action: 'wave', emotion: 'happy' }], feature: 'none', camera: 'medium', effect: 'none', start: 0, end: 4 }], words: [], seconds: 104, seed: 4, subtitles: { on: false, size: 80, y: 0.5, color: '#ffffff' } }
}
