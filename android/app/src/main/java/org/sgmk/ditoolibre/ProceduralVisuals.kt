package org.sgmk.ditoolibre

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.random.Random

object ProceduralVisuals {

    val ALL_PREVIEW_KINDS: List<String> = listOf(
        "dingir", "storm_dingir", "petri", "fire", "plankton", "kawaii_slugs",
        "enki", "inanna", "plasma_cosmic", "plasma_copper", "hal9000", "bruce", "starfield",
        "kitt", "oscilloscope", "hal_eye", "biolab_cell", "tape_vu", "outrun_sun",
        "rave_laser", "acid_mandala", "glitch_skull", "bass_woofer", "hypno_tunnel",
    )

    val LIVE_AUDIO_KINDS: Set<String> = setOf(
        "kitt", "oscilloscope", "hal_eye", "biolab_cell", "tape_vu", "outrun_sun",
        "rave_laser", "acid_mandala", "glitch_skull", "bass_woofer", "hypno_tunnel",
    )

    private fun clamp8(v: Double): Int {
        if (!v.isFinite()) return 0
        return v.roundToInt().coerceIn(0, 255)
    }
    private fun clamp01(v: Double): Double = if (!v.isFinite()) 0.0 else v.coerceIn(0.0, 1.0)
    private fun demoLevel(t: Double): Double = (0.5 + 0.45 * sin(t * 2.4)).coerceIn(0.0, 1.0)
    private fun degToRad(deg: Double): Double = deg * PI / 180.0

    private fun rgb(r: Int, g: Int, b: Int): Int =
        ((r.coerceIn(0, 255)) shl 16) or ((g.coerceIn(0, 255)) shl 8) or b.coerceIn(0, 255)

    private fun rOf(c: Int): Int = (c ushr 16) and 0xFF
    private fun gOf(c: Int): Int = (c ushr 8) and 0xFF
    private fun bOf(c: Int): Int = c and 0xFF

    private val PLASMA_COSMIC = intArrayOf(
        rgb(10, 0, 30), rgb(35, 0, 80), rgb(90, 0, 160), rgb(180, 0, 220),
        rgb(255, 20, 140), rgb(255, 90, 20), rgb(255, 210, 0), rgb(80, 255, 160),
        rgb(0, 220, 255), rgb(0, 100, 255), rgb(20, 30, 150), rgb(0, 255, 255),
    )

    private val PLASMA_COPPER = intArrayOf(
        rgb(24, 10, 4), rgb(48, 22, 8), rgb(78, 36, 12), rgb(112, 52, 16),
        rgb(148, 72, 22), rgb(185, 96, 28), rgb(220, 128, 38), rgb(245, 168, 55),
        rgb(195, 105, 32), rgb(130, 58, 18), rgb(85, 38, 12), rgb(42, 18, 6),
    )

    private val FIRE_PAL = intArrayOf(
        rgb(4, 2, 2), rgb(24, 6, 2), rgb(56, 14, 2), rgb(96, 24, 4),
        rgb(145, 40, 6), rgb(195, 65, 8), rgb(235, 105, 12), rgb(255, 155, 22),
        rgb(255, 205, 55), rgb(255, 245, 150), rgb(255, 255, 230),
    )

    private val rng = Random(1984)
    private val fireBuf = DoubleArray(256)
    private val rainY = DoubleArray(16) { rng.nextDouble(0.0, 16.0) }
    private var flashDecay = 0.0

    private var lifeGrid = Array(16) { BooleanArray(16) { rng.nextDouble() < 0.32 } }
    private val lifeAge = Array(16) { IntArray(16) }
    private var prevHash0 = 0
    private var prevHash1 = 0

    private data class Microbe(var x: Double, var y: Double, val vx: Double, val vy: Double, val c: Int)

    private val microbes = listOf(
        rgb(0, 255, 220), rgb(255, 60, 200), rgb(255, 210, 40),
        rgb(60, 255, 110), rgb(80, 170, 255), rgb(255, 110, 40),
    ).map { c ->
        Microbe(
            rng.nextDouble(1.0, 14.0),
            rng.nextDouble(1.0, 14.0),
            rng.nextDouble(-0.35, 0.35),
            rng.nextDouble(-0.35, 0.35),
            c,
        )
    }

    private data class Star(val sx: Double, val sy: Double, val phase: Double, val c: Int)

    private val starTints = intArrayOf(
        rgb(255, 255, 255), rgb(110, 235, 255), rgb(255, 230, 110),
        rgb(195, 140, 255), rgb(140, 255, 210),
    )
    private val stars = (0 until 30).map { i ->
        val rad = 0.45 + 0.55 * ((i * 37) % 100) / 100.0
        val ang = i * 2.399963229728653
        Star(cos(ang) * rad, sin(ang) * rad, (i * 0.61803398875) % 1.0, starTints[i % starTints.size])
    }

    fun renderKind(kind: String, t: Double): IntArray = when (kind) {
        "dingir" -> frameDingir(t)
        "storm_dingir" -> frameStormDingir(t)
        "petri" -> framePetriLife()
        "fire" -> frameFirePit()
        "plankton" -> framePlankton(t)
        "kawaii_slugs" -> frameKawaiiSlugs(t)
        "enki" -> frameEnkiTablet(t)
        "inanna" -> frameInannaStar(t)
        "plasma_cosmic" -> framePlasmaPalette(t, cosmic = true)
        "plasma_copper" -> framePlasmaPalette(t, cosmic = false)
        "hal9000" -> frameHal9000(t, talking = false)
        "bruce" -> frameBruce(t)
        "starfield" -> frameC64Starfield(t)
        "kitt" -> frameKitt(t)
        "oscilloscope" -> frameOscilloscope(t)
        "hal_eye" -> frameHalEye(t)
        "biolab_cell" -> frameBiolabCell(t)
        "tape_vu" -> frameTapeVu(t)
        "outrun_sun" -> frameOutrunSun(t)
        "rave_laser" -> frameRaveLaser(t)
        "acid_mandala" -> frameAcidMandala(t)
        "glitch_skull" -> frameGlitchSkull(t)
        "bass_woofer" -> frameBassWoofer(t)
        "hypno_tunnel" -> frameHypnoTunnel(t)
        else -> frameDingir(t)
    }

    fun renderLiveAudioKind(
        kind: String,
        t: Double,
        c: Double,
        l: Double,
        r: Double,
        kittMode: String = "dynamic",
    ): IntArray = when (kind) {
        "kitt" -> frameKitt(t, level = c, left = l, right = r, cruiseMode = kittMode)
        "oscilloscope" -> frameOscilloscope(t, level = c)
        "hal_eye" -> frameHalEye(t, level = c)
        "biolab_cell" -> frameBiolabCell(t, level = c)
        "tape_vu" -> frameTapeVu(t, level = c)
        "outrun_sun" -> frameOutrunSun(t, level = c)
        "rave_laser" -> frameRaveLaser(t, level = c)
        "acid_mandala" -> frameAcidMandala(t, level = c)
        "glitch_skull" -> frameGlitchSkull(t, level = c)
        "bass_woofer" -> frameBassWoofer(t, level = c)
        "hypno_tunnel" -> frameHypnoTunnel(t, level = c)
        else -> renderKind(kind, t)
    }

    fun framePlasmaPalette(t: Double, cosmic: Boolean = true): IntArray {
        val pal = if (cosmic) PLASMA_COSMIC else PLASMA_COPPER
        val n = pal.size
        val speed = if (cosmic) 2.2 else 1.6
        val pixels = IntArray(256)
        for (y in 0 until 16) {
            for (x in 0 until 16) {
                val v = sin(x * 0.42 + t * speed) +
                    sin(y * 0.42 - t * (speed * 0.8)) +
                    sin((x + y) * 0.28 + t * (speed * 0.65)) +
                    sin(hypot(x - 7.5, y - 7.5) * 0.55 - t * (speed * 1.2))
                val raw = (((v + 4.0) / 8.0) * n).toInt()
                val idx = ((raw % n) + n) % n
                pixels[y * 16 + x] = pal[idx]
            }
        }
        return pixels
    }

    fun frameDingir(t: Double): IntArray {
        val bg = framePlasmaPalette(t * 0.65, cosmic = true)
        val pixels = IntArray(256) { i ->
            val c = bg[i]
            rgb((rOf(c) * 0.22).toInt(), (gOf(c) * 0.22).toInt(), (bOf(c) * 0.24).toInt())
        }
        fun put(x: Int, y: Int, c: Int) {
            if (x in 0..15 && y in 0..15) pixels[y * 16 + x] = c
        }
        val glow = 0.80 + 0.20 * sin(t * 2.6)
        val shaft = rgb((240 * glow).toInt(), (165 * glow).toInt(), (25 * glow).toInt())
        val head = rgb(255, (225 * glow).toInt(), (75 * glow).toInt())
        for (y in 1 until 15) put(7, y, shaft)
        for ((x, y) in listOf(6 to 1, 7 to 1, 8 to 1, 7 to 2)) put(x, y, head)
        for (x in 1 until 15) put(x, 7, shaft)
        for ((x, y) in listOf(1 to 6, 1 to 7, 1 to 8, 2 to 7)) put(x, y, head)
        for (d in -5..5) {
            put(7 + d, 7 + d, shaft)
            put(7 + d, 7 - d, shaft)
        }
        for ((x, y) in listOf(2 to 2, 2 to 3, 3 to 2, 2 to 12, 2 to 11, 3 to 12)) put(x, y, head)
        put(7, 7, rgb(255, 250, 190))
        return pixels
    }

