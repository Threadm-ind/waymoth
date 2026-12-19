"""A terminal walkthrough using the same fake app and scripted reply as the replay."""

import io
from unittest.mock import patch

from PIL import Image, ImageDraw

from tests.replay import normal, press, rig, start, turn
from tests.test_boundaries import point_after_motion
from tests.test_lesson import STEPS
from waymoth import capture


def lesson_demo():
    with rig() as (guide, app), patch.object(capture, "exact_lines") as ocr:
        guide.start_session("Check page orientation", mode="teach", lesson=STEPS)
        press(guide)
        press(guide)
        for label, target in (
            ("Portrait selected", "Landscape"),
            ("Landscape selected", "Print preview"),
            ("Preview ready", None),
        ):
            image = Image.new("RGB", (800, 450), "white")
            draw = ImageDraw.Draw(image)
            lines = {}
            for text, y in ((label, 40), ("Landscape", 100), ("Print preview", 160)):
                draw.text((40, y), text, fill="black", font_size=24)
                x, top, right, bottom = draw.textbbox((40, y), text, font_size=24)
                lines[text] = {
                    "left": x,
                    "top": top,
                    "width": right - x,
                    "height": bottom - top,
                }
            buf = io.BytesIO()
            image.save(buf, "PNG")
            app.images[app.label] = buf.getvalue()
            ocr.return_value = lines
            guide._actor_turn(guide._session_gen)
            hint = guide.session["done_text"] or guide.overlay.state["task"]
            if target:
                (mark,) = guide.overlay.state["items"]
                y = lines[target]["top"] + app.window["at"][1]
                assert target in hint and mark["y"] <= y < mark["y"] + mark["h"]
            print(f"  {hint}")
        assert guide.session["verified"] and not app.clicks
        assert not guide.session["metrics"]["requests"]
        print("  Lesson complete. 0 Waymoth clicks. 0 model requests.")


def main():
    if not __debug__:
        raise RuntimeError("Run without -O to keep all fixture checks enabled")
    print(
        "Offline demo · synthetic pixels, scripted OCR and model, simulated approvals"
    )
    print("Local lesson: the learner picks Portrait by mistake.")
    lesson_demo()
    print("Now try a moving button and a stale approval.")
    if not point_after_motion():
        raise RuntimeError("The marker did not follow the moved label")
    print("1. Enable moves 300 pixels. The marker follows it. Clicks: 0.")
    with rig() as (guide, app):
        start(guide, app)
        turn(guide, app, '{"click":[140,130]}', approve=False)
        card = guide.overlay.state["review"]
        if not card or card["choice"] != "allow" or app.clicks:
            raise RuntimeError("Expected a pending click and no input")
        print(
            f"2. The button says {app.label!r}. Proposed: {card['title']}. Waiting for review."
        )
        app.label = "Delete"
        print(f"3. The app changes the button to {app.label!r} before approval.")
        press(guide)
        if (
            app.clicks
            or guide.session["state"] != "error"
            or "Screen changed" not in guide.session["error"]
        ):
            raise RuntimeError("The changed target was not rejected as expected")
        print(f"4. {guide.session['error']} Clicks: {len(app.clicks)}.")

    result = normal()
    if not result["success"]:
        raise RuntimeError("The fresh attempt failed the app-state or image check")
    print(
        "5. Fresh attempt, unchanged target: one click. The app and its pixels confirm Enabled."
    )


if __name__ == "__main__":
    main()
