package org.sgmk.ditoolibre

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.Calendar
import java.util.TimeZone

class DitooProtocolTest {

    @Test
    fun packetRoundtripAndCrc() {
        val pkt = DitooProtocol.buildPacket(byteArrayOf(0x74, 95))
        assertEquals(0x01.toByte(), pkt[0])
        assertEquals(0x02.toByte(), pkt[pkt.size - 1])
        val buf = pkt.toMutableList()
        val parsed = DitooProtocol.parsePackets(buf)
        assertEquals(1, parsed.size)
        assertArrayEquals(pkt, parsed[0])
        assertEquals(0, buf.size)
    }

    @Test
    fun commandsAndAlarms() {
        fun payloadOf(pkt: ByteArray) = pkt.copyOfRange(3, pkt.size - 3)

        assertArrayEquals(byteArrayOf(0x74, 95), payloadOf(DitooProtocol.cmdBrightness(95)))
        assertArrayEquals(byteArrayOf(0x08, 12), payloadOf(DitooProtocol.cmdVolume(12)))
        assertArrayEquals(byteArrayOf(0x05, 0x00), payloadOf(DitooProtocol.cmdChannel("bt")))
        assertArrayEquals(byteArrayOf(0x05, 0x03), payloadOf(DitooProtocol.cmdChannel("sd")))
        assertArrayEquals(
            byteArrayOf(0x45, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x00, 255.toByte(), 255.toByte(), 255.toByte()),
            payloadOf(DitooProtocol.cmdClock(0)),
        )
        assertArrayEquals(
            byteArrayOf(0x45, 0x01, 255.toByte(), 175.toByte(), 70, 90, 0, 1, 0, 0, 0),
            payloadOf(DitooProtocol.cmdLamp(255, 175, 70, 90, 0, true)),
        )
        assertArrayEquals(byteArrayOf(0x45, 0x04, 3), payloadOf(DitooProtocol.cmdVisualizer(3)))
        assertArrayEquals(byteArrayOf(0x45, 0x06, 0x00, 2, 0, 5, 0), payloadOf(DitooProtocol.cmdScoreboard(2, 5)))
        assertArrayEquals(byteArrayOf(0x5F, 22, 1), payloadOf(DitooProtocol.cmdWeather(22, 1)))
        assertArrayEquals(byteArrayOf(0x42), payloadOf(DitooProtocol.cmdGetAlarms()))

        val cal = Calendar.getInstance(TimeZone.getTimeZone("UTC")).apply {
            set(2026, Calendar.NOVEMBER, 29, 17, 30, 0)
        }
        assertArrayEquals(
            byteArrayOf(0x18, 26, 20, 11, 29, 17, 30, 0, 0),
            payloadOf(DitooProtocol.cmdSetDateTime(cal)),
        )

        val al = DitooProtocol.cmdAlarm(7, 30, enabled = true, slot = 0, weekBits = 0x7F, mode = 2, tone = 1, volume = 80)
        assertArrayEquals(byteArrayOf(0x43, 0, 1, 7, 30, 0x7F, 2, 1, 0, 0, 80), payloadOf(al))

        val fakeRx = DitooProtocol.buildPacket(
            byteArrayOf(0x04, 0x42, 0x55, 0, 1, 7, 30, 0x7F, 2, 1, 0, 0, 80)
        )
        val slots = DitooProtocol.parseAlarmsResponse(fakeRx)
        assertEquals(1, slots.size)
        assertEquals(0, slots[0].slot)
        assertEquals(7, slots[0].hour)
        assertEquals(30, slots[0].minute)
        assertEquals(1, slots[0].tone)
        assertEquals(80, slots[0].volume)
    }

    @Test
    fun encodeFramesAndAnim() {
        val px = IntArray(256) { DitooProtocol.rgb(255, 0, 0) }
        val pkt = DitooProtocol.encode16x16Frame(px)
        assertEquals(0x01.toByte(), pkt[0])
        assertEquals(0x02.toByte(), pkt[pkt.size - 1])

        val blk = DitooProtocol.encodeAnimFrameBlock(px, 120)
        assertTrue(blk.size > 10)

        val (totalLen, packets) = DitooProtocol.buildAnimChunks(listOf(px to 120))
        assertEquals(blk.size * 2, totalLen)
        assertTrue(packets.isNotEmpty())
        assertEquals(0x49.toByte(), packets[0][3])
    }

    @Test
    fun proceduralVisualsRender256Pixels() {
        for (kind in ProceduralVisuals.ALL_PREVIEW_KINDS) {
            val px = ProceduralVisuals.renderKind(kind, 0.5)
            assertEquals("Expected 256 pixels for $kind", 256, px.size)
        }
    }
}
