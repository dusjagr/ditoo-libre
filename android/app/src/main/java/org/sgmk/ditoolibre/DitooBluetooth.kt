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
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import java.util.UUID
import java.util.concurrent.ConcurrentLinkedQueue

data class PairedDitoo(val name: String, val mac: String)

class DitooBluetooth(private val context: Context) {

    companion object {
        val SPP_UUID: UUID = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB")
        private const val MID_VOL = 12
    }

    private val lock = Any()
    private var socket: BluetoothSocket? = null
    private var outStream: OutputStream? = null
    private var inStream: InputStream? = null
    private var rxThread: Thread? = null

    @Volatile private var queryingAlarms: Boolean = false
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
        get() = synchronized(lock) { socket?.isConnected == true }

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

    @SuppressLint("MissingPermission")
    fun listPairedDitoos(): List<PairedDitoo> {
        if (!hasConnectPermission()) return emptyList()
        val bt = adapter() ?: return emptyList()
        val bonded = try {
            bt.bondedDevices ?: emptySet()
        } catch (_: SecurityException) {
            emptySet()
        }

        val audioFirst = mutableListOf<PairedDitoo>()
        val otherDitoos = mutableListOf<PairedDitoo>()
        val classicOthers = mutableListOf<PairedDitoo>()

        for (dev in bonded) {
            val name = dev.name ?: dev.address
            val low = name.lowercase()
            if ("ditoo-light" in low) continue
            if (dev.type == BluetoothDevice.DEVICE_TYPE_LE) continue

            val item = PairedDitoo(name = name, mac = dev.address)
            when {
                "ditoo-audio" in low || "ditoopro-audio" in low -> audioFirst.add(item)
                "ditoo" in low -> otherDitoos.add(item)
                else -> classicOthers.add(item)
            }
        }
        return audioFirst + otherDitoos + classicOthers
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
        val targetMac = mac?.takeIf { it.isNotBlank() }
            ?: selectedMac?.takeIf { it.isNotBlank() }
            ?: listPairedDitoos().firstOrNull { "ditoo" in it.name.lowercase() }?.mac
            ?: listPairedDitoos().firstOrNull()?.mac
            ?: throw IllegalStateException("No paired Ditoo found — pair Ditoo-audio or DitooPro-Audio in Android Bluetooth settings")

        synchronized(lock) {
            closeUnlocked()
            selectedMac = targetMac
            val device = bt.getRemoteDevice(targetMac)
            try {
                bt.cancelDiscovery()
            } catch (_: SecurityException) {
            }

            var sock: BluetoothSocket? = null
            var lastErr: Exception? = null
            for (insecure in listOf(false, true)) {
                try {
                    sock = if (insecure) {
                        device.createInsecureRfcommSocketToServiceRecord(SPP_UUID)
                    } else {
                        device.createRfcommSocketToServiceRecord(SPP_UUID)
                    }
                    sock.connect()
                    break
                } catch (e: Exception) {
                    lastErr = e
                    try {
                        sock?.close()
                    } catch (_: IOException) {
                    }
                    sock = null
                }
            }
            if (sock == null) {
                throw IOException("Could not connect to $targetMac over SPP: ${lastErr?.message}", lastErr)
            }

            socket = sock
            outStream = sock.outputStream
            inStream = sock.inputStream
            lastVol = null
            try {
                // DitooPro drops commands sent immediately after RFCOMM connect
                Thread.sleep(550)
                outStream?.write(DitooProtocol.cmdBrightness(brightness))
                outStream?.flush()
                // Drain initial brightness status reply (e.g. DitooPro 04 46 55) before RxThread starts
                Thread.sleep(150)
                val ins = inStream
                if (ins != null) {
                    val avail = ins.available()
                    if (avail > 0) {
                        val discard = ByteArray(avail)
                        ins.read(discard, 0, avail)
                    }
                }
            } catch (e: IOException) {
                closeUnlocked()
                throw e
            } catch (_: InterruptedException) {
            }
            startRxThreadUnlocked(sock)
        }
    }