    @Synchronized
    fun frameStormDingir(t: Double): IntArray {
        flashDecay = if (rng.nextDouble() < 0.06) 1.0 else max(0.0, flashDecay - 0.22)
        val fl = flashDecay
        val bg = rgb((6 + 70 * fl).toInt(), (10 + 85 * fl).toInt(), (26 + 110 * fl).toInt())
        val pixels = IntArray(256) { bg }
        for (x in 0 until 16) {
            rainY[x] = (rainY[x] + 0.9 + (x % 3) * 0.25) % 16.0
            val ry = rainY[x].toInt()
            pixels[ry * 16 + x] = rgb(40, 100, 185)
            pixels[((ry + 15) % 16) * 16 + x] = rgb(16, 40, 85)
        }
        val ding = frameDingir(t)
        val vis = 0.22 + 0.78 * fl
        for (i in 0 until 256) {
            val r = rOf(ding[i])
            if (r > 150) {
                val p = pixels[i]
                pixels[i] = rgb(
                    min(255, (rOf(p) + r * vis + 80 * fl).toInt()),
                    min(255, (gOf(p) + gOf(ding[i]) * vis + 80 * fl).toInt()),
                    min(255, (bOf(p) + bOf(ding[i]) * vis + 120 * fl).toInt()),
                )
            }
        }
        return pixels
    }

    @Synchronized
    fun framePetriLife(): IntArray {
        var newGrid = Array(16) { BooleanArray(16) }
        var alive = 0
        for (y in 0 until 16) {
            for (x in 0 until 16) {
                var n = 0
                for (dy in -1..1) {
                    for (dx in -1..1) {
                        if ((dx != 0 || dy != 0) && lifeGrid[(y + dy + 16) % 16][(x + dx + 16) % 16]) n++
                    }
                }
                val nxt = if (lifeGrid[y][x]) n == 2 || n == 3 else n == 3
                newGrid[y][x] = nxt
                if (nxt) {
                    alive++
                    lifeAge[y][x] = min(12, lifeAge[y][x] + 1)
                } else {
                    lifeAge[y][x] = max(0, lifeAge[y][x] - 2)
                }
            }
        }
        var h = 17
        for (y in 0 until 16) {
            var rowMask = 0
            for (x in 0 until 16) if (newGrid[y][x]) rowMask = rowMask or (1 shl x)
            h = h * 31 + rowMask
        }
        if (alive < 6 || h == prevHash0 || h == prevHash1) {
            newGrid = Array(16) { BooleanArray(16) { rng.nextDouble() < 0.34 } }
        }
        prevHash0 = prevHash1
        prevHash1 = h
        lifeGrid = newGrid

        val pixels = IntArray(256)
        for (y in 0 until 16) {
            for (x in 0 until 16) {
                pixels[y * 16 + x] = when {
                    lifeGrid[y][x] -> {
                        val a = lifeAge[y][x]
                        when {
                            a <= 2 -> rgb(180, 255, 255)
                            a <= 5 -> rgb(0, 230, 180)
                            else -> rgb(255, 175, 25)
                        }
                    }
                    lifeAge[y][x] > 0 -> rgb(0, 45, 55)
                    else -> rgb(2, 6, 14)
                }
            }
        }
        return pixels
    }

    @Synchronized
    fun frameFirePit(): IntArray {
        for (x in 0 until 16) fireBuf[15 * 16 + x] = rng.nextDouble(0.65, 1.0)
        for (y in 0 until 15) {
            for (x in 0 until 16) {
                val below = fireBuf[(y + 1) * 16 + x]
                val bl = fireBuf[(y + 1) * 16 + ((x + 15) % 16)]
                val br = fireBuf[(y + 1) * 16 + ((x + 1) % 16)]
                val cool = rng.nextDouble(0.04, 0.14)
                fireBuf[y * 16 + x] = max(0.0, (below * 0.55 + bl * 0.225 + br * 0.225) - cool)
            }
        }
        val n = FIRE_PAL.size - 1
        return IntArray(256) { i -> FIRE_PAL[min(n, (fireBuf[i] * n).toInt())] }
    }

    @Synchronized
    fun framePlankton(t: Double): IntArray {
        val pixels = IntArray(256) { rgb(2, 5, 12) }
        for (m in microbes) {
            m.x = (((m.x + m.vx + 0.12 * sin(t * 2.0 + m.y)) % 16.0) + 16.0) % 16.0
            m.y = (((m.y + m.vy + 0.12 * cos(t * 1.7 + m.x)) % 16.0) + 16.0) % 16.0
            val cr = rOf(m.c)
            val cg = gOf(m.c)
            val cb = bOf(m.c)
            for (y in 0 until 16) {
                for (x in 0 until 16) {
                    val dx = min(abs(x - m.x), 16.0 - abs(x - m.x))
                    val dy = min(abs(y - m.y), 16.0 - abs(y - m.y))
                    val d = hypot(dx, dy)
                    if (d < 2.2) {
                        val fall = max(0.0, 1.0 - d / 2.2).pow(1.6)
                        val p = pixels[y * 16 + x]
                        pixels[y * 16 + x] = rgb(
                            min(255, rOf(p) + (cr * fall).toInt()),
                            min(255, gOf(p) + (cg * fall).toInt()),
                            min(255, bOf(p) + (cb * fall).toInt()),
                        )
                    }
                }
            }
        }
        return pixels
    }

    private val SLUG_BODY = rgb(255, 132, 196)
    private val SLUG_SHINE = rgb(255, 235, 246)
    private val SLUG_BELLY = rgb(255, 205, 230)
    private val SLUG_BLUSH = rgb(255, 42, 126)
    private val SLUG_EYE = rgb(18, 10, 32)
    private val SLUG_BLINK = rgb(148, 56, 108)
    private val SLUG_TIP = rgb(255, 242, 155)

    private fun setPx(buf: IntArray, x: Int, y: Int, c: Int) {
        if (x in 0..15 && y in 0..15) buf[y * 16 + x] = c
    }

    private fun blendPx(buf: IntArray, x: Int, y: Int, c: Int, alpha: Double) {
        if (x !in 0..15 || y !in 0..15) return
        val a = clamp01(alpha)
        val b = buf[y * 16 + x]
        buf[y * 16 + x] = rgb(
            clamp8(rOf(b) * (1.0 - a) + rOf(c) * a),
            clamp8(gOf(b) * (1.0 - a) + gOf(c) * a),
            clamp8(bOf(b) * (1.0 - a) + bOf(c) * a),
        )
    }

    private fun drawHeroSlug(
        buf: IntArray,
        x0: Int,
        baseY: Int,
        facingRight: Boolean,
        squish: Boolean,
        happy: Boolean,
        blinking: Boolean,
        wiggle: Int,
    ) {
        fun put(dx: Int, dy: Int, c: Int) {
            val wx = if (facingRight) x0 + dx else x0 + (6 - dx)
            setPx(buf, wx, baseY + dy, c)
        }

        val tipDyL = if (wiggle == 1) -5 else -4
        val tipDyR = if (wiggle == 2) -5 else -4
        put(4, -3, SLUG_BODY)
        if (tipDyL == -5) put(4, -4, SLUG_BODY)
        put(4, tipDyL, SLUG_TIP)
        put(6, -3, SLUG_BODY)
        if (tipDyR == -5) put(6, -4, SLUG_BODY)
        put(6, tipDyR, SLUG_TIP)

        if (squish) {
            put(2, -3, SLUG_SHINE)
            put(3, -3, SLUG_SHINE)
            for (dx in 1..6) put(dx, -2, SLUG_BODY)
        } else {
            put(2, -2, SLUG_BODY)
            put(3, -2, SLUG_SHINE)
            for (dx in 4..6) put(dx, -2, SLUG_BODY)
        }

        if (!squish) put(0, -1, SLUG_BODY)
        for (dx in 1..3) put(dx, -1, SLUG_BODY)
        put(4, -1, if (happy) rgb(255, 22, 110) else SLUG_BLUSH)
        put(5, -1, if (blinking) SLUG_BLINK else SLUG_EYE)
        put(6, -1, SLUG_BODY)

        if (!squish) put(0, 0, SLUG_BODY)
        for (dx in 1..5) put(dx, 0, SLUG_BELLY)
        put(6, 0, SLUG_BODY)
    }

