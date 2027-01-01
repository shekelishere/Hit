# ClipFarm AI

Finds the rage, swearing, laughter, arguments and instant-karma moments in Hebrew Kick streams and exports clean MP4 clips for you to edit. Everything runs on your own PC. There are no paid services, no accounts and no uploads.

Clips keep the original picture and sound. ClipFarm never adds subtitles, watermarks, cropping, music or censorship, never publishes anything, and never deletes a recording unless you confirm it.

## Install (Windows 10 or 11)

1. Put the `clipfarm-ai` folder on the drive where you have space, for example `D:\clipfarm-ai`.
2. Double-click **Install.bat**. It downloads about 2 GB: Python packages, FFmpeg, a speech engine for AMD graphics and the ivrit.ai Hebrew model. If it is interrupted, run it again and it continues.
3. It offers a language model (2.5 GB more). You can say no and add it later by running Install.bat again.
4. Open **ClipFarm AI** on the desktop, or double-click **Start ClipFarm.bat**. The dashboard opens at <http://127.0.0.1:8787>.

To check an installation, run `Install.bat` again; it finishes with a list of what works and what is missing. Scores, clips and settings are in the `data` folder. Update by replacing the other files and keeping `data`, `models` and `tools`.

## Use

**Start with a video you already have.** Recordings → Import, choose an MP4, MKV, MOV, TS or FLV file. ClipFarm reads the original in place and does not copy it. When processing finishes, the clips appear in Review.

**Review.** Click a clip to play it. Drag the ends of the waveform, or press `I` and `O` at the playhead, to change the cut.

| Key | Action | Key | Action |
|---|---|---|---|
| Space | Play or pause | A / X | Approve / reject |
| ↑ ↓ | Previous or next clip | F | Favorite |
| I / O | Set in or out point | E | Export |
| 1–6 | Rate: Perfect, Funny, Usable, Boring, False positive, Duplicate | | |

Ratings shift later scores by up to 15 points once there are three of them. Reset them in Settings → Your taste.

**Export quality.** *Original* copies the video without re-encoding, so it starts on the nearest earlier keyframe, often up to 2 seconds early. *Frame-exact* re-encodes and starts exactly where you cut.

**Record a live stream.** Settings → Channel: turn on *Watch the channel* and, if you like, *Record automatically*. Or press **Start recording** at the top. If the connection drops, recording continues in a new file and the gap is shown.

**Import a past stream.** Recordings → *Past streams* lists the public past streams of your channel. Press Download next to one, or paste the address of a Kick video you are allowed to download.

**Record with OBS instead.** If it is your own stream, this is the most reliable route. Set OBS to record MKV and set the same folder under Settings → Storage → *Watch folder*. New files are imported when OBS finishes them. If OBS records your microphone on its own track, choose that track under Hebrew transcription: ClipFarm then hears only you, not teammates or the game.

**Dictionary.** Add phrases, spellings and strengths, and test a sentence at the top of the page. Stretched and slightly misheard forms match automatically. Names and slang the streamer uses often can also go in Settings → *Spelling examples for slang*, which steers the speech model.

**Chat.** Import a chat log (JSON, CSV or text) on a recording. Saving live chat is experimental because Kick offers no supported way for a desktop app to read it.

## How a score is made

Each clip shows seven signals: emotional intensity 25%, profanity 20%, humor and buildup 20%, unexpectedness 15%, chat 10%, facecam 5%, gameplay 5%. Signals that are not available give their share to the others. Bonuses and penalties are listed one by one, for example "Confident prediction followed right away by failure" or "Ordinary, casual swearing".

90+ is S, 80+ A, 70+ B, 55+ worth a look, and lower scores are hidden until you tick *Low scores*. **The score is an estimate for sorting your review list. It does not predict views.**

## Settings for an RX 6650 XT with 16 GB of memory

The defaults are meant for this PC. Only one model is loaded at a time, and it is closed afterwards. Before loading one, ClipFarm waits until 2.5 GB of memory is free. While a stream is being recorded, heavy work waits and only the light sound check runs.

- Close other AI apps while transcribing if you can. The speech model needs roughly 2 GB of graphics memory and the language model roughly 3–4 GB.
- To use Ollama or LM Studio in place of the built-in language model, choose *An AI app already running on this PC*.
- The small language model's explanations are often shallow or wrong. Its effect on the score is limited, its titles are used only when the words were really said, and it is off by default.

## Problems

| What you see | What to do |
|---|---|
| Settings says speech runs "on the processor" | Delete `tools\whisper` and run Install.bat. Update the AMD driver. |
| "The speech model could not be loaded" | Another app is probably using the graphics memory. Close it and process again; finished parts are kept. |
| Kick status stays unknown, or recording will not start | Kick sometimes answers automated tools with a browser check. ClipFarm does not get around it. Add free API keys (kick.com → Settings → Developer) for live status, or record with OBS. |
| Everything a teammate shouts becomes a clip | ClipFarm tells voices apart, but not perfectly. Record the microphone on its own OBS track and choose it in Settings. |
| Port 8787 is used | `"Start ClipFarm.bat" --port 8790` |

## Rights

Record and clip only streams you own or have permission to use, and check Kick's terms. ClipFarm uses Kick's public API and [Streamlink](https://streamlink.github.io/), and does not bypass logins, subscriptions or bot checks.

More: [what was tested and what was not](docs/TESTING.md) · [roadmap](docs/ROADMAP.md) · [research and components](docs/RESEARCH.md)
