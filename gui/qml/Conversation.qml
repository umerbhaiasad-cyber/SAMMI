import QtQuick
import QtQuick.Effects

// Concept A's conversation section, placed in B's former chat area exactly as approved (".cb .a-hist" at 1062/96,
// ".cb .a-caption" centred on 1212 at 478, ".cb .a-dock" 482 px wide at the bottom right). Styling unchanged.
Item {
    id: conv
    anchors.fill: parent
    property var view: ({})
    property var backend: null
    property bool cardOpen: false
    property alias field: input
    // the conversation (memory only; filled by the bridge)
    property var messages: []
    property int exchangeStart: 0
    property bool showExchange: false
    property string lastState: ""
    property string youText: ""
    property string youTag: ""
    property string replyText: ""
    property string lineText: view.idle_line || ""

    function addMessage(m) {
        var list = messages.slice()
        list.push(m)
        if (list.length > 200) { list.shift(); exchangeStart = Math.max(0, exchangeStart - 1) }
        if (m.role === "you") {
            exchangeStart = list.length - 1
            youText = m.text; youTag = m.tag; replyText = ""
            showExchange = true
        } else if (m.role === "sammi") {
            if (!showExchange) { exchangeStart = list.length - 1; youText = ""; youTag = "" }
            replyText = m.text
            showExchange = true
            reveal.restart()
        }
        messages = list
    }
    onViewChanged: {
        var st = view.rt || ""
        // a new runtime state ends the current exchange: it moves to "Earlier" and the state's own line shows
        if (lastState !== "" && st !== lastState && view.visual !== "working" && view.visual !== "speaking") {
            showExchange = false
            exchangeStart = messages.length
            reveal.restart()
        }
        if (st !== "") lastState = st
    }
    readonly property var earlier: {
        var end = exchangeStart
        return messages.slice(Math.max(0, end - 4), end)
    }

    // ---- Earlier ---------------------------------------------------------------------------------------------
    Item {
        id: hist
        x: 1062; y: 96
        width: 300; height: 372
        Column {
            id: histCol
            width: parent.width
            height: hist.height
            clip: true
            spacing: 12
            visible: false
            PlainText {
                x: 4
                text: "EARLIER"
                font.pointSize: 7.875; font.weight: Font.Bold; font.letterSpacing: 10.5 * 0.2
                color: Theme.mute
            }
            Repeater {
                model: conv.earlier
                Item {
                    id: card
                    readonly property bool you: modelData.role === "you"
                    x: you ? 36 : 0
                    width: histCol.width - x
                    height: cardCol.implicitHeight + 28
                    GlassPanel { anchors.fill: parent; radius: 18; pointerLight: false }
                    Column {
                        id: cardCol
                        x: 16; y: 14
                        width: parent.width - 32
                        spacing: 6
                        Row {
                            spacing: 8
                            Rectangle {   // SAMMI's mini orb
                                visible: !card.you
                                width: 14; height: 14; radius: 7
                                anchors.verticalCenter: parent.verticalCenter
                                gradient: Gradient {
                                    GradientStop { position: 0; color: "#ffffff" }
                                    GradientStop { position: 0.32; color: Theme.sc }
                                    GradientStop { position: 0.8; color: "#1A2A6A" }
                                }
                            }
                            Tag { tag: modelData.tag; anchors.verticalCenter: parent.verticalCenter }
                            PlainText {
                                text: card.you ? modelData.time : "SAMMI"
                                font.pixelSize: 11; color: Theme.mute
                                anchors.verticalCenter: parent.verticalCenter
                            }
                        }
                        PlainText {
                            width: parent.width
                            text: modelData.text
                            font.pixelSize: 13; color: Theme.ink2
                            wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight
                        }
                    }
                }
            }
        }
        Rectangle {
            id: histMask
            anchors.fill: parent
            visible: false
            layer.enabled: true
            gradient: Gradient {
                GradientStop { position: 0.0; color: "transparent" }
                GradientStop { position: 0.22; color: "black" }
                GradientStop { position: 0.70; color: "black" }
                GradientStop { position: 1.0; color: "transparent" }
            }
        }
        MultiEffect {
            anchors.fill: parent
            source: histCol
            maskEnabled: true
            maskSource: histMask
            maskThresholdMin: 0.5   // with spread 1.0: the mask's alpha is used linearly (0 -> hidden, 1 -> shown)
            maskSpreadAtMin: 1.0
        }
    }

    // ---- the current exchange ----------------------------------------------------------------------------------
    Column {
        id: caption
        x: 1212 - 200; y: 478
        width: 400
        spacing: 10
        Item {
            width: parent.width
            height: 24
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 10
                visible: conv.showExchange && conv.youText !== ""
                Tag { tag: conv.youTag; label: conv.youTag === "voice" ? "You · voice" : "You · typed"; anchors.verticalCenter: parent.verticalCenter }
                PlainText {
                    text: conv.youText
                    font.pixelSize: 15; color: Theme.ink2
                    width: Math.min(implicitWidth, 400 - 110); elide: Text.ElideRight
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
        }
        GradientText {
            id: line
            width: parent.width
            height: 226
            text: conv.showExchange ? (conv.replyText !== "" ? conv.replyText : "…") : conv.lineText
            font.family: Theme.fDisp
            font.weight: Font.Light
            font.pixelSize: 34
            font.letterSpacing: -0.34
            lineHeight: 1.25
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            fontSizeMode: Text.Fit
            minimumPixelSize: 15
            elide: Text.ElideRight
            c0: "#ffffff"; c1: Theme.sc; c2: "#C9B8FF"; mid: 0.55
            ParallelAnimation {
                id: reveal
                NumberAnimation { target: line; property: "opacity"; from: 0; to: 1; duration: Theme.reducedMotion ? 1 : 900; easing.type: Easing.OutCubic }
                NumberAnimation { target: line; property: "blur"; from: 1; to: 0; duration: Theme.reducedMotion ? 1 : 900; easing.type: Easing.OutCubic }
            }
        }
    }

    // ---- the dock: quick actions + input bar ---------------------------------------------------------------------
    Column {
        id: dock
        x: 1440 - 28 - 482
        y: 900 - 30 - height
        width: 482
        spacing: 12
        // Dexter plan Phase H (2026-11-27): speak without "Hey SAMMI", and open the last link SAMMI showed
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 8
            Pill {
                text: "Tap to talk"; icon: "mic"
                enabledState: !conv.cardOpen && conv.view.mute_mode !== "none" && conv.view.mute_mode !== undefined
                onClicked: conv.backend.tapToTalk()
            }
            Pill {
                text: "Open link"; icon: "send"
                enabledState: !conv.cardOpen && conv.backend.lastLink !== ""
                onClicked: conv.backend.openLastLink()
            }
        }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 8
            Pill { text: "Screenshot"; icon: "shot"; enabledState: conv.view.can_type && !conv.cardOpen; onClicked: conv.backend.quickAction("screenshot") }
            Pill { text: "Volume"; icon: "vol"; enabledState: conv.view.can_type && !conv.cardOpen; onClicked: conv.backend.quickAction("volume") }
            Pill { text: "Drafts"; icon: "draft"; enabledState: conv.view.can_type && !conv.cardOpen; onClicked: conv.backend.quickAction("drafts") }
            Pill {
                text: "SAMMI Trash"; icon: "trash"; enabledState: conv.view.can_type && !conv.cardOpen
                onClicked: { input.text = "trash "; input.cursorPosition = input.text.length; input.forceActiveFocus(); conv.typingStarted() }
            }
        }
        Item {
            id: bar
            width: parent.width
            height: 68
            GlassPanel { anchors.fill: parent; radius: 34 }
            Item {   // the working sweep (".prog")
                x: 28; width: parent.width - 56; y: parent.height - 1; height: 2
                clip: true
                opacity: conv.view.visual === "working" ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 400 } }
                Rectangle {
                    id: sweep
                    width: parent.width * 0.32; height: 2
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: "transparent" }
                        GradientStop { position: 0.5; color: Theme.sc }
                        GradientStop { position: 1; color: "transparent" }
                    }
                    NumberAnimation on x {
                        from: -sweep.width; to: bar.width - 56; duration: 1400; loops: Animation.Infinite
                        easing.type: Easing.InOutQuad
                        running: conv.view.visual === "working" && !Theme.reducedMotion
                    }
                }
            }
            Row {
                anchors.fill: parent
                anchors.leftMargin: 10
                anchors.rightMargin: 10
                spacing: 12
                // the round mic: shows whether SAMMI listens; when muted it listens again (same as Listen)
                Item {
                    width: 50; height: 50
                    anchors.verticalCenter: parent.verticalCenter
                    readonly property bool live: conv.view.mute_mode === "mute"
                    Rectangle {
                        anchors.centerIn: parent
                        width: 74; height: 74; radius: 37
                        color: Theme.a(Theme.sc, parent.live ? 0.10 : 0.03)
                    }
                    Rectangle {
                        anchors.fill: parent
                        radius: 25
                        border.width: 1
                        border.color: Theme.a(Theme.sc, 0.5)
                        gradient: Gradient {
                            GradientStop { position: 0; color: Theme.a(Theme.sc, 0.45) }
                            GradientStop { position: 1; color: Theme.a(Theme.sc, 0.08) }
                        }
                    }
                    Icon { anchors.centerIn: parent; name: parent.live ? "mic" : "micoff"; size: 22; color: Theme.ink }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: if (conv.view.mute_mode === "listen") conv.backend.listen()
                    }
                    Accessible.role: Accessible.Button
                    Accessible.name: live ? "SAMMI is listening" : "Microphone: listen"
                    Accessible.onPressAction: if (conv.view.mute_mode === "listen") conv.backend.listen()
                }
                Item {
                    id: fieldBox
                    width: parent.width - 50 - mute.width - send.width - 36
                    height: parent.height
                    TextInput {
                        id: input
                        anchors.left: parent.left
                        anchors.right: parent.right
                        y: 14
                        height: 22
                        color: Theme.ink
                        font.family: Theme.fBody
                        font.pixelSize: 15
                        clip: true
                        selectByMouse: true
                        selectionColor: Theme.a(Theme.cyan, 0.35)
                        readOnly: !conv.view.can_type || conv.cardOpen
                        maximumLength: 2000
                        cursorDelegate: Rectangle {
                            width: 1.5
                            color: Theme.sc
                            visible: input.activeFocus
                            SequentialAnimation on opacity {
                                loops: Animation.Infinite
                                running: input.activeFocus && !Theme.reducedMotion
                                PropertyAction { value: 1 }
                                PauseAnimation { duration: 550 }
                                PropertyAction { value: 0 }
                                PauseAnimation { duration: 550 }
                            }
                        }
                        onTextEdited: if (text.length > 0) conv.typingStarted()
                        onAccepted: conv.send()   // the command field only (never an approval)
                        Accessible.name: "Type to SAMMI"
                    }
                    Row {
                        visible: input.text.length === 0
                        y: 14
                        spacing: 0
                        Rectangle {   // the idle caret (".caret")
                            visible: !input.activeFocus
                            width: 1.5; height: 16; y: 3
                            color: Theme.sc
                            SequentialAnimation on opacity {
                                loops: Animation.Infinite
                                running: !Theme.reducedMotion
                                PropertyAction { value: 1 }
                                PauseAnimation { duration: 550 }
                                PropertyAction { value: 0 }
                                PauseAnimation { duration: 550 }
                            }
                        }
                        Item { width: 6; height: 1 }
                        PlainText {
                            text: conv.cardOpen ? "Answer the card first…" : (conv.view.can_type ? "Type to SAMMI…" : "SAMMI is not ready…")
                            color: Theme.mute; font.pixelSize: 15
                        }
                    }
                    PlainText {
                        y: 38
                        text: "Typing pauses listening; it comes back after your command"
                        color: "#58638A"
                        font.pixelSize: 11
                        width: parent.width
                        elide: Text.ElideRight
                    }
                    MouseArea {
                        anchors.fill: parent
                        enabled: !input.activeFocus
                        cursorShape: Qt.IBeamCursor
                        onClicked: input.forceActiveFocus()
                    }
                }
                Pill {
                    id: mute
                    anchors.verticalCenter: parent.verticalCenter
                    h: 48; padX: 18; fontSize: 13
                    variant: conv.view.mute_mode === "listen" ? "listen" : "mute"
                    text: conv.view.mute_mode === "listen" ? "Listen" : "Mute"
                    icon: conv.view.mute_mode === "listen" ? "mic" : "micoff"
                    enabledState: conv.view.mute_mode !== "none"
                    onClicked: conv.view.mute_mode === "listen" ? conv.backend.listen() : conv.backend.mute()
                }
                Pill {
                    id: send
                    anchors.verticalCenter: parent.verticalCenter
                    h: 48; padX: 22; fontSize: 14
                    variant: "send"; text: "Send"; icon: "send"
                    enabledState: conv.view.can_type && !conv.cardOpen && input.text.trim().length > 0
                    onClicked: conv.send()
                }
            }
        }
    }

    property bool typingSignalled: false
    function typingStarted() {
        if (!typingSignalled && view.mute_mode === "mute") { typingSignalled = true; backend.typingStarted() }
    }
    function send() {
        var t = input.text
        if (t.trim().length === 0 || conv.cardOpen || !view.can_type) return
        if (backend.submit(t)) input.text = ""
        typingSignalled = false
    }
}
