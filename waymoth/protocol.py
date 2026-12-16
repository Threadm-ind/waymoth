"""Model output protocol: streaming JSON-object extraction and action normalization.

The model is prompted to emit one compact JSON object per line, e.g.

    {"say": "Opening Settings."}
    {"move": [612, 340]}
    {"click": true}

This module extracts complete JSON objects from a growing text stream (so an
action can start executing before the whole response finishes) and turns each
object into normalized actions for the daemon.
"""

import json
import re
from typing import Any


class ObjectStream:
    """Incrementally extract complete JSON objects from streamed text."""

    def __init__(self) -> None:
        self.buf = ""

    def feed(self, text: str) -> list[dict]:
        self.buf += text
        out: list[dict] = []
        while True:
            start = self.buf.find("{")
            if start < 0:
                # No object can start here; drop all but a small tail.
                if len(self.buf) > 1:
                    self.buf = self.buf[-1]
                break
            if start > 0:
                self.buf = self.buf[start:]
            end = self._match(0)
            if end < 0:
                break  # incomplete object; wait for more text
            candidate = self.buf[: end + 1]
            try:
                obj = json.loads(candidate)
            except (ValueError, RecursionError):
                self.buf = self.buf[1:]
                continue
            if isinstance(obj, dict):
                out.append(obj)
            self.buf = self.buf[end + 1 :]
        return out

    def _match(self, start: int) -> int:
        depth = 0
        in_str = False
        esc = False
        for idx in range(start, len(self.buf)):
            ch = self.buf[idx]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        return idx
        return -1


def _as_xy(value: Any) -> tuple[int, int] | None:
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        x, y = value[:2]
    elif isinstance(value, dict) and "x" in value and "y" in value:
        x, y = value["x"], value["y"]
    else:
        return None
    try:
        return round(float(x)), round(float(y))
    except (TypeError, ValueError, OverflowError):
        return None


def _act(kind: str, params: dict, risky: bool) -> dict:
    return {"kind": kind, "params": params, "risky": risky}


