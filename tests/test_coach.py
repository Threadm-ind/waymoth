"""One synthetic plan, a learner, and no access to real providers or devices."""

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from tests.replay import press, rig, turn
from tests.test_lesson import BOX
from waymoth import capture, cli, voice

PLAN = {
    "lesson": [
        [
            "Grid",
            "Grid selected",
            "List selected",
            "Grid shows the photos side by side.",
        ],
        [
            "Compare",
            "Comparison open",
            "Gallery closed",
            "Compare opens both crops at the same zoom.",
        ],
    ]
}


def invite(d):
    d.start_session(
        "Teach me to compare photos", mode="teach", coach=d.session["provider"]
    )
    press(d)
    route = d.overlay.state["review"]["detail"]
    assert "1 image" in route and "30s" in route and "no input" in route
    assert d.session["provider"] in route
    press(d)


class CoachRecovery(unittest.TestCase):
    def setUp(self):
        self.d, self.app = self.enterContext(rig())
        self.read = self.enterContext(patch.object(capture, "exact_lines"))
        invite(self.d)
        turn(self.d, self.app, json.dumps(PLAN), approve=False)
        self.enterContext(patch.object(self.d._cancel, "wait"))
        self.step("Enable", {"Grid": BOX})
        self.deadline = self.d._lesson.until

    def step(self, screen, lines):
        self.app.label = screen
        self.read.return_value = lines
        self.d._actor_turn(self.d._session_gen)
        return self.d.overlay.state["task"]

    def test_repaint_keeps_why_but_a_real_detour_interrupts(self):
        d = self.d
        reason = d.submit_prompt("Why?")["text"]
        seq = d.status()["seq"]
        self.assertEqual(self.step("Enabled", {"Grid": BOX}), reason)
        self.assertTrue(d.overlay.state["explaining"])
        self.assertFalse(d.overlay.state["items"] or d.status(since_seq=seq)["events"])
        self.assertIn(
            "Try Grid", self.step("Delete", {"Grid": BOX, "List selected": BOX})
        )
        self.assertFalse(d.overlay.state["explaining"])
        self.assertEqual(len(d.overlay.state["items"]), 1)

    def test_hint_rechecks_pixels_before_remarking_once(self):
        d = self.d
        original = d.overlay.state["items"][0]["x"]
        d.handle_rpc({"cmd": "why"})
        before = self.app.reads
        self.assertTrue(d.handle_rpc({"cmd": "repeat"})["ok"])
        self.assertFalse(d.overlay.state["items"])
        self.assertEqual(self.app.reads, before)
        with patch.object(d.overlay, "_flush", wraps=d.overlay._flush) as publish:
            self.step("Enable", {})
        self.assertEqual(publish.call_count, 1, "Publish the hint and marker together")
        self.assertGreater(self.app.reads, before)
        self.assertEqual(self.read.call_count, 1)
        self.assertEqual([m["x"] for m in d.overlay.state["items"]], [original])
        d.overlay.clear_items()
        self.step("Enable", {})
        self.assertFalse(d.overlay.state["items"])
        d.submit_prompt("Repeat")
        self.step("Delete", {"Grid": {**BOX, "left": BOX["left"] + 300}})
        self.assertEqual([m["x"] for m in d.overlay.state["items"]], [original + 300])
        self.assertEqual(d._lesson.until, self.deadline)
        self.assertEqual(d.session["metrics"]["requests"], 1)
        self.assertFalse(self.app.clicks or d._review)

    def test_missing_control_does_not_get_an_impossible_instruction(self):
        self.step("Enabled", {"Grid selected": BOX, "Compare": BOX})
        hint = self.step("Delete", {"Gallery closed": BOX})
        self.assertIn("Gallery closed", hint)
        self.assertIn("Compare", hint)
        self.assertNotIn("Try Compare", hint)
        self.assertIn("Grid selected", hint)
        self.assertFalse(self.d.overlay.state["items"])
        self.assertIn("Grid selected", self.step("Enable", {}))
        self.assertFalse(self.d.overlay.state["items"] or self.d.session["verified"])
        self.assertEqual(self.step("Enabled", {"Compare": BOX}), "Choose Compare.")
        self.assertEqual(len(self.d.overlay.state["items"]), 1)
        self.step("Delete", {"Comparison open": BOX})
        self.assertTrue(self.d.session["verified"])
        self.assertFalse(self.app.clicks)

    def test_do_not_invent_a_landmark_or_point_during_motion(self):
        self.step("Enabled", {"Grid selected": BOX})
        self.assertNotIn("Return to", self.step("Delete", {"Compare": BOX}))
        self.assertNotIn("Grid selected", self.step("Enable", {"Gallery closed": BOX}))
        self.d.submit_prompt("Repeat")

        def move(*args, **kwargs):
            self.app.label = "Delete"
            return {"Compare": BOX}

        self.read.side_effect = move
        self.assertIn("Checking again", self.step("Enabled", {}))
        self.assertFalse(self.d.overlay.state["items"] or self.d.session["verified"])

    def test_pause_between_read_and_publish_does_not_skip_the_last_step(self):
        self.step("Enabled", {"Grid selected": BOX, "Compare": BOX})
        d = self.d
        observe = d._lesson.observe

        def interrupt(*args):
            reading = observe(*args)
            d.pause_session()
            return reading

        with patch.object(d._lesson, "observe", side_effect=interrupt):
            self.step("Delete", {"Comparison open": BOX})
        self.assertFalse(d.session["verified"] or d.overlay.state["items"])
        d.resume_session()
        press(d)
        self.assertNotIn("1 image", d.overlay.state["review"]["detail"])
        press(d)
        self.assertIn("Step 2 of 2", d.overlay.state["status"])
        with patch.object(d._cancel, "wait"):
            self.assertEqual(self.step("Enable", {"Compare": BOX}), "Choose Compare.")
            self.assertFalse(d.session["verified"])
            self.step("Delete", {"Comparison open": BOX})
        self.assertTrue(d.session["verified"])
        self.assertEqual(d.session["metrics"]["requests"], 1)
        self.assertFalse(self.app.clicks)

    def test_follow_up_is_not_a_new_goal(self):
        d = self.d
        before = self.app.reads
        for phrase, expected in (
            ("Waymoth, why this step?", PLAN["lesson"][0][-1]),
            ("Why Grid?", PLAN["lesson"][0][-1]),
            ("Where is Grid?", "Choose Grid."),
            ("Can you show me again?", "Choose Grid."),
            ("I can’t see it.", "Choose Grid."),
            ("Where is it?", "Choose Grid."),
        ):
            reply = d.handle_rpc({"cmd": "prompt", "text": phrase})
            self.assertEqual(reply.get("phase"), "practising", phrase)
            self.assertEqual(reply["text"], expected)
            self.assertEqual(d._lesson.until, self.deadline)
        self.assertEqual(self.app.reads, before)
        self.assertFalse(d._corrections or d._review or self.app.clicks)
        self.assertEqual(d.session["metrics"]["requests"], 1)
        d.submit_prompt("Show me again how to export a photo")
        self.assertEqual(d.session["phase"], "pick")
        self.assertIsNone(d._lesson)
        self.assertEqual(len(d._corrections), 1)

    def test_repeat_cannot_reuse_a_mark_after_expiry_or_scope_change(self):
        self.d.submit_prompt("Repeat")
        self.d._lesson.until = 0
        before = self.app.reads
        self.step("Enable", {})
        self.assertEqual(self.app.reads, before)
        self.assertEqual(self.d.session["state"], "paused")
        self.d.submit_prompt("Repeat")
        self.assertFalse(self.d.overlay.state["items"])
        self.d.resume_session()
        self.app.window["pid"] += 1
        press(self.d)
        self.assertEqual(self.d.session["state"], "error")
        self.assertFalse(self.d.overlay.state["items"] or self.app.clicks)
        self.assertEqual(self.app.reads, before)


