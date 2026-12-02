import QtQuick

// Activity: the whole conversation of this session and the runtime's state changes. Memory only (D11-9): nothing
// here is ever written to disk, and it is gone when SAMMI quits.
Item {
    id: view
    property var messages: []
    property var events: []

    GlassPanel { anchors.fill: parent; radius: 16; cut: 18; baseColor: Qt.rgba(4 / 255, 8 / 255, 22 / 255, 0.72) }
    PanelHeader { x: 24; y: 20; width: parent.width - 48; title: "Activity"; value: "THIS SESSION · MEMORY ONLY" }

    component ColumnTitle: PlainText {
        font.pointSize: 7.875; font.weight: Font.Bold; font.letterSpacing: 2.1; color: Theme.mute
    }

    Item {
        x: 24; y: 64
        width: parent.width - 48
        height: parent.height - 88
        // conversation
        Item {
            id: left
            width: parent.width * 0.62 - 12
            height: parent.height
            ColumnTitle { text: "CONVERSATION (" + view.messages.length + ")" }
            ListView {
                id: list
                y: 26
                width: parent.width
                height: parent.height - 26
                clip: true
                spacing: 10
                model: view.messages
                boundsBehavior: Flickable.StopAtBounds
                onCountChanged: positionViewAtEnd()
                delegate: Item {
                    readonly property bool you: modelData.role === "you"
                    width: list.width
                    height: bubble.height
                    Item {
                        id: bubble
                        x: parent.you ? parent.width - width : 0
                        width: Math.min(list.width * 0.86, msg.implicitWidth + 30)
                        height: msg.implicitHeight + meta.height + 30
                        Rectangle {
                            anchors.fill: parent
                            radius: 16
                            color: parent.parent.you ? Qt.rgba(77 / 255, 124 / 255, 1, 0.22) : Qt.rgba(1, 1, 1, 0.045)
                            border.width: 1
                            border.color: parent.parent.you ? Qt.rgba(155 / 255, 107 / 255, 1, 0.35) : Theme.line
                        }
                        Row {
                            id: meta
                            x: 14; y: 10
                            spacing: 8
                            Tag { tag: modelData.tag }
                            PlainText { text: (parent.parent.parent.you ? "You" : "SAMMI") + " · " + modelData.time; font.pixelSize: 11; color: Theme.mute; anchors.verticalCenter: parent.verticalCenter }
                        }
                        PlainText {
                            id: msg
                            x: 14; y: meta.y + meta.height + 8
                            width: Math.min(implicitWidth, list.width * 0.86 - 30)
                            text: modelData.text
                            font.pointSize: 10.125; color: Theme.ink; lineHeight: 1.15
                            wrapMode: Text.Wrap
                        }
                    }
                }
                PlainText {
                    visible: list.count === 0
                    anchors.centerIn: parent
                    text: "Nothing yet. Say “Hey SAMMI” or type a command."
                    color: Theme.mute
                }
            }
        }
        // runtime events
        Item {
            x: left.width + 24
            width: parent.width - left.width - 24
            height: parent.height
            ColumnTitle { text: "RUNTIME" }
            ListView {
                id: ev
                y: 26
                width: parent.width
                height: parent.height - 26
                clip: true
                spacing: 6
                model: view.events
                boundsBehavior: Flickable.StopAtBounds
                onCountChanged: positionViewAtEnd()
                delegate: Row {
                    width: ev.width
                    spacing: 10
                    PlainText { text: modelData.time; font.family: Theme.fMono; font.pixelSize: 11; color: Theme.mute; width: 62 }
                    PlainText {
                        width: ev.width - 72
                        text: modelData.text
                        font.family: modelData.kind === "state" ? Theme.fHud : Theme.fBody
                        font.pointSize: (modelData.kind === "state" ? 12 : 12.5) * 0.75
                        font.letterSpacing: modelData.kind === "state" ? 1.2 : 0
                        color: modelData.kind === "state" ? Theme.ink2 : Theme.ink
                        wrapMode: Text.Wrap
                    }
                }
            }
        }
    }
}
