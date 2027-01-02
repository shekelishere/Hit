// A scene playing live in the app, drawn by the same code that renders the finished video.
import { useEffect, useRef, useState } from 'react'
import type { Script, Stage as StageT } from './stage'

export default function StageView({ script, label }: { script: Script; label: string }) {
  const host = useRef<HTMLDivElement>(null), stage = useRef<StageT | null>(null), key = useRef(''), latest = useRef(script)
  const [state, setState] = useState<'loading' | 'on' | 'failed'>('loading')
  latest.current = script
  useEffect(() => {
    let gone = false, raf = 0, began = performance.now(), last = 0
    const calm = matchMedia('(prefers-reduced-motion: reduce)').matches
    const run = async () => {
      const [{ Stage }] = await Promise.all([import('./stage'), import('@fontsource/nunito/latin-900.css')])
      await document.fonts.load('900 60px "Nunito"')
      const tick = (now: number) => {
        if (gone) return
        raf = requestAnimationFrame(tick)
        if (now - last < 30 || document.hidden || !host.current) return // a preview does not need more than 30 pictures a second
        last = now
        const k = JSON.stringify(latest.current)
        try {
          if (k !== key.current) { stage.current?.dispose(); stage.current = new Stage(latest.current, 360, 640, 'draft'); key.current = k; began = now; host.current.replaceChildren(stage.current.canvas); setState('on') }
          const end = latest.current.shots[0].end
          stage.current!.frame(calm ? Math.min(0.9, end * 0.7) : ((now - began) / 1000) % end)
        } catch { gone = true; setState('failed') }
      }
      raf = requestAnimationFrame(tick)
    }
    run().catch(() => setState('failed'))
    return () => { gone = true; cancelAnimationFrame(raf); stage.current?.dispose(); stage.current = null; key.current = '' }
  }, [])
  return <div className="stage-view" role="img" aria-label={label}><div ref={host} />{state !== 'on' && <p>{state === 'loading' ? 'Setting the stage' : 'This device cannot show the live preview. The video is not affected.'}</p>}</div>
}
