"""Small offline startup / idle / shutdown probe using a private daemon and socket."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from tests.replay import root


def run():
    with tempfile.TemporaryDirectory() as tmp:
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": tmp,
            "XDG_RUNTIME_DIR": tmp,
            "WAYMOTH_STATE_DIR": tmp,
            "WAYMOTH_DRY_RUN": "1",
            "WAYMOTH_OVERLAY": "0",
            "PYTHONPATH": str(root),
        }
        from waymoth import config
        from waymoth.client import Client, DaemonUnavailable

        config.SOCKET_PATH = Path(tmp) / "waymoth.sock"
        start = time.monotonic()
        with subprocess.Popen(
            [sys.executable, "-m", "waymoth.daemon", "--dry-run", "--no-overlay"],
            cwd=root,
            env=env,
        ) as proc:
            try:
                c = Client()
                while time.monotonic() - start < 4:
                    try:
                        info = c.ping()
                        break
                    except DaemonUnavailable:
                        time.sleep(0.005)
                else:
                    raise RuntimeError("fixture daemon did not start")
                startup = (time.monotonic() - start) * 1000
                assert info["pid"] == proc.pid
                assert c.rpc("status")["session"]["state"] == "idle"

                def ticks():
                    fields = Path(f"/proc/{proc.pid}/stat").read_text().split()
                    return sum(map(int, fields[13:15]))

                before = ticks()
                time.sleep(1)
                elapsed = ticks() - before
                rss = (
                    int(Path(f"/proc/{proc.pid}/statm").read_text().split()[1])
                    * os.sysconf("SC_PAGE_SIZE")
                    // 1024
                )
                assert (
                    not Path(f"/proc/{proc.pid}/task/{proc.pid}/children")
                    .read_text()
                    .strip()
                )
                cli = [sys.executable, "-m", "waymoth.cli"]

                def invoke(*args, data=None):
                    return subprocess.run(
                        [*cli, *args],
                        cwd=root,
                        env=env,
                        input=data,
                        capture_output=True,
                        text=True,
                        check=True,
                        timeout=4,
                    ).stdout

                assert json.loads(invoke("status", "--json"))["pid"] == proc.pid
                messages = [
                    {"jsonrpc": "2.0", "id": i, "method": method, "params": params}
                    for i, (method, params) in enumerate(
                        [
                            ("initialize", {}),
                            ("tools/list", {}),
                            ("tools/call", {"name": "waymoth_status"}),
                            ("tools/call", {"name": "waymoth_stop"}),
                        ]
                    )
                ]
                replies = [
                    json.loads(r)["result"]
                    for r in invoke(
                        "mcp", data="".join(json.dumps(m) + "\n" for m in messages)
                    ).splitlines()
                ]
                assert all(not r.get("isError") for r in replies)
                names = [t["name"] for t in replies[1]["tools"]]
                assert "waymoth_stop" in names and "waymoth_run" in names
                assert info["version"] == replies[0]["serverInfo"]["version"]
                t = time.monotonic()
                c.rpc("shutdown")
                assert proc.wait(timeout=3) == 0
                shutdown = (time.monotonic() - t) * 1000
                assert not config.SOCKET_PATH.exists()
                print(
                    json.dumps(
                        {
                            "version": info["version"],
                            "startup_ms": round(startup, 1),
                            "shutdown_ms": round(shutdown, 1),
                            "idle_rss_kib": rss,
                            "cpu_ticks": elapsed,
                            "ticks_per_second": os.sysconf("SC_CLK_TCK"),
                            "mcp_tools": len(names),
                        }
                    )
                )
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=3)


if __name__ == "__main__":
    run()
