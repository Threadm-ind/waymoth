"""Focused offline tests for unprivileged input, review preview, providers, fast-path and voice."""

from __future__ import annotations

import base64
import http.server
import io
import json
import os
import stat
import struct
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

from tests.replay import press, rig, start, turn
from waymoth import brain, capture, cli, config, mcp, protocol, voice
from waymoth.input_ctrl import InputController


class UnprivilegedInputTests(unittest.TestCase):
    def test_wlrctl_click_and_scroll_skip_uinput(self):
        ctrl = InputController()
        abort = threading.Event()
        calls = []

        class FakeProc:
            returncode = 0

            def __init__(self, cmd, **kw):
                calls.append((cmd, kw.get("stdin")))

            def __enter__(self):
                return self

            def __exit__(self, *a):
                pass

            def communicate(self, data=None, timeout=None):
                return (b"", b"")

            def poll(self):
                return 0

        with (
            patch.object(
                ctrl, "_init_devices", side_effect=AssertionError("uinput not needed")
            ),
            patch("waymoth.input_ctrl.shutil.which", return_value="/usr/bin/wlrctl"),
            patch("subprocess.Popen", FakeProc),
            patch.object(capture, "hypr_dispatch", return_value=(True, "ok")),
            ctrl.guarded(abort, lambda pixels: None),
        ):
            ctrl.click(120, 220, button="right", count=1)
            ctrl.scroll(dx=1, dy=2)

        cmds = [c[0] for c in calls]
        self.assertEqual(
            cmds,
            [
                ["wlrctl", "pointer", "click", "right"],
                ["wlrctl", "pointer", "scroll", "1", "0"],
                ["wlrctl", "pointer", "scroll", "1", "0"],
                ["wlrctl", "pointer", "scroll", "0", "1"],
            ],
        )

    def test_wlrctl_cancel_mid_scroll_stops_early(self):
        ctrl = InputController()
        abort = threading.Event()
        cmds = []

        class FakeProc:
            returncode = 0

            def __init__(self, cmd, **kw):
                cmds.append(cmd)
                abort.set()

            def __enter__(self):
                return self

            def __exit__(self, *a):
                pass

            def communicate(self, data=None, timeout=None):
                return (b"", b"")

            def poll(self):
                return 0

        with (
            patch("waymoth.input_ctrl.shutil.which", return_value="/usr/bin/wlrctl"),
            patch("subprocess.Popen", FakeProc),
            ctrl.guarded(abort, lambda pixels: None),
            self.assertRaises(InterruptedError),
        ):
            ctrl.scroll(dy=5)
        self.assertEqual(len(cmds), 1)

    def test_wtype_key_combo_without_uinput(self):
        ctrl = InputController()
        abort = threading.Event()
        cmds = []

        class FakeProc:
            returncode = 0

            def __init__(self, cmd, **kw):
                cmds.append(cmd)

            def __enter__(self):
                return self

            def __exit__(self, *a):
                pass

            def communicate(self, data=None, timeout=None):
                return (b"", b"")

            def poll(self):
                return 0

        with (
            patch.object(
                ctrl, "_init_devices", side_effect=AssertionError("uinput not needed")
            ),
            patch(
                "waymoth.input_ctrl.shutil.which",
                side_effect=lambda name: "/usr/bin/wtype" if name == "wtype" else None,
            ),
            patch("subprocess.Popen", FakeProc),
            ctrl.guarded(abort, lambda pixels: None),
        ):
            ctrl.key("CTRL+SHIFT+L")
            ctrl.key("?")
        self.assertEqual(
            cmds,
            [
                [
                    "wtype",
                    "-M",
                    "ctrl",
                    "-M",
                    "shift",
                    "-k",
                    "l",
                    "-m",
                    "shift",
                    "-m",
                    "ctrl",
                ],
                ["wtype", "-M", "shift", "-k", "slash", "-m", "shift"],
            ],
        )

    def test_doctor_passes_with_wlrctl_and_ollama_without_uinput_or_pi(self):
        available = {
            "hyprctl",
            "grim",
            "tesseract",
            "quickshell",
            "wtype",
            "voxtype",
            "parec",
            "wlrctl",
        }
        buf = io.StringIO()
        with (
            patch.dict(
                os.environ,
                {"WAYLAND_DISPLAY": "wayland-1", "WAYMOTH_PROVIDER": "ollama"},
                clear=True,
            ),
            patch.object(cli, "Client") as client,
            patch.object(
                cli.shutil,
                "which",
                side_effect=lambda name: (
                    f"/usr/bin/{name}" if name in available else None
                ),
            ),
            patch("os.access", return_value=False),
            patch.object(
                cli.config, "pi_root", side_effect=AssertionError("pi not needed")
            ),
            redirect_stdout(buf),
        ):
            client.return_value.ping.side_effect = cli.DaemonUnavailable("stopped")
            code = cli.main(["doctor"])
        out = buf.getvalue()
        self.assertEqual(code, 0, out)
        self.assertIn("wlrctl (unprivileged)", out)
        self.assertIn("ollama", out)
        self.assertIn("http://127.0.0.1:11434/v1/chat/completions", out)


