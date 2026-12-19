"""A real, non-printing Qt form and Waymoth Surface, both offscreen.

The user is simulated by calling the form's buttons. No desktop events, sockets,
model, printer or microphone. Only local Tesseract may start as a subprocess.
"""

import argparse
import json
import os
from pathlib import Path
from unittest.mock import patch

for key in (
    "DISPLAY",
    "WAYLAND_DISPLAY",
    "DBUS_SESSION_BUS_ADDRESS",
    "QT_QPA_PLATFORMTHEME",
    "QT_IM_MODULE",
    "HYPRLAND_INSTANCE_SIGNATURE",
):
    os.environ.pop(key, None)
os.environ.update(
    QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RHI_BACKEND="software"
)

from PySide6.QtCore import QBuffer, QIODevice, QObject, QPointF, QRect, Qt, QUrl
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtQuickWidgets import QQuickWidget
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

from tests.replay import press, rig, turn
from tests.test_lesson import STEPS
from waymoth import capture, config
from waymoth.demo import PRINT_PLAN


class Sheet(QWidget):
    """Fit the artwork to a sheet, including the crop caused by a tall page."""

    def __init__(self, parent):
        super().__init__(parent)
        self.art = QPixmap(str(Path(__file__).with_name("underwing.jpg")))
        assert not self.art.isNull()
        self.setGeometry(352, 0, 448, 390)
        self.paper = QRect()

    def paintEvent(self, event):
        form = self.parentWidget()
        wide = form.selection == "Landscape"
        long = 418 if form.opened and wide else 352 if wide else 298
        short = round(long * 210 / 297)
        self.paper = QRect(0, 0, long, short) if wide else QRect(0, 0, short, long)
        self.paper.moveCenter(self.rect().center())
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#e6e5e2"))
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for i in range(18, 0, -1):
            p.setBrush(QColor(34, 26, 18, max(1, 6 - i // 3)))
            p.drawRoundedRect(
                self.paper.adjusted(-i, -i + 5, i, i + 5), 1.5 * i, 1.5 * i
            )
        p.fillRect(self.paper, QColor("#fffdf6"))
        photo = self.paper.adjusted(12, 12, -12, -40)
        if wide:
            photo.setWidth(round(photo.height() * self.art.width() / self.art.height()))
            photo.moveCenter(
                QRect(
                    self.paper.left(), photo.top(), self.paper.width(), photo.height()
                ).center()
            )
        scaled = self.art.scaled(
            photo.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
        )
        crop = QRect(0, 0, photo.width(), photo.height())
        crop.moveCenter(scaled.rect().center())
        p.drawPixmap(photo, scaled, crop)
        p.setPen(QColor("#242225"))
        font = QFont("Liberation Serif")
        font.setPixelSize(18)
        p.setFont(font)
        footer = QRect(photo.left(), photo.bottom() + 1, photo.width(), 38)
        p.drawText(footer, Qt.AlignVCenter | Qt.AlignLeft, "Underwing")
        font.setPixelSize(12)
        font.setItalic(True)
        p.setFont(font)
        p.drawText(footer, Qt.AlignVCenter | Qt.AlignRight, "Plate II")
        p.end()


class Orientation(QPushButton):
    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        paper = (
            QRect(0, 0, 26, 34) if self.text() == "Portrait" else QRect(0, 0, 34, 26)
        )
        paper.moveCenter(self.rect().center())
        paper.moveTop(15 if paper.height() == 34 else 19)
        ink = QColor("#284f83" if self.isChecked() else "#666973")
        p.setPen(QPen(ink, 1.6))
        p.setBrush(QColor("#ffffff"))
        p.drawRoundedRect(paper, 3, 3)
        p.setBrush(Qt.NoBrush)
        for y in (7, 12, 17):
            p.drawLine(
                paper.left() + 6,
                paper.top() + y,
                paper.right() - (11 if y == 17 else 5),
                paper.top() + y,
            )
        if self.isChecked():
            p.setPen(Qt.NoPen)
            p.setBrush(ink)
            p.drawEllipse(self.width() - 25, 10, 15, 15)
            p.setPen(QPen(QColor("white"), 1.8, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(self.width() - 21, 17, self.width() - 19, 20)
            p.drawLine(self.width() - 19, 20, self.width() - 14, 15)
        p.end()


class PrintForm(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setGeometry(0, 80, 800, 390)
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet("""
            QWidget { background:#fcfbfa; color:#23232a; font: 18px 'DejaVu Sans'; }
            QLabel#title {font-weight: 700; font-size: 28px;}
            QLabel#file {font-size: 15px; color:#63636a;}
            QPushButton {background:white; border: 1px solid #c3c2c4; border-radius:11px; padding-top:42px;}
            QPushButton:checked {background:#eff5fd; border: 2px solid #38609b; color:#173e72;}
            QPushButton#preview {background:#e3ecfb; color:#173e72; padding:0; border:1px solid #98b2d4; font-weight:600;}
            QPushButton#back {padding:0; font-size:16px;}
        """)
        self.sheet = Sheet(self)
        title = QLabel("Page setup", self)
        title.setObjectName("title")
        title.setGeometry(28, 22, 300, 40)
        file = QLabel("Underwing.jpg   /   A4", self)
        file.setObjectName("file")
        file.setGeometry(29, 64, 290, 24)
        self.status = QLabel("Choose orientation", self)
        self.status.setGeometry(29, 113, 298, 31)
        self.portrait = Orientation("Portrait", self)
        self.landscape = Orientation("Landscape", self)
        self.preview = QPushButton("Print preview", self)
        self.preview.setObjectName("preview")
        for index, button in enumerate((self.portrait, self.landscape)):
            button.setGeometry(28 + index * 154, 156, 142, 106)
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.clicked.connect(self.choose)
        self.preview.setGeometry(28, 302, 296, 56)
        self.preview.clicked.connect(self.open_preview)
        self.back = QPushButton("Back", self)
        self.back.setObjectName("back")
        self.back.setGeometry(16, 7, 80, 36)
        self.back.clicked.connect(self.choose)
        self.back.hide()
        self.settings = (title, file, self.preview, self.portrait, self.landscape)
        self.selection = None
        self.opened = None

    def choose(self):
        self.selection = "Landscape" if self.landscape.isChecked() else "Portrait"
        self.opened = None
        self.status.setText(self.selection + " selected")
        self.show_sheet(False)

    def open_preview(self):
        self.opened = self.selection
        self.status.setText("Preview ready" if self.opened else "Preview closed")
        self.show_sheet(bool(self.opened))

    def show_sheet(self, opened):
        for widget in self.settings:
            widget.setVisible(not opened)
        self.back.setVisible(opened)
        self.status.setGeometry(
            QRect(300, 9, 200, 32) if opened else QRect(29, 113, 298, 31)
        )
        self.status.setAlignment(
            Qt.AlignCenter if opened else Qt.AlignLeft | Qt.AlignVCenter
        )
        self.sheet.setGeometry(
            QRect(0, 50, 800, 340) if opened else QRect(352, 0, 448, 390)
        )
        self.sheet.update()

    def pixels(self, region):
        assert tuple(region) == (0, 80, 800, 390)
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        assert self.grab().save(buf, "PNG")
        return bytes(buf.data())


def change_layout(form):
    """A different print dialog: no preview button, two steps to the proof."""
    form.preview.hide()
    options = QPushButton("Page options", form)
    proof = QPushButton("Show proof", form)
    for button in (options, proof):
        button.setObjectName("preview")
        button.setStyleSheet("font-size: 21px;")
        button.setGeometry(28, 302, 296, 56)
    options.show()
    options.clicked.connect(options.hide)
    options.clicked.connect(lambda: form.status.setText("Page options open"))
    options.clicked.connect(proof.show)
    proof.clicked.connect(proof.hide)
    proof.clicked.connect(form.open_preview)
    return options, proof


PROOF_PLAN = [
    [
        "Page options",
        "Page options open",
        "Options closed",
        "This layout keeps the proof in Page options.",
    ],
    [
        "Show proof",
        "Preview ready",
        "Preview closed",
        "Check both wings before printing.",
    ],
]


def alternate_layout(form, view, d, app, publish):
    options, proof = change_layout(form)
    surface = view.rootObject()
    commands = []
    surface.command.connect(lambda msg: commands.append(msg.toVariant()))

    def choose(name):
        item = surface.findChild(QObject, name)
        assert item.isVisible() and item.isEnabled(), (name, d.overlay.state["status"])
        pos = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, pos)
        assert len(commands) == 1 and d.handle_rpc(commands.pop())["ok"]

    with patch.object(d.overlay, "_flush", side_effect=lambda: publish("missing")):
        d._actor_turn(d._session_gen)
    assert not d.overlay.state["items"] and d.overlay.state["reroute"]
    assert d.session["metrics"]["requests"] == 1
    with patch.object(
        capture, "grab_region", side_effect=AssertionError("early capture")
    ):
        choose("reroute")
        for stage in ("pick", "share"):
            assert d.session["phase"] == stage
            publish(stage)
            assert d.session["metrics"]["requests"] == 1
            choose("decision")
    with patch.object(d.overlay, "_flush", side_effect=lambda: publish("route")):
        turn(d, app, json.dumps({"lesson": PROOF_PLAN}), approve=False)
    for button, expected in ((options, "Page options"), (proof, "Show proof")):
        assert d.overlay.state["task"] == f"Choose {expected}.", d.session["reason"]
        (mark,) = d.overlay.state["items"]
        assert button.isVisible() and button.geometry().contains(
            mark["x"], mark["y"] - 80
        )
        assert not d.session["verified"]
        button.click()
        frame = "proof" if button is options else "finish"
        with patch.object(
            d.overlay, "_flush", side_effect=lambda frame=frame: publish(frame)
        ):
            d._actor_turn(d._session_gen)
    assert not proof.isVisible() and not options.isVisible()
    assert d.session["metrics"]["images"] == 2
    print("Print preview disappeared. Pick → Share → Page options → Show proof.")


def main(out=None, coach=False, reroute=False):
    if not __debug__:
        raise RuntimeError("Run without -O so the independent checks are active")
    print(
        "Scripted coach" if coach else "Local lesson",
        "· offscreen Qt form, real Tesseract, simulated user",
    )
    qt = QApplication([])
    assert qt.platformName() == "offscreen"
    window = QWidget()
    window.resize(800, 470)
    window.setStyleSheet("background: #e6e5e2")
    form = PrintForm(window)
    view = QQuickWidget(window)
    view.setGeometry(0, 0, 800, 470)
    view.setClearColor(QColor("transparent"))
    view.setAttribute(Qt.WidgetAttribute.WA_AlwaysStackOnTop)
    view.setResizeMode(QQuickWidget.ResizeMode.SizeRootObjectToView)
    view.setInitialProperties({"snapshot": {}})
    view.setSource(QUrl.fromLocalFile(str(config.OVERLAY_QML_DIR / "Surface.qml")))
    surface = view.rootObject()
    assert surface, view.errors()
    window.show()
    QTest.qWait(80)
    with (
        rig(real_ocr=True) as (d, app),
        patch.object(capture, "grab_region", form.pixels),
    ):
        app.window.update(size=[800, 390], **{"class": "PrintFixture"})
        options = {"coach": d.session["provider"]} if coach else {"lesson": STEPS}
        d.start_session(
            "Show me how to open a landscape preview", mode="teach", **options
        )
        press(d)
        route = d.overlay.state["review"]["detail"]
        assert "local OCR" in route and ("1 image" in route) == coach
        press(d)
        if coach:
            turn(d, app, json.dumps({"lesson": PRINT_PLAN}), approve=False)
            assert d.session["phase"] == "practising", d.session["error"]
        flush = d.overlay._flush

        def publish(frame):
            flush()
            snapshot = json.loads(d.overlay.path.read_text())
            surface.setProperty("snapshot", snapshot)
            if not (
                snapshot["items"]
                or snapshot["say"]
                or snapshot.get("explaining")
                or snapshot.get("reroute")
                or snapshot.get("review")
                or (reroute and snapshot["status"] in ("thinking", "checking"))
            ):
                return
            if snapshot["status"] in ("thinking", "checking"):
                frame = snapshot["status"]
            QTest.qWait(380)
            assert surface.findChild(QObject, "stop").isVisible()
            if snapshot["items"]:
                assert surface.findChild(QObject, "pause").isVisible()
                assert surface.findChild(QObject, "why").isVisible() == coach
                assert not surface.findChild(QObject, "detail").property("truncated")
            image = window.grab()
            assert not image.isNull() and image.toImage().pixelColor(400, 14).red() < 90
            if snapshot["items"]:
                (mark,) = snapshot["items"]
                pixels = image.toImage()
                for x in (mark["x"] + 8, mark["x"] + int(mark["w"]) - 8):
                    for edge in (mark["y"], mark["y"] + int(mark["h"])):
                        assert any(
                            pixels.pixelColor(x, y).name() == "#ffd595"
                            for y in range(edge - 5, edge + 5)
                        ), (frame, x, edge)
                assert surface.findChild(QObject, "progress").isVisible()
            if out:
                out.mkdir(parents=True, exist_ok=True)
                assert image.save(str(out / f"{frame}.png"))

        for name, button, expected in (
            ("find", None, "Choose Landscape"),
            ("recover", form.portrait, "Portrait selected"),
            ("advance", form.landscape, "Choose Print preview"),
            ("finish", form.preview, "Preview ready"),
        ):
            if reroute and name == "finish":
                alternate_layout(form, view, d, app, publish)
                break
            if button:
                button.click()
                app.pos = (button.x() + 30, button.y() + 100)
            # Render the actual overlay snapshot at publication, before the mark expires.
            with patch.object(
                d.overlay, "_flush", side_effect=lambda frame=name: publish(frame)
            ):
                d._actor_turn(d._session_gen)
            state = d.overlay.state
            hint = d.session["done_text"] or state["task"]
            assert expected in hint, (name, hint, d.session["error"])
            if name != "finish":
                (mark,) = state["items"]
                target = form.preview if name == "advance" else form.landscape
                assert target.geometry().contains(mark["x"], mark["y"] - 80)
            print(
                f"{name}: {hint} ({d.session['metrics']['observe_ms']} ms observation)"
            )
            if coach and name == "recover":
                with patch.object(
                    d.overlay, "_flush", side_effect=lambda: publish("why")
                ):
                    assert d.handle_rpc({"cmd": "why"})["ok"]
                assert d.overlay.state["task"] == PRINT_PLAN[0][-1]
                assert d.handle_rpc({"cmd": "repeat"})["ok"]
        assert form.opened == "Landscape" and form.landscape.isChecked()
        assert form.sheet.paper.width() > form.sheet.paper.height()
        assert (
            surface.property("complete")
            and not surface.findChild(QObject, "bubble").isVisible()
        )
        assert (
            surface.findChild(QObject, "detail").property("text")
            == "Preview ready. You did it."
        )
        assert d.session["verified"] and d.session["state"] == "done"
        assert d.session["metrics"]["ocr_scans"] == (3 if reroute else 4)
        assert (
            d.session["metrics"]["requests"] == int(coach) + int(reroute)
            and not app.clicks
        )
        assert form.back.isVisible() and not form.preview.isVisible()
        form.back.click()
        assert form.opened is None and form.status.text() == "Landscape selected"
        print(
            "Checked the form: Landscape preview open. 0 Waymoth clicks.",
            f"{d.session['metrics']['requests']} scripted planner request(s)."
            if coach
            else "0 model requests.",
        )
    window.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", nargs="?", type=Path)
    parser.add_argument(
        "--coach",
        action="store_true",
        help="use a scripted provider to supply the lesson",
    )
    parser.add_argument(
        "--reroute",
        action="store_true",
        help="replace a missing control with a scripted alternative and check the actual Share controls",
    )
    args = parser.parse_args()
    main(args.out, args.coach or args.reroute, args.reroute)
