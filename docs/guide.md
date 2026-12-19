# Waymoth field guide

[Offline demo](../README.md#try-it-offline) · [Local lessons](lessons.md) · [Security](../SECURITY.md) · [Measurements](../BENCHMARK.md)

## Optional setup

The desktop path is experimental. Use only a disposable Hyprland session with synthetic data. Read the [limits](../SECURITY.md) first. If Python 3.11+ and Pillow 10.1+ are already installed you can run the demo directly from the source root. Otherwise the following setup uses a virtual environment and **downloads dependencies**. It doesn’t grant permissions or start the desktop controller.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
waymoth demo
```

`waymoth demo` works from the installed package. Only the additional `python3 -m tests.demo` regression replay needs a source checkout. The following desktop commands are **not part of the demo**: `run` can start the controller and overlay.

## Point at a label locally

Use a disposable Hyprland session with only synthetic data. You need `hyprctl`, `grim`, `quickshell` with its Qt 6 Wayland modules, and `tesseract` with English language data. Run the commands below from the activated environment. With system Python and no install, replace `waymoth` with `python3 -m waymoth.cli` from the source root.

```sh
waymoth --version
waymoth doctor --local
waymoth run 'Find Print preview' --local-only --point 'Print preview'
```

`doctor --local` checks paths, the display variable and packaged overlay files, not compositor permissions or OCR accuracy. Focus a non-sensitive native app with the exact line **Print preview** visible. Choose **Pick**, then **Share** only if the overlay says **local only**. Expect a box, not a click. Use **Stop** to cancel. Close an older daemon before using a different version; do not run two controllers on the same desktop.

The marker can follow one change between recognition and the check. If it moves again, try once the panel settles. Waymoth never moves a pending click to a new location.

## Choose a provider

Skip this for offline practice, hand-written local lessons, local pointing and recognised local commands. [Coaching from a goal](lessons.md#teach-from-one-image) needs one model turn per planning Share. For model guidance, set `WAYMOTH_PROVIDER` and `WAYMOTH_MODEL` **before** starting the controller. Stop and shut down an older instance first. `--model` and `--effort` check the running selection, they do not switch it. No automatic retry through another provider.

| Provider | Setup and destination |
|---|---|
| `pi` | Node.js ≥22.19 and authenticated `@earendil-works/pi-coding-agent`. Set `WAYMOTH_PI_ROOT` to the package root if needed. Pi routes to the selected model provider. |
| `ollama` | Local server at `WAYMOTH_OLLAMA_URL` (default `http://127.0.0.1:11434/v1`). Choose a vision model already served there. Loopback does not guarantee the server stays offline. |
| `openai` | OpenAI-compatible `/v1/chat/completions` via `WAYMOTH_BASE_URL` and `WAYMOTH_API_KEY`. Default base: `https://api.openai.com/v1`. Only use a trusted endpoint. Never put keys in commands, screenshots or issues. |
| `codex` | Signed-in Codex CLI, optionally selected with `WAYMOTH_CODEX`. Read-only app server. The service receives your prompt and images. |

For example, in a fresh shell with an existing Ollama setup:

```sh
export WAYMOTH_PROVIDER=ollama
export WAYMOTH_MODEL=qwen3-vl:2b-instruct
```

## Other optional capabilities

| For | Additional requirements |
|---|---|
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

The **local pointer** (`--point`) uses installed Tesseract, accepts one exact, case-sensitive line with word confidence at least 85, draws a box, and never falls back to inference. A duplicate, miss or uncertain match stops. Deterministic **local commands** (`label …`, `clear`, and in `do`/`work` modes `scroll down/up/left/right [N]`, `"a little more"` within 15 s of a local scroll, `click`, `press …`, `type …`) also skip model inference — the Share card displays **local only**, and physical commands still require **Allow once** review with pixel verification. Add `--local-only` when you mean **no inference**. Even after a correction, an unrecognised instruction or unsupported mode will stop before Share instead of becoming a model task. This also excludes Ollama. Without the flag, unmatched requests can use the selected image model after Share, including `--dry-run` (disables physical input only). `--expect-text` tests the visible line locally *before* inference on each observation. This can avoid a final model turn or recognise an already completed step. It proves only that text was seen, not that a message arrived, data persisted or a transaction cleared. Use a task-specific application check for those claims.

| Mode | What it can do |
|---|---|
| `watch` | Answer about an invited observation. No drawing or physical input. Not continuous surveillance. |
| `show` (default) | Explain and mark controls. No physical input. |
| `teach` | Ordinary guidance waits for Continue. `--lesson` uses local checks. `--coach` asks your selected provider to suggest the lesson first. None can send input. |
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

## Troubleshooting

- **The demo cannot import `tests` or `PIL`.** Start at the source root. Check `python3 -c 'import PIL; print(PIL.__version__)'` with the same interpreter. Use the optional setup above if needed.
- **Local point misses a line.** Check that `tesseract --list-langs` includes `eng`. Match case, punctuation and the entire line. Enlarge small text, remove duplicates and wait for animation to finish. Don’t lower the confidence threshold to make an action go through.
- **Pick refuses the window.** Use one focused native window on one display. Remove overlaps, popups and notifications. Keep the target below the top strip. If it still fails, Stop. Don’t bypass the visibility checks.
- **Share or Allow once is grey.** Wait for the short debounce. A clipped description, missing preview or screen too narrow to show it can block approval. Use a wider display or a shorter task, then start again. Never accept a broken preview.
- **A lesson pauses.** After 30 seconds, Continue requires a fresh Pick and Share. A manual lesson restarts. A coach can keep its place on the original target. Check [lesson design](lessons.md) for repeated or conflicting evidence.
- **The destination is wrong or the daemon is incompatible.** Stop. Shut down the old controller, verify its exit and check the launch environment. Don’t run two controllers or change providers to work around a failed request.

## Connect an MCP host

Configure a local stdio server in your host (for example Pi, Antigravity or T3 Code). Set the executable to the absolute path printed by `command -v waymoth` in the activated environment and pass `mcp` as its only argument. Use the host’s own configuration format. Reconnect and check that `waymoth_pause` and the `mode` field on `waymoth_run` appear. The host may retain tool responses. Host permissions still apply; never use this server to bypass foreground restrictions or control a browser.

For example:

- “Waymoth, use the local pointer to find the exact line Print preview. Don’t click or send an image.” → `waymoth_run` with `instruction`, `mode: show`, `point: Print preview`, `local_only: true`. Hand-written lesson triples are CLI-only. For an expressly invited planning request use `mode: teach` and `coach` set to the configured provider name. This can send one image after Share.
- “Teach me where to change orientation, one step at a time.” → `waymoth_run` in `teach`. “Actually, show me the other one.” → `waymoth_prompt`. “I'll take over.” → `waymoth_pause`.
- “Stop there.” → `waymoth_stop`, not another model turn. “What actually changed?” → `waymoth_status`, then an independent check, not a second actor.

`waymoth_run` returns on local review even if `wait_seconds` is set. Read `session.phase`, `reason`, `state`, `target`, `awaiting_user`, `verified`, `evidence`, `metrics` and `seq`. Pass `since_seq` and `limit` to `waymoth_status` to fetch only new events. A `done` message without evidence is a model report, not verification. Other tools: `waymoth_resume`, `waymoth_screenshot`, `waymoth_act`, `waymoth_annotate`, `waymoth_say`, `waymoth_listen`, `waymoth_log` (event kinds only). No MCP approval tool. Don't send passwords or secrets as prompts, arguments or speech.

## Implementation and settings

`cli.py` and `mcp.py` send one request per Unix socket connection via `client.py`. `daemon.py` serialises a single session, binds reviews to a generation and one-use capability and invalidates proposals on interruption. `safety.py` binds Hyprland window address, PID, class, workspace, monitor, transform, scale, geometry and permitted rectangle. `capture.py` obtains lossless regional pixels for local comparison, crops pointer review previews, and prepares one annotated JPEG in logical coordinates for a model turn. `brain.py` supports four configured providers: the persistent Pi Node bridge (`llm_bridge.mjs`), OpenAI-compatible HTTP SSE endpoints (`urllib.request`, HTTPS-only for remote hosts, redirects rejected), local loopback Ollama, and a persistent read-only `codex app-server --stdio` process. Text arrives incrementally; physical input waits for a normal end and strict validation. `input_ctrl.py` uses cancellable Hyprland moves, unprivileged `wlrctl` + `wtype` when available, and lazy UInput devices for `drag` or fallback. `overlay.py` publishes state to `overlay_qml/shell.qml`; the separate `Surface.qml` contains the click-through visuals and interactive bar. `voice.py` owns one microphone operation at a time with speculative pause-time transcription.

Provider defaults to `pi` (auto-selecting `openai` if `WAYMOTH_BASE_URL` is set, `ollama` for `ollama/*` models, or `codex` for `codex/*` models; override explicitly with `WAYMOTH_PROVIDER`). Model default for `pi` remains `openai-codex/gpt-6.1-terra` at `low` (for `ollama`: `qwen3-vl:2b-instruct`, for `codex`: `gpt-6.1-terra`, for `openai`: `gpt-4.1-mini`). The daemon reads provider, `WAYMOTH_MODEL` and `WAYMOTH_EFFORT` at launch. CLI flags only assert the configured selection. No request-time switches or automatic replacement. No model use in diagnostics, idle, local commands or local pointer mode. `WAYMOTH_MAX_STEPS` defaults to 40, `WAYMOTH_MAX_TOKENS` to 900, `WAYMOTH_IMAGE_MAX_WIDTH` to 1280, `WAYMOTH_CURSOR_SPEED` to 1, `WAYMOTH_SETTLE` to a 0.3-second post-input observation budget. The old continuous pump, adjustable multi-frame transmission and opt-out countdown are retired. `--no-confirm` is not supported. Disabled overlay means no sharing or input. State defaults to `~/.local/state/waymoth/` (`WAYMOTH_STATE_DIR` for isolation). Existing pre-upgrade files were not read or removed.

`lesson.py` matches the text you supplied, never actions. [Build a lesson](lessons.md) or [contribute a fixture](../CONTRIBUTING.md).