class ReviewPreviewTests(unittest.TestCase):
    def test_review_preview_attached_for_pointer_actions_and_never_leaks(self):
        with rig() as (d, app):
            start(d, app)
            turn(d, app, '{"click":[140,130]}', approve=False)
            card = d.overlay.state["review"]
            preview = card.get("preview")
            self.assertIsInstance(preview, dict)
            self.assertTrue(preview["data"].startswith("data:image/png;base64,"))
            raw = base64.b64decode(preview["data"].split(",", 1)[1])
            im = Image.open(io.BytesIO(raw))
            self.assertEqual(im.size, (preview["w"], preview["h"]))
            self.assertTrue(0 <= preview["mx"] < preview["w"])
            self.assertTrue(0 <= preview["my"] < preview["h"])
            # Center pixel at target (140,130) is on the blue Enable button.
            r, _g, b = im.getpixel((preview["mx"], preview["my"]))
            self.assertGreater(b, r)
            # Preview bytes must never leak into status or daemon logs.
            self.assertNotIn("data:image/png", json.dumps(d.status()))
            self.assertNotIn("data:image/png", config.LOG_PATH.read_text())

            d.pause_session()
            self.assertIsNone(d.overlay.state["review"])

            d.resume_session()
            press(d)
            press(d)
            turn(d, app, '{"drag":[100,100,220,160]}', approve=False)
            drag_prev = d.overlay.state["review"]["preview"]
            self.assertIn("mx2", drag_prev)
            self.assertIn("my2", drag_prev)

            d.pause_session()
            d.resume_session()
            press(d)
            press(d)
            turn(d, app, '{"key":"TAB"}', approve=False)
            self.assertNotIn("preview", d.overlay.state["review"])


class _FakeOpenAIServer:
    def __init__(self):
        self.requests = []
        self.mode = "sse"
        parent = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                parent.requests.append(
                    {
                        "path": self.path,
                        "auth": self.headers.get("Authorization"),
                        "body": body,
                    }
                )
                if parent.mode == "redirect":
                    self.send_response(302)
                    self.send_header("Location", "http://127.0.0.1:9/evil")
                    self.end_headers()
                    return
                if parent.mode == "error":
                    self.send_response(401)
                    self.end_headers()
                    self.wfile.write(b'{"error":"bad key"}')
                    return
                if parent.mode == "json":
                    reply = json.dumps(
                        {
                            "choices": [
                                {
                                    "message": {
                                        "content": '{"done":"Observed locally"}'
                                    },
                                    "finish_reason": "stop",
                                }
                            ],
                            "usage": {
                                "prompt_tokens": 50,
                                "completion_tokens": 8,
                                "total_tokens": 58,
                            },
                        }
                    ).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(reply)))
                    self.end_headers()
                    self.wfile.write(reply)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                chunks = [
                    {"choices": [{"delta": {"content": '{"click":'}}]},
                    {
                        "choices": [
                            {
                                "delta": {"content": "[140,130]}"},
                                "finish_reason": "stop",
                            }
                        ]
                    },
                    {
                        "choices": [],
                        "usage": {
                            "prompt_tokens": 110,
                            "completion_tokens": 9,
                            "total_tokens": 119,
                            "prompt_tokens_details": {"cached_tokens": 30},
                        },
                    },
                ]
                for c in chunks:
                    self.wfile.write(("data: " + json.dumps(c) + "\n\n").encode())
                    self.wfile.flush()
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *a):
        self.server.shutdown()
        self.server.server_close()


