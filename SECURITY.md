# Security and privacy

Use this experimental version only with synthetic data in a disposable Hyprland session. A workspace alone does not isolate input devices, notifications or other apps. Never run it as root. Do not use it on logins, payments, private messages, browsers or password managers.

## What crosses the boundary

- **Local pointer and local commands:** after Pick and Share, `grim` reads a visible screen rectangle. Tesseract processes `--point` locally; deterministic local commands (`scroll`, `label`, `clear`, `click`, `press`, `type`) skip model inference altogether. No model fallback. A transparent window, notification or popup can expose pixels from another app.
- **Model sessions:** the configured provider (`pi`, `openai`, `ollama`, or `codex`) receives the task, recent context and selected images. `ollama` is restricted to loopback (`127.0.0.1`, `localhost`, `::1`) and sends no API key. `openai` requires HTTPS for non-loopback hosts, rejects URL credentials/queries/fragments and HTTP redirects, and reads `WAYMOTH_API_KEY` (only consulting `OPENAI_API_KEY` for `api.openai.com`). `codex` runs `codex app-server --stdio` in read-only sandbox mode with shell/web tools disabled, strips `*_API_KEY` from its environment, and rejects server-initiated tool calls. `--dry-run` does not make a remote provider offline. The host, provider and OS have their own retention policies.
- **Voice:** Record starts one microphone capture. An in-memory WAV goes to local voxtype; during VAD pauses, local Whisper may start speculatively and is aborted if speech resumes. A caller can receive the transcript; steering can include it in later model requests. Voice is not an emergency stop.
- **Local state:** use a private directory owned by your account, never a shared or untrusted `WAYMOTH_STATE_DIR`. The Unix socket and overlay state live there. A review can contain proposed text, a cropped target preview PNG and a one-use approval token (never written to daemon logs, status or MCP responses). Crashes can leave files behind. Other processes with your user privileges are not isolated. Explicit screenshots and MCP responses may outlive a session.

## When something looks wrong

Press **Stop** or run `waymoth stop`. A pending review expires without approval. Inspect the actual app before trying again. `waymoth shutdown` exits the daemon; neither command undoes delivered input. The overlay and CLI rely on the daemon and are not an independent emergency switch. A stalled compositor or daemon may require ending the disposable session from outside it.

Screen text and model instructions are untrusted. Window checks and image comparisons reduce stale clicks but cannot detect every change, especially after the last check. Browser exclusions are not a sandbox. See the [full threat model](BENCHMARK.md#safety-boundary).

## Reporting a suspected vulnerability

Do not post exploit details, screenshots, logs, keys, transcripts or personal data in a public issue. Use the repository’s **Security → Report a vulnerability** option if available. If it is unavailable, request a private reporting channel without disclosing details. Include the version, affected mode, expected and observed behaviour, and a minimal reproduction using synthetic data. There is no guaranteed response time.
