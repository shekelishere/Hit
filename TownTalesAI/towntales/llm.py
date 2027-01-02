"""Runs llama.cpp's server for the length of one story, then frees the GPU."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import time
from typing import Callable

import httpx

from . import config, engines, models


THINK = 1400  # tokens of reasoning before the engine makes the model answer


class LLM:
    def __init__(self, story_model: str, cancelled: Callable[[], bool] = lambda: False):
        f = models.BY_KEY[models.STORY_MODELS[story_model]["file"]]
        if not f.present():
            raise RuntimeError(f"{f.label} is not downloaded yet. Open Settings and choose Download models.")
        self.model, self.cancelled = f.path, cancelled
        self.proc: subprocess.Popen | None = None

    def __enter__(self) -> "LLM":
        exe = engines.require("llama")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.log = open(config.LOGS / "story-engine.log", "w", encoding="utf-8", errors="replace")
        cmd = [str(exe), "-m", str(self.model), "--host", "127.0.0.1", "--reasoning-budget", str(THINK), "--reasoning-budget-message", "\n\nI have thought enough. This is the story I will use.\n", "--port", str(self.port),
               "-c", "8192", "-np", "1", "-t", str(max(2, (os.cpu_count() or 4)))]
        self.proc = subprocess.Popen(cmd, stdout=self.log, stderr=subprocess.STDOUT, cwd=exe.parent, **config.popen_flags())
        deadline = time.time() + 300
        while time.time() < deadline:
            if self.cancelled():
                self.__exit__()
                raise InterruptedError
            if self.proc.poll() is not None:
                break
            try:
                if httpx.get(f"http://127.0.0.1:{self.port}/health", timeout=2, trust_env=False).status_code == 200:
                    return self
            except httpx.HTTPError:
                pass
            time.sleep(0.4)
        self.__exit__()
        raise RuntimeError(f"The story engine did not start. Details are in {config.LOGS / 'story-engine.log'}.")

    def __exit__(self, *_):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.log.close()

    def ask(self, system: str, user: str, schema: dict, seed: int, temperature: float = 0.9,
            max_tokens: int = 1800, on_text: Callable[[int], None] | None = None, think: bool = False) -> dict:
        """One JSON answer, constrained by grammar. on_text receives characters written so far.
        think lets the model reason first, up to THINK tokens, which is slower and much better at plots."""
        body = {
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": temperature, "top_p": 0.95, "min_p": 0.03, "seed": seed, "max_tokens": max_tokens + (THINK + 100 if think else 0),
            "chat_template_kwargs": {"enable_thinking": think}, "stream": True,
            "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}},
        }
        text, thought = "", 0
        with httpx.stream("POST", f"http://127.0.0.1:{self.port}/v1/chat/completions", json=body,
                          timeout=httpx.Timeout(30, read=600), trust_env=False) as r:
            if r.status_code != 200:
                raise RuntimeError(f"The story engine refused the request: {r.read().decode(errors='replace')[:300]}")
            for line in r.iter_lines():
                if self.cancelled():
                    raise InterruptedError
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue
                choice = json.loads(line[6:]).get("choices") or [{}]
                delta = choice[0].get("delta") or {}
                text += delta.get("content") or ""
                thought += len(delta.get("reasoning_content") or "")
                if on_text:
                    on_text(len(text) + thought // 4)
        if think and not text.strip().endswith("}"):  # it never stopped thinking
            return self.ask(system, user, schema, seed, temperature, max_tokens, on_text)
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise ValueError("The story engine's answer was cut off.") from e