FAKE_CODEX = f"""#!{sys.executable}
import json, os, sys

for line in sys.stdin:
    msg = json.loads(line)
    mid = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {{}}
    if method == "initialize":
        print(json.dumps({{"id": mid, "result": {{"server": "fake-codex"}}}}), flush=True)
    elif method == "initialized":
        pass
    elif method == "account/read":
        signed = os.environ.get("FAKE_SIGNED_IN", "1") == "1"
        acct = {{"type": "chatgpt"}} if signed else None
        print(json.dumps({{"id": mid, "result": {{"account": acct}}}}), flush=True)
    elif method == "thread/start":
        if any(k.endswith("_API_KEY") for k in os.environ):
            print(json.dumps({{"id": mid, "error": {{"message": "leaked api key"}}}}), flush=True)
            continue
        print(json.dumps({{"id": mid, "result": {{"thread": {{"id": "thr_1"}}}}}}), flush=True)
    elif method == "turn/start":
        print(json.dumps({{"id": mid, "result": {{"turn": {{"id": "turn_1"}}}}}}), flush=True)
        # Emit an unexpected server tool request first; Waymoth must reject it.
        print(json.dumps({{"id": 999, "method": "item/tool/call", "params": {{"tool": "shell"}}}}), flush=True)
        reply = json.loads(sys.stdin.readline())
        assert reply.get("id") == 999 and "error" in reply, reply
        print(json.dumps({{"method": "item/agentMessage/delta", "params": {{"threadId": "thr_1", "delta": '{{"say":"Hi"}}'}}}}), flush=True)
        print(json.dumps({{"method": "thread/tokenUsage/updated", "params": {{"threadId": "thr_1", "tokenUsage": {{"last": {{"input_tokens": 90, "output_tokens": 5, "total_tokens": 95}}}}}}}}), flush=True)
        print(json.dumps({{"method": "turn/completed", "params": {{"threadId": "thr_1", "turn": {{"id": "turn_1", "status": "completed"}}}}}}), flush=True)
"""


