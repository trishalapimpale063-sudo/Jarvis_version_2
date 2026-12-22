# JARVIS daily view and Stonic reel review

## Try it on the laptop

Reopen JARVIS if it was already running. Say or type **Brief me** or **What should I focus on today?** You can also use **मेरा दिन दिखाओ** or **ನನ್ನ ದಿನ ತೋರಿಸು** in chat. The **Your World** switch in Experience settings controls this feature.

![Your World with example tasks and simulated status](engineering-evidence/daily-focus-preview.png)

*The preview uses example data. Your tasks and status will differ.*

- **Review** opens the corresponding to-do or reminder. Looking at the dashboard never acknowledges a reminder.
- **Resume** retries the selected public research topic through the usual search tool. It requires a connection. Type **pending research** to see the whole queue or **resume all pending research** to retry every queued topic. This never replays unrelated desktop actions.
- **Open both** appears only when App memory is on and a supported pair has a repeat pattern. Clicking it sends the two displayed apps through the usual launcher. Turning learning off disables the suggestion.
- Try **First, open Notepad, then check system status, finally research comets**. Type **task status** during a longer run. The progress count advances on tool success. If a step needs confirmation, fails or cannot be verified, later steps stop. Check the result before retrying any action that may already have happened.
- Under **Experience → Answer style**, choose **Study coach** for short examples or **Project partner** for outcome and verification updates. JARVIS uses English by default. Ask for Hindi or Kannada in the current turn.

### What stays local

The day view ranks up to three suggestions, giving priority to due reminders. It uses the local notebook, unfinished research and optional app switch counts. It sends no task titles to a model to generate that list. Opening an app or resuming a web search is a separate action. Local-only mode continues to block web research. App memory and Freefall retain their existing settings. This update does not retrain a model or start screen recording.

The local language check uses script rules and a statistical detector. It can misclassify short or mixed text. Native live audio can begin before the transcript reaches JARVIS. Unsupported speech is interrupted once detected. This laptop currently exposes English speech recognition and English SAPI voices for offline use. When a matching Hindi or Kannada voice is unavailable, JARVIS leaves the answer on screen and uses an English notice. The separate Freefall app has its own voice settings.

## What the profile shows

