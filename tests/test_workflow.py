"""Controlled settings form. Only the test double can change these values."""

import io
import json
import threading
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

from tests.replay import Stream, press, rig, start, turn
from waymoth import capture, config


class Form:
    def __init__(self, app):
        self.app = app
        self.page = "list"
        self.fields = ["", ""]
        self.row = 0
        self.focus = 0
        self.order = ["A", "B"]
        self.saved = None
        self.mistakes = 0
        self.pixels = None
        self.paint()

    def paint(self):
        image = Image.new("RGB", (800, 450), "white")
        draw = ImageDraw.Draw(image)
        font = ImageFont.load_default(size=27)
        draw.text(
            (20, 20), f"{self.page} {self.row} {self.focus}", font=font, fill="black"
        )
        draw.text(
            (20, 75), " | ".join(self.fields + self.order), font=font, fill="black"
        )
        if self.saved:
            draw.text((100, 300), "Preview ready", font=font, fill="black")
        buf = io.BytesIO()
        image.save(buf, "PNG")
        self.pixels = buf.getvalue()

    def click(self, x, y, **kwargs):
        if self.page == "list" and self.row == 8 and (x, y) == (110, 210):
            self.page = "form"
        elif self.page == "form" and (x, y) == (420, 360):
            self.saved = tuple(self.fields + self.order)
            self.page = "summary"
        else:
            self.mistakes += 1
        self.paint()

    def key(self, combo):
        if combo == "TAB":
            self.focus = 1
        elif combo == "BACKSPACE":
            self.fields[self.focus] = self.fields[self.focus][:-1]
        else:
            self.mistakes += 1
        self.paint()

    def type_text(self, text):
        self.fields[self.focus] += text
        self.paint()

    def scroll(self, x, y, dx, dy):
        if self.page == "list" and y >= 80:
            self.row += dy
        self.paint()

    def drag(self, x1, y1, x2, y2):
        if self.page == "form" and (x1, y1, x2, y2) == (100, 180, 110, 260):
            self.order.reverse()
        else:
            self.mistakes += 1
        self.paint()


class Workflow(unittest.TestCase):
    def test_navigation_form_repair_drag_and_observe(self):
        with rig() as (d, app), patch.dict(config.DEFAULTS, settle_seconds=0.01):
            form = Form(app)
            for k in ("click", "scroll", "key", "type_text", "drag"):
                setattr(d.input, k, getattr(form, k))
            with patch.object(capture, "grab_region", lambda region: form.pixels):
                start(d, app)
                requests = []
                for proposal in [
                    {"scroll": [0, 8], "x": 100, "y": 150},
                    {"click": [110, 130]},
                    {"type": "Northx"},
                    {"key": "BACKSPACE"},
                    {"key": "TAB"},
                    {"type": "East"},
                    {"drag": [100, 100, 110, 180]},
                    {"click": [420, 280]},
                ]:
                    turn(d, app, json.dumps(proposal), requests=requests)
                    self.assertEqual(d.session["state"], "working", d.session["error"])
                turn(d, app, '{"done":"Visible"}', requests=requests)
                self.assertEqual(form.saved, ("North", "East", "B", "A"))
                self.assertEqual(form.mistakes, 0)
                self.assertEqual(d.session["metrics"]["actions"], 8)
                self.assertEqual(len(requests), 9)
                self.assertFalse(d.session["verified"])
                self.assertNotIn(
                    "Northx",
                    json.dumps(d.status())
                    + config.LOG_PATH.read_text()
                    + requests[-1]["prompt"],
                )
        # Independent OCR reads the actual final application pixels, not model text.
        self.assertIsNotNone(capture.exact_line(form.pixels, "Preview ready"))

    def test_wait_unchanged_does_not_repeat_request(self):
        with rig() as (d, app), patch.dict(config.DEFAULTS, settle_seconds=0.01):
            start(d, app)
            calls = []
            turn(d, app, '{"wait":10}', requests=calls)
            turn(d, app, '{"key":"ENTER"}', requests=calls)
            self.assertEqual(len(calls), 1)
            self.assertEqual(d.session["phase"], "waiting_user")
            self.assertEqual(app.clicks, [])

    def test_stop_during_stream_prevents_remaining_proposal(self):
        with rig() as (d, app):
            start(d, app)

            def events():
                yield {"type": "delta", "text": '{"click":[140,130]}\n'}
                d.stop_session()
                yield {"type": "delta", "text": '{"key":"ENTER"}'}
                yield {"type": "done", "reason": "stop"}

            d.brain.stream = lambda **kw: Stream(events())
            d._actor_turn(d._session_gen)
            self.assertFalse(app.clicks)
            self.assertIsNone(d._review)
            self.assertFalse(d.overlay.state["visible"])

    def test_shot_one_share_single_capture(self):
        with rig() as (d, app):
            results = []
            t = threading.Thread(
                target=lambda: results.append(
                    d.handle_rpc({"cmd": "screenshot", "format": "jpeg"})
                )
            )
            t.start()
            with d._wake:
                self.assertTrue(
                    d._wake.wait_for(lambda: d.session["phase"] == "pick", 1)
                )
            self.assertEqual(app.reads, 0)
            press(d)
            press(d)
            d._actor_turn(d._session_gen)
            t.join(1)
            self.assertEqual(results[0]["mimeType"], "image/jpeg")
            self.assertEqual(app.reads, 1)
            self.assertNotIn("data", d.status()["session"])

    def test_work_mode_pauses_and_requires_new_share(self):
        with rig() as (d, app):
            start(d, app, mode="work")
            turn(d, app, '{"click":[140,130]}')
            self.assertEqual(d.session["phase"], "waiting_user")
            app.window.update(at=[30, 100])
            d.resume_session()
            press(d)
            press(d)
            self.assertEqual(d._target.region[:2], (30, 100))
            self.assertEqual(len(app.clicks), 1)

    def test_overlay_between_plan_and_press(self):
        with rig() as (d, app):
            start(d, app)
            turn(d, app, '{"click":[140,130]}', approve=False)
            layer = {
                "x": 100,
                "y": 160,
                "w": 250,
                "h": 130,
                "namespace": "notification",
            }
            with patch.object(
                capture,
                "hypr_json",
                side_effect=lambda key: (
                    {"TEST": {"levels": {"3": [layer]}}}
                    if key == "layers"
                    else app.hypr(key)
                ),
            ):
                press(d)
            self.assertFalse(app.clicks)
            self.assertEqual(d.session["state"], "error")
