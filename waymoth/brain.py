"""LLM backends: Pi Node bridge, OpenAI-compatible HTTP, local Ollama, and Codex CLI."""

from __future__ import annotations

import http.client
import json
import os
import queue
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import suppress

from . import __version__, config


class BrainError(RuntimeError):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        with suppress(OSError):
            fp.close()
        raise urllib.error.URLError("Redirect rejected")


_HTTP_OPENER = urllib.request.build_opener(_NoRedirect())


def _normalize_usage(raw: dict | None) -> dict | None:
    if not isinstance(raw, dict):
        return None
    out: dict[str, int] = {}
    mapping = {
        "prompt_tokens": "input",
        "input_tokens": "input",
        "input": "input",
        "completion_tokens": "output",
        "output_tokens": "output",
        "output": "output",
        "total_tokens": "totalTokens",
        "totalTokens": "totalTokens",
        "cacheRead": "cacheRead",
        "cached_input_tokens": "cacheRead",
    }
    for src, dst in mapping.items():
        val = raw.get(src)
        if type(val) is int:
            out[dst] = val
    details = raw.get("prompt_tokens_details") or raw.get("input_tokens_details")
    if isinstance(details, dict) and type(details.get("cached_tokens")) is int:
        out.setdefault("cacheRead", details["cached_tokens"])
    return out or None


