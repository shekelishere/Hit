# What was tested

Tested in December 2026 on a 4-core Linux cloud machine and a clean Windows Server 2025 machine from GitHub, both without a graphics card. Samples are small, so read the figures as indications.

## Not tested

- **The RX 6650 XT.** Speech recognition has only run on processors so far, so speed and graphics memory use on the card are unknown.
- **The streamer's own voice, or any real stream.** No detection accuracy is claimed for the target channel.
- **Recording or downloading video from Kick itself.** The status check worked while the channel was offline. Recording and reconnecting were tested against a local HLS stream that was interrupted.
- **The live chat feed.**

## Windows

`.github/workflows/clipfarm-windows.yml` repeats this on every change to ClipFarm: run Install.bat in a folder with a Hebrew name and a space, run it again, run the automated tests, then start the app with Start ClipFarm.bat, import a 50-second video with a synthetic Hebrew voice, and require the swearing in the transcript, a clip, a preview and two exports. The optional language model, the file picker windows and the winget steps are not covered.

## Hebrew speech recognition (ivrit.ai turbo model)

Real recordings of people reading Hebrew sentences aloud (FLEURS):

| Engine | Audio | Word error rate | Time on 4 cores |
|---|---|---|---|
| whisper-server | 161 s | 32.4% | 105 s |
| Python fallback | 23 s | 24.4% | 24 s |

An earlier command line version scored 16.7% on another 44 s sample. Inspected errors on the 161 s sample were largely number and abbreviation formats, spelling variants, and swapped phrase order in sentences that mix in English. Shouting over a game will be harder.

Swearing was tested with **synthetic speech**, because no suitable real recording was available. Of 15 clipped phrases, 10 were matched. Example spellings given to the model corrected several of the misses. Laughter, gunfire, a siren, crying and near-silence produced no invented swearing in one short test.

## Detection

| Test | Result |
|---|---|
| Calm Hebrew speech, 22.5 minutes | 0 clips |
| Dictionary on 1,996 ordinary Hebrew sentences | 29 false matches, nearly all mild words |
| Built 5-minute stream with 3 loud passages, laughter and gunfire | All 3 passages and the laughter found, gunfire ignored, 1 extra laughter event |
| Built 135 s clip: a brag, a death and swearing, later a threat to delete the game | Both moments found, scored 70 (karma) and 82 (rage) |
| Laughter mixed into speech, 40 clips (ESC-50) | 29 found by the signal check, 27 by the sound model |
| Coughing, dogs and roosters in speech, 40 clips each | About 9 of each wrongly heard as laughter by the signal check; the sound model corrects many of these |
| Facecam, a real photo animated in a corner | Face found. Shaking, a hidden face and leaving the frame told apart |

Scoring was adjusted while looking at the two built videos, so those results show that the parts work together and are not independent evidence of accuracy.

The Qwen3 4B explanations were often shallow and sometimes wrong. Looping or non-English explanations and invented titles are discarded.

## Dashboard

Checked in Chromium: playing, dragging and typing cut points, reset, favorite, rating, title, export, approve, reject, dictionary editing, saving settings, refusing a bad value, and phone width.

## Run the tests

```
pip install -r backend/requirements-dev.txt
cd backend
python -m pytest
```
