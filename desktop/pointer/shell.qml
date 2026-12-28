//@ pragma Env QT_QUICK_BACKEND=software
// Drawn by the processor: a local model can fill the graphics card, and then a window that needs it stays invisible.
// Void's window on the desktop. Clicks pass through it, except on Void itself and while there is a question to type.
// core/pointer.py starts it and tells it what to show, one JSON object per line over a private socket.
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

ShellRoot {
    id: root
    property string screenName: ""
    settings.watchFiles: false      // its socket works once, so a reload would cut it off

    function send(data) { link.write(JSON.stringify(data) + "\n"); link.flush() }

    Socket {
        id: link
        path: Quickshell.env("AUTOMATA_POINTER")
        connected: true
        parser: SplitParser {
            onRead: line => {
                let d
                try { d = JSON.parse(line) } catch (e) { return }
                if (d.do === "state" && d.screen !== undefined) root.screenName = d.screen
                stage.take(d)
            }
        }
        onConnectionStateChanged: connected ? root.send({ready: true}) : Qt.quit()
    }

    PanelWindow {
        screen: Quickshell.screens.find(s => s.name === root.screenName) || Quickshell.screens[0]
        visible: stage.shown
        color: "transparent"
        exclusionMode: ExclusionMode.Ignore
        anchors { left: true; right: true; top: true; bottom: true }
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.namespace: "automata-pointer"
        WlrLayershell.keyboardFocus: stage.mode === "typing" ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
        mask: Region { item: stage.mode === "typing" ? stage : stage.mode === "answer" ? stage.grip : null }

        Stage {
            id: stage
            anchors.fill: parent
            onSend: data => root.send(data)
        }
    }
}
