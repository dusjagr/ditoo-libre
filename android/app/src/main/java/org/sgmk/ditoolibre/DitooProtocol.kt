package org.sgmk.ditoolibre

import java.io.ByteArrayOutputStream
import java.util.Calendar
import kotlin.math.ceil
import kotlin.math.log2
import kotlin.math.max

data class AlarmSlot(
    val slot: Int,
    val enabled: Boolean,
    val hour: Int,
    val minute: Int,
    val weekBits: Int,
    val mode: Int,
    val tone: Int,
    val volume: Int,
)

object DitooProtocol {

    private const val MAX_RX_PAYLOAD_LEN = 2048

    val MODE_BYTES: Map<String, Int> = mapOf(
        "bt" to 0x00,
        "sd" to 0x03,
        "tf" to 0x03,
        "sd5" to 0x05,
    )

    fun rgb(r: Int, g: Int, b: Int): Int =
        ((r and 0xFF) shl 16) or ((g and 0xFF) shl 8) or (b and 0xFF)

    fun buildPacket(payload: ByteArray): ByteArray {
        val length = payload.size + 2
        val lenLo = (length and 0xFF).toByte()
        val lenHi = ((length ushr 8) and 0xFF).toByte()
        var crc = (lenLo.toInt() and 0xFF) + (lenHi.toInt() and 0xFF)
        for (b in payload) {
            crc += (b.toInt() and 0xFF)
        }
        crc = crc and 0xFFFF
        val out = ByteArray(1 + 2 + payload.size + 2 + 1)
        out[0] = 0x01
        out[1] = lenLo
        out[2] = lenHi
        payload.copyInto(out, destinationOffset = 3)
        out[3 + payload.size] = (crc and 0xFF).toByte()
        out[4 + payload.size] = ((crc ushr 8) and 0xFF).toByte()
        out[5 + payload.size] = 0x02
        return out
    }

    fun parsePackets(buf: MutableList<Byte>): List<ByteArray> {
        val packets = mutableListOf<ByteArray>()
        while (true) {
            val start = buf.indexOf(0x01.toByte())
            if (start < 0) {
                buf.clear()
                break
            }
            if (start > 0) {
                buf.subList(0, start).clear()
            }
            if (buf.size < 6) break
            val lenLo = buf[1].toInt() and 0xFF
            val lenHi = buf[2].toInt() and 0xFF
            val length = lenLo or (lenHi shl 8)
            if (length < 2 || length > MAX_RX_PAYLOAD_LEN) {
                buf.removeAt(0)
                continue
            }
            val total = 1 + 2 + length + 1
            if (buf.size < total) break
            if (buf[total - 1] == 0x02.toByte()) {
                var crcExp = lenLo + lenHi
                for (i in 3 until (total - 3)) {
                    crcExp += (buf[i].toInt() and 0xFF)
                }
                crcExp = crcExp and 0xFFFF
                val crcGot = (buf[total - 3].toInt() and 0xFF) or ((buf[total - 2].toInt() and 0xFF) shl 8)
                if (crcExp == crcGot) {
                    val pkt = ByteArray(total) { idx -> buf[idx] }
                    packets.add(pkt)
                    buf.subList(0, total).clear()
                    continue
                }
            }
            buf.removeAt(0)
        }
        return packets
    }

    private data class PackedFrame(val nColors: Int, val palBytes: ByteArray, val packed: ByteArray)

    private fun packLsbPalette(pixels: IntArray): PackedFrame {
        require(pixels.size == 256) { "Expected 256 pixels, got ${pixels.size}" }
        val palette = ArrayList<Int>(32)
        val colorIdx = HashMap<Int, Int>(64)
        val indices = IntArray(256)

        for (i in 0 until 256) {
            val c = pixels[i] and 0xFFFFFF
            val idx = colorIdx.getOrPut(c) {
                palette.add(c)
                palette.size - 1
            }
            indices[i] = idx
        }

        val nColors = palette.size
        val bpp = max(1, ceil(log2(max(2, nColors).toDouble())).toInt())
        var bitbuf = 0
        var bitlen = 0
        val packed = ByteArrayOutputStream()
        for (idx in indices) {
            bitbuf = bitbuf or (idx shl bitlen)
            bitlen += bpp
            while (bitlen >= 8) {
                packed.write(bitbuf and 0xFF)
                bitbuf = bitbuf ushr 8
                bitlen -= 8
            }
        }
        if (bitlen > 0) {
            packed.write(bitbuf and 0xFF)
        }

        val palBytes = ByteArray(nColors * 3)
        for (i in 0 until nColors) {
            val c = palette[i]
            palBytes[i * 3] = ((c ushr 16) and 0xFF).toByte()
            palBytes[i * 3 + 1] = ((c ushr 8) and 0xFF).toByte()
            palBytes[i * 3 + 2] = (c and 0xFF).toByte()
        }
        return PackedFrame(nColors, palBytes, packed.toByteArray())
    }

