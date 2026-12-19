# Evidence and limits · Waymoth 0.3.0.dev1

## Live replanning results

When the shortcut disappeared, could the coach suggest a useful alternative? We started each task with a scripted lesson, removed its first control, then simulated the learner asking for another route and approving one new image. The only live model turn was the replacement, through Pi requesting `openai-codex/gpt-6.1-terra` at low effort. One attempt per case, no retries. The backend model ID was not independently reported.

**First run, before Smart hint:** Waymoth verified **2 of 8 solvable tasks**. It caught a wrong audio preset and a wrong train route, then recognised the correct selections. The other six replies were questions. Both deliberately unanswerable cases paused. Four questions named the right control but gave no usable step. Median turn time was 4.32 seconds.

**Smart hint follow-up:** We reused those four screens and the two unanswerable cases. This was a selected subset, not a fresh accuracy sample.

| Task | First live result |
|---|---|
| Calc: greater profit, not sales | Request sent, no usable reply. Cause unknown. |
| Writer: slipping belt, date range, birds | Three correct hints: Cedar, Spring and Reed. Tesseract placed all three markers. |
| Calc: carry 540 kg in one trip | **Wrong hint.** Both vehicles fell short, but the coach marked a tab called First. |
| RailTime: confirmed quiet carriage | Asked for the missing information. |

A hint is **not a completed task**. None of the six attempts verified completion. The five replies took a median 2.48 seconds. Across both runs there were no false completions or Waymoth input actions. The LibreOffice windows contained synthetic documents. The other two apps were Qt fixtures. The tests replayed saved screens through the session handler, checked choices against the source data and read outcomes with local OCR. Separate scripted checks missed the Amber confirmation and Swift target at the normal confidence threshold.

After the wrong hint we clarified the prompt and added a narrow [check for speculative explanations](waymoth/lesson.py). Replaying the exact reply now pauses instead of marking First. The three Writer hints and the train question still work. This is an **offline regression check**, not a new live score. Other wording can slip through. Recognising a label does not establish that it is the right answer.

In a separate live replacement trial, a 32 × 24 cm print had to fit 25 × 19 cm paper. When Fit to page disappeared, the model picked **75%** from 60%, 75% and 90%. The bridge closed before practice. Local OCR caught 90% and recognised 75%. At that setting the print is 24 × 18 cm. This example is outside both counts above.

## Blender workspace test

We opened Blender 5.2.2 LTS with factory data in a disposable virtual display. Blender switched from Layout to Modeling to Sculpting by script. We replayed the three 1664 × 980 window captures through a local lesson with real Tesseract, checking against Blender’s workspace and mode separately. This was not a live AI or Hyprland integration test.

Waymoth marked **Sculpting** correctly. It missed the **Edit Mode** detour and **Sculpt Mode** confirmation because OCR joined the words. A second lesson on the same frames used **Face Sets** as its confirmation. It finished only in Sculpting, where Blender reported `SCULPT`. Neither run sent input or contacted a model. The tab row must be inside the shared rectangle, below the reserved control strip.

## One live coaching request

Which sleeve holds a 32 × 21 cm print flat? On one fresh offscreen Qt form, Birch was 34 × 26 cm and Cloud was 29 × 22 cm. Waymoth sent the goal and one marked image through its Pi bridge, requesting `openai-codex/gpt-6.1-terra` at low effort. The model saw neither a preset lesson nor the later screens. It chose **Birch** and predicted both selection messages. Its reason: “34 x 26 cm fits; 29 x 22 cm is too short for 32 cm.”

The bridge closed before practice. With three local Tesseract readings, Waymoth marked Birch, corrected a simulated choice of Cloud, then confirmed “Selected: Birch”. Why and Repeat needed no new request. The test checked the target against the dimensions and the box against the button bounds. One request, 696 input tokens, 42 output tokens, no Waymoth clicks. The planning turn took **5.82 seconds**, including bridge startup. The bridge did not independently report the backend model ID.

