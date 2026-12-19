"""Screen capture and desktop context for Hyprland/Wayland."""

from __future__ import annotations

import base64
import csv
import io
import json
import subprocess
import time
from typing import Any

from PIL import Image, ImageDraw


def _run(cmd: list[str], timeout: float = 10, text: bool = False):
    return subprocess.run(
        cmd, capture_output=True, timeout=timeout, text=text, check=False
    )


def hypr_json(*args: str) -> Any:
    try:
        r = _run(["hyprctl", "-j", *args], timeout=0.5, text=True)
        if r.returncode != 0 or not r.stdout.strip():
            return None
        return json.loads(r.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError, RecursionError):
        return None


def hypr_dispatch(expr: str) -> tuple[bool, str]:
    try:
        r = _run(["hyprctl", "dispatch", expr], timeout=0.5, text=True)
        out = (r.stdout or r.stderr or "").strip()
        ok = r.returncode == 0 and (out.startswith("ok") or out == "")
        return ok, out
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        return False, str(exc)


def cursor_pos() -> tuple[int, int] | None:
    try:
        r = _run(["hyprctl", "cursorpos"], timeout=0.5, text=True)
        if r.returncode != 0 or not r.stdout.strip():
            return None
        x, y = r.stdout.strip().split(",")
        return int(x), int(y)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None


def grab_region(region) -> bytes:
    """Lossless local comparison, one logical pixel per Wayland unit."""
    x, y, w, h = region
    r = _run(
        ["grim", "-g", f"{x},{y} {w}x{h}", "-s", "1", "-t", "png", "-l", "1", "-"],
        timeout=2,
    )
    if r.returncode or not r.stdout or Image.open(io.BytesIO(r.stdout)).size != (w, h):
        raise RuntimeError("Scoped capture failed or geometry changed")
    return r.stdout


def exact_line(data: bytes, expected: str):
    """Local opt-in OCR. No fuzzy matches, ambiguous references or text dumps."""
    return exact_lines(data, {expected}).get(expected)


def _ocr(data, cancel):
    cmd = ["tesseract", "stdin", "stdout", "--psm", "11", "tsv"]
    with subprocess.Popen(
        cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    ) as proc:
        deadline = time.monotonic() + 4
        try:
            while not cancel or not cancel.is_set():
                try:
                    output, _ = proc.communicate(data, timeout=0.05 if cancel else 4)
                    if proc.returncode:
                        raise RuntimeError("Local OCR failed")
                    return output
                except subprocess.TimeoutExpired:
                    if time.monotonic() >= deadline:
                        raise
                    data = None  # communicate resumes the same pipe write
            return b""
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()


def _words(data, cancel):
    lines = {}
    for word in csv.DictReader(
        io.StringIO(_ocr(data, cancel).decode()), delimiter="\t", quoting=csv.QUOTE_NONE
    ):
        if word["level"] == "5" and word["text"]:
            key = tuple(word[k] for k in ("block_num", "par_num", "line_num"))
            lines.setdefault(key, []).append(word)
    return lines.values()


def _confident(word):
    return 85 <= float(word["conf"]) <= 100


def exact_lines(data, labels, cancel=None, *, tabs=None):
    """Return strict matches only. Optionally collect separate teaching candidates."""
    lines = _words(data, cancel)
    if tabs is not None:
        _tab_candidates(lines, labels, tabs)
    matches = {}
    for words in lines:
        text = " ".join(w["text"] for w in words)
        if text not in labels:
            continue
        if text in matches or not all(_confident(w) for w in words):
            matches[text] = None
        else:
            matches[text] = _bounds(words)
    return matches


def _tab_candidates(lines, labels, tabs):
    # A divider can make OCR group neighbouring controls into a single line.
    # Never extract a word from a phrase or choose between repeated tokens.
    seen = set()
    for words in lines:
        for i, word in enumerate(words):
            text = word["text"]
            if text not in labels or len(text) < 3 or not text.isalnum():
                continue
            isolated = (
                len(words) > 1
                and (i == 0 or words[i - 1]["text"] == "|")
                and (i == len(words) - 1 or words[i + 1]["text"] == "|")
            )
            if text in seen and (isolated or text in tabs):
                tabs[text] = None
            elif isolated:
                bounds = _bounds([word])
                if 6 <= bounds["height"] <= 20 and 6 <= bounds["width"] <= 240:
                    tabs[text] = bounds
            seen.add(text)


def tab_hint(data, label, box, cancel, *, allowed):
    """Re-read one small candidate from the same frame. Return original coordinates."""
    x, y, w, h = (box[k] for k in ("left", "top", "width", "height"))
    left, top = x - h // 2, y - h // 3
    right, bottom = x + w + h // 2, y + h + h // 3
    with Image.open(io.BytesIO(data)) as image:
        if left < 0 or top < 0 or right > image.width or bottom > image.height:
            return None
        crop = image.crop((left, top, right, bottom)).convert("RGB")
    buf = io.BytesIO()
    crop.resize((3 * crop.width, 3 * crop.height), Image.Resampling.LANCZOS).save(
        buf, "PNG"
    )
    if not allowed():
        return None
    words = [word for line in _words(buf.getvalue(), cancel) for word in line]
    if len(words) == 1 and words[0]["text"] == label and _confident(words[0]):
        return box
    return None


