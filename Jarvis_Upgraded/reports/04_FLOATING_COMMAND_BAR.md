# Floating command bar

**IMPLEMENTED AND LIVE VERIFIED** for Windows registration, hidden dashboard and focus after a synthetic shortcut message. **IMPLEMENTED AND AUTOMATED TESTED** for activation and delivery logic.

Use Ctrl+Space. Tap to type, press Enter to submit, and Escape to dismiss. Click Unmute once if the microphone is paused. Hold to speak, or click Mic and then Finish. Silent is the default. Speak requests a spoken reply, subject to the persistent silence setting. Screen attaches an approved window once. Tasks shows active work and recent bar results. Cancel requests interruption. Tray options expose the dashboard and command settings.

The bar uses the active pointer monitor's available geometry, a compact dark background, level indicator and an expandable result area. Windows reserves only the configured chord. Alternatives are Ctrl+Shift+Space, Ctrl+Alt+Space and Ctrl+Shift+F11. A reservation error is surfaced. The key-state poll runs during a hold. A capture watchdog stops a missing release at 15 seconds. Dismissal attempts focus restoration only if the bar still owns focus.

[Automated tests](ultimate-20261221-1949/phase3.txt) include 100 activation cycles, repeats, empty release, cancellation, sizing and simulated monitor geometry. [Native test](ultimate-20261221-1949/native-retap.json) registered the chord with Windows, posted a test WM_HOTKEY and observed typing focus, zero task dispatches and zero input stream requests. The [first native test](ultimate-20261221-1949/native.json) had one unnecessary request on a released tap. The native event filter now opens the typing field directly in that case. The [offscreen run](ultimate-20261221-1949/ui2.json) exercised 100 openings, settings and the existing tool route.

A physical key hold, all actual DPI combinations, game overlays, real multi-monitor switching and foreground restoration under Windows focus restrictions remain unverified. No sketch image was present with the request, so layout follows the written description.

[JARVIS Ultimate · 21 December 2026 · Setup and rollback](14_SETUP_AND_ROLLBACK.md) · [Limitations](13_REMAINING_LIMITATIONS.md)
