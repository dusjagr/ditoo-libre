package org.sgmk.ditoolibre

import android.content.res.AssetManager
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedInputStream
import java.io.IOException
import java.io.OutputStream
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.net.URLDecoder
import java.nio.charset.StandardCharsets
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

class LocalHubServer(
    private val assets: AssetManager,
    private val bt: DitooBluetooth,
) {
    private val running = AtomicBoolean(false)
    private var serverSocket: ServerSocket? = null
    private val executor = Executors.newCachedThreadPool()
    private var streamThread: Thread? = null

    @Volatile var port: Int = 0
        private set

    @Volatile private var overrideActive: Boolean = false
    @Volatile private var activePreset: String? = null
    @Volatile private var lastPreset: String? = null
    @Volatile private var livePixels: IntArray? = null
    @Volatile private var liveState: String = "IDLE"
    @Volatile private var liveLabel: String = ""

    fun start(): Int {
        if (running.get()) return port
        val ss = ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"))
        serverSocket = ss
        port = ss.localPort
        running.set(true)

        executor.execute {
            while (running.get()) {
                val client = try {
                    ss.accept()
                } catch (_: IOException) {
                    break
                }
                executor.execute { handleClient(client) }
            }
        }
        return port
    }

    fun stop() {
        running.set(false)
        activePreset = null
        try {
            serverSocket?.close()
        } catch (_: IOException) {
        }
        serverSocket = null
        streamThread?.interrupt()
        streamThread = null
        executor.shutdownNow()
    }

    private fun ensureStreamThread() {
        if (streamThread?.isAlive == true) return
        val th = Thread {
            val t0 = System.nanoTime()
            while (running.get() && !Thread.currentThread().isInterrupted) {
                val kind = activePreset
                if (kind == null || overrideActive) {
                    try {
                        Thread.sleep(100)
                    } catch (_: InterruptedException) {
                        break
                    }
                    continue
                }
                val t = (System.nanoTime() - t0) / 1_000_000_000.0
                val px = ProceduralVisuals.renderKind(kind, t)
                livePixels = px
                liveState = "PLAYING"
                liveLabel = kind
                try {
                    bt.sendPacketWithReconnect(DitooProtocol.encode16x16Frame(px))
                } catch (_: Exception) {
                    try {
                        Thread.sleep(800)
                    } catch (_: InterruptedException) {
                        break
                    }
                }
                try {
                    Thread.sleep(140)
                } catch (_: InterruptedException) {
                    break
                }
            }
        }.apply {
            isDaemon = true
            name = "DitooStream"
            start()
        }
        streamThread = th
    }

    private fun startPreset(kind: String) {
        activePreset = kind
        lastPreset = kind
        overrideActive = false
        ensureStreamThread()
    }

    private fun handleClient(socket: Socket) {
        socket.use { sock ->
            sock.soTimeout = 10_000
            val ins = BufferedInputStream(sock.getInputStream())
            val out = sock.getOutputStream()

            val requestLine = readLine(ins) ?: return
            val parts = requestLine.split(" ")
            if (parts.size < 2) return
            val method = parts[0].uppercase()
            val rawTarget = parts[1]

            var contentLength = 0
            while (true) {
                val h = readLine(ins) ?: break
                if (h.isEmpty()) break
                val colon = h.indexOf(':')
                if (colon > 0) {
                    val key = h.substring(0, colon).trim().lowercase()
                    val value = h.substring(colon + 1).trim()
                    if (key == "content-length") {
                        contentLength = value.toIntOrNull() ?: 0
                    }
                }
            }

            val bodyBytes = if (contentLength > 0) readExact(ins, contentLength) else ByteArray(0)
            val bodyStr = String(bodyBytes, StandardCharsets.UTF_8)

            val qIdx = rawTarget.indexOf('?')
            val path = if (qIdx >= 0) rawTarget.substring(0, qIdx) else rawTarget
            val query = if (qIdx >= 0) rawTarget.substring(qIdx + 1) else ""

            if (method == "OPTIONS") {
                sendRaw(out, 204, "text/plain", ByteArray(0))
                return
            }

            if (method == "GET") {
                handleGet(path, query, out)
                return
            }

            if (method == "POST") {
                handlePost(path, bodyStr, out)
                return
            }

            sendJson(out, 405, JSONObject().put("ok", false).put("error", "Method not allowed"))
        }
    }

    private fun handleGet(path: String, query: String, out: OutputStream) {
        when (path) {
            "/", "/index.html", "/guide" -> sendAsset(out, "index.html")
            "/controls", "/controls.html", "/alarms" -> sendAsset(out, "controls.html")
            "/bruce", "/bruce.html" -> sendAsset(out, "bruce.html")
            "/fire", "/fire.html" -> sendAsset(out, "fire.html")
            "/23q", "/23q.html" -> sendAsset(out, "23q.html")
            "/studio", "/studio.html", "/ditoo_pixel_studio.html" -> sendAsset(out, "studio.html")
            "/simple", "/simple.html" -> sendAsset(out, "simple.html")
            "/audio/jingles/c64_bruce_lee_sid.wav" -> sendAsset(out, "c64_bruce_lee_sid.wav", "audio/wav")
            "/favicon.ico" -> sendRaw(out, 204, "image/x-icon", ByteArray(0))
            "/api/ping" -> {
                sendJson(
                    out,
                    200,
                    JSONObject()
                        .put("ok", true)
                        .put("connected", bt.isConnected)
                        .put("mode", "android")
                        .put("override", overrideActive),
                )
            }
            "/api/events" -> {
                val arr = JSONArray()
                for (ev in bt.drainButtonEvents()) arr.put(ev)
                sendJson(out, 200, JSONObject().put("ok", true).put("events", arr))
            }
            "/api/live" -> {
                val obj = JSONObject()
                    .put("ok", true)
                    .put("connected", bt.isConnected)
                    .put("mode", "android")
                    .put("state", liveState)
                    .put("label", liveLabel)
                    .put("override", overrideActive)
                val px = livePixels
                if (px != null) {
                    obj.put("pixels", pixelsToJsonArray(px))
                } else {
                    obj.put("pixels", JSONObject.NULL)
                }
                sendJson(out, 200, obj)
            }
            "/api/modes_preview" -> {
                val t = System.nanoTime() / 1_000_000_000.0
                val frames = JSONObject()
                for (kind in ProceduralVisuals.ALL_PREVIEW_KINDS) {
                    frames.put(kind, pixelsToJsonArray(ProceduralVisuals.renderKind(kind, t)))
                }
                sendJson(out, 200, JSONObject().put("ok", true).put("frames", frames))
            }
            "/api/preview" -> {
                val kind = parseQueryParam(query, "kind") ?: "dingir"
                val t = System.nanoTime() / 1_000_000_000.0
                sendJson(
                    out,
                    200,
                    JSONObject()
                        .put("ok", true)
                        .put("kind", kind)
                        .put("pixels", pixelsToJsonArray(ProceduralVisuals.renderKind(kind, t))),
                )
            }
            "/api/alarms" -> {
                try {
                    val alarms = bt.queryAlarms()
                    val arr = JSONArray()
                    for (al in alarms) {
                        arr.put(
                            JSONObject()
                                .put("slot", al.slot)
                                .put("enabled", al.enabled)
                                .put("hour", al.hour)
                                .put("minute", al.minute)
                                .put("week_bits", al.weekBits)
                                .put("mode", al.mode)
                                .put("tone", al.tone)
                                .put("volume", al.volume)
                        )
                    }
                    sendJson(out, 200, JSONObject().put("ok", true).put("alarms", arr))
                } catch (e: Exception) {
                    sendJson(out, 500, JSONObject().put("ok", false).put("error", e.message ?: "Error"))
                }
            }
            else -> {
                if (path.startsWith("/audio/")) {
                    val fname = path.substringAfterLast('/')
                    if (fname.isNotEmpty() && !fname.contains("..")) {
                        val ct = if (fname.endsWith(".mp3")) "audio/mpeg" else if (fname.endsWith(".ogg")) "audio/ogg" else "audio/wav"
                        sendAsset(out, fname, ct)
                        return
                    }
                }
                sendJson(out, 404, JSONObject().put("ok", false).put("error", "Not found"))
            }
        }
    }

    private fun handlePost(path: String, bodyStr: String, out: OutputStream) {
        val data = try {
            if (bodyStr.isBlank()) JSONObject() else JSONObject(bodyStr)
        } catch (e: Exception) {
            sendJson(out, 400, JSONObject().put("ok", false).put("error", e.message ?: "Bad JSON"))
            return
        }

        when (path) {
            "/api/resume" -> {
                val lp = lastPreset
                if (lp != null) {
                    startPreset(lp)
                } else {
                    overrideActive = false
                }
                sendJson(
                    out,
                    200,
                    JSONObject()
                        .put("ok", true)
                        .put("override", false)
                        .put("preset", activePreset ?: JSONObject.NULL),
                )
            }
            "/api/play" -> {
                val kind = data.optString("kind", "dingir").ifBlank { "dingir" }
                startPreset(kind)
                sendJson(out, 200, JSONObject().put("ok", true).put("kind", kind))
            }
            "/api/stop" -> {
                activePreset = null
                sendJson(out, 200, JSONObject().put("ok", true))
            }
            "/api/frame" -> {
                val arr = data.optJSONArray("pixels")
                if (arr == null || arr.length() != 256) {
                    sendJson(out, 400, JSONObject().put("ok", false).put("error", "Expected 256 RGB pixels"))
                    return
                }
                val pixels = jsonArrayToPixels(arr)
                activePreset = null
                overrideActive = true
                livePixels = pixels
                liveState = "STUDIO"
                liveLabel = "Pixel Studio"
                try {
                    bt.sendPacketWithReconnect(DitooProtocol.encode16x16Frame(pixels))
                    sendJson(out, 200, JSONObject().put("ok", true))
                } catch (e: Exception) {
                    sendJson(out, 500, JSONObject().put("ok", false).put("error", e.message ?: "Send failed"))
                }
            }
            "/api/anim" -> {
                val framesIn = data.optJSONArray("frames")
                val durMs = data.optInt("duration_ms", 180)
                if (framesIn == null || framesIn.length() == 0) {
                    sendJson(out, 400, JSONObject().put("ok", false).put("error", "No frames provided"))
                    return
                }
                activePreset = null
                overrideActive = true
                val frames = mutableListOf<Pair<IntArray, Int>>()
                for (i in 0 until framesIn.length()) {
                    frames.add(jsonArrayToPixels(framesIn.getJSONArray(i)) to durMs)
                }
                try {
                    val totalBytes = bt.uploadAnim(frames)
                    sendJson(
                        out,
                        200,
                        JSONObject().put("ok", true).put("frames", frames.size).put("bytes", totalBytes),
                    )
                } catch (e: Exception) {
                    sendJson(out, 500, JSONObject().put("ok", false).put("error", e.message ?: "Upload failed"))
                }
            }
            "/api/alarm" -> {
                try {
                    val pkt = DitooProtocol.cmdAlarm(
                        hour = data.optInt("hour", 7),
                        minute = data.optInt("minute", 30),
                        enabled = data.optBoolean("enabled", true),
                        slot = data.optInt("slot", 0),
                        weekBits = data.optInt("week_bits", 0x7F),
                        mode = data.optInt("mode", 2),
                        tone = data.optInt("tone", 1),
                        volume = data.optInt("volume", 80),
                    )
                    bt.sendPacketWithReconnect(pkt)
                    sendJson(out, 200, JSONObject().put("ok", true))
                } catch (e: Exception) {
                    sendJson(out, 500, JSONObject().put("ok", false).put("error", e.message ?: "Alarm failed"))
                }
            }
            "/api/cmd" -> {
                val action = data.optString("action", "").trim().lowercase()
                try {
                    val pkt = when (action) {
                        "sync_time" -> DitooProtocol.cmdSetDateTime()
                        "clock" -> {
                            activePreset = null
                            overrideActive = true
                            val rgbArr = data.optJSONArray("rgb")
                            val r = rgbArr?.optInt(0, 255) ?: 255
                            val g = rgbArr?.optInt(1, 255) ?: 255
                            val b = rgbArr?.optInt(2, 255) ?: 255
                            DitooProtocol.cmdClock(
                                clockType = data.optInt("clock_type", 0),
                                showTime = data.optBoolean("show_time", true),
                                showWeather = data.optBoolean("show_weather", false),
                                showTemp = data.optBoolean("show_temp", false),
                                showCalendar = data.optBoolean("show_calendar", false),
                                r = r,
                                g = g,
                                b = b,
                            )
                        }
                        "lamp" -> {
                            activePreset = null
                            overrideActive = true
                            val rgbArr = data.optJSONArray("rgb")
                            val r = rgbArr?.optInt(0, 255) ?: 255
                            val g = rgbArr?.optInt(1, 200) ?: 200
                            val b = rgbArr?.optInt(2, 120) ?: 120
                            DitooProtocol.cmdLamp(
                                r = r,
                                g = g,
                                b = b,
                                brightness = data.optInt("brightness", 100),
                                lampType = data.optInt("lamp_type", 0),
                                power = data.optBoolean("power", true),
                            )
                        }
                        "vj" -> {
                            activePreset = null
                            overrideActive = true
                            DitooProtocol.cmdVjEffect(data.optInt("effect_id", 0))
                        }
                        "viz" -> {
                            activePreset = null
                            overrideActive = true
                            DitooProtocol.cmdVisualizer(data.optInt("viz_id", 0))
                        }
                        "scoreboard" -> {
                            activePreset = null
                            overrideActive = true
                            DitooProtocol.cmdScoreboard(data.optInt("red", 0), data.optInt("blue", 0))
                        }
                        "weather" -> {
                            activePreset = null
                            overrideActive = true
                            DitooProtocol.cmdWeather(data.optInt("temp_c", 20), data.optInt("weather_type", 1))
                        }
                        "sleep" -> DitooProtocol.cmdSleepSound(
                            tone = data.optInt("tone", 1),
                            enabled = data.optBoolean("enabled", true),
                            volume = data.optInt("volume", 70),
                            minutes = data.optInt("minutes", 10),
                        )
                        "brightness" -> {
                            val lv = data.optInt("level", 95)
                            bt.brightness = lv
                            DitooProtocol.cmdBrightness(lv)
                        }
                        "volume" -> DitooProtocol.cmdVolume(data.optInt("level", 12))
                        "channel" -> DitooProtocol.cmdChannel(data.optString("mode", "bt"))
                        else -> {
                            sendJson(out, 400, JSONObject().put("ok", false).put("error", "Unknown action: $action"))
                            return
                        }
                    }
                    bt.sendPacketWithReconnect(pkt)
                    sendJson(out, 200, JSONObject().put("ok", true).put("action", action))
                } catch (e: Exception) {
                    sendJson(out, 500, JSONObject().put("ok", false).put("error", e.message ?: "Command failed"))
                }
            }
            else -> sendJson(out, 404, JSONObject().put("ok", false).put("error", "Not found"))
        }
    }

    private fun jsonArrayToPixels(arr: JSONArray): IntArray = IntArray(256) { i ->
        val p = arr.getJSONArray(i)
        DitooProtocol.rgb(p.getInt(0), p.getInt(1), p.getInt(2))
    }

    private fun pixelsToJsonArray(pixels: IntArray): JSONArray {
        val outer = JSONArray()
        for (c in pixels) {
            val rgb = JSONArray()
            rgb.put((c ushr 16) and 0xFF)
            rgb.put((c ushr 8) and 0xFF)
            rgb.put(c and 0xFF)
            outer.put(rgb)
        }
        return outer
    }

    private fun sendAsset(out: OutputStream, name: String, contentType: String = "text/html; charset=utf-8") {
        val bytes = try {
            assets.open(name).use { it.readBytes() }
        } catch (_: IOException) {
            sendJson(out, 404, JSONObject().put("ok", false).put("error", "Asset missing: $name"))
            return
        }
        sendRaw(out, 200, contentType, bytes)
    }

    private fun sendJson(out: OutputStream, code: Int, obj: JSONObject) {
        sendRaw(out, code, "application/json", obj.toString().toByteArray(StandardCharsets.UTF_8))
    }

    private fun sendRaw(out: OutputStream, code: Int, contentType: String, body: ByteArray) {
        val reason = when (code) {
            200 -> "OK"
            204 -> "No Content"
            400 -> "Bad Request"
            404 -> "Not Found"
            405 -> "Method Not Allowed"
            else -> "Internal Server Error"
        }
        val headers = buildString {
            append("HTTP/1.1 ").append(code).append(' ').append(reason).append("\r\n")
            append("Content-Type: ").append(contentType).append("\r\n")
            append("Access-Control-Allow-Origin: *\r\n")
            append("Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n")
            append("Access-Control-Allow-Headers: Content-Type\r\n")
            append("Cache-Control: no-store\r\n")
            append("Content-Length: ").append(body.size).append("\r\n")
            append("Connection: close\r\n\r\n")
        }
        out.write(headers.toByteArray(StandardCharsets.US_ASCII))
        if (body.isNotEmpty()) out.write(body)
        out.flush()
    }

    private fun readLine(ins: BufferedInputStream): String? {
        val buf = StringBuilder()
        while (true) {
            val b = ins.read()
            if (b == -1) return if (buf.isEmpty()) null else buf.toString()
            if (b == '\n'.code) {
                if (buf.isNotEmpty() && buf[buf.length - 1] == '\r') {
                    buf.deleteCharAt(buf.length - 1)
                }
                return buf.toString()
            }
            buf.append(b.toChar())
        }
    }

    private fun readExact(ins: BufferedInputStream, len: Int): ByteArray {
        val out = ByteArray(len)
        var off = 0
        while (off < len) {
            val n = ins.read(out, off, len - off)
            if (n <= 0) break
            off += n
        }
        return if (off == len) out else out.copyOf(off)
    }

    private fun parseQueryParam(query: String, key: String): String? {
        if (query.isEmpty()) return null
        for (pair in query.split('&')) {
            val idx = pair.indexOf('=')
            val k = if (idx >= 0) pair.substring(0, idx) else pair
            if (URLDecoder.decode(k, "UTF-8") == key) {
                val v = if (idx >= 0) pair.substring(idx + 1) else ""
                return URLDecoder.decode(v, "UTF-8")
            }
        }
        return null
    }
}
