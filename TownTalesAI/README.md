# TownTales AI

Makes "In This Town" horror shorts on your own PC: it writes the story, narrates it, draws the scenes, moves the camera, scores it and exports a 1080 x 1920, 30 fps MP4. You can run it from the PC or from your phone.

Everything runs locally with open models. There is no account, no API key and no cloud service.

## Install

You need 64-bit Windows 10 or 11, a graphics card with a current driver (built for a Radeon RX 6650 XT 8 GB), 16 GB of RAM and about 20 GB of free disk space.

1. Double-click **Install.bat**. It checks the disk first, then downloads about 12 GB. If it is interrupted, run it again and it continues.
2. Double-click **Start.bat**. The app opens at http://localhost:8787. Keep the black window open; closing it stops the app.

Windows may say the file is from an unknown publisher. Choose More info, then Run anyway.

If anything seems wrong, run `.venv\Scripts\python.exe -m towntales.doctor`. It tests each part and names the one that fails.

To uninstall, delete this folder.

## Use it from your phone

1. Install [Tailscale](https://tailscale.com/download) on the PC and the phone and sign in to the same account on both. The free plan is enough.
2. In the [Tailscale admin console](https://login.tailscale.com/admin/dns), turn on **MagicDNS** and **HTTPS Certificates**. Once, per account.
3. On the PC open TownTales AI, Settings, and choose **Turn on phone access**. If Tailscale wants an approval, the app shows the link.
4. Choose **Pair a phone** and scan the code with the phone's camera.
5. Add it to the home screen:
   - **Android:** Settings, Add to home screen.
   - **iPhone:** open the address in Safari, tap Share, then Add to Home Screen. Open the new icon and type a pairing code there, because iPhone keeps the app and Safari separate.

Turn on notifications in Settings on the phone to hear when a video is ready. On iPhone this needs the home-screen app and iOS 16.4 or later.

Jobs run on the PC. Close the app, lose signal or restart the PC, and the queue continues. The PC does not go to sleep during a job, but it must be awake for the phone to reach it, so set Sleep to Never in Windows if you work remotely.

### What is exposed

The app listens only on `127.0.0.1`, on two ports. Port 8787 is for the PC itself. Port 8788 is the one Tailscale Serve forwards, over HTTPS and only to devices on your tailnet, and every request on it needs a paired device. Pairing codes work once and expire after 10 minutes. Remove a phone in Settings and it is locked out at once. Nothing is put on the public internet.

Notifications are the one thing that leaves your network: they are encrypted on the PC and delivered by Google's, Apple's or Mozilla's push service.

## How a video is made

| Stage | What does it | Runs on |
| --- | --- | --- |
| Story | Qwen3.5 9B through llama.cpp. Each story gets one of twelve hand-written twist outlines and its own subject, people and clues, then is checked for its opening, length, last line and copied wording, and rewritten if it misses | Graphics card (Vulkan) |
| Voice | Kokoro 82M. The model's own phoneme timings drive the captions | Processor |
| Pictures | FLUX.2 klein 4B through stable-diffusion.cpp. Each person gets a portrait and the town an establishing shot, and the scenes that show them get those as reference pictures | Graphics card (Vulkan) |
| Depth | Depth Anything V2 Small, for parallax and for fog that sits behind people | Processor |
| Sound | Score and effects synthesised for each video, ducked under the voice, mastered to -14 LUFS | Processor |
| Video | Camera moves, fog, rain, snow, dust, grain and word-by-word captions, encoded with the Radeon's H.264 encoder when it works, otherwise x264 | Both |

Only changed parts are redone. Fix a word and one scene is narrated again; redraw one picture and the rest stay.

The story and image models never share the graphics card: each is loaded for its stage and then released, which is how this fits in 8 GB.

Pictures are in a Roblox look by default: blocky avatars, printed faces, brick towns. Choose **Realistic film** under Picture style to change one video, or in Settings to change the default.

To use your own music, put an audio file in `data/music` and pick it under Look and sound.

## Licences

The models are Apache-2.0 (FLUX.2 klein 4B, Qwen3, Qwen3.5, Kokoro, Depth Anything V2 Small) or MIT (spaCy English). The score and effects are generated, so there is nothing to clear. The caption font, Anton, and the interface font, Overpass, are under the SIL Open Font License. Roblox is a trademark of Roblox Corporation, which has no part in this app; the pictures only borrow the look, so do not present the videos as official. TikTok, YouTube and Instagram ask you to label realistic AI-made videos.

## For developers

```
python -m pytest tests                     unit and API tests, no models needed
python tests/e2e.py --out out.mp4          makes one real video through the running app
node tests/ui.mjs                          phone and desktop interface, needs Playwright and one finished video
node tests/disconnect.mjs                  starts a video from the phone app, cuts the phone off and brings it back
cd frontend && npm install && npm run build
```

Settings through the environment: `TOWNTALES_DATA`, `TOWNTALES_MODELS`, `TOWNTALES_PORT`, `TOWNTALES_SD_CLI`, `TOWNTALES_LLAMA_SERVER`.