    fun frameKawaiiSlugs(t: Double): IntArray {
        val period = 6.4
        val u = (((t % period) + period) % period) / period
        val step = (u * 32.0).toInt() % 32
        val buf = IntArray(256)

        for (y in 0 until 14) {
            val sky = rgb(10 + (y * 6) / 13, 8 + (y * 5) / 13, 26 + (y * 10) / 13)
            for (x in 0 until 16) buf[y * 16 + x] = sky
        }

        val moonCol = rgb(255, 240, 175)
        buf[1 * 16 + 1] = moonCol; buf[1 * 16 + 2] = moonCol
        buf[2 * 16 + 1] = moonCol; buf[2 * 16 + 2] = rgb(46, 40, 68)
        buf[3 * 16 + 1] = moonCol; buf[3 * 16 + 2] = moonCol

        blendPx(buf, 9, 1, rgb(255, 236, 140), 0.40 + 0.60 * (0.5 + 0.5 * sin(2.0 * PI * u + 0.2)))
        blendPx(buf, 13, 2, rgb(150, 232, 255), 0.40 + 0.60 * (0.5 + 0.5 * sin(2.0 * PI * u + 2.1)))
        blendPx(buf, 5, 2, rgb(225, 175, 255), 0.40 + 0.60 * (0.5 + 0.5 * sin(2.0 * PI * u + 4.0)))

        val fx = (7.0 + 3.5 * sin(2.0 * PI * (u + 0.38))).roundToInt()
        val fy = (3.8 + 1.0 * sin(4.0 * PI * (u + 0.38))).roundToInt()
        val ffPulse = 0.65 + 0.35 * sin(2.0 * PI * u * 3.0)
        blendPx(buf, fx + 1, fy, rgb(190, 175, 70), 0.30 * ffPulse)
        blendPx(buf, fx, fy + 1, rgb(190, 175, 70), 0.25 * ffPulse)
        blendPx(buf, fx, fy, rgb(255, 246, 135), 0.55 + 0.45 * ffPulse)

        for (x in 0 until 16) {
            buf[14 * 16 + x] = if (x % 2 == 0) rgb(64, 178, 86) else rgb(36, 132, 62)
            buf[15 * 16 + x] = if (x % 3 == 1) rgb(26, 86, 42) else rgb(18, 64, 30)
        }
        for (x in 5 until 10) {
            buf[13 * 16 + x] = if (x in 6..8) rgb(76, 194, 96) else rgb(46, 154, 72)
        }
        buf[14 * 16 + 2] = rgb(255, 215, 110)

        buf[13 * 16 + 14] = rgb(245, 232, 200)
        buf[12 * 16 + 13] = rgb(238, 56, 88)
        buf[12 * 16 + 14] = rgb(255, 248, 242)
        buf[12 * 16 + 15] = rgb(238, 56, 88)
        buf[11 * 16 + 14] = rgb(238, 56, 88)

        val x0: Int
        val facingRight: Boolean
        val squish: Boolean
        val happy: Boolean
        val blinking: Boolean
        val wiggle: Int

        if (step <= 11) {
            x0 = step / 2
            facingRight = true
            squish = step % 2 == 1
            happy = false
            blinking = step == 7
            wiggle = (step % 2) + 1
        } else if (step <= 16) {
            x0 = 6
            facingRight = true
            squish = step == 13 || step == 15
            happy = true
            blinking = step == 14
            wiggle = if (step % 2 == 0) 1 else 2
        } else if (step <= 28) {
            x0 = 6 - (step - 17) / 2
            facingRight = false
            squish = (step - 17) % 2 == 1
            happy = false
            blinking = step == 24
            wiggle = (step % 2) + 1
        } else {
            x0 = 0
            facingRight = step >= 30
            squish = step == 30
            happy = false
            blinking = step == 29
            wiggle = if (step == 31) 1 else 2
        }

        val baseY = if (x0 in 2..5) 12 else 13

        if (step in 1..15) {
            val tailEdge = x0 + (if (squish) 1 else 0)
            for (tx in max(0, tailEdge - 4) until tailEdge) {
                val dist = tailEdge - tx
                val fade = max(0.22, 0.85 - dist * 0.18)
                val ty = if (tx in 5..9) 12 else 13
                val tint = if (tx % 2 == 0) rgb(165, 248, 255) else rgb(255, 190, 238)
                blendPx(buf, tx, ty, tint, fade)
            }
        } else if (step in 18..30) {
            val tailRight = x0 + (if (squish) 5 else 6)
            for (tx in (tailRight + 1) until min(13, tailRight + 5)) {
                val dist = tx - tailRight
                val fade = max(0.22, 0.85 - dist * 0.18)
                val ty = if (tx in 5..9) 12 else 13
                val tint = if (tx % 2 == 0) rgb(165, 248, 255) else rgb(255, 190, 238)
                blendPx(buf, tx, ty, tint, fade)
            }
        }

        drawHeroSlug(buf, x0, baseY, facingRight, squish, happy, blinking, wiggle)

        if (step == 13 || step == 14 || step == 15) {
            val hy = 6 - (step - 13)
            val hx = 11
            val heartC = rgb(255, 68, 142)
            val hiC = rgb(255, 210, 230)
            setPx(buf, hx, hy, heartC)
            setPx(buf, hx + 2, hy, heartC)
            setPx(buf, hx, hy + 1, hiC)
            setPx(buf, hx + 1, hy + 1, heartC)
            setPx(buf, hx + 2, hy + 1, heartC)
            setPx(buf, hx + 1, hy + 2, heartC)
        } else if (step == 16) {
            blendPx(buf, 11, 3, rgb(255, 145, 200), 0.7)
            blendPx(buf, 13, 3, rgb(255, 235, 150), 0.7)
        }

        return buf
    }

    private val SLUG_BODY = rgb(255, 132, 196)
    private val SLUG_SHINE = rgb(255, 235, 246)
    private val SLUG_BELLY = rgb(255, 205, 230)
    private val SLUG_BLUSH = rgb(255, 42, 126)
    private val SLUG_EYE = rgb(18, 10, 32)
    private val SLUG_BLINK = rgb(148, 56, 108)
    private val SLUG_TIP = rgb(255, 242, 155)

    private fun setPx(buf: IntArray, x: Int, y: Int, c: Int) {
        if (x in 0..15 && y in 0..15) buf[y * 16 + x] = c
    }

    private fun blendPx(buf: IntArray, x: Int, y: Int, c: Int, alpha: Double) {
        if (x !in 0..15 || y !in 0..15) return
        val a = clamp01(alpha)
        val b = buf[y * 16 + x]
        buf[y * 16 + x] = rgb(
            clamp8(rOf(b) * (1.0 - a) + rOf(c) * a),
            clamp8(gOf(b) * (1.0 - a) + gOf(c) * a),
            clamp8(bOf(b) * (1.0 - a) + bOf(c) * a),
        )
    }

    private fun drawHeroSlug(
        buf: IntArray,
        x0: Int,
        baseY: Int,
        facingRight: Boolean,
        squish: Boolean,
        happy: Boolean,
        blinking: Boolean,
        wiggle: Int,
    ) {
        fun put(dx: Int, dy: Int, c: Int) {
            val wx = if (facingRight) x0 + dx else x0 + (6 - dx)
            setPx(buf, wx, baseY + dy, c)
        }

        val tipDyL = if (wiggle == 1) -5 else -4
        val tipDyR = if (wiggle == 2) -5 else -4
        put(4, -3, SLUG_BODY)
        if (tipDyL == -5) put(4, -4, SLUG_BODY)
        put(4, tipDyL, SLUG_TIP)
        put(6, -3, SLUG_BODY)
        if (tipDyR == -5) put(6, -4, SLUG_BODY)
        put(6, tipDyR, SLUG_TIP)

        if (squish) {
            put(2, -3, SLUG_SHINE)
            put(3, -3, SLUG_SHINE)
            for (dx in 1..6) put(dx, -2, SLUG_BODY)
        } else {
            put(2, -2, SLUG_BODY)
            put(3, -2, SLUG_SHINE)
            for (dx in 4..6) put(dx, -2, SLUG_BODY)
        }

        if (!squish) put(0, -1, SLUG_BODY)
        for (dx in 1..3) put(dx, -1, SLUG_BODY)
        put(4, -1, if (happy) rgb(255, 22, 110) else SLUG_BLUSH)
        put(5, -1, if (blinking) SLUG_BLINK else SLUG_EYE)
        put(6, -1, SLUG_BODY)

        if (!squish) put(0, 0, SLUG_BODY)
        for (dx in 1..5) put(dx, 0, SLUG_BELLY)
        put(6, 0, SLUG_BODY)
    }