class _CodexTransport:
    """Persistent `codex app-server --stdio` JSON-RPC client (no shell/tools)."""

    def __init__(self, log=None):
        self._log = log or (lambda *a: None)
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._rpc_seq = 0
        self._pending: dict[int, tuple[threading.Event, list]] = {}
        self._threads: dict[str, dict] = {}
        self._active: dict[str, tuple[str, str | None]] = {}

    def _send(self, msg: dict) -> None:
        proc = self._proc
        if proc is None or proc.poll() is not None or proc.stdin is None:
            raise BrainError("Codex bridge closed")
        with self._lock:
            proc.stdin.write(json.dumps(msg) + "\n")
            proc.stdin.flush()

    def _request(
        self, method: str, params: dict, timeout: float = 30.0, cancel=None
    ) -> dict:
        with self._lock:
            self._rpc_seq += 1
            req_id = self._rpc_seq
            done = threading.Event()
            box: list = []
            self._pending[req_id] = (done, box)
        try:
            self._send({"id": req_id, "method": method, "params": params})
            deadline = time.monotonic() + timeout
            while not done.wait(0.025):
                if (cancel and cancel.is_set()) or time.monotonic() > deadline:
                    raise BrainError(f"Codex request timed out: {method}")
            if not box:
                raise BrainError("Codex bridge exited")
            msg = box[0]
            if "error" in msg:
                raise BrainError("Codex request rejected")
            return msg.get("result") or {}
        finally:
            with self._lock:
                self._pending.pop(req_id, None)

    def start(self, timeout: float = 30.0, cancel=None) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return
        binary = config.codex_binary()
        if not binary:
            raise BrainError("Codex CLI not found. Install codex or set WAYMOTH_CODEX.")
        env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
        cmd = [
            binary,
            "app-server",
            "--stdio",
            "-c",
            'web_search="disabled"',
            "-c",
            "features.shell_tool=false",
            "-c",
            "features.apps=false",
        ]
        self._log("brain: starting codex app-server")
        self._proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            cwd=tempfile.gettempdir(),
            env=env,
        )
        threading.Thread(target=self._read_loop, daemon=True).start()
        try:
            self._request(
                "initialize",
                {
                    "clientInfo": {"name": "waymoth", "version": __version__},
                    "capabilities": {"experimentalApi": True},
                },
                timeout=timeout,
                cancel=cancel,
            )
            self._send({"method": "initialized", "params": {}})
            acct = self._request(
                "account/read", {"refreshToken": False}, timeout=timeout, cancel=cancel
            )
            if not (isinstance(acct, dict) and acct.get("account")):
                raise BrainError("Codex CLI not signed in. Run codex login.")
        except Exception:
            self.close()
            raise

    def _read_loop(self) -> None:
        proc = self._proc
        if not proc or not proc.stdout:
            return
        try:
            for line in proc.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if not isinstance(msg, dict):
                    continue
                if "method" in msg:
                    # Reject all server-initiated tool calls; Waymoth only reads text.
                    if msg.get("id") is not None:
                        with suppress(BrainError, OSError):
                            self._send(
                                {
                                    "id": msg["id"],
                                    "error": {
                                        "code": -32601,
                                        "message": "Unsupported request",
                                    },
                                }
                            )
                        continue
                    self._on_event(msg["method"], msg.get("params") or {})
                elif msg.get("id") is not None:
                    with self._lock:
                        entry = self._pending.get(msg["id"])
                    if entry:
                        done, box = entry
                        box.append(msg)
                        done.set()
        except (OSError, ValueError):
            pass
        finally:
            with self._lock:
                for done, _ in list(self._pending.values()):
                    done.set()
                for state in list(self._threads.values()):
                    state["q"].put({"type": "error", "message": "Codex bridge exited"})
                self._threads.clear()

    def _on_event(self, method: str, params: dict) -> None:
        tid = params.get("threadId")
        if not isinstance(tid, str):
            return
        with self._lock:
            state = self._threads.get(tid)
        if not state:
            return
        q, rid = state["q"], state["rid"]
        if method == "item/agentMessage/delta" and isinstance(params.get("delta"), str):
            state["saw_delta"] = True
            q.put({"id": rid, "type": "delta", "text": params["delta"]})
        elif (
            method == "item/completed"
            and not state["saw_delta"]
            and isinstance(params.get("item"), dict)
            and params["item"].get("type") == "agentMessage"
            and isinstance(params["item"].get("text"), str)
            and params["item"]["text"]
        ):
            state["saw_delta"] = True
            q.put({"id": rid, "type": "delta", "text": params["item"]["text"]})
        elif method == "thread/tokenUsage/updated":
            info = params.get("tokenUsage") or params.get("usage")
            if isinstance(info, dict):
                last = info.get("last") if isinstance(info.get("last"), dict) else info
                state["usage"] = _normalize_usage(last)
        elif method == "turn/completed":
            turn = params.get("turn") or {}
            status = turn.get("status")
            usage = _normalize_usage(turn.get("usage")) or state.get("usage")
            with self._lock:
                self._threads.pop(tid, None)
                self._active.pop(rid, None)
            if status == "completed":
                q.put(
                    {
                        "id": rid,
                        "type": "done",
                        "reason": "stop",
                        "usage": usage,
                        "aborted": False,
                    }
                )
            elif status in ("interrupted", "cancelled"):
                q.put(
                    {
                        "id": rid,
                        "type": "done",
                        "reason": status,
                        "usage": usage,
                        "aborted": True,
                    }
                )
            else:
                q.put({"id": rid, "type": "error", "message": "Codex turn failed"})

    def launch_turn(
        self,
        rid: str,
        q: queue.Queue,
        system: str,
        prompt: str,
        images: list[dict],
        model: str,
        effort: str,
        cancel,
    ) -> None:
        model_id = model.removeprefix("codex/").removeprefix("openai-codex/")

        def worker():
            tid = None
            try:
                self.start(cancel=cancel)
                if cancel and cancel.is_set():
                    return
                res = self._request(
                    "thread/start",
                    {
                        "model": model_id,
                        "ephemeral": True,
                        "cwd": tempfile.gettempdir(),
                        "sandbox": "read-only",
                        "approvalPolicy": "never",
                        "baseInstructions": system,
                    },
                    cancel=cancel,
                )
                tid = (res.get("thread") or {}).get("id")
                if not isinstance(tid, str) or not tid:
                    raise BrainError("Missing Codex thread id")
                with self._lock:
                    self._threads[tid] = {
                        "q": q,
                        "rid": rid,
                        "saw_delta": False,
                        "usage": None,
                    }
                    self._active[rid] = (tid, None)
                items = []
                for img in images:
                    mime = img.get("mimeType") or "image/jpeg"
                    items.append(
                        {"type": "image", "url": f"data:{mime};base64,{img['data']}"}
                    )
                items.append({"type": "text", "text": prompt, "text_elements": []})
                turn_res = self._request(
                    "turn/start",
                    {"threadId": tid, "input": items, "effort": effort},
                    cancel=cancel,
                )
                turn_id = (turn_res.get("turn") or {}).get("id")
                with self._lock:
                    if rid in self._active:
                        self._active[rid] = (tid, turn_id)
                if cancel and cancel.is_set() and turn_id:
                    self.abort(rid)
            except (BrainError, OSError, ValueError, RuntimeError):
                if tid:
                    with self._lock:
                        self._threads.pop(tid, None)
                with self._lock:
                    self._active.pop(rid, None)
                q.put({"id": rid, "type": "error", "message": "Codex request failed"})

        threading.Thread(target=worker, daemon=True).start()

    def abort(self, rid: str) -> None:
        with self._lock:
            entry = self._active.get(rid)
            self._rpc_seq += 1
            req_id = self._rpc_seq
        if entry and entry[1]:
            with suppress(BrainError, OSError):
                self._send(
                    {
                        "id": req_id,
                        "method": "turn/interrupt",
                        "params": {"threadId": entry[0], "turnId": entry[1]},
                    }
                )

    def close(self) -> None:
        proc = self._proc
        self._proc = None
        if proc:
            with proc:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        proc.kill()


