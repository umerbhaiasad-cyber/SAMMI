import QtQuick

// The mockup's message tags (".tag.voice / .typed / .spoken / .screen").
Rectangle {
    id: root
    property string tag: "screen"
    property string label: ({voice: "Voice", typed: "Typed", spoken: "Spoken", screen: "Screen only"})[tag] || tag
    readonly property color fg: ({voice: "#9EEBFF", typed: "#C8B6FF", spoken: "#9FF5D2", screen: "#FFD08A"})[tag] || Theme.ink2
    readonly property color bd: ({voice: Qt.rgba(59 / 255, 227 / 255, 1, 0.35), typed: Qt.rgba(155 / 255, 107 / 255, 1, 0.4),
                                  spoken: Qt.rgba(92 / 255, 242 / 255, 181 / 255, 0.35), screen: Qt.rgba(1, 181 / 255, 71 / 255, 0.4)})[tag] || Theme.line2
    width: t.implicitWidth + 16
    height: t.implicitHeight + 6
    radius: height / 2
    color: "transparent"
    border.width: 1
    border.color: bd
    PlainText {
        id: t
        anchors.centerIn: parent
        text: root.label.toUpperCase()
        font.pixelSize: 10
        font.weight: Font.Bold
        font.letterSpacing: 10 * 0.14
        color: root.fg
    }
}
