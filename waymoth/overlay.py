"""Overlay state writer + Quickshell process manager."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from pathlib import Path

from . import config


class Overlay:
    def __init__(self, enabled: bool = True, log=None, path: Path | None = None):
        self.enabled = enabled
        self._log = log or (lambda *a: None)
        self.path = Path(path) if path else config.OVERLAY_PATH
        self.state: dict = {
            "seq": 0,
            "visible": False,
            "status": "idle",
            "task": "",
            "model": "",
            "listening": False,
            "say": None,
            "items": [],
            "review": None,
        }
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)

    # -- persistence ----------------------------------------------------
    def _flush(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            tmp = self.path.with_name(f".{self.path.name}.{os.getpid()}.tmp")
            fd = os.open(
                tmp, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_NOFOLLOW, 0o600
            )
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(self.state, fh, separators=(",", ":"))
            os.replace(tmp, self.path)
        except Exception as exc:
            self._log("overlay flush failed")
            raise RuntimeError("Could not update controls") from exc

    def _mutate(self, **changes) -> None:
        with self._lock:
            self.state.update(changes)
            self.state["seq"] = int(self.state.get("seq", 0)) + 1
            self._flush()

    # -- lifecycle ------------------------------------------------------
    def ensure_process(self) -> None:
        if not self.enabled:
            return
        if not os.environ.get("WAYLAND_DISPLAY"):
            self._log("overlay: no WAYLAND_DISPLAY; overlay disabled")
            self.enabled = False
            return
        if self._proc is not None and self._proc.poll() is None:
            return
        env = dict(os.environ)
        env["WAYMOTH_OVERLAY_PATH"] = str(self.path)
        env["WAYMOTH_SOCKET"] = str(config.SOCKET_PATH)
        try:
            self._proc = subprocess.Popen(
                ["quickshell", "-p", str(config.OVERLAY_QML_DIR)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=env,
                start_new_session=True,
            )
            self._log("overlay: started quickshell pid", self._proc.pid)
        except (OSError, ValueError, subprocess.SubprocessError):
            self._log("overlay: failed to start quickshell")

    def stop_process(self) -> None:
        proc = self._proc
        self._proc = None
        if proc and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    proc.kill()
                    proc.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    self._log("overlay: could not confirm exit")

    def alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    # -- state API ------------------------------------------------------
    def show(self, status: str, task: str, model: str = "") -> None:
        self.ensure_process()
        self._mutate(
            visible=True,
            status=status,
            reroute=False,
            practising=False,
            lesson_complete=False,
            progress=0,
            why=False,
            explaining=False,
            task=task,
            model=model,
            say=None,
            items=[],
            review=None,
            output="",
        )

    def set_status(
        self,
        status: str,
        *,
        practising=False,
        reroute=False,
        why=False,
        explaining=False,
        lesson_complete=False,
        progress=0,
        **extra,
    ) -> None:
        self._mutate(
            status=status,
            practising=practising,
            reroute=reroute,
            lesson_complete=lesson_complete,
            progress=progress,
            why=why,
            explaining=explaining,
            **extra,
        )

    def hide(self) -> None:
        self._mutate(
            visible=False,
            status="idle",
            reroute=False,
            practising=False,
            lesson_complete=False,
            progress=0,
            why=False,
            explaining=False,
            task="",
            listening=False,
            say=None,
            items=[],
            review=None,
            output="",
        )

    def say(self, text: str, ttl: float = 7.0) -> None:
        now_ms = int(time.time() * 1000)
        with self._lock:
            self.state["say"] = {"text": str(text), "until": now_ms + int(ttl * 1000)}
            if not self.state.get("visible"):
                self.state["visible"] = True
            self.state["seq"] = int(self.state.get("seq", 0)) + 1
            self._flush()

    def annotate(self, item: dict, ttl: float = 9.0) -> dict:
        now_ms = int(time.time() * 1000)
        item = dict(item)
        item["until"] = now_ms + int(ttl * 1000)
        with self._lock:
            items = [
                it
                for it in self.state.get("items", [])
                if (it.get("until") or 0) > now_ms
            ]
            items.append(item)
            self.state["items"] = items[-24:]
            if not self.state.get("visible"):
                self.state["visible"] = True
            self.state["seq"] = int(self.state.get("seq", 0)) + 1
            self._flush()
        return item

    def clear_items(self) -> None:
        self._mutate(items=[])

    def set_listening(self, listening: bool, status: str | None = None) -> None:
        changes = {"listening": bool(listening), "visible": True}
        if status:
            changes["status"] = status
        self._mutate(**changes)
