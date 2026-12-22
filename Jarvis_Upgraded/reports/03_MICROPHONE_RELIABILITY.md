# Microphone and spoken commands

**IMPLEMENTED AND AUTOMATED TESTED** for intentional capture and routing. **SIMULATED ONLY** for microphone acoustics. **BLOCKED** for physical microphone measurements with the saved mute respected.

Windows reported a Realtek input through multiple host APIs and Realtek speakers. No Bluetooth input was available at inspection. The saved JARVIS microphone mute is still present. Local recognition enumerated US English only. The optional Hey Jarvis detector was unavailable at inspection. It was installed later that day (see below).

The shared callback uses 16 kHz mono signed 16-bit PCM and 512-sample frames. The bar arms for one take, accepts at most 15 seconds (480,000 bytes), ignores speaker playback and the first 220 ms after it, clears old data and stops accepting frames at release. It rejects short input, stationary noise and interrupted streams. Capture states are idle, armed, listening, finalising, cancelled and error. The command and playback paths separately report processing and tool activity. Live conversation retains its adaptive voice gate and reconnect supervisor. No second microphone recorder was added.

| Controlled input | First Windows dictation | Bar recognition after vocabulary change |
|---|---|---|
| Silence, synthetic fan, steady musical tones | Rejected before dictation | Rejected before dictation |
| Open Calculator | All the calculator | Open calculator, 82/100 |
| Attenuated speech and speech plus fan | Open Calculator | Correct, 95 and 91 |
| Two synthetic voices overlapping | Empty | Empty |
| Unrelated sentence | Recognized as speech | 71, held for review |
| Chrome plus notes | Misheard Chrome and the conjunction | Exact words, 85 |
| Stop speaking | Empty | Correct, 79 |

Scores are Windows recognizer confidence values, not calibrated probabilities. [Initial results](ultimate-20261221-1949/speech.json) and [new results](ultimate-20261221-1949/speech-bar.json) used synthesized audio kept in memory. The [integrated run](ultimate-20261221-1949/bar-voice.json) fed PCM at real-time intervals through a substituted stream with Windows recognition, the real bar, Brain and a recording-only tool bus. Two takes used one stream each. A double release still produced one Calculator dispatch, one Chrome dispatch and one file search. No speech callback ran.

Local drafts below 75, utterances outside the safe automatic set, and cloud transcripts without scores require review, apart from local emergency controls. Background conversation while intentionally recording can still be intelligible. Silence mode prevents that risk while idle. No real room, Indian accent, television, unplugged-device or acoustic echo-cancellation validation was available. Preview refresh uses periodic local recognition, not per-word streaming. No raw microphone recordings were saved.

## Hey Jarvis wake word (installed later on 21 December 2026)

**IMPLEMENTED AND AUTOMATED TESTED.** The detector was checked with synthetic speech only.

The owner approved installing openwakeword 0.6.0 and its model. Install details and how to remove it are in [setup](14_SETUP_AND_ROLLBACK.md). To use it, restart JARVIS, then choose Command settings → Listening → Wake word. While asleep, audio goes only to the local detector and nothing is sent anywhere. Waking starts the normal voice session, and JARVIS goes back to sleep after two minutes without speech.

The check used 18 Hey Jarvis clips from the two Windows voices at three speaking rates, each clean, with fan noise at 15 and 5 dB, and with room echo. The 84 command sentences from the voice-print test were the negatives, plus 60 s of fan noise and 30 s of silence. Audio was fed in 512-sample blocks, as the microphone callback delivers it. [Script](wake-word-20261221/eval_wake.py) · [results](wake-word-20261221/results.json)

| Check | Before the fix | After the fix |
|---|---|---|
| Wake phrases detected (all four conditions) | 72 of 72 | 72 of 72 |
| Woken by sentences without the name, noise or silence | 0 of 158 | 0 of 158 |
| Woken by "Jarvis, what is the weather…" | 12 of 12 | 12 of 12 |
| Detections from one spoken phrase, real threaded detector | 20 and 22 | 1 and 1 |
| Wakes after going back to sleep with nobody speaking | 19 frames at 0.99 | 0 |
| Model time per block, median and p95 | 0.02 and 1.72 ms | 0.02 and 1.69 ms |

