import QtQuick

// The SAMMI orb -- a line-by-line port of the approved mockup's canvas orb engine (class Orb, Concept B options:
// scale 0.3, no orbital rings, 460 shell particles, the SAMMI name band). Same five states, same tweening, same
// plasma, particle shell, ripples, voice ring, comets and retry sweep. Driven ONLY by `visual` (the runtime state
// model), never by microphone audio. `s` is the window's scale: the canvas renders at the real on-screen size, so the
// orb stays sharp at any window size.
Item {
    id: orb
    property string visual: "listening"
    property real s: 1.0
    property bool running: true
    property real orbScale: 0.3
    property int count: 460
    property bool showName: true

    readonly property var states_: ({
        listening: {c1: [59, 227, 255], c2: [77, 124, 255], c3: [155, 107, 255], glow: 1, spec: 1, speed: 1, pulse: .025, wave: 0, work: 0, rec: 0, ripple: 1, particles: .9, pSize: 1, shellR: 0, spin: 1},
        speaking: {c1: [120, 246, 255], c2: [60, 150, 255], c3: [150, 120, 255], glow: 1.25, spec: 1, speed: 1.15, pulse: .01, wave: 1, work: 0, rec: 0, ripple: 0, particles: 1, pSize: 1.2, shellR: .03, spin: 1.3},
        working: {c1: [180, 145, 255], c2: [96, 96, 255], c3: [59, 227, 255], glow: 1.1, spec: .9, speed: 1.5, pulse: .015, wave: 0, work: 1, rec: 0, ripple: 0, particles: 1, pSize: 1, shellR: .07, spin: 2.6},
        muted: {c1: [128, 140, 168], c2: [52, 60, 86], c3: [86, 92, 124], glow: .32, spec: .45, speed: .3, pulse: .012, wave: 0, work: 0, rec: 0, ripple: 0, particles: .28, pSize: .8, shellR: -.16, spin: .3},
        recovering: {c1: [255, 190, 92], c2: [255, 128, 72], c3: [168, 104, 255], glow: .85, spec: .8, speed: .8, pulse: .05, wave: 0, work: 0, rec: 1, ripple: 0, particles: .6, pSize: .9, shellR: -.04, spin: .7}
    })

    property var eng: null   // the engine state (P = current tweened parameters, T = target state)
    property real pendingDt: 0

    function clone(src) { var o = {}; for (var k in src) o[k] = Array.isArray(src[k]) ? src[k].slice() : src[k]; return o }
    function fib(n) {
        var p = [], g = Math.PI * (3 - Math.sqrt(5))
        for (var i = 0; i < n; i++) {
            var y = 1 - (i / (n - 1)) * 2, r = Math.sqrt(1 - y * y), th = g * i
            p.push({x: Math.cos(th) * r, y: y, z: Math.sin(th) * r, lat: Math.asin(y), lon: th % (Math.PI * 2)})
        }
        return p
    }
    function init() {
        eng = {P: clone(states_.listening), T: states_.listening, t: 0, real: 0, pts: fib(count), rip: [], lastRip: -9,
             buf: new Float32Array(count * 5), recT: 0}
        setVisual(visual)
    }
    function setVisual(v) {
        if (!eng) return
        var target = states_[v] || states_.listening
        if (eng.T !== target) { eng.T = target; if (v === "recovering") eng.recT = 0 }
    }
    onVisualChanged: setVisual(visual)
    Component.onCompleted: init()

    function rgba(c, a) { return "rgba(" + (c[0] | 0) + "," + (c[1] | 0) + "," + (c[2] | 0) + "," + Math.max(0, Math.min(1, a)).toFixed(3) + ")" }
    function mix(a, b, t) { return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t] }
    // an ellipse (centre, radii, rotation, angle range) as a polyline: exact, and line widths are never scaled
    function ellipsePath(x, cx, cy, rx, ry, rot, a0, a1, steps) {
        var cr = Math.cos(rot), sr = Math.sin(rot), n = steps || 72
        for (var i = 0; i <= n; i++) {
            var a = a0 + (a1 - a0) * i / n, ex = Math.cos(a) * rx, ey = Math.sin(a) * ry
            var px = cx + ex * cr - ey * sr, py = cy + ex * sr + ey * cr
            if (i === 0) x.moveTo(px, py); else x.lineTo(px, py)
        }
    }

    function step(x, w, h, dt) {
        var TAU = Math.PI * 2
        var P = eng.P, T = eng.T, k = 1 - Math.exp(-dt * 3.2)
        for (var key in T) { if (Array.isArray(T[key])) P[key] = mix(P[key], T[key], k); else P[key] += (T[key] - P[key]) * k }
        eng.real += dt; eng.t += dt * P.speed; eng.recT += dt
        var t = eng.t
        x.reset()
        var cx = w / 2, cy = h / 2, half = Math.min(w, h) / 2
        var env = P.wave * Math.max(0, Math.min(1, .45 + .35 * Math.sin(t * 9.3) * Math.sin(t * 3.1 + 1) + .2 * Math.sin(t * 17.7)))
        var R = Math.min(w, h) * orbScale * (1 + P.pulse * Math.sin(t * 1.7) + env * .045)
        // aura
        x.globalCompositeOperation = "lighter"
        var g = x.createRadialGradient(cx, cy, R * .5, cx, cy, Math.min(R * 2.7, half))
        g.addColorStop(0, rgba(P.c2, .42 * P.glow)); g.addColorStop(.45, rgba(P.c3, .14 * P.glow)); g.addColorStop(1, rgba(P.c3, 0))
        x.fillStyle = g; x.fillRect(0, 0, w, h)
        // listening ripples
        if (P.ripple > .5 && eng.real - eng.lastRip > 2.3) { eng.rip.push({r: R * 1.05, a: 1}); eng.lastRip = eng.real }
        var keep = []
        for (var ri = 0; ri < eng.rip.length; ri++) {
            var rp = eng.rip[ri]
            rp.r += dt * R * .5; rp.a -= dt * .42
            if (rp.a > 0 && rp.r < half * .97) {
                x.beginPath(); x.arc(cx, cy, rp.r, 0, TAU, false)
                x.strokeStyle = rgba(P.c1, rp.a * .45 * Math.max(P.ripple, .2)); x.lineWidth = 1.4; x.stroke()
                keep.push(rp)
            }
        }
        eng.rip = keep
        // particle projection
        var n = eng.pts.length, b = eng.buf, rot = t * .32 * P.spin, tl = .38
        var cr = Math.cos(rot), sr = Math.sin(rot), ct = Math.cos(tl), st = Math.sin(tl)
        for (var i = 0; i < n; i++) {
            var p = eng.pts[i]
            var dsp = 1 + P.shellR + P.wave * env * .14 * Math.sin(p.lat * 7 + t * 11) + P.work * .05 * Math.sin(p.lon * 5 - t * 7) + .012 * Math.sin(p.lon * 3 + t * 1.3)
            var rr = R * 1.24 * dsp
            var x1 = p.x * cr - p.z * sr, z1 = p.x * sr + p.z * cr
            var y2 = p.y * ct - z1 * st, z2 = p.y * st + z1 * ct
            var sc = 1 / (1 - z2 * .22)
            b[i * 5] = cx + x1 * rr * sc; b[i * 5 + 1] = cy + y2 * rr * sc; b[i * 5 + 2] = z2; b[i * 5 + 3] = (p.y + 1) / 2
        }
        function parts(front) {
            for (var i = 0; i < n; i++) {
                var z = b[i * 5 + 2]
                if ((z >= 0) !== front) continue
                var dep = (z + 1) / 2
                var sz = (.5 + 1.3 * dep) * P.pSize * (R / 170), al = (.1 + .9 * dep) * P.particles * (front ? 1 : .5)
                x.fillStyle = rgba(mix(P.c1, P.c3, b[i * 5 + 3]), al)
                x.beginPath(); x.arc(b[i * 5], b[i * 5 + 1], sz, 0, TAU, false); x.fill()
            }
        }
        function comets(front) {
            if (P.work < .02) return
            for (var i = 0; i < 3; i++) {
                var rx = R * 1.5, ry = R * .52, ro = i * 1.05 + .3
                for (var j = 0; j < 18; j++) {
                    var ang = t * 2.3 + i * 2.09 - j * .07
                    if ((Math.sin(ang) > 0) !== front) continue
                    var px = Math.cos(ang) * rx, py = Math.sin(ang) * ry
                    var X = cx + px * Math.cos(ro) - py * Math.sin(ro), Y = cy + px * Math.sin(ro) + py * Math.cos(ro)
                    x.fillStyle = rgba(j ? P.c1 : [255, 255, 255], (1 - j / 18) * P.work * .9)
                    x.beginPath(); x.arc(X, Y, (j ? 2.6 : 3.6) * (1 - j / 24), 0, TAU, false); x.fill()
                }
            }
        }
        x.globalCompositeOperation = "lighter"
        parts(false); comets(false)
        // sphere
        x.globalCompositeOperation = "source-over"
        x.save(); x.beginPath(); x.arc(cx, cy, R, 0, TAU, false); x.clip()
        g = x.createRadialGradient(cx - R * .3, cy - R * .35, R * .05, cx, cy, R)
        g.addColorStop(0, rgba(mix(P.c2, [8, 12, 36], .35), 1)); g.addColorStop(1, "rgb(3,5,16)")
        x.fillStyle = g; x.fillRect(cx - R, cy - R, R * 2, R * 2)
        x.globalCompositeOperation = "lighter"
        var cols = [P.c1, P.c2, P.c3, P.c1, P.c3]
        for (var q = 0; q < 5; q++) {
            var a = t * (.32 + q * .08) * (q % 2 ? 1 : -1) + q * 1.3
            var bx = cx + Math.cos(a * 1.3) * R * .42 * (1 + env * .35), by = cy + Math.sin(a) * R * .38 * (1 + env * .35)
            var br = R * (.55 + .15 * Math.sin(t * .8 + q))
            g = x.createRadialGradient(bx, by, 0, bx, by, br)
            g.addColorStop(0, rgba(cols[q], .62 * P.glow)); g.addColorStop(1, rgba(cols[q], 0))
            x.fillStyle = g; x.fillRect(cx - R, cy - R, R * 2, R * 2)
        }
        x.lineWidth = 1.2
        for (var e = 0; e < 4; e++) {
            x.beginPath()
            ellipsePath(x, cx, cy, R * (.9 - e * .16), R * (.25 + .06 * Math.sin(t + e)), t * .25 * (e % 2 ? 1 : -1) + e, 0, TAU, 64)
            x.strokeStyle = rgba(e % 2 ? P.c3 : P.c1, .13 * P.glow); x.stroke()
        }
        x.globalCompositeOperation = "source-over"
        g = x.createRadialGradient(cx - R * .35, cy - R * .4, R * .15, cx, cy, R * 1.04)
        g.addColorStop(0, "rgba(0,0,0,0)"); g.addColorStop(.68, "rgba(2,4,14,0.12)"); g.addColorStop(1, "rgba(2,4,14,0.78)")
        x.fillStyle = g; x.fillRect(cx - R, cy - R, R * 2, R * 2)
        x.globalCompositeOperation = "lighter"
        g = x.createRadialGradient(cx - R * .38, cy - R * .46, 0, cx - R * .38, cy - R * .46, R * .58)
        g.addColorStop(0, rgba([255, 255, 255], .5 * P.spec)); g.addColorStop(.35, rgba([220, 240, 255], .12 * P.spec)); g.addColorStop(1, "rgba(255,255,255,0)")
        x.fillStyle = g; x.fillRect(cx - R, cy - R, R * 2, R * 2)
        g = x.createRadialGradient(cx, cy, R * .76, cx, cy, R)
        g.addColorStop(0, "rgba(0,0,0,0)"); g.addColorStop(1, rgba(P.c1, .7 * P.glow))
        x.fillStyle = g; x.fillRect(cx - R, cy - R, R * 2, R * 2)
        x.restore()
        // SAMMI name on a lit band across the orb's face
        if (showName) {
            var fs = R * .17, ry = R * .1, by2 = cy + R * .02
            x.save(); x.globalCompositeOperation = "lighter"
            var lb = x.createLinearGradient(cx - R, 0, cx + R, 0)
            lb.addColorStop(0, rgba(P.c1, 0)); lb.addColorStop(.5, rgba(P.c1, .42 * P.glow)); lb.addColorStop(1, rgba(P.c1, 0))
            x.strokeStyle = lb; x.lineWidth = 1
            for (var sg = -1; sg <= 1; sg += 2) {
                x.beginPath(); ellipsePath(x, cx, by2 + sg * fs * .92, R * .9, ry, 0, 0, Math.PI, 48); x.stroke()
            }
            x.font = "400 " + fs.toFixed(1) + "px \"" + Theme.fMark + "\""
            x.textAlign = "center"; x.textBaseline = "middle"
            var sp = .4, wob = .05 * Math.sin(t * .3), letters = "SAMMI"
            for (var li = 0; li < 5; li++) {
                var th = (li - 2) * sp + wob, sx = Math.cos(th)
                x.save(); x.translate(cx + Math.sin(th) * R * .74, by2 + Math.cos(th) * ry); x.scale(sx, 1)
                x.shadowColor = rgba(P.c1, .95); x.shadowBlur = fs * .7 * P.glow
                x.fillStyle = rgba(mix([255, 255, 255], P.c1, .2), (.45 + .5 * sx) * (.4 + .6 * Math.min(1, P.glow)))
                x.fillText(letters[li], 0, 0)
                x.restore()
            }
            x.restore()
        }
        // fine rim
        x.globalCompositeOperation = "lighter"
        x.beginPath(); x.arc(cx, cy, R, 0, TAU, false); x.strokeStyle = rgba(P.c1, .35 * P.glow); x.lineWidth = 1; x.stroke()
        parts(true); comets(true)
        // speaking voice ring
        if (P.wave > .02) {
            var N = 120
            x.lineWidth = 2
            for (var vi = 0; vi < N; vi++) {
                var va = vi / N * TAU
                var nz = .5 + .5 * Math.sin(vi * .9 + t * 8) * Math.sin(vi * .37 - t * 5.3)
                var len = R * (.04 + .2 * env * nz) * P.wave, r0 = R * 1.06
                x.beginPath(); x.moveTo(cx + Math.cos(va) * r0, cy + Math.sin(va) * r0); x.lineTo(cx + Math.cos(va) * (r0 + len), cy + Math.sin(va) * (r0 + len))
                x.strokeStyle = rgba(mix(P.c1, P.c3, vi / N), .75 * P.wave); x.stroke()
            }
        }
        // recovering sweep (fills over the 5-second retry wait)
        if (P.rec > .02) {
            var rr2 = R * 1.46
            x.beginPath(); x.arc(cx, cy, rr2, 0, TAU, false); x.strokeStyle = rgba(P.c1, .16 * P.rec); x.lineWidth = 3; x.stroke()
            var prog = (eng.recT % 5) / 5
            x.beginPath(); x.arc(cx, cy, rr2, -Math.PI / 2, -Math.PI / 2 + prog * TAU, false); x.strokeStyle = rgba(P.c1, .9 * P.rec)
            x.lineWidth = 3; x.lineCap = "round"; x.stroke(); x.lineCap = "butt"
            // the dashed outer ring (3 on, 14 off), turning slowly
            var rd = rr2 + 12, circ = TAU * rd, dashes = Math.floor(circ / 17), off = -t * .8
            x.strokeStyle = rgba(P.c3, .5 * P.rec); x.lineWidth = 1.5
            x.beginPath()
            for (var di = 0; di < dashes; di++) {
                var d0 = off + di * 17 / rd, d1 = d0 + 3 / rd
                x.moveTo(cx + Math.cos(d0) * rd, cy + Math.sin(d0) * rd); x.arc(cx, cy, rd, d0, d1, false)
            }
            x.stroke()
        }
        x.globalCompositeOperation = "source-over"
        return P.c1
    }

    Canvas {
        id: cv
        width: Math.max(1, orb.width * orb.s)
        height: Math.max(1, orb.height * orb.s)
        scale: 1 / orb.s
        transformOrigin: Item.TopLeft
        renderTarget: Canvas.Image
        renderStrategy: Canvas.Cooperative
        onPaint: {
            if (!orb.eng) return
            var c = orb.step(getContext("2d"), width, height, orb.pendingDt)
            orb.pendingDt = 0
            Theme.sc = Qt.rgba(c[0] / 255, c[1] / 255, c[2] / 255, 1)
        }
    }

    FrameAnimation {
        running: orb.running && orb.eng !== null
        onTriggered: {
            orb.pendingDt += Math.min(0.05, frameTime) * (Theme.reducedMotion ? 0.2 : 1)
            cv.requestPaint()
        }
    }
}
