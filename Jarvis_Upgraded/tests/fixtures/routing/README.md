# Specialist routing evaluation

Labelled chat requests for `core/prime/router.py`. Score them with `python tools/routing_eval.py`.
Add `--outcomes` to run each case through `consult()` with the real specialists, offline and with no model.
`tests/test_routing_quality.py` fails if the scores drop below the recorded ones.

| File | Cases | Written by | Use |
|---|---|---|---|
| `routing_dev.json` | 120 | the engineer who tunes the router | tuning |
| `routing_holdout.json` | 110 | a separate agent, from the specialists' job descriptions only, without seeing the router | measuring; never tune on it |

## Labels

A case passes when the route's label is one of its `expected` labels.

- **`none`**: JARVIS answers or acts itself. This covers small talk, everyday facts, how-to questions, opinions, news and weather, and PC commands. It also covers requests where a specialist's word appears only casually ("permission from my boss").
- **A specialist id** (`atlas` … `chronos`): the request is the specialist's field.
- **`a+b`**, ids in alphabetical order: the request clearly needs both.
- **`project`**: an explicit request to build a website, web app, dashboard or user interface. Questions about building are `none`, and so is being told not to build yet.
- **`clarify`**: names an analysis but no subject ("analyse this").

## What the numbers mean (9 Dec 2026, ADR-011)

The labels say which specialist a request belongs to. They do not say whether that specialist can answer it.

Without files or a model, most specialists reply to free-text requests with template text, for example "Task blocked. Missing task or host grant…". Because of that:

- the router stays deliberately cautious ("missed specialist" is high by design);
- an automatic pick that does not complete hands the request back to JARVIS;
- the score that matters most is **false specialist = 0**, meaning ordinary conversation is never handed to a specialist.

Raise recall only when a specialist can actually complete the requests it would gain. `--outcomes` shows that.
