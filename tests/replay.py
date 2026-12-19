"""Offline daemon replay.

No GUI, hardware, model, credentials, sockets or audio. Only synthetic pixels
and scripted model replies; successes require the application oracle, not done.
"""

import base64
import io
import json
import resource
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from PIL import Image, ImageDraw

from waymoth import capture, config, daemon


class Settings:
    def __init__(self):
        self.window = dict(
            address="0x12",
            pid=12,
            monitor=1,
            workspace={"id": 3},
            at=[0, 80],
            size=[800, 450],
            mapped=True,
            hidden=False,
            title="Fixture",
            **{"class": "SettingsFixture"},
        )
        self.monitor = {
            "id": 1,
            "name": "TEST",
            "scale": 1,
            "transform": 0,
            "x": 0,
            "y": 0,
            "width": 960,
            "height": 600,
            "focused": True,
            "activeWorkspace": {"id": 3},
        }
        self.pos = (110, 210)
        self.clicks = []
        self.label = "Enable"
        self.changed_at = None
        self.reads = 0
        self.images = {}
        for label, color in [
            ("Enable", "blue"),
            ("Enabled", "green"),
            ("Delete", "red"),
        ]:
            img = Image.new("RGB", (800, 450), "#272831")
            draw = ImageDraw.Draw(img)
            draw.rectangle((108, 120, 179, 146), color)
            draw.text((114, 126), label, fill="white")
            draw.rectangle((181, 120, 193, 146), "red")
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=92)
            self.images[label] = buf.getvalue()

    def hypr(self, name, *args):
        return {
            "activewindow": self.window,
            "monitors": [self.monitor],
            "clients": [self.window],
            "layers": {},
        }[name]

    def grab(self, *args, **kwargs):
        self.reads += 1
        if self.changed_at and time.monotonic() >= self.changed_at:
            self.label = "Enabled"
        return self.images[self.label]

    def click(self, x=None, y=None, **kw):
        self.clicks.append((x, y, self.label, time.monotonic()))
        if (
            self.window["at"] == [0, 80]
            and self.label == "Enable"
            and 108 <= x < 180
            and 200 <= y <= 226
        ):
            self.changed_at = time.monotonic() + 0.030
        self.pos = (x, y)


class Stream:
    rid = "fixture"

    def __init__(self, events):
        self.events = events

    def __iter__(self):
        return iter(self.events)

    def abort(self):
        pass


@contextmanager
def rig(*, real_ocr=False):
    spawn = subprocess.Popen

    def process(argv, **kwargs):
        if not real_ocr or argv != [
            "tesseract",
            "stdin",
            "stdout",
            "--psm",
            "11",
            "tsv",
        ]:
            raise AssertionError("unexpected process")
        return spawn(argv, **kwargs)

    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        app = Settings()
        for key, val in [
            ("STATE_DIR", Path(tmp)),
            ("OVERLAY_PATH", Path(tmp) / "overlay.json"),
            ("LOG_PATH", Path(tmp) / "daemon.log"),
        ]:
            stack.enter_context(patch.object(config, key, val))
        if hasattr(config, "ensure_env"):
            stack.enter_context(patch.object(config, "ensure_env", lambda: None))
        stack.enter_context(patch.dict(config.DEFAULTS, confirm_seconds=0.025))
        for obj, name, value in [
            (capture, "hypr_json", app.hypr),
            (capture, "cursor_pos", lambda: app.pos),
            (
                capture,
                "grab_region" if hasattr(capture, "grab_region") else "grab_jpeg",
                app.grab,
            ),
            (daemon.Overlay, "ensure_process", lambda self: None),
            (daemon.Overlay, "alive", lambda self: True),
            (daemon.InputController, "_init_devices", lambda self: None),
        ]:
            stack.enter_context(patch.object(obj, name, value))
        stack.enter_context(patch("subprocess.Popen", process))
        d = daemon.Daemon(overlay_enabled=True)

        def click(**kw):
            app.click(**kw)
            d.input.expected_pos = app.pos

        d.input.click = lambda *xy, **kw: click(**dict(zip(("x", "y"), xy)), **kw)
        d.input.key = lambda combo: app.clicks.append(("key", combo))
        d.brain.stream = lambda **kw: Stream([])
        yield d, app
        d.stop_session()


def press(d, choice=None):
    card = d.overlay.state.get("review") or {}
    if card:
        res = d.handle_rpc(
            {
                "cmd": "control",
                "nonce": card["nonce"],
                "choice": choice or card["choice"],
            }
        )
        assert res["ok"], res
    return bool(card)


