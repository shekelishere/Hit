import { useEffect, useState } from 'react'
import { Plus, X } from 'lucide-react'
import { api, type Options, type Project, type Settings } from '../api'
import { go, link } from '../router'
import { attempt, toast, useStore } from '../store'
import { LENGTHS, STYLES, TONES } from './Project'
import { Area, Field, Segments, Select, Switch } from '../ui'

const STARTERS = ['your shadow tells the truth', 'birthdays can be given away', 'every lost thing ends up in the same well', 'snowmen remember who built them', 'the radio plays tomorrow']
const DRAFT = 'towntales-draft'
type Mode = 'idea' | 'own' | 'batch'
type Draft = { mode: Mode; idea: string; own: string; title: string; topics: string[]; count: number }
const blank: Draft = { mode: 'idea', idea: '', own: '', title: '', topics: ['', '', ''], count: 5 }
const words = (t: string) => (t.match(/[A-Za-z0-9'’-]+/g) ?? []).length

export default function Create() {
  const [d, setD] = useState<Draft>(() => { try { return { ...blank, ...JSON.parse(localStorage.getItem(DRAFT) ?? '{}') } } catch { return blank } })
  const [settings, setSettings] = useState<Settings | null>(null)
  const [opt, setOpt] = useState<Partial<Options>>({})
  const [review, setReview] = useState<boolean | null>(null)
  const [busy, setBusy] = useState(false)
  const [starter] = useState(() => STARTERS[Math.floor(Math.random() * STARTERS.length)])
  const online = useStore((s) => s.online)
  useEffect(() => { attempt(async () => setSettings(await api<Settings>('/settings'))) }, [online])
  useEffect(() => localStorage.setItem(DRAFT, JSON.stringify(d)), [d])
  const put = (c: Partial<Draft>) => setD((x) => ({ ...x, ...c }))
  const v = { ...settings?.values, ...opt }
  const own = d.own.trim() && !/^in this town/i.test(d.own.trim()) ? `In this town, ${d.own.trim()}` : d.own.trim()
  const n = words(own)
  const ideas = d.topics.map((t) => t.trim()).filter(Boolean)
  const total = ideas.length || d.count

  const start = async () => {
    setBusy(true)
    await attempt(async () => {
      if (d.mode === 'batch') {
        const r = await api<{ ids: string[] }>('/batch', 'POST', { topics: ideas, count: d.count, options: opt })
        toast(`${r.ids.length} videos added to the queue`)
        put({ topics: ['', '', ''] })
        go('/queue')
      } else {
        const p = await api<Project>('/projects', 'POST', { topic: d.mode === 'idea' ? d.idea : '', text: d.mode === 'own' ? own : '', title: d.mode === 'own' ? d.title : '', options: opt, review })
        put({ idea: '', own: '', title: '' })
        go(`/project/${p.id}`)
      }
    })
    setBusy(false)
  }

  return (
    <div className="page create">
      <Segments label="What to make" value={d.mode} onChange={(mode) => put({ mode })} options={[['idea', 'From an idea'], ['own', 'My own story'], ['batch', 'Batch']]} />

      {d.mode === 'idea' && (
        <div className="opening">
          <label htmlFor="idea">In this town,</label>
          <Area id="idea" value={d.idea} onChange={(idea) => put({ idea })} placeholder={starter} maxLength={400} rows={2} enterKeyHint="done" />
          <p className="hint">Finish the sentence and the story is built on it. Leave it empty and the story writer invents one.</p>
        </div>
      )}
      {d.mode === 'own' && (
        <>
          <Field label="Title">{(id) => <input id={id} value={d.title} maxLength={120} onChange={(e) => put({ title: e.target.value })} />}</Field>
          <Field label="Story" hint={`It opens with "In this town", which is added if you leave it out. ${n ? `${n} words, about ${Math.round(n / 2.35)} seconds.` : 'Aim for 75 to 140 words.'}${v.image_style === 'stage' ? ' Start a line with a name and a colon to let that character say it.' : ''}`}>
            {(id) => <Area id={id} rows={8} maxLength={3000} value={d.own} onChange={(o) => put({ own: o })} />}
          </Field>
        </>
      )}
      {d.mode === 'batch' && (
        <fieldset className="batch">
          <legend>One video per idea</legend>
          {d.topics.map((t, i) => (
            <div className="batch-row" key={i}>
              <input aria-label={`Idea ${i + 1}`} value={t} maxLength={400} onChange={(e) => put({ topics: d.topics.map((x, k) => (k === i ? e.target.value : x)) })} />
              <button className="icon" aria-label={`Remove idea ${i + 1}`} disabled={d.topics.length === 1} onClick={() => put({ topics: d.topics.filter((_, k) => k !== i) })}><X /></button>
            </div>
          ))}
          <button className="btn" disabled={d.topics.length >= 50} onClick={() => put({ topics: [...d.topics, ''] })}><Plus />Add an idea</button>
          {!ideas.length && <Field label="Or invent this many" hint="Each one gets its own idea.">{(id) => <input id={id} className="short" type="number" inputMode="numeric" min={1} max={50} value={d.count} onChange={(e) => put({ count: Math.max(1, Math.min(50, Number(e.target.value) || 1)) })} />}</Field>}
        </fieldset>
      )}

      {settings && (
        <section className="panel">
          <h2>How it sounds and looks</h2>
          <div className="grid2">
            <Field label="Narrator">{(id) => <Select id={id} value={v.voice!} onChange={(voice) => setOpt({ ...opt, voice })} options={settings.voices.map((x) => [x.id, x.label])} />}</Field>
            <Field label="Story">{(id) => <Select id={id} value={v.tone!} onChange={(tone) => setOpt({ ...opt, tone })} options={TONES} />}</Field>
            <Field label="Length">{(id) => <Select id={id} value={String(v.target_seconds)} onChange={(s) => setOpt({ ...opt, target_seconds: Number(s) })} options={LENGTHS} />}</Field>
            <Field label="Picture style">{(id) => <Select id={id} value={v.image_style!} onChange={(image_style) => setOpt({ ...opt, image_style })} options={STYLES} />}</Field>
            {v.image_style !== 'stage' && <Field label="Picture size">{(id) => <Select id={id} value={v.image_quality!} onChange={(image_quality) => setOpt({ ...opt, image_quality })} options={[['draft', 'Draft, fastest'], ['standard', 'Standard'], ['high', 'High, slowest']]} />}</Field>}
            <Field label="Music">{(id) => <Select id={id} value={v.music_mood!} onChange={(music_mood) => setOpt({ ...opt, music_mood })} options={[['auto', 'Light, then a warm swell'], 'playful', 'dread', 'sorrow', 'ritual', 'static']} />}</Field>
          </div>
          {d.mode !== 'batch' && <Switch label="Let me check the story first" hint="Stops after writing so you can edit before pictures are made." checked={review ?? settings.values.review_story} onChange={setReview} />}
        </section>
      )}
      <div className="dock">
        <button className="btn primary big" disabled={busy || !settings || !online || (d.mode === 'own' && n < 45)} onClick={start}>
          {busy ? 'Starting' : d.mode === 'batch' ? `Make ${total} video${total > 1 ? 's' : ''}` : d.mode === 'own' ? 'Make the video' : d.idea.trim() ? 'Write this story' : 'Invent a story'}
        </button>
        {d.mode === 'own' && n > 0 && n < 45 && <p className="hint">{45 - n} more words to fill 30 seconds.</p>}
        {!settings && !online && <p className="hint">Waiting for your PC.</p>}
        <a className="quiet" {...link('/settings')}>Change the defaults</a>
      </div>
    </div>
  )
}
