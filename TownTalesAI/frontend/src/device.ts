import { useEffect, useState } from 'react'
import { api } from './api'

export const standalone = () => matchMedia('(display-mode: standalone)').matches || (navigator as { standalone?: boolean }).standalone === true
export const isIOS = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)
export const isAndroid = /Android/.test(navigator.userAgent)
export const deviceName = () => (isIOS ? 'iPhone' : isAndroid ? navigator.userAgent.match(/Android [^;]*; ([^;)]+)/)?.[1]?.replace(/ Build.*/, '') || 'Android phone' : 'Browser') + (standalone() ? ' app' : '')

export function useMedia(q: string) {
  const [on, setOn] = useState(() => matchMedia(q).matches)
  useEffect(() => {
    const m = matchMedia(q)
    const f = () => setOn(m.matches)
    f()
    m.addEventListener('change', f)
    return () => m.removeEventListener('change', f)
  }, [q])
  return on
}
export const useDesktop = () => useMedia('(min-width: 1024px)')

/** Tracks the on-screen keyboard. --kb is its height where the browser overlays it (iOS). */
export function watchKeyboard() {
  const vv = window.visualViewport
  const root = document.documentElement
  let tallest = window.innerHeight
  const f = () => {
    tallest = Math.max(tallest, window.innerHeight)
    const overlay = vv ? Math.max(0, window.innerHeight - vv.height - vv.offsetTop) : 0
    const typing = !!document.activeElement?.matches('input:not([type=range],[type=checkbox],[type=color]),textarea')
    root.style.setProperty('--kb', `${vv && vv.scale > 1.01 ? 0 : Math.round(overlay)}px`)
    root.classList.toggle('kb-open', typing && matchMedia('(pointer: coarse)').matches && (overlay > 120 || tallest - window.innerHeight > 120))
  }
  vv?.addEventListener('resize', f)
  vv?.addEventListener('scroll', f)
  window.addEventListener('resize', f)
  document.addEventListener('focusin', f)
  document.addEventListener('focusout', () => setTimeout(f, 60))
  window.addEventListener('orientationchange', () => { tallest = 0 })
}

/* ---- install ---- */
type InstallEvent = Event & { prompt(): Promise<void>; userChoice: Promise<{ outcome: string }> }
let installEvent: InstallEvent | null = null
const installSubs = new Set<() => void>()
window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); installEvent = e as InstallEvent; installSubs.forEach((f) => f()) })
window.addEventListener('appinstalled', () => { installEvent = null; installSubs.forEach((f) => f()) })
export function useInstall() {
  const [, tick] = useState(0)
  useEffect(() => { const f = () => tick((n) => n + 1); installSubs.add(f); return () => { installSubs.delete(f) } }, [])
  return { installed: standalone(), prompt: installEvent && (async () => { await installEvent?.prompt(); installEvent = null; tick((n) => n + 1) }) }
}

/* ---- notifications ---- */
export type PushState = 'unsupported' | 'needs_install' | 'denied' | 'off' | 'on'
export async function pushState(): Promise<PushState> {
  if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) return isIOS && !standalone() ? 'needs_install' : 'unsupported'
  if (Notification.permission === 'denied') return 'denied'
  const reg = await navigator.serviceWorker.getRegistration()
  return (await reg?.pushManager.getSubscription()) ? 'on' : 'off'
}
export async function enablePush(): Promise<PushState> {
  if ((await Notification.requestPermission()) !== 'granted') return Notification.permission === 'denied' ? 'denied' : 'off'
  const reg = await navigator.serviceWorker.ready
  const { key } = await api<{ key: string }>('/push/key')
  const raw = Uint8Array.from(atob(key.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(key.length / 4) * 4, '=')), (c) => c.charCodeAt(0))
  let sub: PushSubscription
  try { sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: raw }) }
  catch { throw new Error("This browser could not reach its notification service. Check the phone's connection and try again.") }
  await api('/push/subscribe', 'POST', sub.toJSON())
  return 'on'
}
export async function disablePush(): Promise<PushState> {
  const sub = await (await navigator.serviceWorker.getRegistration())?.pushManager.getSubscription()
  if (sub) { await api('/push/unsubscribe', 'POST', { endpoint: sub.endpoint }); await sub.unsubscribe() }
  return 'off'
}

/* ---- share and download ---- */
export const canShareFiles = () => {
  try { return !!navigator.canShare?.({ files: [new File(['x'], 'x.mp4', { type: 'video/mp4' })] }) } catch { return false }
}
export async function fetchVideo(url: string, name: string, size: number, onProgress: (p: number) => void, signal: AbortSignal): Promise<File> {
  const r = await fetch(url, { signal })
  if (!r.ok || !r.body) throw new Error('The video could not be fetched from your PC.')
  const total = Number(r.headers.get('content-length')) || size
  const reader = r.body.getReader()
  const parts: Uint8Array<ArrayBuffer>[] = []
  for (let got = 0; ;) {
    const { done, value } = await reader.read()
    if (done) break
    parts.push(value)
    got += value.length
    onProgress(Math.min(1, got / total))
  }
  return new File(parts, name, { type: 'video/mp4' })
}
