// The page the render engine opens. It asks for a script, draws every frame, and hands the pictures back in order.
import '@fontsource/nunito/latin-900.css'
import { Stage, type Script } from './stage'

const q = new URLSearchParams(location.search), base = `/render/${q.get('key')}`
type Job = { script: Script; width: number; height: number; fps: number; quality: 'draft' | 'high' | 'max'; stills: { name: string; time: number }[]; from: number; to: number; step: number }

async function run() {
  await document.fonts.load('900 100px "Nunito"', 'Aa1!?')
  const job: Job = await (await fetch(`${base}/job?lane=${q.get('lane') ?? 0}`)).json()
  const stage = new Stage(job.script, job.width, job.height, job.quality)
  const gl = stage.renderer.getContext(), info = gl.getExtension('WEBGL_debug_renderer_info')
  const send = async (path: string, body: BodyInit) => { const r = await fetch(base + path, { method: 'POST', body }); if (!r.ok) throw new Error(`The renderer refused ${path}: ${r.status}`); return r }
  await send('/hello', String(info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : 'unknown'))
  const shot = (type = 'image/jpeg', k = 0.95) => new Promise<Blob>((ok, no) => stage.canvas.toBlob((b) => b ? ok(b) : no(new Error('The picture could not be read back.')), type, k))
  for (const s of job.stills) { stage.frame(s.time, { text: false }); await send(`/still?name=${s.name}`, await shot()) }
  const waiting: Promise<unknown>[] = []
  for (let i = job.from; i < job.to; i += job.step) {
    stage.frame(i / job.fps)
    const p = shot().then((b) => send(`/frame?n=${i}`, b)); waiting.push(p)
    if (waiting.length > 3) await waiting.shift()
  }
  await Promise.all(waiting)
  await send('/done', 'ok')
}
run().catch((e) => fetch(`${base}/error`, { method: 'POST', body: String(e?.stack ?? e) }))
