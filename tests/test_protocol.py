"""Offline unit tests for the Waymoth (no GUI, no model, no input)."""

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image

from waymoth import protocol, voice
from waymoth.capture import prepare_model_frame
from waymoth.input_ctrl import resolve_key
from waymoth.overlay import Overlay


class ObjectStreamTests(unittest.TestCase):
    def test_extracts_objects_split_across_chunks(self):
        s = protocol.ObjectStream()
        out = []
        chunks = [
            '{"say":"hi"}',
            '\n{"move":[10,2',
            "0]}\n",
            '{"click":[5,6],"button":"right"}',
        ]
        for c in chunks:
            out.extend(s.feed(c))
        self.assertEqual(len(out), 3)
        self.assertEqual(out[0], {"say": "hi"})
        self.assertEqual(out[1], {"move": [10, 20]})
        self.assertEqual(out[2]["click"], [5, 6])

    def test_ignores_prose_and_code_fences(self):
        s = protocol.ObjectStream()
        text = 'Here you go:\n```json\n{"click":[1,2]}\n```\nDone.'
        objs = s.feed(text)
        self.assertEqual(objs, [{"click": [1, 2]}])

    def test_braces_inside_strings(self):
        s = protocol.ObjectStream()
        objs = s.feed('{"type":"a { b } c","say":"x\\"y"}')
        self.assertEqual(objs, [{"type": "a { b } c", "say": 'x"y'}])

    def test_incomplete_object_waits(self):
        s = protocol.ObjectStream()
        self.assertEqual(s.feed('{"say":"hel'), [])
        objs = s.feed('lo"}')
        self.assertEqual(objs, [{"say": "hello"}])

    def test_malformed_recovery(self):
        s = protocol.ObjectStream()
        objs = s.feed('x {not json} {"say":"ok"}')
        self.assertEqual(objs, [{"say": "ok"}])


class NormalizeTests(unittest.TestCase):
    def test_click_variants(self):
        a = protocol.normalize_actions({"click": [100, 200]})
        self.assertEqual(a[0]["kind"], "click")
        self.assertEqual(a[0]["params"], {"x": 100, "y": 200})
        a = protocol.normalize_actions({"click": {"x": 5, "y": 6, "button": "right"}})
        self.assertEqual(a[0]["params"], {"x": 5, "y": 6, "button": "right"})
        a = protocol.normalize_actions({"click": True})
        self.assertEqual(a[0]["params"], {})

    def test_risky_flag_propagates_to_physical_only(self):
        a = protocol.normalize_actions(
            {"say": "Sending it", "key": "ENTER", "risky": True}
        )
        kinds = {x["kind"]: x for x in a}
        self.assertIn("say", kinds)
        self.assertIn("key", kinds)
        self.assertFalse(kinds["say"]["risky"])
        self.assertTrue(kinds["key"]["risky"])

    def test_drag_and_scroll_variants(self):
        a = protocol.normalize_actions({"drag": [1, 2, 30, 40]})
        self.assertEqual(a[0]["params"], {"x1": 1, "y1": 2, "x2": 30, "y2": 40})
        a = protocol.normalize_actions({"scroll": [0, -3]})
        self.assertEqual(a[0]["params"], {"dx": 0.0, "dy": -3.0})

    def test_draw_shapes(self):
        a = protocol.normalize_actions({"draw": "circle", "x": 10, "y": 20, "r": 30})
        self.assertEqual(a[0]["kind"], "draw")
        self.assertEqual(a[0]["params"]["shape"], "circle")
        self.assertEqual(a[0]["params"]["r"], 30)
        a = protocol.normalize_actions(
            {"draw": {"shape": "arrow", "x1": 1, "y1": 2, "x2": 3, "y2": 4}}
        )
        self.assertEqual(a[0]["params"]["shape"], "arrow")

    def test_done_and_ask(self):
        self.assertEqual(
            protocol.normalize_actions({"done": "all set"})[0]["kind"], "done"
        )
        self.assertEqual(
            protocol.normalize_actions({"ask": "which one?"})[0]["kind"], "ask"
        )
        self.assertEqual(
            protocol.normalize_actions({"clear": True})[0]["kind"], "clear"
        )

    def test_unknown_keys_ignored(self):
        self.assertEqual(protocol.normalize_actions({"bogus": 1}), [])
        self.assertEqual(protocol.normalize_actions("not a dict"), [])


class FrameTests(unittest.TestCase):
    def test_prepare_model_frame_downscales_and_draws(self):
        im = Image.new("RGB", (1920, 1080), (20, 20, 30))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=90)
        out, model_size, screen_size = prepare_model_frame(
            buf.getvalue(), cursor=(900, 500), max_width=1280
        )
        self.assertEqual(screen_size, (1920, 1080))
        self.assertEqual(model_size[0], 1280)
        im2 = Image.open(io.BytesIO(out))
        self.assertEqual(im2.size[0], 1280)
        # Cursor marker introduces red pixels
        px = im2.getpixel((600, 333))
        self.assertGreater(px[0], 120)

    def test_prepare_model_frame_no_resize(self):
        im = Image.new("RGB", (800, 600), (30, 30, 30))
        buf = io.BytesIO()
        im.save(buf, "PNG")
        out, model_size, screen_size = prepare_model_frame(
            buf.getvalue(), cursor=None, max_width=1280
        )
        self.assertEqual(model_size, (800, 600))
        self.assertEqual(screen_size, (800, 600))
        self.assertEqual(Image.open(io.BytesIO(out)).size, model_size)


class KeyResolveTests(unittest.TestCase):
    def test_resolve_keys(self):
        self.assertEqual(resolve_key("a"), "KEY_A")
        self.assertEqual(resolve_key("Z"), "KEY_Z")
        self.assertEqual(resolve_key("5"), "KEY_5")
        self.assertEqual(resolve_key("ENTER"), "KEY_ENTER")
        self.assertEqual(resolve_key("escape"), "KEY_ESC")
        self.assertEqual(resolve_key("CTRL"), "KEY_LEFTCTRL")
        self.assertEqual(resolve_key("/"), "KEY_SLASH")
        self.assertEqual(resolve_key("?"), "KEY_SLASH")
        with self.assertRaises(ValueError):
            resolve_key("NOTAKEY")


class VoiceParseTests(unittest.TestCase):
    def test_parse_voxtype_output(self):
        out = 'Loading audio file: "/tmp/a.wav"\nAudio format: 16000 Hz, 1 channel(s), Int\nProcessing 16000 samples (1.00s)...\n\nopen the settings window\n'
        self.assertEqual(voice.parse_voxtype_output(out), "open the settings window")


class OverlayStateTests(unittest.TestCase):
    def test_state_file_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "overlay.json"
            ov = Overlay(enabled=False, path=p)
            ov.show("working", "do the thing", model="m")
            st = json.loads(p.read_text())
            self.assertTrue(st["visible"])
            self.assertEqual(st["status"], "working")
            ov.say("hello")
            st = json.loads(p.read_text())
            self.assertEqual(st["say"]["text"], "hello")
            ov.annotate({"kind": "circle", "x": 10, "y": 20, "r": 30}, ttl=5)
            st = json.loads(p.read_text())
            self.assertEqual(len(st["items"]), 1)
            ov.clear_items()
            self.assertEqual(json.loads(p.read_text())["items"], [])
            ov.hide()
            st = json.loads(p.read_text())
            self.assertFalse(st["visible"])


if __name__ == "__main__":
    unittest.main()
