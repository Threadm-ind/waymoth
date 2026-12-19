"""Waymoth CLI."""

from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import sys
import time
from pathlib import Path

if __package__ in (None, ""):  # run as a script
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from . import __version__, config
from .client import Client, DaemonUnavailable
from .protocol import describe_action
from .safety import MODES


def fmt_event(ev: dict) -> str | None:
    t = ev.get("type")
    if t == "user":
        return "correction received" if not ev.get("text") else f"you> {ev['text']}"
    if t == "say":
        return f"waymoth> {ev.get('text', '')}"
    if t == "action":
        params = dict(ev.get("params") or {})
        desc = describe_action({"kind": ev.get("kind"), "params": params})
        st = ev.get("status", "ok")
        extra = "" if st == "ok" else f"  [{st}: {ev.get('error', '')}]"
        return f"  · {desc}{extra}"
    if t == "annotate":
        return f"  ✎ {ev.get('desc', '')}"
    if t == "done":
        return f"result> {ev.get('text', '')}"
    if t == "error":
        return f"error> {ev.get('text', '')}"
    if t == "takeover":
        return "  ⚑ user took over the mouse"
    if t == "confirm":
        return f"  Review {ev.get('desc', '')} on the local overlay. Silence cancels."
    if t == "cancelled":
        return f"  ✖ cancelled {ev.get('desc', '')}"
    if t == "ask":
        return f"waymoth asks> {ev.get('text', '')}"
    if t == "turn":
        return f"  (turn {ev.get('n')} · {ev.get('ms')}ms)"
    if t == "session":
        return f"[session {ev.get('state')}]"
    if t == "voice":
        if ev.get("text"):
            return f"voice> {ev.get('text')}"
        return None
    return None


def _status_line(st: dict) -> str:
    s = st.get("session", {})
    bits = [
        f"state={s.get('state')}",
        f"active={s.get('active')}",
        f"session={s.get('id')}",
        f"phase={s.get('phase')}",
        f"verified={s.get('verified', False)}",
        f"mode={s.get('mode')}",
    ]
    if s.get("task"):
        bits.append(f"task={s.get('task')[:80]!r}")
    bits.append(f"turns={s.get('turns')}/{s.get('max_steps')}")
    bits.append(f"model={s.get('model')}:{s.get('effort')}")
    if s.get("awaiting_user"):
        bits.append("awaiting_user")
    return " ".join(bits)


def cmd_run(c, args) -> int:
    instruction = " ".join(args.instruction).strip()
    if not instruction:
        print("waymoth: empty instruction", file=sys.stderr)
        return 2
    c.ensure_daemon()
    opts = {
        "mode": args.mode or ("teach" if args.coach else "show"),
        "coach": args.coach,
        "dry_run": args.dry_run,
        "no_overlay": args.no_overlay,
        "expect_text": args.expect_text,
        "point": args.point,
        "lesson": args.lesson,
        "local_only": args.local_only,
    }
    if args.model:
        opts["model"] = args.model
    if args.effort:
        opts["effort"] = args.effort
    if args.speed is not None:
        opts["cursor_speed"] = args.speed
    if args.max_steps is not None:
        opts["max_steps"] = args.max_steps
    if args.fps is not None:
        opts["fps"] = args.fps
    if args.frames is not None:
        opts["frames"] = args.frames
    if args.confirm is not None:
        opts["confirm"] = args.confirm
    res = c.rpc(
        "start",
        instruction=instruction,
        supervised=not (args.detach or args.wait),
        **opts,
    )
    if args.detach:
        print(f"started session {res.get('session_id')}")
        return 0

    seq = 0
    deadline = time.time() + args.wait if args.wait else None
    final_state = "working"
    while True:
        try:
            st = c.rpc("status", since_seq=seq)
        except DaemonUnavailable as exc:
            print(f"waymoth: lost daemon: {exc}", file=sys.stderr)
            return 1
        if st["session"]["id"] != res["session_id"]:
            print("Session replaced", file=sys.stderr)
            return 1
        for ev in st.get("events", []):
            seq = max(seq, ev.get("seq", 0))
            line = fmt_event(ev)
            if line and not args.json:
                print(line, flush=True)
        final_state = st["session"]["state"]
        if not st["session"]["active"] or final_state in (
            "done",
            "error",
            "stopped",
            "idle",
        ):
            # flush any final events captured in this status call
            break
        if deadline and time.time() > deadline:
            print(f"waymoth: still running after {args.wait}s ({_status_line(st)})")
            return 0
        time.sleep(0.12)

    if args.json:
        st = c.rpc("status", since_seq=0)
        print(json.dumps(st, indent=1))
    if final_state == "done":
        if not args.json:
            print(
                "Verified visible text"
                if st["session"].get("verified")
                else "Result not independently verified"
            )
        return 0
    if final_state in ("error",):
        return 1
    return 0


