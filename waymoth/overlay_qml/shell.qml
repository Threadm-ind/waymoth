pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

ShellRoot {
  id: root
  property var snapshot: ({})
  FileView {
    id: stateFile
    path: Quickshell.env("WAYMOTH_OVERLAY_PATH")
    watchChanges: true
    printErrors: false
    onFileChanged: reload()
    onTextChanged: {
      try { root.snapshot = JSON.parse(text()) }
      catch (e) { root.snapshot = {} }
    }
    Component.onCompleted: reload()
  }

  // A separate short-lived connection per press. Stop never queues behind input.
  Component {
    id: request
    Socket {
      required property string message
      path: Quickshell.env("WAYMOTH_SOCKET")
      onConnectionStateChanged: {
        if (connected) { write(message + "\n"); flush() }
        else destroy()
      }
      onError: destroy()
      Component.onCompleted: connected = true
    }
  }

  Variants {
    model: Quickshell.screens
    delegate: PanelWindow {
      id: panel
      required property var modelData
      screen: modelData
      visible: root.snapshot.visible === true && (!root.snapshot.output || root.snapshot.output === panel.modelData.name)
      color: "transparent"
      exclusionMode: ExclusionMode.Ignore
      WlrLayershell.layer: WlrLayer.Overlay
      WlrLayershell.namespace: "waymoth-overlay"
      WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
      anchors { top: true; bottom: true; left: true; right: true }
      mask: Region { item: surface.controls }
      Surface {
        id: surface
        anchors.fill: parent
        snapshot: root.snapshot
        onCommand: message => request.createObject(root, {message: JSON.stringify(message)})
      }
    }
  }
}
