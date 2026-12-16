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
  readonly property color accent: "#9ab9ff"
  readonly property color amber: "#ffd595"
  readonly property color ink: "#191e2c"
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
    property color fill: "#303951"
    property color foreground: "#e5edff"
    property bool urgent: false
    signal activated()
    width: Math.max(56, caption.implicitWidth + 22); height: 36; radius: 10
    anchors.verticalCenter: parent.verticalCenter
    color: area.containsMouse ? Qt.lighter(fill, 1.15) : fill
    opacity: enabled ? 1 : 0.55
    Accessible.name: title
    Accessible.role: Accessible.Button
    Text {
      id: caption
      anchors.centerIn: parent
      textFormat: Text.PlainText; text: button.title; color: button.foreground
      font.pixelSize: 14; font.weight: Font.DemiBold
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
      readonly property real ring: Number(info.r || 36)
      x: arrow ? info.x1 : (label ? Math.max(4, Math.min(surface.width - width - 4, info.x+10)) : info.x - (circle ? ring : 3))
      y: arrow ? info.y1 : (label ? Math.max(78, Math.min(surface.height - height - 4, info.y-height-10)) : info.y - (circle ? ring : 3))
      width: circle ? 2*ring : (label ? labelText.width+22 : Number(info.w || 0)+6)
      height: circle ? 2*ring : (label ? labelText.height+14 : Number(info.h || 0)+6)
      scale: 1
      Component.onCompleted: if (!arrow) entrance.start()
      NumberAnimation { id: entrance; target: mark; property: "scale"; from: 1.16; to: 1; duration: 260; easing.type: Easing.OutExpo }
      Rectangle {
        visible: !mark.arrow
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
        visible: mark.arrow
        width: mark.arrow ? Math.hypot(mark.info.x2-mark.info.x1, mark.info.y2-mark.info.y1) : 0
        height: 4; y: -2
        rotation: mark.arrow ? Math.atan2(mark.info.y2-mark.info.y1, mark.info.x2-mark.info.x1)*180/Math.PI : 0
        transformOrigin: Item.Left
        Rectangle { anchors.fill: parent; radius: 2; color: mark.info.color || surface.amber }
        Repeater {
          model: [-28,28]
          Rectangle {
            required property int modelData
            width: 17; height: 4; radius: 2; anchors.right: parent.right
            color: mark.info.color || surface.amber; transformOrigin: Item.Right; rotation: modelData
          }
        }
      }
    }
  }

  Rectangle {
    id: bubble
    objectName: "bubble"
    visible: surface.speech.length > 0 && !surface.review
    color: "#f2191e2c"; radius: 14; border.color: "#556989bd"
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
    anchors.top: parent.top; anchors.topMargin: 8; anchors.horizontalCenter: parent.horizontalCenter
    width: Math.min(surface.width-12, surface.review ? 1080 : Math.max(360, detail.implicitWidth+actions.width+60))
    height: surface.review ? (previewBox.visible ? 68 : 62) : 52; radius: 16
    color: surface.ink; border.color: surface.review ? "#ab895e" : "#465376"
    Rectangle {
      id: light
      x: 15; anchors.verticalCenter: parent.verticalCenter
      width: 8; height: 8; radius: 4
      color: surface.snapshot.listening ? "#ff899e" : (surface.review || surface.paused ? surface.amber : surface.accent)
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
    Column {
      anchors.left: previewBox.visible ? previewBox.right : light.right; anchors.leftMargin: 10; anchors.right: actions.left; anchors.rightMargin: 10
      anchors.verticalCenter: parent.verticalCenter; spacing: 2
      Text {
        id: heading
        objectName: "title"
        width: parent.width; color: "#f3f6ff"; font.pixelSize: 14; font.weight: Font.DemiBold
        textFormat: Text.PlainText; elide: Text.ElideRight
        text: surface.review ? surface.review.title : (surface.snapshot.status || "idle")
      }
      Text {
        id: detail
        objectName: "detail"
        width: parent.width; color: "#bfcee9"; font.pixelSize: 13
        textFormat: Text.PlainText; elide: Text.ElideRight
        text: surface.review ? surface.review.detail : (surface.snapshot.task || "Waymoth")
      }
    }
    Row {
      id: actions
      anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; spacing: 6
      Action {
        id: decision
        objectName: "decision"
        visible: !!surface.review
        property string nonce: surface.review ? surface.review.nonce : ""
        onNonceChanged: debounce.restart()
        Timer { id: debounce; interval: 300 }
        enabled: !debounce.running && !heading.truncated && !detail.truncated && !!nonce && (!previewBox.visible || previewImg.status === Image.Ready)
        title: ({pick:"Pick",share:"Share",allow:"Allow once",mic:"Record"})[surface.review ? surface.review.choice : ""] || "Review"
        fill: surface.amber; foreground: surface.ink
        onActivated: if (surface.review) surface.command({cmd:"control", choice:surface.review.choice, nonce:nonce})
      }
      Action {
        objectName: "pause"
        visible: surface.review ? surface.review.choice === "allow" && surface.width >= 540 : !surface.snapshot.listening && ["observing","thinking","waiting for app","acting","paused"].includes(surface.snapshot.status)
        title: surface.paused ? "Continue" : "Pause"
        onActivated: surface.command({cmd:surface.paused ? "resume" : "pause"})
      }
      Action {
        visible: !surface.review && surface.width >= 470 && ["observing","thinking","waiting for app","paused","listening"].includes(surface.snapshot.status)
        title: surface.snapshot.listening ? "Cancel mic" : "Mic"
        onActivated: surface.command({cmd:"listen", action:"toggle", send:true})
      }
      Action {
        objectName: "stop"
        title: "Stop"; urgent: true; fill: "#85344b"; foreground: "#fff4f5"
        onActivated: surface.command({cmd:"stop"})
      }
    }
  }
}