def normalize_actions(obj: dict) -> list[dict]:
    """Turn one parsed model JSON object into normalized action dicts."""
    if not isinstance(obj, dict):
        return []
    risky = bool(obj.get("risky") or obj.get("confirm"))
    actions: list[dict] = []

    # --- non-physical / presentation actions first -------------------------
    if "say" in obj and obj["say"] not in (None, "", False):
        actions.append(_act("say", {"text": str(obj["say"])}, False))

    if "draw" in obj:
        draw = obj["draw"]
        if isinstance(draw, str):
            params = {
                k: v for k, v in obj.items() if k not in ("draw", "risky", "confirm")
            }
            params["shape"] = draw
            actions.append(_normalize_draw(params))
        elif isinstance(draw, dict):
            params = dict(draw)
            for k in ("x", "y", "r", "w", "h", "x1", "y1", "x2", "y2", "text", "color"):
                if k in obj and k not in params:
                    params[k] = obj[k]
            actions.append(_normalize_draw(params))

    if "label" in obj:
        lab = obj["label"]
        if isinstance(lab, dict):
            params = dict(lab)
        else:
            params = {"x": obj.get("x"), "y": obj.get("y"), "text": str(lab)}
        actions.append(_act("label", _clean(params), False))

    if obj.get("clear") is True:
        actions.append(_act("clear", {}, False))

    # --- physical actions ---------------------------------------------------
    if "move" in obj:
        xy = _as_xy(obj["move"])
        if xy:
            actions.append(_act("move", {"x": xy[0], "y": xy[1]}, risky))

    if "click" in obj:
        val = obj["click"]
        params: dict = {}
        if val is True:
            params = {}
        else:
            xy = _as_xy(val)
            if xy:
                params = {"x": xy[0], "y": xy[1]}
        button = obj.get("button")
        if isinstance(val, dict) and "button" in val:
            button = val["button"]
        if button:
            params["button"] = str(button)
        count = obj.get("count")
        if count:
            try:
                params["count"] = max(1, min(3, int(count)))
            except (TypeError, ValueError):
                pass
        if val is True or params.get("x") is not None:
            actions.append(_act("click", params, risky))

    if "drag" in obj:
        val = obj["drag"]
        params = {}
        if isinstance(val, (list, tuple)) and len(val) >= 4:
            params = {
                "x1": int(val[0]),
                "y1": int(val[1]),
                "x2": int(val[2]),
                "y2": int(val[3]),
            }
        elif isinstance(val, dict):
            if "from" in val and "to" in val:
                a, b = _as_xy(val["from"]), _as_xy(val["to"])
                if a and b:
                    params = {"x1": a[0], "y1": a[1], "x2": b[0], "y2": b[1]}
            else:
                xy1 = _as_xy(val)
                xy2 = _as_xy({"x": val.get("x2"), "y": val.get("y2")})
                if xy1 and xy2:
                    params = {"x1": xy1[0], "y1": xy1[1], "x2": xy2[0], "y2": xy2[1]}
            if "button" in val:
                params["button"] = str(val["button"])
        if params:
            actions.append(_act("drag", params, risky))

    if "scroll" in obj:
        val = obj["scroll"]
        dx = dy = 0.0
        if isinstance(val, (list, tuple)) and len(val) >= 2:
            dx, dy = float(val[0]), float(val[1])
        elif isinstance(val, dict):
            dx = float(val.get("dx", 0))
            dy = float(val.get("dy", 0))
        elif isinstance(val, (int, float)):
            dy = float(val)
        if dx or dy:
            params = {"dx": dx, "dy": dy}
            if "x" in obj and "y" in obj:
                params["x"], params["y"] = int(obj["x"]), int(obj["y"])
            actions.append(_act("scroll", params, risky))

    if "type" in obj and isinstance(obj["type"], str):
        actions.append(_act("type", {"text": obj["type"]}, risky))

    if "key" in obj and isinstance(obj["key"], str):
        actions.append(_act("key", {"combo": obj["key"]}, risky))

    if "wait" in obj:
        try:
            ms = int(obj["wait"])
            if ms > 0:
                actions.append(_act("wait", {"ms": min(ms, 10000)}, False))
        except (TypeError, ValueError):
            pass

    # --- terminal / conversational ------------------------------------------
    if "ask" in obj and obj["ask"] not in (None, "", False):
        actions.append(_act("ask", {"text": str(obj["ask"])}, False))

    if "done" in obj and obj["done"] not in (None, False):
        text = "" if obj["done"] is True else str(obj["done"])
        actions.append(_act("done", {"text": text}, False))

    return actions


def _normalize_draw(params: dict) -> dict:
    shape = str(params.get("shape") or "").lower()
    cleaned = _clean(params)
    cleaned["shape"] = shape
    return _act("draw", cleaned, False)


def _clean(d: dict) -> dict:
    out = {}
    for k, v in d.items():
        if k in ("risky", "confirm"):
            continue
        if isinstance(v, (int, float, str, bool)) or v is None:
            out[k] = v
    return out


def describe_action(action: dict) -> str:
    """Short human description used for event logs and confirm prompts."""
    kind = action.get("kind", "?")
    p = action.get("params", {})
    if kind == "move":
        return f"move cursor to {p.get('x')},{p.get('y')}"
    if kind == "click":
        if p.get("x") is not None:
            return f"{p.get('button', 'left')} click at {p.get('x')},{p.get('y')}"
        return f"{p.get('button', 'left')} click at current cursor"
    if kind == "drag":
        return f"drag {p.get('x1')},{p.get('y1')} -> {p.get('x2')},{p.get('y2')}"
    if kind == "scroll":
        return f"scroll dx={p.get('dx')} dy={p.get('dy')}"
    if kind == "type":
        text = str(p.get("text", ""))
        short = text if len(text) <= 60 else text[:57] + "..."
        return f'type "{short}"'
    if kind == "key":
        return f"press {p.get('combo')}"
    if kind == "wait":
        return f"wait {p.get('ms')}ms"
    if kind == "say":
        return f'say "{p.get("text", "")}"'
    if kind in ("draw", "label"):
        return f"{kind} {p.get('shape', '')} {p.get('text', '')}".strip()
    if kind in ("clear", "ask", "done"):
        return f"{kind} {p.get('text', '')}".strip()
    return kind


