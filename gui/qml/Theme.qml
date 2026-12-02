pragma Singleton
import QtQuick

// The approved mockup's design tokens (M11_GUI_MOCKUP_APPROVED.html, :root), unchanged.
QtObject {
    readonly property color voidColor: "#02040A"
    readonly property color navy: "#060D22"
    readonly property color ink: "#EAF0FF"
    readonly property color ink2: "#B9C4E4"
    readonly property color mute: "#7E8AB0"
    readonly property color cyan: "#3BE3FF"
    readonly property color blue: "#4D7CFF"
    readonly property color violet: "#9B6BFF"
    readonly property color amber: "#FFB547"
    readonly property color ok: "#5CF2B5"
    readonly property color warn: "#FF6B86"
    readonly property color line: Qt.rgba(170 / 255, 200 / 255, 1, 0.13)
    readonly property color line2: Qt.rgba(170 / 255, 200 / 255, 1, 0.22)

    // fonts are bundled in gui/fonts and registered at start-up (no network font loading)
    readonly property string fMark: "Michroma"
    readonly property string fDisp: "Sora"
    readonly property string fBody: "Manrope"
    readonly property string fHud: "Chakra Petch"
    readonly property string fMono: "JetBrains Mono"

    // --sc: the state colour; the orb writes its live (tweened) colour here every frame, like the mockup does
    property color sc: "#3BE3FF"
    // the state's target colour (discrete); used where a repaint per frame would be wasteful
    property color scTarget: "#3BE3FF"
    property bool reducedMotion: false

    function a(c, alpha) { return Qt.rgba(c.r, c.g, c.b, alpha) }
    function css(c, alpha) {
        return "rgba(" + Math.round(c.r * 255) + "," + Math.round(c.g * 255) + "," + Math.round(c.b * 255) + "," + alpha + ")"
    }
}
