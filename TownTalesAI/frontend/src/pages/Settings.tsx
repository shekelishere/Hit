import { useCallback, useEffect, useRef, useState } from 'react'
import { api, type Options, type Settings as S, type System, type Tailscale } from '../api'
import { deviceName, disablePush, enablePush, isIOS, pushState, useInstall, type PushState } from '../device'
import { attempt, set as setStore, toast, useStore } from '../store'
import { ago, Confirm, mb, Progress, Select, Field, Sheet, Switch } from '../ui'
import { LookAndSound } from './Project'

type Device = { id: string; name: string; created: number; last_seen: number }
type Pairing = { code: string; expires: number; url: string | null; qr: string | null; address: string | null; tailscale: Tailscale }

const TS: Record<Tailscale['state'], string> = {
  missing: 'Tailscale is not installed on this PC. Get it from tailscale.com/download, sign in, then come back here.',
  stopped: 'Tailscale is installed but not connected. Open it from the taskbar and sign in.',
  no_https: 'Tailscale is connected, but HTTPS is off for your network. In the Tailscale admin console open DNS, then turn on MagicDNS and HTTPS Certificates.',
  off: 'Tailscale is ready. Turn on phone access to reach this PC from your own devices.',
  on: 'Phones on your Tailscale network can reach this PC.',
}

