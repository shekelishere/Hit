import { useSyncExternalStore } from 'react'

const subs = new Set<() => void>()
const fire = () => subs.forEach((f) => f())
window.addEventListener('popstate', fire)
export function go(path: string, replace = false) {
  if (path === location.pathname) return
  history[replace ? 'replaceState' : 'pushState']({ inApp: true }, '', path)
  window.scrollTo(0, 0)
  fire()
}
export const back = (fallback: string) => (history.state?.inApp ? history.back() : go(fallback, true))
export const usePath = () => useSyncExternalStore((f) => (subs.add(f), () => subs.delete(f)), () => location.pathname)
/** Props for a real link that navigates without a reload. */
export const link = (path: string) => ({
  href: path,
  onClick: (e: React.MouseEvent) => { if (!e.metaKey && !e.ctrlKey && !e.shiftKey && e.button === 0) { e.preventDefault(); go(path) } },
})