    fun frameKawaiiSlugs(t: Double): IntArray {
        val period = 6.4
        val u = (((t % period) + period) % period) / period
        val step = (u * 32.0).toInt() % 32
        val buf = IntArray(256)

        for (y in 0 until 14) {
            val sky = rgb(10 + (y * 6) / 13, 8 + (y * 5) / 13, 26 + (y * 10) / 13)
            for (x in 0 until 16) buf[y * 16 + x] = sky
        }

        val moonCol = rgb(255, 240, 175)
        buf[1 * 16 + 1] = moonCol; buf[1 * 16 + 2] = moonCol
        buf[2 * 16 + 1] = moonCol; buf[2 * 16 + 2] = rgb(46, 40, 68)
        buf[3 * 16 + 1] = moonCol; buf[3 * 16 + 2] = moonCol

        blendPx(buf, 9, 1, rgb(255, 236, 140), 0.40 + 0.60 * (0.5 + 0.5 * sin(2.0 * PI * u + 0.2)))
        blendPx(buf, 13, 2, rgb(150, 232, 255), 0.40 + 0.60 * (0.5 + 0.5 * sin(2.0 * PI * u + 2.1)))
        blendPx(buf, 5, 2, rgb(225, 175, 255), 0.40 + 0.60 * (0.5 + 0.5 * sin(2.0 * PI * u + 4.0)))

        val fx = (7.0 + 3.5 * sin(2.0 * PI * (u + 0.38))).roundToInt()
        val fy = (3.8 + 1.0 * sin(4.0 * PI * (u + 0.38))).roundToInt()
        val ffPulse = 0.65 + 0.35 * sin(2.0 * PI * u * 3.0)
        blendPx(buf, fx + 1, fy, rgb(190, 175, 70), 0.30 * ffPulse)
        blendPx(buf, fx, fy + 1, rgb(190, 175, 70), 0.25 * ffPulse)
        blendPx(buf, fx, fy, rgb(255, 246, 135), 0.55 + 0.45 * ffPulse)

        for (x in 0 until 16) {
            buf[14 * 16 + x] = if (x % 2 == 0) rgb(64, 178, 86) else rgb(36, 132, 62)
            buf[15 * 16 + x] = if (x % 3 == 1) rgb(26, 86, 42) else rgb(18, 64, 30)
        }
        for (x in 5 until 10) {
            buf[13 * 16 + x] = if (x in 6..8) rgb(76, 194, 96) else rgb(46, 154, 72)
        }
        buf[14 * 16 + 2] = rgb(255, 215, 110)

        buf[13 * 16 + 14] = rgb(245, 232, 200)
        buf[12 * 16 + 13] = rgb(238, 56, 88)
        buf[12 * 16 + 14] = rgb(255, 248, 242)
        buf[12 * 16 + 15] = rgb(238, 56, 88)
        buf[11 * 16 + 14] = rgb(238, 56, 88)

        val x0: Int
        val facingRight: Boolean
        val squish: Boolean
        val happy: Boolean
        val blinking: Boolean
        val wiggle: Int

        if (step <= 11) {
            x0 = step / 2
            facingRight = true
            squish = step % 2 == 1
            happy = false
            blinking = step == 7
            wiggle = (step % 2) + 1
        } else if (step <= 16) {
            x0 = 6
            facingRight = true
            squish = step == 13 || step == 15
            happy = true
            blinking = step == 14
            wiggle = if (step % 2 == 0) 1 else 2
        } else if (step <= 28) {
            x0 = 6 - (step - 17) / 2
            facingRight = false
            squish = (step - 17) % 2 == 1
            happy = false
            blinking = step == 24
            wiggle = (step % 2) + 1
        } else {
            x0 = 0
            facingRight = step >= 30
            squish = step == 30
            happy = false
            blinking = step == 29
            wiggle = if (step == 31) 1 else 2
        }

        val baseY = if (x0 in 2..5) 12 else 13

        if (step in 1..15) {
            val tailEdge = x0 + (if (squish) 1 else 0)
            for (tx in max(0, tailEdge - 4) until tailEdge) {
                val dist = tailEdge - tx
                val fade = max(0.22, 0.85 - dist * 0.18)
                val ty = if (tx in 5..9) 12 else 13
                val tint = if (tx % 2 == 0) rgb(165, 248, 255) else rgb(255, 190, 238)
                blendPx(buf, tx, ty, tint, fade)
            }
        } else if (step in 18..30) {
            val tailRight = x0 + (if (squish) 5 else 6)
            for (tx in (tailRight + 1) until min(13, tailRight + 5)) {
                val dist = tx - tailRight
                val fade = max(0.22, 0.85 - dist * 0.18)
                val ty = if (tx in 5..9) 12 else 13
                val tint = if (tx % 2 == 0) rgb(165, 248, 255) else rgb(255, 190, 238)
                blendPx(buf, tx, ty, tint, fade)
            }
        }

        drawHeroSlug(buf, x0, baseY, facingRight, squish, happy, blinking, wiggle)

        if (step == 13 || step == 14 || step == 15) {
            val hy = 6 - (step - 13)
            val hx = 11
            val heartC = rgb(255, 68, 142)
            val hiC = rgb(255, 210, 230)
            setPx(buf, hx, hy, heartC)
            setPx(buf, hx + 2, hy, heartC)
            setPx(buf, hx, hy + 1, hiC)
            setPx(buf, hx + 1, hy + 1, heartC)
            setPx(buf, hx + 2, hy + 1, heartC)
            setPx(buf, hx + 1, hy + 2, heartC)
        } else if (step == 16) {
            blendPx(buf, 11, 3, rgb(255, 145, 200), 0.7)
            blendPx(buf, 13, 3, rgb(255, 235, 150), 0.7)
        }

        return buf
    }

    fun frameEnkiTablet(t: Double): IntArray {
        val pixels = IntArray(256) { rgb(52, 26, 12) }
        fun put(x: Int, y: Int, c: Int) {
            if (x in 0..15 && y in 0..15) pixels[y * 16 + x] = c
        }
        val border = rgb(92, 48, 22)
        for (i in 0 until 16) {
            put(i, 0, border); put(i, 15, border); put(0, i, border); put(15, i, border)
        }
        val pulse = 0.75 + 0.25 * sin(t * 2.8)
        val glyph = rgb((255 * pulse).toInt(), (185 * pulse).toInt(), 45)
        val pts = listOf(
            2 to 2, 3 to 2, 4 to 2, 3 to 3, 3 to 4, 3 to 5, 3 to 6,
            6 to 4, 7 to 3, 7 to 5, 8 to 2, 8 to 6, 9 to 4,
            11 to 2, 11 to 3, 12 to 3, 13 to 3, 11 to 5, 11 to 6, 12 to 6, 13 to 6,
        )
        for ((x, y) in pts) put(x, y, glyph)
        for (x in 2 until 14) put(x, 8, rgb(22, 10, 4))
        for (x in 1 until 15) {
            put(x, 10 + sin(x * 0.65 - t * 3.5).roundToInt(), rgb(0, 225, 255))
            put(x, 13 + cos(x * 0.65 - t * 3.0).roundToInt(), rgb(20, 140, 210))
        }
        return pixels
    }

    fun frameInannaStar(t: Double): IntArray {
        val pixels = IntArray(256) { rgb(16, 4, 24) }
        val rot = t * 0.7
        val pulse = 0.75 + 0.25 * sin(t * 4.0)
        for (y in 0 until 16) {
            for (x in 0 until 16) {
                val dx = x - 7.5
                val dy = y - 7.5
                val r = hypot(dx, dy)
                val ang = atan2(dy, dx) + rot
                val starR = 4.2 + 2.6 * cos(8.0 * ang)
                when {
                    r < 1.8 -> pixels[y * 16 + x] = rgb(255, 245, 160)
                    r <= starR -> pixels[y * 16 + x] =
                        if (r < 3.6) rgb(255, (175 * pulse).toInt(), 20) else rgb((235 * pulse).toInt(), 25, 65)
                    abs(r - 7.1) < 0.55 -> pixels[y * 16 + x] = rgb(120, 85, 20)
                }
            }
        }
        return pixels
    }

    fun frameHal9000(t: Double, talking: Boolean = false): IntArray {
        val pixels = IntArray(256) { rgb(2, 2, 4) }
        val voice = if (talking) {
            min(1.15, 0.55 + 0.45 * abs(sin(t * 15.0) * cos(t * 6.7) + 0.35 * sin(t * 23.0)))
        } else {
            0.72 + 0.18 * sin(t * 2.4)
        }
        for (y in 0 until 16) {
            for (x in 0 until 16) {
                val dx = x - 7.5
                val dy = y - 7.5
                val r = hypot(dx, dy)
                var c = when {
                    r > 7.5 -> rgb(6, 6, 10)
                    r > 6.1 -> {
                        val shine = max(0.0, (-dx - dy) / 10.0)
                        val v = (75 + 115 * shine).toInt()
                        rgb(v, v, min(255, v + 12))
                    }
                    r > 5.3 -> rgb(12, 4, 4)
                    else -> {
                        val norm = r / 5.3
                        when {
                            r < 1.25 -> rgb(255, min(255, (220 * voice).toInt()), min(255, (110 * voice).toInt()))
                            r < 2.3 -> rgb(255, min(170, (95 * voice).toInt()), 0)
                            else -> rgb(min(255, max(28, ((1.0 - norm * 0.82) * 255 * voice).toInt())), 0, 0)
                        }
                    }
                }
                if (r <= 5.3 && dx in -3.6..-1.6 && dy in -3.6..-1.6 && abs(r - 3.3) < 0.75) {
                    c = rgb(min(255, rOf(c) + 65), min(255, gOf(c) + 55), min(255, bOf(c) + 55))
                }
                pixels[y * 16 + x] = c
            }
        }
        return pixels
    }

    private val BRUCE_PAL = intArrayOf(
        rgb(64, 128, 210),
        rgb(0, 0, 0),
        rgb(251, 188, 108),
        rgb(165, 115, 55),
    )

    // Authentic 1984 Datasoft C64 Bruce Lee flying kick frames (pixel-identical to assets/sprites/c64_bruce_kick.gif)
    private val BRUCE_FRAMES = arrayOf(
        "0000000000000000000000000000000000000000000000000000011200000000000001212000000000000022200000000000022200000000000002212201000000000211222100000000001110000000000000101100000000000010010000000000001001000000333311133111333333333333333333333333333333333333",
        "0000000000000000000000000000000000000000000000000000000000000000000000011220000000000001122000000000000222000000000000222000000000000022200000000000111210000000000001111000000000000011000000000000011000000000333331333333333333333333333333333333333333333333",
        "0000000000000000000000000000000000000000000000000000000000000000000000001122000000000000112200000000022222200000000002022220000000000202222000000000010110210000000000111000000000000011011000000000100000100000333333333311333333333333333333333333333333333333",
        "0000000000000000000000000000000000000011110000000000001221000000000000122200000000000022220000000000022222200000000012011021000000001001100100000000000110000000000000011000000000000001100000000000001111000000333333333333333333333333333333333333333333333333",
        "0000000000000000000000000000000000000001100000000000001111000000000000111100000000001002200100000000122222210000000020022002000000000001100000000000011111100000000011000011000000000010010000000000000000000000333333333333333333333333333333333333333333333333",
        "0000000000000000000000000000000000011000000000000012212000000000001222200000000000002222222000000002222220100000000202211000000000020211110000000001011111100000000011000110000000001111110000000000000000000000333333333333333333333333333333333333333333333333",
        "0000000000000000000000000000000000000000000000000011000000000000122120000000000012222220000000000222222220000000220221200000000020022211111111111100111110000110000011000000000000001111111000000000000000000000333333333333333333333333333333333333333333333333",
        "0000000000000000000000000000000000000000000000000011000000000000122120000000000012222220000000000222222220000000220221200000000020022211111111111100111110000110000011000000000000001111111000000000000000000000333333333333333333333333333333333333333333333333",
        "0000000000000000000000000000000000001001100100000000111111110000000020111102000000002202202200000000022222200000000000022000000000000001100000000000000110000000000000011000000000000001100000000000001001000000333333333333333333333333333333333333333333333333",
        "0000000000000000000000000000000000000000000000000000011200000000000001212000000000000022200000000000022200000000000002212201000000000211222100000000001110000000000000101100000000000010010000000000001001000000333311133111333333333333333333333333333333333333",
    )