class Brain:
    def __init__(self, log=None, provider: str | None = None):
        self._log = log or (lambda *a: None)
        self._explicit_provider = provider
        self._proc: subprocess.Popen | None = None
        self._codex: _CodexTransport | None = None
        self._http_active: dict[str, object] = {}
        self._queues: dict[str, queue.Queue] = {}
        self._lock = threading.Lock()
        self._seq = 0
        self._ready = threading.Event()
        self._fatal: str | None = None
        self._reader: threading.Thread | None = None

    @property
    def provider(self) -> str:
        prov = (self._explicit_provider or config.provider()).strip().lower()
        if prov not in config.PROVIDERS:
            raise BrainError(f"Unsupported provider: {prov}")
        return prov

    # -- process lifecycle (Pi bridge) -------------------------------------
    def start(self, timeout: float = 30.0, cancel=None) -> None:
        prov = self.provider
        if prov in ("openai", "ollama"):
            config.openai_endpoint(prov)
            return
        if prov == "codex":
            if self._codex is None:
                self._codex = _CodexTransport(log=self._log)
            self._codex.start(timeout=timeout, cancel=cancel)
            return
        if self._proc is not None and self._proc.poll() is None:
            return
        root = config.pi_root()
        if root is None:
            raise BrainError(
                "Pi runtime not found. Set WAYMOTH_PI_ROOT to its absolute package directory."
            )
        env = dict(os.environ, WAYMOTH_PI_ROOT=str(root))
        cmd = [config.node_binary(), str(config.BRIDGE_SCRIPT)]
        self._log("brain: starting bridge:", " ".join(cmd))
        self._proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=env,
        )
        self._ready.clear()
        self._fatal = None
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()
        threading.Thread(target=self._read_stderr, daemon=True).start()
        deadline = time.monotonic() + timeout
        while not self._ready.wait(0.025):
            if (cancel and cancel.is_set()) or time.monotonic() > deadline:
                self.close()
                raise BrainError("Bridge startup cancelled or timed out")
        if self._fatal or self._proc is None or self._proc.poll() is not None:
            self.close()
            raise BrainError("Bridge startup failed")

    def _read_stderr(self) -> None:
        proc = self._proc
        if not proc or not proc.stderr:
            return
        try:
            for line in proc.stderr:
                line = line.rstrip()
                if line:
                    self._log("bridge: stderr suppressed")
        except (OSError, ValueError):
            self._log("bridge: stderr closed")

    def _read_loop(self) -> None:
        proc = self._proc
        if not proc or not proc.stdout:
            return
        try:
            for line in proc.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except (ValueError, RecursionError):
                    ev = None
                if not isinstance(ev, dict):
                    self._log("bridge: invalid event")
                    continue
                typ = ev.get("type")
                if typ == "ready":
                    self._log(
                        f"brain: ready model={ev.get('model')} effort={ev.get('effort')}"
                    )
                    self._ready.set()
                    continue
                if typ == "fatal":
                    self._fatal = str(ev.get("message") or "bridge fatal")
                    self._log("brain: bridge startup failed")
                    self._ready.set()
                    continue
                rid = str(ev.get("id", ""))
                q = self._queues.get(rid)
                if q is not None:
                    q.put(ev)
        except (OSError, ValueError):
            self._log("bridge reader error")
        finally:
            if self._proc is proc:
                self._ready.set()
                for q in list(self._queues.values()):
                    q.put({"type": "error", "message": "LLM bridge exited"})

    def close(self) -> None:
        with self._lock:
            active = list(self._http_active.values())
            self._http_active.clear()
        for resp in active:
            with suppress(OSError):
                resp.close()
        if self._codex is not None:
            self._codex.close()
            self._codex = None
        proc = self._proc
        self._proc = None
        if proc:
            with proc:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        proc.kill()

    # -- OpenAI-compatible / Ollama HTTP streaming -------------------------
    def _stream_http(
        self,
        prov: str,
        rid: str,
        q: queue.Queue,
        system: str,
        prompt: str,
        images: list[dict],
        model: str,
        max_tokens: int,
        cancel: threading.Event | None,
    ) -> None:
        endpoint = config.openai_endpoint(prov)
        key = config.api_key(prov, endpoint)
        model_id = model.removeprefix("ollama/") if prov == "ollama" else model
        user_content: list[dict] = [{"type": "text", "text": prompt}]
        for img in images:
            mime = img.get("mimeType") or "image/jpeg"
            user_content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime};base64,{img['data']}"},
                }
            )
        body = json.dumps(
            {
                "model": model_id,
                "stream": True,
                "max_tokens": max_tokens,
                "stream_options": {"include_usage": True},
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user_content},
                ],
            }
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream, application/json",
        }
        if key:
            headers["Authorization"] = f"Bearer {key}"

        def worker():
            t0 = time.monotonic()
            resp = None
            reason = None
            usage = None
            try:
                req = urllib.request.Request(
                    endpoint, data=body, headers=headers, method="POST"
                )
                resp = _HTTP_OPENER.open(req, timeout=55)
                with self._lock:
                    self._http_active[rid] = resp
                ctype = (resp.headers.get("Content-Type") or "").lower()
                if "application/json" in ctype:
                    raw = resp.read(262_144)
                    data = json.loads(raw.decode("utf-8"))
                    usage = _normalize_usage(data.get("usage"))
                    choices = data.get("choices") or []
                    if choices and isinstance(choices[0], dict):
                        msg = choices[0].get("message") or {}
                        content = msg.get("content")
                        if isinstance(content, str) and content:
                            q.put({"id": rid, "type": "delta", "text": content})
                        reason = choices[0].get("finish_reason")
                else:
                    for raw_line in resp:
                        if cancel and cancel.is_set():
                            break
                        line = raw_line.decode("utf-8", errors="replace").strip()
                        if (
                            not line
                            or line.startswith(":")
                            or not line.startswith("data:")
                        ):
                            continue
                        payload = line[5:].strip()
                        if payload == "[DONE]":
                            break
                        chunk = json.loads(payload)
                        if isinstance(chunk.get("usage"), dict):
                            usage = _normalize_usage(chunk["usage"])
                        choices = chunk.get("choices") or []
                        if choices and isinstance(choices[0], dict):
                            delta = (choices[0].get("delta") or {}).get("content")
                            if isinstance(delta, str) and delta:
                                q.put({"id": rid, "type": "delta", "text": delta})
                            if choices[0].get("finish_reason"):
                                reason = choices[0]["finish_reason"]
                q.put(
                    {
                        "id": rid,
                        "type": "done",
                        "reason": reason,
                        "usage": usage,
                        "ms": int((time.monotonic() - t0) * 1000),
                        "aborted": bool(cancel and cancel.is_set()),
                    }
                )
            except (
                OSError,
                ValueError,
                urllib.error.URLError,
                http.client.HTTPException,
            ) as exc:
                if isinstance(exc, urllib.error.HTTPError):
                    with suppress(OSError):
                        exc.close()
                if cancel and cancel.is_set():
                    q.put(
                        {
                            "id": rid,
                            "type": "done",
                            "reason": None,
                            "usage": None,
                            "aborted": True,
                        }
                    )
                else:
                    q.put(
                        {
                            "id": rid,
                            "type": "error",
                            "message": f"{prov} request failed",
                        }
                    )
            finally:
                with self._lock:
                    self._http_active.pop(rid, None)
                if resp is not None:
                    with suppress(OSError):
                        resp.close()

        threading.Thread(target=worker, daemon=True).start()

    # -- requests ----------------------------------------------------------
    def stream(
        self,
        system: str,
        prompt: str,
        images: list[dict],
        model: str | None = None,
        effort: str | None = None,
        max_tokens: int | None = None,
        cancel: threading.Event | None = None,
    ) -> ReqHandle:
        if cancel and cancel.is_set():
            raise InterruptedError("turn cancelled")
        prov = self.provider
        model_val = model or config.default_model(prov)
        effort_val = effort or config.DEFAULTS["effort"]
        tokens_val = max_tokens or config.DEFAULTS["max_tokens"]
        if prov == "pi" and (self._proc is None or self._proc.poll() is not None):
            self.close()
            self.start(cancel=cancel)
        with self._lock:
            self._seq += 1
            rid = str(self._seq)
            q: queue.Queue = queue.Queue()
            self._queues[rid] = q
        if prov in ("openai", "ollama"):
            try:
                self._stream_http(
                    prov, rid, q, system, prompt, images, model_val, tokens_val, cancel
                )
            except Exception:
                self.release(rid)
                raise
            return ReqHandle(self, rid, q, cancel)
        if prov == "codex":
            if self._codex is None:
                self._codex = _CodexTransport(log=self._log)
            self._codex.launch_turn(
                rid, q, system, prompt, images, model_val, effort_val, cancel
            )
            return ReqHandle(self, rid, q, cancel)
        req = {
            "type": "chat",
            "id": rid,
            "system": system,
            "prompt": prompt,
            "images": images,
            "model": model_val,
            "effort": effort_val,
            "maxTokens": tokens_val,
        }
        assert self._proc is not None and self._proc.stdin is not None
        try:
            line = json.dumps(req) + "\n"
            if cancel and cancel.is_set():
                raise InterruptedError("turn cancelled")
            self._proc.stdin.write(line)
            self._proc.stdin.flush()
        except Exception:
            self.release(rid)
            raise
        return ReqHandle(self, rid, q, cancel)

    def abort(self, rid: str) -> None:
        with self._lock:
            resp = self._http_active.pop(rid, None)
        if resp is not None:
            with suppress(OSError):
                resp.close()
            return
        if self._codex is not None:
            self._codex.abort(rid)
            return
        proc = self._proc
        if proc and proc.poll() is None and proc.stdin is not None:
            try:
                proc.stdin.write(json.dumps({"type": "abort", "id": rid}) + "\n")
                proc.stdin.flush()
            except (OSError, ValueError):
                self._log("bridge: abort channel closed")

    def release(self, rid: str) -> None:
        with self._lock:
            self._queues.pop(rid, None)
            self._http_active.pop(rid, None)


class ReqHandle:
    def __init__(self, brain: Brain, rid: str, q: queue.Queue, cancel=None):
        self.brain = brain
        self.rid = rid
        self.q = q
        self.done = False
        self.cancel = cancel or threading.Event()

    def __iter__(self) -> Iterator[dict]:
        deadline = time.monotonic() + 60
        try:
            while not self.cancel.is_set():
                if time.monotonic() > deadline:
                    raise BrainError("model stream timeout")
                try:
                    ev = self.q.get(timeout=0.025)
                except queue.Empty:
                    continue
                yield ev
                if ev.get("type") in ("done", "fatal", "error"):
                    break
        finally:
            self.done = True
            self.brain.release(self.rid)

    def abort(self) -> None:
        self.brain.abort(self.rid)
