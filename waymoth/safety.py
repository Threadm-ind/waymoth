"""The compositor supplies identity and logical geometry. Never guess either."""

from __future__ import annotations

import hashlib
import math
import re
import time
from dataclasses import dataclass

from . import capture
from .input_ctrl import resolve_key

MODES = ("watch", "show", "teach", "do", "work")
PHYSICAL = {"move", "click", "drag", "scroll", "type", "key"}
CONTROL_HEIGHT = 76


class Unsafe(RuntimeError):
    pass


def clock():
    # Suspend counts against review and freshness deadlines.
    return time.clock_gettime(time.CLOCK_BOOTTIME)


@dataclass(frozen=True)
class Target:
    address: str
    pid: int
    app: str
    workspace: int
    output: str
    layout: tuple
    window: tuple
    region: tuple

    @property
    def label(self):
        return f"{self.app} · {self.output} · workspace {self.workspace}"

    def check(self):
        if current_target() != self:
            raise Unsafe("Window, workspace or display changed. Select again.")

    def local(self, pos):
        x, y, w, h = self.region
        if pos and x <= pos[0] < x + w and y <= pos[1] < y + h:
            return pos[0] - x, pos[1] - y
        return None

    def point(self, x, y, direct=False):
        left, top, _, _ = self.region
        if type(x) is not int or type(y) is not int:
            raise Unsafe("Expected integer coordinates")
        if not direct:
            x, y = x + left, y + top
        if not self.local((x, y)):
            raise Unsafe("Outside the shared area")
        return x, y

    def photo(self, *, allowed=None):
        self.check()
        # Scope checks can block. Don't start a new grab after consent has ended.
        if allowed is not None and not allowed():
            return None, None
        data = capture.grab_region(self.region)
        self.check()
        return data, hashlib.blake2s(data, digest_size=16).digest()


def current_target():
    try:
        win = capture.hypr_json("activewindow")
        monitors = capture.hypr_json("monitors")
        (m,) = [m for m in monitors if m["focused"] and m["id"] == win["monitor"]]
        ws = win["workspace"]["id"]
        app = win["class"]
        if (
            not app
            or not win["address"]
            or win["pid"] <= 0
            or not win["mapped"]
            or win["hidden"]
            or ws <= 0
            or ws != m["activeWorkspace"]["id"]
            or (m.get("specialWorkspace") or {}).get("id")
            or m.get("disabled")
            or m.get("dpmsStatus") is False
        ):
            raise Unsafe("No eligible focused window")
        if re.search(
            "firefox|chrome|chromium|brave|vivaldi|librewolf|zen-browser|microsoft-edge|torbrowser",
            app + " " + win.get("initialClass", ""),
            re.IGNORECASE,
        ):
            raise Unsafe("Use the authorised isolated browser route instead")
        if re.search(
            "keepass|bitwarden|1password|pinentry|polkit|hyprlock", app, re.IGNORECASE
        ):
            raise Unsafe("Private surface: take over manually")
        x, y = win["at"]
        w, h = win["size"]
        mx, my, mw, mh, scale, transform = layout = tuple(
            m[k] for k in ("x", "y", "width", "height", "scale", "transform")
        )
        if transform % 2:
            mw, mh = mh, mw
        if (
            scale <= 0
            or x < mx
            or y < my
            or x + w > mx + round(mw / scale)
            or y + h > my + round(mh / scale)
            or w <= 0
            or h <= 0
        ):
            raise Unsafe("Keep the whole window on one display")
        top = max(y, my + CONTROL_HEIGHT)
        if top >= y + h:
            raise Unsafe("Window is behind the controls")
        # grim -g captures a visible rectangle, not a private window texture.
        clients = capture.hypr_json("clients")
        if not clients or not any(c["address"] == win["address"] for c in clients):
            raise Unsafe("Cannot confirm the visible window")
        for c in clients:
            if (
                c["address"] == win["address"]
                or not c["mapped"]
                or c["hidden"]
                or (c["workspace"]["id"] != ws and not c.get("pinned"))
            ):
                continue
            a, b = c["at"]
            cw, ch = c["size"]
            if a < x + w and a + cw > x and b < y + h and b + ch > top:
                raise Unsafe("Overlapping windows. Isolate the target first.")
        # A notification or a lock surface is not a child of the chosen app.
        layers = capture.hypr_json("layers")
        if not isinstance(layers, dict):
            raise Unsafe("Cannot confirm visible layers")
        for level, surfaces in layers.get(m["name"], {}).get("levels", {}).items():
            if str(level) not in ("2", "3"):
                continue
            for layer in surfaces:
                if layer.get("namespace") == "waymoth-overlay":
                    continue
                a, b = layer["x"], layer["y"]
                if (
                    a < x + w
                    and a + layer["w"] > x
                    and b < y + h
                    and b + layer["h"] > top
                ):
                    raise Unsafe("Overlay on the shared area. Dismiss it first.")
        return Target(
            win["address"],
            win["pid"],
            app,
            ws,
            m["name"],
            layout,
            (x, y, w, h),
            (x, top, w, y + h - top),
        )
    except (KeyError, ValueError, TypeError, ArithmeticError) as exc:
        raise Unsafe("Cannot confirm window identity and display geometry") from exc