    fun frameBruce(t: Double): IntArray {
        val rawIdx = (t * 7.0).toInt()
        val idx = ((rawIdx % BRUCE_FRAMES.size) + BRUCE_FRAMES.size) % BRUCE_FRAMES.size
        val encoded = BRUCE_FRAMES[idx]
        return IntArray(256) { i -> BRUCE_PAL[encoded[i] - '0'] }
    }

    fun frameC64Starfield(t: Double): IntArray {
        val rs = IntArray(256) { 3 }
        val gs = IntArray(256) { 5 }
        val bs = IntArray(256) { 18 }
        val corePulse = 0.5 + 0.5 * sin(t * 2.4)
        for (y in 6 until 10) {
            for (x in 6 until 10) {
                val d = hypot(x - 7.5, y - 7.5)
                if (d < 2.2) {
                    val g = max(0.0, 1.0 - d / 2.2) * (0.28 + 0.22 * corePulse)
                    val idx = y * 16 + x
                    rs[idx] = min(255, rs[idx] + (35 * g).toInt())
                    gs[idx] = min(255, gs[idx] + (65 * g).toInt())
                    bs[idx] = min(255, bs[idx] + (140 * g).toInt())
                }
            }
        }
        val speed = 0.52
        for (st in stars) {
            val phase = (((t * speed + st.phase) % 0.94) + 0.94) % 0.94
            val z = 1.0 - phase
            if (z < 0.06) continue
            val invZ = 1.0 / (z * 1.15)
            val ix = (7.5 + st.sx * invZ * 2.1).roundToInt()
            val iy = (7.5 + st.sy * invZ * 2.1).roundToInt()
            val bright = (1.05 - z).pow(1.25).coerceIn(0.08, 1.0)
            val tr = rOf(st.c)
            val tg = gOf(st.c)
            val tb = bOf(st.c)
            if (z < 0.68) {
                val invZt = 1.0 / ((z + 0.11) * 1.15)
                val tx = (7.5 + st.sx * invZt * 2.1).roundToInt()
                val ty = (7.5 + st.sy * invZt * 2.1).roundToInt()
                if (tx in 0..15 && ty in 0..15 && (tx != ix || ty != iy)) {
                    val mul = bright * 0.42
                    val tidx = ty * 16 + tx
                    rs[tidx] = min(255, max(rs[tidx], (tr * mul).toInt()))
                    gs[tidx] = min(255, max(gs[tidx], (tg * mul).toInt()))
                    bs[tidx] = min(255, max(bs[tidx], (tb * mul).toInt()))
                }
            }
            if (ix in 0..15 && iy in 0..15) {
                val idx = iy * 16 + ix
                rs[idx] = min(255, max(rs[idx], (tr * bright).toInt()))
                gs[idx] = min(255, max(gs[idx], (tg * bright).toInt()))
                bs[idx] = min(255, max(bs[idx], (tb * bright).toInt()))
            }
        }
        return IntArray(256) { i -> rgb(rs[i], gs[i], bs[i]) }
    }

    fun frameKitt(
        t: Double,
        level: Double? = null,
        left: Double? = null,
        right: Double? = null,
        cruiseMode: String = "normal",
    ): IntArray {
        val cLvl = if (level == null) {
            val syllable = abs(sin(t * 7.8) * 0.65 + sin(t * 13.4) * 0.35)
            val gate = 0.25 + 0.75 * max(0.0, sin(t * 1.9 + 0.4 * sin(t * 0.7)))
            (syllable * gate).coerceIn(0.05, 1.0)
        } else {
            level.coerceIn(0.0, 1.0)
        }
        val lLvl = if (left == null) cLvl * 0.68 else min(1.0, left.coerceIn(0.0, 1.0) * 0.78)
        val rLvl = if (right == null) cLvl * 0.68 else min(1.0, right.coerceIn(0.0, 1.0) * 0.78)

        val buf = IntArray(256)
        val podRows = arrayOf(
            1 to rgb(230, 190, 20),
            4 to rgb(230, 190, 20),
            7 to rgb(235, 22, 28),
            10 to rgb(235, 22, 28),
            13 to rgb(235, 22, 28),
        )
        val podXs = intArrayOf(1, 2, 13, 14)
        for ((y0, col) in podRows) {
            for (dy in 0..1) {
                for (x in podXs) {
                    buf[(y0 + dy) * 16 + x] = col
                }
            }
        }

        fun drawVoiceCol(xs: IntArray, amp: Double) {
            val reach = (amp * 5.0).roundToInt()
            for (y in 0 until 11) {
                val dist = abs(y - 5)
                val color = if (amp > 0.03 && dist <= reach) {
                    when {
                        dist == 0 -> rgb(255, 65, 45)
                        dist == reach && amp < 0.92 -> rgb(165, 0, 10)
                        else -> rgb(255, 0, 10)
                    }
                } else {
                    rgb(16, 0, 2)
                }
                for (x in xs) {
                    buf[y * 16 + x] = color
                }
            }
        }

        drawVoiceCol(intArrayOf(5), lLvl)
        drawVoiceCol(intArrayOf(7, 8), cLvl)
        drawVoiceCol(intArrayOf(10), rLvl)

        val mode = cruiseMode.trim().lowercase()
        val activeMode = if (mode == "dynamic") {
            when {
                cLvl >= 0.80 -> "pursuit"
                cLvl >= 0.48 -> "auto"
                else -> "normal"
            }
        } else {
            mode
        }
        val (sideCol, lensCol) = when (activeMode) {
            "pursuit" -> rgb(255, 45, 35) to rgb(255, 22, 24)
            "auto" -> rgb(255, 195, 20) to rgb(255, 175, 15)
            else -> rgb(185, 210, 35) to rgb(35, 230, 60)
        }
        for (y in 12..13) {
            buf[y * 16 + 5] = sideCol
            for (x in 7..10) buf[y * 16 + x] = lensCol
        }
        for (y in 14..15) {
            buf[y * 16 + 5] = rgb(20, 22, 18)
            for (x in 7..10) buf[y * 16 + x] = rgb(20, 18, 20)
        }
        return buf
    }

    fun buildSoundReactiveTestFrames(): List<Pair<IntArray, Int>> {
        val frames = ArrayList<Pair<IntArray, Int>>(16)
        for (level in 0 until 16) {
            val px = IntArray(256) { rgb(2, 2, 10) }
            for (x in 0..level) {
                px[x] = if (x == level) rgb(255, 255, 255) else rgb(0, 95, 130)
            }
            for (x in 0 until 16) {
                val dist = abs(x - 7.5) / 7.5
                val wave = 1.0 - 0.55 * dist.pow(1.35) + 0.12 * sin(x * 1.15 + level * 0.55)
                val colH = (1.0 + level * 0.88 * wave).roundToInt().coerceIn(1, 14)
                for (step in 0 until colH) {
                    val y = 15 - step
                    if (y <= 1) continue
                    val ratio = step / 13.0
                    val color = when {
                        level >= 11 && step >= colH - 2 && dist < 0.35 -> rgb(255, 245, 190)
                        ratio < 0.28 -> rgb(255, 35, 65)
                        ratio < 0.56 -> rgb(255, 155, 20)
                        ratio < 0.80 -> rgb(35, 245, 130)
                        else -> rgb(0, 235, 255)
                    }
                    px[y * 16 + x] = color
                }
            }
            frames.add(px to 500)
        }
        return frames
    }

    fun buildKittReactiveFrames(): List<Pair<IntArray, Int>> {
        val frames = ArrayList<Pair<IntArray, Int>>(16)
        frames.add(frameKitt(0.0, level = 0.0, left = 0.0, right = 0.0, cruiseMode = "normal") to 500)
        val podXs = intArrayOf(1, 2, 13, 14)
        val podRedRows = intArrayOf(7, 8, 10, 11, 13, 14)
        for (i in 1 until 16) {
            val lv = min(1.0, (i / 14.5).pow(0.80))
            val side = min(1.0, lv * 0.96)
            val px = frameKitt(i * 0.25, level = lv, left = side, right = side, cruiseMode = "dynamic")
            if (i == 14) {
                for (y in 4..6) for (x in 7..8) px[y * 16 + x] = rgb(255, 110, 60)
            } else if (i == 15) {
                for (y in 4..6) for (x in 7..8) px[y * 16 + x] = rgb(255, 140, 80)
                for (y in podRedRows) for (x in podXs) px[y * 16 + x] = rgb(255, 50, 42)
            }
            frames.add(px to 500)
        }
        return frames
    }

