import QtQuick
import QtQuick.Effects

// Text filled with a horizontal gradient (the mockup's "background-clip: text"): a gradient masked by plain text.
Item {
    id: root
    property alias text: label.text
    property alias font: label.font
    property alias horizontalAlignment: label.horizontalAlignment
    property alias wrapMode: label.wrapMode
    property alias lineHeight: label.lineHeight
    property alias maximumLineCount: label.maximumLineCount
    property alias elide: label.elide
    property alias fontSizeMode: label.fontSizeMode
    property alias minimumPixelSize: label.minimumPixelSize
    property alias contentHeight: label.contentHeight
    property alias contentWidth: label.contentWidth
    property alias paintedWidth: label.paintedWidth
    property color c0: "#ffffff"
    property color c1: Theme.sc
    property color c2: "#B9A2FF"
    property real mid: 0.5
    property real blur: 0.0   // 0..1, for the reply's fade-in (".reveal": blur 10 px -> 0)
    implicitWidth: label.implicitWidth
    implicitHeight: label.implicitHeight

    PlainText {
        id: label
        width: root.width
        height: root.height > 0 ? root.height : implicitHeight
        visible: false
        layer.enabled: true
        color: "white"
    }
    Rectangle {
        id: fill
        anchors.fill: label
        visible: false
        layer.enabled: true
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0.0; color: root.c0 }
            GradientStop { position: root.mid; color: root.c1 }
            GradientStop { position: 1.0; color: root.c2 }
        }
    }
    MultiEffect {
        anchors.fill: label
        source: fill
        maskEnabled: true
        maskSource: label
        maskThresholdMin: 0.5   // with spread 1.0: the glyphs' anti-aliased alpha is kept (smooth edges)
        maskSpreadAtMin: 1.0
        blurEnabled: root.blur > 0.001
        blur: root.blur
        blurMax: 10
    }
}
