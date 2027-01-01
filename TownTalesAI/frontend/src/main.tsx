import { createRoot } from 'react-dom/client'
import { ChevronLeft, House, Library as LibraryIcon, ListVideo, Plus, Settings2 } from 'lucide-react'
import { Component, lazy, Suspense, useEffect, type ReactNode } from 'react'
import '@fontsource-variable/overpass/wght.css'
import './styles.css'
import { useDesktop, watchKeyboard } from './device'
import Create from './pages/Create'
import { Home, Library, Queue } from './pages/Lists'
import Pair from './pages/Pair'
import { back, go, link, usePath } from './router'
import { activeJobs, boot, useStore } from './store'

const Project = lazy(() => import('./pages/Project'))
const Settings = lazy(() => import('./pages/Settings'))

const NAV = [['/', 'Home', House], ['/create', 'Create', Plus], ['/queue', 'Queue', ListVideo], ['/library', 'Library', LibraryIcon], ['/settings', 'Settings', Settings2]] as const

function Nav({ path, className }: { path: string; className: string }) {
  const n = useStore((s) => activeJobs(s.jobs).length)
  return (
    <nav className={className} aria-label="Main">
      {NAV.map(([to, label, Icon]) => {
        const here = to === '/' ? path === '/' : path.startsWith(to) || (to === '/library' && path.startsWith('/project'))
        return <a key={to} {...link(to)} aria-current={here ? 'page' : undefined}><span><Icon />{to === '/queue' && n > 0 && <em aria-label={`${n} in the queue`}>{n}</em>}</span>{label}</a>
      })}
    </nav>
  )
}

class Guard extends Component<{ children: ReactNode }, { bad: boolean }> {
  state = { bad: false }
  static getDerivedStateFromError() { return { bad: true } }
  render() { return this.state.bad ? <div className="page"><div className="empty"><h2>This screen broke</h2><p>Your stories are safe on the PC.</p><button className="btn primary" onClick={() => location.reload()}>Reload</button></div></div> : this.props.children }
}

function App() {
  const path = usePath()
  const desktop = useDesktop()
  const { session, online, offlineReason, toast } = useStore((s) => s)
  useEffect(() => { if (session?.paired && path === '/pair') go('/', true) }, [session, path])
  const note = toast && <div className={`toast ${toast.bad ? 'is-bad' : ''}`} role={toast.bad ? 'alert' : 'status'} key={toast.id}>{toast.text}</div>
  if (!session) return <main className="pair"><img src="/icon.svg" alt="" width="72" height="72" />{!online && <><h1>Looking for your PC</h1><p>{offlineReason} Check that the PC is on, TownTales AI is running and Tailscale is connected on both. This screen keeps trying.</p></>}</main>
  if (!session.paired) return <>{<Pair />}{note}</>

  const pid = path.match(/^\/project\/([a-f0-9]{12})$/)?.[1]
  const page = pid ? <Project key={pid} pid={pid} /> : path === '/create' ? <Create /> : path === '/queue' ? <Queue /> : path === '/library' ? <Library /> : path === '/settings' ? <Settings /> : <Home />
  const name = NAV.find(([to]) => to === path)?.[1]
  const banner = !online && <div className="offline" role="status">{offlineReason} Work on the PC carries on. Reconnecting.</div>
  const body = <Guard key={path}><Suspense fallback={null}>{page}</Suspense></Guard>
  if (desktop) return (
    <div className="desk">
      <div className="side"><a className="brand" {...link('/')}><img src="/icon.svg" alt="" width="34" height="34" />TownTales AI</a><Nav path={path} className="side-nav" /></div>
      <main>{banner}{!pid && name !== 'Home' && <h1 className="page-title">{name}</h1>}{body}</main>{note}
    </div>
  )
  return (
    <div className="phone">
      {pid ? <header className="top"><button className="icon" aria-label="Back" onClick={() => back('/library')}><ChevronLeft /></button></header> : <header className="top"><h1>{name === 'Home' || !name ? 'TownTales AI' : name}</h1></header>}
      <main>{banner}{body}</main>{note}<Nav path={path} className="tabs" />
    </div>
  )
}

watchKeyboard()
boot()
createRoot(document.getElementById('root')!).render(<App />)
if ('serviceWorker' in navigator && import.meta.env.PROD) {
  navigator.serviceWorker.register('/sw.js').catch(() => {})
  navigator.serviceWorker.addEventListener('message', (e) => { if (e.data?.type === 'open') go(new URL(e.data.url).pathname) })
}
