import { useMemo, useState } from 'react'
import { Plus, RotateCcw, Search, Square } from 'lucide-react'
import { api, type Job, type ProjectCard } from '../api'
import { FullPlayer } from '../Player'
import { link } from '../router'
import { activeJobs, attempt, refresh, toast, useStore } from '../store'
import { ago, clock, Confirm, Progress, Segments } from '../ui'

const titleOf = (p: ProjectCard) => p.title || (p.topic ? `In this town, ${p.topic}` : 'Untitled story')

export function Poster({ p, onPlay }: { p: ProjectCard; onPlay?: () => void }) {
  const src = p.video ? `/api/projects/${p.id}/poster.jpg?v=${Math.round(p.video.version * 1000)}` : p.cover ? `/api/projects/${p.id}/scenes/${p.cover}.jpg` : null
  const state = p.job ? (p.job.status === 'running' ? `${Math.floor(p.job.progress * 100)}%` : 'Queued') : p.video ? clock(p.video.duration) : p.scene_count ? 'No video yet' : 'No story yet'
  return (
    <article className="poster">
      <div className="frame">
        {src ? <img src={src} alt="" loading="lazy" /> : <div className="blank" aria-hidden="true" />}
        <span className="tag">{state}</span>
        {p.video && onPlay && <button className="play" aria-label={`Play ${titleOf(p)}`} onClick={onPlay}><svg viewBox="0 0 24 24"><path d="M7 4.5v15l12-7.5z" /></svg></button>}
      </div>
      <a {...link(`/project/${p.id}`)}><h3>{titleOf(p)}</h3><p>{ago(p.created)}{p.video?.stale ? ', edited since' : ''}</p></a>
    </article>
  )
}

export function Home() {
  const projects = useStore((s) => s.projects)
  const jobs = useStore((s) => s.jobs)
  const [playing, setPlaying] = useState<ProjectCard | null>(null)
  const active = activeJobs(jobs)
  const done = projects?.filter((p) => p.video) ?? []
  const waiting = projects?.filter((p) => !p.video && !p.job && p.scene_count) ?? []
  return (
    <div className="page home">
      <section className="sign">
        <div><p className="sign-name">In this town</p><p className="sign-count">{projects === null ? 'Counting stories' : done.length ? <>Stories told <b>{done.length}</b></> : 'No stories told yet'}</p></div>
        <i aria-hidden="true" />
      </section>
      <a className="btn primary big" {...link('/create')}><Plus />New story</a>
      {active.length > 0 && (
        <section>
          <div className="row"><h2>On the PC now</h2><a className="quiet" {...link('/queue')}>{active.length > 1 ? `See all ${active.length}` : 'Open queue'}</a></div>
          <JobRow job={active[0]} street />
        </section>
      )}
      {waiting.length > 0 && <section><h2>Waiting for you</h2><div className="strip">{waiting.slice(0, 8).map((p) => <Poster key={p.id} p={p} />)}</div></section>}
      {done.length > 0 && <section><div className="row"><h2>Latest videos</h2><a className="quiet" {...link('/library')}>Open library</a></div><div className="strip">{done.slice(0, 8).map((p) => <Poster key={p.id} p={p} onPlay={() => setPlaying(p)} />)}</div></section>}
      {playing && <FullPlayer p={playing} onClose={() => setPlaying(null)} />}
    </div>
  )
}

const WHAT: Record<string, string> = { story: 'Writing the story', images: 'Making the pictures', scene: 'Redrawing one picture', video: 'Making the video' }
export function JobRow({ job, street }: { job: Job; street?: boolean }) {
  const project = useStore((s) => s.projects?.find((p) => p.id === job.project_id))
  const Name = job.project_id ? 'a' : 'div'
  const live = job.status === 'running' || job.status === 'queued'
  const name = job.type === 'models' ? 'Downloads' : project ? titleOf(project) : job.title || 'New story'
  return (
    <article className={`job ${job.status}`}>
      <div className="row">
        <Name {...(job.project_id ? link(`/project/${job.project_id}`) : {})} className="job-name"><h3>{name}</h3>
          <p>{job.type === 'models' ? 'Getting the AI models' : WHAT[job.params.target ?? 'video']}{!live && `, ${{ done: 'done', failed: 'failed', cancelled: 'stopped' }[job.status as 'done']} ${ago(job.finished ?? job.updated)}`}</p></Name>
        {live && <button className="btn small" disabled={job.message === 'Stopping'} onClick={() => attempt(() => api(`/jobs/${job.id}/cancel`, 'POST'))}><Square />Stop</button>}
        {(job.status === 'failed' || job.status === 'cancelled') && <button className="btn small" onClick={() => attempt(async () => { await api(`/jobs/${job.id}/retry`, 'POST'); toast('Back in the queue') })}><RotateCcw />Try again</button>}
      </div>
      {live && <Progress job={job} street={street} />}
      {job.error && <p className="bad">{job.error}</p>}
    </article>
  )
}

