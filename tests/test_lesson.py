"""Lesson regressions: no display, bus, audio, service, socket or model."""

import io
import json
import threading
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from PIL import Image

from tests.replay import press, rig
from waymoth import capture, cli
from waymoth.lesson import Lesson
from waymoth.safety import current_target

STEPS = [
    ["Landscape", "Landscape selected", "Portrait selected"],
    ["Print preview", "Preview ready", "Preview closed"],
]
BOX = {"left": 92, "top": 30, "width": 108, "height": 20}


def begin(d, app):
    result = d.handle_rpc(
        {"cmd": "start", "instruction": "Preview", "mode": "teach", "lesson": STEPS}
    )
    assert result["phase"] == "pick"
    press(d)
    assert (
        app.reads == 0
        and "local" in d.overlay.state["review"]["detail"]
        and "30" in d.overlay.state["review"]["detail"]
    )
    press(d)
    assert d.session["phase"] == "practising"


def reading(*rows):
    # Layout of the small Calc tab, without any application or display dependency.
    header = (
        "level\tblock_num\tpar_num\tline_num\tleft\ttop\twidth\theight\tconf\ttext\n"
    )
    return (
        header
        + "".join(
            f"5\t{line}\t1\t1\t{x}\t40\t{1 if word == '|' else 53}\t12\t{conf}\t{word}\n"
            for line, row in enumerate(rows)
            for x, word, conf in row
        )
    ).encode()


TAB = [(20, "Returns", 78), (80, "|", 68), (94, "Inventory", 44), (158, "|", 76)]
ZOOM = reading([(18, "Inventory", 93)])


class TabHints(unittest.TestCase):
    def test_recheck_only_the_label_needed_after_each_transition(self):
        with rig() as (d, app), patch.object(capture, "_ocr") as ocr:
            lesson = Lesson(
                [["Start", "Opened", "Closed"], ["Inventory", "Ready", "Wrong"]]
            )
            lesson.begin()
            ocr.side_effect = [reading([(20, "Opened", 93)], TAB), ZOOM]
            target = current_target()
            sample = lesson.observe(target, d._cancel)
            self.assertEqual(lesson.index, 0)
            self.assertTrue(lesson.accept(sample))
            self.assertEqual(
                lesson.box, {"left": 94, "top": 40, "width": 53, "height": 12}
            )
            self.assertEqual(lesson.hint, "Choose Inventory.")
            self.assertEqual(lesson.index, 1)
            self.assertEqual(
                Image.open(io.BytesIO(ocr.call_args.args[0])).size, (195, 60)
            )
            self.assertFalse(lesson.accept(lesson.observe(target, d._cancel)))
            self.assertEqual(ocr.call_count, 2)
            self.assertEqual(app.reads, 3)
            self.assertFalse(app.clicks)

    def test_never_recover_embedded_duplicate_or_uncertain_text(self):
        for first, second, calls in [
            (reading(TAB, TAB), ZOOM, 1),
            (reading(TAB, [(10, "Inventory", 95)]), ZOOM, 1),
            (
                reading([(25, "Inventory", 94), (90, "list", 94), (152, "|", 85)]),
                ZOOM,
                1,
            ),
            (reading([(16, "No", 92), (94, "Inventory", 85)]), ZOOM, 1),
            (reading([(20, "Inventories", 92), (90, "|", 88)]), ZOOM, 1),
            (reading([(0, "Inventory", 74), (56, "|", 92)]), ZOOM, 1),
            (reading(TAB), reading([(18, "Inventory", 84)]), 2),
            (
                reading(TAB),
                reading([(18, "Inventory", 95)], [(19, "Inventory", 97)]),
                2,
            ),
            (reading(TAB), reading([(18, "inventory", 96)]), 2),
        ]:
            with (
                self.subTest(first=first, second=second),
                rig() as (d, app),
                patch.object(capture, "_ocr", side_effect=[first, second]) as ocr,
            ):
                d.start_session(
                    "Check", mode="teach", lesson=[["Inventory", "Ready", "Wrong"]]
                )
                press(d)
                press(d)
                with patch.object(d._cancel, "wait"):
                    d._actor_turn(d._session_gen)
                self.assertFalse(
                    d.overlay.state["items"] or d.session["verified"] or app.clicks
                )
                self.assertEqual(ocr.call_count, calls)

    def test_coach_can_ground_a_tab_but_never_skip_a_visible_result(self):
        for done in (False, True):
            with self.subTest(done=done), rig() as (d, app):
                doc = current_target()
                lesson = Lesson.from_plan(
                    [["Inventory", "Ready", "Wrong", "See stock."]], doc.photo()[1], doc
                )
                lesson.begin()
                if done:
                    first = reading(TAB, [(30, "Ready", 95)])
                else:
                    first = reading(TAB)
                with patch.object(capture, "_ocr", side_effect=[first, ZOOM]) as ocr:
                    if done:
                        with self.assertRaisesRegex(RuntimeError, "starting point"):
                            lesson.accept(lesson.observe(doc, d._cancel))
                        self.assertEqual(ocr.call_count, 1)
                    else:
                        self.assertTrue(lesson.accept(lesson.observe(doc, d._cancel)))
                        self.assertEqual(lesson.box["left"], 94)
                        self.assertEqual(lesson.why, "See stock.")
                self.assertEqual(lesson.index, 0)
                self.assertFalse(app.clicks)

    def test_retry_cannot_supply_confirmation_detour_or_action_evidence(self):
        with (
            rig() as (d, app),
            patch.object(capture, "_ocr", return_value=reading(TAB)) as ocr,
        ):
            self.assertIsNone(capture.exact_line(app.grab(), "Inventory"))
            for row in [
                ["Target", "Inventory", "Wrong"],
                ["Target", "Ready", "Inventory"],
            ]:
                d.start_session("Check", mode="teach", lesson=[row])
                press(d)
                press(d)
                d._actor_turn(d._session_gen)
                self.assertIn("can’t see", d.overlay.state["task"])
                self.assertFalse(d.session["verified"] or app.clicks)
                d.stop_session()
            self.assertEqual(ocr.call_count, 3)

    def test_stop_expiry_or_new_pixels_discard_the_crop(self):
        for case in ("stop", "expired", "changed"):
            with self.subTest(case=case), rig() as (d, app):
                d.start_session(
                    "Check", mode="teach", lesson=[["Inventory", "Ready", "Wrong"]]
                )
                press(d)
                press(d)

                def read(data, cancel, case=case):
                    if data == app.images["Enable"]:
                        return reading(TAB)
                    self.assertIs(cancel, d._cancel)
                    if case == "stop":
                        d.stop_session()
                    elif case == "expired":
                        d._lesson.until = 0
                    else:
                        app.label = "Delete"
                    return ZOOM

                with patch.object(capture, "_ocr", side_effect=read) as ocr:
                    d._actor_turn(d._session_gen)
                self.assertEqual(ocr.call_count, 2)
                self.assertEqual(app.reads, 2 if case == "changed" else 1)
                self.assertFalse(
                    d.overlay.state["items"] or d.session["verified"] or app.clicks
                )
                self.assertEqual(
                    d.session["state"],
                    {"expired": "paused", "stop": "stopped", "changed": "working"}[
                        case
                    ],
                )


