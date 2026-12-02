import QtQuick

// The mockup's ".glass" surface: a light 155deg glass fill, a 1 px line, the lit gradient edge (white at the top
// left, the state colour at the bottom right), a top inner highlight and a soft light that follows the pointer.
// cut > 0 gives the Reactor panels' cut corners (top right and bottom left).
Item {
    id: glass
    property real radius: 16
    property real cut: 0
    property real fillTop: 0.075
    property real fillBottom: 0.012
    property real edge: 1.0           // strength of the lit edge
    property bool pointerLight: true
    property color tint: Theme.scTarget
    property color lineColor: Theme.line
    property color baseColor: "transparent"   // optional solid underlay (e.g. the input field)
    readonly property bool hovered: hover.hovered

    HoverHandler { id: hover; enabled: glass.pointerLight }

    Canvas {
        id: canvas
        anchors.fill: parent
        renderStrategy: Canvas.Cooperative
        property point p: hover.point.position
        onPChanged: if (hover.hovered) requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()

        function shape(ctx, w, h) {
            var r = Math.min(glass.radius, h / 2, w / 2), c = glass.cut
            ctx.beginPath()
            ctx.moveTo(r, 0)
            if (c > 0) { ctx.lineTo(w - c, 0); ctx.lineTo(w, c) }
            else { ctx.lineTo(w - r, 0); ctx.arcTo(w, 0, w, r, r) }
            ctx.lineTo(w, h - r)
            ctx.arcTo(w, h, w - r, h, r)
            if (c > 0) { ctx.lineTo(c, h); ctx.lineTo(0, h - c) }
            else { ctx.lineTo(r, h); ctx.arcTo(0, h, 0, h - r, r) }
            ctx.lineTo(0, r)
            ctx.arcTo(0, 0, r, 0, r)
            ctx.closePath()
        }
        function linear(ctx, w, h, deg) {
            var a = deg * Math.PI / 180, dx = Math.sin(a), dy = -Math.cos(a)
            var len = Math.abs(w * dx) + Math.abs(h * dy)
            return ctx.createLinearGradient(w / 2 - dx * len / 2, h / 2 - dy * len / 2, w / 2 + dx * len / 2, h / 2 + dy * len / 2)
        }
        onPaint: {
            var ctx = getContext("2d"), w = width, h = height
            ctx.reset()
            if (w < 2 || h < 2) return
            shape(ctx, w, h)
            ctx.save()
            ctx.clip()
            if (glass.baseColor.a > 0) { ctx.fillStyle = glass.baseColor; ctx.fillRect(0, 0, w, h) }
            var g = linear(ctx, w, h, 155)
            g.addColorStop(0, "rgba(255,255,255," + glass.fillTop + ")")
            g.addColorStop(0.6, "rgba(255,255,255," + glass.fillBottom + ")")
            g.addColorStop(1, "rgba(255,255,255," + glass.fillBottom + ")")
            ctx.fillStyle = g
            ctx.fillRect(0, 0, w, h)
            ctx.fillStyle = "rgba(255,255,255,0.07)"
            ctx.fillRect(0, 0, w, 1)
            if (hover.hovered) {
                var rg = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, 260)
                rg.addColorStop(0, "rgba(255,255,255,0.085)")
                rg.addColorStop(0.65, "rgba(255,255,255,0)")
                rg.addColorStop(1, "rgba(255,255,255,0)")
                ctx.fillStyle = rg
                ctx.fillRect(0, 0, w, h)
            }
            ctx.restore()
            ctx.lineWidth = 1
            ctx.strokeStyle = Theme.css(glass.lineColor, glass.lineColor.a)
            ctx.save(); ctx.translate(0.5, 0.5); shape(ctx, w - 1, h - 1); ctx.stroke(); ctx.restore()
            if (glass.edge > 0) {
                var e = linear(ctx, w, h, 140)
                e.addColorStop(0, "rgba(255,255,255," + (0.30 * glass.edge) + ")")
                e.addColorStop(0.30, "rgba(255,255,255,0)")
                e.addColorStop(0.68, "rgba(255,255,255,0)")
                e.addColorStop(1, Theme.css(glass.tint, 0.45 * glass.edge))
                ctx.strokeStyle = e
                ctx.save(); ctx.translate(0.5, 0.5); shape(ctx, w - 1, h - 1); ctx.stroke(); ctx.restore()
            }
        }
        Connections {
            target: glass
            function onTintChanged() { canvas.requestPaint() }
            function onHoveredChanged() { canvas.requestPaint() }
            function onBaseColorChanged() { canvas.requestPaint() }
            function onEdgeChanged() { canvas.requestPaint() }
        }
    }
}
