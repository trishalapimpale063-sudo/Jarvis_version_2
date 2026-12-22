# Using JARVIS and rolling back

## Speech recognition

Hold **Ctrl+Space**, wait for **Mic on**, speak, then release either key. **Mic off** means recording has stopped. Speech recognition continues for a few seconds and can take longer the first time. When JARVIS runs a spoken command, the **Heard** line shows what it understood. If the words remain in the input box, correct them if needed and press **Enter**. Press **Escape** to dismiss the bar.

This PC uses [Whisper small](https://huggingface.co/Systran/faster-whisper-small) locally for command bar dictation. The private runtime in `models/speech-runtime` and model in `models/whisper-small` are local installations. Windows speech is the fallback if the model is unavailable. An explicitly configured speech provider still takes precedence for final transcripts. Select the local option in **Settings → Models** to keep dictation on this computer.

**Settings → Commands → Speech names** stores preferred spellings on this computer. Enter one name per line. To correct a recurring podcast search, add alternate spellings after the name, separated by `|`. The local English recognizer gets the preferred spellings. A podcast search pauses for review, with a dropdown for correcting a misheard name. Press **Enter** after checking the words. “Search for … podcast” opens Google results by default. “Search YouTube for … podcast” uses YouTube.

## First use

1. Open the existing desktop shortcut or click the tray icon to show the full JARVIS dashboard. A second launch brings the same dashboard forward. To start in the tray explicitly, use `main.py --background`. The tray menu still offers **Command bar**.
2. Tap **Ctrl+Space** for typing. Hold **Ctrl+Space** until you see **Mic on**, then speak. Release either key to turn the mic off and finish the command. No Unmute click is needed. Escape discards a recording. The safety limit is 15 seconds.
3. In **Settings → Places**, assign **college** to the correct Chrome row. Save. Optionally number the profiles, choose a default and map a **coding** folder. Restart after changing indexing scope. No personal aliases were guessed.
4. Try “Open Chrome with my college profile and find my physics notes.” Check the text if prompted. A missing mapping or unverified browser launch can stop the sequence. The search uses indexed filenames. Results and individual cancellation are available in Tasks.
5. In **Commands**, choose the preferred speech language, reply language, exclusions, guidance and power profile. Ctrl+Space is the only desktop microphone trigger. Wake-word and continuous listening remain off, including when a local wake model is installed.
6. Use **Models** only when changing providers. Check catalogue loads candidates without a chat request. An HTTP 401 needs an accepted provider credential. Set each desired capability separately and save. Live voice changes take effect after restarting. Cloud inference can incur charges. Keep existing routing if you have no tested replacement. The daily request counter is not a dollar guarantee.
7. For one question, focus a permitted app, tap Ctrl+Space, select **Screen**, then ask. For continuing awareness use **Observe approved apps** from the tray and pause when done. Guide me is the safest way to test on-screen help. The bar also accepts “let me teach you something”. Finish with “stop teach mode” and review the draft before approval.

## Reproducible checks

Run these from Jarvis_Upgraded in PowerShell. The first uses a disposable test workspace. The other two use synthetic inputs and do not need cloud inference.

```powershell
$env:PYTHONUTF8 = "1"
$env:QT_QPA_PLATFORM = "offscreen"
python -B tools/run_tests.py tests -q -ra --tb=short
python -B tools/desktop_acceptance.py reports/recheck-agents.json
python -B tools/desktop_probe.py reports/recheck-voice.json --speech
```

Use a fresh output filename for each run. The optional --native probe temporarily registers a real shortcut and displays a test bar, so close JARVIS before running that variant. The tools directory also contains the offscreen probe. No extra runtime dependency was installed.

## Recover the previous version

Quit JARVIS from the tray first. Keep a separate copy of current work. Check the [manifest](ultimate-20261221-1949/source-manifest.json) and extract the [pre-change source ZIP](../backups/ultimate-20261221-1949-source.zip) to a fresh location. It contains a Jarvis_Upgraded subdirectory.

For each manifest entry with an original hash, restore the matching archived file only if the active file still matches the recorded after hash. Merge later edits manually. Move the files with a null original hash to a separate recovery directory if unchanged. Leave all other files, agent packages, user settings, saved skills, personal data and credentials untouched. This restores 19 modified files and sets aside 25 additions. Avoid resetting the entire repository because unrelated edits predate this run.

The archive does not contain the configuration or secrets. New bar settings are stored in config/desktop.json if saved. The model policy and mappings use the existing preferences file. Their presence does not replace prior app data. Restore a previous settings file only from your own protected backup. Reopen the same shortcut after recovery.

[JARVIS Ultimate · 21 December 2026 · Setup and rollback](14_SETUP_AND_ROLLBACK.md) · [Limitations](13_REMAINING_LIMITATIONS.md)