def validate(action, target, cursor, direct=False):
    """Resolve one proposal, without invoking input. Return global logical points."""
    kind, p = action["kind"], dict(action["params"])
    fields = {
        "move": {"x", "y"},
        "click": {"x", "y", "button", "count"},
        "drag": {"x1", "y1", "x2", "y2", "button"},
        "scroll": {"x", "y", "dx", "dy"},
        "type": {"text"},
        "key": {"combo"},
    }
    if kind not in fields or p.keys() - fields[kind]:
        raise Unsafe("Unexpected action fields")
    if (
        p.get("button", "left") not in ("left", "middle", "right")
        or p.get("count", 1) != 1
    ):
        raise Unsafe("Only a single button press can be reviewed")
    if kind in ("move", "click", "scroll"):
        if "x" not in p and "y" not in p and kind != "move" and cursor:
            p["x"], p["y"] = target.point(*cursor, direct=True)
        else:
            p["x"], p["y"] = target.point(p.get("x"), p.get("y"), direct)
    if kind == "drag":
        for key in ("1", "2"):
            p["x" + key], p["y" + key] = target.point(
                p.get("x" + key), p.get("y" + key), direct
            )
    if kind == "scroll":
        for key in ("dx", "dy"):
            n = p.get(key, 0)
            if (
                type(n) not in (int, float)
                or not math.isfinite(n)
                or abs(n) > 10
                or int(n) != n
            ):
                raise Unsafe("Expected at most ten whole scroll steps")
    if kind == "type":
        text = p.get("text")
        if (
            not isinstance(text, str)
            or not text
            or len(text) > 120
            or not text.isprintable()
        ):
            raise Unsafe(
                "Review one short printable line at a time. Enter is a separate action."
            )
    if kind == "key":
        combo = p.get("combo")
        if (
            not isinstance(combo, str)
            or not combo.isascii()
            or not combo.isprintable()
            or any(c.isspace() for c in combo)
        ):
            raise Unsafe("Invalid key combination")
        parts = combo.upper().split("+")
        if (
            not all(x in ("CTRL", "CONTROL", "SHIFT", "ALT") for x in parts[:-1])
            or len(parts) > 4
            or len(set(parts)) != len(parts)
            or parts[-1] in ("SUPER", "META", "LOGO", "CTRL", "CONTROL", "ALT", "SHIFT")
            or ("ALT" in parts and parts[-1] in ("TAB", "F4", "ESC", "ESCAPE"))
        ):
            raise Unsafe("Unsupported or global shortcut")
        resolve_key(parts[-1])
    return {"kind": kind, "params": p}