Two bugs in [core/wake_word.py](../core/wake_word.py) had been hidden because the model was never installed. First, the model kept the phrase in its own buffers. Draining the queue did not stop repeat detections, and the stale phrase would have woken JARVIS straight after every nap, so wake mode would never have stayed asleep. [Reproduction](wake-word-20261221/stale-rewake-before-fix.txt). Second, the drain could swallow the stop marker and leave the thread waiting forever. Now the model is cleared at a detection, the rest of that sentence is skipped for one second, the model is cleared again, and JarvisLive.sleep() clears it as well. [tests/test_wake_word_once.py](../tests/test_wake_word_once.py) covers these cases with a fake model.

The model also responds to "Jarvis" alone. The directive allows that, but a conversation that mentions Jarvis wakes it. Waking only opens the normal voice session. Commands that need it are still confirmed.

## Voice enrolment (added later on 21 December 2026)

**IMPLEMENTED AND AUTOMATED TESTED** for enrolment, storage and the bar's behaviour. **SIMULATED ONLY** for accuracy: no real person's voice was used.

Say "enrol my voice" in the bar, or use Command settings → My voice → Enrol my voice. Then hold the shortcut four times and read the phrase shown each time. Enrolment uses the bar's own capture, so no second module opens the microphone. Escape stops it without saving. [core/voice_print.py](../core/voice_print.py) keeps two measurements: the median pitch, and the resonance pattern on a log-frequency axis, where a longer or shorter vocal tract appears as a sideways shift. About 120 numbers are stored in config/voice_print.json. No audio is kept. "Forget my voice" deletes that file.

After enrolment, a transcript whose voice is clearly unlike yours is shown with "That didn't sound like your enrolled voice. Press Enter to run it". It is not run automatically. That is the only effect: a mismatch never blocks you, a match approves nothing that would otherwise need confirmation, and the stop, quiet and cancel phrases still work for anyone. With no enrolment, nothing changes. This is signal processing, not a trained speaker model. It is not security: a recording of your voice passes.

Accuracy was simulated with six stand-in speakers. They were the two installed Windows voices (David and Zira), each at three playback rates. A rate of 0.9, 1.0 or 1.1 scales pitch and vocal-tract length together, like different people. Each speaker enrolled four sentences with faint fan noise. Each speaker was then tested on ten other sentences at three speaking rates, under five conditions. Every take passed through the bar's real noise filter. That made 5,400 comparisons. [Script](voice-print-20261221/eval_voice_print.py) · [speech generator](voice-print-20261221/make_tts.ps1) · [results](voice-print-20261221/results.json)

| Condition | Owner wrongly flagged | Opposite-sex voice accepted | Near-twin voice (±10%) accepted |
|---|---:|---:|---:|
| Clean | 0% | 0% | 6.9% |
| Fan noise, 20 dB | 0% | 0% | 15.0% |
| Fan noise, 10 dB | 5.0% | 0% | 15.8% |
| Room echo | 7.2% | 2.4% | 7.2% |
| Across the room (echo, dull, quiet, noise) | 23.9% | 3.1% | 26.9% |

Two versions were measured and discarded. The first compared spectrum statistics and rejected its owner 62% of the time (100% on clean speech), because noise moved those statistics more than the speaker did. [Results](voice-print-20261221/first-version-rejected.json). A shortest-lag pitch guard made both error rates slightly worse and was reverted. [Results](voice-print-20261221/octave-guard-reverted.json). Synthetic voices are steadier than people, so real error rates will be higher. People of similar pitch and build will match each other.

[JARVIS Ultimate · 21 December 2026 · Setup and rollback](14_SETUP_AND_ROLLBACK.md) · [Limitations](13_REMAINING_LIMITATIONS.md)
