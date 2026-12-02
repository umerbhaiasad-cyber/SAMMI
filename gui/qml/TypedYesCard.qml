import QtQuick

// The typed-YES card (TYPED_YES and TYPED_YES_NO_CANCEL questions, and the window's own Start-with-Windows change).
// Safety: only exactly "YES" (capital letters) enables Confirm; Confirm unlocks 0.5 s after the card is shown; Enter
// in the field does nothing (there is no accept handler); Escape and the close button mean CANCEL; voice can never
// answer this card (the wake listener cannot run while a question is open).
FocusScope {
    id: card
    property var request: ({})
    property var backend: null
    property bool unlocked: false
    readonly property bool exact: field.text === "YES"
    width: 600
    height: frame.height
    focus: true

    function confirm() {
        if (!unlocked || !exact) return
        backend.answerTyped(request.id, field.text)
    }
    function cancel() { backend.cancelRequest(request.id) }
    Keys.onEscapePressed: cancel()

    // every new question starts locked and empty again (a card is never reused with its old unlock or text)
    property int shownId: -1
    function begin() {
        if (!request || request.id === undefined || request.id === shownId) return
        shownId = request.id
        unlocked = false
        field.text = ""
        unlockTimer.restart()
        unlockAnim.restart()
        backend.markShown(request.id)
        field.forceActiveFocus()
    }
    onRequestChanged: begin()
    Component.onCompleted: begin()
    Timer { id: unlockTimer; interval: 520; onTriggered: card.unlocked = true }

    Item {
        id: frame
        width: parent.width
        height: body.implicitHeight + 44
        GlassPanel { anchors.fill: parent; radius: 16; cut: 22; baseColor: Qt.rgba(6 / 255, 13 / 255, 34 / 255, 0.94); fillTop: 0.09; tint: Theme.amber }
        Column {
            id: body
            x: 26; y: 22
            width: parent.width - 52
            spacing: 16
            PanelHeader {
                title: "Type YES to confirm"
                value: card.request.kind === "TYPED_YES_NO_CANCEL" ? "CANNOT BE UNDONE" : "TYPED ONLY"
                Item {
                    width: 22; height: 18
                    Icon { anchors.centerIn: parent; name: "close"; size: 16; color: closeArea.containsMouse ? Theme.ink : Theme.mute }
                    MouseArea { id: closeArea; anchors.fill: parent; anchors.margins: -6; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: card.cancel() }
                    Accessible.role: Accessible.Button
                    Accessible.name: "Close (cancel)"
                    Accessible.onPressAction: card.cancel()
                }
            }
            Row {
                spacing: 14
                width: parent.width
                Item {
                    width: 44; height: 44
                    Rectangle { anchors.fill: parent; radius: 22; color: Qt.rgba(1, 181 / 255, 71 / 255, 0.10); border.width: 1; border.color: Qt.rgba(1, 181 / 255, 71 / 255, 0.5) }
                    Icon { anchors.centerIn: parent; name: "lock"; size: 22; color: Theme.amber }
                }
                PlainText {
                    width: parent.width - 58
                    text: card.request.question || ""
                    font.family: Theme.fDisp; font.weight: Font.Light; font.pixelSize: 19
                    lineHeight: 1.25
                    wrapMode: Text.Wrap
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
            Column {
                visible: (card.request.details || "") !== ""
                width: parent.width
                spacing: 8
                PlainText { text: "WHAT SAMMI SHOWED YOU"; font.pointSize: 7.875; font.weight: Font.Bold; font.letterSpacing: 2.1; color: Theme.mute }
                Rectangle {
                    width: parent.width
                    height: Math.min(details.implicitHeight + 20, 150)
                    radius: 12
                    color: Qt.rgba(3 / 255, 6 / 255, 16 / 255, 0.6)
                    border.width: 1
                    border.color: Theme.line
                    Flickable {
                        anchors.fill: parent
                        anchors.margins: 10
                        contentHeight: details.implicitHeight
                        clip: true
                        boundsBehavior: Flickable.StopAtBounds
                        PlainText { id: details; width: parent.width; text: card.request.details || ""; font.family: Theme.fMono; font.pixelSize: 12; color: Theme.ink2; wrapMode: Text.Wrap }
                    }
                }
            }
            Item {
                width: parent.width
                height: 64
                GlassPanel {
                    anchors.fill: parent
                    radius: 14
                    baseColor: Qt.rgba(3 / 255, 6 / 255, 16 / 255, 0.6)
                    lineColor: card.exact ? Qt.rgba(92 / 255, 242 / 255, 181 / 255, 0.6) : Theme.line2
                    pointerLight: false
                    edge: 0.5
                }
                TextInput {
                    id: field
                    anchors.fill: parent
                    anchors.leftMargin: 20
                    anchors.rightMargin: 120
                    verticalAlignment: TextInput.AlignVCenter
                    font.family: Theme.fMono
                    font.pixelSize: 24
                    font.letterSpacing: 6
                    color: card.exact ? Theme.ok : Theme.ink
                    maximumLength: 12
                    selectByMouse: true
                    clip: true
                    inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                    cursorDelegate: Rectangle { width: 2; color: Theme.amber; visible: field.activeFocus }
                    Accessible.name: "Type YES"
                }
                PlainText {
                    visible: field.text.length === 0
                    anchors.left: parent.left
                    anchors.leftMargin: 20
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Type YES here"
                    font.family: Theme.fMono; font.pixelSize: 18; color: Theme.mute
                }
                PlainText {
                    anchors.right: parent.right
                    anchors.rightMargin: 18
                    anchors.verticalCenter: parent.verticalCenter
                    text: card.exact ? "EXACT" : (field.text.length ? "NOT YES" : "")
                    font.family: Theme.fHud; font.pixelSize: 11; font.letterSpacing: 1.8
                    color: card.exact ? Theme.ok : Theme.warn
                }
            }
            Item {   // the unlock line
                width: parent.width
                height: 2
                Rectangle { anchors.fill: parent; color: Theme.line; radius: 1 }
                Rectangle {
                    height: 2; radius: 1; color: Theme.amber; width: 0
                    NumberAnimation on width { id: unlockAnim; from: 0; to: frame.width - 52; duration: 500; running: true }
                }
            }
            Item {
                width: parent.width
                height: 44
                PlainText {
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width - buttons.width - 16
                    text: "Capital letters only. Enter does nothing — press Confirm. Voice can't answer this."
                    font.pixelSize: 12; color: Theme.mute
                    wrapMode: Text.Wrap
                }
                Row {
                    id: buttons
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 10
                    Pill { variant: "outline"; text: "Cancel"; h: 44; padX: 18; fontSize: 13; enabledState: true; onClicked: card.cancel() }
                    Pill { variant: "send"; text: "Confirm"; icon: "check"; h: 44; padX: 22; fontSize: 14; enabledState: card.unlocked && card.exact; onClicked: card.confirm() }
                }
            }
        }
    }
}
