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

data class PairedDitoo(val name: String, val mac: String)

class DitooBluetooth(private val context: Context) {

    companion object {
        val SPP_UUID: UUID = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB")
    }

    private val lock = Any()
    private var socket: BluetoothSocket? = null
    private var outStream: OutputStream? = null
    private var inStream: InputStream? = null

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
                "ditoo-audio" in low -> audioFirst.add(item)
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
            ?: throw IllegalStateException("No paired Ditoo-audio found — pair Ditoo-audio in Android Bluetooth settings")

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
            try {
                outStream?.write(DitooProtocol.cmdBrightness(brightness))
                outStream?.flush()
            } catch (e: IOException) {
                closeUnlocked()
                throw e
            }
        }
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
        return totalLen
    }

    fun queryAlarms(timeoutMs: Long = 1200L): List<AlarmSlot> {
        if (!isConnected) connect()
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
    }

    private fun closeUnlocked() {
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
