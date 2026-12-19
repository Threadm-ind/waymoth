"""Time from the first published marker to the next, with scripted OCR."""

import json
import statistics
import time
from unittest.mock import patch

from tests.replay import press, rig
from tests.test_lesson import BOX, STEPS
from waymoth import capture


def trial():
    with rig() as (guide, app), patch.object(capture, "exact_lines") as read:
        guide.start_session("Page setup", mode="teach", lesson=STEPS)
        press(guide)
        press(guide)
        read.side_effect = [
            {"Landscape": BOX},
            {"Landscape selected": BOX, "Print preview": BOX},
        ]
        publish = guide.overlay._flush
        times = []

        def on_mark():
            publish()
            if guide.overlay.state["items"]:
                times.append(time.monotonic_ns())
                app.label = (
                    "Enabled"  # Simulate a change at publication, not after the wait.
                )
                if len(times) == 2:
                    assert guide.overlay.state["task"] == "Choose Print preview."

        with patch.object(guide.overlay, "_flush", side_effect=on_mark):
            guide._actor_turn(guide._session_gen)
            guide._actor_turn(guide._session_gen)
        assert len(times) == 2 and read.call_count == 2
        assert not app.clicks and not guide.session["metrics"]["requests"]
        return round((times[1] - times[0]) / 1e6, 2)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O so fixture checks stay active")
    samples = [trial() for _ in range(5)]
    print(json.dumps({"ms": samples, "median_ms": statistics.median(samples)}))