ALTERNATIVE = {
    "lesson": [["Split view", "Comparison open", "Split closed", "See both photos."]]
}


HINT = {"hint": ["Split view", "See both photos at once."]}


class SmartHint(unittest.TestCase):
    def setUp(self):
        self.d, self.app = self.enterContext(rig())
        self.read = self.enterContext(patch.object(capture, "exact_lines"))
        self.read.return_value = {"Split view": BOX}
        self.requests = []
        invite(self.d)
        turn(self.d, self.app, json.dumps(HINT), requests=self.requests, approve=False)

    def sample(self):
        with patch.object(self.d._cancel, "wait"):
            self.d._actor_turn(self.d._session_gen)
        return self.d.overlay.state

    def test_first_hint_needs_pixels_and_never_claims_progress(self):
        d = self.d
        self.assertIn('"hint"', self.requests[0]["system"])
        self.assertFalse(d.overlay.state["items"] or d.overlay.state["why"])
        state = self.sample()
        self.assertIn("Smart hint", state["status"])
        self.assertEqual(state["task"], "Look for Split view.")
        self.assertEqual(len(state["items"]), 1)
        self.assertEqual(state["progress"], 0)
        self.assertFalse(state["lesson_complete"] or d.session["verified"])
        deadline = d._lesson.until
        self.assertEqual(d.submit_prompt("Why Split view?")["text"], HINT["hint"][1])
        self.assertFalse(state["items"])
        d.submit_prompt("Where is Split view?")
        self.assertFalse(state["items"])
        self.assertEqual(len(self.sample()["items"]), 1)
        self.assertEqual(self.read.call_count, 1)
        self.assertEqual(d._lesson.until, deadline)
        # Even if the same label remains visible, its meaning may have changed.
        self.app.label = "Enabled"
        self.read.return_value = {"Split view": BOX, "Comparison open": BOX}
        self.assertIn("Check the result", self.sample()["task"])
        d.submit_prompt("Repeat")
        self.assertFalse(self.sample()["items"] or d.session["verified"])
        self.assertTrue(state["reroute"])
        d.submit_prompt("Why?")
        self.app.label = "Delete"
        self.assertEqual(self.sample()["task"], HINT["hint"][1])
        self.assertTrue(d._lesson.explaining)
        self.assertFalse(state["lesson_complete"] or d._review or self.app.clicks)
        self.assertEqual(d.session["metrics"]["lesson_steps"], 0)
        self.assertEqual(d.session["metrics"]["requests"], 1)

    def test_expiration_and_resume_cannot_rebind_a_hint_to_new_pixels(self):
        d = self.d
        self.assertTrue(self.sample()["items"])
        d._lesson.until = 0
        before = self.app.reads
        d.submit_prompt("Repeat")
        self.assertFalse(self.sample()["items"])
        self.assertEqual(d.session["state"], "paused")
        self.assertEqual(self.app.reads, before)
        self.app.label = "Delete"
        d.resume_session()
        press(d)
        self.assertNotIn("1 image", d.overlay.state["review"]["detail"])
        press(d)
        self.assertFalse(self.sample()["items"] or d.session["verified"])
        self.assertEqual(d.session["metrics"]["requests"], 1)
        self.app.label = "Enable"
        self.assertTrue(self.sample()["items"])
        self.assertEqual(self.read.call_count, 2)

    def test_changed_frame_before_first_hint_never_exposes_the_reason(self):
        self.app.label = "Delete"
        state = self.sample()
        self.read.assert_not_called()
        self.assertEqual(self.d.session["state"], "error")
        self.assertFalse(state["items"] or state["why"] or self.app.clicks)

    def test_stop_during_hint_read_discards_late_result(self):
        def interrupt(*args, **kwargs):
            self.d.stop_session()
            return {"Split view": BOX}

        self.read.side_effect = interrupt
        state = self.sample()
        self.read.assert_called_once()
        self.assertEqual(self.d.session["state"], "stopped")
        self.assertFalse(state["visible"] or state["items"] or self.app.clicks)