    private fun startRxThreadUnlocked(sock: BluetoothSocket) {
        rxThread?.interrupt()
        val th = Thread {
            val rxBuf = mutableListOf<Byte>()
            val tmp = ByteArray(256)
            var suppressMidUntil = 0L
            while (!Thread.currentThread().isInterrupted && sock.isConnected) {
                if (queryingAlarms) {
                    try {
                        Thread.sleep(30)
                    } catch (_: InterruptedException) {
                        break
                    }
                    continue
                }
                val n = try {
                    val ins = sock.inputStream
                    val avail = ins.available()
                    if (avail > 0) ins.read(tmp, 0, minOf(avail, tmp.size)) else 0
                } catch (_: IOException) {
                    break
                }
                if (n <= 0) {
                    try {
                        Thread.sleep(25)
                    } catch (_: InterruptedException) {
                        break
                    }
                    continue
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
                            0x09 -> if (payload.size >= 4) {
                                val vol = payload[3].toInt() and 0xFF
                                val prev = lastVol
                                lastVol = vol
                                val now = System.currentTimeMillis()
                                if (prev != null && now >= suppressMidUntil) {
                                    if (vol > prev || (vol == 16 && prev == 16)) {
                                        pushButtonEvent("vol_up")
                                    } else if (vol < prev || (vol == 0 && prev == 0)) {
                                        pushButtonEvent("vol_down")
                                    }
                                    if (vol <= 2 || vol >= 14) {
                                        suppressMidUntil = now + 450L
                                        lastVol = MID_VOL
                                        sendPacket(DitooProtocol.cmdVolume(MID_VOL))
                                    }
                                }
                            }
                            0x46 -> pushButtonEvent("sun")
                        }
                    }
                }
            }
        }.apply {
            isDaemon = true
            name = "DitooRx"
            start()
        }
        rxThread = th
    }

    fun sendPacket(pkt: ByteArray): Boolean {
        synchronized(lock) {
            val out = outStream ?: return false
            return try {
                out.write(pkt)
                out.flush()
                true
            } catch (_: IOException) {
                closeUnlocked()
                false
            }
        }
    }

    fun sendPacketWithReconnect(pkt: ByteArray) {
        if (!isConnected) {
            connect()
        }
        if (!sendPacket(pkt)) {
            connect()
            if (!sendPacket(pkt)) {
                throw IOException("Failed to send packet to Ditoo")
            }
        }
    }

    fun sendFrame(pixels: IntArray): Boolean = sendPacket(DitooProtocol.encode16x16Frame(pixels))

    fun uploadAnim(frames: List<Pair<IntArray, Int>>, delayMs: Long = 50L): Int {
        if (!isConnected) connect()
        val (totalLen, packets) = DitooProtocol.buildAnimChunks(frames)
        for (pkt in packets) {
            sendPacketWithReconnect(pkt)
            if (delayMs > 0) Thread.sleep(delayMs)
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
        if (!isConnected) connect()
        val (totalLen, packets) = DitooProtocol.buildSoundReactiveChunks(frames, slot = slot)
        for (pkt in packets) {
            sendPacketWithReconnect(pkt)
            if (delayMs > 0) Thread.sleep(delayMs)
        }
        Thread.sleep(150L)
        sendPacketWithReconnect(DitooProtocol.cmdVisualizerExt(activateVizId))
        Thread.sleep(350L)
        return totalLen
    }

    fun queryAlarms(timeoutMs: Long = 1200L): List<AlarmSlot> {
        if (!isConnected) connect()
        queryingAlarms = true
        try {
            Thread.sleep(40)
            synchronized(lock) {
                val ins = inStream ?: throw IOException("Not connected")
                // Drain any stale buffered bytes first
                while (ins.available() > 0) {
                    ins.skip(ins.available().toLong())
                }
                val out = outStream ?: throw IOException("Not connected")
                out.write(DitooProtocol.cmdGetAlarms())
                out.flush()

                val deadline = System.currentTimeMillis() + timeoutMs
                val buf = ByteArrayOutputStream()
                val tmp = ByteArray(1024)
                while (System.currentTimeMillis() < deadline) {
                    val avail = ins.available()
                    if (avail > 0) {
                        val n = ins.read(tmp, 0, minOf(avail, tmp.size))
                        if (n > 0) {
                            buf.write(tmp, 0, n)
                            val alarms = DitooProtocol.parseAlarmsResponse(buf.toByteArray())
                            if (alarms.isNotEmpty()) return alarms
                        }
                    } else {
                        Thread.sleep(40)
                    }
                }
                return DitooProtocol.parseAlarmsResponse(buf.toByteArray())
            }
        } finally {
            queryingAlarms = false
        }
    }

    private fun closeUnlocked() {
        rxThread?.interrupt()
        rxThread = null
        try {
            inStream?.close()
        } catch (_: IOException) {
        }
        try {
            outStream?.close()
        } catch (_: IOException) {
        }
        try {
            socket?.close()
        } catch (_: IOException) {
        }
        inStream = null
        outStream = null
        socket = null
    }

    fun close() {
        synchronized(lock) {
            closeUnlocked()
        }
    }
}