class LocalLesson(unittest.TestCase):
    def test_cli_sends_text_only_lesson(self):
        with patch.object(cli, "Client") as client, redirect_stdout(io.StringIO()):
            cli.main(
                [
                    "run",
                    "Preview",
                    "--mode",
                    "teach",
                    "--detach",
                    "--local-only",
                    "--lesson",
                    *STEPS[0],
                    "--lesson",
                    *STEPS[1],
                ]
            )
            self.assertEqual(client.return_value.rpc.call_args.kwargs["lesson"], STEPS)
            self.assertIs(client.return_value.rpc.call_args.kwargs["local_only"], True)

    def test_local_only_survives_corrections_and_rejects_unrecognised_tasks(self):
        for task in ("a little more", "scrolll down", "label Print", "Find Print"):
            with self.subTest(task=task), rig() as (d, app):
                res = d.handle_rpc(
                    {
                        "cmd": "start",
                        "mode": "work",
                        "instruction": task,
                        "local_only": True,
                    }
                )
                self.assertTrue(res["ok"])
                press(d)
                if task == "label Print":
                    self.assertEqual(d.overlay.state["review"]["detail"], "local only")
                    d.submit_prompt("What is this?", mode="show")
                    press(d)
                self.assertEqual(d.session["state"], "error")
                self.assertIn("local-only", d.session["error"])
                self.assertFalse(
                    d._review or app.reads or d.session["metrics"]["requests"]
                )

    def test_local_only_allows_recognised_command_without_a_provider(self):
        with rig() as (d, app):
            d.start_session("label Print", local_only=True)
            press(d)
            press(d)
            d._actor_turn(d._session_gen)
            self.assertEqual(d.overlay.state["items"][0]["text"], "Print")
            self.assertFalse(app.clicks or d.session["metrics"]["requests"])

    def test_reject_unsafe_shapes_and_mode_changes(self):
        with rig() as (d, app):
            for bad in (
                [],
                [["x", "x", "z"]],
                [["x", "y", "z\n"]],
                [{"key": "TAB"}],
                STEPS * 5,
                False,
            ):
                response = d.handle_rpc(
                    {
                        "cmd": "start",
                        "instruction": "Preview",
                        "mode": "teach",
                        "lesson": bad,
                    }
                )
                self.assertFalse(response["ok"], bad)
            for extra in ({"mode": "do"}, {"point": "Save"}, {"expect_text": "OK"}):
                self.assertFalse(
                    d.handle_rpc(
                        {
                            "cmd": "start",
                            "instruction": "Preview",
                            "mode": "teach",
                            "lesson": STEPS,
                            **extra,
                        }
                    )["ok"]
                )
            begin(d, app)
            self.assertFalse(
                d.handle_rpc({"cmd": "prompt", "text": "click", "mode": "do"})["ok"]
            )
            self.assertFalse(
                d.handle_rpc({"cmd": "act", "action": {"key": "TAB"}})["ok"]
            )
            d.submit_prompt("pause")
            self.assertFalse(d.overlay.state["items"])
            d.resume_session()
            self.assertEqual(d.session["phase"], "pick")
            self.assertEqual(app.reads, 0)

    def test_stop_during_scope_check_prevents_grab(self):
        with rig() as (d, app):
            begin(d, app)
            with patch.object(type(d._target), "check", side_effect=d.stop_session):
                d._actor_turn(d._session_gen)
            self.assertEqual(app.reads, 0)
            self.assertFalse(d.overlay.state["visible"])

    def test_future_confirmation_cannot_be_reused_after_unrelated_change(self):
        with rig() as (d, app), patch.object(capture, "exact_lines") as read:
            begin(d, app)
            read.return_value = {"Landscape selected": BOX, "Preview ready": BOX}
            d._actor_turn(d._session_gen)
            app.label = "Enabled"
            d._actor_turn(d._session_gen)
            self.assertFalse(d.session["verified"])
            self.assertEqual(d.session["state"], "error")
            self.assertIn("out of order", d.session["error"])

    def test_undo_returns_to_first_step_and_rechecks_after_resume(self):
        with rig() as (d, app), patch.object(capture, "exact_lines") as read:
            begin(d, app)
            read.side_effect = [
                {"Landscape selected": BOX, "Print preview": BOX},
                {"Portrait selected": BOX, "Landscape": BOX, "Preview ready": BOX},
                {"Landscape": BOX},
            ]
            d._actor_turn(d._session_gen)
            self.assertEqual(d.session["metrics"]["lesson_steps"], 1)
            app.label = "Delete"
            d._actor_turn(d._session_gen)
            self.assertIn("Try Landscape", d.overlay.state["task"])
            self.assertFalse(d.session["verified"])
            d.pause_session()
            d.resume_session()
            press(d)
            self.assertEqual(read.call_count, 2)
            press(d)
            d._actor_turn(d._session_gen)
            self.assertEqual(read.call_count, 3)
            self.assertEqual(d.session["metrics"]["lesson_steps"], 0)
            self.assertFalse(d.session["metrics"]["requests"] or app.clicks)

    def test_stop_during_ocr_invalidates_result(self):
        with rig() as (d, app):
            begin(d, app)
            entered = threading.Event()

            def slow(data, labels, cancel, *, tabs):
                entered.set()
                assert cancel.wait(1)
                return {"Landscape selected": BOX}

            with patch.object(capture, "exact_lines", slow):
                thread = threading.Thread(target=d._actor_turn, args=(d._session_gen,))
                thread.start()
                self.assertTrue(entered.wait(1))
                d.stop_session()
                thread.join(1)
                self.assertFalse(thread.is_alive())
            self.assertFalse(
                d.overlay.state["visible"] or d.session["verified"] or app.clicks
            )
            self.assertEqual(app.reads, 1)

    def test_scope_timeout_and_ambiguity(self):
        for case in ("scope", "timeout", "duplicate", "conflict", "late"):
            with self.subTest(case=case), rig() as (d, app):
                begin(d, app)
                if case == "scope":
                    app.monitor["scale"] = 1.25
                if case == "timeout":
                    d._lesson.until = 0

                def read(*args, case=case, tabs):
                    if case == "late":
                        d._lesson.until = 0
                    return (
                        {"Landscape": None}
                        if case == "duplicate"
                        else {"Landscape selected": BOX, "Portrait selected": BOX}
                    )

                with patch.object(capture, "exact_lines", read):
                    d._actor_turn(d._session_gen)
                self.assertIn(d.session["state"], ("paused", "error"))
                self.assertFalse(
                    d.session["verified"] or app.clicks or d.overlay.state["items"]
                )
                if case in ("scope", "timeout"):
                    self.assertEqual(app.reads, 0)

    def test_move_correct_advance_finish_and_no_inference(self):
        with rig() as (d, app), patch.object(capture, "exact_lines") as read:
            begin(d, app)
            app.pos = (450, 230)
            read.side_effect = [
                {"Landscape": BOX, "Portrait selected": BOX},
                {"Landscape selected": BOX, "Print preview": BOX},
                {"Preview ready": BOX},
            ]
            for label, text in [
                ("Enable", "Portrait"),
                ("Enable", "Portrait"),
                ("Delete", "Print preview"),
                ("Enabled", "Preview ready"),
            ]:
                app.label = label
                d._actor_turn(d._session_gen)
                self.assertIn(text, d.session["done_text"] or d.overlay.state["task"])
            self.assertEqual(read.call_count, 3)
            self.assertTrue(d.session["verified"])
            self.assertEqual(d.session["state"], "done")
            self.assertFalse(
                app.clicks
                or d.session["metrics"]["requests"]
                or d.overlay.state["items"]
            )
            self.assertNotIn("nonce", json.dumps(d.status()))