def cmd_status(c, args) -> int:
    try:
        st = c.rpc("status", since_seq=0)
    except DaemonUnavailable as exc:
        if args.json:
            print(json.dumps({"running": False, "error": str(exc)}))
        else:
            print(f"waymoth daemon: not running ({exc})")
        return 1
    if args.json:
        print(json.dumps(st, indent=1))
        return 0
    print(_status_line(st))
    s = st["session"]
    if s.get("done_text"):
        print(f"done: {s['done_text']}")
    if s.get("error"):
        print(f"error: {s['error']}")
    evs = st.get("events", [])
    if evs:
        print("recent:")
        for ev in evs[-args.limit :]:
            line = fmt_event(ev)
            if line:
                print(" " + line)
    return 0


def cmd_act(c, args) -> int:
    c.ensure_daemon()
    verb = args.verb
    try:
        if verb == "click":
            action = {"kind": "click", "params": {}}
            if len(args.rest) >= 2:
                action["params"]["x"] = int(args.rest[0])
                action["params"]["y"] = int(args.rest[1])
            if args.button:
                action["params"]["button"] = args.button
        elif verb == "move":
            action = {
                "kind": "move",
                "params": {"x": int(args.rest[0]), "y": int(args.rest[1])},
            }
        elif verb == "drag":
            x1, y1, x2, y2 = (int(v) for v in args.rest[:4])
            action = {
                "kind": "drag",
                "params": {"x1": x1, "y1": y1, "x2": x2, "y2": y2},
            }
            if args.button:
                action["params"]["button"] = args.button
        elif verb == "scroll":
            dy = float(args.rest[0]) if args.rest else 0.0
            dx = float(args.dx or 0.0)
            action = {"kind": "scroll", "params": {"dx": dx, "dy": dy}}
        elif verb == "type":
            action = {"kind": "type", "params": {"text": " ".join(args.rest)}}
        elif verb == "key":
            action = {"kind": "key", "params": {"combo": " ".join(args.rest)}}
        elif verb == "wait":
            action = {"kind": "wait", "params": {"ms": int(args.rest[0])}}
        else:
            print(f"waymoth: unknown act verb {verb}", file=sys.stderr)
            return 2
    except (IndexError, ValueError) as exc:
        print(f"waymoth: bad arguments for act {verb}: {exc}", file=sys.stderr)
        return 2
    res = c.rpc("act", action=action)
    if args.json:
        print(json.dumps(res))
    elif res.get("phase"):
        print(
            f"Session {res['session_id']}: review on the local overlay. No input sent yet."
        )
    else:
        for r in res.get("results", []):
            print(
                f"{r.get('kind')}: {r.get('status')}"
                + (f" ({r.get('error')})" if r.get("error") else "")
            )
    return 0 if all(r.get("status") == "ok" for r in res.get("results", [])) else 1


def cmd_annotate(c, args) -> int:
    c.ensure_daemon()
    shape = args.shape
    rest = args.rest
    try:
        if shape == "clear":
            c.rpc("clear")
            print("cleared")
            return 0
        if shape == "circle":
            item = {
                "kind": "circle",
                "x": float(rest[0]),
                "y": float(rest[1]),
                "r": float(args.r or 40),
            }
        elif shape == "arrow":
            item = {
                "kind": "arrow",
                "x1": float(rest[0]),
                "y1": float(rest[1]),
                "x2": float(rest[2]),
                "y2": float(rest[3]),
            }
        elif shape == "box":
            item = {
                "kind": "box",
                "x": float(rest[0]),
                "y": float(rest[1]),
                "w": float(rest[2]),
                "h": float(rest[3]),
            }
        elif shape == "label":
            item = {
                "kind": "label",
                "x": float(rest[0]),
                "y": float(rest[1]),
                "text": " ".join(rest[2:]),
            }
        else:
            print(f"waymoth: unknown shape {shape}", file=sys.stderr)
            return 2
    except (IndexError, ValueError) as exc:
        print(f"waymoth: bad annotation args: {exc}", file=sys.stderr)
        return 2
    if args.color:
        item["color"] = args.color
    c.rpc("annotate", item=item, ttl=args.ttl)
    print("annotated")
    return 0


