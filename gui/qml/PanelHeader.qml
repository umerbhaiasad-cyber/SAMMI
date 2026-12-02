import QtQuick

// The Reactor panel header (".ph"): HUD-style title, an optional right-hand value, a hairline and the scanning light.
Item {
    id: ph
    property string title: ""
    property string value: ""
    default property alias extra: right.data
    width: parent ? parent.width : 280
    height: 26

    PlainText {
        anchors.left: parent.left
        anchors.top: parent.top
        text: ph.title.toUpperCase()
        font.family: Theme.fHud
        font.pixelSize: 12
        font.letterSpacing: 12 * 0.18
        color: Theme.ink2
    }
    Row {
        id: right
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.topMargin: -1
        spacing: 8
        PlainText {
            visible: ph.value !== ""
            text: ph.value
            font.family: Theme.fMono
            font.pixelSize: 11
            color: Theme.mute
        }
    }
    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.line }
    Rectangle {
        id: scan
        anchors.bottom: parent.bottom
        width: 56
        height: 1
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "transparent" }
            GradientStop { position: 0.5; color: Theme.sc }
            GradientStop { position: 1; color: "transparent" }
        }
        SequentialAnimation on x {
            loops: Animation.Infinite
            running: !Theme.reducedMotion
            NumberAnimation { from: 0; to: Math.max(0, ph.width - 56); duration: 2500; easing.type: Easing.InOutQuad }
            NumberAnimation { from: Math.max(0, ph.width - 56); to: 0; duration: 2500; easing.type: Easing.InOutQuad }
        }
    }
}
