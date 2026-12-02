import QtQuick

// The Reactor's left column (mockup ".left", 320 px): Runtime, This PC (real values now) and Leaves this laptop.
Column {
    id: col
    width: 320
    spacing: 16
    property var view: ({})
    property var sys: ({})
    property bool monitoring: true

    component Panel: Item {
        id: panel
        default property alias content: inner.data
        width: col.width
        height: inner.implicitHeight + 32
        GlassPanel { anchors.fill: parent; radius: 16; cut: 18 }
        Column {
            id: inner
            x: 18; y: 16
            width: parent.width - 36
            spacing: 12
        }
    }
    component KV: Item {
        property string k
        property string v
        width: parent.width
        height: 19
        PlainText { text: parent.k; color: Theme.mute; font.pointSize: 9.375; anchors.verticalCenter: parent.verticalCenter }
        PlainText {
            text: parent.v; font.family: Theme.fMono; font.pointSize: 8.625; color: Theme.ink
            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
        }
    }
    component Meter: Item {
        id: meter
        property string label
        property var value: null
        width: parent.width
        height: 16
        readonly property bool hot: value !== null && value !== undefined && value >= 85
        PlainText {
            width: 54; text: meter.label; font.family: Theme.fHud; font.pixelSize: 12; font.letterSpacing: 1.2
            color: Theme.ink2; anchors.verticalCenter: parent.verticalCenter
        }
        Row {
            id: seg
            x: 64
            width: parent.width - 64 - 48
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            readonly property int on: meter.value === null || meter.value === undefined ? 0 : Math.round(meter.value / 100 * 24)
            Repeater {
                model: 24
                Rectangle {
                    readonly property real t: index / 23
                    readonly property color c: meter.hot ? Theme.amber : Qt.rgba((59 + 96 * t) / 255, (227 - 120 * t) / 255, 1, 1)
                    width: (seg.width - 23 * 2) / 24
                    height: 9
                    radius: 1.5
                    color: index < seg.on ? c : Qt.rgba(1, 1, 1, 0.06)
                    Behavior on color { ColorAnimation { duration: 500 } }
                    Rectangle {   // the segment glow (box-shadow 0 0 6px)
                        visible: index < seg.on
                        anchors.centerIn: parent
                        width: parent.width + 4; height: parent.height + 4; radius: 3
                        color: Theme.a(parent.c, 0.18)
                        z: -1
                    }
                }
            }
        }
        PlainText {
            width: 38; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
            horizontalAlignment: Text.AlignRight
            text: meter.value === null || meter.value === undefined ? "–" : meter.value + "%"
            font.family: Theme.fMono; font.pointSize: 8.625; color: Theme.ink
        }
    }

    // 1 -- Runtime
    Panel {
        PanelHeader { title: "Runtime"; value: col.view.rt || "" }
        Flow {
            width: parent.width
            spacing: 6
            Repeater {
                model: ["READY", "LISTENING", "MUTED", "RECOVERING", "DISABLED"]
                Rectangle {
                    readonly property bool lit: col.view.chip === modelData
                    width: chipText.implicitWidth + 16
                    height: chipText.implicitHeight + 8
                    radius: 6
                    color: lit ? Theme.sc : "transparent"
                    border.width: lit ? 0 : 1
                    border.color: Theme.line
                    Rectangle {   // glow 0 0 16px sc/.6
                        visible: parent.lit
                        anchors.centerIn: parent
                        width: parent.width + 10; height: parent.height + 10; radius: 10
                        color: Theme.a(Theme.sc, 0.22)
                        z: -1
                    }
                    PlainText {
                        id: chipText
                        anchors.centerIn: parent
                        text: modelData
                        font.family: Theme.fHud; font.pixelSize: 11; font.letterSpacing: 11 * 0.08
                        color: parent.lit ? "#061024" : "#5E6990"
                    }
                }
            }
        }
        Column {
            width: parent.width
            spacing: 8
            KV { k: "Activity"; v: col.view.act || "" }
            KV { k: "Mic retries"; v: col.view.retry || "0 of 3" }
        }
    }

    // 2 -- This PC (real values, sampled every 2 s only while the window is visible)
    Panel {
        PanelHeader {
            title: "This PC"
            Rectangle {
                width: liveText.implicitWidth + 16
                height: liveText.implicitHeight + 4
                radius: height / 2
                color: "transparent"
                border.width: 1
                border.color: col.monitoring ? Qt.rgba(59 / 255, 227 / 255, 1, 0.45) : Theme.line2
                PlainText {
                    id: liveText
                    anchors.centerIn: parent
                    text: col.monitoring ? "LIVE · 2 S" : "PAUSED"
                    font.pointSize: 7.125; font.weight: Font.Bold; font.letterSpacing: 9.5 * 0.14
                    color: col.monitoring ? "#9EEBFF" : Theme.mute
                }
            }
        }
        Column {
            width: parent.width
            spacing: 10
            Meter { label: "CPU"; value: col.monitoring ? col.sys.cpu : null }
            Meter { label: "MEMORY"; value: col.monitoring ? col.sys.ram : null }
            Meter { label: "DISK C:"; value: col.monitoring ? col.sys.disk : null }
        }
        Column {
            width: parent.width
            spacing: 4
            PlainText { text: "CPU · LAST 60 S"; font.pointSize: 7.875; font.letterSpacing: 1.05; color: Theme.mute }
            Canvas {
                id: spark
                width: parent.width
                height: 34
                property var hist: col.monitoring && col.sys.history ? col.sys.history : []
                onHistChanged: requestPaint()
                onPaint: {
                    var x = getContext("2d"), w = width, h = height
                    x.reset()
                    x.strokeStyle = "rgba(170,200,255,0.08)"; x.lineWidth = 1
                    x.beginPath(); x.moveTo(0, h / 2); x.lineTo(w, h / 2); x.stroke()
                    var d = hist
                    if (!d || d.length < 2) return
                    var pts = []
                    for (var i = 0; i < d.length; i++) pts.push([i / (d.length - 1) * (w - 8) + 1, h - 3 - (d[i] / 100) * (h - 8)])
                    function path() { x.beginPath(); for (var j = 0; j < pts.length; j++) { if (j) x.lineTo(pts[j][0], pts[j][1]); else x.moveTo(pts[j][0], pts[j][1]) } }
                    var g = x.createLinearGradient(0, 0, 0, h)
                    g.addColorStop(0, "rgba(59,227,255,0.32)"); g.addColorStop(1, "rgba(59,227,255,0)")
                    path(); x.lineTo(pts[pts.length - 1][0], h); x.lineTo(pts[0][0], h); x.closePath(); x.fillStyle = g; x.fill()
                    path(); x.strokeStyle = "#3BE3FF"; x.lineWidth = 1.5; x.stroke()
                    var e = pts[pts.length - 1]
                    x.beginPath(); x.arc(e[0], e[1], 6, 0, Math.PI * 2, false); x.fillStyle = "rgba(59,227,255,0.25)"; x.fill()
                    x.beginPath(); x.arc(e[0], e[1], 2.6, 0, Math.PI * 2, false); x.fillStyle = "#fff"; x.fill()
                }
            }
        }
        Column {
            width: parent.width
            spacing: 7
            KV {
                k: "SAMMI itself"
                v: !col.monitoring || col.sys.self_cpu === undefined || col.sys.self_cpu === null ? "–"
                   : col.sys.self_cpu.toFixed(1) + "% CPU · " + (col.sys.self_mem === null ? "–" : col.sys.self_mem + " MB")
            }
            KV {
                k: "Internet · Battery"
                v: !col.monitoring ? "–" : (col.sys.internet || "–") + " · " + (col.sys.battery || "–")
            }
            KV { k: "Up since sign-in"; v: col.monitoring && col.sys.uptime ? col.sys.uptime : "–" }
        }
    }

    // 3 -- Leaves this laptop
    Panel {
        PanelHeader { title: "Leaves this laptop" }
        Column {
            width: parent.width
            spacing: 9
            Repeater {
                model: [
                    {k: "GEMINI", leaves: true, t: "Text of questions you send it"},
                    {k: "VOICE", leaves: true, t: "Reply text, to speak it (Edge TTS)"},
                    {k: "AUDIO", leaves: true, t: "Only a command I can't understand (Urdu): Gemini, 3 s, not saved"},
                    {k: "WAKE", leaves: false, t: "Recognised on this laptop"},
                    {k: "FILES", leaves: false, t: "Screenshots and drafts stay local"},
                    {k: "GMAIL", leaves: true, t: "An email, only after you click Send"}
                ]
                Row {
                    spacing: 10
                    PlainText {
                        width: 62; text: modelData.k
                        font.family: Theme.fHud; font.weight: Font.Medium; font.pixelSize: 11; font.letterSpacing: 1.1
                        color: modelData.leaves ? Theme.amber : Theme.ok
                    }
                    PlainText { text: modelData.t; font.pointSize: 9.375; color: Theme.ink; width: 284 - 72; wrapMode: Text.WordWrap }
                }
            }
        }
    }
}
