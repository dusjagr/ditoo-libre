package org.sgmk.ditoolibre

import android.Manifest
import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothSocket
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.content.ContextCompat
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import java.util.UUID
import java.util.concurrent.CompletableFuture
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException
import java.util.concurrent.atomic.AtomicLong
import java.util.concurrent.locks.ReentrantLock

data class PairedDitoo(val name: String, val mac: String, val active: Boolean = false)

data class BondedCandidate(
    val name: String,
    val mac: String,
    val isLeOnly: Boolean = false,
    val isConnected: Boolean = false,
    val rawName: String = name,
)

class DitooBluetooth(private val context: Context) {

    companion object {
        val SPP_UUID: UUID = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB")
        private const val MID_VOL = 12
        private const val MAX_RX_BUF = 4096
        private const val MAX_CONNECT_DRAIN_BYTES = 4096
        private const val PREFS_NAME = "ditoo_prefs"
        private const val PREF_LAST_MAC = "last_mac"

        fun rankPairedDevices(candidates: List<BondedCandidate>, lastMac: String? = null): List<PairedDitoo> {
            val normalizedLast = lastMac?.trim()?.uppercase()?.takeIf { it.isNotEmpty() }
            val dedup = LinkedHashMap<String, BondedCandidate>()
            for (c in candidates) {
                val mac = c.mac.trim().uppercase()
                if (mac.isEmpty()) continue
                val cleaned = c.copy(mac = mac)
                val prev = dedup[mac]
                if (prev == null ||
                    (cleaned.isConnected && !prev.isConnected) ||
                    (!cleaned.isLeOnly && prev.isLeOnly) ||
                    (cleaned.name.isNotBlank() && prev.name == prev.mac)
                ) {
                    dedup[mac] = cleaned
                }
            }

            fun sortKey(c: BondedCandidate): Triple<Int, Int, String> {
                val low = "${c.rawName} ${c.name}".lowercase()
                val isLegacyNonProLight = "ditoo-light" in low && "pro" !in low
                val isDitooPro = "ditoopro" in low || "ditoo pro" in low
                val isDitooAudio = "ditoo-audio" in low || "ditoopro-audio" in low
                val isDitooAny = ("ditoo" in low || "divoom" in low) && !isLegacyNonProLight
                val lastMatch = normalizedLast != null && c.mac == normalizedLast
                val tier = when {
                    isDitooAny && c.isConnected -> 0
                    isDitooAny && lastMatch -> 1
                    isDitooPro || isDitooAudio -> 2
                    isDitooAny -> 3
                    !isLegacyNonProLight && c.isConnected -> 4
                    !isLegacyNonProLight && !c.isLeOnly -> 5
                    !isLegacyNonProLight -> 6
                    else -> 7
                }
                val tie = (if (isDitooAudio) 0 else 2) + (if (!c.isLeOnly) 0 else 1)
                return Triple(tier, tie, c.name.lowercase())
            }

            return dedup.values
                .sortedWith(compareBy({ sortKey(it).first }, { sortKey(it).second }, { sortKey(it).third }))
                .map { PairedDitoo(name = it.name, mac = it.mac, active = it.isConnected) }
        }
    }

    private class ActiveConn(
        val socket: BluetoothSocket,
        val outStream: OutputStream,
        val inStream: InputStream,
        val gen: Long,
        @Volatile var open: Boolean = true,
    )

    private val connectLock = Any()
    private val txLock = ReentrantLock()
    private val connGen = AtomicLong(0L)

    @Volatile private var activeConn: ActiveConn? = null
    @Volatile private var pendingSocket: BluetoothSocket? = null
    @Volatile private var rxThread: Thread? = null

    @Volatile private var lastConnectFailNanos: Long = 0L
    @Volatile private var lastWorkingStrategy: String? = null
    @Volatile private var suppressSunUntilNanos: Long = 0L
    @Volatile private var pendingAlarmFuture: CompletableFuture<List<AlarmSlot>>? = null
    @Volatile private var lastVol: Int? = null
    private val buttonEvents = ConcurrentLinkedQueue<String>()

