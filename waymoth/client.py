"""Unix-socket RPC client + daemon auto-start."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from contextlib import suppress

from . import __version__, config


class DaemonUnavailable(RuntimeError):
    pass


class Client:
    def __init__(self, timeout: float = 10.0):
        self.timeout = timeout

    def rpc(self, cmd: str, timeout: float | None = None, **params) -> dict:
        if (
            cmd not in ("ping", "stop", "pause", "shutdown", "status")
            and self.ping().get("version") != __version__
        ):
            raise RuntimeError(
                "Incompatible daemon. Stop and shut it down before using this client."
            )
        payload = {"cmd": cmd, **params}
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout or self.timeout)
        try:
            s.connect(str(config.SOCKET_PATH))
            s.sendall((json.dumps(payload) + "\n").encode("utf-8"))
            buf = b""
            while b"\n" not in buf:
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
            if not buf.strip():
                raise DaemonUnavailable("empty response from daemon")
            resp = json.loads(buf.split(b"\n", 1)[0].decode("utf-8"))
            if not resp.get("ok"):
                raise RuntimeError(resp.get("error", "daemon rpc error"))
            return resp
        except OSError as exc:
            raise DaemonUnavailable(str(exc)) from exc
        finally:
            with suppress(OSError):
                s.close()

    def ping(self, timeout: float = 1.5) -> dict:
        return self.rpc("ping", timeout=timeout)

    def ensure_daemon(
        self, timeout: float = 10.0, extra_env: dict | None = None
    ) -> bool:
        with suppress(DaemonUnavailable):
            self.ping()
            return True
        config.STATE_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
        env = dict(os.environ)
        if extra_env:
            env.update(extra_env)
        env["PYTHONPATH"] = str(config.PROJECT_DIR) + (
            (":" + env["PYTHONPATH"]) if env.get("PYTHONPATH") else ""
        )
        subprocess.Popen(
            [sys.executable, "-P", "-m", "waymoth.daemon"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env=env,
        )
        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(0.15)
            with suppress(DaemonUnavailable):
                self.ping(timeout=1.0)
                return True
        raise DaemonUnavailable(f"daemon did not become ready (see {config.LOG_PATH})")
