package org.sgmk.ditoolibre

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayOutputStream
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
        assertArrayEquals(
            byteArrayOf(0x45, 0x04, 13, 0, 0, 0, 0, 0, 0, 0, 0),
            payloadOf(DitooProtocol.cmdVisualizerExt(13)),
        )
        assertArrayEquals(byteArrayOf(0x45, 0x06, 0x00, 2, 0, 5, 0), payloadOf(DitooProtocol.cmdScoreboard(2, 5)))
        assertArrayEquals(byteArrayOf(0x72, 0x01, 0x01, 12, 0, 34, 0), payloadOf(DitooProtocol.cmdScoreboardTool(12, 34)))
        assertArrayEquals(byteArrayOf(0x23, 0x00), payloadOf(DitooProtocol.cmdKeyboard("prev")))
        assertArrayEquals(byteArrayOf(0x23, 0x01), payloadOf(DitooProtocol.cmdKeyboard("next")))
        assertArrayEquals(byteArrayOf(0x23, 0x02), payloadOf(DitooProtocol.cmdKeyboard("toggle")))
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
        assertTrue("kitt should be in ALL_PREVIEW_KINDS", "kitt" in ProceduralVisuals.ALL_PREVIEW_KINDS)
        for (kind in listOf(
            "oscilloscope", "hal_eye", "biolab_cell", "tape_vu", "outrun_sun",
            "rave_laser", "acid_mandala", "glitch_skull", "bass_woofer", "hypno_tunnel",
        )) {
            assertTrue("$kind should be in ALL_PREVIEW_KINDS", kind in ProceduralVisuals.ALL_PREVIEW_KINDS)
            assertTrue("$kind should be in LIVE_AUDIO_KINDS", kind in ProceduralVisuals.LIVE_AUDIO_KINDS)
        }
    }

    @Test
    fun soundReactive0xB7ChunksAndKittFrames() {
        val pulseFrames = ProceduralVisuals.buildSoundReactiveTestFrames()
        assertEquals(16, pulseFrames.size)
        assertTrue(pulseFrames.all { it.first.size == 256 && it.second == 500 })

        for (slot in listOf(1, 2, 3)) {
            val (totalLen, pkts) = DitooProtocol.buildSoundReactiveChunks(pulseFrames, slot = slot)
            assertTrue(totalLen > 200)
            assertTrue(pkts.size > 1)
            val reassembled = ByteArrayOutputStream()
            for ((idx, pkt) in pkts.withIndex()) {
                val payload = pkt.copyOfRange(3, pkt.size - 3)
                assertEquals(0xB7.toByte(), payload[0])
                assertEquals(slot.toByte(), payload[1])
                assertEquals(idx.toByte(), payload[4])
                reassembled.write(payload, 5, payload.size - 5)
            }
            assertEquals(totalLen, reassembled.size())
        }

        val kittFrames = ProceduralVisuals.buildKittReactiveFrames()
        assertEquals(16, kittFrames.size)
        assertTrue(kittFrames.all { it.first.size == 256 && it.second == 500 })

        fun rOf(c: Int) = (c ushr 16) and 0xFF
        fun gOf(c: Int) = (c ushr 8) and 0xFF
        fun bOf(c: Int) = c and 0xFF

        val f0Lens = kittFrames[0].first[12 * 16 + 7]
        val f7Lens = kittFrames[7].first[12 * 16 + 7]
        val f12Lens = kittFrames[12].first[12 * 16 + 7]
        assertTrue(gOf(f0Lens) > rOf(f0Lens))
        val f1CenterRows = (0 until 11).count { y -> rOf(kittFrames[1].first[y * 16 + 7]) > 120 }
        assertTrue("f1 center rows=$f1CenterRows <= 3", f1CenterRows <= 3)
        assertTrue(rOf(f7Lens) > 180 && gOf(f7Lens) > 120 && bOf(f7Lens) < 60)
        assertTrue(rOf(f12Lens) > 180 && gOf(f12Lens) < 60)
        val litLeft = (0 until 11).count { y -> rOf(kittFrames[12].first[y * 16 + 5]) > 120 }
        val litRight = (0 until 11).count { y -> rOf(kittFrames[12].first[y * 16 + 10]) > 120 }
        assertTrue(litLeft >= 7 && litRight >= 7)

        val silence = ShortArray(320)
        assertEquals(Triple(0.0, 0.0, 0.0), AndroidAudioMeter.computePcm16Levels(silence))
        val loud = ShortArray(320) { idx -> if (idx % 2 == 0) 12000 else -12000 }
        val (mc, ml, mr) = AndroidAudioMeter.computePcm16Levels(loud, gain = 1.2)
        assertTrue(mc > 0.5 && ml > 0.5 && mr > 0.5)

        val allNamed = listOf(
            "reactive-pulse", "kitt", "oscilloscope", "hal_eye", "biolab_cell", "tape_vu", "outrun_sun",
            "rave_laser", "acid_mandala", "glitch_skull", "bass_woofer", "hypno_tunnel",
        )
        for (preset in allNamed) {
            val pair = ProceduralVisuals.buildNamedSoundReactiveFrames(preset)
            assertTrue("Expected named preset $preset", pair != null)
            val frames = pair!!.second
            assertEquals(16, frames.size)
            assertTrue(frames.all { it.first.size == 256 && it.second == 500 })
        }

        val silentWave = ByteArray(128) { 128.toByte() }
        assertEquals(Triple(0.0, 0.0, 0.0), AndroidAudioMeter.computeUnsigned8WaveLevels(silentWave))
        val loudWave = ByteArray(128) { idx -> if (idx % 2 == 0) 230.toByte() else 26.toByte() }
        val (wc, wl, wr) = AndroidAudioMeter.computeUnsigned8WaveLevels(loudWave, gain = 1.2)
        assertTrue(wc > 0.5 && wl > 0.5 && wr > 0.5)
    }

    @Test
    fun parsePacketsResilienceAndParity() {
        val valid = DitooProtocol.buildPacket(byteArrayOf(0x74, 88))
        val badCrc = DitooProtocol.buildPacket(byteArrayOf(0x74, 77)).copyOf().also {
            it[it.size - 2] = (it[it.size - 2].toInt() xor 0xFF).toByte()
        }
        val noisy = mutableListOf<Byte>()
        noisy.addAll(listOf(0x99.toByte(), 0x01.toByte(), 0xFF.toByte(), 0xFF.toByte(), 0x55.toByte()))
        noisy.addAll(badCrc.toList())
        noisy.addAll(valid.toList())
        val recovered = DitooProtocol.parsePackets(noisy)
        assertEquals(1, recovered.size)
        assertArrayEquals(valid, recovered[0])
        assertEquals(0, noisy.size)

        val singlePx = IntArray(256) { DitooProtocol.rgb(10, 200, 120) }
        val (srLen, srPkts) = DitooProtocol.buildSoundReactiveChunks(listOf(singlePx to 250), slot = 3)
        assertTrue(srLen > 20 && srPkts.isNotEmpty())
        assertEquals(17, DitooProtocol.cmdSleepSound(tone = 2, enabled = true, volume = 75, minutes = 15).size)

        val starNeg = ProceduralVisuals.frameC64Starfield(-5.0)
        assertEquals(256, starNeg.size)
    }

    @Test
    fun pairedDeviceRankingIncludesDitooProAndLe() {
        // 1. Offline DitooPro-Light (even with DEVICE_TYPE_LE) is NOT dropped and ranks above non-Ditoo devices
        val ranked1 = DitooBluetooth.rankPairedDevices(
            listOf(
                BondedCandidate(name = "Other BT Audio", mac = "AA:BB:CC:DD:EE:03", isLeOnly = false, isConnected = false),
                BondedCandidate(name = "DitooPro-Light", mac = "AA:BB:CC:DD:EE:02", isLeOnly = true, isConnected = false),
                BondedCandidate(name = "Ditoo-audio", mac = "AA:BB:CC:DD:EE:01", isLeOnly = false, isConnected = false),
            )
        )
        assertEquals(3, ranked1.size)
        assertTrue(ranked1.any { it.mac == "AA:BB:CC:DD:EE:02" })
        assertEquals("AA:BB:CC:DD:EE:03", ranked1.last().mac)

        // 2. Actively connected DitooPro-Light (even cached as LE) ranks #1 above offline Ditoo-audio
        val ranked2 = DitooBluetooth.rankPairedDevices(
            listOf(
                BondedCandidate(name = "Ditoo-audio", mac = "AA:BB:CC:DD:EE:01", isLeOnly = false, isConnected = false),
                BondedCandidate(name = "DitooPro-Light", mac = "AA:BB:CC:DD:EE:02", isLeOnly = true, isConnected = true),
                BondedCandidate(name = "Other BT Audio", mac = "AA:BB:CC:DD:EE:03", isLeOnly = false, isConnected = false),
            )
        )
        assertEquals("AA:BB:CC:DD:EE:02", ranked2.first().mac)
        assertTrue(ranked2.first().active)

        // 3. DitooPro-Audio (LE-cached) with matching lastMac beats offline Ditoo-audio
        val ranked3 = DitooBluetooth.rankPairedDevices(
            listOf(
                BondedCandidate(name = "Ditoo-audio", mac = "AA:BB:CC:DD:EE:01", isLeOnly = false, isConnected = false),
                BondedCandidate(name = "DitooPro-Audio", mac = "AA:BB:CC:DD:EE:02", isLeOnly = true, isConnected = false),
            ),
            lastMac = "aa:bb:cc:dd:ee:02",
        )
        assertEquals("AA:BB:CC:DD:EE:02", ranked3.first().mac)

        // 4. Renamed connected speaker ranks ahead of offline non-Ditoo, while legacy Ditoo-light stays at bottom
        val ranked4 = DitooBluetooth.rankPairedDevices(
            listOf(
                BondedCandidate(name = "Ditoo-light", mac = "AA:BB:CC:DD:EE:04", isLeOnly = true, isConnected = false),
                BondedCandidate(name = "Other BT Audio", mac = "AA:BB:CC:DD:EE:03", isLeOnly = false, isConnected = false),
                BondedCandidate(name = "Kitchen Speaker", mac = "AA:BB:CC:DD:EE:05", isLeOnly = false, isConnected = true),
            )
        )
        assertEquals(listOf("AA:BB:CC:DD:EE:05", "AA:BB:CC:DD:EE:03", "AA:BB:CC:DD:EE:04"), ranked4.map { it.mac })
    }
}