    fun frameOscilloscope(t: Double, level: Double? = null): IntArray {
        val lv = level?.coerceIn(0.0, 1.0) ?: demoLevel(t)
        val buf = IntArray(256)
        for (y in 0 until 16) {
            for (x in 0 until 16) {
                var r = 2; var g = 11; var b = 5
                if (x == 7 || y == 7) {
                    r = 6; g = 36; b = 14
                    if ((x == 7 && y % 4 == 3) || (y == 7 && x % 4 == 3)) {
                        r = 12; g = 58; b = 22
                    }
                }
                buf[y * 16 + x] = rgb(r, g, b)
            }
        }
        val amp = lv * 6.3
        val phase = lv * 2.6 + t * 2.4
        val ys = DoubleArray(16)
        for (x in 0 until 16) {
            ys[x] = if (lv <= 0.02) {
                7.5
            } else {
                val w = sin(x * 0.62 + phase) + (0.45 * lv) * sin(x * 1.45 - phase * 1.55)
                val norm = (w / (1.0 + 0.35 * lv)).coerceIn(-1.0, 1.0)
                (7.5 + amp * norm).coerceIn(1.0, 14.0)
            }
        }
        fun putBlend(x: Int, y: Int, col: Int) {
            if (x in 0..15 && y in 0..15) {
                val idx = y * 16 + x
                val p = buf[idx]
                buf[idx] = rgb(max(rOf(p), rOf(col)), max(gOf(p), gOf(col)), max(bOf(p), bOf(col)))
            }
        }
        for (x in 0 until 16) {
            val yCur = ys[x]
            val yPrev = if (x > 0) ys[x - 1] else yCur
            val yLo = min(yCur, yPrev).roundToInt()
            val yHi = max(yCur, yPrev).roundToInt()
            val yCenter = yCur.roundToInt()
            for (y in yLo..yHi) {
                val col = when {
                    lv >= 0.72 && (y <= 2 || y >= 13) -> rgb(255, 200, 50)
                    lv >= 0.72 && y == yCenter -> rgb(210, 255, 175)
                    y == yCenter -> if (lv > 0.02) rgb(55, 255, 115) else rgb(40, 205, 85)
                    else -> rgb(20, 195, 75)
                }
                putBlend(x, y, col)
            }
            val halo = if (lv > 0.1) rgb(10, 82, 34) else rgb(8, 48, 22)
            putBlend(x, yCenter - 1, halo)
            putBlend(x, yCenter + 1, halo)
        }
        when {
            lv >= 0.85 -> { buf[13] = rgb(255, 55, 30); buf[14] = rgb(255, 95, 55) }
            lv >= 0.60 -> { buf[13] = rgb(210, 130, 18); buf[14] = rgb(255, 185, 30) }
            else -> { buf[13] = rgb(24, 10, 5); buf[14] = rgb(34, 12, 6) }
        }
        return buf
    }

    fun frameHalEye(t: Double, level: Double? = null): IntArray {
        val lv = level?.coerceIn(0.0, 1.0) ?: demoLevel(t)
        val buf = IntArray(256)
        val irisR = 1.3 + lv * 4.25
        val power = 0.28 + 0.92 * lv
        for (y in 0 until 16) {
            for (x in 0 until 16) {
                val dx = x - 7.5
                val dy = y - 7.5
                val r = hypot(dx, dy)
                var rc: Int; var gc: Int; var bc: Int
                if (r > 7.55) {
                    rc = 3; gc = 3; bc = 6
                } else if (r > 5.85) {
                    val shine = max(0.0, (-dx - dy) / 10.2)
                    val v = (62 + 125 * shine).toInt()
                    val glare = if (r < 6.45) (65 * max(0.0, lv - 0.65) / 0.35).toInt() else 0
                    rc = min(255, v + glare); gc = v; bc = min(255, v + 14)
                } else if (r > 5.35) {
                    val glare = (50 * max(0.0, lv - 0.65) / 0.35).toInt()
                    rc = 16 + glare; gc = 4; bc = 5
                } else {
                    if (lv <= 0.02) {
                        if (r < 1.15) { rc = 140; gc = 8; bc = 10 }
                        else if (r < 2.2) { rc = 42; gc = 2; bc = 4 }
                        else { rc = 8; gc = 2; bc = 3 }
                    } else if (r <= irisR) {
                        val norm = r / max(0.5, irisR)
                        val coreR = 0.8 + lv * 1.15
                        if (r < coreR) {
                            rc = 255
                            gc = clamp8(120 + 125 * lv.pow(1.1))
                            bc = clamp8(35 + 150 * max(0.0, (lv - 0.45) / 0.55))
                        } else if (norm < 0.55) {
                            rc = 255
                            gc = clamp8(40 + 115 * power * (1.0 - norm))
                            bc = clamp8(12 * lv)
                        } else {
                            val fall = max(0.15, 1.0 - (norm - 0.55) / 0.45)
                            rc = clamp8(255 * fall * (0.65 + 0.35 * lv))
                            gc = clamp8(15 * lv * fall)
                            bc = 4
                        }
                    } else {
                        val edgeDist = r - irisR
                        val bloom = max(0.0, 1.0 - edgeDist / 1.4) * (0.25 + 0.5 * lv)
                        rc = clamp8(10 + 90 * bloom); gc = 2; bc = 4
                    }
                    if (dx in -3.6..-1.5 && dy in -3.6..-1.5 && abs(r - 3.2) < 0.72) {
                        rc = min(255, rc + 68); gc = min(255, gc + 62); bc = min(255, bc + 68)
                    }
                }
                buf[y * 16 + x] = rgb(rc, gc, bc)
            }
        }
        return buf
    }

    fun frameBiolabCell(t: Double, level: Double? = null): IntArray {
        val lv = level?.coerceIn(0.0, 1.0) ?: demoLevel(t)
        val buf = IntArray(256)
        val sep: Double; val radius: Double; val stretchX: Double
        if (lv < 0.48) {
            sep = 0.0; radius = 2.4 + lv * 3.1; stretchX = 1.0 + lv * 0.75
        } else {
            val frac = (lv - 0.48) / 0.52
            sep = frac * 3.9; radius = 3.6 - 0.55 * frac; stretchX = 1.15 - 0.15 * frac
        }
        val centers = if (sep == 0.0) doubleArrayOf(7.5) else doubleArrayOf(7.5 - sep, 7.5 + sep)
        for (y in 0 until 16) {
            for (x in 0 until 16) {
                var rc = 2; var gc = 5; var bc = 14
                if (lv >= 0.78 && (((x == 2 || x == 13) && (y == 2 || y == 13)) ||
                        (lv > 0.92 && (x == 7 || x == 8) && (y == 1 || y == 14)))) {
                    rc = 90; gc = 235; bc = 190
                }
                for (cx in centers) {
                    val d = hypot((x - cx) / stretchX, y - 7.5)
                    if (d <= radius + 1.0) {
                        val ringD = abs(d - radius)
                        if (ringD < 0.78) {
                            val mInt = (1.0 - ringD / 0.78) * (0.45 + 0.55 * lv)
                            rc = max(rc, clamp8(20 * mInt + (if (lv >= 0.85) 90.0 else 0.0)))
                            gc = max(gc, clamp8(255 * mInt))
                            bc = max(bc, clamp8(215 * mInt))
                        }
                        if (d < radius) {
                            val cyto = max(0.0, 1.0 - d / radius)
                            rc = max(rc, clamp8(12 + 35 * lv * cyto))
                            gc = max(gc, clamp8((45 + 115 * lv) * cyto))
                            bc = max(bc, clamp8((65 + 110 * lv) * cyto))
                        }
                        val nucR = 1.15 + 0.55 * lv
                        if (d <= nucR) {
                            val nf = max(0.25, 1.0 - d / max(0.5, nucR))
                            rc = max(rc, clamp8(165 + 90 * lv))
                            gc = max(gc, clamp8(25 + (if (lv >= 0.82) 175 * nf else 25 * lv)))
                            bc = max(bc, clamp8(145 + 95 * lv))
                        }
                    }
                }
                buf[y * 16 + x] = rgb(rc, gc, bc)
            }
        }
        return buf
    }

    fun frameTapeVu(t: Double, level: Double? = null): IntArray {
        val lv = level?.coerceIn(0.0, 1.0) ?: demoLevel(t)
        val buf = IntArray(256) { rgb(12, 11, 18) }
        val dialBright = 0.72 + 0.28 * lv
        for (y in 1..10) {
            for (x in 1..14) {
                val vign = 1.0 - 0.18 * (abs(x - 7.5) / 7.0)
                buf[y * 16 + x] = rgb(
                    clamp8(72 * dialBright * vign),
                    clamp8(48 * dialBright * vign),
                    clamp8(14 * dialBright * vign),
                )
            }
        }
        val px0 = 7.5; val py0 = 13.0
        for (step in 0 until 45) {
            val ang = degToRad(-42.0 + (step / 44.0) * 84.0)
            val sx = (px0 + 9.2 * sin(ang)).roundToInt()
            val sy = (py0 - 9.2 * cos(ang)).roundToInt()
            if (sx in 1..14 && sy in 1..10) {
                buf[sy * 16 + sx] = if (ang >= degToRad(14.0)) rgb(235, 28, 34) else rgb(215, 150, 35)
            }
        }
        val needleAng = degToRad(-42.0 + lv * 84.0)
        val dx = sin(needleAng); val dy = -cos(needleAng)
        for (s in 20 until 88 step 4) {
            val rr = s / 10.0
            val nx = (px0 + rr * dx).roundToInt()
            val ny = (py0 + rr * dy).roundToInt()
            if (nx in 1..14 && ny in 1..10) {
                buf[ny * 16 + nx] = if (rr >= 6.8) rgb(255, 250, 225) else rgb(255, 95, 35)
            }
        }
        for (y in 11..14) for (x in 1..14) buf[y * 16 + x] = rgb(18, 17, 26)
        for (y in 12..13) for (x in 7..8) buf[y * 16 + x] = rgb(175, 180, 195)
        buf[13 * 16 + 2] = rgb(95, 70, 28); buf[13 * 16 + 3] = rgb(95, 70, 28)
        if (lv >= 0.78) {
            buf[13 * 16 + 13] = rgb(255, 30, 35)
            buf[13 * 16 + 12] = rgb(190, 20, 25)
            buf[12 * 16 + 13] = rgb(140, 16, 20)
        } else {
            buf[13 * 16 + 13] = rgb(42, 8, 12)
        }
        return buf
    }

