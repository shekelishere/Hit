# What was tested

Tested in December 2026 and January 2027 on a 4-core Linux cloud machine and a clean Windows Server 2025 machine from GitHub, both without a graphics card. Samples are small, so read the figures as indications.

## Not tested

- **The RX 6650 XT.** Speech recognition has only run on processors so far, so speed and graphics memory use on the card are unknown.
- **Recording a live broadcast from Kick itself.** The channel was offline during testing. Automatic recording was tested by replaying real footage at normal speed as a local live stream.
- **Listening to the clips.** The clips below were judged from their transcript and sound measurements, not by ear. Your ratings are the real test.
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

## Real streams

Three public past streams of the target channel, 2 hours 15 minutes in all, downloaded through the app.

| Stream | Length | Clips at 55 or above | Worth reviewing | Borderline | Weak |
|---|---|---|---|---|---|
| A, a shooter with friends | 81 min | 19 | 12 | 3 | 4 |
| B, a shooter with friends | 29 min | 3 | 1 | 2 | 0 |
| C, a shooter, then a drawing game | 26 min | 9 | 7 | 2 | 0 |

- The rules were adjusted while looking at all three streams, so a new stream will probably do somewhat worse.
- For stream C, seven moments were written down from the transcript before looking at the clips. Four were found at once, and five after the rules were adjusted. The other two scored 52 and 48, below the limit, so they only show with *Low scores* ticked.
- In stream A, at least three noted moments stay below the limit. They are quiet in the mix.
- No clip was confirmed as real laughter by the sound model in stream A, so laughter on real streams is unproven.
- Before the last fix, some clips started 1 second before the reaction. Now every clip has at least 15 seconds before it (unless the video starts later) and 10 seconds after it. No clip at 50 or above starts or ends inside a word.

Time and memory on 4 processor cores, without a graphics card:

| Stream | Time | Speed | Most memory |
|---|---|---|---|
| A (other work was running) | 56 min | 1.45× real time | 2.2 GB |
| B | 13 min | 2.2× real time | 2.1 GB |
| C (other work was running) | 18 min | 1.4× real time | 2.2 GB |

Transcription is over 95% of that time. The recordings take about 1.3 GB an hour. Scoring again from a saved transcript takes under a minute.

**Live.** With *Watch the channel* and *Record automatically* on, recording began within a second of the replayed stream starting, and marked both screams in it within the 6 minutes. It marked two other spots as well, at least one probably wrong.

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

Every button and setting was used in Chromium on a copy of the data, including past streams, downloading and stopping, chat logs, removing, restoring the dictionary and exporting. Also checked: playing, dragging and typing cut points, reset, favorite, rating, title, export, approve, reject, dictionary editing, saving settings, refusing a bad value, and phone width.

## Run the tests

```
pip install -r backend/requirements-dev.txt
cd backend
python -m pytest
```