def _bounds(words):
    bounds = {}
    for axis, field in [("left", "width"), ("top", "height")]:
        start = min(int(w[axis]) for w in words)
        bounds[axis] = start
        bounds[field] = max(int(w[axis]) + int(w[field]) for w in words) - start
    return bounds


def prepare_model_frame(
    jpeg_bytes: bytes,
    cursor: tuple[int, int] | None = None,
    max_width: int = 1280,
    grid_step: int = 200,
    quality: int = 75,
) -> tuple[bytes, tuple[int, int], tuple[int, int]]:
    """Downscale a screen frame for the model, with coordinate grid + cursor marker.

    Returns (jpeg_bytes, (model_w, model_h), (screen_w, screen_h)).
    Coordinates drawn on the image remain in *original screen pixels* labels.
    """
    im = Image.open(io.BytesIO(jpeg_bytes))
    W, H = im.size
    if W > max_width:
        nh = max(1, round(H * max_width / W))
        im = im.resize((max_width, nh), Image.LANCZOS, reducing_gap=2.0)
    sw, sh = im.size
    sx = sw / W
    sy = sh / H

    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    if grid_step and grid_step > 0:
        col = (255, 255, 255, 36)
        for x in range(grid_step, W, grid_step):
            px = round(x * sx)
            d.line([(px, 0), (px, sh)], fill=col, width=1)
        for y in range(grid_step, H, grid_step):
            py = round(y * sy)
            d.line([(0, py), (sw, py)], fill=col, width=1)
        label_col = (255, 255, 255, 115)
        for x in range(0, W, grid_step):
            d.text((round(x * sx) + 3, 2), str(x), fill=label_col)
            d.text((round(x * sx) + 3, sh - 12), str(x), fill=label_col)
        for y in range(grid_step, H, grid_step):
            d.text((3, round(y * sy) + 1), str(y), fill=label_col)
    if cursor is not None:
        cx, cy = round(cursor[0] * sx), round(cursor[1] * sy)
        rad = 9
        d.ellipse(
            [cx - rad, cy - rad, cx + rad, cy + rad],
            outline=(255, 70, 70, 235),
            width=2,
        )
        d.line(
            [(cx - rad - 5, cy), (cx + rad + 5, cy)], fill=(255, 70, 70, 235), width=1
        )
        d.line(
            [(cx, cy - rad - 5), (cx, cy + rad + 5)], fill=(255, 70, 70, 235), width=1
        )

    im = Image.alpha_composite(im.convert("RGBA"), overlay).convert("RGB")
    out = io.BytesIO()
    im.save(out, "JPEG", quality=quality)
    return out.getvalue(), (sw, sh), (W, H)


def review_preview(
    data: bytes, target, action: dict, width: int = 116, height: int = 52
) -> dict | None:
    """Crop a small pixel patch around a proposed pointer target for local review."""
    kind = action.get("kind")
    if not data or kind not in ("click", "move", "scroll", "drag"):
        return None
    params = action.get("params") or {}
    left, top, _, _ = target.region
    try:
        im = Image.open(io.BytesIO(data)).convert("RGB")
    except (OSError, ValueError):
        return None
    W, H = im.size
    if W <= 0 or H <= 0:
        return None
    if kind == "drag":
        lx1, ly1 = params["x1"] - left, params["y1"] - top
        lx2, ly2 = params["x2"] - left, params["y2"] - top
        pad = 24
        x0 = max(0, min(lx1, lx2) - pad)
        y0 = max(0, min(ly1, ly2) - pad)
        x1 = min(W, max(lx1, lx2) + pad)
        y1 = min(H, max(ly1, ly2) + pad)
        cw = max(x1 - x0, min(width, W))
        ch = max(y1 - y0, min(height, H))
        x0 = max(0, min(W - cw, (x0 + x1 - cw) // 2))
        y0 = max(0, min(H - ch, (y0 + y1 - ch) // 2))
        crop = im.crop((x0, y0, x0 + cw, y0 + ch))
        scale = min(1.0, width / cw, height / ch)
        rw, rh = max(1, round(cw * scale)), max(1, round(ch * scale))
        if (rw, rh) != (cw, ch):
            crop = crop.resize((rw, rh), Image.LANCZOS)
        mx = max(0, min(rw - 1, round((lx1 - x0) * scale)))
        my = max(0, min(rh - 1, round((ly1 - y0) * scale)))
        mx2 = max(0, min(rw - 1, round((lx2 - x0) * scale)))
        my2 = max(0, min(rh - 1, round((ly2 - y0) * scale)))
        meta = {"w": rw, "h": rh, "mx": mx, "my": my, "mx2": mx2, "my2": my2}
    else:
        lx, ly = params["x"] - left, params["y"] - top
        cw, ch = min(width, W), min(height, H)
        x0 = max(0, min(W - cw, lx - cw // 2))
        y0 = max(0, min(H - ch, ly - ch // 2))
        crop = im.crop((x0, y0, x0 + cw, y0 + ch))
        mx = max(0, min(cw - 1, lx - x0))
        my = max(0, min(ch - 1, ly - y0))
        meta = {"w": cw, "h": ch, "mx": mx, "my": my}
    out = io.BytesIO()
    crop.save(out, "PNG", compress_level=1)
    meta["data"] = "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()
    return meta