    fun encode16x16Frame(pixels: IntArray): ByteArray {
        val (nColors, palBytes, packed) = packLsbPalette(pixels)
        val frameLen = 7 + palBytes.size + packed.size
        val out = ByteArrayOutputStream(12 + palBytes.size + packed.size)
        out.write(byteArrayOf(0x44, 0x00, 0x0A, 0x0A, 0x04))
        out.write(0xAA)
        out.write(frameLen and 0xFF)
        out.write((frameLen ushr 8) and 0xFF)
        out.write(0)
        out.write(0)
        out.write(0)
        out.write(nColors and 0xFF)
        out.write(palBytes)
        out.write(packed)
        return buildPacket(out.toByteArray())
    }

    fun encodeAnimFrameBlock(pixels: IntArray, timeMs: Int = 180): ByteArray {
        val (nColors, palBytes, packed) = packLsbPalette(pixels)
        val frameLen = 7 + palBytes.size + packed.size
        val t = timeMs.coerceIn(0, 65535)
        val out = ByteArrayOutputStream(7 + palBytes.size + packed.size)
        out.write(0xAA)
        out.write(frameLen and 0xFF)
        out.write((frameLen ushr 8) and 0xFF)
        out.write(t and 0xFF)
        out.write((t ushr 8) and 0xFF)
        out.write(0)
        out.write(nColors and 0xFF)
        out.write(palBytes)
        out.write(packed)
        return out.toByteArray()
    }

    fun buildAnimChunks(
        frames: List<Pair<IntArray, Int>>,
        chunkSize: Int = 200,
    ): Pair<Int, List<ByteArray>> {
        require(frames.isNotEmpty()) { "No frames provided for animation upload" }
        require(chunkSize > 0) { "chunkSize must be > 0" }
        val frameList = if (frames.size == 1) listOf(frames[0], frames[0]) else frames
        val allBytesOut = ByteArrayOutputStream()
        for ((px, durMs) in frameList) {
            allBytesOut.write(encodeAnimFrameBlock(px, durMs))
        }
        val allBytes = allBytesOut.toByteArray()
        val totalLen = allBytes.size
        require(totalLen <= 0xFFFF) { "Animation too large ($totalLen bytes > 65535)" }
        val chunkCount = (totalLen + chunkSize - 1) / chunkSize
        require(chunkCount <= 256) { "Animation requires $chunkCount chunks (> 256 max)" }
        val packets = mutableListOf<ByteArray>()
        var offset = 0
        var idx = 0
        while (offset < totalLen) {
            val end = minOf(totalLen, offset + chunkSize)
            val chunkLen = end - offset
            val payload = ByteArray(4 + chunkLen)
            payload[0] = 0x49
            payload[1] = (totalLen and 0xFF).toByte()
            payload[2] = ((totalLen ushr 8) and 0xFF).toByte()
            payload[3] = (idx and 0xFF).toByte()
            allBytes.copyInto(payload, destinationOffset = 4, startIndex = offset, endIndex = end)
            packets.add(buildPacket(payload))
            offset = end
            idx++
        }
        return totalLen to packets
    }