function PairSheet({ onClose, devices }: { onClose: () => void; devices: number }) {
  const [p, setP] = useState<Pairing | null>(null)
  const [now, setNow] = useState(Date.now() / 1000)
  const first = useRef(devices)
  const make = useCallback(() => attempt(async () => setP(await api<Pairing>('/pair/start', 'POST'))), [])
  useEffect(() => { make(); const t = setInterval(() => setNow(Date.now() / 1000), 1000); return () => clearInterval(t) }, [make])
  useEffect(() => { if (devices > first.current) { toast('Phone paired'); onClose() } }, [devices])
  const left = p ? Math.max(0, Math.round(p.expires - now)) : 0
  return (
    <Sheet title="Pair a phone" onClose={onClose}>
      {!p ? <p>Making a code.</p> : <div className="pairing">
        {p.qr ? <><div className="qr" role="img" aria-label="Pairing QR code" dangerouslySetInnerHTML={{ __html: p.qr }} /><p>Connect the phone to Tailscale with the same account, then scan this with its camera.</p></> : <p className="bad">{TS[p.tailscale.state]}</p>}
        <p>Or open <b>{p.url ? p.url.split('/pair')[0] : p.address ?? 'the address above'}</b> and type</p>
        <p className="big-code">{p.code.slice(0, 4)} {p.code.slice(4)}</p>
        {left ? <p className="hint">Works once, for {Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')} more.</p> : <button className="btn" onClick={make}>Show a new code</button>}
      </div>}
    </Sheet>
  )
}

export default function Settings() {
  const [s, setS] = useState<S | null>(null)
  const [sys, setSys] = useState<System | null>(null)
  const [dev, setDev] = useState<{ devices: Device[]; current: string } | null>(null)
  const [pair, setPair] = useState(false)
  const [drop, setDrop] = useState<Device | null>(null)
  const [push, setPush] = useState<PushState | null>(null)
  const [busy, setBusy] = useState('')
  const [approve, setApprove] = useState<string | null>(null)
  const local = useStore((x) => x.session?.local)
  const online = useStore((x) => x.online)
  const dl = useStore((x) => Object.values(x.jobs).filter((j) => j.type === 'models').sort((a, b) => b.created - a.created)[0])
  const install = useInstall()
  const load = useCallback(() => attempt(async () => {
    const [a, b, c] = await Promise.all([api<S>('/settings'), api<System>('/system'), api<{ devices: Device[]; current: string }>('/devices')])
    setS(a); setSys(b); setDev(c)
  }), [])
  useEffect(() => { load(); pushState().then(setPush) }, [load, online, dl?.status])
  useEffect(() => { if (!pair) return; const t = setInterval(() => api<{ devices: Device[]; current: string }>('/devices').then(setDev, () => {}), 2000); return () => clearInterval(t) }, [pair])

  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  const pending = useRef<Partial<S['values']>>({})
  const change = (x: Partial<S['values']>) => {
    setS((c) => c && { ...c, values: { ...c.values, ...x } })
    Object.assign(pending.current, x)
    clearTimeout(timer.current)
    timer.current = setTimeout(() => { const body = pending.current; pending.current = {}; attempt(() => api('/settings', 'PATCH', body)).then((r) => { if (!r) load() }) }, 500)
  }
  const act = async (name: string, f: () => Promise<unknown>) => { setBusy(name); await attempt(f); setBusy('') }
  const ts = sys?.tailscale
  const toggleTs = (on: boolean) => act('ts', async () => {
    const r = await api<Tailscale>(`/tailscale/${on ? 'enable' : 'disable'}`, 'POST')
    setSys((c) => c && { ...c, tailscale: r })
    setApprove(r.approve_url ?? null)
    if (on && r.state !== 'on' && !r.approve_url) toast(r.detail || TS[r.state], true)
  })
  const downloading = dl && (dl.status === 'running' || dl.status === 'queued')
  if (!s || !sys) return <div className="page"><div className="frame loading solo" /></div>

  return (
    <div className="page settings">
      <section className="panel" id="phone">
        <h2>{local ? 'Phone access' : 'This device'}</h2>
        {local ? <>
          <p>{TS[ts!.state]}{ts!.state === 'on' && <> Address: <b className="wrap">{ts!.url}</b></>}</p>
          {approve && <p>Tailscale needs one approval from you. <a href={approve} target="_blank" rel="noreferrer">Approve it in the admin console</a>, then turn phone access on again.</p>}
          <div className="actions">
            {ts!.state === 'on' ? <><button className="btn primary" onClick={() => setPair(true)}>Pair a phone</button><button className="btn" disabled={!!busy} onClick={() => toggleTs(false)}>Turn off phone access</button></>
              : ts!.state === 'off' ? <button className="btn primary" disabled={!!busy} onClick={() => toggleTs(true)}>{busy === 'ts' ? 'Turning on' : 'Turn on phone access'}</button>
                : <button className="btn" onClick={load}>Check again</button>}
          </div>
        </> : <p>Paired as <b>{dev?.devices.find((d) => d.id === dev.current)?.name ?? deviceName()}</b>. Connected to your PC over Tailscale.</p>}
        {!local && !install.installed && (install.prompt ? <button className="btn" onClick={install.prompt}>Add to home screen</button>
          : <p className="hint">{isIOS ? 'To get the app icon, tap Share in Safari, then Add to Home Screen. Open it from there and pair it with a new code.' : 'To get the app icon, open the browser menu and choose Install app or Add to Home screen.'}</p>)}
        {push && push !== 'unsupported' && <>
          <Switch label="Notify me when a video is ready" hint={push === 'denied' ? 'Notifications are blocked. Allow them for this app in your device settings.' : push === 'needs_install' ? 'On iPhone this works after adding the app to the home screen.' : undefined}
            checked={push === 'on'} disabled={push === 'denied' || push === 'needs_install' || !!busy} onChange={(on) => act('push', async () => setPush(await (on ? enablePush() : disablePush())))} />
          {push === 'on' && <button className="quiet" onClick={() => act('test', async () => { const r = await api<{ sent: number }>('/push/test', 'POST'); toast(r.sent ? 'Test sent' : 'The test did not go through. Turn notifications off and on again.', !r.sent) })}>Send a test</button>}
        </>}
        {push === 'unsupported' && <p className="hint">This browser does not support notifications.</p>}
        {dev && dev.devices.length > 0 && local && <ul className="devices">{dev.devices.map((d) => <li key={d.id}><div><b>{d.name}</b><small>Last seen {ago(d.last_seen)}</small></div><button className="btn small" onClick={() => setDrop(d)}>Remove</button></li>)}</ul>}
        {!local && <button className="quiet danger" onClick={() => act('unpair', async () => { await api('/unpair', 'POST'); const x = await api<never>('/session'); setStore({ session: x }) })}>Unpair this device</button>}
      </section>

      <section className="panel">
        <h2>Models and disk</h2>
        <p>{mb(sys.free)} free on the PC. {sys.ready ? 'Everything needed is downloaded.' : sys.needed ? `${mb(sys.needed)} still to download.` : 'An engine is missing.'}</p>
        {downloading ? <><Progress job={dl} /><button className="btn small" onClick={() => attempt(() => api(`/jobs/${dl.id}/cancel`, 'POST'))}>Stop download</button></>
          : !sys.ready && <button className="btn primary" onClick={() => act('dl', () => api('/system/download', 'POST', {}))}>Download models</button>}
        {dl?.status === 'failed' && !sys.ready && <p className="bad">{dl.error}</p>}
        <Field label="Story writer">{(id) => <Select id={id} value={s.values.story_model} options={s.story_models.map((m) => [m.id, m.label + (m.ready ? '' : ', not downloaded')])}
          onChange={(v) => s.story_models.find((m) => m.id === v)?.ready ? change({ story_model: v }) : act('dl', async () => { await api('/system/download', 'POST', { story_model: v }); toast('Download added to the queue. It becomes the writer when it finishes.') })} />}</Field>
        <ul className="files">{[...sys.engines, ...sys.models].map((m) => <li key={m.label} className={m.ready ? 'ok' : ''}><span>{m.label}</span><small>{m.ready ? 'Ready' : 'Missing'}</small></li>)}</ul>
        <p className="hint">{sys.gpu ? `Pictures are drawn on ${sys.devices.find((d) => /vulkan/i.test(d))?.replace(/^\S+\s+/, '') || 'the graphics card'}.` : 'No usable graphics card was found, so pictures are drawn on the processor, which is slow. Update the AMD driver if this PC has a Radeon card.'}</p>
      </section>

      <section className="panel">
        <h2>Defaults for new stories</h2>
        <Switch label="Let me check each story before pictures are made" checked={s.values.review_story} onChange={(review_story) => change({ review_story })} />
        <LookAndSound o={s.values} settings={s} set={(x: Partial<Options>) => change(x)} />
      </section>
      <p className="hint">TownTales AI {sys.version}. Files are in <span className="wrap">{sys.data}</span></p>
      {pair && <PairSheet devices={dev?.devices.length ?? 0} onClose={() => setPair(false)} />}
      {drop && <Confirm title={`Remove ${drop.name}?`} body="It loses access right away. You can pair it again with a new code." action="Remove" onClose={() => setDrop(null)} onYes={() => act('drop', async () => { await api(`/devices/${drop.id}`, 'DELETE'); await load() })} />}
    </div>
  )
}
