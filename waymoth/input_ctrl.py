"""Synthetic input for Hyprland/Wayland.

- Cursor positioning: Hyprland Lua dispatcher `hl.dsp.cursor.move({x, y})`.
- Clicks and scroll: unprivileged `wlrctl` (Wayland virtual-pointer) when installed,
  falling back to evdev UInput (/dev/uinput).
- Key combos and Unicode text: unprivileged `wtype` (virtual-keyboard) when installed,
  falling back to evdev UInput for key combos.
- Drags: evdev UInput virtual mouse (/dev/uinput).

All physical actions are serialized through one lock and update `expected_pos`,
which the daemon uses to detect the human taking over the mouse.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import threading
from contextlib import contextmanager, suppress

try:
    from evdev import UInput
    from evdev import ecodes as e
except (ImportError, OSError):  # Optional for pointing and read-only guidance.
    UInput = None
    e = None

from . import capture

# Key names -> evdev codes.
_SPECIAL_KEYS = {
    "ENTER": "KEY_ENTER",
    "RETURN": "KEY_ENTER",
    "TAB": "KEY_TAB",
    "ESC": "KEY_ESC",
    "ESCAPE": "KEY_ESC",
    "SPACE": "KEY_SPACE",
    "BACKSPACE": "KEY_BACKSPACE",
    "DELETE": "KEY_DELETE",
    "DEL": "KEY_DELETE",
    "INSERT": "KEY_INSERT",
    "HOME": "KEY_HOME",
    "END": "KEY_END",
    "PAGEUP": "KEY_PAGEUP",
    "PAGEDOWN": "KEY_PAGEDOWN",
    "UP": "KEY_UP",
    "DOWN": "KEY_DOWN",
    "LEFT": "KEY_LEFT",
    "RIGHT": "KEY_RIGHT",
    "MINUS": "KEY_MINUS",
    "PLUS": "KEY_EQUAL",
    "EQUAL": "KEY_EQUAL",
    "SLASH": "KEY_SLASH",
    "COMMA": "KEY_COMMA",
    "DOT": "KEY_DOT",
    "PERIOD": "KEY_DOT",
    "SEMICOLON": "KEY_SEMICOLON",
    "APOSTROPHE": "KEY_APOSTROPHE",
    "BACKSLASH": "KEY_BACKSLASH",
    "GRAVE": "KEY_GRAVE",
    "LEFTBRACKET": "KEY_LEFTBRACE",
    "RIGHTBRACKET": "KEY_RIGHTBRACE",
    "F1": "KEY_F1",
    "F2": "KEY_F2",
    "F3": "KEY_F3",
    "F4": "KEY_F4",
    "F5": "KEY_F5",
    "F6": "KEY_F6",
    "F7": "KEY_F7",
    "F8": "KEY_F8",
    "F9": "KEY_F9",
    "F10": "KEY_F10",
    "F11": "KEY_F11",
    "F12": "KEY_F12",
}

_MODIFIER_KEYS = {
    "CTRL": "KEY_LEFTCTRL",
    "CONTROL": "KEY_LEFTCTRL",
    "SHIFT": "KEY_LEFTSHIFT",
    "ALT": "KEY_LEFTALT",
    "SUPER": "KEY_LEFTMETA",
    "META": "KEY_LEFTMETA",
    "LOGO": "KEY_LEFTMETA",
}

_SYMBOL_KEYS = {
    "-": "KEY_MINUS",
    "=": "KEY_EQUAL",
    "/": "KEY_SLASH",
    ",": "KEY_COMMA",
    ".": "KEY_DOT",
    ";": "KEY_SEMICOLON",
    "'": "KEY_APOSTROPHE",
    "\\": "KEY_BACKSLASH",
    "`": "KEY_GRAVE",
    "[": "KEY_LEFTBRACE",
    "]": "KEY_RIGHTBRACE",
}


def resolve_key(name: str) -> str:
    """Resolve a key name to an evdev KEY_* code name."""
    raw = name.strip()
    up = raw.upper()
    if up in _SPECIAL_KEYS:
        return _SPECIAL_KEYS[up]
    if up in _MODIFIER_KEYS:
        return _MODIFIER_KEYS[up]
    if len(raw) == 1:
        ch = raw
        if ch.isalpha():
            return "KEY_" + ch.upper()
        if ch.isdigit():
            return "KEY_" + ch
        if ch in _SYMBOL_KEYS:
            return _SYMBOL_KEYS[ch]
        up_sym = {
            "!": ("KEY_1", True),
            "@": ("KEY_2", True),
            "#": ("KEY_3", True),
            "$": ("KEY_4", True),
            "%": ("KEY_5", True),
            "^": ("KEY_6", True),
            "&": ("KEY_7", True),
            "*": ("KEY_8", True),
            "(": ("KEY_9", True),
            ")": ("KEY_0", True),
            "_": ("KEY_MINUS", True),
            "+": ("KEY_EQUAL", True),
            ":": ("KEY_SEMICOLON", True),
            '"': ("KEY_APOSTROPHE", True),
            "<": ("KEY_COMMA", True),
            ">": ("KEY_DOT", True),
            "?": ("KEY_SLASH", True),
            "{": ("KEY_LEFTBRACE", True),
            "}": ("KEY_RIGHTBRACE", True),
            "|": ("KEY_BACKSLASH", True),
            "~": ("KEY_GRAVE", True),
        }
        if ch in up_sym:
            return up_sym[ch][0]
    raise ValueError(f"unknown key name: {name!r}")


_NEEDS_SHIFT = {
    "!",
    "@",
    "#",
    "$",
    "%",
    "^",
    "&",
    "*",
    "(",
    ")",
    "_",
    "+",
    ":",
    '"',
    "<",
    ">",
    "?",
    "{",
    "}",
    "|",
    "~",
}


def _build_keycodes() -> list[int]:
    if e is None:
        return []
    codes = set()
    for code in (
        list(_SPECIAL_KEYS.values())
        + list(_MODIFIER_KEYS.values())
        + list(_SYMBOL_KEYS.values())
        + [f"KEY_{c}" for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"]
    ):
        if hasattr(e, code):
            codes.add(getattr(e, code))
    return sorted(codes)


_ALL_KEYCODES = _build_keycodes()

_EVDEV_TO_XKB = {
    "KEY_ENTER": "Return",
    "KEY_TAB": "Tab",
    "KEY_ESC": "Escape",
    "KEY_SPACE": "space",
    "KEY_BACKSPACE": "BackSpace",
    "KEY_DELETE": "Delete",
    "KEY_INSERT": "Insert",
    "KEY_HOME": "Home",
    "KEY_END": "End",
    "KEY_PAGEUP": "Prior",
    "KEY_PAGEDOWN": "Next",
    "KEY_UP": "Up",
    "KEY_DOWN": "Down",
    "KEY_LEFT": "Left",
    "KEY_RIGHT": "Right",
    "KEY_MINUS": "minus",
    "KEY_EQUAL": "equal",
    "KEY_SLASH": "slash",
    "KEY_COMMA": "comma",
    "KEY_DOT": "period",
    "KEY_SEMICOLON": "semicolon",
    "KEY_APOSTROPHE": "apostrophe",
    "KEY_BACKSLASH": "backslash",
    "KEY_GRAVE": "grave",
    "KEY_LEFTBRACE": "bracketleft",
    "KEY_RIGHTBRACE": "bracketright",
    **{f"KEY_F{n}": f"F{n}" for n in range(1, 13)},
    **{f"KEY_{c}": c.lower() for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"},
}

_WTYPE_MODS = {
    "CTRL": "ctrl",
    "CONTROL": "ctrl",
    "SHIFT": "shift",
    "ALT": "alt",
    "SUPER": "logo",
    "META": "logo",
    "LOGO": "logo",
}


class InputController:
    def __init__(self, cursor_speed: float = 1.0, dry_run: bool = False) -> None:
        self.cursor_speed = float(cursor_speed)
        self.dry_run = dry_run
        self.expected_pos: tuple[int, int] | None = None
        self._lock = threading.RLock()
        self._ui = None
        self._kb = None
        self._closed = False
        self._abort = threading.Event()
        self._guard = None

    @contextmanager
    def guarded(self, abort, guard):
        with self._lock:
            self._abort, self._guard = abort, guard
            try:
                self._check()
                yield
            finally:
                self._guard = None

    def _check(self, pixels=False):
        if self._guard is None or self._closed or self._abort.is_set():
            raise InterruptedError("input cancelled")
        self._guard(pixels)
        if self._abort.is_set():
            raise InterruptedError("input cancelled")

    def _delay(self, seconds):
        if self._abort.wait(seconds):
            raise InterruptedError("input cancelled")

    def _has_wlrctl(self) -> bool:
        return self._ui is None and shutil.which("wlrctl") is not None

    def _has_wtype(self) -> bool:
        return self._kb is None and shutil.which("wtype") is not None

    def _run_tool(
        self,
        cmd: list[str],
        stdin: bytes | None = None,
        label: str = "input",
    ) -> None:
        with subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ) as proc:
            try:
                proc.communicate(stdin, timeout=0.05)
            except subprocess.TimeoutExpired:
                try:
                    for _ in range(20):
                        self._check()
                        if proc.poll() is not None:
                            break
                        self._delay(0.025)
                    else:
                        raise RuntimeError(f"{label} timeout") from None
                finally:
                    if proc.poll() is None:
                        proc.kill()
            if proc.returncode:
                raise RuntimeError(f"{label} failed")

    def _init_devices(self) -> None:
        if self._ui and self._kb:
            return
        if UInput is None:
            raise RuntimeError("evdev unavailable")
        self._ui = UInput(
            {
                e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE],
                e.EV_REL: [e.REL_X, e.REL_Y, e.REL_WHEEL, e.REL_HWHEEL],
            },
            name="waymoth-mouse",
        )
        self._kb = UInput({e.EV_KEY: _ALL_KEYCODES}, name="waymoth-keyboard")

    def close(self) -> None:
        self._closed = True
        for dev in (self._ui, self._kb):
            if dev is not None:
                with suppress(OSError):
                    dev.close()
        self._ui = None
        self._kb = None

    # -- cursor ---------------------------------------------------------
    def cursor_pos(self) -> tuple[int, int] | None:
        return capture.cursor_pos()

    def _dispatch_move(self, x: int, y: int) -> None:
        self._check()
        ok, out = capture.hypr_dispatch(
            f"hl.dsp.cursor.move({{x={int(x)},y={int(y)}}})"
        )
        if not ok:
            raise RuntimeError(f"cursor move failed: {out[:160]}")
        self.expected_pos = (int(x), int(y))

    def move_to(
        self,
        x: float,
        y: float,
        speed: float | None = None,
        animate: bool | None = None,
    ) -> None:
        with self._lock:
            tx, ty = round(x), round(y)
            if self.dry_run:
                return
            sp = self.cursor_speed if speed is None else float(speed)
            if animate is None:
                animate = sp < 0.999
            if not animate:
                self._dispatch_move(tx, ty)
            else:
                start = self.cursor_pos() or (tx, ty)
                dx, dy = tx - start[0], ty - start[1]
                dist = (dx * dx + dy * dy) ** 0.5
                if dist > 2:
                    steps = max(2, min(40, int(dist / max(10.0, 220.0 * sp))))
                    dur = max(0.08, min(1.2, dist / (1800.0 * max(0.05, sp))))
                    for i in range(1, steps + 1):
                        t = i / steps
                        f = t * t * (3 - 2 * t)
                        self._dispatch_move(
                            round(start[0] + dx * f), round(start[1] + dy * f)
                        )
                        self._delay(dur / steps)
                else:
                    self._dispatch_move(tx, ty)
            self.expected_pos = (tx, ty)

    def sync_expected(self) -> None:
        pos = self.cursor_pos()
        if pos:
            self.expected_pos = pos

    # -- buttons ----------------------------------------------------------
    def _emit(self, dev, ev_type: int, code: int, value: int) -> None:
        dev.write(ev_type, code, value)
        dev.syn()

    def _button_code(self, button: str) -> int:
        return {
            "left": e.BTN_LEFT,
            "right": e.BTN_RIGHT,
            "middle": e.BTN_MIDDLE,
        }.get((button or "left").lower(), e.BTN_LEFT)

    def click(
        self,
        x: float | None = None,
        y: float | None = None,
        button: str = "left",
        count: int = 1,
    ) -> None:
        with self._lock:
            if x is not None and y is not None:
                self.move_to(x, y)
            if self.dry_run:
                self.sync_expected_dry()
                return
            if count != 1:
                raise ValueError("single press only")
            btn = (button or "left").lower()
            if btn not in ("left", "right", "middle"):
                btn = "left"
            if self._has_wlrctl():
                self._check(pixels=True)
                self._run_tool(["wlrctl", "pointer", "click", btn], label="click")
                return
            self._init_devices()
            code = self._button_code(btn)
            self._check(pixels=True)
            try:
                self._emit(self._ui, e.EV_KEY, code, 1)
                self._delay(0.04)
            finally:
                self._emit(self._ui, e.EV_KEY, code, 0)

    def sync_expected_dry(self) -> None:
        if not self.dry_run:
            self.sync_expected()

    def drag(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        button: str = "left",
        duration: float | None = None,
    ) -> None:
        with self._lock:
            self.move_to(x1, y1)
            if self.dry_run:
                self.move_to(x2, y2)
                return
            self._init_devices()
            code = self._button_code(button)
            dx, dy = x2 - x1, y2 - y1
            dist = (dx * dx + dy * dy) ** 0.5
            if duration is None:
                duration = max(
                    0.25, min(1.6, dist / (1200.0 * max(0.05, self.cursor_speed)))
                )
            steps = max(4, min(30, int(dist / 15)))
            self._check(pixels=True)
            try:
                self._emit(self._ui, e.EV_KEY, code, 1)
                self._delay(0.08)
                for i in range(1, steps + 1):
                    f = i / steps
                    self._dispatch_move(round(x1 + dx * f), round(y1 + dy * f))
                    self._delay(duration / steps)
            finally:
                self._emit(self._ui, e.EV_KEY, code, 0)

    def scroll(
        self,
        dx: float = 0,
        dy: float = 0,
        x: float | None = None,
        y: float | None = None,
    ) -> None:
        with self._lock:
            if x is not None and y is not None:
                self.move_to(x, y)
            if self.dry_run:
                return
            if self._has_wlrctl():
                self._check(pixels=True)
                for step_dy, step_dx, count in (
                    (1 if dy > 0 else -1, 0, abs(int(dy))),
                    (0, 1 if dx > 0 else -1, abs(int(dx))),
                ):
                    for _ in range(count):
                        self._check()
                        self._run_tool(
                            ["wlrctl", "pointer", "scroll", str(step_dy), str(step_dx)],
                            label="scroll",
                        )
                        self._delay(0.03)
                return
            self._init_devices()
            self._check(pixels=True)
            for axis, delta in ((e.REL_WHEEL, -dy), (e.REL_HWHEEL, dx)):
                for _ in range(abs(int(delta))):
                    self._check()
                    self._emit(self._ui, e.EV_REL, axis, 1 if delta > 0 else -1)
                    self._delay(0.03)

    # -- keyboard ---------------------------------------------------------
    def _tap(self, code_name: str, mods: list[str] | None = None) -> None:
        mod_list = [m.upper() for m in (mods or [])]
        if (
            self._has_wtype()
            and code_name in _EVDEV_TO_XKB
            and all(m in _WTYPE_MODS for m in mod_list)
        ):
            self._check(pixels=True)
            wmods = [_WTYPE_MODS[m] for m in mod_list]
            cmd = ["wtype"]
            for m in wmods:
                cmd.extend(["-M", m])
            cmd.extend(["-k", _EVDEV_TO_XKB[code_name]])
            for m in reversed(wmods):
                cmd.extend(["-m", m])
            self._run_tool(cmd, label="key")
            return
        self._init_devices()
        codes = [getattr(e, _MODIFIER_KEYS[m]) for m in mod_list]
        codes.append(getattr(e, code_name))
        held = []
        try:
            for code in codes:
                self._check(pixels=True)
                held.append(code)
                self._emit(self._kb, e.EV_KEY, code, 1)
                self._delay(0.02)
        finally:
            for code in reversed(held):
                self._emit(self._kb, e.EV_KEY, code, 0)

    def type_text(self, text: str) -> None:
        if self.dry_run:
            return
        if not text.isprintable():
            raise ValueError("control characters require separate approval")
        with self._lock:
            for i in range(0, len(text), 8):
                self._check(pixels=i == 0)
                self._run_tool(
                    ["wtype", "-"], stdin=text[i : i + 8].encode(), label="typing"
                )

    def key(self, combo: str) -> None:
        parts = [p for p in re.split(r"\s*\+\s*", combo.strip()) if p]
        if not parts:
            return
        *mods, last = parts
        if self.dry_run:
            return
        # Shifted symbol key (e.g. "?"): add shift automatically.
        need_shift = last in _NEEDS_SHIFT and "SHIFT" not in [m.upper() for m in mods]
        code = resolve_key(last)
        with self._lock:
            self._tap(code, mods + (["SHIFT"] if need_shift else []))

    def set_speed(self, factor: float) -> None:
        self.cursor_speed = max(0.05, min(8.0, float(factor)))
