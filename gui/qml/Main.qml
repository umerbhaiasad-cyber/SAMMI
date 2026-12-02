import QtQuick
import QtQuick.Window
import QtQuick.Shapes

// SAMMI desktop window -- the APPROVED M11 mockup (Concept B "Reactor" with Concept A's conversation section), built
// on its 1440 x 900 artboard and scaled uniformly to the window (like the mockup's own fit()). Every position and size
// below is taken from M11_GUI_MOCKUP_APPROVED.html. The backend object `sammi` (sammi_gui.py) is the GUI bridge.
Window {
    id: win
    title: "SAMMI"
    color: Theme.voidColor
    minimumWidth: 960
    minimumHeight: 600
    visible: false

    readonly property real s: Math.min(width / 1440, height / 900)
    readonly property bool live: visible && visibility !== Window.Minimized && visibility !== Window.Hidden
    property var view: sammi.view
    property string page: "core"
    property var openRequest: null
    property var messages: []
    property var events: []
    property var decisions: []

    onClosing: function (close) { close.accepted = false; sammi.hideWindow() }

    Binding { target: Theme; property: "reducedMotion"; value: sammi.reducedMotion }
    Binding {
        target: Theme; property: "scTarget"
        value: ({listening: "#3BE3FF", speaking: "#78F6FF", working: "#B491FF", muted: "#808CA8", recovering: "#FFBE5C"})[win.view.visual] || "#3BE3FF"
    }

    Connections {
        target: sammi
        function onMessageAdded(m) {
            conversation.addMessage(m)
            var l = win.messages.slice(); l.push(m); if (l.length > 500) l.shift(); win.messages = l
        }
        function onActivityAdded(e) { var l = win.events.slice(); l.push(e); if (l.length > 300) l.shift(); win.events = l }
        function onDecisionAdded(d) { var l = win.decisions.slice(); l.push(d); if (l.length > 50) l.shift(); win.decisions = l }
        function onRequestOpened(r) {
            if (r.card === "command") return
            win.openRequest = r
            win.page = "core"
        }
        function onRequestClosed(id) { if (win.openRequest && win.openRequest.id === id) win.openRequest = null }
        function onShowPage(p) { win.page = p }
        function onFocusInput() { win.page = "core"; conversation.field.forceActiveFocus() }
    }

    // the window background (also behind the letterbox when the window is not 16:10)
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: "#030611" }
            GradientStop { position: 1; color: "#02040A" }
        }
    }

    Item {
        id: art
        width: 1440
        height: 900
        scale: win.s
        transformOrigin: Item.TopLeft
        x: (win.width - 1440 * win.s) / 2
        y: (win.height - 900 * win.s) / 2

        // ---- atmosphere (.bg, .stars, .grain) ----------------------------------------------------------------------
        component Glow: Shape {
            id: glow
            property real cx; property real cy; property real rx; property real ry
            property color color; property real stop: 0.7
            x: cx - rx; y: cy - ry; width: rx * 2; height: ry * 2
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: "transparent"
                fillGradient: RadialGradient {
                    centerX: glow.rx; centerY: glow.ry; centerRadius: glow.rx
                    focalX: glow.rx; focalY: glow.ry
                    GradientStop { position: 0; color: glow.color }
                    GradientStop { position: glow.stop; color: "transparent" }
                    GradientStop { position: 1; color: "transparent" }
                }
                PathRectangle { x: 0; y: 0; width: glow.rx * 2; height: glow.rx * 2 }
            }
            transform: Scale { yScale: glow.ry / glow.rx; origin.y: 0 }
        }
        Glow { cx: 1440 * 0.48; cy: 900 * 0.44; rx: 700; ry: 520 * (700 / 700); color: Theme.a(Theme.sc, 0.14) }
        Glow { cx: 1440; cy: 900; rx: 900; ry: 600; color: Qt.rgba(155 / 255, 107 / 255, 1, 0.12) }
        Repeater {
            model: [[8, 14, 1, "#fff"], [23, 71, 1, "#cfe"], [37, 22, 1.4, "#fff"], [52, 88, 1, "#dff"], [64, 9, 1, "#fff"], [79, 63, 1.2, "#eef"],
                    [91, 31, 1, "#fff"], [14, 46, 1, "#bdf"], [72, 41, 1, "#fff"], [45, 55, 1.3, "#fff"], [96, 84, 1, "#cdf"], [4, 92, 1, "#fff"]]
            Rectangle {
                x: 1440 * modelData[0] / 100 - width / 2
                y: 900 * modelData[1] / 100 - height / 2
                width: modelData[2]; height: modelData[2]; radius: modelData[2] / 2
                color: modelData[3]
                opacity: 0.55
            }
        }
        Image {
            anchors.fill: parent
            source: "image://sammi/grain"
            fillMode: Image.Tile
            opacity: 0.05
            smooth: false
        }

        Floor { x: 376; y: 560; s: win.s; running: win.live && win.page === "core" }

        // ---- top bar (.b-top) ----------------------------------------------------------------------------------------
        Item {
            id: top
            width: 1440
            height: 64
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.line }
            PlainText {
                x: 28
                anchors.verticalCenter: parent.verticalCenter
                text: "SAMMI"
                font.family: Theme.fMark
                font.pixelSize: 15
                font.letterSpacing: 15 * 0.42
            }
            Row {
                x: 28 + 112 + 36
                anchors.verticalCenter: parent.verticalCenter
                spacing: 4
                Repeater {
                    model: [["core", "Core"], ["activity", "Activity"], ["approvals", "Approvals"], ["settings", "Settings"]]
                    Item {
                        readonly property bool on: win.page === modelData[0]
                        width: navText.implicitWidth + 28
                        height: navText.implicitHeight + 16
                        Rectangle {
                            anchors.fill: parent
                            radius: 8
                            color: parent.on ? Qt.rgba(59 / 255, 227 / 255, 1, 0.08) : (navMouse.containsMouse ? Qt.rgba(1, 1, 1, 0.03) : "transparent")
                        }
                        Rectangle { visible: parent.on; anchors.bottom: parent.bottom; width: parent.width; height: 2; color: Theme.cyan; radius: 1 }
                        PlainText {
                            id: navText
                            anchors.centerIn: parent
                            text: modelData[1].toUpperCase()
                            font.family: Theme.fHud
                            font.pixelSize: 13
                            font.letterSpacing: 13 * 0.12
                            color: parent.on ? Theme.ink : Theme.mute
                        }
                        Rectangle {   // badge: a question is waiting
                            visible: modelData[0] === "approvals" && win.openRequest !== null
                            width: 7; height: 7; radius: 3.5; color: Theme.amber
                            anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 4
                        }
                        MouseArea {
                            id: navMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: win.page = modelData[0]
                        }
                        Accessible.role: Accessible.PageTab
                        Accessible.name: modelData[1]
                        Accessible.onPressAction: win.page = modelData[0]
                    }
                }
            }
            // Dexter plan Phase H (2026-11-27): status chips + the Voice / Chat mode switch (left of the clock)
            Row {
                id: chipRow
                anchors.right: modeSwitch.left
                anchors.rightMargin: 16
                anchors.verticalCenter: parent.verticalCenter
                spacing: 6
                Repeater {
                    model: sammi.chips
                    Rectangle {
                        width: chipText.implicitWidth + 28
                        height: 22
                        radius: 11
                        color: "transparent"
                        border.width: 1
                        border.color: modelData.good ? Qt.rgba(92 / 255, 242 / 255, 181 / 255, 0.45) : Theme.line2
                        Rectangle {
                            x: 9; anchors.verticalCenter: parent.verticalCenter
                            width: 6; height: 6; radius: 3
                            color: modelData.good ? Theme.ok : Theme.mute
                        }
                        PlainText {
                            id: chipText
                            x: 19; anchors.verticalCenter: parent.verticalCenter
                            text: modelData.name.toUpperCase()
                            font.family: Theme.fHud
                            font.pixelSize: 10
                            font.letterSpacing: 1
                            color: modelData.good ? Theme.ink2 : Theme.mute
                        }
                        MouseArea { id: chipMouse; anchors.fill: parent; hoverEnabled: true }
                        Rectangle {   // the value, on hover
                            visible: chipMouse.containsMouse
                            y: parent.height + 6; x: (parent.width - width) / 2
                            width: tipText.implicitWidth + 16; height: 22; radius: 6
                            color: "#060D22"; border.width: 1; border.color: Theme.line2
                            z: 10
                            PlainText { id: tipText; anchors.centerIn: parent; text: modelData.value; font.pixelSize: 11; color: Theme.ink }
                        }
                        Accessible.role: Accessible.StaticText
                        Accessible.name: modelData.name + ": " + modelData.value
                    }
                }
            }
            Row {
                id: modeSwitch
                anchors.right: clock.left
                anchors.rightMargin: 18
                anchors.verticalCenter: parent.verticalCenter
                spacing: 0
                Repeater {
                    model: [["voice", "Voice"], ["chat", "Chat"]]
                    Rectangle {
                        readonly property bool on: (modelData[0] === "chat") === sammi.chatMode
                        width: modeText.implicitWidth + 22
                        height: 26
                        radius: 13
                        color: on ? Qt.rgba(59 / 255, 227 / 255, 1, 0.14) : "transparent"
                        border.width: 1
                        border.color: on ? Theme.a(Theme.cyan, 0.6) : Theme.line2
                        PlainText {
                            id: modeText
                            anchors.centerIn: parent
                            text: modelData[1].toUpperCase()
                            font.family: Theme.fHud
                            font.pixelSize: 11
                            font.letterSpacing: 11 * 0.12
                            color: parent.on ? Theme.ink : Theme.mute
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: sammi.setChatMode(modelData[0] === "chat")
                        }
                        Accessible.role: Accessible.RadioButton
                        Accessible.name: modelData[1] + " mode"
                        Accessible.onPressAction: sammi.setChatMode(modelData[0] === "chat")
                    }
                }
            }
            PlainText {
                id: clock
                anchors.right: parent.right
                anchors.rightMargin: 28
                anchors.verticalCenter: parent.verticalCenter
                font.family: Theme.fMono
                font.pixelSize: 12
                color: Theme.ink2
                text: Qt.formatTime(new Date(), "HH:mm")
                Timer { interval: 1000; running: true; repeat: true; onTriggered: clock.text = Qt.formatTime(new Date(), "HH:mm") }
            }
        }

        // ---- left column -------------------------------------------------------------------------------------------
        LeftColumn {
            x: 28; y: 88
            view: win.view
            sys: sammi.sys
            monitoring: sammi.monitoring
        }

        // ---- the reactor: HUD, orb, beam, readout ------------------------------------------------------------------
        Item {
            id: reactor
            anchors.fill: parent
            visible: win.page === "core"
            Hud {
                x: 394; y: 100
                s: win.s
                running: win.live && win.page === "core"
                micText: win.view.mic || ""
                voiceText: sammi.voiceOn ? "On" : "Off"
            }
            Orb {
                x: 464; y: 170
                width: 460; height: 460
                s: win.s
                visual: win.view.visual || "muted"
                running: win.live && win.page === "core"
            }
            Item {   // the light beam from the orb to the conversation (.beam)
                x: 850; y: 399
                width: 162; height: 2
                clip: true
                Rectangle {
                    anchors.fill: parent
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: "transparent" }
                        GradientStop { position: 0.5; color: Theme.a(Theme.sc, 0.7) }
                        GradientStop { position: 1; color: Theme.a(Theme.sc, 0.15) }
                    }
                }
                Rectangle {
                    id: pulse
                    y: -1; width: 40; height: 4; radius: 4
                    color: "white"
                    Rectangle { anchors.centerIn: parent; width: 56; height: 10; radius: 5; color: Theme.a(Theme.sc, 0.35); z: -1 }
                    NumberAnimation on x { from: -40; to: 170; duration: 2200; loops: Animation.Infinite; running: win.live && !Theme.reducedMotion }
                }
            }
            // the state readout (.readout). Deviation (documented): 14 px lower than the mockup's 722, because there the
            // "Voice replies" readout overlaps the top of the big state word.
            Column {
                x: 376; y: 736
                width: 636
                spacing: 6
                GradientText {
                    id: big
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: implicitWidth
                    property string target: win.view.label || ""
                    text: target
                    font.family: Theme.fHud
                    font.weight: Font.DemiBold
                    font.pixelSize: 34
                    font.letterSpacing: 34 * 0.34
                    c0: "#ffffff"; c1: Theme.sc; c2: "#B9A2FF"
                    property int frame: 0
                    onTargetChanged: { if (Theme.reducedMotion) { text = target; return } frame = 0; decode.restart() }
                    Timer {
                        id: decode
                        interval: 38; repeat: true
                        onTriggered: {
                            var glyph = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/<>#", n = 14, t = big.target, out = ""
                            big.frame++
                            for (var i = 0; i < t.length; i++)
                                out += (i < (big.frame / n) * t.length || t[i] === " ") ? t[i] : glyph[Math.floor(Math.random() * glyph.length)]
                            big.text = out
                            if (big.frame >= n) { stop(); big.text = t }
                        }
                    }
                }
                PlainText {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: win.view.hint || ""
                    color: Theme.ink2
                    font.pixelSize: 14
                    width: Math.min(implicitWidth, 600)
                    elide: Text.ElideRight
                    horizontalAlignment: Text.AlignHCenter
                }
                Item { width: 1; height: 2 }
                Pill {
                    anchors.horizontalCenter: parent.horizontalCenter
                    h: 48; padX: 18; fontSize: 13
                    variant: win.view.mute_mode === "listen" ? "listen" : "mute"
                    text: win.view.mute_mode === "listen" ? "Listen" : "Mute"
                    icon: win.view.mute_mode === "listen" ? "mic" : "micoff"
                    enabledState: win.view.mute_mode === "mute" || win.view.mute_mode === "listen"
                    onClicked: win.view.mute_mode === "listen" ? sammi.listen() : sammi.mute()
                }
                // 2026-12-02: Stop = stop speaking and skip the rest of this command (also Esc, also a spoken "stop")
                Pill {
                    anchors.horizontalCenter: parent.horizontalCenter
                    visible: win.view.visual === "speaking" || win.view.visual === "working"
                    h: 40; padX: 16; fontSize: 13
                    variant: "danger"
                    text: "Stop"
                    icon: "micoff"
                    enabledState: true
                    onClicked: sammi.stopReply()
                }
                Shortcut {
                    sequence: "Esc"
                    context: Qt.ApplicationShortcut
                    enabled: win.openRequest === null
                    onActivated: sammi.stopReply()
                }
            }
        }

        // ---- the conversation (Concept A's section) --------------------------------------------------------------
        Conversation {
            id: conversation
            visible: win.page === "core"
            view: win.view
            backend: sammi
            cardOpen: win.openRequest !== null
        }

        // ---- the other pages -----------------------------------------------------------------------------------------
        ActivityView {
            x: 376; y: 88; width: 1036; height: 784
            visible: win.page === "activity"
            messages: win.messages
            events: win.events
        }
        ApprovalsView {
            x: 376; y: 88; width: 1036; height: 784
            visible: win.page === "approvals"
            decisions: win.decisions
            openRequest: win.openRequest
            backend: sammi
            onShowCore: win.page = "core"
        }
        SettingsView {
            x: 376; y: 88; width: 1036; height: 784
            visible: win.page === "settings"
            backend: sammi
            view_: win.view
            voiceOn: sammi.voiceOn
            startup: sammi.startupState
            reducedMotion: sammi.reducedMotion
            monitoring: sammi.monitoring
            dexter: sammi.dexter
            onShowCore: win.page = "core"
        }

        // ---- an open question: scrim + card (modal) --------------------------------------------------------------
        Rectangle {
            anchors.fill: parent
            visible: win.openRequest !== null
            color: Qt.rgba(2 / 255, 4 / 255, 10 / 255, 0.62)
            MouseArea { anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.AllButtons; onWheel: function (w) { w.accepted = true } }
        }
        // one loader per card type, so a question is only ever shown on the card made for its kind
        Loader {
            active: win.openRequest !== null && win.openRequest.card === "approval"
            x: 694 - 300
            y: Math.max(80, 400 - height / 2)
            width: 600
            sourceComponent: ApprovalCard { request: win.openRequest; backend: sammi }
        }
        Loader {
            active: win.openRequest !== null && win.openRequest.card === "typed"
            x: 694 - 300
            y: Math.max(80, 400 - height / 2)
            width: 600
            sourceComponent: TypedYesCard { request: win.openRequest; backend: sammi }
        }
    }
}
