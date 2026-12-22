# Root causes and execution ownership

**IMPLEMENTED AND AUTOMATED TESTED** for the controlled duplicate, cancellation, interruption and startup paths.

| Symptom | Finding | Change and evidence |
|---|---|---|
| Repeated command | Keyboard repeat, duplicate live call IDs, a second call ID for the same turn, and concurrent browser launches are distinct delivery paths. The previous time window alone did not associate every path with its initiating request. | One owner claims a delivery ID. Each live turn also claims an action fingerprint. Bar partials only edit the field. SQLite reserves consequential actions before invocation. [Delivery checks](ultimate-20261221-1949/phase2.txt) and [bar dry run](ultimate-20261221-1949/ui2.json). |
| Stale audio | Old callbacks could outlive a replacement input queue or stream. A late final transcript could arrive after cancellation. | Stream, queue and capture identity checks, bounded samples, callback invalidation and release checks. [Dispatch tests](ultimate-20261221-1949/phase7.txt). |
| Lost result on disconnect | A closed socket could be observed before an already scheduled status read ran. | Preserve that same session's read-only system status result for reconnect. Reject stale sessions and closed-session changes. [Reconnect tests](ultimate-20261221-1949/disconnect.txt). |
| A cancelled job still starts | Clearing a shared event after waiting for Brain's lock erased the earlier cancellation. | Retain each bar task's event across the lock, check before dispatch and propagate context to tool workers. Already performed external effects cannot be undone. |
| Background speech | The previous launch path started conversational services regardless of an intentional bar activation. | Silent and push modes wait without the continuous mic, audio meter, speaker, greeting, Live connection or proactive monitors. [Windows startup](ultimate-20261221-1949/native-retap.json). |
| Chrome ambiguity | App routing could treat an ordinal as an app. Loose name matching and slow launch feedback made retries unreliable. | Resolve explicit aliases, exact names and verified or saved order. Ask about ambiguity. Serialize launch requests. [Browser evidence](ultimate-20261221-1949/isolated-browser.json). |

A new intentional submission receives a new ID. The recent-delivery list holds 512 completed IDs. The consequential receipt stores a hash, timestamp and state, with uncertain attempts retained. It cannot infer that two independent requests from different channels describe the same real-world effect. A browser startup reservation also suppresses a deliberate rapid repeat for up to 15 seconds. No claim of exactly-once network delivery is made.

[JARVIS Ultimate · 21 December 2026 · Setup and rollback](14_SETUP_AND_ROLLBACK.md) · [Limitations](13_REMAINING_LIMITATIONS.md)