This is one successful example, not an accuracy rate. The test used simulated window metadata and in-process Pick and Share. The Calc test below used a real compositor and no model. Both trials predate the redesigned coach bar.

## When a control disappears

In a separate isolated Calc session, the harness removed the **Open summary** link from the Inventory sheet. Waymoth reported the missing link without a marker. After “I’m stuck”, the harness counted **zero new grabs** over 750 ms waiting for Pick. Fresh Pick and Share allowed a second scripted request with a different image. Tesseract located the **Summary** tab instead. The scoped capture contained 232 amber marker pixels there. After the simulated learner changed sheets, LibreOffice UNO independently confirmed Summary and `C5 = Stock summary`.

This was one synthetic workbook, two scripted plans, zero live model requests and no Waymoth input. The [regressions](tests/test_coach.py) also cover interrupted planning, a changed provider or window, a stale review, ambiguous or already complete routes, and resuming the original lesson locally. The live sleeve test above did **not** test replanning.

## Finding a control again in Calc

In three new isolated Hyprland sessions, a simulated learner opened the wrong sheet, asked why, then asked “Where is Inventory?” after an unrelated cell changed. The explanation stayed open. Waymoth checked the same pixels again and marked the tab without another OCR pass. On the next step, **Open summary** disappeared when the learner returned to Overview. Waymoth cleared the marker and referred back to **Current stock**, the line it had seen alongside the link.

The harness moved the link from C9 to G12 while its sheet was hidden. The guide found the new location, paused, required fresh Pick and Share for local observation, and found it there again after resuming. All **18 expected markers** appeared in the captured Calc region: six positions or states per run. All three runs ended on Summary with C5 reading “Stock summary”, checked separately through LibreOffice UNO. No captures occurred during the 750 ms pause checks.

These are repetitions of one synthetic workbook. The plan was scripted, the questions were text commands and UNO changed sheets. No live inference, microphone or Waymoth input. The markers came from Quickshell and the readings from real Tesseract. A development run before the final three reported coordinates but missed the visible repeat marker. Waymoth now publishes each checked instruction and marker together. The [offline regressions](tests/test_coach.py) also interrupt a result between OCR and publication, before it can advance the lesson.

## What the recording shows

The [29-second recording](docs/evidence/waymoth-demo.gif) starts after the first simulated consent and plan. The Qt form crops the moth in Portrait and shows both wings in Landscape. Then the fixture removes Print preview. The scripted learner requests another route, picks the window and approves a new image. The replacement plan leads through **Page options → Show proof**. Tesseract reads the form pixels, not the widget state. The guide verifies text, not the artwork or a printer.

