"""Render only Surface.qml in an offscreen software scene. No Quickshell, sockets or desktop."""

import base64
import io
import os
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

os.environ.update(
    QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RHI_BACKEND="software"
)
for key in (
    "DISPLAY",
    "QT_QPA_PLATFORMTHEME",
    "QT_IM_MODULE",
    "WAYLAND_DISPLAY",
    "HYPRLAND_INSTANCE_SIGNATURE",
    "DBUS_SESSION_BUS_ADDRESS",
):
    os.environ.pop(key, None)
from PySide6.QtCore import QObject, QPointF, Qt, QUrl
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest

app = QGuiApplication([])
assert app.platformName() == "offscreen"
view = QQuickView()
qml_errors = []
view.engine().warnings.connect(
    lambda errors: qml_errors.extend(
        e.toString() for e in errors if "TypeError" in e.toString()
    )
)
view.setColor(QColor("#e6e9ee"))
view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
view.setInitialProperties({"snapshot": {}})
view.setSource(
    QUrl.fromLocalFile(
        str(Path(__file__).resolve().parents[1] / "waymoth/overlay_qml/Surface.qml")
    )
)
root = view.rootObject()
assert root, view.errors()
messages = []
root.command.connect(lambda message: messages.append(message.toVariant()))
view.show()
bar = root.findChild(QObject, "controls")
stop = root.findChild(QObject, "stop")
decision = root.findChild(QObject, "decision")
bubble = root.findChild(QObject, "bubble")
preview = root.findChild(QObject, "preview")

_sample = Image.new("RGB", (116, 52), "#272831")
ImageDraw.Draw(_sample).rectangle((38, 12, 78, 40), "#2563eb")
_buf = io.BytesIO()
_sample.save(_buf, "PNG")
SAMPLE_PREVIEW = {
    "data": "data:image/png;base64," + base64.b64encode(_buf.getvalue()).decode(),
    "w": 116,
    "h": 52,
    "mx": 58,
    "my": 26,
}


def click(item):
    point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
    QTest.mouseClick(
        view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point
    )


