import QtQuick

// Every text in the SAMMI window is plain text: no rich text, no HTML, no remote images (M11 security rule).
Text {
    textFormat: Text.PlainText
    color: Theme.ink
    font.family: Theme.fBody
    // no default size here: each use sets exactly one of font.pixelSize / font.pointSize (Qt warns if both are set)
    renderType: Text.QtRendering
}
