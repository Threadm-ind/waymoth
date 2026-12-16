"""A terminal walkthrough using the same fake app and scripted reply as the replay."""

from tests.replay import normal, press, rig, start, turn


def main():
    print("Offline demo · synthetic window, scripted model, simulated approvals")
    with rig() as (guide, app):
        start(guide, app)
        turn(guide, app, '{"click":[140,130]}', approve=False)
        card = guide.overlay.state["review"]
        if not card or card["choice"] != "allow" or app.clicks:
            raise RuntimeError("Expected a pending click and no input")
        print(
            f"1. The button says {app.label!r}. Proposed: {card['title']}. Waiting for review."
        )
        app.label = "Delete"
        print(f"2. The app changes the button to {app.label!r} before approval.")
        press(guide)
        if (
            app.clicks
            or guide.session["state"] != "error"
            or "Screen changed" not in guide.session["error"]
        ):
            raise RuntimeError("The changed target was not rejected as expected")
        print(f"3. {guide.session['error']} Clicks: {len(app.clicks)}.")

    result = normal()
    if not result["success"]:
        raise RuntimeError("The fresh attempt failed the app-state or image check")
    print(
        "4. Fresh attempt, unchanged target: one click. The app and its pixels confirm Enabled."
    )


if __name__ == "__main__":
    main()
