# Waymoth

Find a control without handing over your mouse. The guide can highlight a line of text locally, explain a window with a vision model, or propose one click at a time for you to review. If the screen changes while you’re deciding, it discards the click.

**Experimental 0.2.0 for Linux and Hyprland.** The controls have been tested with synthetic windows, not end to end on a live Wayland desktop. Start with the offline demo. Read [what can go wrong](SECURITY.md) before sharing a window.

## Try it without sharing your screen

From the extracted source directory, use Python 3.11+ with Pillow 10.1+. If both are already available, go straight to `python3 -m tests.demo`. Otherwise, these commands create an isolated environment and download the Python dependencies. They do not configure desktop permissions or start a service.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
python -m tests.demo
```

The demo presents an **Enable** button, swaps it for **Delete** before a simulated approval, and checks that no click arrived. A fresh attempt succeeds only if the fake app records one click and the resulting pixels turn green. No display, microphone, Pi login, network or input device is used by the demo. Run it from the source tree; the installed command does not include test fixtures.

## Point at a label locally

Use a disposable Hyprland session with only synthetic data. You need `hyprctl`, `grim`, `quickshell` with its Qt 6 Wayland modules, and `tesseract` with English language data. Run the commands below from the activated environment. With system Python and no install, replace `waymoth` with `python3 -m waymoth.cli` from the source root.

```sh
waymoth --version
waymoth doctor --local
waymoth run 'Find Print preview' --point 'Print preview'
```

`doctor --local` checks paths, the display variable and packaged overlay files, not compositor permissions or OCR accuracy. Focus a non-sensitive native app with the exact line **Print preview** visible. Choose **Pick**, then **Share** only if the overlay says **local only**. Expect a box, not a click. Use **Stop** to cancel. Close an older daemon before using a different version; do not run two controllers on the same desktop.

## Optional capabilities

| For | Additional requirements |
|---|---|
| Model guidance | Choose one provider via `WAYMOTH_PROVIDER` at daemon launch: `pi` (default; Node.js ≥22.19 + authenticated `@earendil-works/pi-coding-agent` or `WAYMOTH_PI_ROOT`), `ollama` (local loopback server via `WAYMOTH_OLLAMA_URL`, default `http://127.0.0.1:11434/v1`, model e.g. `qwen3-vl:2b-instruct`), `openai` (any HTTPS OpenAI-compatible `/v1/chat/completions` gateway via `WAYMOTH_BASE_URL` + `WAYMOTH_API_KEY`), or `codex` (signed-in Codex CLI via `codex login` or `WAYMOTH_CODEX`). No silent fallback between providers. |
| Physical input | Unprivileged clicks, scrolling, typing and key combos work with `wlrctl` and `wtype` plus the Hyprland Lua cursor dispatcher (no `/dev/uinput` access required). Install `python -m pip install '.[input]'` with authorised `/dev/uinput` access only if you need `drag` or want the `evdev` fallback without `wlrctl`. Do not run the guide as root. |
| Local speech input | `parec` and `voxtype` configured for local Whisper. Voice is opt-in, one recording at a time, and starts local Whisper speculatively during the end-of-speech pause (discarding it if you keep speaking). |

`waymoth doctor` checks all of the above tools, so it can report missing optional features even when local pointing works. It does not sign in or test model availability. The daemon uses the model and effort selected at startup. Check the destination before sharing. **The following examples can send window pixels and prompts to your configured provider and incur charges. `--dry-run` prevents physical input, not inference.**

```sh
waymoth run 'What does this panel mean?' --mode watch
waymoth run 'Circle the layout menu' --mode show
waymoth run 'Teach me how to change the page orientation' --mode teach
waymoth run 'Set the preview to landscape' --mode work --speed 0.5
waymoth run 'Open the preview' --mode do --expect-text 'Print preview'
```