    fun pushButtonEvent(ev: String) {
        if (buttonEvents.size < 64) buttonEvents.add(ev)
    }

    fun drainButtonEvents(): List<String> {
        val out = mutableListOf<String>()
        while (true) {
            val ev = buttonEvents.poll() ?: break
            out.add(ev)
        }
        return out
    }

    @Volatile
    var selectedMac: String? = null

    @Volatile
    var brightness: Int = 95

    val isConnected: Boolean
        get() = activeConn?.let { it.open && it.socket.isConnected } == true

    fun isReconnectCoolingDown(cooldownMs: Long = 3000L): Boolean {
        val fail = lastConnectFailNanos
        if (fail == 0L) return false
        return (System.nanoTime() - fail) < cooldownMs * 1_000_000L
    }

    fun hasConnectPermission(): Boolean {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            ContextCompat.checkSelfPermission(context, Manifest.permission.BLUETOOTH_CONNECT) ==
                PackageManager.PERMISSION_GRANTED
        } else {
            true
        }
    }

    private fun adapter(): BluetoothAdapter? {
        val mgr = context.getSystemService(Context.BLUETOOTH_SERVICE) as? BluetoothManager
        return mgr?.adapter
    }

    private val prefs by lazy { context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE) }

    private fun lastConnectedMac(): String? = prefs.getString(PREF_LAST_MAC, null)

    private fun saveLastConnectedMac(mac: String) {
        try {
            prefs.edit().putString(PREF_LAST_MAC, mac).apply()
        } catch (_: Exception) {
        }
    }

    private fun isDeviceConnected(dev: BluetoothDevice): Boolean {
        return try {
            (dev.javaClass.getMethod("isConnected").invoke(dev) as? Boolean) == true
        } catch (_: Exception) {
            false
        }
    }

    private fun createRfcommChannelSocket(device: BluetoothDevice, channel: Int, insecure: Boolean): BluetoothSocket? {
        return try {
            val methodName = if (insecure) "createInsecureRfcommSocket" else "createRfcommSocket"
            val m = device.javaClass.getMethod(methodName, Int::class.javaPrimitiveType)
            m.invoke(device, channel) as? BluetoothSocket
        } catch (_: Exception) {
            null
        }
    }

    @SuppressLint("MissingPermission")
    fun listPairedDitoos(): List<PairedDitoo> {
        if (!hasConnectPermission()) return emptyList()
        val bt = adapter() ?: return emptyList()
        return try {
            val bonded = bt.bondedDevices ?: emptySet()
            val candidates = bonded.map { dev ->
                val rawName = dev.name ?: dev.address
                val aliasName = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) dev.alias else null
                val displayName = aliasName?.takeIf { it.isNotBlank() }
                    ?: dev.name?.takeIf { it.isNotBlank() }
                    ?: dev.address
                BondedCandidate(
                    name = displayName,
                    mac = dev.address,
                    isLeOnly = dev.type == BluetoothDevice.DEVICE_TYPE_LE,
                    isConnected = isDeviceConnected(dev),
                    rawName = rawName,
                )
            }
            rankPairedDevices(candidates, lastMac = lastConnectedMac())
        } catch (_: SecurityException) {
            emptyList()
        }
    }

    @SuppressLint("MissingPermission")
    fun connect(mac: String? = null) {
        if (!hasConnectPermission()) {
            throw SecurityException("Bluetooth permission not granted")
        }
        val bt = adapter() ?: throw IllegalStateException("Bluetooth not available on this device")
        if (!bt.isEnabled) {
            throw IllegalStateException("Bluetooth is turned off — enable Bluetooth first")
        }
        val rawMac = mac?.takeIf { it.isNotBlank() }
            ?: selectedMac?.takeIf { it.isNotBlank() }
            ?: listPairedDitoos().firstOrNull {
                val low = it.name.lowercase()
                "ditoo" in low || "divoom" in low
            }?.mac
            ?: listPairedDitoos().firstOrNull()?.mac
            ?: throw IllegalStateException("No paired Ditoo found — pair Ditoo-audio or DitooPro-Audio in Android Bluetooth settings")

        val targetMac = rawMac.trim().uppercase()
        require(BluetoothAdapter.checkBluetoothAddress(targetMac)) { "Invalid Bluetooth MAC: $targetMac" }

        synchronized(connectLock) {
            if (isConnected && (mac == null || targetMac == selectedMac?.uppercase())) {
                return
            }
            closeCurrentConn()
            val myGen = connGen.incrementAndGet()
            selectedMac = targetMac

            val device = bt.getRemoteDevice(targetMac)
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S) {
                try {
                    bt.cancelDiscovery()
                } catch (_: SecurityException) {
                }
            }

            val channels = if ("pro" in (device.name ?: "").lowercase()) listOf(2, 1) else listOf(1, 2)
            val baseStrategies = mutableListOf<Pair<String, () -> BluetoothSocket?>>().apply {
                add("uuid_sec" to { device.createRfcommSocketToServiceRecord(SPP_UUID) })
                add("uuid_insec" to { device.createInsecureRfcommSocketToServiceRecord(SPP_UUID) })
                for (ch in channels) {
                    add("ch${ch}_insec" to { createRfcommChannelSocket(device, ch, insecure = true) })
                    add("ch${ch}_sec" to { createRfcommChannelSocket(device, ch, insecure = false) })
                }
            }
            val preferred = lastWorkingStrategy
            val socketStrategies = if (preferred != null) {
                val match = baseStrategies.filter { it.first == preferred }
                val rest = baseStrategies.filter { it.first != preferred }
                match + rest
            } else {
                baseStrategies
            }

            var sock: BluetoothSocket? = null
            var lastErr: Exception? = null
            for ((label, factory) in socketStrategies) {
                if (connGen.get() != myGen) {
                    throw IOException("Connection cancelled")
                }
                try {
                    val candidate = factory() ?: continue
                    pendingSocket = candidate
                    try {
                        candidate.connect()
                    } finally {
                        if (pendingSocket === candidate) pendingSocket = null
                    }
                    if (connGen.get() != myGen) {
                        closeSocketQuietly(candidate)
                        throw IOException("Connection cancelled")
                    }
                    sock = candidate
                    lastWorkingStrategy = label
                    break
                } catch (e: Exception) {
                    lastErr = e
                    closeSocketQuietly(pendingSocket)
                    pendingSocket = null
                    sock = null
                }
            }
            if (sock == null) {
                lastConnectFailNanos = System.nanoTime()
                throw IOException("Could not connect to $targetMac over SPP: ${lastErr?.message}", lastErr)
            }

            val conn: ActiveConn
            try {
                val out = sock.outputStream
                val ins = sock.inputStream
                // DitooPro drops commands sent immediately after RFCOMM connect
                Thread.sleep(550)
                suppressSunUntilNanos = System.nanoTime() + 750_000_000L
                out.write(DitooProtocol.cmdBrightness(brightness))
                out.flush()
                // Drain initial brightness status reply (e.g. DitooPro 04 46 55) before RxThread starts
                Thread.sleep(150)
                val tmp = ByteArray(256)
                var drained = 0
                while (drained < MAX_CONNECT_DRAIN_BYTES) {
                    val avail = ins.available()
                    if (avail <= 0) break
                    val n = ins.read(tmp, 0, minOf(avail, tmp.size))
                    if (n <= 0) break
                    drained += n
                }
                if (connGen.get() != myGen) {
                    closeSocketQuietly(sock)
                    throw IOException("Connection cancelled")
                }
                conn = ActiveConn(sock, out, ins, myGen)
                activeConn = conn
                lastVol = null
                lastConnectFailNanos = 0L
                saveLastConnectedMac(targetMac)
            } catch (e: InterruptedException) {
                closeSocketQuietly(sock)
                lastConnectFailNanos = System.nanoTime()
                Thread.currentThread().interrupt()
                throw IOException("Connection interrupted", e)
            } catch (e: Exception) {
                closeSocketQuietly(sock)
                lastConnectFailNanos = System.nanoTime()
                throw (e as? IOException ?: IOException("Could not initialize RFCOMM stream: ${e.message}", e))
            }
            startRxThread(conn)
        }
    }

    private fun startRxThread(conn: ActiveConn) {
        rxThread?.interrupt()
        val th = Thread {
            val rxBuf = mutableListOf<Byte>()
            val tmp = ByteArray(256)
            var suppressMidUntilNanos = 0L
            try {
                while (!Thread.currentThread().isInterrupted && conn.open && conn.socket.isConnected) {
                    val n = conn.inStream.read(tmp)
                    if (n < 0) break
                    if (n == 0) continue

                    if (rxBuf.size + n > MAX_RX_BUF) {
                        val drop = minOf(rxBuf.size, (rxBuf.size + n) - MAX_RX_BUF)
                        if (drop > 0) rxBuf.subList(0, drop).clear()
                    }
                    for (i in 0 until n) rxBuf.add(tmp[i])

                    for (pkt in DitooProtocol.parsePackets(rxBuf)) {
                        if (pkt.size < 6) continue
                        val payload = pkt.copyOfRange(3, pkt.size - 3)
                        if (payload.size >= 3 &&
                            (payload[0].toInt() and 0xFF) == 0x04 &&
                            (payload[2].toInt() and 0xFF) == 0x55
                        ) {
                            val cmd = payload[1].toInt() and 0xFF
                            when (cmd) {
                                0x42 -> {
                                    pendingAlarmFuture?.complete(DitooProtocol.parseAlarmsResponse(pkt))
                                }
                                0x09 -> if (payload.size >= 4) {
                                    val vol = payload[3].toInt() and 0xFF
                                    val prev = lastVol
                                    lastVol = vol
                                    val nowNs = System.nanoTime()
                                    if (prev != null && nowNs >= suppressMidUntilNanos) {
                                        if (vol > prev || (vol == 16 && prev == 16)) {
                                            pushButtonEvent("vol_up")
                                        } else if (vol < prev || (vol == 0 && prev == 0)) {
                                            pushButtonEvent("vol_down")
                                        }
                                        if (vol <= 2 || vol >= 14) {
                                            suppressMidUntilNanos = nowNs + 450_000_000L
                                            lastVol = MID_VOL
                                            sendPacketOn(conn, DitooProtocol.cmdVolume(MID_VOL))
                                        }
                                    }
                                }
                                0x46 -> {
                                    if (System.nanoTime() >= suppressSunUntilNanos) {
                                        pushButtonEvent("sun")
                                    }
                                }
                            }
                        }
                    }
                }
            } catch (_: Exception) {
            } finally {
                if (activeConn === conn) {
                    closeConn(conn)
                }
            }
        }.apply {
            isDaemon = true
            name = "DitooRx"
            start()
        }
        rxThread = th
    }

    private fun noteTxOpcode(pkt: ByteArray) {
        if (pkt.size >= 4 && (pkt[3].toInt() and 0xFF) == 0x74) {
            suppressSunUntilNanos = System.nanoTime() + 600_000_000L
        }
    }

    private fun writePacketLocked(conn: ActiveConn, pkt: ByteArray): Boolean {
        if (!conn.open || !conn.socket.isConnected || activeConn !== conn) return false
        return try {
            noteTxOpcode(pkt)
            conn.outStream.write(pkt)
            conn.outStream.flush()
            true
        } catch (_: Exception) {
            closeConn(conn)
            false
        }
    }

    private fun sendPacketOn(conn: ActiveConn, pkt: ByteArray): Boolean {
        txLock.lock()
        return try {
            writePacketLocked(conn, pkt)
        } finally {
            txLock.unlock()
        }
    }

    fun trySendPacket(pkt: ByteArray): Boolean {
        val conn = activeConn ?: return false
        if (!txLock.tryLock()) return false
        return try {
            writePacketLocked(conn, pkt)
        } finally {
            txLock.unlock()
        }
    }

    fun sendPacket(pkt: ByteArray): Boolean {
        val conn = activeConn ?: return false
        return sendPacketOn(conn, pkt)
    }

    fun sendPacketWithReconnect(pkt: ByteArray) {
        if (isConnected && sendPacket(pkt)) return
        connect()
        if (!sendPacket(pkt)) {
            throw IOException("Failed to send packet to Ditoo")
        }
    }

    fun sendFrame(pixels: IntArray): Boolean = sendPacket(DitooProtocol.encode16x16Frame(pixels))

    private fun sendChunkSequenceOnce(packets: List<ByteArray>, delayMs: Long, postTailDelayMs: Long, tailPkt: ByteArray? = null): Boolean {
        val conn = activeConn ?: return false
        txLock.lock()
        return try {
            if (!conn.open || !conn.socket.isConnected || activeConn !== conn) return false
            try {
                for (pkt in packets) {
                    noteTxOpcode(pkt)
                    conn.outStream.write(pkt)
                    conn.outStream.flush()
                    if (delayMs > 0) Thread.sleep(delayMs)
                }
                if (tailPkt != null) {
                    if (postTailDelayMs > 0) Thread.sleep(postTailDelayMs)
                    noteTxOpcode(tailPkt)
                    conn.outStream.write(tailPkt)
                    conn.outStream.flush()
                }
                true
            } catch (_: Exception) {
                closeConn(conn)
                false
            }
        } finally {
            txLock.unlock()
        }
    }

    fun uploadAnim(frames: List<Pair<IntArray, Int>>, delayMs: Long = 50L): Int {
        val (totalLen, packets) = DitooProtocol.buildAnimChunks(frames)
        if (!isConnected) connect()
        if (!sendChunkSequenceOnce(packets, delayMs, 0L)) {
            connect()
            if (!sendChunkSequenceOnce(packets, delayMs, 0L)) {
                throw IOException("Failed to upload animation to Ditoo")
            }
        }
        Thread.sleep(350L)
        return totalLen
    }

    fun uploadSoundReactive(
        frames: List<Pair<IntArray, Int>>,
        slot: Int = 2,
        activateVizId: Int = 11 + slot,
        delayMs: Long = 50L,
    ): Int {
        val (totalLen, packets) = DitooProtocol.buildSoundReactiveChunks(frames, slot = slot)
        val activatePkt = DitooProtocol.cmdVisualizerExt(activateVizId)
        if (!isConnected) connect()
        if (!sendChunkSequenceOnce(packets, delayMs, 150L, tailPkt = activatePkt)) {
            connect()
            if (!sendChunkSequenceOnce(packets, delayMs, 150L, tailPkt = activatePkt)) {
                throw IOException("Failed to upload sound-reactive visualizer to Ditoo")
            }
        }
        Thread.sleep(350L)
        return totalLen
    }

    fun queryAlarms(timeoutMs: Long = 1500L): List<AlarmSlot> {
        if (!isConnected) connect()
        val fut = CompletableFuture<List<AlarmSlot>>()
        pendingAlarmFuture = fut
        return try {
            sendPacketWithReconnect(DitooProtocol.cmdGetAlarms())
            try {
                fut.get(timeoutMs, TimeUnit.MILLISECONDS)
            } catch (_: TimeoutException) {
                emptyList()
            }
        } finally {
            if (pendingAlarmFuture === fut) pendingAlarmFuture = null
        }
    }

    private fun closeSocketQuietly(sock: BluetoothSocket?) {
        if (sock == null) return
        try {
            sock.close()
        } catch (_: Exception) {
        }
    }

    private fun closeConn(conn: ActiveConn?) {
        if (conn == null) return
        conn.open = false
        if (activeConn === conn) {
            activeConn = null
        }
        if (Thread.currentThread() !== rxThread) {
            rxThread?.interrupt()
        }
        try {
            conn.inStream.close()
        } catch (_: Exception) {
        }
        try {
            conn.outStream.close()
        } catch (_: Exception) {
        }
        closeSocketQuietly(conn.socket)
    }

    private fun closeCurrentConn() {
        val pend = pendingSocket
        pendingSocket = null
        closeSocketQuietly(pend)

        val cur = activeConn
        activeConn = null
        closeConn(cur)
        rxThread = null
    }

    fun close() {
        connGen.incrementAndGet()
        pendingAlarmFuture?.complete(emptyList())
        pendingAlarmFuture = null
        closeCurrentConn()
    }
}
