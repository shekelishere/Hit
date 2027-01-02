# TownTales AI

Makes "In This Town" shorts on your own PC: animated 3D stories with blocky toy characters that run, hug, cry and dance. It writes the story, gives every character a voice, animates and scores it, and exports a 1080 x 1920, 30 fps MP4. You can run it from the PC or from your phone.

Everything runs locally with open models. There is no account, no API key and no cloud service.

## Install

You need 64-bit Windows 10 or 11, a graphics card with a current driver (built for a Radeon RX 6650 XT 8 GB), 16 GB of RAM and about 15 GB of free disk space.

1. Double-click **Install.bat**. It checks the disk first, then downloads about 7 GB. If it is interrupted, run it again and it continues.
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
| Story | Qwen3.5 9B through llama.cpp. The first stories start from built-in ideas, each used once; after that, or when you type an idea, it invents the twist too. The script is checked for its opening, length and last line, then every line gets a place, people, moves, feelings, a camera and a sound | Graphics card (Vulkan) |
| Voice | Kokoro 82M. The narrator and each character sound different, and the model's own phoneme timings drive the captions | Processor |
| Sound | A score that is light under the jokes, falls silent before the big moment and swells there and after the last line, with effects that follow what is on screen. Synthesised for each video and mastered to -14 LUFS | Processor |
| Video | A 3D stage built with three.js, drawn frame by frame in a hidden Microsoft Edge window, which Windows already has. Every cut, move, face and caption word is animated. Encoded with the Radeon's H.264 encoder when it works, otherwise x264 | Both |

Only changed parts are redone. Fix a word and one scene is narrated again; and the rest stay. Each scene plays live in the editor while you change it, on the phone too.

**Your own script.** Under My own story, write one line for each scene. Start a line with a name and a colon to let that character say it:

```
In this town, doors knock back.
Ollie: Who is it?
Nobody ever asks twice.
```

**Kind of story** is funny, then moving, or creepy. **Length** goes from 30 seconds to 2 minutes.

**Still pictures instead.** Two older styles draw one picture for each scene with FLUX.2 klein 4B and add depth, fog and camera moves. Choose one under Picture style in Settings, then Download models; they need about 5 GB more.

To use your own music, put an audio file in `data/music` and pick it under Look and sound.

## Licences

The models are Apache-2.0 (Qwen3.5, Qwen3, Kokoro, and for still pictures FLUX.2 klein 4B and Depth Anything V2 Small) or MIT (spaCy English). The score and effects are generated, so there is nothing to clear. three.js is MIT. The fonts, Nunito, Anton and Overpass, are under the SIL Open Font License. Roblox is a trademark of Roblox Corporation, which has no part in this app; the characters are original blocky toys, so do not present the videos as official Roblox content.

## For developers

```
python -m pytest tests                     unit and API tests, no models needed
python tests/e2e.py --out out.mp4          makes one real video through the running app
node tests/ui.mjs                          phone and desktop interface, needs Playwright and one finished video
node tests/disconnect.mjs                  starts a video from the phone app, cuts the phone off and brings it back
cd frontend && npm install && npm run build
```

Settings through the environment: `TOWNTALES_DATA`, `TOWNTALES_MODELS`, `TOWNTALES_PORT`, `TOWNTALES_SD_CLI`, `TOWNTALES_LLAMA_SERVER`.