_SPOKEN_PREFIX = re.compile(
    r"^(?:(?:hey,?\s+)?waymoth,?\s+|(?:please,?\s+)?(?:can|could)\s+you\s+|please,?\s+)+",
    re.IGNORECASE,
)
_KEY_ALIASES = {
    "CONTROL": "CTRL",
    "CTL": "CTRL",
    "RETURN": "ENTER",
    "ESC": "ESCAPE",
    "DEL": "DELETE",
    "BS": "BACKSPACE",
    "SPACEBAR": "SPACE",
    "SPACE BAR": "SPACE",
    "PAGE UP": "PAGEUP",
    "PGUP": "PAGEUP",
    "PAGE DOWN": "PAGEDOWN",
    "PGDN": "PAGEDOWN",
    "ARROW UP": "UP",
    "ARROW DOWN": "DOWN",
    "ARROW LEFT": "LEFT",
    "ARROW RIGHT": "RIGHT",
}


def _strip_prefix(text: str) -> str:
    return _SPOKEN_PREFIX.sub("", text.strip()).strip()


def parse_local_command(
    text: str, last_scroll: tuple[int, int] | None = None
) -> dict | None:
    """Parse unambiguous deterministic local commands that skip model inference.

    Physical commands still go through safety.validate() and local Allow-once review.
    """
    if not isinstance(text, str) or not text.strip():
        return None
    raw = _strip_prefix(text)
    if not raw:
        return None

    # Preserve exact text payload for `type` and `label`.
    m = re.match(r"^type\s+(.+)$", raw, re.IGNORECASE)
    if m and m.group(1).strip():
        return _act("type", {"text": m.group(1)}, False)

    m = re.match(
        r"^(?:label|mark)\s+(.+?)\s+at\s+(\d+)\s*,\s*(\d+)\s*[.!?]*$",
        raw,
        re.IGNORECASE,
    )
    if m:
        return _act(
            "label",
            {
                "text": m.group(1).strip().strip("\"'"),
                "x": int(m.group(2)),
                "y": int(m.group(3)),
            },
            False,
        )
    m = re.match(r"^(?:label|mark)\s+(.+)$", raw, re.IGNORECASE)
    if m and m.group(1).strip():
        return _act("label", {"text": m.group(1).strip().strip("\"'")}, False)

    clean = re.sub(r"[.!?]+$", "", raw).strip()
    clean = re.sub(r",?\s+please$", "", clean, flags=re.IGNORECASE).strip()
    low = re.sub(r"\s+", " ", clean.lower())

    if low in ("clear", "clear annotations", "clear labels", "clear marks"):
        return _act("clear", {}, False)

    if last_scroll and low in (
        "a little more",
        "a bit more",
        "scroll a little more",
        "scroll a bit more",
        "more",
    ):
        dx_dir, dy_dir = last_scroll
        if dx_dir or dy_dir:
            return _act("scroll", {"dx": dx_dir * 2, "dy": dy_dir * 2}, False)

    m = re.match(
        r"^scroll\s+(down|up|left|right)(?:\s+(a\s+bit|a\s+little|a\s+lot|\d+))?$",
        low,
    )
    if m:
        direction, amt = m.group(1), m.group(2)
        if amt is None:
            steps = 3
        elif amt in ("a bit", "a little"):
            steps = 2
        elif amt == "a lot":
            steps = 6
        else:
            steps = max(1, min(10, int(amt)))
        dx, dy = {
            "down": (0, steps),
            "up": (0, -steps),
            "right": (steps, 0),
            "left": (-steps, 0),
        }[direction]
        return _act("scroll", {"dx": dx, "dy": dy}, False)

    m = re.match(
        r"^(?:(left|right|middle)\s+)?click(?:\s+(?:at\s+)?(\d+)\s*[,\s]\s*(\d+))?$",
        low,
    )
    if m:
        params: dict[str, Any] = {}
        if m.group(1):
            params["button"] = m.group(1)
        if m.group(2) is not None and m.group(3) is not None:
            params["x"] = int(m.group(2))
            params["y"] = int(m.group(3))
        return _act("click", params, False)

    m = re.match(r"^press\s+(.+)$", clean, re.IGNORECASE)
    if m:
        parts = [p.strip().upper() for p in re.split(r"\s*\+\s*", m.group(1).strip())]
        if parts and all(parts):
            norm = [_KEY_ALIASES.get(re.sub(r"\s+", " ", p), p) for p in parts]
            if not any(" " in p for p in norm):
                return _act("key", {"combo": "+".join(norm)}, False)

    return None