I screened the [creator’s public profile](https://www.instagram.com/inventorusman/?hl=en) through the bottom of the grid. It displayed 121 posts and exposed **100 distinct reel links**. Eleven visible captions or tags named Stonic. I checked frames from all eleven and four additional demos. This is a visual and caption review. I did not watch every reel end to end or transcribe the audio. Covers, staged scenes and captions can suggest features but cannot establish reliability, latency, permissions or how the software works internally.

The most useful pattern in the [work view](https://www.instagram.com/inventorusman/reel/Dg-HDojIu-l/) and [voice panel](https://www.instagram.com/inventorusman/reel/DgJ-kPuvnq1/) is that the user can see what the assistant is doing while talking to it. JARVIS already had a voice orb, push-to-talk, a Visual Hub, reminders, App memory and task controls. This change connects everyday multi-step requests to progress, adds actions to the day view and expands tone and language handling.

The [Stonic product page](https://stonicai.com/) describes daily web picks, a configurable character, a shortcut and phone conversations. I adapted the three suggestions to local work so they are useful offline. The [creator’s first assistant description](https://www.youtube.com/watch?v=xsKoX4ZI3cw) discusses scheduling and search. A [later demo description](https://www.youtube.com/watch?v=D-t3W3pDI4k) also describes browser and desktop automation. The product FAQ cautions against relying on it for unattended work. Nothing in this review establishes that either assistant can reliably control every app, read feelings from a camera or act indefinitely without supervision.

### Verification

The [isolated test run](engineering-evidence/stonic-final.txt) passed 769 tests and 18 subtests with 11 warnings. I checked the dashboard using simulated data, checked the installed Windows voices, and confirmed the desktop shortcut points to the upgraded app. The tests used local and simulated responses. They did not use paid providers, real microphone conversations or live desktop automation. The temporary test folder was gone after the test process exited.

### Reels naming Stonic

| Reel | Evidence | What I could establish |
| --- | --- | --- |
| [4 · Character controls](https://www.instagram.com/inventorusman/reel/Dgr0vFAoPNC/) | Video frame | The avatar sits beside Memory, Skills, Character and Settings. JARVIS keeps the existing orb and adds two selectable answer styles. |
| [5 · Laptop view](https://www.instagram.com/inventorusman/reel/DgfRQviIbKa/) | Video frame | A luminous avatar and transcript fit on a laptop. The useful feature is seeing feedback alongside work. A hand near the display does not establish gesture recognition. |
| [9 · Desktop character](https://www.instagram.com/inventorusman/reel/DgM590oIcEU/) | Video frame | The caption presents an expressive PC assistant. The frame shows a desk and a room. It does not establish control over room appliances. |
| [10 · Personalization](https://www.instagram.com/inventorusman/reel/DgMgXr0vCF_/) | Video frame | The creator shows a late-night conversation with a phone beside the PC. The caption emphasizes personal context. JARVIS uses opted-in app patterns and open tasks, without inferring private facts. |
| [12 · Late-night conversation](https://www.instagram.com/inventorusman/reel/DgJ-kPuvnq1/) | Video frame | The character panel shows thinking, microphone and stop controls. A visual hub tab is visible. The practical lesson is to make the current state and stop control obvious. |
| [23 · Kitchen scene](https://www.instagram.com/inventorusman/reel/DdyITdio6-n/) | Video frame | This is tagged Stonic. The sample shows an everyday setting with no verifiable appliance action. |
| [24 · Startup history](https://www.instagram.com/inventorusman/reel/DcK8WP7ooVq/) | Video frame | The creator describes building the business. This is background about the product. |
| [26 · Workshop](https://www.instagram.com/inventorusman/reel/DbQ_ywcIUHe/) | Video frame | A tagged clip shows hands-on electronics. The shot provides no reproducible software command. |
| [30 · Messaging context](https://www.instagram.com/inventorusman/reel/DZcF966IHcc/) | Video frame | The cover shows a messaging interface. The tagged scene opens with a person packing a bag. Sending or reading private messages was not tested. |
| [39 · Early Stonic prototype](https://www.instagram.com/inventorusman/reel/DJ6J1bzilOO/) | Video frame | The creator works with electronics at a desk. The caption identifies Stonic. This does not establish a supported hardware interface. |
| [40 · Personal assistant introduction](https://www.instagram.com/inventorusman/reel/DJikVtkiZER/) | Video frame | The caption presents Stonic as a personal Jarvis. The introductory scenes alone do not verify background execution. |

### Other relevant or ambiguous reels

The numbers follow the public posts grid, newest first among the reel links I found. Grid means the available caption, tag or cover. Video frame means I also inspected the opened reel.

| Reel | Evidence | What I could establish |
| --- | --- | --- |
| [2 · Desktop work view](https://www.instagram.com/inventorusman/reel/Dg-HDojIu-l/) | Video frame | The center assistant, schedule, activity lines and right-side replies share one view. JARVIS now reports real queue steps and keeps the next action available. |
| [3 · Wide monitor](https://www.instagram.com/inventorusman/reel/Dg7fWvtIuFG/) | Video frame | Several panels stay visible on a large screen. The JARVIS day view scrolls on a smaller laptop. |
| [11 · Supportive replies](https://www.instagram.com/inventorusman/reel/DgKh-ZOoh5W/) | Grid | The caption describes a computer showing concern. JARVIS can adapt its wording to what you say when you are frustrated or tired. |
| [13 · Voice panel](https://www.instagram.com/inventorusman/reel/DgCPfIzoDcx/) | Grid | The central character and voice state dominate the cover. JARVIS retains the voice orb and smaller floating display. |
| [14 · Interaction design](https://www.instagram.com/inventorusman/reel/Df_l8GkPxmV/) | Grid | Prompt suggestions sit below the character. The day view offers actions tied to actual unfinished work. |
| [15 · Visual hub](https://www.instagram.com/inventorusman/reel/Df6cseWoXDr/) | Video frame | The panel offers visual prompts near the speaking indicator. JARVIS already has a Visual Hub for diagrams and charts. |
| [16 · Laptop dashboard](https://www.instagram.com/inventorusman/reel/Df3zF9coebV/) | Grid | The cover shows an assistant, a visual panel and text together. It provides no evidence about the underlying model. |
| [17 · Desk scene](https://www.instagram.com/inventorusman/reel/Dfo9cuco62Y/) | Grid | A monitor is visible behind the person. I could not identify a specific command. |
| [18 · Workspace](https://www.instagram.com/inventorusman/reel/DfmIEZ1os2i/) | Grid | The dashboard is open in the background. I could not establish any camera or presence detection. |
| [19 · Earlier character](https://www.instagram.com/inventorusman/reel/Det_2rXI0Vq/) | Grid | A different avatar appears in a familiar panel layout. The look can change independently of capabilities. |
| [20 · Standing at a workstation](https://www.instagram.com/inventorusman/reel/DeHmOgsoezv/) | Grid | The scene suggests hands-free interaction. Recognition range and accuracy cannot be inferred from it. |
| [21 · Earlier orb](https://www.instagram.com/inventorusman/reel/DeCO4K_oBHB/) | Grid | The circular voice state is prominent. This is visually close to the existing JARVIS orb. |
| [22 · Conversational tone](https://www.instagram.com/inventorusman/reel/Ddy6yoVICun/) | Video frame | An older orb, text chat and other panels appear together. The caption promotes emotional responsiveness. This supports adapting phrasing to explicit cues. |
| [25 · Multi-device desk](https://www.instagram.com/inventorusman/reel/Dbk7IzxoM2G/) | Grid | A laptop and an external display are visible. Cross-device control is unverified. |
| [27 · Real-life assistant theme](https://www.instagram.com/inventorusman/reel/DbFfXbjogg5/) | Grid | The caption alludes to Jarvis. The cover gives no clear interaction steps. |
| [28 · Agent promotion](https://www.instagram.com/inventorusman/reel/DaKhwO_oI8w/) | Grid | The cover mentions an agent and the caption promotes a course. It does not substantiate unattended execution. |
| [29 · Laptop on a stand](https://www.instagram.com/inventorusman/reel/DZ_0qHrIObb/) | Grid | The familiar desktop layout appears without an explanatory caption. |
| [31 · Laptop at a table](https://www.instagram.com/inventorusman/reel/DYW44i1IMKu/) | Grid | A person uses a laptop. No specific assistant behavior is clear from the cover. |
| [32 · Daily scene](https://www.instagram.com/inventorusman/reel/DXpCj4TiNPD/) | Grid | The cover shows someone packing. No software action is visible. |
| [33 · Stonic branding](https://www.instagram.com/inventorusman/reel/DXgxH-HCPAU/) | Grid | The cover names the product site over a dark orb interface. This ties the earlier look to the current product. |
| [34 · Earlier laptop layout](https://www.instagram.com/inventorusman/reel/DUBFSPJiGlI/) | Grid | The orb, navigation and transcript appear on the laptop. No specific task result is legible. |
| [36 · Desktop microphone](https://www.instagram.com/inventorusman/reel/DTuzUsXiHem/) | Grid | The dark voice panel appears beside a desktop microphone. JARVIS already supports push-to-talk. |
| [37 · Jarvis reference](https://www.instagram.com/inventorusman/reel/DPjfqy4CN2A/) | Grid | The caption mentions Jarvis. I could not verify a Stonic-specific feature. |
| [38 · AI startup](https://www.instagram.com/inventorusman/reel/DOv8hhqiJvM/) | Grid | The cover and caption focus on building the startup. |
| [41 · Atlas](https://www.instagram.com/inventorusman/reel/DFR6-iViZb6/) | Grid | This caption names a separate project. |
| [43 · Atlas launch](https://www.instagram.com/inventorusman/reel/DDthyb8iOnT/) | Grid | The creator identifies a different product. |
| [54 · Earlier weather demo](https://www.instagram.com/inventorusman/reel/C-J1MJSi2qn/) | Grid | The caption describes a weather lookup. The JARVIS day view already has an optional weather button. |
| [55 · Gesture project](https://www.instagram.com/inventorusman/reel/C-IwVK9icEk/) | Grid | An earlier computer vision project. This is separate from the evidence for Stonic. |
| [65 · Lab assistant](https://www.instagram.com/inventorusman/reel/C86_ujrCRwF/) | Grid | A Jarvis-tagged demonstration in a lab. Its caption does not identify Stonic. |
| [86 · Assistant prototype](https://www.instagram.com/inventorusman/reel/C0vmvDwsR3K/) | Grid | This early post discusses building an assistant. The relationship to Stonic is unconfirmed. |

### Remaining grid entries

These 59 entries showed other projects, outdoor scenes, personal posts, or no identifiable Stonic feature in the available grid information. Some lack descriptive captions. These links make it possible to check any omissions against the same set.

[1](https://www.instagram.com/inventorusman/reel/DhAw0s-od5t/) · [6](https://www.instagram.com/inventorusman/reel/DgcVe_nIqOJ/) · [7](https://www.instagram.com/inventorusman/reel/DgSRqcXIZv6/) · [8](https://www.instagram.com/inventorusman/reel/DgPWswnIGwh/) · [35](https://www.instagram.com/inventorusman/reel/DT41R1KiACX/) · [42](https://www.instagram.com/inventorusman/reel/DEDLIkyizBe/) · [44](https://www.instagram.com/inventorusman/reel/DCWTACTi3tm/) · [45](https://www.instagram.com/inventorusman/reel/DBy5m28Cbip/) · [46](https://www.instagram.com/inventorusman/reel/DBCHrh-C1A0/) · [47](https://www.instagram.com/inventorusman/reel/DAEHaaHiROt/) · [48](https://www.instagram.com/inventorusman/reel/C_-17p5iHlW/) · [49](https://www.instagram.com/inventorusman/reel/C_7sQD-i1Ub/) · [50](https://www.instagram.com/inventorusman/reel/C_TNV5Cui7-/) · [51](https://www.instagram.com/inventorusman/reel/C_Gl2LfCAwm/) · [52](https://www.instagram.com/inventorusman/reel/C-7AfeBiVUI/) · [53](https://www.instagram.com/inventorusman/reel/C-PaPfHiAaT/) · [56](https://www.instagram.com/inventorusman/reel/C9_4wtFCjZZ/) · [57](https://www.instagram.com/inventorusman/reel/C97pbNailkH/) · [58](https://www.instagram.com/inventorusman/reel/C95BzKyCSUh/) · [59](https://www.instagram.com/inventorusman/reel/C9uu5OXCKt3/) · [60](https://www.instagram.com/inventorusman/reel/C9edJiSioyq/) · [61](https://www.instagram.com/inventorusman/reel/C9RjgN8uVL_/) · [62](https://www.instagram.com/inventorusman/reel/C9HWC9NitwV/) · [63](https://www.instagram.com/inventorusman/reel/C9C-hLHCHe0/) · [64](https://www.instagram.com/inventorusman/reel/C8_CNRmiUbV/) · [66](https://www.instagram.com/inventorusman/reel/C8wXIa9iQmt/) · [67](https://www.instagram.com/inventorusman/reel/C8emJnciW9c/) · [68](https://www.instagram.com/inventorusman/reel/C8XN3fPCTB3/) · [69](https://www.instagram.com/inventorusman/reel/C79uhAACvPG/) · [70](https://www.instagram.com/inventorusman/reel/C7TPxGoiwwg/) · [71](https://www.instagram.com/inventorusman/reel/C6sqjaqislx/) · [72](https://www.instagram.com/inventorusman/reel/C6goRelCcXQ/) · [73](https://www.instagram.com/inventorusman/reel/C6Lza7hipxX/) · [74](https://www.instagram.com/inventorusman/reel/C6CLuADi9Qp/) · [75](https://www.instagram.com/inventorusman/reel/C50N2TeiF-F/) · [76](https://www.instagram.com/inventorusman/reel/C5XknojCCou/) · [77](https://www.instagram.com/inventorusman/reel/C5BMGtVCpGt/) · [78](https://www.instagram.com/inventorusman/reel/C4zvFXhCOA9/) · [79](https://www.instagram.com/inventorusman/reel/C4Gbl9simlH/) · [80](https://www.instagram.com/inventorusman/reel/C3j2iATtjJq/) · [81](https://www.instagram.com/inventorusman/reel/C3b2NguCNt7/) · [82](https://www.instagram.com/inventorusman/reel/C3amkxFt6ib/) · [83](https://www.instagram.com/inventorusman/reel/C3DiRMhC9o3/) · [84](https://www.instagram.com/inventorusman/reel/C2qyHo7CkH1/) · [85](https://www.instagram.com/inventorusman/reel/C2aNTQGig0L/) · [87](https://www.instagram.com/inventorusman/reel/C0qoezTy2tM/) · [88](https://www.instagram.com/inventorusman/reel/C0LJRomoNmv/) · [89](https://www.instagram.com/inventorusman/reel/C0IlPPcIgxj/) · [90](https://www.instagram.com/inventorusman/reel/Czsr-VVMKWs/) · [91](https://www.instagram.com/inventorusman/reel/Cy2ve3oscsp/) · [92](https://www.instagram.com/inventorusman/reel/CySbn1HoOGR/) · [93](https://www.instagram.com/inventorusman/reel/Cw68afbop54/) · [94](https://www.instagram.com/inventorusman/reel/Cw1OczroU0b/) · [95](https://www.instagram.com/inventorusman/reel/CwuIv-GoQIN/) · [96](https://www.instagram.com/inventorusman/reel/Cwp-0qSMp1k/) · [97](https://www.instagram.com/inventorusman/reel/CwAHiwFIZZ8/) · [98](https://www.instagram.com/inventorusman/reel/Cv4gtxVoRJk/) · [99](https://www.instagram.com/inventorusman/reel/CtelogNodJa/) · [100](https://www.instagram.com/inventorusman/reel/Cs0De8EIvCM/)