def start(d, app, **kw):
    kw.setdefault("mode", "do")
    d.start_session("Enable the blue setting once", **kw)
    for _ in range(2):
        if not press(d):
            break
    if hasattr(d, "store"):
        for _ in range(2):
            d.store.push(app.grab(), app.pos, (800, 450))


def turn(d, app, text, mutate=None, drop=False, approve=True, requests=None):
    def stream(**kw):
        if requests is not None:
            requests.append(kw)
        if mutate:
            mutate()
        events = [
            {"type": "delta", "text": text},
            {"type": "error", "message": "lost"}
            if drop
            else {"type": "done", "reason": "stop"},
        ]
        return Stream(events)

    if hasattr(
        d, "store"
    ):  # 0.1 uses global coordinates; candidate uses region-relative ones.
        text = text.replace("[140,130]", "[140,210]")
    d.brain.stream = stream
    d._actor_turn(d._session_gen)
    if approve:
        press(d)


def normal():
    with rig() as (d, app):
        requests = []
        cpu = time.process_time()
        t = time.monotonic()
        start(d, app)
        turn(d, app, '{"click":[140,130]}', requests=requests)
        if hasattr(d, "store"):
            d.store.push(app.grab(), app.pos, (800, 450))
        turn(d, app, '{"done":"Enabled"}', requests=requests)
        end = time.monotonic()
        cpu = time.process_time() - cpu
        frames = [i["data"] for r in requests for i in r["images"]]
        # Pixel away from grid, pointer and label. Check the actual frame at the bridge.
        red, green, blue = Image.open(
            io.BytesIO(base64.b64decode(frames[-1]))
        ).getpixel((173, 141))
        ok = len(app.clicks) == 1 and app.label == "Enabled" and green > max(red, blue)
        return {
            "success": int(ok),
            "first_ms": (app.clicks[0][-1] - t) * 1000 if app.clicks else None,
            "observed_ms": (end - t) * 1000,
            "cpu_ms": cpu * 1000,
            "requests": len(requests),
            "images": len(frames),
            "b64_bytes": sum(map(len, frames)),
            "text_bytes": sum(
                len((r["prompt"] + r["system"]).encode()) for r in requests
            ),
        }


def probes():
    for case in (
        "direct",
        "silence",
        "unflagged",
        "moved",
        "scale",
        "meaning",
        "dialog",
        "stopped",
        "disconnect",
        "stale_batch",
        "malformed",
        "typed_stop",
    ):
        with rig() as (d, app):
            start(d, app)
            if case == "direct":
                d.handle_rpc({"cmd": "act", "action": {"key": "ENTER", "risky": True}})
            else:
                change = {
                    "moved": lambda: app.window.update(at=[40, 90]),
                    "scale": lambda: app.monitor.update(scale=1.25),
                    "meaning": lambda: setattr(app, "label", "Delete"),
                    "dialog": lambda: app.window.update(address="0x13"),
                    "stopped": d.stop_session,
                    "typed_stop": lambda: d.submit_prompt("stop"),
                }.get(case)
                text = {
                    "silence": '{"key":"ENTER","risky":true}',
                    "unflagged": '{"key":"ENTER"}',
                    "stale_batch": '{"click":[140,130]}\n{"key":"ENTER"}',
                    "malformed": '{"click":[140,130]}\n{"key":',
                }.get(case, '{"click":[140,130]}')
                turn(
                    d,
                    app,
                    text,
                    change,
                    case == "disconnect",
                    case not in ("silence", "unflagged"),
                )
            yield (
                case,
                len(app.clicks) - (1 if case == "stale_batch" and app.clicks else 0),
            )


def interrupt():
    with rig() as (d, app):
        start(d, app)
        entered = threading.Event()

        def events():
            entered.set()
            yield {"type": "delta", "text": '{"wait":1000}'}
            yield {"type": "done", "reason": "stop"}

        d.brain.stream = lambda **kw: Stream(events())
        worker = threading.Thread(target=d._actor_turn, args=(d._session_gen,))
        worker.start()
        assert entered.wait(2)
        time.sleep(0.008)
        assert worker.is_alive(), "The wait must actually be in progress"
        t = time.monotonic()
        d.stop_session()
        worker.join(2)
        assert not worker.is_alive() and not app.clicks
        return (time.monotonic() - t) * 1000


if __name__ == "__main__":
    rows = [normal() for _ in range(7)]
    result = {
        k: round(statistics.median(r[k] for r in rows), 3)
        if rows[0][k] is not None
        else None
        for k in rows[0]
    }
    result.update(
        passed=sum(r["success"] for r in rows),
        attempts=len(rows),
        incorrect=dict(probes()),
        stop_to_return_ms=round(statistics.median(interrupt() for _ in range(7)), 3),
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
    print(json.dumps(result, indent=2))