1. **Pick**: focus the intended app, then click Pick. No screenshot or inference until Share. Only use a non-sensitive, unobstructed window on one display. Don't use Waymoth for browsers or login, payment or password surfaces.
2. **Share**: check the app, workspace, display, visible rectangle and destination. The upper 76 logical pixels of the display are reserved for controls. `grim` captures pixels visible inside that rectangle, not a private compositor texture. Notifications, transparency and embedded content can expose other material. Use a disposable workspace with no private content. Decline by pressing Stop or letting the request expire.
3. **Review**: in do/work, read each proposed input, including the exact text or coordinates — pointer proposals also show a cropped pixel preview with a target crosshair inside the top bar (a broken preview disables approval). Press **Allow once** only if you know what it will do. This is not permission to send, buy, delete, install, publish or change settings without your explicit instruction. A stale, ambiguous, clipped or expired proposal must not be approved. Review expires after 20 seconds, selection/sharing after 30 seconds per step. Silence never means yes.
4. **Interrupt**: use the red **Stop** control or `waymoth stop` to revoke the current session. Pause discards the proposal. A correction or Continue requires a fresh selection and share, not replay of an old click. An input already delivered cannot be undone. The overlay is not a global hotkey.

The **local pointer** (`--point`) uses installed Tesseract, accepts one exact, case-sensitive line with word confidence at least 85, draws a box, and never falls back to inference. A duplicate, miss or uncertain match stops. Deterministic **local commands** (`label …`, `clear`, and in `do`/`work` modes `scroll down/up/left/right [N]`, `"a little more"` within 15 s of a local scroll, `click`, `press …`, `type …`) also skip model inference — the Share card displays **local only**, and physical commands still require **Allow once** review with pixel verification. Other `run` requests use the selected image model after Share, including `--dry-run` (disables physical input only). `--expect-text` tests the visible line locally *before* inference on each observation. This can avoid a final model turn or recognise an already completed step. It proves only that text was seen, not that a message arrived, data persisted or a transaction cleared. Use a task-specific application check for those claims.

| Mode | What it can do |
|---|---|
| `watch` | Answer about an invited observation. No drawing or physical input. Not continuous surveillance. |
| `show` (default) | Explain and mark controls. No physical input. |
| `teach` | Give a visual step and wait for you to practise. Ask to continue. No physical input. |
| `work` | Propose one reviewed action, then yield to you. |
| `do` | Propose one reviewed action at a time, automatically re-observe after input. No unattended execution. |

### Steering and one-shot commands

```sh
waymoth status --json
waymoth pause
waymoth prompt 'Actually show me the other option' --mode teach
waymoth resume
waymoth stop
waymoth shutdown
waymoth speed 0.5
waymoth act click 400 300
waymoth annotate circle 400 300 --r 36
waymoth say 'Check the preview first.'
waymoth clear
waymoth shot --out /path/to/an-unused-name.png
waymoth listen
waymoth listen --send
```

`act` is a pending **proposal** in global logical coordinates, not a success receipt. It cannot run alongside an active task. `move`, `click`, `drag`, `scroll`, `type`, `key` and `wait` remain available. Split multiline typing and Enter into separate reviews. Compound clicks are rejected. Unscoped `annotate` and `say` are display-only and cannot draw over an active task. `shot` requests a separate share and saves an exclusive new file; MCP returns an image to the caller instead. The caller may retain it. `prompt` never starts a session. For a normal attached `run` and new MCP task, Linux peer credentials and a pidfd bind the task to the calling process. Its exit revokes the session. `--detach` and a finite `--wait` leave the visible controls in charge after the CLI returns; a one-shot CLI `act` also returns before review. A living but stalled parent is not a process exit.

**Mic** or `listen` requests one local recording. Confirm Record. In an active session input is paused first. `listen --send` steers the task, otherwise `listen` returns the transcript. The MCP caller receives the transcript when it requests transcription. Local commands such as “stop”, “pause” and “continue” are handled after recognition, not by a cloud model. For an immediate stop use the red button, not speech. There is no permanent microphone, streaming ASR, speech synthesis or ElevenLabs integration. `parec` feeds an energy detector, then an anonymous memory WAV goes to the existing local `voxtype` Whisper configuration. No transcription fallback. Check `~/.config/voxtype/config.toml` (or `XDG_CONFIG_HOME`) for `engine = "whisper"` and `[whisper] mode = "local"`. The new memory-file path has not been validated against live speech.

## Connect an MCP host

Configure a local stdio server in your host (for example Pi, Antigravity or T3 Code). Set the executable to the absolute path printed by `command -v waymoth` in the activated environment and pass `mcp` as its only argument. Use the host’s own configuration format. Reconnect and check that `waymoth_pause` and the `mode` field on `waymoth_run` appear. The host may retain tool responses. Host permissions still apply; never use this server to bypass foreground restrictions or control a browser.

