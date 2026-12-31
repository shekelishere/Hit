import { useEffect, useState, type ReactNode } from 'react'
import { api, size, type Engines, type Learning, type Settings } from './api'
import { Dialog, Switch, useAct } from './ui'

const WEIGHTS: [string, string][] = [['emotion', 'Emotional intensity'], ['profanity', 'Profanity'], ['humor', 'Humor and buildup'], ['unexpected', 'Unexpectedness'], ['chat', 'Chat reaction'], ['visible', 'Facecam'], ['gameplay', 'Gameplay']]

export function SettingsPage({ engines, reload }: { engines: Engines | null; reload: () => void }) {
  const act = useAct()
  const [s, setS] = useState<Settings | null>(null)
  const [saved, setSaved] = useState<Settings | null>(null)
  const [learn, setLearn] = useState<Learning | null>(null)
  const [ask, setAsk] = useState(false)
  useEffect(() => { act(() => api<Settings>('/settings')).then((r) => { if (r) { setS(r); setSaved(r) } }); api<Learning>('/learning').then(setLearn).catch(() => {}) }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const dirty = !!s && JSON.stringify(s) !== JSON.stringify(saved)
  useEffect(() => { if (!dirty) return; const h = (e: BeforeUnloadEvent) => e.preventDefault(); addEventListener('beforeunload', h); return () => removeEventListener('beforeunload', h) }, [dirty])
  if (!s) return null
  const set = (p: Settings) => setS({ ...s, ...p })
  const save = async (extra: Settings = {}) => { const r = await act(() => api<Settings>('/settings', 'PUT', { ...s, ...extra }), 'Settings saved.'); if (r) { setS(r); setSaved(r); reload() } }
  const text = (k: string, label: string, hint?: string, type = 'text', ph = '') => <F label={label} hint={hint}><input className="field" type={type} placeholder={ph} autoComplete="off" value={s[k]} onChange={(e) => set({ [k]: e.target.value })} /></F>
  const num = (k: string, label: string, hint?: string, step = 1) => <F label={label} hint={hint}><input className="field num" type="number" step={step} value={s[k]} onChange={(e) => set({ [k]: e.target.value === '' ? '' : +e.target.value })} /></F>
  const pick = (k: string, label: string, o: [string, string][], hint?: string) => <F label={label} hint={hint}><select className="field" value={s[k]} onChange={(e) => set({ [k]: e.target.value })}>{o.map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select></F>
  const dir = (k: string, label: string, hint: string) => <F label={label} hint={hint}><span className="flex gap-2"><input className="field" value={s[k]} onChange={(e) => set({ [k]: e.target.value })} placeholder={k === 'recordings_dir' ? s.recordings_path : k === 'exports_dir' ? s.exports_path : 'Off'} />{engines?.can_browse && <button className="btn" onClick={async () => { const r = await act(() => api<{ path: string }>('/pick', 'POST', { kind: 'folder' })); if (r?.path) set({ [k]: r.path }) }}>Browse</button>}</span></F>
  const total = WEIGHTS.reduce((a, [k]) => a + (+s.weights[k] || 0), 0) || 1

  return (
    <div className="mx-auto max-w-4xl p-6 pb-28 max-md:p-4">
      <Sec title="Channel">
        {text('channel', 'Kick channel')}
        {num('poll_seconds', 'Check every (seconds)')}
        <Wide><Switch on={s.monitor_enabled} set={(v) => set({ monitor_enabled: v })} label="Watch the channel" hint="Checks whether it is live while ClipFarm is open." />
          <Switch on={s.auto_record} disabled={!s.monitor_enabled} set={(v) => set({ auto_record: v })} label="Record automatically when it goes live" hint="Needs “Watch the channel”." /></Wide>
        {text('kick_client_id', 'Kick API client ID (optional)', 'Free keys from kick.com, Settings, Developer. They give reliable live status through the official API.')}
        <F label="Kick API client secret" hint={s.has_kick_secret ? 'Saved on this PC. Leave empty to keep it.' : 'Stored only on this PC.'}><input className="field" type="password" autoComplete="new-password" value={s.kick_client_secret} onChange={(e) => set({ kick_client_secret: e.target.value })} />{s.has_kick_secret && <button className="mt-1 text-[13px] text-stop hover:underline" onClick={() => save({ clear_kick_keys: true })}>Remove saved keys</button>}</F>
        <Wide>{text('stream_url', 'Stream address (optional)', 'Records from this address in place of the Kick page. Any stream you may access that Streamlink supports, such as an .m3u8 address or a simulcast.', 'text', 'https://')}</Wide>
      </Sec>
      <Sec title="Storage">
        {dir('recordings_dir', 'Recordings folder', 'Streams are saved here in their original quality.')}
        {dir('exports_dir', 'Output folder', 'Exported MP4 clips go here.')}
        {dir('watch_dir', 'Watch folder', 'Videos that appear here are imported automatically. Point OBS at it.')}
        {num('min_free_gb', 'Stop recording below (GB free)')}
        {text('quality', 'Recording quality', 'best, or for example 1080p60 or 720p60.')}
        {num('segment_seconds', 'File length while recording (seconds)', 'Short files limit what a power cut can damage.')}
      </Sec>
      <Sec title="Hebrew transcription" note={engines && (engines.speech.ready ? `Ready: ${engines.speech.model} on the ${engines.speech.gpu ? 'graphics card' : 'processor'}.` : engines.speech.reason)}>
        {pick('asr_engine', 'Engine', [['auto', 'Automatic'], ['whisper.cpp', 'whisper.cpp program'], ['python', 'Processor only'], ['off', 'Off']])}
        {pick('whisper_model', 'Model', [['', 'Automatic (best installed)'], ...(engines?.speech_models.map((m) => [m.path, `${m.name} (${size(m.size)})`] as [string, string]) ?? [])])}
        {pick('asr_scope', 'Transcribe', [['auto', 'Automatic'], ['full', 'Whole stream'], ['smart', 'Only around loud moments']], 'Automatic uses the whole stream on a graphics card, and loud moments only for long videos on the processor.')}
        {pick('language', 'Language', [['he', 'Hebrew (with English words)'], ['en', 'English'], ['auto', 'Detect']])}
        {num('asr_threads', 'Processor threads')}
        <Wide>{text('asr_prompt', 'Spelling examples for slang', 'Helps the model write swearing and slang as spoken. Add names or phrases the streamer uses often. Empty turns it off.')}</Wide>
        <F label="Audio track to analyse" hint="If OBS records your microphone on its own track, choose it to exclude the game and teammates."><select className="field" value={s.audio_track} onChange={(e) => set({ audio_track: +e.target.value })}>{[0, 1, 2, 3, 4, 5].map((i) => <option key={i} value={i}>Track {i + 1}</option>)}</select></F>
      </Sec>
      <Sec title="Local language model" note={engines && (engines.language.ready ? 'Ready.' : engines.language.reason)}>
        {pick('llm_mode', 'Context judging', [['off', 'Off'], ['builtin', 'Built in (llama.cpp)'], ['server', 'An AI app already running on this PC']], 'Improves humor scores and Hebrew titles. Loaded only after transcription is finished.')}
        {num('llm_max_clips', 'Moments to judge per recording')}
        {s.llm_mode === 'builtin' && <Wide>{pick('llm_model', 'Model', [['', 'First installed'], ...(engines?.language_models.map((m) => [m.path, `${m.name} (${size(m.size)})`] as [string, string]) ?? [])])}</Wide>}
        {s.llm_mode === 'server' && <>{text('llm_url', 'Address', 'OpenAI-style address on this PC. Ollama uses http://127.0.0.1:11434/v1, LM Studio http://127.0.0.1:1234/v1.')}{text('llm_server_model', 'Model name', 'Empty uses the first one it lists.')}</>}
      </Sec>
      <Sec title="Clips">
        {num('pre_seconds', 'Seconds before the reaction')}{num('post_seconds', 'Seconds after the reaction')}
        {num('min_clip', 'Shortest clip (seconds)')}{num('max_clip', 'Longest clip (seconds)', 'Up to 120.')}
        {num('hidden_below', 'Hide scores below')}
        {pick('export_mode', 'Default export', [['copy', 'Original (no re-encoding)'], ['precise', 'Frame-exact (re-encoded)']], 'Original quality starts on the nearest earlier keyframe, usually up to 2 seconds early.')}
        <Wide><fieldset><legend className="mb-2">Score weights</legend><div className="grid gap-x-8 gap-y-2 md:grid-cols-2">{WEIGHTS.map(([k, n]) => <label key={k} className="grid grid-cols-[150px_1fr_40px] items-center gap-3 text-soft">{n}<input type="range" min={0} max={50} className="accent-go" value={s.weights[k]} onChange={(e) => set({ weights: { ...s.weights, [k]: +e.target.value } })} /><span className="num text-right">{Math.round((100 * s.weights[k]) / total)}%</span></label>)}</div></fieldset></Wide>
      </Sec>
      <Sec title="Extra signals">
        <Wide>
          <Switch on={s.audio_tagger} set={(v) => set({ audio_tagger: v })} label="Double-check sounds with a small neural model" hint={engines?.tagger ? 'Installed. Tells screams and laughter from gunshots and music.' : 'Not installed. Install.bat can download it.'} />
          <Switch on={s.facecam_enabled} set={(v) => set({ facecam_enabled: v })} label="Read the facecam" hint="Looks for sudden movement, smiles, and a hidden or missing face around each moment. Slower." />
          {s.facecam_enabled && <div className="mt-2 ml-12"><Switch on={s.facecam_auto} set={(v) => set({ facecam_auto: v })} label="Find the facecam automatically" />
            {!s.facecam_auto && <div className="mt-2 grid max-w-md grid-cols-4 gap-2">{([['x', 'Left'], ['y', 'Top'], ['w', 'Width'], ['h', 'Height']] as const).map(([k, n]) => <label key={k}><span className="label">{n} %</span><input type="number" min={0} max={100} className="field num" value={Math.round(s.facecam_region[k] * 100)} onChange={(e) => set({ facecam_region: { ...s.facecam_region, [k]: +e.target.value / 100 } })} /></label>)}</div>}</div>}
          <Switch on={s.chat_live} set={(v) => set({ chat_live: v })} label="Save live chat while recording (experimental)" hint="Reads the public feed the Kick website uses. Kick does not document it, so it may stop working." />
          {s.chat_live && <div className="mt-2 ml-12 max-w-xs">{text('kick_chatroom_id', 'Chatroom ID', 'The number in the “chatroom” part of the channel data.')}</div>}
        </Wide>
      </Sec>
      <Sec title="Performance">
        <Wide><Switch on={s.auto_process} set={(v) => set({ auto_process: v })} label="Find moments as soon as a recording is added" />
          <Switch on={s.pause_while_recording} set={(v) => set({ pause_while_recording: v })} label="Hold heavy processing while a stream is being recorded" /></Wide>
        {num('min_free_ram_gb', 'Memory to keep free before loading a model (GB)', 'If other AI apps are using the memory, ClipFarm waits.', 0.5)}
      </Sec>
      <Sec title="Your taste">
        <Wide>
          {learn && <p className="text-soft">{learn.ratings === 0 ? 'No ratings yet. Rate clips in Review and scores will shift toward what you like.' : `${learn.ratings} ratings. ${learn.active ? `Scores move by up to ${learn.max_shift} points.` : 'Three are needed before scores change.'}`}{learn.likes.length > 0 && ` You prefer ${learn.likes.join(', ')}.`}{learn.dislikes.length > 0 && ` You tend to skip ${learn.dislikes.join(', ')}.`}</p>}
          <button className="btn mt-3" disabled={!learn?.ratings} onClick={() => setAsk(true)}>Reset ratings</button>
        </Wide>
      </Sec>
      {dirty && <div className="fixed inset-x-0 bottom-0 z-30 border-t border-edge bg-panel px-6 py-3 max-md:bottom-19"><div className="mx-auto flex max-w-4xl items-center justify-end gap-2"><span className="mr-auto text-soft">Unsaved changes</span><button className="btn" onClick={() => setS(saved)}>Discard</button><button className="btn btn-go" onClick={() => save()}>Save settings</button></div></div>}
      {ask && <Dialog title="Reset your ratings?" onClose={() => setAsk(false)}><p className="text-soft">All ratings are erased and scores return to their original values. Favorites and approvals stay.</p><div className="mt-5 flex justify-end gap-2"><button className="btn" onClick={() => setAsk(false)}>Keep ratings</button><button className="btn btn-stop" onClick={async () => { const r = await act(() => api<Learning>('/learning', 'DELETE'), 'Ratings reset.'); if (r) setLearn(r); setAsk(false) }}>Reset ratings</button></div></Dialog>}
    </div>
  )
}

function Sec({ title, note, children }: { title: string; note?: ReactNode; children: ReactNode }) {
  return <section className="border-b border-line py-7 first:pt-0"><h2 className="text-lg font-semibold">{title}</h2>{note && <p className="mt-1 text-soft">{note}</p>}<div className="mt-4 grid gap-x-6 gap-y-4 md:grid-cols-2">{children}</div></section>
}
function F({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return <div><label><span className="label">{label}</span>{children}</label>{hint && <p className="mt-1 text-[13px] text-dim">{hint}</p>}</div>
}
function Wide({ children }: { children: ReactNode }) { return <div className="md:col-span-2">{children}</div> }
