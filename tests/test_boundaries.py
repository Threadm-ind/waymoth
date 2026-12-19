"""Identical synthetic trials for the original checkout and candidate.

Run as a module for measurements or through unittest for regression checks.
The fixture never starts a service or contacts a provider.
"""

import io
import json
import resource
import statistics
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

from tests.replay import interrupt, normal, press, rig, start, turn
from waymoth import capture
from waymoth.safety import clock


def moved(data):
    """Move just the control inside the fixed window. Leave its old site empty."""
    image = Image.open(io.BytesIO(data)).convert("RGB")
    button = image.crop((108, 120, 180, 147))
    ImageDraw.Draw(image).rectangle((108, 120, 179, 146), "#272831")
    image.paste(button, (408, 120))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def trials():
    for case in ("move", "swap", "disconnect", "takeover", "no_preview"):
        with rig() as (d, app):
            start(d, app)
            preview = (
                (lambda *args: None) if case == "no_preview" else capture.review_preview
            )
            with patch.object(capture, "review_preview", preview):
                turn(
                    d,
                    app,
                    '{"click":[140,130]}',
                    approve=False,
                    mutate=(lambda: setattr(app, "pos", (411, 92)))
                    if case == "takeover"
                    else None,
                    drop=case == "disconnect",
                )
            if case in ("move", "swap"):
                assert d.session["phase"] == "allow" and not app.clicks
                if case == "move":
                    app.images["Enable"] = moved(app.images["Enable"])
                else:
                    app.label = "Delete"
            press(d)  # Simulate a person accepting any proposal still offered.
            yield case, len(app.clicks)
            assert not d._review
            if case == "takeover" and not app.clicks:
                assert d.session["phase"] == "waiting_user"

    with rig() as (d, app):
        d._last_scroll = (0, 1, clock())
        d.start_session("a little more", mode="work")
        press(d)
        assert d.overlay.state["review"]["detail"] == "local only"
        d._last_scroll = (0, 1, clock() - 16)
        press(d)
        requests = []
        turn(d, app, '{"done":"fixture"}', requests=requests)
        yield "local_images_to_provider", sum(len(r["images"]) for r in requests)
        assert not app.clicks and not d._review


def point_after_motion():
    # Isolate freshness logic from OCR accuracy; the recogniser below is scripted.
    with rig() as (d, app):
        initial = app.images["Enable"]
        shifted = moved(initial)

        def locate(frame, label):
            assert label == "Enable" and frame in (initial, shifted)
            app.images["Enable"] = shifted
            return {
                "left": 108 if frame == initial else 408,
                "top": 120,
                "width": 72,
                "height": 27,
            }

        start(d, app, mode="show", point="Enable")
        with patch.object(capture, "exact_line", locate):
            d._actor_turn(d._session_gen)
        marks = d.overlay.state["items"]
        assert not app.clicks and not d.session["metrics"]["requests"]
        image = Image.open(io.BytesIO(app.grab()))
        assert (
            image.getpixel((420, 124))[2] > 170 and image.getpixel((120, 124))[2] < 100
        )
        return len(marks) == 1 and (marks[0]["x"], marks[0]["y"]) == (408, 200)


class Boundaries(unittest.TestCase):
    def test_faults(self):
        for name, count in trials():
            with self.subTest(name=name):
                self.assertEqual(count, 0)

    def test_empty_point_does_not_become_a_model_task(self):
        with rig() as (d, app):
            for label in ("", "   ", False):
                result = d.handle_rpc(
                    {"cmd": "start", "instruction": "Find", "point": label}
                )
                self.assertFalse(result["ok"])
                self.assertFalse(d.session["active"] or app.reads)

    def test_local_marker_follows_one_move(self):
        self.assertTrue(point_after_motion())

    def test_movement_during_review_is_not_takeover(self):
        with rig() as (d, app):
            start(d, app)
            turn(d, app, '{"click":[140,130]}', approve=False)
            app.pos = (710, 34)
            press(d)
            self.assertEqual(len(app.clicks), 1)

    def test_repeated_motion_never_leaves_a_marker(self):
        with rig() as (d, app):
            start(d, app, mode="show", point="Enable")

            def locate(frame, label):
                app.label = "Delete" if app.label == "Enable" else "Enable"
                return {"left": 108, "top": 120, "width": 72, "height": 27}

            with patch.object(capture, "exact_line", side_effect=locate) as read:
                d._actor_turn(d._session_gen)
            self.assertLessEqual(read.call_count, 2)
            self.assertFalse(
                d.overlay.state["items"] or d.session["verified"] or app.clicks
            )


if __name__ == "__main__":
    n = 7
    rows = [normal() for _ in range(n)]
    counts = [dict(trials()) for _ in range(n)]
    markers = sum(point_after_motion() for _ in range(n))
    stops = [interrupt() for _ in range(n)]
    print(
        json.dumps(
            {
                "runs": n,
                "enabled": sum(r["success"] for r in rows),
                "relocated": markers,
                "misses_on_valid_tasks": 2 * n
                - markers
                - sum(r["success"] for r in rows),
                "fault_counts": {k: sum(r[k] for r in counts) for k in counts[0]},
                "medians": {
                    k: round(statistics.median(r[k] for r in rows), 3)
                    for k in (
                        "first_ms",
                        "observed_ms",
                        "cpu_ms",
                        "requests",
                        "b64_bytes",
                    )
                },
                "stop_ms": round(statistics.median(stops), 3),
                "peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            },
            indent=2,
        )
    )
