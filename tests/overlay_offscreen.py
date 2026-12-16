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
    if len(sys.argv) > 1:
        image.save(str(Path(sys.argv[1]) / f"teach-{width}.png"))
    click(stop)
    assert messages[-1] == {"cmd": "stop"}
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
    assert decision.isVisible() and decision.isEnabled()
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
    if len(sys.argv) > 1:
        view.grabWindow().save(str(Path(sys.argv[1]) / f"review-{width}.png"))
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
