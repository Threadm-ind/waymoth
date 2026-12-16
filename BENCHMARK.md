# Evidence and limits · Waymoth 0.2.0

## What was measured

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

From the source root with the [test dependencies](CONTRIBUTING.md). The candidate runs below need no old checkout:

```sh
python3 -W default -m unittest discover -s tests
python3 -m tests.replay
python3 -m tests.idle
node --check waymoth/llm_bridge.mjs
# Optional Qt checks (paths shown for Arch Linux):
/usr/lib/qt6/bin/qmllint -I /usr/lib/qt6/qml waymoth/overlay_qml/*.qml
python3 tests/overlay_offscreen.py
```

The original measurement run included 44 focused tests, since expanded to 65 tests covering direct providers, `wlrctl` unprivileged input, cropped pointer review previews, deterministic local commands and speculative voice. The release checks also cover locating Pi outside the original machine and preserving detached daemon restrictions. A process-lifetime test closes a real disposable child while a proposal is pending, then checks revocation and descriptor cleanup. It does not test a production harness crash. This includes a scripted eight-input form workflow: scroll, navigate, enter text, fix a typo, tab, fill another field, drag to reorder and open a preview. The test checks the saved tuple and runs real local Tesseract on the final generated pixels. Other fixtures exercise unique versus duplicate OCR lines, manual completion, one-pixel drift, disabled execution modes, negative display origin and fractional scale, notification overlap, a change between proposal and approval, voice cancellation, redaction, no-approval expiry, malformed streams and key release. The actual Node bridge ran against a temporary fake `ModelRuntime`, including reported usage, truncation and disconnect. Scripted usage is not included in the measurements above.

`tests/overlay_offscreen.py` forces the Qt offscreen software backend, removes display and desktop environment bindings, renders the production Surface component at 1440×900, 800×600 and 390×844, checks bounds, highlight pixels and the emitted Stop and approval messages, and rejects clipped approval. This tests neither the real Quickshell layer mask nor compositor routing. The running parent MCP catalog still described 0.1 when inspected. Live Pi, Antigravity and T3 sessions were not reconfigured, restarted or run end-to-end.

## Why the original felt slow

The original daemon ran a local capture loop but did not stream video to a continuously perceiving model. Each request rebuilt a prompt and reprocessed up to two JPEGs. The ring could span session boundaries. A static 300 ms delay followed each input, including failed actions. A JPEG screenshot request grabbed PNG first, then JPEG. `ReqHandle` waited indefinitely on a queue. MCP could block Stop behind a long call. A persistent Node child already existed; that is not proof of a persistent provider connection.

The new path captures the invited visible region on demand. It compares lossless frame fingerprints locally, validates the target before and after capture, and checks the proposal again before input. A post-input observation looks for two equal samples after a change, bounded by the settle budget. It is a heuristic, not an app-ready event. Unchanged explicit waits yield instead of repeatedly sending the same screen. The previous frame is not a model cache: the Pi request is stateless, so omitting the current image would remove visual evidence. The retained context is the objective, at most four corrections, six recent action summaries, window class, geometry and current pointer if inside the region. No cross-session workflow learning.

`status --json` reports current phase, latest observation/preparation/first-delta/stream/review/input times where reached, first-action timing, request count, payload sizes, reported usage and number of metered requests. First-delta time includes any bridge startup, provider and transport delay. Review time is human time. A model's `done` is explicitly unverified. When metered requests are fewer than requests, token accounting is incomplete. For future live trials sum all reported input, output and cached usage, including failed attempts, and divide by independently verified successes. Do not infer image tokens or cost from bytes. No individual frame price or subscription conversion was measured.

## Safety boundary

- **Assets:** input authority, visible pixels, user intent, transcripts, microphone audio, credentials, local state and model allowance.
- **Threats:** misleading app content, mistaken predictions, competing controllers, stale targets, disconnection, leaked logs and cancellation races.
- **Boundaries:** MCP/CLI → private Unix socket → daemon → Quickshell review, Hyprland/grim, UInput/wtype, local voxtype and the existing Pi inference route.
- **Enforced here:** no work before local selection and sharing; no physical action without a fresh one-use review; one actor; generation cancellation; no countdown consent, runtime model override, arbitrary desktop-wide screenshot, automatic bridge retry or unreviewed batch. No model-generated approval command. Visible text and metadata are data, not authorisation. No raw turns, tasks or transcripts in new daemon log messages. No intentional screenshot archive except an explicit `shot` file. Audio uses an anonymous memory file. Overlay state can temporarily contain review text, a nonce, correction excerpts and explanations. Stop clears it; crashes can leave residue. The old logs were not purged.
- **Not covered:** malicious same-UID processes can read the private overlay file or directly access the OS. Browser class matching is a guardrail, not an OS sandbox. An app can change between the last check and input; a screen fingerprint cannot detect a changed handler with identical pixels. Wayland does not give this client guaranteed priority over physical keyboard input. Mouse monitoring is sampled, and paused reviews allow mouse movement to reach the controls. In-progress key releases, scroll ticks, drag drops or up to one typing chunk may already have reached an app. No global emergency hotkey was installed. A wedged compositor or daemon cannot be rescued by its own RPC. Do not use this for sensitive work.

