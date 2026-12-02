package org.sgmk.ditoolibre

import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.random.Random

object ProceduralVisuals {

    val ALL_PREVIEW_KINDS: List<String> = listOf(
        "dingir", "storm_dingir", "petri", "fire", "plankton",
        "enki", "inanna", "plasma_cosmic", "plasma_copper", "hal9000", "bruce", "starfield", "kitt",
    )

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
        "enki" -> frameEnkiTablet(t)
        "inanna" -> frameInannaStar(t)
        "plasma_cosmic" -> framePlasmaPalette(t, cosmic = true)
        "plasma_copper" -> framePlasmaPalette(t, cosmic = false)
        "hal9000" -> frameHal9000(t, talking = false)
        "bruce" -> frameBruce(t)
        "starfield" -> frameC64Starfield(t)
        "kitt" -> frameKitt(t)
        else -> frameDingir(t)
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
            val z = 1.0 - ((t * speed + st.phase) % 0.94)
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
}
