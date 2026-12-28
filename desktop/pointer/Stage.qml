// What Void shows: the orb beside the cursor, a panel that opens out of it to type and to read, and a frame around
// what it points at. shell.qml puts this on the screen and passes on what core/pointer.py says.
import QtQuick

Item {
    id: root

    signal send(var data)
    property string mode: "hidden"      // hidden, listening, typing, thinking, answer
    property string heard: ""
    property string text: ""
    property string note: ""
    property bool problem: false
    property real level: 0
    property bool speaking: false
    property bool homed: false          // whether the cursor's place is known
    property real homeX: 0
    property real homeY: 0
    property real mouseX: 0             // for the eyes; Void itself moves only with home
    property real mouseY: 0
    property bool pointing: false
    property var spot: ({x: 0, y: 0, w: 0, h: 0, label: ""})
    property bool placing: false
    property bool shuttered: false      // only where it can't step aside
    property bool held: false           // stays put while the screen is photographed
    property bool aside: false          // on the other side of the cursor, so the place it covered can be photographed
    property int asked: 0
    readonly property bool shown: mode !== "hidden" || body.opacity > 0
    readonly property alias panel: panel
    readonly property alias orb: ball
    readonly property alias grip: grip

    // Automata's own look, as the user set it (static/theme.js has the same defaults).
    property var look: ({})
    readonly property bool light: look.theme === "system" ? Application.styleHints.colorScheme !== Qt.Dark : look.theme !== "dark"
    readonly property color paper: look.bg || (light ? "#e4e1d5" : "#161714")
    readonly property color ink: look.text || (light ? "#302f2a" : "#e8e5d9")
    readonly property color second: look.second || (light ? "#844634" : "#e7b0a4")
    readonly property color sheet: light ? mix(paper, "#ffffff", .42) : mix(paper, "#ffffff", .06)
    readonly property color faint: mix(ink, sheet, .42)
    readonly property bool calm: look.motion === "reduce"
    readonly property string font: look.font || grotesk.name || "sans-serif"
    function mix(a, b, t) { a = Qt.color(a); b = Qt.color(b); return Qt.rgba(a.r + (b.r - a.r) * t, a.g + (b.g - a.g) * t, a.b + (b.b - a.b) * t, 1) }
    FontLoader { id: grotesk; source: root.look.fonts ? root.look.fonts + "/space-grotesk-400.ttf" : "" }

    function take(d) {
        if (d.do === "state") {
            placing = !shown  // appear by the cursor instead of flying there
            if (d.x !== undefined) { homeX = mouseX = d.x; homeY = mouseY = d.y; homed = true }
            else if (d.screen !== undefined) homed = false
            if (d.state === "listening" || d.state === "typing") { heard = ""; text = ""; pointing = false; level = 0 }
            if (d.state === "typing") { field.text = ""; note = d.note || "" }
            if (d.state === "thinking") { text = ""; pointing = false }
            if (d.state === "hidden") pointing = false
            if (d.state !== "answer") speaking = false
            if (d.state !== "thinking") resume()
            if (d.state !== "hidden") problem = false
            mode = d.state
            placing = false
            if (mode === "typing") field.forceActiveFocus()
        } else if (d.do === "theme") look = d
        else if (d.do === "cursor") { mouseX = d.x; mouseY = d.y; ball.notice(); if (!held) { homeX = d.x; homeY = d.y; homed = true } }
        else if (d.do === "look") { mouseX = d.x; mouseY = d.y; ball.notice() }
        else if (d.do === "heard") { heard = d.text; level = d.level }
        else if (d.do === "say") speaking = d.on
        else if (d.do === "text") { text = d.text; problem = !!d.problem; ball.told(18, .3) }
        else if (d.do === "point") { spot = d; pointing = true; ring.pulse(); ball.ripple(0, 0, 26) }
        // The photograph, in three steps: stand still, step aside, go on.
        else if (d.do === "hold") { held = true; aside = false; asked = d.id; settle.wait() }
        else if (d.do === "aside") { aside = true; asked = d.id; settle.wait() }
        else if (d.do === "resume") { resume(); ball.ripple(0, 0, 34) }
        else if (d.do === "shutter") { shuttered = d.closed; asked = d.id || 0; if (d.closed) settle.wait() }
    }
    function resume() { held = aside = shuttered = false; settle.stop() }

    // Answers once it stands where it should and a frame of that has been drawn.
    Timer {
        id: settle
        property int quiet: 0
        interval: 16; repeat: true
        function wait() { quiet = 0; restart() }
        onTriggered: {
            quiet = root.shuttered || !ball.loose && !panel.moving && !(slideX.running || slideY.running) ? quiet + 1 : 0
            if (quiet < 3) return
            stop()
            // Whole units, so its place in the picture is exact.
            const left = Math.max(0, Math.floor(ball.x)), top = Math.max(0, Math.floor(ball.y))
            root.send({hidden: root.shuttered, still: root.asked, x: left, y: top, w: Math.min(root.width, Math.ceil(ball.x + ball.width)) - left, h: Math.min(root.height, Math.ceil(ball.y + ball.height)) - top})
        }
    }

    // A click beside the box closes it, like any menu.
    MouseArea { anchors.fill: parent; enabled: root.mode === "typing"; onClicked: root.send({close: true}) }

    Item {
        id: body
        anchors.fill: parent
        opacity: root.mode !== "hidden" && !root.shuttered ? 1 : 0
        Behavior on opacity { enabled: !root.shuttered && !root.calm; NumberAnimation { duration: 170; easing.type: Easing.OutCubic } }

        // Where it rests: by the cursor, or at the bottom when the desktop doesn't say where that is.
        readonly property real restX: Math.min(width - 48, root.homed ? root.homeX + 54 : width / 2)
        readonly property real restY: Math.max(40, Math.min(height - 40, root.homed ? root.homeY + 34 : height - 130))
        readonly property real step: ball.width + 8
        readonly property real sideX: restX - step > 40 ? restX - step : restX + step
        readonly property real aimX: root.spot.x + root.spot.w / 2
        readonly property real aimY: root.spot.y + root.spot.h
        // Below what it points at, or above it near the bottom edge.
        readonly property bool under: aimY + 84 < height

        // Two lines, light and dark, so it shows on any background.
        Rectangle {
            id: ring
            function pulse() { swell.restart() }
            visible: root.pointing
            x: root.spot.x - 6; y: root.spot.y - 5
            width: root.spot.w + 12; height: root.spot.h + 10
            radius: Math.min(9, height / 2)
            color: Qt.alpha("#f2673a", .1)
            border { color: "#24231f"; width: 1.5 }
            Rectangle { anchors { fill: parent; margins: -1.5 } color: "transparent"; radius: parent.radius + 1.5; border { color: "#fbf9f0"; width: 1.5 } }
            SequentialAnimation {
                id: swell
                PropertyAction { target: ring; property: "opacity"; value: 0 }
                PauseAnimation { duration: root.calm ? 0 : 260 }
                ParallelAnimation {
                    NumberAnimation { target: ring; property: "opacity"; to: 1; duration: 200 }
                    NumberAnimation { target: ring; property: "scale"; from: root.calm ? 1 : 1.08; to: 1; duration: 320; easing.type: Easing.OutCubic }
                }
            }
        }

        Rectangle {
            id: panel
            readonly property bool open: root.mode === "typing" || root.mode === "listening" || root.mode === "answer" && root.text !== ""
            readonly property real cx: ball.x + ball.width / 2
            readonly property real cy: ball.y + ball.height / 2
            readonly property real side: 38          // from its edge to the orb's middle
            readonly property real start: 78         // where the words begin
            readonly property real fullWidth: root.mode === "typing" ? 480 : start + 22 + Math.min(350, Math.max(root.mode === "listening" ? 90 : 0, Math.ceil(probe.implicitWidth) + 1))
            readonly property real fullHeight: Math.max(60, (root.mode === "typing" ? Math.min(field.implicitHeight, 126) : words.implicitHeight) + 32)
            readonly property bool flipped: cx - side + fullWidth > root.width - 12 && cx + side - fullWidth > 12
            readonly property bool upward: cy - 30 + fullHeight > root.height - 12
            readonly property bool moving: grow.running || rise.running || opacity > 0 && !open
            width: open ? fullWidth : side * 2
            height: open ? fullHeight : 60
            x: flipped ? cx + side - width : cx - side
            y: upward ? cy + 30 - height : cy - 30
            visible: opacity > 0
            opacity: open ? 1 : 0
            radius: 18
            color: root.sheet
            border { color: Qt.alpha(root.ink, root.problem ? .38 : .13); width: 1 }
            Behavior on opacity { enabled: !root.calm; NumberAnimation { duration: panel.open ? 130 : 90; easing.type: Easing.OutCubic } }
            Behavior on width { enabled: !root.calm; NumberAnimation { id: grow; duration: panel.open ? 230 : 110; easing.type: Easing.OutCubic } }
            Behavior on height { enabled: !root.calm; NumberAnimation { id: rise; duration: panel.open ? 180 : 110; easing.type: Easing.OutCubic } }

            // A soft shadow: thin layers, wider and wider.
            Repeater {
                model: 9
                Rectangle {
                    required property int index
                    z: -1
                    x: -index * 2.5; y: 5 - index * 2.5
                    width: panel.width + index * 5; height: panel.height + index * 5
                    radius: panel.radius + index * 2.5
                    color: Qt.alpha("#000000", root.light ? .016 : .05)
                }
            }
            Rectangle { anchors.fill: parent; anchors.margins: 1; radius: parent.radius - 1; color: root.sheet }

            Item {
                anchors { fill: parent; leftMargin: panel.flipped ? 22 : panel.start; rightMargin: panel.flipped ? panel.start : root.mode === "typing" ? 14 : 22 }
                clip: true

                Text { id: probe; visible: false; text: words.text; textFormat: Text.PlainText; font: words.font }
                Text {
                    id: words
                    visible: root.mode !== "typing"
                    y: 16
                    width: panel.fullWidth - panel.start - 22
                    height: Math.max(implicitHeight, 28)
                    verticalAlignment: Text.AlignVCenter
                    textFormat: Text.PlainText
                    text: root.mode === "listening" ? (root.heard || "Listening…") : root.text
                    color: root.problem ? root.second : root.mode === "listening" && !root.heard ? root.faint : root.ink
                    wrapMode: Text.Wrap
                    font { family: root.font; pixelSize: 15 }
                    lineHeight: 1.3
                }

                Flickable {
                    id: view
                    visible: root.mode === "typing"
                    y: 16; width: parent.width - 42
                    height: panel.fullHeight - 32
                    contentHeight: field.height
                    interactive: false
                    clip: true
                    TextEdit {
                        id: field
                        width: view.width
                        height: Math.max(implicitHeight, 28)
                        verticalAlignment: TextEdit.AlignVCenter
                        color: root.ink
                        selectionColor: Qt.alpha(root.ink, .22)
                        selectedTextColor: root.ink
                        textFormat: TextEdit.PlainText
                        wrapMode: TextEdit.Wrap
                        font { family: root.font; pixelSize: 16 }
                        cursorDelegate: Rectangle {
                            id: caret
                            width: 2; radius: 1
                            color: root.ink
                            SequentialAnimation on opacity {
                                running: field.activeFocus && !root.calm
                                loops: Animation.Infinite
                                PauseAnimation { duration: 480 }
                                NumberAnimation { to: 0; duration: 140 }
                                PauseAnimation { duration: 300 }
                                NumberAnimation { to: 1; duration: 140 }
                            }
                        }
                        onTextChanged: { if (length > 2000) remove(2000, length); if (length) ball.told(30, .07) }
                        onCursorRectangleChanged: {
                            const r = cursorRectangle
                            if (r.y < view.contentY) view.contentY = r.y
                            else if (r.y + r.height > view.contentY + view.height) view.contentY = r.y + r.height - view.height
                        }
                        Keys.onEscapePressed: root.send({close: true})
                        Keys.onPressed: event => {
                            if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && !(event.modifiers & Qt.ShiftModifier)) {
                                event.accepted = true
                                root.submit()
                            }
                        }
                        Text {
                            visible: !field.text
                            height: parent.height
                            verticalAlignment: Text.AlignVCenter
                            text: root.note || "Ask about your screen"
                            color: root.faint
                            font: field.font
                        }
                    }
                }
                Rectangle {
                    id: go
                    readonly property bool ready: field.text.trim() !== ""
                    visible: root.mode === "typing"
                    anchors { right: parent.right; bottom: parent.bottom; bottomMargin: 14 }
                    width: 32; height: 32; radius: 16
                    color: ready ? root.ink : Qt.alpha(root.ink, .09)
                    scale: press.pressed ? .92 : 1
                    Behavior on color { ColorAnimation { duration: 140 } }
                    Behavior on scale { NumberAnimation { duration: 90 } }
                    Repeater {  // an arrow up, from three strokes
                        model: [[15, 10, 2, 13, 0], [11.9, 9.2, 2, 8.4, 45], [18.1, 9.2, 2, 8.4, -45]]
                        Rectangle {
                            required property var modelData
                            x: modelData[0]; y: modelData[1]; width: modelData[2]; height: modelData[3]; rotation: modelData[4]
                            radius: 1; antialiasing: true
                            color: go.ready ? root.sheet : root.faint
                        }
                    }
                    MouseArea { id: press; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.submit() }
                }
            }
        }

        // The only part that takes a click while it answers. Everything around it still belongs to the app below.
        Item {
            id: grip
            x: panel.cx - width / 2; y: panel.cy - height / 2; z: 1
            width: 58; height: 38
            MouseArea {
                anchors.fill: parent
                enabled: root.mode === "typing" || root.mode === "answer"
                onClicked: mouse => { ball.wink(); ball.ripple((mouse.x - width / 2) / ball.scale, (mouse.y - height / 2) / ball.scale, 62) }
            }
        }

        Orb {
            id: ball
            // Something came from the side of the words.
            property real toldAt: -9
            function told(strength, gap) {
                if (clock >= toldAt && clock - toldAt < gap) return
                toldAt = clock
                ripple(panel.flipped ? -62 : 62, 0, strength)
            }
            near: root.homed
            nearX: (root.mouseX - x - width / 2) / scale
            nearY: (root.mouseY - y - height / 2) / scale
            steady: root.held
            readonly property real small: .56        // inside the panel
            mode: root.mode
            level: root.level
            speaking: root.speaking
            light: root.light
            problem: root.problem
            still: !root.shown
            calm: root.calm
            scale: panel.open ? small : 1
            // Looks at what it points at, or towards the words beside it.
            lookX: root.pointing ? Math.max(-1, Math.min(1, (body.aimX - x - width / 2) / 60)) : panel.open ? (panel.flipped ? -.6 : .6) : 0
            lookY: root.pointing ? (body.under ? -1 : 1) : 0
            x: (root.pointing ? Math.max(48, Math.min(body.width - 48, body.aimX)) : root.aside ? body.sideX : body.restX) - width / 2
            y: (root.pointing ? (body.under ? body.aimY + 44 : root.spot.y - 44) : body.restY) - height / 2
            Behavior on scale { enabled: !root.calm && !root.placing; NumberAnimation { duration: panel.open ? 230 : 120; easing.type: Easing.OutCubic } }
            // Keeps its speed when the goal moves, so following the cursor is one smooth motion.
            Behavior on x { enabled: !root.calm && !root.placing; SmoothedAnimation { id: slideX; velocity: -1; duration: root.pointing ? 460 : 150 } }
            Behavior on y { enabled: !root.calm && !root.placing; SmoothedAnimation { id: slideY; velocity: -1; duration: root.pointing ? 460 : 150 } }
        }
    }

    function submit() { if (field.text.trim()) send({ask: field.text}) }
}