class Replanning(unittest.TestCase):
    def setUp(self):
        self.d, self.app = self.enterContext(rig())
        self.read = self.enterContext(patch.object(capture, "exact_lines"))
        self.requests = []
        invite(self.d)
        self.reply(PLAN)
        self.step("Enable", {"Grid": BOX})
        self.step("Enabled", {"Grid selected": BOX})
        self.original = self.d._lesson
        self.before = self.app.reads

    def step(self, screen, lines):
        self.app.label = screen
        self.read.return_value = lines
        with patch.object(self.d._cancel, "wait"):
            self.d._actor_turn(self.d._session_gen)

    def reply(self, plan=ALTERNATIVE, mutate=None):
        with patch.object(self.d._cancel, "wait"):
            turn(
                self.d,
                self.app,
                json.dumps(plan),
                mutate=mutate,
                requests=self.requests,
                approve=False,
            )

    def request(self, phrase="I’m stuck!"):
        d = self.d
        self.assertEqual(d.submit_prompt(phrase)["phase"], "pick")
        self.assertIs(d._lesson, self.original)
        self.assertFalse(d._corrections or d.overlay.state["items"])
        press(d)
        card = d.overlay.state["review"]
        self.assertEqual(card["choice"], "share")
        for term in ("1 image", d.session["provider"], d.session["model"], "no input"):
            self.assertIn(term, card["detail"])
        self.assertIn("another route", card["title"])
        self.assertIn(self.app.window["class"], card["title"])
        self.assertIn("800×450 at 0,80", card["detail"])
        self.assertEqual(self.app.reads, self.before)
        self.assertEqual(len(self.requests), 1)
        return card

    def test_new_screen_one_fresh_image_same_goal_then_local_completion(self):
        d = self.d
        self.assertTrue(d.overlay.state["reroute"])
        self.assertFalse(d.overlay.state["items"])
        self.request("Waymoth, can you find another way?")
        press(d)
        self.read.return_value = {"Split view": BOX}
        self.reply()
        self.assertEqual(len(self.requests), 2)
        old, new = self.requests
        self.assertEqual(new["model"], old["model"])
        self.assertEqual(len(new["images"]), 1)
        self.assertNotEqual(new["images"], old["images"])
        context = json.loads(new["prompt"])
        self.assertEqual(context["objective"], "Teach me to compare photos")
        self.assertFalse(context["corrections"] or context["last"])
        self.assertIn("another route", new["system"])
        self.assertNotIn("Grid", new["prompt"] + new["system"])
        self.assertEqual(d.overlay.state["task"], "Choose Split view.")
        self.assertEqual(len(d.overlay.state["items"]), 1)
        self.assertFalse(d.session["verified"] or d.overlay.state["reroute"])
        self.assertEqual(d.submit_prompt("Why?")["text"], "See both photos.")
        self.step("Delete", {"Comparison open": BOX})
        self.assertTrue(d.session["verified"])
        self.assertEqual(d.session["metrics"]["images"], 2)
        self.assertFalse(self.app.clicks or d._review)

    def test_hint_can_replace_a_blocked_step_but_not_verify_the_result(self):
        d = self.d
        self.request()
        press(d)
        self.read.return_value = {"Split view": BOX}
        self.reply(HINT)
        self.assertIsNot(d._lesson, self.original)
        self.assertIn("Smart hint", d.overlay.state["status"])
        self.assertEqual(len(d.overlay.state["items"]), 1)
        self.assertEqual(d.submit_prompt("Why?")["text"], HINT["hint"][1])
        self.step("Delete", {"Comparison open": BOX})
        self.assertFalse(d.overlay.state["items"] or d.session["verified"])
        self.assertTrue(d.overlay.state["reroute"])
        before = self.app.reads
        d.submit_prompt("Find another way")
        press(d)
        self.assertIn("1 image", d.overlay.state["review"]["detail"])
        self.assertEqual(self.app.reads, before)
        self.assertEqual(len(self.requests), 2)
        press(d)
        self.read.return_value = {"Grid": BOX}
        self.reply(PLAN)
        self.assertEqual(d.overlay.state["task"], "Choose Grid.")
        self.assertFalse(d.session["verified"] or self.app.clicks)

    def test_bad_hint_preserves_the_previous_lesson(self):
        for reply, lines, mutate in (
            (HINT, {}, None),
            (HINT, {"Split view": None}, None),
            ({"hint": ["Compare", "Same control."]}, {"Compare": BOX}, None),
            ({"ask": "Is Split view visible?"}, {"Split view": BOX}, None),
            (HINT, {"Split view": BOX}, lambda: setattr(self.app, "label", "Delete")),
        ):
            with self.subTest(reply=reply, lines=lines):
                d = self.d
                d.submit_prompt("Find another way")
                press(d)
                press(d)
                self.read.return_value = lines
                self.reply(reply, mutate)
                self.assertIs(d._lesson, self.original)
                self.assertEqual(d.session["state"], "paused")
                self.assertFalse(d.overlay.state["items"] or self.app.clicks)
                self.assertFalse(d.session["verified"] or d._review)

    def test_speculative_hints_do_not_mark_a_visible_but_unsupported_choice(self):
        d = self.d
        for reason in (
            "Both visible payload limits are below 540 kg; check another sheet.",
            "Neither option meets the requirement.",
            "No available route qualifies.",
            "Try another tab to see if the answer is there.",
        ):
            with self.subTest(reason=reason):
                d.submit_prompt("Find another way")
                press(d)
                press(d)
                self.read.return_value = {"First": BOX}
                self.reply({"hint": ["First", reason]})
                self.assertEqual(d.session["state"], "paused")
                self.assertIs(d._lesson, self.original)
                self.assertFalse(
                    d.overlay.state["items"] or d.session["verified"] or self.app.clicks
                )
                self.assertIn("other options", d.session["reason"])

    def test_pause_revokes_card_and_resume_stays_local(self):
        d = self.d
        card = self.request()
        self.assertFalse(d.handle_rpc({"cmd": "prompt", "text": "I am stuck"})["ok"])
        d.pause_session()
        self.assertFalse(
            d.handle_rpc({"cmd": "control", "choice": "share", "nonce": card["nonce"]})[
                "ok"
            ]
        )
        d.resume_session()
        press(d)
        self.assertNotIn("1 image", d.overlay.state["review"]["detail"])
        press(d)
        self.assertEqual(self.app.reads, self.before)
        self.step("Enabled", {"Compare": BOX})
        self.assertEqual(d.overlay.state["task"], "Choose Compare.")
        self.assertEqual(len(self.requests), 1)

    def test_other_window_budget_and_stale_share_do_not_capture(self):
        d = self.d
        with patch.dict(d.session, max_steps=1):
            self.assertFalse(d.handle_rpc({"cmd": "prompt", "text": "I'm stuck"})["ok"])
        card = self.request()
        with patch.object(d, "_review", (card, 0)):
            self.assertFalse(
                d.handle_rpc(
                    {"cmd": "control", "choice": "share", "nonce": card["nonce"]}
                )["ok"]
            )
        self.app.window["pid"] += 1
        press(d)
        self.assertFalse(d._review or self.app.clicks)
        self.assertEqual(self.app.reads, self.before)
        self.assertEqual(len(self.requests), 1)

    def test_unusable_replacements_never_supplant_the_verified_lesson(self):
        d = self.d
        for plan, lines in (
            ({"done": "ready"}, {}),
            ({"click": [1, 2]}, {}),
            ({"ask": "Which file?"}, {}),
            (ALTERNATIVE, {}),
            (ALTERNATIVE, {"Split view": None}),
            (ALTERNATIVE, {"Split view": BOX, "Comparison open": BOX}),
            (PLAN, {"Grid": BOX}),
        ):
            with self.subTest(plan=plan, lines=lines):
                d.submit_prompt("Find another way")
                press(d)
                press(d)
                self.read.return_value = lines
                self.reply(plan)
                self.assertIs(d._lesson, self.original)
                self.assertEqual(d.session["phase"], "waiting_user")
                self.assertFalse(
                    d.session["verified"] or d.overlay.state["items"] or self.app.clicks
                )
        self.assertEqual(len(self.requests), 8)

    def test_interrupt_during_planning_or_local_check(self):
        d = self.d

        def after_read(*args, **kwargs):
            d.pause_session()
            return {"Split view": BOX}

        def expire():
            d._plan_until = 0

        for event in (
            d.pause_session,
            expire,
            lambda: setattr(self.app, "label", "Delete"),
            None,
            d.stop_session,
        ):
            with self.subTest(event=event):
                self.app.label = "Enabled"
                d.submit_prompt("I'm stuck")
                press(d)
                press(d)
                reads = self.app.reads
                self.read.side_effect = after_read if event is None else None
                self.read.return_value = {"Split view": BOX}
                self.reply(mutate=event)
                self.assertFalse(
                    d.session["verified"] or self.app.clicks or d.overlay.state["items"]
                )
                if event == d.stop_session:
                    self.assertFalse(d.session["active"])
                else:
                    self.assertEqual(d.session["phase"], "waiting_user")
                    self.assertIs(d._lesson, self.original)
                if event in (d.pause_session, expire, d.stop_session):
                    self.assertEqual(self.app.reads, reads + 1)

    def test_spoken_request_is_not_consent_or_a_change_of_goal(self):
        d = self.d
        with patch.object(voice, "listen_once", return_value="I’m stuck") as listen:
            d._listen({"send": True})
            listen.assert_not_called()
            press(d)
            with d._wake:
                self.assertTrue(
                    d._wake.wait_for(lambda: d.session["phase"] == "pick", timeout=1)
                )
            self.assertIs(d._lesson, self.original)
            self.assertFalse(d._corrections)
            press(d)
            self.assertTrue(d.overlay.state["review"]["reroute"])
            self.assertEqual(len(self.requests), 1)
            self.assertEqual(self.app.reads, self.before)
            d.stop_session()
            self.assertFalse(d._review or d.overlay.state["visible"])

    def test_changed_provider_and_stop_during_scope_check_fail_closed(self):
        d = self.d
        self.request()
        press(d)
        with patch.object(
            d.brain,
            "_explicit_provider",
            "ollama" if d.session["coach"] != "ollama" else "pi",
        ):
            self.reply()
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(d.session["phase"], "waiting_user")
        d.submit_prompt("Find another way")
        press(d)
        press(d)
        before = self.app.reads
        with patch.object(type(d._target), "check", side_effect=d.stop_session):
            self.reply()
        self.assertEqual(self.app.reads, before)
        self.assertEqual(len(self.requests), 1)
        self.assertFalse(d.overlay.state["visible"] or self.app.clicks)

    def test_manual_lesson_cannot_request_another_image(self):
        d = self.d
        d.stop_session()
        d.start_session("Stay local", mode="teach", lesson=[["Grid", "Ready", "List"]])
        press(d)
        press(d)
        self.assertFalse(d.handle_rpc({"cmd": "prompt", "text": "I'm stuck"})["ok"])
        self.assertFalse(d._review or self.app.clicks)
        self.assertEqual(self.app.reads, self.before)
        self.assertEqual(d.session["metrics"]["requests"], 0)


