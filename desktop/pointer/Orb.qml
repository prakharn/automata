// Void's face: the Automata logo (static/icon-512.png) in flat shapes. Everything moves in the plane, and nothing bounces.
// The eyes follow the cursor, and the pieces part around it and trail behind when Void moves. Ripples run through them:
// from the words while typing, from a click, and round and round while it thinks.
import QtQuick

Item {
    id: orb
    property string mode: "hidden"
    property real level: 0           // how loud the user is, 0 to 1
    property bool speaking: false
    property bool problem: false
    property bool light: true
    property real lookX: 0           // where the eyes turn, -1 to 1
    property real lookY: 0
    property bool still: false       // out of sight, so nothing to draw
    property bool calm: false        // the user asked for less motion
    property bool steady: false      // keeps the pieces in their places, for the photograph
    property bool near: false        // whether it knows where the cursor is, and where that is from its middle
    property real nearX: 0
    property real nearY: 0
    readonly property bool loose: !calm && (play > .04 || gather < .97)  // pieces may reach past its edges
    width: 116; height: 72

    // The logo's pieces: tone, then four corners. The ball's middle is 0,0 and its radius 92.
    readonly property var pieces: [
        [1, -135,-100, -55,-118, -36,-104, -130,-87], [2, -171,-78, -138,-102, -136,-82, -170,-58], [2, -173,-53, -141,-66, -139,-28, -173,-13],
        [1, -138,-68, -96,-83, -86,-50, -133,-31], [0, -201,-38, -188,-53, -190,-3, -203,2], [1, -191,12, -136,-30, -116,12, -163,54],
        [0, -136,34, -84,9, -66,52, -118,77], [0, -126,97, -91,70, -56,84, -54,104],
        [1, 89,-111, 119,-111, 129,-93, 96,-96], [1, 124,-128, 152,-116, 174,-73, 139,-90], [1, 94,-88, 164,-91, 179,-55, 112,-53],
        [0, 187,-103, 214,-68, 209,-33, 182,-73], [0, 64,-33, 152,-56, 164,-13, 84,10], [0, 109,5, 154,-6, 157,44, 122,47],
        [0, 168,-8, 204,-8, 202,42, 170,42], [1, 129,62, 207,47, 182,82, 132,102]]
    readonly property var tones: light ? ["#5f5e58", "#77766f", "#9c9a90"] : ["#75746d", "#8e8d85", "#b9b7ab"]
    // The ball's colours: where, how far they reach, and what.
    readonly property var colours: [[-.85, .1, .75, "#ffe9cf"], [-.15, -.75, 1, "#ffdc68"], [.8, -.5, .75, "#fb1a72"], [.8, .5, .85, "#f5151f"], [-.1, .95, .7, "#ffb287"]]

    property real clock: 0
    property real wasX: 0
    property real wasY: 0
    property real loud: 0
    property real busy: 0
    property real eyeX: 0
    property real eyeY: 0
    property real lid: 1
    property real blinkAt: 2.5
    property real gather: 0          // 0: the pieces are apart, 1: they are the logo
    property real play: 1            // how far ripples and the cursor move the pieces
    property real winkAt: -9
    property real noticed: -9        // when the cursor last moved
    property real dragX: 0           // how far the pieces hang back
    property real dragY: 0
    property var ripples: []         // where from, how strong, since when
    readonly property bool lively: mode === "thinking" || mode === "listening" || speaking || ripples.length > 0 || gather < .99 || Math.abs(dragX) + Math.abs(dragY) > .3 || clock - noticed < .6
    readonly property real unit: .245  // the size of the logo's units here

    function notice() { noticed = clock }
    // From a place counted from its middle.
    function ripple(x, y, strength) { if (!calm) ripples = [...ripples.slice(-7), [x / unit, y / unit, strength, clock]] }
    function wink() { if (!calm) winkAt = clock }

    function step(dt) {
        clock += dt
        const thinking = mode === "thinking", to = (from, goal, pace) => from + (goal - from) * (1 - Math.exp(-dt * pace))
        busy = to(busy, thinking ? 1 : 0, 6)
        loud = to(loud, mode === "listening" ? level : speaking ? .35 + .25 * Math.sin(clock * 9) * Math.sin(clock * 3.7) : 0, 11)
        gather = to(gather, mode === "hidden" ? 0 : 1, mode === "hidden" ? 16 : 8)
        play = to(play, steady ? 0 : 1, steady ? 26 : 9)
        // What moved last has its eye: the cursor, or else its work.
        const watching = near && clock - noticed < 1.4, far = Math.max(1, Math.hypot(nearX, nearY)), much = Math.min(1, far / 45)
        eyeX = to(eyeX, watching ? nearX / far * much : thinking ? Math.sin(clock * 1.9) * .6 : lookX, 11)
        eyeY = to(eyeY, watching ? nearY / far * much : thinking ? 0 : lookY, 11)
        if (dt > 0) {
            const limit = v => Math.max(-34, Math.min(34, v))
            dragX = to(dragX, limit((wasX - x) / dt * .06), 10)
            dragY = to(dragY, limit((wasY - y) / dt * .06), 10)
        }
        wasX = x; wasY = y
        if (ripples.length && clock - ripples[0][3] > 1.1) ripples = ripples.slice(1)
        if (clock > blinkAt + .2) blinkAt = clock + 3 + 2.5 * (1 + Math.sin(clock * 37))
        const open = problem ? .55 : 1 - .12 * busy
        lid = clock > blinkAt ? Math.abs(1 - (clock - blinkAt) / .1) * open : open
    }
    function rest() { gather = 1; busy = mode === "thinking" ? 1 : 0; loud = 0; eyeX = lookX; eyeY = lookY; lid = problem ? .55 : 1 }

    onModeChanged: if (calm) { rest(); canvas.requestPaint() }
    onLightChanged: canvas.requestPaint()
    onStillChanged: { canvas.last = 0; wasX = x; wasY = y; ripples = []; noticed = -9; if (still) gather = 0; canvas.requestPaint() }
    onProblemChanged: canvas.requestPaint()

    Timer {
        interval: orb.lively ? 16 : 33
        running: orb.visible && !orb.still && !orb.calm
        repeat: true
        triggeredOnStart: true
        onTriggered: {
            const now = Date.now()
            orb.step(canvas.last ? Math.min(.05, (now - canvas.last) / 1000) : 0)
            canvas.last = now
            canvas.requestPaint()
        }
    }

    // Drawn at twice the size, so it stays sharp on a dense screen. It reaches past the orb, where pieces fly.
    Canvas {
        id: canvas
        property double last: 0
        x: -26; y: -26
        width: (orb.width + 52) * 2; height: (orb.height + 52) * 2
        scale: .5; transformOrigin: Item.TopLeft
        renderStrategy: Canvas.Cooperative
        onPaint: {
            const ctx = getContext("2d"), tau = Math.PI * 2
            if (!ctx) return
            ctx.reset()
            ctx.translate(width / 2, height / 2)
            ctx.scale(orb.unit * 2, orb.unit * 2)
            const r = 92 * (1 + .07 * orb.loud)

            // One thin orbit, with a dot that runs along it while it thinks.
            const ring = a => { const x = 212 * Math.cos(a), y = 84 * Math.sin(a); return [x * .97 + y * .24, y * .97 - x * .24] }
            const orbit = front => {
                ctx.beginPath()
                for (let i = 0; i <= 48; i++) { const p = ring((front ? 0 : Math.PI) + Math.PI * i / 48); if (i) ctx.lineTo(p[0], p[1]); else ctx.moveTo(p[0], p[1]) }
                ctx.strokeStyle = orb.light ? "rgba(70,68,60,.4)" : "rgba(225,222,208,.34)"; ctx.lineWidth = 2.4; ctx.stroke()
                const at = (2.5 + orb.clock * (.12 + 2.6 * orb.busy)) % tau
                if ((at < Math.PI) !== front) return
                const p = ring(at)
                ctx.fillStyle = "#f2673a"; ctx.fillRect(p[0] - 8, p[1] - 8, 16, 16)
            }
            orbit(false)

            ctx.save()
            ctx.beginPath(); ctx.arc(0, 0, r, 0, tau); ctx.closePath(); ctx.clip()
            ctx.fillStyle = "#ff7450"; ctx.fillRect(-r, -r, r * 2, r * 2)
            const turn = .22 * Math.sin(orb.clock * .5) + orb.busy * .5 * Math.sin(orb.clock * 1.1), c = Math.cos(turn), s = Math.sin(turn)
            for (const [x, y, reach, colour] of orb.colours) {
                const px = (x * c - y * s) * r, py = (x * s + y * c) * r, glow = ctx.createRadialGradient(px, py, 0, px, py, reach * r)
                const [red, green, blue] = [1, 3, 5].map(i => parseInt(colour.slice(i, i + 2), 16))
                glow.addColorStop(0, colour); glow.addColorStop(.35, "rgba(" + red + "," + green + "," + blue + ",.72)"); glow.addColorStop(1, "rgba(" + red + "," + green + "," + blue + ",0)")
                ctx.fillStyle = glow; ctx.fillRect(-r, -r, r * 2, r * 2)
            }
            ctx.restore()

            // The eyes: dark pills with a white rim.
            const pill = (x, y, w, h, colour) => {
                const k = w / 2, half = Math.max(0, h / 2 - k)
                ctx.beginPath(); ctx.arc(x, y - half, k, Math.PI, 0); ctx.lineTo(x + k, y + half); ctx.arc(x, y + half, k, 0, Math.PI); ctx.closePath()
                ctx.fillStyle = colour; ctx.fill()
            }
            for (const side of [-1, 1]) {
                const x = 1 + side * 37 + orb.eyeX * 17, y = 6 - side * 4 + orb.eyeY * 17
                const tall = 62 * (side > 0 && orb.clock - orb.winkAt < .32 ? .1 : orb.lid)
                if (tall > 34) { pill(x, y, 34, tall, "#fffaf0"); pill(x, y, 21, tall - 13, "#161611") }
                else { ctx.fillStyle = "#161611"; ctx.fillRect(x - 15, y - 4, 30, 8) }
            }

            const cx = orb.nearX / orb.unit, cy = orb.nearY / orb.unit
            for (let n = 0; n < orb.pieces.length; n++) {
                const p = orb.pieces[n], x = (p[1] + p[5]) / 2, y = (p[2] + p[6]) / 2, far = Math.hypot(x, y), side = x < 0 ? -1 : 1
                let out = 9 * orb.loud + orb.busy * (3 + 11 * Math.sin(orb.clock * 4.6 - Math.atan2(y, x)))
                // Each piece comes in a little after the one before.
                const come = Math.max(0, Math.min(1, orb.gather * 1.5 - (n * 7 % 16) / 32)), apart = (1 - come) * (1 - come)
                let dx = 0, dy = 2.5 * Math.sin(orb.clock * .9 + side), turn = side * apart * .9
                for (const [fromX, fromY, strength, since] of orb.ripples) {
                    const age = orb.clock - since, wx = x - fromX, wy = y - fromY, way = Math.max(1, Math.hypot(wx, wy))
                    const push = strength * Math.exp(-Math.pow((way - age * 760) / 95, 2)) * Math.exp(-age * 1.8) * orb.play
                    dx += wx / way * push; dy += wy / way * push; turn += side * push * .012
                }
                if (orb.near && !orb.calm) {
                    const wx = x - cx, wy = y - cy, way = Math.max(1, Math.hypot(wx, wy)), push = way < 170 ? 84 * Math.pow(1 - way / 170, 2) * orb.play : 0
                    dx += wx / way * push; dy += wy / way * push; turn += side * push * .01
                }
                out += apart * 85
                dx += out * x / far + orb.dragX * orb.play * far / 150
                dy += out * y / far + orb.dragY * orb.play * far / 150
                const c = Math.cos(turn), s = Math.sin(turn)
                ctx.beginPath()
                for (let i = 1; i < 9; i += 2) {
                    const px = p[i] - x, py = p[i + 1] - y, tx = x + dx + px * c - py * s, ty = y + dy + px * s + py * c
                    if (i > 1) ctx.lineTo(tx, ty); else ctx.moveTo(tx, ty)
                }
                ctx.closePath()
                ctx.globalAlpha = Math.min(1, come * 1.6)
                ctx.fillStyle = orb.tones[p[0]]; ctx.fill()
            }
            ctx.globalAlpha = 1
            orbit(true)
        }
    }
}
