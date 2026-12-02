import QtQuick

// Approvals: the question waiting for you (if any), your answers in this session (memory only) and shortcuts to the
// core's own permission commands (their answers appear in the conversation).
Item {
    id: view
    property var decisions: []
    property var openRequest: null
    property var backend: null
    signal showCore()

    GlassPanel { anchors.fill: parent; radius: 16; cut: 18; baseColor: Qt.rgba(4 / 255, 8 / 255, 22 / 255, 0.72) }
    PanelHeader { x: 24; y: 20; width: parent.width - 48; title: "Approvals"; value: "NOTHING RUNS WITHOUT YOUR OK" }

    Column {
        x: 24; y: 64
        width: parent.width - 48
        spacing: 22

        // waiting now
        Item {
            width: parent.width
            height: 86
            GlassPanel { anchors.fill: parent; radius: 16; edge: 0.8 }
            Row {
                x: 20
                anchors.verticalCenter: parent.verticalCenter
                spacing: 16
                Item {
                    width: 44; height: 44
                    anchors.verticalCenter: parent.verticalCenter
                    Rectangle { anchors.fill: parent; radius: 22; color: Theme.a(Theme.sc, 0.10); border.width: 1; border.color: Theme.a(Theme.sc, 0.45) }
                    Icon { anchors.centerIn: parent; name: "shield"; size: 22; color: Theme.sc }
                }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 4
                    PlainText { text: view.openRequest ? "A QUESTION IS WAITING" : "NOTHING IS WAITING"; font.family: Theme.fHud; font.pixelSize: 12; font.letterSpacing: 2.1; color: Theme.ink2 }
                    PlainText {
                        width: 600
                        text: view.openRequest ? view.openRequest.question : "When SAMMI needs your OK, a card opens over the orb."
                        font.pixelSize: 14; color: Theme.ink; elide: Text.ElideRight
                    }
                }
            }
            Pill {
                visible: view.openRequest !== null
                anchors.right: parent.right; anchors.rightMargin: 20; anchors.verticalCenter: parent.verticalCenter
                variant: "send"; text: "Open the card"; h: 44; padX: 20
                onClicked: view.showCore()
            }
        }

        // shortcuts to the core's commands
        Column {
            width: parent.width
            spacing: 10
            PlainText { text: "SAVED APPROVALS"; font.pointSize: 7.875; font.weight: Font.Bold; font.letterSpacing: 2.1; color: Theme.mute }
            Row {
                spacing: 10
                Pill { variant: "chip"; icon: "list"; text: "Show saved approvals (/trusted)"; h: 40; onClicked: { view.backend.submit("/trusted"); view.showCore() } }
                Pill { variant: "chip"; icon: "shield"; text: "Permission rules (/permissions)"; h: 40; onClicked: { view.backend.submit("/permissions"); view.showCore() } }
            }
            PlainText {
                width: parent.width
                text: "To remove an approval, type /untrust <number> after /trusted. Removing all of them (/permission-reset) asks for a typed YES."
                font.pointSize: 9.375; color: Theme.mute; wrapMode: Text.Wrap
            }
        }

        // this session's answers
        Column {
            width: parent.width
            spacing: 10
            PlainText { text: "YOUR ANSWERS THIS SESSION (" + view.decisions.length + ")"; font.pointSize: 7.875; font.weight: Font.Bold; font.letterSpacing: 2.1; color: Theme.mute }
            Rectangle {
                width: parent.width
                height: 430
                radius: 14
                color: Qt.rgba(3 / 255, 6 / 255, 16 / 255, 0.45)
                border.width: 1
                border.color: Theme.line
                ListView {
                    id: list
                    anchors.fill: parent
                    anchors.margins: 14
                    clip: true
                    spacing: 8
                    model: view.decisions
                    boundsBehavior: Flickable.StopAtBounds
                    delegate: Row {
                        width: list.width
                        spacing: 14
                        PlainText { text: modelData.time; font.family: Theme.fMono; font.pointSize: 8.625; color: Theme.mute; width: 48 }
                        PlainText {
                            width: 190
                            text: modelData.decision
                            font.family: Theme.fHud; font.pixelSize: 12; font.letterSpacing: 1.2
                            color: modelData.decision.indexOf("Allowed") === 0 || modelData.decision.indexOf("Always") === 0 || modelData.decision.indexOf("Confirmed") === 0 ? Theme.ok : Theme.amber
                        }
                        PlainText { width: list.width - 266; text: modelData.question; font.pixelSize: 13; color: Theme.ink; elide: Text.ElideRight }
                    }
                    PlainText {
                        visible: list.count === 0
                        anchors.centerIn: parent
                        text: "No answers yet in this session."
                        color: Theme.mute
                    }
                }
            }
        }
    }
}
