pragma ComponentBehavior: Bound
import QtQuick

Item {
  id: surface
  required property var snapshot
  signal command(var message)
  readonly property alias controls: bar
  readonly property var review: snapshot.review || null
  readonly property var preview: review && review.preview ? review.preview : null
  readonly property bool paused: snapshot.status === "paused"
  readonly property bool practising: snapshot.practising === true
  readonly property bool coached: practising && snapshot.why === true
  readonly property bool complete: !review && snapshot.status === "done" && snapshot.lesson_complete === true
  readonly property bool guiding: practising || complete
  readonly property bool compact: width < 540
  readonly property bool reroute: coached && snapshot.reroute === true
  readonly property color accent: "#e9ae97"
  readonly property color amber: "#ffd595"
  readonly property color ink: "#232225"
  readonly property color paper: "#fff6e7"
  readonly property color muted: "#d2c8bb"
  property var items: []
  property string speech: ""

  function refresh() {
    const now = Date.now()
    const list = (snapshot.items || []).filter(item => item.until > now)
    if (items.length !== list.length || items.some((item,i) => item !== list[i])) items = list
    speech = snapshot.say && snapshot.say.until > now ? snapshot.say.text : ""
  }
  onSnapshotChanged: refresh()
  Component.onCompleted: refresh()
  Timer {
    interval: 200; repeat: true
    running: surface.visible && (surface.items.length > 0 || surface.speech.length > 0)
    onTriggered: surface.refresh()
  }

  component Action: Rectangle {
    id: button
    required property string title
    property color fill: surface.ink
    property color foreground: surface.paper
    property bool urgent: false
    property bool pauseIcon: false
    property bool micIcon: false
    readonly property bool iconOnly: (pauseIcon && (surface.reroute || surface.width >= 660)) || micIcon
    readonly property bool glyph: (urgent && !surface.compact) || iconOnly
    readonly property bool quiet: fill === surface.ink
    signal activated()
    width: iconOnly ? 38 : Math.max(surface.compact ? 48 : 54, caption.implicitWidth + (surface.compact ? 12 : 22) + (glyph ? 17 : 0))
    height: 38; radius: 8
    anchors.verticalCenter: parent.verticalCenter
    color: area.pressed ? Qt.darker(fill, 1.15) : area.containsMouse ? Qt.lighter(fill, urgent ? 1.12 : 1.26) : quiet ? "transparent" : fill
    border.color: area.containsMouse ? "#89fff4dd" : "#3cfff4dd"
    border.width: area.containsMouse || !quiet ? 1 : 0
    Rectangle {
      visible: !button.quiet && !area.pressed
      x: 5; y: 1; width: parent.width-10; height: 1; color: "#20ffffff"
    }
    opacity: enabled ? 1 : 0.55
    Accessible.name: title
    Accessible.role: Accessible.Button
    Accessible.description: micIcon ? "Request a one-time microphone review" : ""
    Accessible.onPressAction: if (button.enabled && button.visible) button.activated()
    Row {
      anchors.centerIn: parent; spacing: 7
      Item {
        visible: button.glyph && !button.micIcon; width: 10; height: 12
        anchors.verticalCenter: parent.verticalCenter
        Rectangle {
          anchors.verticalCenter: parent.verticalCenter
          width: button.urgent ? 10 : 3; height: button.urgent ? 10 : 12
          radius: 1.5; color: button.foreground
        }
        Rectangle {
          visible: button.pauseIcon; x: 7; width: 3; height: 12; radius: 1.5; color: button.foreground
        }
      }
      Item {
        visible: button.micIcon; width: 18; height: 20
        Rectangle { x: 5; y: 0; width: 8; height: 13; radius: 4; color: button.foreground }
        Item {
          x: 1; y: 8; width: 16; height: 9; clip: true
          Rectangle { y: -8; width: 16; height: 17; radius: 8; color: "transparent"; border.width: 1.6; border.color: button.foreground }
        }
        Rectangle { x: 8; y: 16; width: 2; height: 4; color: button.foreground }
        Rectangle { x: 5; y: 19; width: 8; height: 1.5; radius: 0.75; color: button.foreground }
      }
      Text {
        id: caption
        visible: !button.iconOnly
        textFormat: Text.PlainText; text: button.title; color: button.foreground
        font.pixelSize: surface.compact ? 13 : 14; font.weight: Font.DemiBold
      }
    }
    MouseArea {
      id: area
      anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
      onPressed: if (button.urgent) button.activated()
      onClicked: if (!button.urgent) button.activated()
    }
  }

  Repeater {
    model: surface.items
    delegate: Item {
      id: mark
      required property var modelData
      readonly property var info: modelData
      readonly property bool circle: info.kind === "circle"
      readonly property bool arrow: info.kind === "arrow"
      readonly property bool label: info.kind === "label"
      readonly property bool brackets: info.kind === "box" && width >= 36 && height >= 22
      readonly property real ring: Number(info.r || 36)
      x: arrow ? info.x1 : (label ? Math.max(4, Math.min(surface.width - width - 4, info.x+10)) : info.x - (circle ? ring : 3))
      y: arrow ? info.y1 : (label ? Math.max(78, Math.min(surface.height - height - 4, info.y-height-10)) : info.y - (circle ? ring : 3))
      width: circle ? 2*ring : (label ? labelText.width+22 : Number(info.w || 0)+6)
      height: circle ? 2*ring : (label ? labelText.height+14 : Number(info.h || 0)+6)
      scale: 1
      Component.onCompleted: if (!arrow) entrance.start()
      NumberAnimation { id: entrance; target: mark; property: "scale"; from: 1.09; to: 1; duration: 200; easing.type: Easing.OutExpo }
      // Open corners leave the text unobscured. The dark keyline works on light pages.
      Repeater {
        model: mark.brackets ? 4 : 0
        delegate: Item {
          id: corner
          required property int index
          width: Math.min(18, mark.width / 2); height: Math.min(14, mark.height / 2)
          x: index % 2 ? mark.width - width + 2 : -2
          y: index >= 2 ? mark.height - height + 2 : -2
          clip: true
          Rectangle {
            x: corner.index % 2 ? corner.width - width : 0
            y: corner.index >= 2 ? corner.height - height : 0
            width: 40; height: 36; radius: 10; color: "transparent"
            border.width: 6; border.color: "#eb382619"
            Rectangle {
              anchors.fill: parent; anchors.margins: 1.5; radius: 8.5; color: "transparent"
              border.width: 3; border.color: mark.info.color || surface.amber
            }
          }
        }
      }
      Rectangle {
        visible: !mark.arrow && !mark.brackets
        anchors.fill: parent; radius: mark.circle ? mark.ring : 8
        color: mark.label ? surface.ink : "transparent"
        border.width: mark.label ? 1 : 3; border.color: mark.info.color || surface.amber
        Rectangle {
          visible: !mark.label
          anchors.fill: parent; anchors.margins: -2; radius: parent.radius+2
          color: "transparent"; border.width: 2; border.color: "#c0212535"
        }
        Text {
          id: labelText
          anchors.centerIn: parent
          width: Math.min(implicitWidth, surface.width-34, 340)
          text: mark.label ? mark.info.text : ""; wrapMode: Text.Wrap; textFormat: Text.PlainText
          color: "#f1f5ff"; font.pixelSize: 15; font.weight: Font.Medium
        }
      }
      Item {
        id: shaft
        visible: mark.arrow
        width: mark.arrow ? Math.hypot(mark.info.x2-mark.info.x1, mark.info.y2-mark.info.y1) : 0
        height: 4; y: -2
        rotation: mark.arrow ? Math.atan2(mark.info.y2-mark.info.y1, mark.info.x2-mark.info.x1)*180/Math.PI : 0
        transformOrigin: Item.Left
        Rectangle { anchors.fill: parent; radius: 2; color: mark.info.color || surface.amber }
        Repeater {
          model: mark.arrow ? [-28,28] : []
          Rectangle {
            required property int modelData
            width: 17; height: 4; radius: 2; x: shaft.width - width
            color: mark.info.color || surface.amber; transformOrigin: Item.Right; rotation: modelData
          }
        }
      }
    }
  }

  Rectangle {
    id: bubble
    objectName: "bubble"
    visible: surface.speech.length > 0 && !surface.review && !surface.complete
    color: "#f21b191c"; radius: 14; border.color: "#806d61"
    width: Math.min(surface.width-24, words.implicitWidth+36, 620); height: words.height+24
    anchors.horizontalCenter: parent.horizontalCenter
    y: surface.items.some(it => (it.y || it.y2 || 0) + (it.h || it.r || 0) > surface.height-height-70) ? 86 : surface.height-height-38
    Text {
      id: words
      anchors.centerIn: parent; width: parent.width-36; wrapMode: Text.Wrap
      textFormat: Text.PlainText; text: surface.speech; color: "#edf3ff"; font.pixelSize: 16
      maximumLineCount: Math.max(1, (surface.height-150)/24); elide: Text.ElideRight
    }
  }

  Rectangle {
    id: bar
    objectName: "controls"
    anchors.top: parent.top; anchors.topMargin: 5; anchors.horizontalCenter: parent.horizontalCenter
    width: Math.min(surface.width-12, surface.review ? 1000 : 812)
    height: 68; radius: 13
    gradient: Gradient {
      GradientStop { position: 0; color: "#353437" }
      GradientStop { position: 0.55; color: "#262529" }
      GradientStop { position: 1; color: "#201f22" }
    }
    border.color: surface.review ? "#b39267" : "#62594f"
    Rectangle {
      anchors.fill: parent; anchors.margins: 2; radius: 11
      color: "transparent"; border.color: "#36f8e6cd"
    }
    Rectangle {
      id: light
      readonly property bool showMoth: !surface.compact && !surface.preview && !surface.snapshot.listening
      x: showMoth ? 7 : surface.compact ? 3 : 15; anchors.verticalCenter: parent.verticalCenter
      width: showMoth ? 72 : surface.compact ? 0 : 8; height: showMoth ? 54 : width; radius: 4
      Rectangle {
        visible: light.showMoth
        anchors.right: parent.right; width: 1; height: parent.height
        color: "#141416"
        Repeater {
          model: 13
          Rectangle {
            required property int index
            x: 1; y: 3 + index * 4; width: index % 3 ? 3 : 6; height: 1
            color: index === 6 ? surface.amber : index % 3 ? "#656062" : "#968b7b"
          }
        }
      }
      Image {
        id: lightIcon
        objectName: "underwing"
        visible: light.showMoth; anchors.fill: parent; anchors.rightMargin: 6
        source: "underwing.png"; fillMode: Image.PreserveAspectFit; mipmap: true
        SequentialAnimation on scale {
          running: light.showMoth && surface.snapshot.status === "thinking"
          loops: Animation.Infinite
          NumberAnimation { from: 1; to: 0.88; duration: 700; easing.type: Easing.InOutSine }
          NumberAnimation { to: 1; duration: 700; easing.type: Easing.InOutSine }
          onStopped: lightIcon.scale = 1
        }
      }
      color: showMoth ? "transparent" : surface.snapshot.listening ? "#ff899e" : (surface.review || surface.paused ? surface.amber : surface.accent)
      Behavior on color { ColorAnimation { duration: 140 } }
    }
    Rectangle {
      id: previewBox
      objectName: "preview"
      visible: !!surface.preview && surface.width >= 560
      anchors.left: light.right; anchors.leftMargin: 10; anchors.verticalCenter: parent.verticalCenter
      width: 116; height: 52; radius: 8; clip: true
      color: "#0f131d"; border.width: 1; border.color: "#ab895e"
      Image {
        id: previewImg
        objectName: "previewImage"
        anchors.fill: parent
        fillMode: Image.PreserveAspectFit
        smooth: false
        asynchronous: false
        source: surface.preview ? surface.preview.data : ""
      }
      readonly property real offX: (previewImg.width - previewImg.paintedWidth) / 2
      readonly property real offY: (previewImg.height - previewImg.paintedHeight) / 2
      readonly property real px: offX + (surface.preview ? (surface.preview.mx + 0.5) / Math.max(1, surface.preview.w) * previewImg.paintedWidth : 0)
      readonly property real py: offY + (surface.preview ? (surface.preview.my + 0.5) / Math.max(1, surface.preview.h) * previewImg.paintedHeight : 0)
      readonly property bool hasEnd: !!surface.preview && surface.preview.mx2 !== undefined
      readonly property real px2: offX + (hasEnd ? (surface.preview.mx2 + 0.5) / Math.max(1, surface.preview.w) * previewImg.paintedWidth : 0)
      readonly property real py2: offY + (hasEnd ? (surface.preview.my2 + 0.5) / Math.max(1, surface.preview.h) * previewImg.paintedHeight : 0)
      Rectangle {
        visible: previewImg.status === Image.Ready
        x: 0; y: Math.round(previewBox.py); width: parent.width; height: 1
        color: "#b0ff4f6d"
      }
      Rectangle {
        visible: previewImg.status === Image.Ready
        x: Math.round(previewBox.px); y: 0; width: 1; height: parent.height
        color: "#b0ff4f6d"
      }
      Rectangle {
        visible: previewImg.status === Image.Ready
        x: Math.round(previewBox.px) - 7; y: Math.round(previewBox.py) - 7
        width: 14; height: 14; radius: 7
        color: "transparent"; border.width: 2; border.color: "#ff4f6d"
      }
      Rectangle {
        visible: previewImg.status === Image.Ready && previewBox.hasEnd
        x: Math.round(previewBox.px2) - 6; y: Math.round(previewBox.py2) - 6
        width: 12; height: 12; radius: 6
        color: "transparent"; border.width: 2; border.color: surface.accent
      }
    }
    Item {
      id: copy
      anchors.left: previewBox.visible ? previewBox.right : light.right; anchors.leftMargin: light.showMoth ? 19 : 10; anchors.right: actions.left; anchors.rightMargin: surface.compact ? 5 : 12
      anchors.verticalCenter: parent.verticalCenter
      readonly property int gap: surface.compact || detail.lineCount > 1 ? 2 : 5
      height: heading.height + detail.height + gap
      Rectangle {
        id: track
        objectName: "progress"
        visible: surface.practising && copy.width >= 280 && surface.snapshot.progress > 0
        anchors.verticalCenter: heading.verticalCenter
        width: copy.width >= 350 ? 102 : 66; height: 4; radius: 2; color: "#151417"
        Repeater {
          model: Math.floor(track.width / 6) + 1
          Item {
            id: tick
            required property int index
            x: index * 6; width: 1; height: 4
            Rectangle { width: 1; height: tick.index % 3 ? 2 : 4; y: -height-1; color: "#84796b" }
            Rectangle { width: 1; height: tick.index % 3 ? 2 : 4; y: 5; color: "#84796b" }
          }
        }
        Rectangle {
          width: parent.width * (surface.snapshot.progress || 0); height: 4; radius: 2
          color: surface.amber
          Behavior on width { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
        }
      }
      Text {
        id: heading
        objectName: "title"
        x: track.visible ? track.width+13 : 0
        y: surface.guiding ? detail.height+copy.gap : 0
        width: parent.width-x; color: surface.complete ? "#b4dec0" : surface.guiding ? surface.muted : surface.paper
        font.pixelSize: surface.compact ? 12 : surface.guiding ? 13 : 16; font.weight: surface.guiding ? Font.Medium : Font.DemiBold
        textFormat: Text.PlainText; elide: Text.ElideRight
        text: surface.review ? surface.review.title : surface.complete ? "Lesson complete · Text verified"
              : surface.compact && surface.reroute ? surface.snapshot.status.replace("Coach · ", "") : (surface.snapshot.status || "idle")
      }
      TextMetrics {
        id: measure
        font.pixelSize: surface.compact ? 14 : surface.snapshot.explaining ? 16 : 18
        font.weight: Font.DemiBold
        text: surface.guiding ? detail.text : ""
      }
      Text {
        id: detail
        objectName: "detail"
        // A long reason must fit above the capture boundary, even on a narrow display.
        readonly property bool threeLines: surface.guiding && measure.advanceWidth > width * 1.85
        y: surface.guiding ? 0 : heading.height+copy.gap
        width: parent.width; color: surface.guiding ? surface.paper : surface.muted
        font.pixelSize: threeLines ? 12 : surface.guiding ? measure.font.pixelSize : surface.compact ? 12 : 13
        font.weight: surface.guiding ? Font.DemiBold : Font.Normal
        wrapMode: surface.guiding || surface.review ? Text.Wrap : Text.NoWrap
        maximumLineCount: threeLines ? 3 : surface.review && surface.compact ? 3 : surface.guiding || surface.review ? 2 : 1
        textFormat: Text.PlainText; elide: Text.ElideRight
        text: surface.complete ? (surface.speech || "You did it.")
              : surface.preview && !previewBox.visible ? "Wider display needed"
              : surface.preview && previewImg.status === Image.Error ? "Preview failed. Stop and retry."
              : surface.review ? surface.review.detail : (surface.snapshot.task || "Waymoth")
      }
    }
    Row {
      id: actions
      anchors.right: parent.right; anchors.rightMargin: surface.compact ? 7 : 13; anchors.verticalCenter: parent.verticalCenter; spacing: surface.compact ? 2 : 6
      Action {
        objectName: "back"
        visible: !!surface.review && surface.review.reroute === true && !surface.compact
        title: "Back"
        onActivated: surface.command({cmd:"pause"})
      }
      Action {
        id: decision
        objectName: "decision"
        visible: !!surface.review
        property string nonce: surface.review ? surface.review.nonce : ""
        onNonceChanged: debounce.restart()
        Timer { id: debounce; interval: 300 }
        enabled: !debounce.running && !heading.truncated && !detail.truncated && copy.height <= bar.height-4 && !!nonce
                 && (!surface.preview || (previewBox.visible && previewImg.status === Image.Ready))
        title: ({pick:"Pick",share:"Share",allow:"Allow once",mic:"Record"})[surface.review ? surface.review.choice : ""] || "Review"
        fill: surface.amber; foreground: surface.ink
        onActivated: if (surface.review) surface.command({cmd:"control", choice:surface.review.choice, nonce:nonce})
      }
      Action {
        objectName: "reroute"
        visible: surface.reroute && !surface.snapshot.explaining
        title: surface.compact ? "Stuck?" : "Another way"
        fill: "#4c3d30"; foreground: surface.amber
        onActivated: surface.command({cmd:"prompt", text:"Find another way"})
      }
      Action {
        objectName: "why"
        visible: surface.coached
        width: surface.compact ? 47 : 62
        title: surface.snapshot.explaining ? "Hint" : "Why?"
        fill: "#39373a"; foreground: surface.paper
        onActivated: surface.command({cmd:surface.snapshot.explaining ? "repeat" : "why"})
      }
      Action {
        objectName: "pause"
        visible: surface.review ? surface.review.choice === "allow" && surface.width >= 540
                 : !surface.snapshot.listening && (surface.snapshot.practising === true
                    || ["observing","thinking","waiting for app","acting","paused"].includes(surface.snapshot.status))
        pauseIcon: !surface.paused && surface.practising
        title: surface.paused ? "Continue" : "Pause"
        onActivated: surface.command({cmd:surface.paused ? "resume" : "pause"})
      }
      Action {
        objectName: "mic"
        visible: !surface.review && ((surface.coached && surface.width >= 660)
                 || (surface.width >= 470 && ["observing","thinking","waiting for app","paused","listening"].includes(surface.snapshot.status)))
        micIcon: !surface.snapshot.listening
        title: surface.snapshot.listening ? "Cancel mic" : "Mic"
        onActivated: surface.command({cmd:"listen", action:"toggle", send:true})
      }
      Action {
        objectName: "stop"
        title: "Stop"; urgent: true; fill: "#982838"; foreground: "#fff8f1"
        onActivated: surface.command({cmd:"stop"})
      }
    }
  }
}
