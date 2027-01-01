import { useEffect, useState } from 'react'
import { api } from '../api'
import { deviceName, isIOS, standalone } from '../device'
import { go } from '../router'
import { boot, toast } from '../store'
import { Field } from '../ui'

export default function Pair() {
  const [code, setCode] = useState(() => (location.pathname === '/pair' ? decodeURIComponent(location.hash.slice(1)) : ''))
  const [name, setName] = useState(deviceName)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => { if (location.hash) history.replaceState(null, '', '/pair') }, []) // keep the code out of history
  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (code.replace(/[^A-Za-z0-9]/g, '').length !== 8) { setError('The code has 8 letters and numbers.'); return }
    setBusy(true)
    setError('')
    try { await api('/pair/claim', 'POST', { code, name }); toast('This device is paired'); go('/', true); await boot() }
    catch (err) { setError((err as Error).message) }
    setBusy(false)
  }
  return (
    <main className="pair">
      <img src="/icon.svg" alt="" width="72" height="72" />
      <h1>Pair with your PC</h1>
      <p>On the PC, open TownTales AI, go to Settings and choose Pair a phone. Type the code shown there.</p>
      <form onSubmit={submit} noValidate>
        <Field label="Pairing code" error={error}>{(id) => <input id={id} className="code" value={code} onChange={(e) => { setCode(e.target.value.toUpperCase()); setError('') }} autoCapitalize="characters" autoComplete="one-time-code" autoCorrect="off" spellCheck={false} maxLength={10} aria-invalid={!!error} />}</Field>
        <Field label="Name for this device" hint="Shown on the PC, so you can remove it later.">{(id) => <input id={id} value={name} maxLength={60} onChange={(e) => setName(e.target.value)} />}</Field>
        <button className="btn primary big" disabled={busy}>{busy ? 'Pairing' : 'Pair this device'}</button>
      </form>
      {isIOS && !standalone() && <p className="hint">Want the home-screen app? Tap Share, then Add to Home Screen first, and enter the code in the app. On iPhone the app and Safari are paired separately.</p>}
    </main>
  )
}