    fun buildSoundReactiveChunks(
        frames: List<Pair<IntArray, Int>>,
        slot: Int = 2,
        chunkSize: Int = 200,
    ): Pair<Int, List<ByteArray>> {
        require(frames.isNotEmpty()) { "No frames provided for sound-reactive upload" }
        require(chunkSize > 0) { "chunkSize must be > 0" }
        val frameList = if (frames.size == 1) listOf(frames[0], frames[0]) else frames
        val allBytesOut = ByteArrayOutputStream()
        for ((px, durMs) in frameList) {
            allBytesOut.write(encodeAnimFrameBlock(px, durMs))
        }
        val allBytes = allBytesOut.toByteArray()
        val totalLen = allBytes.size
        require(totalLen <= 0xFFFF) { "Sound-reactive animation too large ($totalLen bytes > 65535)" }
        val chunkCount = (totalLen + chunkSize - 1) / chunkSize
        require(chunkCount <= 256) { "Sound-reactive animation requires $chunkCount chunks (> 256 max)" }
        val packets = mutableListOf<ByteArray>()
        val slotByte = (slot and 0xFF).toByte()
        var offset = 0
        var idx = 0
        while (offset < totalLen) {
            val end = minOf(totalLen, offset + chunkSize)
            val chunkLen = end - offset
            val payload = ByteArray(5 + chunkLen)
            payload[0] = 0xB7.toByte()
            payload[1] = slotByte
            payload[2] = (totalLen and 0xFF).toByte()
            payload[3] = ((totalLen ushr 8) and 0xFF).toByte()
            payload[4] = (idx and 0xFF).toByte()
            allBytes.copyInto(payload, destinationOffset = 5, startIndex = offset, endIndex = end)
            packets.add(buildPacket(payload))
            offset = end
            idx++
        }
        return totalLen to packets
    }

    fun cmdBrightness(level: Int): ByteArray =
        buildPacket(byteArrayOf(0x74, level.coerceIn(0, 100).toByte()))

    fun cmdVolume(level: Int): ByteArray =
        buildPacket(byteArrayOf(0x08, level.coerceIn(0, 16).toByte()))

    fun cmdChannel(mode: String): ByteArray {
        val m = mode.lowercase()
        val modeByte = MODE_BYTES[m] ?: (m.toIntOrNull() ?: 0)
        return buildPacket(byteArrayOf(0x05, (modeByte and 0xFF).toByte()))
    }

    fun cmdSetDateTime(cal: Calendar = Calendar.getInstance()): ByteArray {
        val year = cal.get(Calendar.YEAR)
        return buildPacket(
            byteArrayOf(
                0x18,
                (year % 100).toByte(),
                (year / 100).toByte(),
                (cal.get(Calendar.MONTH) + 1).toByte(),
                cal.get(Calendar.DAY_OF_MONTH).toByte(),
                cal.get(Calendar.HOUR_OF_DAY).toByte(),
                cal.get(Calendar.MINUTE).toByte(),
                cal.get(Calendar.SECOND).toByte(),
                0x00,
            )
        )
    }

    fun cmdTimeMode(is24h: Boolean = true): ByteArray = buildPacket(
        byteArrayOf(0x2D, if (is24h) 1 else 0)
    )

    fun cmdClock(
        clockType: Int = 0,
        showTime: Boolean = true,
        showWeather: Boolean = false,
        showTemp: Boolean = false,
        showCalendar: Boolean = false,
        r: Int = 255,
        g: Int = 255,
        b: Int = 255,
    ): ByteArray = buildPacket(
        byteArrayOf(
            0x45,
            0x00,
            0x01,
            (clockType and 0xFF).toByte(),
            if (showTime) 1 else 0,
            if (showWeather) 1 else 0,
            if (showTemp) 1 else 0,
            if (showCalendar) 1 else 0,
            r.coerceIn(0, 255).toByte(),
            g.coerceIn(0, 255).toByte(),
            b.coerceIn(0, 255).toByte(),
        )
    )

    fun cmdLamp(
        r: Int = 255,
        g: Int = 200,
        b: Int = 120,
        brightness: Int = 100,
        lampType: Int = 0,
        power: Boolean = true,
    ): ByteArray = buildPacket(
        byteArrayOf(
            0x45,
            0x01,
            r.coerceIn(0, 255).toByte(),
            g.coerceIn(0, 255).toByte(),
            b.coerceIn(0, 255).toByte(),
            brightness.coerceIn(0, 100).toByte(),
            (lampType and 0xFF).toByte(),
            if (power) 1 else 0,
            0x00,
            0x00,
            0x00,
        )
    )

    fun cmdVjEffect(effectId: Int = 0): ByteArray =
        buildPacket(byteArrayOf(0x45, 0x03, (effectId and 0xFF).toByte()))

    fun cmdVisualizer(vizId: Int = 0): ByteArray =
        buildPacket(byteArrayOf(0x45, 0x04, (vizId and 0xFF).toByte()))

    fun cmdVisualizerExt(vizId: Int = 13): ByteArray =
        buildPacket(byteArrayOf(0x45, 0x04, (vizId and 0xFF).toByte(), 0, 0, 0, 0, 0, 0, 0, 0))

