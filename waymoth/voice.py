"""One explicitly requested local utterance. No always-on listener or disk WAV."""

from __future__ import annotations

import math
import os
import select
import subprocess
import threading
import time
import tomllib
import wave
from array import array
from pathlib import Path


def _rms(chunk: bytes) -> float:
    values = array("h", chunk[: len(chunk) // 2 * 2])
    return math.sqrt(sum(v * v for v in values) / len(values)) if values else 0.0


class VoiceRecorder:
    def __init__(self, rate=16000):
        self.rate = rate
        self._proc = None
        self._spec_proc = None
        self._lock = threading.Lock()
        self._stop = threading.Event()

    def stop_now(self):
        self._stop.set()
        with self._lock:
            for attr in ("_proc", "_spec_proc"):
                proc = getattr(self, attr)
                if proc and proc.poll() is None:
                    proc.kill()

    def _abort_spec(self):
        with self._lock:
            proc = self._spec_proc
            if proc and proc.poll() is None:
                proc.kill()

    def _start(self, cmd, *, speculative=False, **kw):
        with self._lock:
            if self._stop.is_set():
                raise InterruptedError("recording cancelled")
            proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **kw
            )
            if speculative:
                self._spec_proc = proc
            else:
                self._proc = proc
            return proc

    def wait_speech(
        self,
        timeout=8,
        max_seconds=15,
        speech_threshold=420.0,
        silence_stop=0.85,
        seconds=None,
    ):
        with self._start(
            ["parec", "--format=s16le", f"--rate={self.rate}", "--channels=1", "--raw"]
        ) as proc:
            frames = bytearray()
            start = time.monotonic()
            last_speech = None
            try:
                while not self._stop.is_set():
                    now = time.monotonic()
                    if now - start >= (seconds or max_seconds):
                        break
                    if not seconds:
                        if last_speech is None and now - start > timeout:
                            return b""
                        if last_speech and now - last_speech > silence_stop:
                            break
                    if not select.select([proc.stdout], [], [], 0.05)[0]:
                        continue
                    chunk = os.read(proc.stdout.fileno(), self.rate // 10)
                    if not chunk:
                        break
                    frames.extend(chunk)
                    if not seconds and _rms(chunk) >= speech_threshold:
                        last_speech = now
                    if not last_speech and not seconds and len(frames) > self.rate:
                        del frames[: -self.rate]  # half a second of pre-roll
            finally:
                if proc.poll() is None:
                    proc.kill()
            if self._stop.is_set() or not (seconds or last_speech):
                return b""
            return bytes(frames)

    def record_and_transcribe(
        self,
        *,
        timeout=8,
        max_seconds=15,
        speech_threshold=420.0,
        silence_stop=0.85,
        early_silence=0.35,
        max_speculative=2,
        seconds=None,
    ):
        """Record one utterance, starting local Whisper early during the end-of-speech pause."""
        if seconds is not None or early_silence <= 0 or early_silence >= silence_stop:
            return self.transcribe(
                self.wait_speech(
                    timeout=timeout,
                    max_seconds=max_seconds,
                    speech_threshold=speech_threshold,
                    silence_stop=silence_stop,
                    seconds=seconds,
                )
            )
        spec = None
        attempts = 0

        def launch_spec(pcm_snapshot: bytes):
            job = {"done": threading.Event(), "text": None, "aborted": False}

            def run():
                try:
                    if job["aborted"] or self._stop.is_set():
                        return
                    text = self.transcribe(pcm_snapshot, speculative=True)
                    if not job["aborted"] and not self._stop.is_set():
                        job["text"] = text
                except (
                    OSError,
                    RuntimeError,
                    InterruptedError,
                    subprocess.SubprocessError,
                ):
                    pass
                finally:
                    job["done"].set()

            threading.Thread(target=run, daemon=True).start()
            return job

        def drop_spec():
            nonlocal spec
            if spec is not None:
                spec["aborted"] = True
                spec = None
                self._abort_spec()

        with self._start(
            ["parec", "--format=s16le", f"--rate={self.rate}", "--channels=1", "--raw"]
        ) as proc:
            frames = bytearray()
            start = time.monotonic()
            last_speech = None
            try:
                while not self._stop.is_set():
                    now = time.monotonic()
                    if now - start >= max_seconds:
                        break
                    if last_speech is None and now - start > timeout:
                        drop_spec()
                        return ""
                    if last_speech is not None and now - last_speech > silence_stop:
                        break
                    if (
                        last_speech is not None
                        and spec is None
                        and attempts < max_speculative
                        and now - last_speech >= early_silence
                        and frames
                    ):
                        attempts += 1
                        spec = launch_spec(bytes(frames))
                    if not select.select([proc.stdout], [], [], 0.05)[0]:
                        continue
                    chunk = os.read(proc.stdout.fileno(), self.rate // 10)
                    if not chunk:
                        break
                    frames.extend(chunk)
                    if _rms(chunk) >= speech_threshold:
                        last_speech = now
                        if spec is not None:
                            drop_spec()
                    if not last_speech and len(frames) > self.rate:
                        del frames[: -self.rate]
            finally:
                if proc.poll() is None:
                    proc.kill()

        if self._stop.is_set() or not last_speech or not frames:
            drop_spec()
            return ""
        if spec is not None and not spec["aborted"]:
            deadline = time.monotonic() + 35
            while not spec["done"].wait(0.05):
                if self._stop.is_set() or time.monotonic() >= deadline:
                    drop_spec()
                    return ""
            if not spec["aborted"] and isinstance(spec["text"], str) and spec["text"]:
                return spec["text"]
        return self.transcribe(bytes(frames))

    def transcribe(self, pcm, *, speculative=False):
        if not pcm or self._stop.is_set():
            return ""
        # Inherit one anonymous Linux memory file; the path is private to the child.
        with os.fdopen(os.memfd_create("waymoth.wav"), "w+b") as memory:
            with wave.open(memory, "wb") as writer:
                writer.setnchannels(1)
                writer.setsampwidth(2)
                writer.setframerate(self.rate)
                writer.writeframes(pcm)
            memory.seek(0)
            fd = memory.fileno()
            with self._start(
                ["voxtype", "transcribe", f"/proc/self/fd/{fd}"],
                speculative=speculative,
                pass_fds=(fd,),
                text=True,
            ) as proc:
                try:
                    output, _ = proc.communicate(timeout=35)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    raise
                if self._stop.is_set():
                    return ""
                if proc.returncode:
                    raise RuntimeError("Local transcription failed")
                return parse_voxtype_output(output)


def parse_voxtype_output(stdout: str) -> str:
    lines = [ln.strip() for ln in stdout.splitlines() if ln.strip()]
    while lines and lines[0].startswith(
        ("Loading audio file", "Audio format", "Processing ")
    ):
        lines.pop(0)
    return " ".join(lines).strip()


def listen_once(*, recorder, seconds=None, max_seconds=15):
    # voxtype also supports network engines. Never open the mic if the user's
    # existing configuration cannot be positively identified as local Whisper.
    path = (
        Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        / "voxtype/config.toml"
    )
    with path.open("rb") as fh:
        settings = tomllib.load(fh)
    if (
        settings.get("engine") != "whisper"
        or settings.get("whisper", {}).get("mode") != "local"
    ):
        raise RuntimeError("Expected local Whisper")
    return recorder.record_and_transcribe(seconds=seconds, max_seconds=max_seconds)