for width, height in [(1440, 900), (800, 600), (390, 844)]:
    view.resize(width, height)
    until = time.time() * 1000 + 5000
    root.setProperty(
        "snapshot",
        {
            "visible": True,
            "status": "paused",
            "task": "teach · Settings · TEST",
            "items": [
                {"until": until, "kind": "circle", "x": 160, "y": 240, "r": 42},
                {
                    "until": until,
                    "kind": "arrow",
                    "x1": 300,
                    "y1": 160,
                    "x2": 210,
                    "y2": 211,
                },
                {"until": until, "kind": "box", "x": 50, "y": 350, "w": 140, "h": 30},
                {
                    "until": until,
                    "kind": "label",
                    "x": 192,
                    "y": 360,
                    "text": "Print preview",
                },
            ],
            "say": {"until": until, "text": "Choose Print preview. I’ll wait here."},
        },
    )
    QTest.qWait(300)
    assert (
        bar.x() >= 0 and bar.x() + bar.width() <= width and bar.y() + bar.height() <= 76
    )
    assert bubble.isVisible() and bubble.y() > 300 and bubble.width() <= width
    assert stop.isVisible() and stop.height() >= 36
    image = view.grabWindow()
    assert not image.isNull() and image.pixelColor(160, 199) != image.pixelColor(
        12, 199
    )
    # The arrowhead must survive detaching and recreating the delegates.
    for x, y in ((217, 199), (223, 210)):
        assert image.pixelColor(x, y) == QColor("#ffd595"), (width, x, y)
    if len(sys.argv) > 1:
        image.save(str(Path(sys.argv[1]) / f"teach-{width}.png"))
    click(stop)
    assert messages[-1] == {"cmd": "stop"}
    resume = root.findChild(QObject, "pause")
    assert resume.isVisible() and resume.property("title") == "Continue"
    click(resume)
    assert messages[-1] == {"cmd": "resume"}
    for status in ("thinking", "blocked"):
        root.setProperty("snapshot", {"status": status, "task": "Check the layout"})
        QTest.qWait(60)
        assert root.findChild(QObject, "title").property("text") == status
        assert stop.isVisible() and not decision.isVisible()
        assert resume.isVisible() == (status == "thinking")
        click(stop)
        assert messages[-1] == {"cmd": "stop"}
    root.setProperty(
        "snapshot",
        {
            "practising": True,
            "status": "Local lesson · Step 1 of 2 · 28s left",
            "progress": 0.5,
            "task": "Portrait selected. Try Landscape instead.",
        },
    )
    QTest.qWait(60)
    pause = root.findChild(QObject, "pause")
    assert pause.isVisible() and stop.isVisible() and not decision.isVisible()
    assert not root.findChild(QObject, "title").property("truncated")
    assert bar.x() >= 0 and bar.x() + bar.width() <= width
    if width >= 800:
        assert not root.findChild(QObject, "detail").property("truncated")
    click(pause)
    assert messages[-1] == {"cmd": "pause"}
    click(stop)
    assert messages[-1] == {"cmd": "stop"}
    coach = {
        "practising": True,
        "why": True,
        "status": "Coach · Step 1 of 2 · 28s left",
        "progress": 0.5,
        "task": "Portrait selected. Try Landscape instead.",
    }
    why = root.findChild(QObject, "why")
    mic = root.findChild(QObject, "mic")
    for explaining in (False, True):
        step = dict(coach, explaining=explaining)
        if explaining:
            step["task"] = "Landscape keeps both wings in view."
        root.setProperty("snapshot", step)
        QTest.qWait(80)
        assert why.isVisible() and pause.isVisible() and stop.isVisible()
        assert mic.isVisible() == (width >= 660)
        assert root.findChild(QObject, "underwing").isVisible() == (width >= 540)
        assert not root.findChild(QObject, "title").property("truncated")
        detail = root.findChild(QObject, "detail")
        heading = root.findChild(QObject, "title")
        assert not detail.property("truncated"), width
        assert (
            detail.property("font").pixelSize() > heading.property("font").pixelSize()
        )
        assert detail.y() + detail.height() <= heading.y()
        assert detail.parentItem().height() <= bar.height(), width
        assert root.findChild(QObject, "progress").isVisible() == (width >= 800)
        assert bar.y() + bar.height() <= 76 and bar.width() <= width
        click(why)
        assert messages[-1] == {"cmd": "repeat" if explaining else "why"}
        if len(sys.argv) > 1:
            assert view.grabWindow().save(
                str(Path(sys.argv[1]) / f"coach-{width}-{int(explaining)}.png")
            )
    reroute = root.findChild(QObject, "reroute")
    assert not reroute.isVisible()
    for changed, text in (
        (False, "Look for Cedar."),
        (True, "Screen changed. Check the result."),
    ):
        root.setProperty(
            "snapshot",
            dict(
                coach,
                status="Smart hint · 28s left",
                progress=0,
                task=text,
                reroute=changed,
            ),
        )
        QTest.qWait(80)
        assert not root.findChild(QObject, "progress").isVisible()
        assert not detail.property("truncated") and not heading.property("truncated")
        assert (
            detail.parentItem().height() <= bar.height()
            and bar.y() + bar.height() <= 76
        )
        assert reroute.isVisible() == changed and not decision.isVisible()
        assert why.isVisible() and pause.isVisible() and stop.isVisible()
    root.setProperty(
        "snapshot", dict(coach, reroute=True, task="I can’t see Print preview.")
    )
    QTest.qWait(80)
    assert reroute.isVisible() and why.isVisible() and pause.isVisible()
    assert not detail.property("truncated") and not heading.property("truncated")
    assert detail.parentItem().height() <= bar.height()
    assert (
        reroute.mapToScene(QPointF()).x()
        >= detail.mapToScene(QPointF(detail.width(), 0)).x()
    )
    assert bar.y() + bar.height() <= 76
    if len(sys.argv) > 1:
        assert view.grabWindow().save(str(Path(sys.argv[1]) / f"missing-{width}.png"))
    click(reroute)
    assert messages[-1] == {"cmd": "prompt", "text": "Find another way"}
    click(pause)
    assert messages[-1] == {"cmd": "pause"}
    click(stop)
    assert messages[-1] == {"cmd": "stop"}
    card = {
        "choice": "share",
        "nonce": "another",
        "reroute": True,
        "title": "Share PrintFixture for another route?",
        "detail": "1 image to pi · openai-codex/gpt-6.1-terra · 30s local OCR · no input\nTEST · workspace 3 · 800×390 at 0,80",
    }
    root.setProperty("snapshot", {"review": card})
    QTest.qWait(380)
    assert not reroute.isVisible() and not why.isVisible() and stop.isVisible()
    back = root.findChild(QObject, "back")
    assert back.isVisible() == (width >= 540)
    if back.isVisible():
        click(back)
        assert messages[-1] == {"cmd": "pause"}
    if len(sys.argv) > 1:
        assert view.grabWindow().save(str(Path(sys.argv[1]) / f"share-{width}.png"))
    assert decision.isEnabled(), (
        width,
        detail.width(),
        detail.height(),
        heading.property("truncated"),
        detail.property("truncated"),
    )
    click(decision)
    assert messages[-1] == {"cmd": "control", "choice": "share", "nonce": "another"}
    length_test = (
        "Compare both photos side by side to see which one has the sharper focus."
    )
    root.setProperty("snapshot", dict(coach, explaining=True, task=length_test))
    QTest.qWait(60)
    assert not detail.property("truncated"), (width, detail.width(), detail.height())
    assert detail.parentItem().height() <= bar.height()
    if mic.isVisible():
        click(mic)
        assert messages[-1] == {"cmd": "listen", "action": "toggle", "send": True}
    click(stop)
    assert messages[-1] == {"cmd": "stop"}
    root.setProperty(
        "snapshot",
        {
            "status": "done",
            "lesson_complete": True,
            "say": {
                "text": "Preview ready. You did it.",
                "until": time.time() * 1000 + 5000,
            },
        },
    )
    QTest.qWait(60)
    assert not bubble.isVisible() and not why.isVisible() and not mic.isVisible()
    assert detail.property("text") == "Preview ready. You did it."
    assert not detail.property("truncated") and stop.isVisible()
    assert not root.findChild(QObject, "progress").isVisible()
    click(stop)
    assert messages[-1] == {"cmd": "stop"}
    for choice in ("pick", "share"):
        card = {
            "nonce": choice,
            "choice": choice,
            "title": "Page setup",
            "detail": "Local OCR · 30s",
        }
        root.setProperty("snapshot", {"review": card})
        QTest.qWait(40)
        assert not decision.isEnabled() and stop.isEnabled()
        QTest.qWait(350)
        assert decision.isEnabled() and stop.isVisible()
        click(decision)
        assert messages[-1] == {"cmd": "control", "choice": choice, "nonce": choice}
    review = {
        "nonce": "fixture",
        "choice": "allow",
        "title": "Press TAB",
        "detail": "Once · Settings",
    }
    root.setProperty("snapshot", {"review": review})
    QTest.qWait(480)
    assert decision.isVisible() and decision.isEnabled() and not bubble.isVisible()
    assert not preview.isVisible()
    click(decision)
    assert messages[-1] == {"cmd": "control", "choice": "allow", "nonce": "fixture"}
    preview_review = {
        "nonce": "preview-ok",
        "choice": "allow",
        "title": "left click at 140,210",
        "detail": "Once · Settings",
        "preview": SAMPLE_PREVIEW,
    }
    root.setProperty("snapshot", {"review": preview_review})
    QTest.qWait(480)
    assert bar.y() + bar.height() <= 76
    assert decision.isVisible() and stop.isEnabled()
    assert decision.isEnabled() == (width >= 560), (
        "No approval without a visible preview"
    )
    if len(sys.argv) > 1:
        view.grabWindow().save(str(Path(sys.argv[1]) / f"review-{width}.png"))
    if width >= 560:
        assert preview.isVisible()
        img = view.grabWindow()
        pt = preview.mapToScene(
            QPointF(preview.width() / 2 + 12, preview.height() / 2)
        ).toPoint()
        px = img.pixelColor(pt)
        assert px.blue() > px.red(), (
            f"expected rendered blue target in preview, got {px.name()}"
        )
        broken = {
            **preview_review,
            "nonce": "preview-bad",
            "preview": {**SAMPLE_PREVIEW, "data": "data:image/png;base64,NOTVALID"},
        }
        root.setProperty("snapshot", {"review": broken})
        QTest.qWait(480)
        assert not decision.isEnabled() and stop.isEnabled()
    else:
        assert not preview.isVisible()
        count = len(messages)
        click(decision)
        assert len(messages) == count
        click(stop)
        assert messages[-1] == {"cmd": "stop"}
    review.update(title="x" * 300, nonce="replaced")
    root.setProperty("snapshot", {"review": review})
    QTest.qWait(480)
    assert not decision.isEnabled() and stop.isEnabled()
    print(
        width,
        height,
        "bar",
        bar.width(),
        bar.height(),
        "Stop",
        stop.width(),
        stop.height(),
        "guarded",
    )
view.close()
assert not qml_errors, qml_errors
