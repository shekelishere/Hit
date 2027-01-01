import { useEffect, useRef, useState } from 'react'
import { Download, Share2, X } from 'lucide-react'
import type { ProjectCard } from './api'
import { canShareFiles, fetchVideo, isIOS } from './device'
import { toast } from './store'
import { mb } from './ui'

export const videoUrl = (p: Pick<ProjectCard, 'id' | 'video'>) => `/api/projects/${p.id}/video.mp4?v=${Math.round((p.video?.version ?? 0) * 1000)}`
const posterUrl = (p: Pick<ProjectCard, 'id' | 'video'>) => `/api/projects/${p.id}/poster.jpg?v=${Math.round((p.video?.version ?? 0) * 1000)}`
export const fileName = (title: string) => `${title.replace(/[^A-Za-z0-9 ]+/g, '').trim() || 'In this town'}.mp4`

type Target = Pick<ProjectCard, 'id' | 'title' | 'video'>

/** Share and download. The file is fetched first, because a phone only opens its share sheet right after a tap. */
export function VideoActions({ p, compact }: { p: Target; compact?: boolean }) {
  const [pct, setPct] = useState<number | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const abort = useRef<AbortController>(undefined)
  const shareable = canShareFiles()
  useEffect(() => { setFile(null); return () => abort.current?.abort() }, [p.id, p.video?.version])
  if (!p.video) return null

  const open = async (f: File) => {
    try { await navigator.share({ files: [f], title: p.title }) }
    catch (e) {
      const n = (e as Error).name
      if (n === 'NotAllowedError') toast('The video is ready. Tap Share once more.')
      else if (n !== 'AbortError') toast('This phone could not open its share menu.', true)
    }
  }
  const share = async () => {
    if (file) return open(file)
    abort.current = new AbortController()
    setPct(0)
    try {
      const f = await fetchVideo(videoUrl(p), fileName(p.title), p.video!.bytes, setPct, abort.current.signal)
      setFile(f)
      await open(f)
    } catch (e) { if ((e as Error).name !== 'AbortError') toast((e as Error).message, true) }
    finally { setPct(null) }
  }
  return (
    <div className={`video-actions ${compact ? 'compact' : ''}`}>
      {shareable && (
        <button className="btn primary" onClick={share} disabled={pct !== null}>
          <Share2 />{pct !== null ? `Fetching ${Math.floor(pct * 100)}%` : file ? 'Share now' : 'Share'}
        </button>
      )}
      <a className={`btn ${shareable ? '' : 'primary'}`} href={`${videoUrl(p)}&download=true`} download={fileName(p.title)}><Download />Download<small>{mb(p.video.bytes)}</small></a>
      {shareable && isIOS && !compact && <p className="hint">To keep it in Photos, choose Share, then Save Video.</p>}
    </div>
  )
}

export function Video({ p, autoPlay, controls = true }: { p: Target; autoPlay?: boolean; controls?: boolean }) {
  return <video key={videoUrl(p)} src={videoUrl(p)} poster={posterUrl(p)} controls={controls} autoPlay={autoPlay} playsInline loop preload="metadata" />
}

export function FullPlayer({ p, onClose }: { p: Target; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const closing = useRef(onClose)
  closing.current = onClose
  useEffect(() => {
    ref.current!.showModal()
    document.documentElement.classList.add('locked')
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
    <dialog ref={ref} className="player" aria-label={p.title} onCancel={(e) => { e.preventDefault(); onClose() }}>
      <Video p={p} autoPlay />
      <header><h2>{p.title}</h2><button className="icon" aria-label="Close video" onClick={onClose}><X /></button></header>
      <footer><VideoActions p={p} compact /></footer>
    </dialog>
  )
}