    fun frameOutrunSun(t: Double, level: Double? = null): IntArray {
        val lv = level?.coerceIn(0.0, 1.0) ?: demoLevel(t)
        val buf = IntArray(256)
        val sunCy = 11.2 - lv * 5.6
        val sunR = 3.25 + lv * 1.35
        val horizonY = 10
        for (y in 0 until 16) {
            for (x in 0 until 16) {
                var rc: Int; var gc: Int; var bc: Int
                if (y < horizonY) {
                    val skyT = y / horizonY.toDouble()
                    rc = clamp8(8 + 38 * skyT.pow(1.6) * (0.4 + 0.6 * lv))
                    gc = clamp8(3 + 8 * skyT)
                    bc = clamp8(26 + 48 * skyT * (0.5 + 0.5 * lv))
                    val isStar = (x == 2 && y == 1) || (x == 13 && y == 2) || (x == 4 && y == 3) ||
                        (x == 11 && y == 1) || (x == 1 && y == 5) || (x == 14 && y == 5)
                    if (isStar) {
                        val tw = 0.35 + 0.65 * lv
                        rc = max(rc, clamp8(120 * tw))
                        gc = max(gc, clamp8(210 * tw))
                        bc = max(bc, clamp8(255 * tw))
                    }
                    val d = hypot(x - 7.5, y - sunCy)
                    if (d <= sunR && !(y > sunCy + 0.2 && (y == 6 || y == 8 || y == 9))) {
                        val frac = ((y - (sunCy - sunR)) / max(1.0, 2.0 * sunR)).coerceIn(0.0, 1.0)
                        if (frac < 0.32 && lv > 0.45) {
                            rc = 255; gc = clamp8(215 + 35 * lv); bc = clamp8(95 + 115 * lv)
                        } else if (frac < 0.65) {
                            rc = 255
                            gc = clamp8((165 - 110 * ((frac - 0.32) / 0.33)) * (0.45 + 0.55 * lv))
                            bc = clamp8(18 + 35 * frac)
                        } else {
                            rc = clamp8(245 * (0.4 + 0.6 * lv))
                            gc = clamp8(18 * lv)
                            bc = clamp8(135 * (0.45 + 0.55 * lv))
                        }
                    }
                } else if (y == horizonY) {
                    if (lv >= 0.82) { rc = 40; gc = 245; bc = 255 }
                    else if (lv >= 0.42) { rc = 255; gc = 65; bc = 200 }
                    else { rc = 125; gc = 22; bc = 115 }
                } else {
                    val depth = (y - horizonY) / 5.0
                    val gridBright = 0.25 + 0.75 * lv
                    val isH = y == 11 || y == 13 || y == 15
                    val rayOffset = (x - 7.5) / (0.65 + depth * 1.45)
                    val nearest = (rayOffset / 2.2).roundToInt() * 2.2
                    val isV = abs(rayOffset - nearest) < 0.38
                    if (isH || isV) {
                        rc = clamp8((165 + 90 * lv) * gridBright)
                        gc = clamp8((20 + 125 * (1.0 - depth) * lv) * gridBright)
                        bc = clamp8((215 + 40 * lv) * gridBright)
                    } else {
                        rc = 12; gc = 3; bc = 24
                    }
                }
                buf[y * 16 + x] = rgb(rc, gc, bc)
            }
        }
        return buf
    }

    fun frameRaveLaser(t: Double, level: Double? = null): IntArray {
        val lv = level?.let { clamp01(it) } ?: demoLevel(t)
        val buf = IntArray(256)
        val reach = 2.0 + 9.2 * lv
        val th = 0.62 + 0.82 * lv
        for (y in 0 until 16) {
            for (x in 0 until 16) {
                val dx = x - 7.5
                val dy = y - 7.5
                val r = hypot(dx, dy)
                val manh = abs(dx) + abs(dy)
                val dDiag = min(abs(dx - dy), abs(dx + dy)) * 0.7071
                val dAxis = min(abs(dx), abs(dy))

                var rc = 2; var gc = 4; var bc = 3

                if (dDiag <= th && r <= reach) {
                    val intens = (1.0 - dDiag / th) * (0.45 + 0.55 * lv)
                    val tip = clamp01(r / max(1.0, reach))
                    val lr = 184.0 * (1.0 - tip)
                    val lg = 255.0 * (1.0 - tip) + 245.0 * tip
                    val lb = 255.0 * tip
                    rc = max(rc, clamp8(lr * intens))
                    gc = max(gc, clamp8(lg * intens))
                    bc = max(bc, clamp8(lb * intens))
                }

                if (lv >= 0.42) {
                    val crossTh = 0.55 + 0.45 * ((lv - 0.42) / 0.58)
                    val crossR = reach * 0.94
                    if (dAxis <= crossTh && r <= crossR) {
                        val cInt = (1.0 - dAxis / crossTh) * clamp01((lv - 0.35) / 0.65)
                        rc = max(rc, clamp8(40.0 * cInt))
                        gc = max(gc, clamp8(245.0 * cInt))
                        bc = max(bc, clamp8(255.0 * cInt))
                    }
                }

                if (r <= 1.25) {
                    val dot = (1.0 - r / 1.25) * (0.4 + 0.6 * lv)
                    rc = max(rc, clamp8(184.0 * dot))
                    gc = max(gc, clamp8(255.0 * dot))
                    bc = max(bc, clamp8(70.0 * dot))
                }

                val isOuterCorner = (x == 0 || x == 15) && (y == 0 || y == 15)
                val isInnerCorner = (x == 1 || x == 14) && (y == 1 || y == 14)
                if (lv >= 0.80) {
                    val pFrac = clamp01((lv - 0.80) / 0.20)
                    if (manh <= 2.3 + 0.7 * pFrac) {
                        val hot = 1.0 - manh / 3.2
                        rc = max(rc, clamp8(255.0 * (0.7 + 0.3 * hot)))
                        gc = 255
                        bc = max(bc, clamp8(225.0 + 30.0 * pFrac))
                    }
                    if (isOuterCorner || (pFrac > 0.5 && isInnerCorner)) {
                        rc = if (isOuterCorner) 255 else 184
                        gc = 255
                        bc = if (isOuterCorner) 255 else 20
                    }
                } else if (isOuterCorner) {
                    rc = max(rc, 22); gc = max(gc, 42); bc = max(bc, 10)
                }

                buf[y * 16 + x] = rgb(rc, gc, bc)
            }
        }
        return buf
    }

    fun frameAcidMandala(t: Double, level: Double? = null): IntArray {
        val lv = level?.let { clamp01(it) } ?: demoLevel(t)
        val buf = IntArray(256)
        val maxR = 2.3 + 8.5 * lv
        for (y in 0 until 16) {
            for (x in 0 until 16) {
                val ax = abs(x - 7.5)
                val ay = abs(y - 7.5)
                val u = max(ax, ay)
                val v = min(ax, ay)
                val r = hypot(ax, ay)
                val ang = if (u > 0.0) atan2(v, u) else 0.0

                var rc = 8; var gc = 2; var bc = 18
                if (r <= maxR + 0.9) {
                    val gate = clamp01(1.0 - max(0.0, r - maxR) / 0.9)
                    val wave = sin(r * (1.25 - 0.32 * lv) - lv * 4.5 + cos(ang * 8.0) * (1.1 + 1.45 * lv))
                    val petal = clamp01((wave + 0.65) / 1.65).pow(1.05)
                    val e = min(1.0, petal * gate * (0.62 + 0.58 * lv))
                    val radial = clamp01(r / 10.5)
                    val br: Double; val bg: Double; val bb: Double
                    if (radial < 0.45) {
                        val m = radial / 0.45
                        br = 255.0 * (1.0 - m) + 125.0 * m
                        bg = 25.0
                        bb = 175.0 * (1.0 - m) + 235.0 * m
                    } else {
                        val m = (radial - 0.45) / 0.55
                        br = 125.0 * (1.0 - m)
                        bg = 25.0 * (1.0 - m) + 245.0 * m
                        bb = 235.0 * (1.0 - m) + 210.0 * m
                    }
                    rc = max(rc, clamp8(br * e))
                    gc = max(gc, clamp8(bg * e))
                    bc = max(bc, clamp8(bb * e))
                }

                val manh = ax + ay
                if (manh <= 2.1) {
                    val seed = (1.0 - manh / 2.2) * (0.45 + 0.55 * lv)
                    if (lv >= 0.68) {
                        rc = max(rc, clamp8(255.0 * seed))
                        gc = max(gc, clamp8(225.0 * seed))
                        bc = max(bc, clamp8(55.0 * seed))
                    } else {
                        rc = max(rc, clamp8(190.0 * seed))
                        gc = max(gc, clamp8(45.0 * seed))
                        bc = max(bc, clamp8(255.0 * seed))
                    }
                }
                buf[y * 16 + x] = rgb(rc, gc, bc)
            }
        }
        return buf
    }

