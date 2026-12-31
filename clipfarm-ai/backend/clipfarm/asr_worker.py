"""Child process for the CPU backend: python -m clipfarm.asr_worker MODEL WAV LANG THREADS OUT [PROMPT]"""
import json
import sys
import wave

import numpy as np


def main() -> None:
    model, wav, lang, threads, out, *rest = sys.argv[1:]
    from pywhispercpp.model import Model
    with wave.open(wav) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
    m = Model(model, n_threads=int(threads), print_progress=False, print_realtime=False)
    kw = {"language": "" if lang == "auto" else lang, "n_threads": int(threads), "suppress_nst": True}
    if rest and rest[0]:
        kw.update(initial_prompt=rest[0], n_max_text_ctx=128)
    else:
        kw["n_max_text_ctx"] = 0
    segs = m.transcribe(x, extract_probability=True, **kw)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"transcription": [{"text": s.text, "offsets": {"from": int(s.t0 * 10), "to": int(s.t1 * 10)}, "tokens": [],
                                      "prob": None if s.probability != s.probability else float(s.probability)} for s in segs]}, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