def cmd_shot(c, args) -> int:
    c.ensure_daemon()
    fmt = "jpeg" if args.jpeg else "png"
    res = c.rpc("screenshot", format=fmt, timeout=70, supervised=True)
    raw = base64.b64decode(res["data"])
    if args.out:
        out = Path(args.out).expanduser()
    else:
        shots = config.STATE_DIR / "shots"
        shots.mkdir(parents=True, exist_ok=True, mode=0o700)
        ext = "jpg" if fmt == "jpeg" else "png"
        out = shots / f"waymoth-{time.strftime('%Y%m%d-%H%M%S')}.{ext}"
    out.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(
        os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
    ) as fh:
        fh.write(raw)
    if args.json:
        print(
            json.dumps(
                {
                    "path": str(out),
                    "width": res.get("width"),
                    "height": res.get("height"),
                }
            )
        )
    else:
        print(f"{out} ({res.get('width')}x{res.get('height')})")
    return 0


def cmd_listen(c, args) -> int:
    c.ensure_daemon()
    wait = args.action == "once"
    res = c.rpc(
        "listen",
        action=args.action,
        send=args.send or not wait,
        seconds=args.seconds,
        max_seconds=args.max_seconds,
        wait=wait,
        supervised=wait,
        timeout=90,
    )
    print(
        json.dumps(res)
        if args.json
        else res.get(
            "text", "Review on the local overlay" if res.get("phase") else "Stopped"
        )
    )
    return 0


def cmd_doctor(c, args) -> int:
    checks = []

    def check(name, fn):
        try:
            ok, detail = fn()
        except (OSError, ValueError, RuntimeError) as exc:
            ok, detail = False, str(exc)
        checks.append((name, bool(ok), str(detail)[:140]))
        return ok

    check(
        "wayland",
        lambda: (
            bool(os.environ.get("WAYLAND_DISPLAY")),
            os.environ.get("WAYLAND_DISPLAY", ""),
        ),
    )
    check(
        "hyprctl",
        lambda: (
            shutil.which("hyprctl") is not None,
            shutil.which("hyprctl") or "missing",
        ),
    )
    check(
        "grim",
        lambda: (shutil.which("grim") is not None, shutil.which("grim") or "missing"),
    )
    check(
        "tesseract",
        lambda: (
            bool(shutil.which("tesseract")),
            shutil.which("tesseract") or "missing",
        ),
    )
    check(
        "quickshell",
        lambda: (
            shutil.which(
                "quickshell",
            )
            is not None,
            shutil.which("quickshell") or "missing",
        ),
    )
    for filename in ("shell.qml", "Surface.qml"):
        check(
            filename,
            lambda name=filename: (
                (config.OVERLAY_QML_DIR / name).is_file(),
                "overlay file",
            ),
        )
    if not args.local:
        from .input_ctrl import UInput

        for command in ("wtype", "voxtype", "parec"):
            path = shutil.which(command)
            checks.append((Path(command).name, bool(path), path or "missing"))
        wlrctl = shutil.which("wlrctl")
        has_uinput = UInput is not None and os.access("/dev/uinput", os.W_OK)
        check(
            "pointer",
            lambda: (
                bool(wlrctl) or has_uinput,
                f"{wlrctl} (unprivileged)"
                if wlrctl
                else (
                    "evdev + /dev/uinput"
                    if has_uinput
                    else "install wlrctl, or install evdev with /dev/uinput access"
                ),
            ),
        )
        if wlrctl and not has_uinput:
            checks.append(
                ("drag", True, "optional: evdev + /dev/uinput needed only for drag")
            )
        prov = config.provider()
        check("provider", lambda: (prov in config.PROVIDERS, prov))
        if prov == "pi":
            node = shutil.which(config.node_binary())
            checks.append(
                (Path(config.node_binary()).name, bool(node), node or "missing")
            )
            check(
                "bridge", lambda: (config.BRIDGE_SCRIPT.is_file(), "Node bridge file")
            )
            check(
                "pi-runtime",
                lambda: (
                    config.pi_root() is not None,
                    "file check only; if missing, set WAYMOTH_PI_ROOT or WAYMOTH_PROVIDER",
                ),
            )
        elif prov in ("openai", "ollama"):
            check("endpoint", lambda: (True, config.openai_endpoint(prov)))
        elif prov == "codex":
            codex = config.codex_binary()
            check(
                "codex",
                lambda: (
                    bool(codex),
                    codex or "missing; install codex or set WAYMOTH_CODEX",
                ),
            )
    try:
        info = c.ping(timeout=1.5)
        check("daemon", lambda: (True, f"running pid={info.get('pid')}"))
    except DaemonUnavailable:
        check("daemon", lambda: (True, "not running (starts on demand)"))
    ok_all = True
    for name, ok, detail in checks:
        print(f"{'ok  ' if ok else 'FAIL'} {name:<12} {detail}")
        if not ok:
            ok_all = False
    return 0 if ok_all else 1