    fun frameGlitchSkull(t: Double, level: Double? = null): IntArray {
        val lv = level?.let { clamp01(it) } ?: demoLevel(t)
        val drop = (lv * 3.0).roundToInt()
        val bg = rgb(4, 3, 12)
        val base = IntArray(256) { bg }

        val skullCol = rgb(clamp8(38.0 + 198.0 * lv), clamp8(42.0 + 200.0 * lv), clamp8(88.0 + 167.0 * lv))

        for (y in 1..8) {
            val x0 = when {
                y == 1 -> 5
                y == 2 || y >= 7 -> 4
                else -> 3
            }
            val x1 = 15 - x0
            for (x in x0..x1) base[y * 16 + x] = skullCol
        }

        for (x in 4..11) {
            if (x != 6 && x != 9) base[9 * 16 + x] = skullCol
        }

        val socketCol = rgb(2, 2, 6)
        for (y in 4..6) {
            for (x in 4..6) base[y * 16 + x] = socketCol
            for (x in 9..11) base[y * 16 + x] = socketCol
        }

        if (lv >= 0.22) {
            val eyeCol = if (lv < 0.72) rgb(0, 245, 255) else rgb(255, 30, 165)
            base[5 * 16 + 5] = eyeCol
            base[5 * 16 + 10] = eyeCol
            if (lv >= 0.50) {
                val sideCol = if (lv < 0.72) rgb(0, 180, 220) else rgb(0, 245, 255)
                base[5 * 16 + 4] = sideCol
                base[5 * 16 + 6] = sideCol
                base[5 * 16 + 9] = sideCol
                base[5 * 16 + 11] = sideCol
            }
            if (lv >= 0.85) {
                val white = rgb(255, 255, 255)
                base[5 * 16 + 5] = white
                base[5 * 16 + 10] = white
            }
        }

        val noseCol = rgb(3, 2, 10)
        for (y in 7..8) {
            base[y * 16 + 7] = noseCol
            base[y * 16 + 8] = noseCol
        }

        val jawTop = 10 + drop
        if (jawTop in 0..15) {
            base[jawTop * 16 + 4] = skullCol
            base[jawTop * 16 + 6] = skullCol
            base[jawTop * 16 + 9] = skullCol
            base[jawTop * 16 + 11] = skullCol
        }
        val jawMid = jawTop + 1
        if (jawMid in 0..15) {
            for (x in 5..10) base[jawMid * 16 + x] = skullCol
        }
        val jawBot = jawTop + 2
        if (jawBot in 0..15) {
            for (x in 6..9) base[jawBot * 16 + x] = skullCol
        }

        if (drop >= 1) {
            val maxMy = min(14, jawTop)
            val pink = rgb(255, 35, 165)
            val cyan = rgb(0, 240, 255)
            for (my in 10..maxMy) {
                for (x in 5..10) {
                    if (base[my * 16 + x] == bg || (my == jawTop && (x == 5 || x == 7 || x == 8 || x == 10))) {
                        base[my * 16 + x] = if (x == 7 || x == 8) pink else cyan
                    }
                }
            }
        }

        if (lv < 0.70) return base

        val shift = if (lv < 0.90) 1 else 2
        val out = base.copyOf()
        for (y in 0 until 16) {
            if (y != 3 && y != 4 && y != 9 && y != 10 && y != 13 && y != 14) continue
            val dirSign = if (y % 2 == 0) 1 else -1
            val dxR = dirSign * shift
            val dxB = -dirSign * shift
            for (x in 0 until 16) {
                val xr = (x + dxR).coerceIn(0, 15)
                val xb = (x + dxB).coerceIn(0, 15)
                var rr = rOf(base[y * 16 + xr])
                val gg = gOf(base[y * 16 + x])
                val bb = bOf(base[y * 16 + xb])
                if (dirSign > 0 && rr > 60) rr = min(255, rr + 35)
                out[y * 16 + x] = rgb(rr, gg, bb)
            }
        }
        return out
    }

    fun frameBassWoofer(t: Double, level: Double? = null): IntArray {
        val lv = level?.let { clamp01(it) } ?: demoLevel(t)
        val buf = IntArray(256)
        val dustR = 2.45 + 0.65 * lv
        val surroundGlow = clamp01((lv - 0.38) / 0.62)
        val specX = 6.3 - 0.35 * lv
        val specY = 6.3 - 0.35 * lv
        for (y in 0 until 16) {
            for (x in 0 until 16) {
                val r = hypot(x - 7.5, y - 7.5)
                val rc: Int; val gc: Int; val bc: Int
                if (r > 7.4) {
                    if ((x == 1 || x == 14) && (y == 1 || y == 14)) {
                        val b = 75.0 + 140.0 * lv
                        rc = clamp8(b); gc = clamp8(b * 0.95); bc = clamp8(b * 1.05)
                    } else {
                        rc = 12; gc = 14; bc = 20
                    }
                } else if (r >= 6.05) {
                    val baseC = 28.0 + 22.0 * lv
                    rc = clamp8(baseC + 227.0 * surroundGlow)
                    gc = clamp8(baseC + 68.0 * surroundGlow)
                    bc = clamp8(baseC + 12.0 * (1.0 - surroundGlow))
                } else if (r >= dustR) {
                    val rib = 0.5 + 0.5 * cos((r - lv * 1.85) * 2.75)
                    val shine = 0.25 + 0.75 * rib * (0.45 + 0.55 * lv)
                    rc = clamp8(38.0 * shine + 145.0 * surroundGlow * (r / 6.1) * rib)
                    gc = clamp8(95.0 * shine + 55.0 * surroundGlow * rib)
                    bc = clamp8(195.0 * shine)
                } else {
                    val dome = 1.0 - 0.45 * (r / max(0.5, dustR))
                    val dx = x - specX
                    val dy = y - specY
                    val spec = exp(-(dx * dx + dy * dy) / 1.45)
                    rc = clamp8(28.0 * dome + (185.0 + 70.0 * lv) * spec)
                    gc = clamp8(32.0 * dome + (195.0 + 45.0 * lv) * spec)
                    bc = clamp8(46.0 * dome + (220.0 - 80.0 * max(0.0, lv - 0.75)) * spec)
                }
                buf[y * 16 + x] = rgb(rc, gc, bc)
            }
        }
        return buf
    }

    fun frameHypnoTunnel(t: Double, level: Double? = null): IntArray {
        val lv = level?.let { clamp01(it) } ?: demoLevel(t)
        val buf = IntArray(256)
        val invert = lv >= 0.78
        val morph = clamp01((lv - 0.22) / 0.58) * 0.48
        for (y in 0 until 16) {
            for (x in 0 until 16) {
                val ax = abs(x - 7.5)
                val ay = abs(y - 7.5)
                val dSq = max(ax, ay)
                val dDia = (ax + ay) * 0.72
                val d = dSq * (1.0 - morph) + dDia * morph

                if (lv < 0.22) {
                    buf[y * 16 + x] = if (abs(dSq - 4.5) <= 0.55) {
                        val c = clamp8(135.0 + 100.0 * (lv / 0.22))
                        rgb(c, c, min(255, c + 15))
                    } else if (dSq <= 0.8) {
                        rgb(70, 90, 110)
                    } else {
                        rgb(0, 0, 0)
                    }
                    continue
                }

                val band = (((d - lv * 3.4) % 2.4) + 2.4) % 2.4
                val lit = band < 1.15
                buf[y * 16 + x] = if (!invert) {
                    if (lit) {
                        if (d <= 2.3) rgb(120, 230, 255) else rgb(245, 248, 255)
                    } else {
                        rgb(4, 5, 8)
                    }
                } else {
                    val border = x == 0 || x == 15 || y == 0 || y == 15
                    if (border) {
                        if ((x + y) % 2 == 0) rgb(255, 25, 65) else rgb(0, 240, 255)
                    } else if (!lit) {
                        rgb(250, 250, 255)
                    } else if (d <= 2.2) {
                        rgb(255, 25, 65)
                    } else {
                        rgb(6, 6, 10)
                    }
                }
            }
        }
        return buf
    }

    fun buildLevelReactiveFrames(render: (Double) -> IntArray): List<Pair<IntArray, Int>> {
        val frames = ArrayList<Pair<IntArray, Int>>(16)
        for (i in 0 until 16) {
            val lv = if (i == 0) 0.0 else min(1.0, (i / 14.5).pow(0.80))
            frames.add(render(lv) to 500)
        }
        return frames
    }

    fun buildNamedSoundReactiveFrames(preset: String): Pair<String, List<Pair<IntArray, Int>>>? =
        when (preset.trim().lowercase()) {
            "reactive-pulse" -> "Reactive Pulse" to buildSoundReactiveTestFrames()
            "kitt" -> "K.I.T.T." to buildKittReactiveFrames()
            "oscilloscope" -> "CRT Oscilloscope" to buildLevelReactiveFrames { lv -> frameOscilloscope(0.0, level = lv) }
            "hal_eye" -> "HAL 9000 Iris" to buildLevelReactiveFrames { lv -> frameHalEye(0.0, level = lv) }
            "biolab_cell" -> "Biolab Mitosis" to buildLevelReactiveFrames { lv -> frameBiolabCell(0.0, level = lv) }
            "tape_vu" -> "Analog Tape VU" to buildLevelReactiveFrames { lv -> frameTapeVu(0.0, level = lv) }
            "outrun_sun" -> "Outrun Horizon" to buildLevelReactiveFrames { lv -> frameOutrunSun(0.0, level = lv) }
            "rave_laser" -> "Techno Laser X" to buildLevelReactiveFrames { lv -> frameRaveLaser(0.0, level = lv) }
            "acid_mandala" -> "Acid Mandala" to buildLevelReactiveFrames { lv -> frameAcidMandala(0.0, level = lv) }
            "glitch_skull" -> "Glitch Skull" to buildLevelReactiveFrames { lv -> frameGlitchSkull(0.0, level = lv) }
            "bass_woofer" -> "Dub Subwoofer" to buildLevelReactiveFrames { lv -> frameBassWoofer(0.0, level = lv) }
            "hypno_tunnel" -> "Op-Art Tunnel" to buildLevelReactiveFrames { lv -> frameHypnoTunnel(0.0, level = lv) }
            else -> null
        }
}