    fun cmdScoreboard(red: Int = 0, blue: Int = 0): ByteArray {
        val rVal = red.coerceIn(0, 999)
        val bVal = blue.coerceIn(0, 999)
        return buildPacket(
            byteArrayOf(
                0x45,
                0x06,
                0x00,
                (rVal and 0xFF).toByte(),
                ((rVal ushr 8) and 0xFF).toByte(),
                (bVal and 0xFF).toByte(),
                ((bVal ushr 8) and 0xFF).toByte(),
            )
        )
    }

    fun cmdScoreboardTool(red: Int = 0, blue: Int = 0): ByteArray {
        val rVal = red.coerceIn(0, 999)
        val bVal = blue.coerceIn(0, 999)
        return buildPacket(
            byteArrayOf(
                0x72,
                0x01,
                0x01,
                (rVal and 0xFF).toByte(),
                ((rVal ushr 8) and 0xFF).toByte(),
                (bVal and 0xFF).toByte(),
                ((bVal ushr 8) and 0xFF).toByte(),
            )
        )
    }

    fun cmdWeather(tempC: Int = 20, weatherType: Int = 1): ByteArray {
        val tByte = tempC.coerceIn(-128, 127) and 0xFF
        return buildPacket(byteArrayOf(0x5F, tByte.toByte(), (weatherType and 0xFF).toByte()))
    }

    fun cmdKeyboard(mode: String = "next"): ByteArray {
        val valByte = when (mode.trim().lowercase()) {
            "prev", "previous" -> 0x00
            "next" -> 0x01
            "toggle" -> 0x02
            else -> (mode.trim().toIntOrNull() ?: 1) and 0xFF
        }
        return buildPacket(byteArrayOf(0x23, valByte.toByte()))
    }

    fun cmdAlarm(
        hour: Int = 7,
        minute: Int = 30,
        enabled: Boolean = true,
        slot: Int = 0,
        weekBits: Int = 0x7F,
        mode: Int = 2,
        tone: Int = 1,
        volume: Int = 80,
    ): ByteArray = buildPacket(
        byteArrayOf(
            0x43,
            slot.coerceIn(0, 9).toByte(),
            if (enabled) 1 else 0,
            hour.coerceIn(0, 23).toByte(),
            minute.coerceIn(0, 59).toByte(),
            (weekBits and 0x7F).toByte(),
            (mode and 0xFF).toByte(),
            (tone and 0xFF).toByte(),
            0x00,
            0x00,
            volume.coerceIn(0, 100).toByte(),
        )
    )

    fun cmdGetAlarms(): ByteArray = buildPacket(byteArrayOf(0x42))

    fun parseAlarmsResponse(raw: ByteArray): List<AlarmSlot> {
        val buf = raw.toMutableList()
        val alarms = mutableListOf<AlarmSlot>()
        for (pkt in parsePackets(buf)) {
            if (pkt.size < 6) continue
            val payload = pkt.copyOfRange(3, pkt.size - 3)
            if (payload.size >= 13 &&
                (payload[0].toInt() and 0xFF) == 0x04 &&
                (payload[1].toInt() and 0xFF) == 0x42 &&
                (payload[2].toInt() and 0xFF) == 0x55
            ) {
                var off = 3
                while (off + 9 < payload.size) {
                    alarms.add(
                        AlarmSlot(
                            slot = payload[off].toInt() and 0xFF,
                            enabled = (payload[off + 1].toInt() and 0xFF) != 0,
                            hour = payload[off + 2].toInt() and 0xFF,
                            minute = payload[off + 3].toInt() and 0xFF,
                            weekBits = payload[off + 4].toInt() and 0xFF,
                            mode = payload[off + 5].toInt() and 0xFF,
                            tone = payload[off + 6].toInt() and 0xFF,
                            volume = payload[off + 9].toInt() and 0xFF,
                        )
                    )
                    off += 10
                }
            }
        }
        return alarms
    }

    fun cmdSleepSound(
        tone: Int = 1,
        enabled: Boolean = true,
        volume: Int = 70,
        minutes: Int = 10,
    ): ByteArray = buildPacket(
        byteArrayOf(
            0x40,
            minutes.coerceIn(1, 120).toByte(),
            tone.coerceIn(0, 15).toByte(),
            if (enabled) 1 else 0,
            0x00,
            0x00,
            volume.coerceIn(0, 100).toByte(),
            255.toByte(),
            160.toByte(),
            80.toByte(),
            60.toByte(),
        )
    )
}
