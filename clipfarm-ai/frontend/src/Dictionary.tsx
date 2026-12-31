import { Plus, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { api, type Entry } from './api'
import { Dialog, useAct } from './ui'

const NAME: Record<string, string> = { profanity: 'Profanity', rage: 'Rage', fail: 'Failure', argument: 'Argument', laugh: 'Laughter', trash_talk: 'Trash talk', prediction: 'Confident prediction', excuse: 'Excuse', surprise: 'Surprise', interruption: 'Interruption', hype: 'Impressive play', sarcasm: 'Sarcasm', chat_ref: 'Talking to chat', retry: 'Trying again' }
interface Hit { text: string; phrase: string; group: string; severity: number; conf: number }

export function Dictionary() {
  const act = useAct()
  const [rows, setRows] = useState<(Entry & { k: number })[] | null>(null)
  const [groups, setGroups] = useState<string[]>([])
  const [g, setG] = useState('profanity')
  const [q, setQ] = useState('')
  const [dirty, setDirty] = useState(false)
  const [test, setTest] = useState('')
  const [hits, setHits] = useState<Hit[]>([])
  const [reset, setReset] = useState(false)
  const take = (e: Entry[]) => { setRows(e.map((x, k) => ({ ...x, k }))); setDirty(false) }
  useEffect(() => { act(() => api<{ entries: Entry[]; groups: string[] }>('/lexicon')).then((r) => { if (r) { take(r.entries); setGroups(r.groups) } }) }, []) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (!test.trim()) { setHits([]); return } const t = setTimeout(() => api<{ hits: Hit[] }>('/lexicon/test', 'POST', { text: test }).then((r) => setHits(r.hits)).catch(() => {}), 200); return () => clearTimeout(t) }, [test, dirty])
  useEffect(() => { if (!dirty) return; const h = (e: BeforeUnloadEvent) => e.preventDefault(); addEventListener('beforeunload', h); return () => removeEventListener('beforeunload', h) }, [dirty])
  const edit = (k: number, p: Partial<Entry>) => { setRows((r) => r!.map((x) => (x.k === k ? { ...x, ...p } : x))); setDirty(true) }
  const view = useMemo(() => (rows ?? []).filter((r) => (q ? [r.phrase, ...r.variants].some((v) => v.includes(q)) : r.group === g)), [rows, g, q])
  const save = () => act(() => api<{ entries: Entry[] }>('/lexicon', 'PUT', { entries: rows!.filter((r) => r.phrase.trim()).map(({ k: _, ...r }) => r) }), 'Dictionary saved. Use “Find moments again” on a recording to apply it.').then((r) => r && take(r.entries))

  return (
    <div className="mx-auto max-w-6xl p-6 max-md:p-4">
      <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div className="max-w-2xl"><h2 className="text-lg font-semibold">Phrase dictionary</h2><p className="mt-1 text-soft">Stretched letters, final letters, small misspellings and glued words are matched automatically, so <bdi>פאקקקק</bdi> needs no entry of its own. Nothing is ever censored.</p></div>
        <div className="flex gap-2"><button className="btn" onClick={() => setReset(true)}>Restore defaults</button><button className="btn btn-go" disabled={!dirty} onClick={save}>Save dictionary</button></div>
      </div>
      <div className="panel mb-5 p-4">
        <label><span className="label">Try a sentence{dirty && ' (tests the saved dictionary)'}</span><input dir="auto" className="field" value={test} onChange={(e) => setTest(e.target.value)} placeholder="מה אתה עושהההה יא חתיכת חרא" /></label>
        {test.trim() && <p className="mt-2 text-[13px] text-soft">{hits.length ? hits.map((h, i) => <span key={i} className="mr-4 inline-block"><bdi className="text-go">{h.text}</bdi> {NAME[h.group]}, strength {h.severity}{h.severity < 1 && ' (ambiguous on its own)'}</span>) : 'Nothing matched.'}</p>}
      </div>
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <label className="w-56"><span className="label">Group</span><select className="field" value={g} disabled={!!q} onChange={(e) => setG(e.target.value)}>{groups.map((x) => <option key={x} value={x}>{NAME[x] ?? x}</option>)}</select></label>
        <label className="w-56"><span className="label">Search all groups</span><input dir="auto" className="field" value={q} onChange={(e) => setQ(e.target.value)} /></label>
        <button className="btn ml-auto" onClick={() => { setQ(''); setRows((r) => [{ phrase: '', group: g, severity: 3, variants: [], k: Date.now() }, ...(r ?? [])]); setDirty(true) }}><Plus size={16} />Add phrase</button>
      </div>
      <ul className="space-y-2">
        {view.map((r) => (
          <li key={r.k} className="panel grid grid-cols-[220px_150px_1fr_36px] items-end gap-3 p-3 max-lg:grid-cols-2">
            <label><span className="label">Phrase</span><input dir="auto" className="field" value={r.phrase} onChange={(e) => edit(r.k, { phrase: e.target.value })} /></label>
            <label><span className="label">Strength: {r.severity} of 5</span><input type="range" min={1} max={5} step={1} className="h-9 w-full accent-go" value={r.severity} onChange={(e) => edit(r.k, { severity: +e.target.value })} /></label>
            <label className="max-lg:col-span-2"><span className="label">Also matches, separated by commas</span><Variants value={r.variants} set={(v) => edit(r.k, { variants: v })} /></label>
            <button className="btn btn-icon" aria-label={`Delete ${r.phrase}`} title="Delete" onClick={() => { setRows((x) => x!.filter((y) => y.k !== r.k)); setDirty(true) }}><Trash2 size={16} /></button>
          </li>
        ))}
      </ul>
      {rows && !view.length && <p className="text-soft">{q ? `No phrase contains “${q}”.` : 'This group is empty. Add a phrase to start.'}</p>}
      {reset && <Dialog title="Restore the original dictionary?" onClose={() => setReset(false)}><p className="text-soft">Every phrase you added or changed is lost.</p><div className="mt-5 flex justify-end gap-2"><button className="btn" onClick={() => setReset(false)}>Keep my dictionary</button><button className="btn btn-stop" onClick={async () => { const r = await act(() => api<{ entries: Entry[] }>('/lexicon', 'DELETE'), 'Original dictionary restored.'); if (r) take(r.entries); setReset(false) }}>Restore defaults</button></div></Dialog>}
    </div>
  )
}

function Variants({ value, set }: { value: string[]; set: (v: string[]) => void }) {
  const [t, setT] = useState<string | null>(null)
  return <input dir="rtl" className="field" value={t ?? value.join(', ')} onChange={(e) => { setT(e.target.value); set(e.target.value.split(/[,،]/).map((x) => x.trim()).filter(Boolean)) }} onBlur={() => setT(null)} />
}
