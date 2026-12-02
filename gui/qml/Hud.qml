import QtQuick
import QtQuick.Shapes

// The Reactor's instrument rings around the orb (mockup ".hud", 600 x 600): the SAMMI microtext ring (120 s), the
// 120 tick marks (60 s), the dashed ring with the two gradient arcs (38 s, reverse), the state-coloured dash ring
// (14 s), the faint inner ring, and the four readouts. Static layers are painted once and only rotated.
Item {
    id: hud
    width: 600
    height: 600
    property real s: 1.0
    property bool running: true
    property string micText: "Open"
    property string voiceText: "On"
    property string wakeText: "Sherpa · local"
    property string networkText: "Text only"

    component StaticLayer: Item {
        id: layer
        property real period: 60
        property bool reverse: false
        property var painter: null
        anchors.fill: parent
        Canvas {
            id: c
            width: 600 * hud.s
            height: 600 * hud.s
            scale: 1 / hud.s
            transformOrigin: Item.TopLeft
            onWidthChanged: requestPaint()
            onPaint: {
                var ctx = getContext("2d")
                ctx.reset()
                ctx.scale(hud.s, hud.s)
                if (layer.painter) layer.painter(ctx)
            }
        }
        RotationAnimator on rotation {
            from: layer.reverse ? 360 : 0
            to: layer.reverse ? 0 : 360
            duration: layer.period * 1000
            loops: Animation.Infinite
            running: hud.running && !Theme.reducedMotion
        }
    }

    // microtext ring: "SAMMI · LOCAL VOICE CORE ·" along a 222 px circle, starting at the left, clockwise
    StaticLayer {
        period: 120; reverse: true
        painter: function (ctx) {
            var text = "SAMMI · LOCAL VOICE CORE · SAMMI · LOCAL VOICE CORE · SAMMI · LOCAL VOICE CORE · SAMMI · LOCAL VOICE CORE ·"
            var r = 222, a = Math.PI, spacing = 4
            ctx.font = "400 8.5px \"" + Theme.fMark + "\""
            ctx.fillStyle = "rgba(200,222,255,0.42)"
            ctx.textAlign = "left"
            ctx.textBaseline = "alphabetic"
            for (var i = 0; i < text.length && a < Math.PI * 3; i++) {
                var ch = text[i], w = ctx.measureText(ch).width
                ctx.save()
                ctx.translate(300 + Math.cos(a) * r, 300 + Math.sin(a) * r)
                ctx.rotate(a + Math.PI / 2)
                ctx.fillText(ch, 0, 0)
                ctx.restore()
                a += (w + spacing) / r
            }
        }
    }
    // 120 ticks
    StaticLayer {
        period: 60
        painter: function (ctx) {
            for (var i = 0; i < 120; i++) {
                var a = i / 120 * Math.PI * 2, l = i % 10 === 0 ? 16 : i % 5 === 0 ? 10 : 5, r1 = 296, r0 = r1 - l
                ctx.beginPath()
                ctx.moveTo(300 + Math.cos(a) * r0, 300 + Math.sin(a) * r0)
                ctx.lineTo(300 + Math.cos(a) * r1, 300 + Math.sin(a) * r1)
                ctx.strokeStyle = i % 10 === 0 ? "rgba(170,200,255,0.55)" : "rgba(170,200,255,0.22)"
                ctx.lineWidth = i % 10 === 0 ? 1.6 : 1
                ctx.stroke()
            }
        }
    }
    // dashed ring 268 + the two gradient arcs
    StaticLayer {
        period: 38; reverse: true
        painter: function (ctx) {
            var r = 268, circ = Math.PI * 2 * r, n = Math.floor(circ / 12)
            ctx.strokeStyle = "rgba(170,200,255,0.18)"
            ctx.lineWidth = 1
            ctx.beginPath()
            for (var i = 0; i < n; i++) {
                var a0 = i * 12 / r, a1 = a0 + 2 / r
                ctx.moveTo(300 + Math.cos(a0) * r, 300 + Math.sin(a0) * r)
                ctx.arc(300, 300, r, a0, a1, false)
            }
            ctx.stroke()
            function arc(fromDeg, toDeg, alpha, x0, y0, x1, y1) {
                var g = ctx.createLinearGradient(x0, y0, x1, y1)
                g.addColorStop(0, "rgba(59,227,255," + alpha + ")")
                g.addColorStop(1, "rgba(155,107,255," + alpha + ")")
                ctx.strokeStyle = g
                ctx.lineWidth = 3
                ctx.lineCap = "round"
                ctx.beginPath()
                ctx.arc(300, 300, r, fromDeg * Math.PI / 180, toDeg * Math.PI / 180, false)
                ctx.stroke()
            }
            arc(-90, -30, 1, 300, 32, 532, 166)
            arc(150, 180, 0.6, 32, 300, 68, 434)
        }
    }
    // the state-coloured dash ring (stroke follows --sc live)
    Item {
        anchors.fill: parent
        Shape {
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: Theme.a(Theme.sc, 0.55)
                strokeWidth: 1.5
                fillColor: "transparent"
                strokeStyle: ShapePath.DashLine
                dashPattern: [60 / 1.5, 420 / 1.5]
                PathAngleArc { centerX: 300; centerY: 300; radiusX: 246; radiusY: 246; startAngle: 0; sweepAngle: 360 }
            }
        }
        RotationAnimator on rotation {
            from: 0; to: 360; duration: 14000; loops: Animation.Infinite
            running: hud.running && !Theme.reducedMotion
        }
    }
    Shape {
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: Qt.rgba(170 / 255, 200 / 255, 1, 0.10)
            strokeWidth: 1
            fillColor: "transparent"
            PathAngleArc { centerX: 300; centerY: 300; radiusX: 236; radiusY: 236; startAngle: 0; sweepAngle: 360 }
        }
    }

    // readouts at four points
    component Callout: Column {
        property string label
        property string value
        property int align: Text.AlignLeft
        spacing: 2
        PlainText {
            text: parent.label.toUpperCase()
            font.family: Theme.fHud; font.pixelSize: 11; font.letterSpacing: 11 * 0.16
            color: Theme.ink2
            width: parent.width; horizontalAlignment: parent.align
        }
        PlainText {
            text: parent.value.toUpperCase()
            font.family: Theme.fHud; font.pixelSize: 12; font.weight: Font.Medium; font.letterSpacing: 12 * 0.16
            color: Theme.sc
            width: parent.width; horizontalAlignment: parent.align
        }
    }
    Callout { x: 300 - width / 2; y: -34; width: 200; label: "Wake word"; value: hud.wakeText; align: Text.AlignHCenter }
    Callout { x: 612; y: 282; width: 120; label: "Mic"; value: hud.micText }
    Callout { x: 300 - width / 2; y: 610; width: 200; label: "Voice replies"; value: hud.voiceText; align: Text.AlignHCenter }
    // Deviation (documented): the mockup puts this readout at left -84 px, where it covers the right-hand values of the
    // "This PC" panel; it is moved 29 px right so the live numbers stay readable. Same text, style and alignment.
    Callout { x: 30 - width; y: 282; width: 120; label: "Network"; value: hud.networkText; align: Text.AlignRight }
}
