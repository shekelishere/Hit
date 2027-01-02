"""Checks an installation by using each part for real. Run: python -m towntales.doctor"""
from __future__ import annotations

import sys

from . import config, db, engines, models, render, tailscale


def main() -> int:
    db.init()
    bad = 0

    def line(ok: bool | None, text: str) -> None:
        print(f"  [{'ok' if ok else '--' if ok is None else 'XX'}] {text}")

    for f in models.missing(db.get_settings()["story_model"]):
        bad += 1
        line(False, f"{f.label} is not downloaded")
    for name in engines.needed():
        spec = engines.ENGINES[name]
        found = engines.find(name)
        bad += not found
        line(bool(found), spec["label"])
    gpu = engines.has_gpu()
    line(True if gpu else None, f"Graphics: {'; '.join(engines.gpu_devices()) or 'none'}" + ("" if gpu else
         " (stories would be written on the processor, which is slow. Update the AMD driver)"))
    try:
        render.ffmpeg()
        line(True, "Video encoder: " + ("AMD hardware (AMF)" if render.amf_works() else "processor (x264)"))
    except Exception as e:
        bad += 1
        line(False, f"Video encoder: {e}")
    try:
        from . import stage
        gpu_name = stage.test()
        line("swiftshader" not in gpu_name.lower() or None, f"3D stage: {gpu_name}")
    except Exception as e:
        bad += 1
        line(False, f"3D stage: {e}")
    try:
        from . import tts
        audio, words = tts.synthesize("In this town, everything works.", "onyx_deep", 0.92, -1)
        line(len(words) == 5, f"Narrator: spoke {len(audio) / tts.RATE:.1f} seconds")
    except Exception as e:
        bad += 1
        line(False, f"Narrator: {e}")
    st = tailscale.status()["state"]
    line(True if st == "on" else None, {"missing": "Phone access: Tailscale is not installed (optional)", "stopped": "Phone access: Tailscale is not connected",
         "no_https": "Phone access: HTTPS certificates are off in Tailscale", "off": "Phone access: turn it on in Settings", "on": "Phone access is on"}[st])
    line(config.FRONTEND.joinpath("index.html").exists(), "Web app files")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
