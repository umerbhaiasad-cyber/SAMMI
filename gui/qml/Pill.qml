import QtQuick
import QtQuick.Effects

// The mockup's pill buttons: "mute" / "listen" (.mutebtn), "send" (.send), "chip" (glass .chip, .lift), "outline",
// "danger". Hover lifts the button 2 px with a soft state-coloured glow, like ".lift:hover".
Item {
    id: pill
    property string variant: "chip"
    property string text: ""
    property string icon: ""
    property real h: 34
    property real padX: 14
    property real fontSize: 12.5
    property bool bold: false
    property bool enabledState: true
    property bool lift: true
    signal clicked()

    implicitHeight: h
    implicitWidth: row.implicitWidth + padX * 2
    height: h
    opacity: enabledState ? 1 : 0.42
    activeFocusOnTab: enabledState
    Accessible.role: Accessible.Button
    Accessible.name: text
    Accessible.onPressAction: if (enabledState) clicked()   // screen readers / Windows UI Automation "Invoke"

    readonly property bool hovered: mouse.containsMouse && enabledState
    readonly property color fg: variant === "send" ? "#061024"
                              : variant === "mute" ? "#FFB3C1"
                              : variant === "listen" ? "#A8F1FF"
                              : variant === "danger" ? "#FFB3C1"
                              : (hovered ? Theme.ink : Theme.ink2)

    Item {
        id: body
        width: pill.width
        height: pill.height
        y: pill.lift && pill.hovered ? -2 : 0
        Behavior on y { NumberAnimation { duration: 280; easing.type: Easing.OutCubic } }

        layer.enabled: pill.lift && pill.hovered || pill.variant === "send"
        layer.effect: MultiEffect {
            shadowEnabled: true
            shadowColor: pill.variant === "send" ? Qt.rgba(77 / 255, 124 / 255, 1, 0.45) : Theme.a(Theme.sc, 0.28)
            shadowBlur: 1.0
            shadowVerticalOffset: pill.variant === "send" ? 8 : 12
            blurMax: 32
            autoPaddingEnabled: true
        }

        GlassPanel {
            anchors.fill: parent
            visible: pill.variant === "chip" || pill.variant === "outline"
            radius: height / 2
            edge: pill.variant === "chip" ? 1 : 0.6
            pointerLight: pill.variant === "chip"
        }
        Rectangle {
            anchors.fill: parent
            radius: height / 2
            visible: pill.variant === "mute" || pill.variant === "listen" || pill.variant === "danger"
            color: pill.variant === "listen" ? Qt.rgba(59 / 255, 227 / 255, 1, 0.12) : Qt.rgba(1, 107 / 255, 134 / 255, 0.10)
            border.width: 1
            border.color: pill.variant === "listen" ? Qt.rgba(59 / 255, 227 / 255, 1, 0.5) : Qt.rgba(1, 107 / 255, 134 / 255, 0.4)
        }
        Rectangle {
            anchors.fill: parent
            radius: height / 2
            visible: pill.variant === "send"
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: Theme.cyan }
                GradientStop { position: 0.55; color: "#7E9BFF" }
                GradientStop { position: 1.0; color: Theme.violet }
            }
        }
        Rectangle {   // keyboard focus ring (the mockup's :focus-visible outline)
            anchors.fill: parent
            anchors.margins: -3
            radius: height / 2
            color: "transparent"
            border.width: 2
            border.color: Theme.cyan
            visible: pill.activeFocus
        }
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 8
            Icon { visible: pill.icon !== ""; name: pill.icon; color: pill.fg; size: 18; anchors.verticalCenter: parent.verticalCenter }
            PlainText {
                visible: pill.text !== ""
                text: pill.text
                color: pill.fg
                font.pointSize: pill.fontSize * 0.75   // CSS px (may be fractional) -> pt at 96 logical dpi
                font.weight: pill.bold || pill.variant === "send" || pill.variant === "mute" || pill.variant === "listen" ? Font.DemiBold : Font.Normal
                anchors.verticalCenter: parent.verticalCenter
                Behavior on color { ColorAnimation { duration: 280 } }
            }
        }
    }
    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: pill.enabledState ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: if (pill.enabledState) pill.clicked()
    }
    Keys.onSpacePressed: if (enabledState) clicked()
}