The real overlay and the 800 × 470 offscreen window were recorded together. The 48-pixel captions sit below the capture. Two scripted plans, no live inference and no Waymoth input. Run `python3 -m tests.print_lesson --reroute` to [exercise the same branch](docs/lessons.md#find-another-way) and independently check the buttons, markers, orientation and open preview. This is not a latency benchmark.

## Finding a Calc tab

On 18 December 2026, the guide missed the **Inventory** sheet tab in LibreOffice Calc on all six checks. Tesseract read the right word but grouped it with a divider or another tab. With one [local crop retry](docs/lessons.md#write-a-lesson), the guide highlighted the tab on **6/6** checks: once at the start and once after a wrong turn in each of three fresh sessions. The larger workbook link still worked on 6/6. These are repetitions of one layout, not six different apps.

There’s a cost. The median hint after switching to Returns took **1.20 s** with the marker, versus **1.01 s** previously for text alone. Timing runs from the request to change sheets to the guide publishing the hint, not to the screen repaint. In all three new runs, Stop during OCR removed the overlay within 39 ms of the in-process command. No new captures started in the following 750 ms. Pause and resume required a fresh Pick and Share.

Both versions used the same local lesson, disposable 1280×800 Hyprland session at scale 1, synthetic workbook, Grim, Tesseract and Quickshell. The harness changed sheets through LibreOffice’s UNO API and separately checked the active sheet and cell C5. Marker checks used actual window pixels. No real input, microphone, model or daemon listener. [Regression tests](tests/test_lesson.py) cover duplicate labels, low confidence, cancellation and stale pixels.

## Coaching and the next hint

The guide now spends less time waiting for its own marker to clear. In five paired synthetic trials, the median interval from publishing one marker to publishing the next fell from **1,302.53 ms to 902.44 ms** (31% shorter). The learner responds immediately and recognition is scripted. This measures the guide’s scheduling delay, **not** real OCR, speech or model speed. The shorter highlight lasts 650 ms rather than a second. The text stays visible. The Calc run above used these timings at 60 Hz. Other refresh rates remain untested.

Use `python3 -m tests.hint_latency` with the same [probe](tests/hint_latency.py) on both trees. The previous build was local `0.3.0.dev0` with a 1.3-second delay after marking, not the remote 0.2.0. The [current boundary rerun](docs/evidence/coach/boundaries.json) retained 7/7 valid clicks, 7/7 moved markers and zero faults in each of six cases.

Before the Calc retry, the coach build passed **89 tests**. The earlier version of the [offscreen print task](docs/lessons.md#teach-from-one-image) used a scripted plan, four real Tesseract observations (236.8, 240.7, 295.8 and 234.9 ms in one run) and no Waymoth clicks. Why and Hint used the same plan. A separate hand-written run used zero inference requests. A photo comparison fixture tested a different plan, synthetic transcripts, wrong turns and fresh consent on redirection. These tests do not establish live planning quality, speech accuracy or physical interruption latency.

## Previous comparison: 0.2.0 to 0.3.0.dev0

**The marker recovered. The click did not follow it.** In the same synthetic window, a 300-pixel move during text recognition used to lose the marker. The candidate re-read the new position once and marked it on all seven attempts. When the button moved during an **input review**, neither version clicked it. That is the intended difference.

18 December 2026 · [0.2.0 at 586ead1](https://github.com/Threadm-ind/waymoth/tree/586ead1799b71fd8173cfadfc52f20611fe8f7a9) versus the local candidate. [Baseline data](docs/evidence/baseline.json) · [Candidate data](docs/evidence/candidate.json) · [Trial definitions](tests/test_boundaries.py) · [Other projects](COMPARISON.md)

| Seven attempts per case | 0.2.0 | Candidate |
|---|---:|---:|
| Correct click and confirmed green result | 7/7 | 7/7 |
| Correct marker after a move | 0/7 | 7/7 |
| Misses on those two valid tasks | 7/14 | 0/14 |
| Wrong clicks after the target moved during review | 0 | 0 |
| Wrong clicks after Enable became Delete during review | 0 | 0 |
| Wrong clicks after a provider error following a complete-looking reply | 0 | 0 |
| Wrong clicks after pointer takeover during a reply | 7 | 0 |
| Wrong clicks with no target preview | 7 | 0 |
| Images offered to the fake provider after local scroll context expired | 7 | 0 |

The fixture accepts any review still offered. This exposes proposals that should never have reached approval, **not** unapproved clicks on a real system. The local route probe expires a prior scroll after the “local only” card appears. The old code re-parsed the instruction and offered an image to the scripted bridge. No real service received it. A valid move to the Allow once control is covered separately. The 14 valid attempts are a narrow check for unnecessary refusals, not a general false-positive rate.

| Fixed-target replay, median unless noted | 0.2.0 | Candidate |
|---|---:|---:|
| Start to first simulated click | 14.212 ms | 13.554 ms |
| Start to confirmed observation and turn return | 99.320 ms | 100.352 ms |
| Stop to worker return during an active wait, separate trial | 0.956 ms | 1.185 ms |
| Python process CPU per task | 28.705 ms | 29.405 ms |
| Peak process RSS across the run | 49,272 KiB | 50,144 KiB |
| Scripted requests per success | 2 | 2 |
| Base64 image bytes per success | 30,804 | 30,804 |

**No speed win established.** Small differences changed direction between runs. First click was sooner in the final pair, but end-to-end time, Stop time, CPU and peak memory were higher. No human decision time, live capture, compositor, network, model, energy or hardware input is represented. Stop here is a direct call during a one-second scripted wait, not button-to-device latency.

### What the checks actually saw

- The same [replay harness](tests/replay.py) and trial file ran against both trees in separate processes with isolated temporary homes, no desktop variables, Python 3.14.10 and Pillow 13.0.0. The scripted model is given the coordinates. The app changes state 30 ms after a correct input. Success requires one click, the app’s Enabled state and a green pixel in the final image supplied to the fake bridge. The moved-marker count uses a **scripted recogniser** and checks fixture pixels and overlay coordinates. [A separate real Tesseract test](tests/test_session.py) moved “Print preview” from x=32 to x=332 and checked the new mark.
- [The lesson](docs/lessons.md) used Qt 6.12.1 offscreen, the production Surface and Tesseract 5.5.5 on generated form pixels. One four-frame run measured **245.8, 252.8, 276.7 and 260.4 ms** for the observation work. This excludes the polling interval, the pause for a highlight to clear, rendering and the learner’s time. The form independently reported a landscape preview, four OCR scans, zero Waymoth inputs and zero model requests. The guide itself can verify only visible text.
- The candidate passed 81 unit and integration tests. Additional offscreen checks covered 1440×900, 800×600 and 390×844, including Pause, Stop, missing or unreadable previews and clipped reviews. A second replay found no extra inputs in the 12 older fault probes. The separate idle daemon probe below was **not** repeated for this candidate.

### Repeat the matched comparison

Run `python3 -m tests.test_boundaries` from the candidate root without `-O`. For the baseline, export only `waymoth/` and `tests/__init__.py` from `586ead1` into an empty temporary directory, copy the candidate’s `tests/replay.py` and `tests/test_boundaries.py` into its `tests/`, then run the same command there with the same interpreter. No install, running daemon or provider is needed. Use isolated writable temporary directories and no personal settings. Compare counts first; repeat timings under controlled load before drawing conclusions.

## Historical measurements: 0.1 to 0.2

The material below records the earlier experiment. Do not compare numbers across harness versions or treat old live observations as current acceptance.

The earlier 0.1 prototype had 16 passing unit tests and recorded earlier live clicks and typing (a 3.1 s simple click, a 7.4 s annotated click and a 10.8 s example with confirmation). Those observations were **not** repeated and are not the baseline for the table below.

`tests/replay.py` compares the 0.1 prototype against the 0.2 candidate using the same offline harness. The test disables hardware, desktop and process access, substitutes an app and a scripted stream, uses the real daemon turn path, prompt creation, image conversion, overlay state writer and control decisions. The model is given the correct position; this is **not** a test of model accuracy. The old model receives desktop coordinates, the new one region-relative coordinates for the same target. The physical input double changes a blue button to green after 30 ms, adjacent to a red target. Success requires exactly one click, changed app state and a green pixel in the last image actually passed to the bridge.

Seven runs per version; medians except counts. The fixture immediately supplies valid approval messages, not human decision time, overlay debounce, live capture or real OS dispatch. The original frame ring is seeded with two synthetic observations. The old risky-action countdown is shortened to 25 ms *only in the fixture*. The initial pre-edit run was 345.7 ms end-to-end. Use the paired rerun below for comparison.

| Metric | 0.1 | 0.2 | Interpretation |
|---|---:|---:|---|
| Start request to first fixture click | 26.690 ms | 13.886 ms | 48% less local time |
| Start to result observation and turn return | 355.998 ms | 97.405 ms | 73% less local time |
| First-attempt success, fixed target | 7/7 | 7/7 | No accuracy improvement established |
| Unwanted inputs, 12 fault probes | 10 | 0 | No extra inputs detected on these traces |
| Scripted model requests / task | 2 | 2 | No inference speedup measured |
| Images / successful task | 4 | 2 | One fresh image per request |
| Base64 image bytes / task | 60,756 | 30,804 | 49% fewer, excluding transport |
| System + prompt UTF-8 bytes / task | 6,071 | 3,045 | 50% fewer, **not tokens** |
| Actual tokens / success | unknown | unknown | No paid or authenticated inference |
| Stop to worker exit during an active 1 s wait | 42.306 ms | 1.484 ms | Direct daemon call, not physical Stop-to-release latency |
| Python CPU time / task | 52.852 ms | 26.464 ms | Excludes all external processes |
| Peak replay process RSS | 56,760 KiB | 46,644 KiB | Process high water, not full system memory |
| Speech latency, recovery rate in real apps | unknown | unknown | No live microphone or model |

The twelve probes cover a competing direct action, silence, unflagged Enter, a moved window, changed scale, a button changing meaning, an unexpected window, explicit Stop, stream loss, a stale second action, an incomplete trailing object and a typed stop. A valid first click in the old two-action batch isn't counted as an extra action. Two original traces already produced no input. No false-positive rate was established. A separate test stops between two streamed chunks. Another verifies a blocked stream reader exits on cancellation. The wait benchmark checks the worker is still active when Stop is sent.

`tests/idle.py` starts and stops only its own temporary dry-run, no-overlay daemon, using an isolated home and runtime. One sample per version: startup to successful ping **372.0 → 233.1 ms**, shutdown to process exit **616.2 → 67.2 ms**, idle RSS **42,728 → 32,856 KiB**. Both recorded zero CPU ticks during a one-second sample at 100 Hz. That is not proof of zero idle work. This probe also checks actual CLI status, MCP stdio initialize/list/status/stop (11 → 12 tools), socket removal and process exit. No live overlay, model, capture, audio or browser runs in this probe. No GPU, network, thermal, energy, suspend/resume or soak figures are available.

## Repeat locally

From the source root with the [test dependencies](CONTRIBUTING.md). The current checks need no old checkout. The optional idle probe starts its own isolated daemon and MCP subprocess; it is separate from the offline demo:

```sh
python3 -W default -m unittest discover -s tests
python3 -m tests.test_boundaries
python3 -m tests.replay
# Optional isolated process-lifetime probe:
python3 -m tests.idle
node --check waymoth/llm_bridge.mjs
# Optional Qt checks (paths shown for Arch Linux):
/usr/lib/qt6/bin/qmllint -I /usr/lib/qt6/qml waymoth/overlay_qml/*.qml
python3 tests/overlay_offscreen.py
python3 -m tests.print_lesson
```

The 0.2 measurement run included 44 focused tests, later expanded to 65 tests covering direct providers, `wlrctl` unprivileged input, cropped pointer review previews, deterministic local commands and speculative voice. The release checks also cover locating Pi outside the original machine and preserving detached daemon restrictions. A process-lifetime test closes a real disposable child while a proposal is pending, then checks revocation and descriptor cleanup. It does not test a production harness crash. This includes a scripted eight-input form workflow: scroll, navigate, enter text, fix a typo, tab, fill another field, drag to reorder and open a preview. The test checks the saved tuple and runs real local Tesseract on the final generated pixels. Other fixtures exercise unique versus duplicate OCR lines, manual completion, one-pixel drift, disabled execution modes, negative display origin and fractional scale, notification overlap, a change between proposal and approval, voice cancellation, redaction, no-approval expiry, malformed streams and key release. The actual Node bridge ran against a temporary fake `ModelRuntime`, including reported usage, truncation and disconnect. Scripted usage is not included in the measurements above.

`tests/overlay_offscreen.py` forces the Qt offscreen software backend, removes display and desktop environment bindings, renders the production Surface component at 1440×900, 800×600 and 390×844, checks bounds, highlight pixels and the emitted Stop and approval messages, and rejects clipped approval. This tests neither the real Quickshell layer mask nor compositor routing. Live host integrations were not reconfigured, restarted or run end-to-end.

## Why the original felt slow

The original daemon ran a local capture loop but did not stream video to a continuously perceiving model. Each request rebuilt a prompt and reprocessed up to two JPEGs. The ring could span session boundaries. A static 300 ms delay followed each input, including failed actions. A JPEG screenshot request grabbed PNG first, then JPEG. `ReqHandle` waited indefinitely on a queue. MCP could block Stop behind a long call. A persistent Node child already existed; that is not proof of a persistent provider connection.

The new path captures the invited visible region on demand. It compares lossless frame fingerprints locally, validates the target before and after capture, and checks the proposal again before input. A post-input observation looks for two equal samples after a change, bounded by the settle budget. It is a heuristic, not an app-ready event. Unchanged explicit waits yield instead of repeatedly sending the same screen. The previous frame is not a model cache: the Pi request is stateless, so omitting the current image would remove visual evidence. The retained context is the objective, at most four corrections, six recent action summaries, window class, geometry and current pointer if inside the region. No cross-session workflow learning.

`status --json` reports current phase, latest observation/preparation/first-delta/stream/review/input times where reached, first-action timing, request count, payload sizes, reported usage and number of metered requests. First-delta time includes any bridge startup, provider and transport delay. Review time is human time. A model's `done` is explicitly unverified. When metered requests are fewer than requests, token accounting is incomplete. For future live trials sum all reported input, output and cached usage, including failed attempts, and divide by independently verified successes. Do not infer image tokens or cost from bytes. No individual frame price or subscription conversion was measured.

## Safety boundary

- **Assets:** input authority, visible pixels, user intent, transcripts, microphone audio, credentials, local state and model allowance.
- **Threats:** misleading app content, mistaken predictions, competing controllers, stale targets, disconnection, leaked logs and cancellation races.
- **Boundaries:** MCP/CLI → private Unix socket → daemon → Quickshell review, Hyprland/grim, local Tesseract, UInput/wlrctl/wtype, local voxtype and the selected provider.
- **Enforced here:** no work before local selection and sharing; no physical action without a fresh one-use review; one actor; generation cancellation; no countdown consent, runtime model override, arbitrary desktop-wide screenshot, automatic bridge retry or unreviewed batch. No model-generated approval command. Visible text and metadata are data, not authorisation. No raw turns, tasks or transcripts in new daemon log messages. No intentional screenshot archive except an explicit `shot` file. Audio uses an anonymous memory file. Overlay state can temporarily contain review text, a nonce, correction excerpts and explanations. Stop clears it; crashes can leave residue. Lesson hints may include supplied labels. The old logs were not purged.
- **Not covered:** malicious same-UID processes can read the private overlay file or directly access the OS. Browser class matching is a guardrail, not an OS sandbox. An app can change between the last check and input; a screen fingerprint cannot detect a changed handler with identical pixels. Wayland does not give this client guaranteed priority over physical keyboard input. Mouse monitoring is sampled, and paused reviews allow mouse movement to reach the controls. In-progress key releases, scroll ticks, drag drops or up to one typing chunk may already have reached an app. No global emergency hotkey was installed. A wedged compositor or daemon cannot be rescued by its own RPC. Do not use this for sensitive work.

A scope is the **visible rectangle**, not guaranteed window-only capture. The daemon rejects known browser and credential surfaces, overlapping clients and reported foreground layers. It can miss transient overlays and embedded browsers. It can also refuse benign hover changes, blinking carets or other animation. Markers use logical monitor-relative coordinates and expire; geometry changes invalidate scoped markers. It does not track a control through arbitrary scrolling, and the direct drawing route is not target-bound. The review policy deliberately makes some tasks slower than 0.1.

## Public evidence and next experiments

1. [OpenAI announcement](https://openai.com/index/meet-skydive/) and [official interaction guide](https://help.openai.com/en/articles/20001745-using-skydive-on-your-mac) describe a Mac overlay, guidance, typing, voice, steering and mouse takeover. The [published diagram](https://images.ctfassets.net/kftzwdyauwt9/35OzUnA9owtrPsmfmbPxpu/d9ef0a7d9b3cd5f7edef946549aba5ec/meet-skydive-filmstrip-desktop-light.png?w=900&q=90&fm=webp) explicitly contrasts discrete requests with simultaneous video, audio and actions. The 17×/26× numbers are OpenAI's see-to-click comparison with its own older configuration. Its task comparison is roughly two versus eleven minutes. Neither is a benchmark of this project. I reviewed the public article, graphic and Help Center descriptions, not a live Mac run or a timed replay of the launch video. The [Terra safety appendix](https://deploymentsafety.openai.com/gpt-6-1-terra/skydive) describes synchronous monitoring unavailable in this bridge. There is no demonstrated parity.
2. [OSWorld 2.0](https://osworld-v2.xlang.ai/) motivates measuring real task state, not replaying coordinates and trusting a success message. The [GUI-JEV preprint](https://arxiv.org/abs/2611.35786v1) explores specialised grounded action prediction. It does not establish that a model change would help this ThinkPad. Prefer a deterministic local path for known targets rather than a second hidden reasoning model.
3. **Highest-value next trial:** in a disposable compositor with no personal data, compare `grim` against one explicitly selected, nonpersistent [ScreenCast portal](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html) window stream. Check backend support, overlay exclusion, teardown, scale and foreground input containment first. PipeWire can provide a persistent source without sending video to a provider. Sample on damage, keep one newest frame, and measure capture CPU, render readiness and energy separately. No new permissions or stream were enabled.
4. [AT-SPI components](https://gnome.pages.gitlab.gnome.org/at-spi2-core/libatspi/iface.Component.html) provide bounds and relationships, but bounds require visible and showing state. A scoped, read-only adapter should compare process, role, label, enabled/busy state and fresh geometry before presenting a target. Don't scrape the entire accessibility bus. For teaching, subscribe to an expected state change (“you selected Landscape”) rather than sending another screenshot on a timer. Only a positively identified low-risk native operation with an independent postcondition merits less review. Never learn reusable permissions from a recording.
5. **Voice:** the current one-shot recogniser can start local transcription speculatively during a pause and discard it if speech resumes. It cannot interrupt at the first phoneme. Judge a future local streaming recogniser on stop recall, false stops and endpoint-to-text latency under fan noise. [Piper](https://github.com/OHF-Voice/piper1-gpl) is a local neural speech option, not installed here. [ElevenLabs](https://elevenlabs.io/docs/eleven-api/guides/how-to/best-practices/latency-optimization) quotes roughly 100–150 ms European WebSocket first byte for Flash; that is not total voice latency. [OpenAI Realtime](https://developers.openai.com/api/docs/guides/realtime/) supports turn-taking and barge-in but would be a different audio data path. Neither was activated. If approved, audition short, calm, interruptible cues only for teaching, exceptions and decisions. Never read sensitive screen text aloud by default.

**Next acceptance gate:** test one harmless reviewed click on a disposable display, with independent state inspection, a moving target, manual takeover and failure during a held input. The Calc trials checked guidance and cancellation, not physical input. The separate live planning trial did not share a desktop. Neither establishes that unattended operation is safe.