class ProviderTests(unittest.TestCase):
    def test_base_url_validation(self):
        self.assertEqual(
            config.validate_base_url("https://api.example.com/v1/"),
            "https://api.example.com/v1",
        )
        self.assertEqual(
            config.validate_base_url("http://127.0.0.1:11434/v1/", loopback_only=True),
            "http://127.0.0.1:11434/v1",
        )
        for bad in (
            "http://example.com/v1",
            "https://user:pass@example.com/v1",
            "https://example.com/v1?x=1",
            "https://example.com/v1#frag",
            "ftp://127.0.0.1/v1",
        ):
            self.assertRaises(ValueError, config.validate_base_url, bad)
        self.assertRaises(
            ValueError,
            config.validate_base_url,
            "https://ollama.example.com/v1",
            loopback_only=True,
        )

    def test_openai_sse_redirect_rejection_and_key_redaction(self):
        secret = "sk-super-secret-fixture-key"
        with _FakeOpenAIServer() as srv:
            env = {
                "WAYMOTH_PROVIDER": "openai",
                "WAYMOTH_BASE_URL": f"http://127.0.0.1:{srv.port}/v1",
                "WAYMOTH_API_KEY": secret,
                "WAYMOTH_MODEL": "google/gemini-4-neon",
            }
            with patch.dict(os.environ, env, clear=True):
                b = brain.Brain()
                events = list(
                    b.stream(
                        "sys",
                        "prompt",
                        [{"data": "AAAA", "mimeType": "image/jpeg"}],
                        model="google/gemini-4-neon",
                    )
                )
                deltas = "".join(e["text"] for e in events if e["type"] == "delta")
                self.assertEqual(deltas, '{"click":[140,130]}')
                self.assertEqual(events[-1]["reason"], "stop")
                self.assertEqual(
                    events[-1]["usage"],
                    {"input": 110, "output": 9, "totalTokens": 119, "cacheRead": 30},
                )
                self.assertEqual(srv.requests[-1]["auth"], f"Bearer {secret}")
                self.assertEqual(
                    srv.requests[-1]["body"]["model"], "google/gemini-4-neon"
                )

                # Redirects and HTTP errors must fail cleanly without leaking keys.
                for mode in ("redirect", "error"):
                    srv.mode = mode
                    err = list(
                        b.stream("sys", "prompt", [], model="google/gemini-4-neon")
                    )
                    self.assertEqual(err[-1]["type"], "error")
                    self.assertNotIn(secret, str(err))

    def test_ollama_loopback_end_to_end_in_daemon_share_route(self):
        with _FakeOpenAIServer() as srv:
            srv.mode = "json"
            env = {
                "WAYMOTH_PROVIDER": "ollama",
                "WAYMOTH_OLLAMA_URL": f"http://127.0.0.1:{srv.port}/v1",
                "WAYMOTH_MODEL": "ollama/qwen3-vl:2b-instruct",
                "WAYMOTH_API_KEY": "must-not-be-sent",
            }
            with patch.dict(os.environ, env, clear=True), rig() as (d, _app):
                d.brain = brain.Brain()
                d.start_session("What is on screen?", mode="watch")
                press(d)
                self.assertIn("local Ollama", d.overlay.state["review"]["detail"])
                press(d)
                d._actor_turn(d._session_gen)
                self.assertEqual(d.session["state"], "done")
                self.assertEqual(d.session["done_text"], "Observed locally")
                self.assertIsNone(srv.requests[-1]["auth"])
                self.assertEqual(
                    srv.requests[-1]["body"]["model"], "qwen3-vl:2b-instruct"
                )
                self.assertEqual(d.session["metrics"]["usage"]["totalTokens"], 58)

    def test_codex_app_server_streaming_and_security(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "codex"
            script.write_text(FAKE_CODEX)
            script.chmod(script.stat().st_mode | stat.S_IXUSR)
            env = {
                "WAYMOTH_PROVIDER": "codex",
                "WAYMOTH_CODEX": str(script),
                "WAYMOTH_MODEL": "codex/gpt-6.1-terra",
                "OPENAI_API_KEY": "must-not-reach-codex",
            }
            with patch.dict(os.environ, env, clear=True):
                b = brain.Brain()
                try:
                    events = list(
                        b.stream(
                            "sys",
                            "prompt",
                            [{"data": "AAAA", "mimeType": "image/jpeg"}],
                            model="codex/gpt-6.1-terra",
                            effort="low",
                        )
                    )
                    self.assertEqual(
                        "".join(e["text"] for e in events if e["type"] == "delta"),
                        '{"say":"Hi"}',
                    )
                    self.assertEqual(events[-1]["reason"], "stop")
                    self.assertEqual(events[-1]["usage"]["totalTokens"], 95)
                finally:
                    b.close()

            # Unsigned account fails explicitly with no fallback.
            with patch.dict(os.environ, {**env, "FAKE_SIGNED_IN": "0"}, clear=True):
                b = brain.Brain()
                with self.assertRaisesRegex(brain.BrainError, "codex login"):
                    b.start()


class LocalFastPathTests(unittest.TestCase):
    def test_parse_local_commands(self):
        self.assertEqual(
            protocol.parse_local_command("scroll down 4"),
            {"kind": "scroll", "params": {"dx": 0, "dy": 4}, "risky": False},
        )
        self.assertEqual(
            protocol.parse_local_command("Hey Waymoth, please scroll up a bit!"),
            {"kind": "scroll", "params": {"dx": 0, "dy": -2}, "risky": False},
        )
        self.assertEqual(
            protocol.parse_local_command("a little more", last_scroll=(0, 1)),
            {"kind": "scroll", "params": {"dx": 0, "dy": 2}, "risky": False},
        )
        self.assertIsNone(
            protocol.parse_local_command("a little more", last_scroll=None)
        )
        self.assertEqual(
            protocol.parse_local_command("label Check here at 20,30"),
            {
                "kind": "label",
                "params": {"text": "Check here", "x": 20, "y": 30},
                "risky": False,
            },
        )
        self.assertEqual(
            protocol.parse_local_command("press ctrl+l"),
            {"kind": "key", "params": {"combo": "CTRL+L"}, "risky": False},
        )
        self.assertEqual(
            protocol.parse_local_command("type Hello, world!"),
            {"kind": "type", "params": {"text": "Hello, world!"}, "risky": False},
        )
        self.assertIsNone(protocol.parse_local_command("Enable the blue setting once"))

    def test_local_label_and_clear_skip_model(self):
        with rig() as (d, _app):
            d.brain.stream = Mock(side_effect=AssertionError("model should not run"))
            d.start_session("label Print preview", mode="show")
            press(d)
            self.assertEqual(d.overlay.state["review"]["detail"], "local only")
            press(d)
            d._actor_turn(d._session_gen)
            self.assertEqual(d.session["state"], "done")
            self.assertEqual(d.session["metrics"]["requests"], 0)
            self.assertEqual(d.overlay.state["items"][0]["kind"], "label")
            self.assertEqual(d.overlay.state["items"][0]["text"], "Print preview")

            d.start_session("clear annotations", mode="show")
            press(d)
            press(d)
            d._actor_turn(d._session_gen)
            self.assertEqual(d.session["state"], "done")
            self.assertEqual(d.overlay.state["items"], [])

    def test_local_scroll_requires_review_and_supports_followup(self):
        with rig() as (d, _app):
            scrolls = []
            d.input.scroll = lambda **kw: scrolls.append(kw)
            d.brain.stream = Mock(side_effect=AssertionError("model should not run"))
            d.start_session("scroll down 4", mode="work")
            press(d)
            self.assertEqual(d.overlay.state["review"]["detail"], "local only")
            press(d)
            d._actor_turn(d._session_gen)
            self.assertEqual(d.session["phase"], "allow")
            self.assertIn("preview", d.overlay.state["review"])
            self.assertEqual(scrolls, [])

            # Pause before approval and resume: must still stay local only.
            d.pause_session()
            d.resume_session()
            press(d)
            self.assertEqual(d.overlay.state["review"]["detail"], "local only")
            press(d)
            d._actor_turn(d._session_gen)
            press(d)
            self.assertEqual(len(scrolls), 1)
            self.assertEqual(scrolls[0]["dy"], 4)
            self.assertEqual(d.session["phase"], "waiting_user")

            # Follow-up "a little more" reuses scroll direction with zero model calls.
            d.submit_prompt("a little more")
            press(d)
            self.assertEqual(d.overlay.state["review"]["detail"], "local only")
            press(d)
            d._actor_turn(d._session_gen)
            press(d)
            self.assertEqual(len(scrolls), 2)
            self.assertEqual(scrolls[1]["dy"], 2)
            self.assertEqual(d.session["metrics"]["requests"], 0)

    def test_local_fast_path_respects_mode_and_safety(self):
        with rig() as (d, _app):
            # In show mode, physical "scroll down" is never proposed as input.
            d.start_session("scroll down", mode="show")
            press(d)
            self.assertNotEqual(d.overlay.state["review"]["detail"], "local only")
            d.stop_session()

            # Unsafe shortcut fails explicitly instead of falling back to model.
            d.brain.stream = Mock(side_effect=AssertionError("no fallback"))
            d.start_session("press super+x", mode="do")
            press(d)
            press(d)
            d._actor_turn(d._session_gen)
            self.assertEqual(d.session["state"], "error")
            self.assertEqual(d.session["metrics"]["requests"], 0)


class SpeculativeVoiceTests(unittest.TestCase):
    def _pipe_proc(self, chunks):
        r_fd, w_fd = os.pipe()

        def feeder():
            try:
                for delay_s, payload in chunks:
                    if delay_s:
                        time.sleep(delay_s)
                    os.write(w_fd, payload)
            except OSError:
                pass
            finally:
                os.close(w_fd)

        threading.Thread(target=feeder, daemon=True).start()

        class FakeProc:
            def __init__(self):
                self.stdout = os.fdopen(r_fd, "rb", buffering=0)
                self._killed = False

            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.stdout.close()

            def poll(self):
                return 0 if self._killed else None

            def kill(self):
                self._killed = True

        return FakeProc()

    def test_speculative_whisper_reuses_early_transcript(self):
        loud = struct.pack("<800h", *([2000] * 800))
        quiet = b"\x00" * 1600
        # 50ms of speech followed by ~350ms silence (early_silence=0.10, silence_stop=0.25).
        proc = self._pipe_proc([(0.0, loud)] + [(0.04, quiet) for _ in range(10)])
        rec = voice.VoiceRecorder()
        calls = []

        def fake_transcribe(pcm, *, speculative=False):
            calls.append((speculative, len(pcm)))
            return "scroll down"

        with (
            patch.object(rec, "_start", return_value=proc),
            patch.object(rec, "transcribe", side_effect=fake_transcribe),
        ):
            text = rec.record_and_transcribe(
                silence_stop=0.25, early_silence=0.08, max_seconds=2
            )
        self.assertEqual(text, "scroll down")
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0][0])

    def test_resuming_speech_discards_early_speculative_run(self):
        loud = struct.pack("<800h", *([2000] * 800))
        quiet = b"\x00" * 1600
        proc = self._pipe_proc(
            [(0.0, loud)]
            + [(0.04, quiet) for _ in range(4)]  # triggers speculative at 0.08s
            + [(0.02, loud)]  # user keeps talking -> must abort early run
            + [(0.04, quiet) for _ in range(9)]  # final pause
        )
        rec = voice.VoiceRecorder()
        aborted = []
        calls = []

        def fake_transcribe(pcm, *, speculative=False):
            calls.append((speculative, len(pcm)))
            return "early" if len(calls) == 1 else "scroll down four"

        with (
            patch.object(rec, "_start", return_value=proc),
            patch.object(rec, "_abort_spec", side_effect=lambda: aborted.append(1)),
            patch.object(rec, "transcribe", side_effect=fake_transcribe),
        ):
            text = rec.record_and_transcribe(
                silence_stop=0.25, early_silence=0.08, max_seconds=3
            )
        self.assertEqual(text, "scroll down four")
        self.assertGreaterEqual(len(aborted), 1)
        self.assertGreaterEqual(len(calls), 2)
        self.assertGreater(calls[-1][1], calls[0][1])

    def test_mcp_summary_includes_provider(self):
        summary = mcp._summary(
            {
                "session": {
                    "id": 1,
                    "active": False,
                    "state": "idle",
                    "phase": "idle",
                    "provider": "ollama",
                    "model": "qwen3-vl:2b-instruct",
                    "effort": "low",
                },
                "seq": 0,
                "events": [],
            }
        )
        self.assertEqual(summary["structuredContent"]["session"]["provider"], "ollama")


if __name__ == "__main__":
    unittest.main()