export function Queue() {
  const jobs = useStore((s) => s.jobs)
  const active = activeJobs(jobs)
  const past = Object.values(jobs).filter((j) => !active.includes(j)).sort((a, b) => b.updated - a.updated)
  return (
    <div className="page">
      {active.length ? <section className="jobs">{active.map((j, i) => <JobRow key={j.id} job={j} street={i === 0} />)}<p className="hint">You can close this app. The PC keeps working and the queue will be here when you return.</p></section>
        : <div className="empty"><h2>Nothing in the queue</h2><p>New stories line up here and are made one at a time.</p><a className="btn primary" {...link('/create')}>New story</a></div>}
      {past.length > 0 && (
        <section className="jobs">
          <div className="row"><h2>Finished</h2><button className="quiet" onClick={() => attempt(async () => { await api('/jobs/finished', 'DELETE'); await refresh() })}>Clear list</button></div>
          {past.slice(0, 40).map((j) => <JobRow key={j.id} job={j} />)}
        </section>
      )}
    </div>
  )
}

export function Library() {
  const projects = useStore((s) => s.projects)
  const [q, setQ] = useState('')
  const [show, setShow] = useState<'all' | 'video' | 'draft'>('all')
  const [playing, setPlaying] = useState<ProjectCard | null>(null)
  const [pick, setPick] = useState<Set<string> | null>(null)
  const [ask, setAsk] = useState(false)
  const list = useMemo(() => (projects ?? []).filter((p) => (show === 'all' || (show === 'video') === !!p.video) && `${p.title} ${p.topic} ${p.premise}`.toLowerCase().includes(q.trim().toLowerCase())), [projects, q, show])
  if (!projects) return <div className="page"><div className="wall">{[0, 1, 2, 3].map((i) => <div key={i} className="poster"><div className="frame loading" /></div>)}</div></div>
  if (!projects.length) return <div className="page"><div className="empty"><h2>No stories yet</h2><p>Every story you make is kept here, with its pictures and video.</p><a className="btn primary" {...link('/create')}>New story</a></div></div>
  const remove = () => attempt(async () => {
    const ids = [...(pick ?? [])]
    setPick(null)
    for (const id of ids) await api(`/projects/${id}`, 'DELETE')
    await refresh()
    toast(ids.length === 1 ? 'Story deleted' : `${ids.length} stories deleted`)
  })
  return (
    <div className="page">
      <div className="tools">
        <label className="search"><Search aria-hidden="true" /><span className="sr">Search stories</span><input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Title or idea" enterKeyHint="search" /></label>
        <Segments label="Show" value={show} onChange={setShow} options={[['all', 'All'], ['video', 'Videos'], ['draft', 'Drafts']]} />
        {pick ? <div className="picks"><button className="btn small danger" disabled={!pick.size} onClick={() => setAsk(true)}>Delete {pick.size || ''}</button><button className="btn small" onClick={() => setPick(null)}>Cancel</button></div> : <button className="btn small" onClick={() => setPick(new Set())}>Select</button>}
      </div>
      {list.length ? (
        <div className={`wall ${pick ? 'picking' : ''}`}>
          {list.map((p) => pick ? (
            <label key={p.id} className="pick"><input type="checkbox" disabled={!!p.job} checked={pick.has(p.id)} onChange={() => { const n = new Set(pick); n.has(p.id) ? n.delete(p.id) : n.add(p.id); setPick(n) }} /><Poster p={p} /></label>
          ) : <Poster key={p.id} p={p} onPlay={() => setPlaying(p)} />)}
        </div>
      ) : <div className="empty"><h2>No match</h2><p>No story fits that search.</p><button className="btn" onClick={() => { setQ(''); setShow('all') }}>Show all stories</button></div>}
      {playing && <FullPlayer p={playing} onClose={() => setPlaying(null)} />}
      {ask && pick && <Confirm title={pick.size === 1 ? 'Delete this story?' : `Delete ${pick.size} stories?`} body="The text, pictures and video are removed from your PC. This cannot be undone." action="Delete" onYes={remove} onClose={() => setAsk(false)} />}
    </div>
  )
}