For example:

- “Waymoth, use the local pointer to find the exact line Print preview. Don’t click or send an image.” → `waymoth_run` with `instruction`, `mode: show`, `point: Print preview`.
- “Teach me where to change orientation, one step at a time.” → `waymoth_run` in `teach`. “Actually, show me the other one.” → `waymoth_prompt`. “I'll take over.” → `waymoth_pause`.
- “Stop there.” → `waymoth_stop`, not another model turn. “What actually changed?” → `waymoth_status`, then an independent check, not a second actor.

`waymoth_run` returns on local review even if `wait_seconds` is set. Read `session.phase`, `reason`, `state`, `target`, `awaiting_user`, `verified`, `evidence`, `metrics` and `seq`. Pass `since_seq` and `limit` to `waymoth_status` to fetch only new events. A `done` message without evidence is a model report, not verification. Other tools: `waymoth_resume`, `waymoth_screenshot`, `waymoth_act`, `waymoth_annotate`, `waymoth_say`, `waymoth_listen`, `waymoth_log` (event kinds only). No MCP approval tool. Don't send passwords or secrets as prompts, arguments or speech.

## Implementation and settings

`cli.py` and `mcp.py` send one request per Unix socket connection via `client.py`. `daemon.py` serialises a single session, binds reviews to a generation and one-use capability and invalidates proposals on interruption. `safety.py` binds Hyprland window address, PID, class, workspace, monitor, transform, scale, geometry and permitted rectangle. `capture.py` obtains lossless regional pixels for local comparison, crops pointer review previews, and prepares one annotated JPEG in logical coordinates for a model turn. `brain.py` supports four configured providers: the persistent Pi Node bridge (`llm_bridge.mjs`), OpenAI-compatible HTTP SSE endpoints (`urllib.request`, HTTPS-only for remote hosts, redirects rejected), local loopback Ollama, and a persistent read-only `codex app-server --stdio` process. Text arrives incrementally; physical input waits for a normal end and strict validation. `input_ctrl.py` uses cancellable Hyprland moves, unprivileged `wlrctl` + `wtype` when available, and lazy UInput devices for `drag` or fallback. `overlay.py` publishes state to `overlay_qml/shell.qml`; the separate `Surface.qml` contains the click-through visuals and interactive bar. `voice.py` owns one microphone operation at a time with speculative pause-time transcription.

Provider defaults to `pi` (auto-selecting `openai` if `WAYMOTH_BASE_URL` is set, `ollama` for `ollama/*` models, or `codex` for `codex/*` models; override explicitly with `WAYMOTH_PROVIDER`). Model default for `pi` remains `openai-codex/gpt-6.1-terra` at `low` (for `ollama`: `qwen3-vl:2b-instruct`, for `codex`: `gpt-6.1-terra`, for `openai`: `gpt-4.1-mini`). The daemon reads provider, `WAYMOTH_MODEL` and `WAYMOTH_EFFORT` at launch. CLI flags only assert the configured selection. No request-time switches or automatic replacement. No model use in diagnostics, idle, local commands or local pointer mode. `WAYMOTH_MAX_STEPS` defaults to 40, `WAYMOTH_MAX_TOKENS` to 900, `WAYMOTH_IMAGE_MAX_WIDTH` to 1280, `WAYMOTH_CURSOR_SPEED` to 1, `WAYMOTH_SETTLE` to a 0.3-second post-input observation budget. The old continuous pump, adjustable multi-frame transmission and opt-out countdown are retired. `--no-confirm` is not supported. Disabled overlay means no sharing or input. State defaults to `~/.local/state/waymoth/` (`WAYMOTH_STATE_DIR` for isolation). Existing pre-upgrade files were not read or removed.

## Contributing and licence

See [how to contribute](CONTRIBUTING.md), [measurements and limitations](BENCHMARK.md) and the [security policy](SECURITY.md).

Copyright © 2026 Alex Evoy. This program is free software under the [GNU General Public License, version 3 only](LICENSE) (`GPL-3.0-only`). You may redistribute and modify it under those terms. It comes without warranty. External tools, model weights and services are not included and have their own terms.
