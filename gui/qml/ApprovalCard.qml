import QtQuick

// The approval card (YES_NO and PERMISSION questions), in the Reactor style: cut-corner glass panel, scanning header,
// the question, what it would do (the screen text shown before the question), and the answer buttons.
// Safety: the buttons unlock only 0.5 s after the card is shown (the bridge enforces it too); there is no default
// button, so Enter answers nothing; Escape and the close button mean CANCEL; voice can never answer this card.
FocusScope {
    id: card
    property var request: ({})
    property var backend: null
    property bool unlocked: false
    readonly property bool isPermission: request.kind === "PERMISSION"
    readonly property bool canTrust: request.choices !== undefined && request.choices.indexOf("trust") !== -1
    // 2026-11-26: the Gmail send question ("... send draft N from your Gmail now?") shows its Yes button as "Send"
    readonly property bool isGmailSend: isPermission && typeof request.question === "string" && request.question.indexOf("from your Gmail now") !== -1
    width: 600
    height: frame.height
    focus: true

    function answer(choice) {
        if (!unlocked) return
        backend.answerChoice(request.id, choice)
    }
    function cancel() { backend.cancelRequest(request.id) }
    Keys.onEscapePressed: cancel()

    // every new question starts locked again (a card is never reused with its old unlock)
    property int shownId: -1
    function begin() {
        if (!request || request.id === undefined || request.id === shownId) return
        shownId = request.id
        unlocked = false
        unlockTimer.restart()
        unlockAnim.restart()
        backend.markShown(request.id)
        forceActiveFocus()
    }
    onRequestChanged: begin()
    Component.onCompleted: begin()
    Timer { id: unlockTimer; interval: 520; onTriggered: card.unlocked = true }

    Item {
        id: frame
        width: parent.width
        height: body.implicitHeight + 44
        GlassPanel { anchors.fill: parent; radius: 16; cut: 22; baseColor: Qt.rgba(6 / 255, 13 / 255, 34 / 255, 0.94); fillTop: 0.09 }
        Column {
            id: body
            x: 26; y: 22
            width: parent.width - 52
            spacing: 16
            PanelHeader {
                title: card.isPermission ? "Approval needed" : "Your answer, please"
                value: card.isPermission ? "PERMISSION" : "YES / NO"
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
                    Rectangle { anchors.fill: parent; radius: 22; color: Theme.a(Theme.sc, 0.10); border.width: 1; border.color: Theme.a(Theme.sc, 0.45) }
                    Icon { anchors.centerIn: parent; name: "shield"; size: 22; color: Theme.sc }
                }
                PlainText {
                    width: parent.width - 58
                    text: card.request.question || ""
                    font.family: Theme.fDisp; font.weight: Font.Light; font.pixelSize: 22
                    lineHeight: 1.2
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
                    height: Math.min(details.implicitHeight + 20, 170)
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
                        PlainText {
                            id: details
                            width: parent.width
                            text: card.request.details || ""
                            font.family: Theme.fMono; font.pixelSize: 12; color: Theme.ink2
                            wrapMode: Text.Wrap
                        }
                    }
                }
            }
            Item {   // the unlock line: fills over 0.5 s, then the buttons work
                width: parent.width
                height: 2
                Rectangle { anchors.fill: parent; color: Theme.line; radius: 1 }
                Rectangle {
                    height: 2; radius: 1
                    color: Theme.sc
                    width: 0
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
                    text: card.unlocked ? "Voice can't answer this card. Closing it cancels." : "Read it first — the buttons unlock in a moment."
                    font.pixelSize: 12; color: Theme.mute
                    wrapMode: Text.Wrap
                }
                Row {
                    id: buttons
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 10
                    Pill { visible: card.isPermission; variant: "outline"; text: "Cancel"; h: 44; padX: 18; fontSize: 13; enabledState: true; onClicked: card.cancel() }
                    Pill { variant: "danger"; text: "No"; h: 44; padX: 20; fontSize: 13; bold: true; enabledState: card.unlocked; onClicked: card.answer("no") }
                    Pill { visible: card.canTrust; variant: "outline"; text: "Always allow this app"; h: 44; padX: 18; fontSize: 13; enabledState: card.unlocked; onClicked: card.answer("trust") }
                    Pill { variant: "send"; text: card.isGmailSend ? "Send" : "Yes"; icon: card.isGmailSend ? "send" : "check"; h: 44; padX: 22; fontSize: 14; enabledState: card.unlocked; onClicked: card.answer("yes") }
                }
            }
        }
    }
}