def cmd_mcp(c, args) -> int:
    from .mcp import serve

    return serve()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="waymoth",
        description="Waymoth: point out controls or review proposed actions.",
    )
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser(
        "demo", help="try a hands-on lesson offline, with no screen or service"
    )
    p = sub.add_parser("run", help="start a task session")
    p.add_argument("instruction", nargs="+")
    p.add_argument(
        "--model", help="require this configured model; never switch at runtime"
    )
    p.add_argument(
        "--mode", choices=MODES, help="default: show, or teach with --coach (no input)"
    )
    p.add_argument(
        "--coach",
        choices=config.PROVIDERS,
        help="teach from one shared image using this configured provider, then check progress locally for 30s",
    )
    p.add_argument(
        "--local-only",
        action="store_true",
        help="never use a model, even on a miss or after a correction",
    )
    p.add_argument("--point", help="local only: highlight one exact visible line")
    p.add_argument(
        "--lesson",
        nargs=3,
        action="append",
        metavar=("TARGET", "SUCCESS", "DETOUR"),
        help="teach mode only: check three exact lines locally for 30s; repeat for more steps",
    )
    p.add_argument(
        "--expect-text",
        help="check a unique visible line locally before each model turn",
    )
    p.add_argument("--effort", help="require configured effort")
    p.add_argument(
        "--speed",
        type=float,
        help="cursor speed factor (e.g. 0.5 slow, 1.0 normal, 2.0 fast)",
    )
    p.add_argument("--max-steps", type=int)
    p.add_argument("--fps", type=float, help=argparse.SUPPRESS)
    p.add_argument("--frames", type=int, help=argparse.SUPPRESS)
    p.add_argument(
        "--confirm", action="store_true", default=None, help=argparse.SUPPRESS
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="disable physical input; model requests still run after Share",
    )
    p.add_argument("--no-overlay", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--detach", action="store_true", help="return immediately")
    p.add_argument(
        "--wait",
        type=float,
        default=0.0,
        help="foreground wait cap in seconds (0 = until finished)",
    )
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("status", help="show daemon/session status")
    p.add_argument("--json", action="store_true")
    p.add_argument("--limit", type=int, default=12)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("stop", help="stop the active session")
    p.set_defaults(func=lambda c, a: (c.rpc("stop"), print("stopped"))[1] and 0)

    p = sub.add_parser("pause", help="pause the active session")
    p.set_defaults(func=lambda c, a: (c.rpc("pause"), print("paused"))[1] and 0)

    p = sub.add_parser("resume", help="resume a paused session")
    p.set_defaults(func=lambda c, a: (c.rpc("resume"), print("resumed"))[1] and 0)

    p = sub.add_parser(
        "prompt",
        help="steer an existing session; never starts one",
    )
    p.add_argument("text", nargs="+")
    p.add_argument("--mode", choices=MODES)
    p.set_defaults(
        func=lambda c, a: (
            (
                c.ensure_daemon(),
                c.rpc("prompt", text=" ".join(a.text), mode=a.mode),
                print("sent"),
            )[2]
            and 0
        )
    )

    p = sub.add_parser("say", help="show text on the overlay")
    p.add_argument("text", nargs="+")
    p.add_argument("--ttl", type=float, default=7.0)
    p.set_defaults(
        func=lambda c, a: (
            (
                c.ensure_daemon(),
                c.rpc("say", text=" ".join(a.text), ttl=a.ttl),
                print("ok"),
            )[2]
            and 0
        )
    )

    p = sub.add_parser(
        "act", help="execute a direct action (click/move/drag/scroll/type/key/wait)"
    )
    p.add_argument("verb")
    p.add_argument("rest", nargs="*")
    p.add_argument("--button")
    p.add_argument("--dx", type=float)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_act)

    p = sub.add_parser("annotate", help="draw an overlay annotation")
    p.add_argument("shape", choices=["circle", "arrow", "box", "label", "clear"])
    p.add_argument("rest", nargs="*")
    p.add_argument("--r", type=float)
    p.add_argument("--color")
    p.add_argument("--ttl", type=float, default=9.0)
    p.set_defaults(func=cmd_annotate)

    p = sub.add_parser("clear", help="clear annotations")
    p.set_defaults(
        func=lambda c, a: (c.ensure_daemon(), c.rpc("clear"), print("cleared"))[2] and 0
    )

    p = sub.add_parser("shot", help="capture the screen")
    p.add_argument("--out")
    p.add_argument("--jpeg", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_shot)

    p = sub.add_parser(
        "listen",
        help="voice input: record + transcribe (or 'toggle'/'daemon' via overlay)",
    )
    p.add_argument("action", nargs="?", default="once")
    p.add_argument("--seconds", type=float)
    p.add_argument("--max-seconds", type=float, default=15.0)
    p.add_argument(
        "--send", action="store_true", help="send transcript to the session as a prompt"
    )
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_listen)

    p = sub.add_parser("speed", help="set cursor speed factor")
    p.add_argument("factor", nargs="?", type=float)
    p.set_defaults(func=lambda c, a: _cmd_speed(c, a))

    p = sub.add_parser("daemon", help="run the daemon (foreground)")
    p.add_argument("--no-overlay", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--detach", action="store_true")
    p.set_defaults(func=lambda c, a: _cmd_daemon(c, a))

    p = sub.add_parser("shutdown", help="stop the daemon")
    p.set_defaults(
        func=lambda c, a: (c.rpc("shutdown"), print("shutting down"))[1] and 0
    )

    p = sub.add_parser("log", help="show recent daemon log lines")
    p.add_argument("--limit", type=int, default=30)
    p.set_defaults(
        func=lambda c, a: (
            (print("\n".join(c.rpc("log", limit=a.limit).get("lines", [])))) or 0
        )
    )

    p = sub.add_parser("doctor", help="check dependencies")
    p.add_argument(
        "--local", action="store_true", help="check only local pointing prerequisites"
    )
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("mcp", help="run MCP stdio server")
    p.set_defaults(func=cmd_mcp)

    args = ap.parse_args(argv)
    if args.cmd == "demo":
        from .demo import practice

        return practice()
    c = Client()
    try:
        return int(args.func(c, args) or 0)
    except DaemonUnavailable as exc:
        print(f"waymoth: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        if args.cmd in ("run", "shot", "listen"):
            c.rpc("stop")
        return 130
    except (RuntimeError, OSError) as exc:
        print(f"waymoth: {exc}", file=sys.stderr)
        return 1


def _cmd_speed(c, args) -> int:
    c.ensure_daemon()
    if args.factor is None:
        st = c.rpc("status")
        print(st["session"]["cursor_speed"])
        return 0
    c.rpc("set", cursor_speed=args.factor)
    print(f"cursor speed: {args.factor}")
    return 0


def _cmd_daemon(c, args) -> int:
    overlay = config.DEFAULTS["overlay"] and not args.no_overlay
    dry_run = args.dry_run or config.DEFAULTS["dry_run"]
    if args.detach:
        limits = {}
        if dry_run:
            limits["WAYMOTH_DRY_RUN"] = "1"
        if not overlay:
            limits["WAYMOTH_OVERLAY"] = "0"
        c.ensure_daemon(extra_env=limits)
        info = c.ping()
        if (dry_run and info.get("dry_run") is not True) or (
            not overlay and info.get("overlay_enabled") is not False
        ):
            raise RuntimeError(
                "Cannot confirm requested limits on the running daemon. Use a separate WAYMOTH_STATE_DIR."
            )
        print("daemon running:", info)
        return 0
    from .daemon import Daemon

    d = Daemon(overlay_enabled=overlay, dry_run=dry_run)
    d.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
