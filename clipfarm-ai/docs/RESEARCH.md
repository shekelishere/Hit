# Research and components

Checked in December 2026.

## Kick

| Need | What exists | What ClipFarm does |
|---|---|---|
| Is the channel live? | Official API: token from `id.kick.com/oauth/token`, then `GET api.kick.com/public/v1/channels?slug=` | Uses it when keys are saved, otherwise asks Streamlink |
| Live video | The official API has no playback address | Streamlink's Kick plugin, stream copied without re-encoding. Its browser-based challenge solver is switched off on purpose |
| Past streams | No official endpoint | Reads the public video list and playback address that the website uses, then downloads with Streamlink. This can stop working if Kick changes its site |
| Chat | Official delivery is by webhook to a public server, which a home PC normally does not have | Chat log import. Optional experimental reader of the website's public feed, off by default |

## Components

| Part | Choice | Why |
|---|---|---|
| Hebrew speech | [ivrit.ai whisper-large-v3-turbo](https://huggingface.co/ivrit-ai/whisper-large-v3-turbo-ggml) on [whisper.cpp](https://github.com/ggml-org/whisper.cpp) | Trained for Hebrew. Vulkan works on AMD under Windows without CUDA or ROCm |
| Windows build | [lemonade-sdk/whisper.cpp-rocm v1.8.4](https://github.com/lemonade-sdk/whisper.cpp-rocm/releases/tag/v1.8.4), Vulkan zip | A ready Vulkan build. The installer checks its SHA-256 |
| Program | `whisper-server`, not `whisper-cli` | The Windows command line version reads arguments in the system code page, which breaks Hebrew prompts and Hebrew folder names |
| Loudness, shouting, laughter | numpy signal processing against a rolling 10-minute baseline | Light enough to run during a stream |
| Second opinion on sounds | [CED-tiny](https://huggingface.co/k2-fsa/sherpa-onnx-ced-tiny-audio-tagging-2024-04-19) with sherpa-onnx, 6 MB | Separates screams and laughter from gunshots and music. Runs on the processor |
| Telling voices apart | 3D-Speaker CAM++ with sherpa-onnx, 30 MB | Groups speech by voice, so a loud microphone is compared with its own normal level. Runs on the processor |
| Context | [Qwen3 4B](https://huggingface.co/Qwen/Qwen3-4B-GGUF) on [llama.cpp](https://github.com/ggml-org/llama.cpp), or any local OpenAI-style server | Fits 8 GB of graphics memory. Optional |
| Facecam | OpenCV face and smile cascades | No extra model. Reads candidate moments only |
| Video | FFmpeg | Lossless cutting and export |

Larger speech model: [whisper-large-v3-ggml](https://huggingface.co/ivrit-ai/whisper-large-v3-ggml) (3.1 GB). Put the `.bin` in `models` and choose it in Settings. It was not compared here.
