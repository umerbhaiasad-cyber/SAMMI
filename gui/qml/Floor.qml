import QtQuick

// The moving light grid under the orb (mockup ".floor"): a 44 px grid on a plane tilted 62 degrees, seen with a
// 420 px perspective from the centre of a 636 x 340 box, flowing towards the viewer every 6 s, faded at the top.
// Projected here with the same maths as the CSS 3D transform.
Item {
    id: floor
    width: 636
    height: 340
    property real s: 1.0
    property bool running: true
    property real phase: 0

    Canvas {
        id: c
        width: floor.width * floor.s
        height: floor.height * floor.s
        scale: 1 / floor.s
        transformOrigin: Item.TopLeft
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            ctx.scale(floor.s, floor.s)
            var W = floor.width, H = floor.height, d = 420, ox = W / 2, oy = H / 2
            var left = -0.6 * W, top = -0.5 * H, pw = W * 2.2, ph = H * 1.5
            var ca = Math.cos(62 * Math.PI / 180), sa = Math.sin(62 * Math.PI / 180)
            var originX = left + pw / 2
            function proj(px, py) {        // a point on the plane (px across, py down the plane from its top edge)
                var y3 = top + py * ca, z3 = py * sa
                var k = d / (d - z3)
                return [ox + (left + px - ox) * k, oy + (y3 - oy) * k, k]
            }
            var maxPy = Math.min(ph, (d - 40) / sa)  // stop before the plane passes the viewer
            ctx.strokeStyle = Theme.css(Theme.sc, 0.22)
            ctx.lineWidth = 1
            ctx.beginPath()
            for (var gx = 0; gx <= pw; gx += 44) {
                var a = proj(gx, 0), b = proj(gx, maxPy)
                ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1])
            }
            for (var gy = floor.phase; gy <= maxPy; gy += 44) {
                var l = proj(0, gy), r = proj(pw, gy)
                ctx.moveTo(l[0], l[1]); ctx.lineTo(r[0], r[1])
            }
            ctx.stroke()
            // mask: transparent at the top, fully visible from 40 % down
            ctx.globalCompositeOperation = "destination-in"
            var m = ctx.createLinearGradient(0, 0, 0, H)
            m.addColorStop(0, "rgba(0,0,0,0)")
            m.addColorStop(0.4, "rgba(0,0,0,1)")
            m.addColorStop(1, "rgba(0,0,0,1)")
            ctx.fillStyle = m
            ctx.fillRect(0, 0, W, H)
            ctx.globalCompositeOperation = "source-over"
        }
    }
    NumberAnimation on phase {
        from: 0; to: 44; duration: 6000; loops: Animation.Infinite
        running: floor.running && !Theme.reducedMotion
    }
    onPhaseChanged: c.requestPaint()
    Connections { target: Theme; function onScTargetChanged() { c.requestPaint() } }
    Component.onCompleted: c.requestPaint()
}