class Coach(unittest.TestCase):
    def test_from_prompt_to_local_practice(self):
        with rig() as (d, app), patch.object(capture, "exact_lines") as read:
            invite(d)
            self.assertFalse(app.reads)
            requests = []
            turn(d, app, json.dumps(PLAN), requests=requests, approve=False)
            self.assertEqual(d.session["phase"], "practising", d.session["error"])
            self.assertEqual(len(requests), 1)
            self.assertIn("lesson", requests[0]["system"])
            self.assertNotIn('"click"', requests[0]["system"])
            self.assertEqual(len(requests[0]["images"]), 1)
            self.assertIn("compare photos", requests[0]["prompt"])
            read.side_effect = [
                {"Grid": BOX, "List selected": BOX},
                {"Grid selected": BOX, "Compare": BOX},
                {"Comparison open": BOX},
            ]
            d._actor_turn(d._session_gen)
            self.assertIn("Try Grid", d.overlay.state["task"])
            self.assertIs(d.overlay.state["why"], True)
            self.assertEqual(d.overlay.state["progress"], 0.5)
            self.assertFalse(d.overlay.state["lesson_complete"])
            d.submit_prompt("Why?")
            self.assertEqual(d.overlay.state["task"], PLAN["lesson"][0][-1])
            self.assertTrue(d.handle_rpc({"cmd": "repeat"})["ok"])
            self.assertIn("Try Grid", d.overlay.state["task"])
            self.assertTrue(d.handle_rpc({"cmd": "why"})["ok"])
            self.assertEqual(d.session["phase"], "practising")
            self.assertIn("side by side", d.overlay.state["task"])
            app.pos = (210, 111)
            app.label = "Delete"
            d._actor_turn(d._session_gen)
            self.assertIn("Choose Compare", d.overlay.state["task"])
            self.assertEqual(d.overlay.state["progress"], 1)
            self.assertFalse(d.overlay.state["lesson_complete"])
            app.label = "Enabled"
            d._actor_turn(d._session_gen)
            self.assertTrue(d.session["verified"])
            self.assertEqual(d.session["metrics"]["requests"], 1)
            self.assertFalse(app.clicks or d._review or d.overlay.state.get("why"))
            self.assertTrue(d.overlay.state["lesson_complete"])
            d.stop_session()
            self.assertFalse(d.overlay.state["lesson_complete"])
            self.assertEqual(d.overlay.state["progress"], 0)

    def test_reject_uninvited_routes(self):
        with rig() as (d, app):
            for extra in (
                {"coach": "unknown"},
                {"mode": "do"},
                {"local_only": True},
                {"point": "Grid"},
                {"expect_text": "Grid"},
                {"lesson": [["Grid", "OK", "Back"]]},
            ):
                result = d.handle_rpc(
                    {
                        "cmd": "start",
                        "instruction": "Guide",
                        "mode": "teach",
                        "coach": d.session["provider"],
                        **extra,
                    }
                )
                self.assertFalse(result["ok"], extra)
                self.assertFalse(d.session["active"] or app.reads)

    def test_model_cannot_dispatch_skip_or_retry(self):
        for response in (
            '{"click":[140,130]}',
            '{"done":"ready"}',
            '{"lesson":[]}',
            '{"hint":["Grid","Reason"],"hint":["Grid","Reason"]}',
            '{"hint":["Grid","Reason"],"ask":"OK?"}',
            '{"hint":["Grid","Reason"],"click":[140,130]}',
            '{"hint":["Grid","Reason","extra"]}',
            '{"hint":["Grid",null]}',
            '{"hint":["Grid","   "]}',
            '{"hint":["Grid","several\\nlines"]}',
            '{"hint":[" Grid","Reason"]}',
            '{"hint":{"target":"Grid","why":"Reason"}}',
            json.dumps({"hint": ["a" * 49, "Reason"]}),
            json.dumps({"hint": ["Grid", "a" * 73]}),
            json.dumps({**PLAN, **HINT}),
            '{"lesson":[],"lesson":[]}',
            '{"lesson":[["A","B","C","bad\\nwhy"]]}',
            json.dumps({**PLAN, "key": "TAB"}),
            json.dumps(PLAN) + '\n{"ask":"more"}',
        ):
            with self.subTest(response=response), rig() as (d, app):
                invite(d)
                turn(d, app, response, approve=False)
                self.assertEqual(d.session["state"], "error")
                self.assertFalse(d._review or d.session["verified"] or app.clicks)
                self.assertEqual(d.session["metrics"]["requests"], 1)

    def test_wrong_frame_premature_success_and_missing_target(self):
        for case in ("changed", "premature", "missing", "lost", "stopped"):
            with (
                self.subTest(case=case),
                rig() as (d, app),
                patch.object(capture, "exact_lines") as read,
            ):
                invite(d)
                turn(
                    d,
                    app,
                    json.dumps(PLAN),
                    drop=case == "lost",
                    approve=False,
                    mutate=d.stop_session if case == "stopped" else None,
                )
                if case == "changed":
                    app.label = "Delete"
                read.return_value = (
                    {"Grid selected": BOX} if case == "premature" else {}
                )
                d._actor_turn(d._session_gen)
                self.assertFalse(
                    d.session["active"] or d.session["verified"] or app.clicks
                )
                self.assertFalse(d.overlay.state["items"] or d._review)
                if case in ("changed", "lost", "stopped"):
                    read.assert_not_called()

    def test_voice_redirect_discards_plan_and_requires_fresh_consent(self):
        with (
            rig() as (d, app),
            patch.object(
                voice, "listen_once", return_value="Compare the raw files"
            ) as listen,
        ):
            invite(d)
            turn(d, app, json.dumps(PLAN), approve=False)
            self.assertFalse(
                d.handle_rpc({"cmd": "prompt", "text": "click", "mode": "do"})["ok"]
            )
            d._listen({"send": True})
            self.assertEqual(d.session["phase"], "mic")
            listen.assert_not_called()
            press(d)
            with d._wake:
                self.assertTrue(
                    d._wake.wait_for(lambda: d.session["phase"] == "pick", timeout=1)
                )
            self.assertIsNone(d._lesson)
            self.assertEqual(d.session["mode"], "teach")
            self.assertEqual(app.reads, 1)
            press(d)
            self.assertIn("1 image", d.overlay.state["review"]["detail"])
            self.assertEqual(d.session["metrics"]["requests"], 1)
            press(d)
            requests = []
            turn(d, app, '{"ask":"Which two files?"}', requests=requests, approve=False)
            self.assertIn("Compare the raw files", requests[0]["prompt"])
            self.assertEqual(d.session["phase"], "waiting_user")
            self.assertIn("Which two files", d.session["reason"])
            self.assertFalse(app.clicks or d.session["verified"])

    def test_voice_question_keeps_progress_only_on_the_original_window(self):
        with (
            rig() as (d, app),
            patch.object(capture, "exact_lines") as read,
            patch.object(voice, "listen_once", return_value="Why?") as listen,
        ):
            invite(d)
            turn(d, app, json.dumps(PLAN), approve=False)
            read.side_effect = [
                {"Grid": BOX},
                {"Grid selected": BOX, "Compare": BOX},
                {"Compare": BOX},
            ]
            d._actor_turn(d._session_gen)
            app.label = "Enabled"
            d._actor_turn(d._session_gen)
            d._listen({"send": True})
            listen.assert_not_called()
            press(d)
            with d._wake:
                self.assertTrue(d._wake.wait_for(lambda: d._voice is None, timeout=1))
            self.assertEqual(d.overlay.state["say"]["text"], PLAN["lesson"][1][-1])
            self.assertEqual(d.session["phase"], "waiting_user")
            d.resume_session()
            press(d)
            self.assertNotIn("1 image", d.overlay.state["review"]["detail"])
            press(d)
            d._actor_turn(d._session_gen)
            self.assertEqual(d.overlay.state["task"], "Choose Compare.")
            d.pause_session()
            d.resume_session()
            app.window["pid"] = 99
            press(d)
            self.assertEqual(d.session["state"], "error")
            self.assertIn("original window", d.session["error"])
            self.assertEqual(d.session["metrics"]["requests"], 1)
            self.assertFalse(app.clicks or d._review)

    def test_practice_never_constructs_a_client_or_reads_the_desktop(self):
        for entries in (["why", "3", "1", "2", "1", "2", "3"], ["q"], [EOFError()]):
            output = io.StringIO()
            with (
                patch.object(cli, "Client", side_effect=AssertionError("no client")),
                patch.object(
                    capture, "grab_region", side_effect=AssertionError("no desktop")
                ),
                patch("builtins.input", side_effect=entries),
                redirect_stdout(output),
            ):
                self.assertEqual(cli.main(["demo"]), 0)
            text = output.getvalue()
            if len(entries) > 1:
                self.assertIn("Landscape keeps both wings in view.", text)
                self.assertEqual(text.count("Try Landscape instead"), 2)
                self.assertIn("Landscape preview open", text)
            else:
                self.assertIn("Practice stopped", text)

    def test_cli_requires_the_named_provider(self):
        with patch.object(cli, "Client") as client, redirect_stdout(io.StringIO()):
            self.assertEqual(
                cli.main(["run", "Compare photos", "--coach", "ollama", "--detach"]), 0
            )
            args = client.return_value.rpc.call_args.kwargs
            self.assertEqual((args["mode"], args["coach"]), ("teach", "ollama"))