A scope is the **visible rectangle**, not guaranteed window-only capture. The daemon rejects known browser and credential surfaces, overlapping clients and reported foreground layers. It can miss transient overlays and embedded browsers. It can also refuse benign hover changes, blinking carets or other animation. Markers use logical monitor-relative coordinates and expire; geometry changes invalidate scoped markers. It does not track a control through arbitrary scrolling, and the direct drawing route is not target-bound. The current review policy deliberately makes some tasks slower than 0.1.

## Public evidence and next experiments

1. [OpenAI announcement](https://openai.com/index/meet-skydive/) and [official interaction guide](https://help.openai.com/en/articles/20001745-using-skydive-on-your-mac) describe a Mac overlay, guidance, typing, voice, steering and mouse takeover. The [published diagram](https://images.ctfassets.net/kftzwdyauwt9/35OzUnA9owtrPsmfmbPxpu/d9ef0a7d9b3cd5f7edef946549aba5ec/meet-skydive-filmstrip-desktop-light.png?w=900&q=90&fm=webp) explicitly contrasts discrete requests with simultaneous video, audio and actions. The 17×/26× numbers are OpenAI's see-to-click comparison with its own older configuration. Its task comparison is roughly two versus eleven minutes. Neither is a benchmark of this project. I reviewed the public article, graphic and Help Center descriptions, not a live Mac run or a timed replay of the launch video. The [Terra safety appendix](https://deploymentsafety.openai.com/gpt-6-1-terra/skydive) describes synchronous monitoring unavailable in this bridge. There is no demonstrated parity.
2. [OSWorld 2.0](https://osworld-v2.xlang.ai/) motivates measuring real task state, not replaying coordinates and trusting a success message. The [GUI-JEV preprint](https://arxiv.org/abs/2611.35786v1) explores specialised grounded action prediction. It does not establish that a model change would help this ThinkPad. Prefer a deterministic local path for known targets rather than a second hidden reasoning model.
3. **Highest-value next trial:** in a disposable compositor with no personal data, compare `grim` against one explicitly selected, nonpersistent [ScreenCast portal](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html) window stream. Check backend support, overlay exclusion, teardown, scale and foreground input containment first. PipeWire can provide a persistent source without sending video to a provider. Sample on damage, keep one newest frame, and measure capture CPU, render readiness and energy separately. No new permissions or stream were enabled.
4. [AT-SPI components](https://gnome.pages.gitlab.gnome.org/at-spi2-core/libatspi/iface.Component.html) provide bounds and relationships, but bounds require visible and showing state. A scoped, read-only adapter should compare process, role, label, enabled/busy state and fresh geometry before presenting a target. Don't scrape the entire accessibility bus. For teaching, subscribe to an expected state change (“you selected Landscape”) rather than sending another screenshot on a timer. Only a positively identified low-risk native operation with an independent postcondition merits less review. Never learn reusable permissions from a recording.
5. **Voice:** the installed voxtype settings specify local Whisper `base.en` and push-to-talk. Current utterance detection uses a 0.85 s silence threshold and launches transcription after speech. It cannot interrupt at the first phoneme. Judge a future local streaming recogniser on stop recall, false stops and endpoint-to-text latency under fan noise. [Piper](https://github.com/OHF-Voice/piper1-gpl) is a local neural speech option, not installed here. [ElevenLabs](https://elevenlabs.io/docs/eleven-api/guides/how-to/best-practices/latency-optimization) quotes roughly 100–150 ms European WebSocket first byte for Flash; that is not total voice latency. [OpenAI Realtime](https://developers.openai.com/api/docs/guides/realtime/) supports turn-taking and barge-in but would be a different audio data path. Neither was activated. If approved, audition short, calm, interruptible cues only for teaching, exceptions and decisions. Never read sensitive screen text aloud by default.

**Next acceptance gate:** use one isolated, synthetic application on a disposable display. First prove local Pick → Share → OCR marker → Pause/Stop and cleanup without network. Then test one harmless click with independent state inspection, a moving target, manual takeover and failure during a held input. Only after a separate model-use decision measure real time-to-first-delta, token usage, task success, false blocks and total time including review. Do not grant unattended access based on these offline tests.
