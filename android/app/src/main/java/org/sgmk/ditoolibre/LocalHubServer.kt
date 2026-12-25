package org.sgmk.ditoolibre

import android.content.Context
import android.content.res.AssetManager
import android.util.Log
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject
import java.io.BufferedInputStream
import java.io.File
import java.io.IOException
import java.io.OutputStream
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.net.SocketTimeoutException
import java.net.URLDecoder
import java.nio.charset.StandardCharsets
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong
import kotlin.math.roundToInt

class LocalHubServer(
    private val context: Context,
    private val assets: AssetManager,
    private val bt: DitooBluetooth,
) {
    companion object {
        private const val TAG = "LocalHubServer"
        const val CUSTOM_VIZ_MAX_SLOT = 16
        private const val MAX_HEADER_LINE_LEN = 8192
        private const val MAX_HEADERS = 64
        private const val MAX_CONTENT_LENGTH = 4 * 1024 * 1024
        private const val MODES_PREVIEW_CACHE_MS = 900L
    }

    private val lifecycleLock = Any()
    private val streamLock = Any()
    private val slotsLock = Any()
    private val modesPreviewLock = Any()

    private val running = AtomicBoolean(false)
    private val presetGen = AtomicLong(0L)
    private val startNs = System.nanoTime()

    private var serverSocket: ServerSocket? = null
    private var acceptThread: Thread? = null
    @Volatile private var executor: ThreadPoolExecutor? = null
    @Volatile private var streamThread: Thread? = null

    private val audioMeter = AndroidAudioMeter(context)
    private val customVizFile = File(context.filesDir, "custom_viz_slots.json")
    private val customVizSlots: MutableMap<Int, JSONObject> = mutableMapOf()
    @Volatile private var slotsLoaded = false

    private var modesPreviewCacheMs = 0L
    private var modesPreviewCacheBytes: ByteArray? = null

    @Volatile var port: Int = 0
        private set

    @Volatile private var overrideActive: Boolean = false
    @Volatile private var activePreset: String? = null
    @Volatile private var lastPreset: String? = null
    @Volatile private var kittMode: String = "dynamic"
    @Volatile private var livePixels: IntArray? = null
    @Volatile private var liveState: String = "IDLE"
    @Volatile private var liveLabel: String = ""

    private fun monoMs(): Long = System.nanoTime() / 1_000_000L
    private fun elapsedSec(): Double = (System.nanoTime() - startNs) / 1_000_000_000.0

    fun start(): Int {
        synchronized(lifecycleLock) {
            if (running.get()) return port
            val ss = ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"))
            val pool = ThreadPoolExecutor(
                8,
                16,
                30L,
                TimeUnit.SECONDS,
                ArrayBlockingQueue(32),
                ThreadPoolExecutor.AbortPolicy(),
            ).apply {
                allowCoreThreadTimeOut(true)
            }
            serverSocket = ss
            executor = pool
            port = ss.localPort
            running.set(true)

            if (!slotsLoaded) {
                try {
                    pool.execute { ensureSlotsLoaded() }
                } catch (_: RejectedExecutionException) {
                }
            }

            acceptThread = Thread {
                while (running.get()) {
                    val client = try {
                        ss.accept()
                    } catch (_: IOException) {
                        break
                    }
                    try {
                        pool.execute { handleClient(client) }
                    } catch (_: RejectedExecutionException) {
                        try {
                            client.close()
                        } catch (_: Exception) {
                        }
                    }
                }
            }.apply {
                isDaemon = true
                name = "LocalHubAccept"
                start()
            }
            return port
        }
    }

    fun stop() {
        synchronized(lifecycleLock) {
            running.set(false)
            stopPreset()
            try {
                serverSocket?.close()
            } catch (_: Exception) {
            }
            serverSocket = null
            acceptThread?.interrupt()
            acceptThread = null
            synchronized(streamLock) {
                streamThread?.interrupt()
                streamThread = null
            }
            executor?.shutdownNow()
            executor = null
        }
    }

    fun onAppBackground() {
        audioMeter.stop()
    }

    fun onAppForeground() {
        val needMic = synchronized(streamLock) {
            !overrideActive && activePreset in ProceduralVisuals.LIVE_AUDIO_KINDS
        }
        if (needMic) {
            audioMeter.start()
        }
    }

    private fun ensureStreamThread() {
        synchronized(streamLock) {
            if (streamThread?.isAlive == true) return
            val th = Thread {
                val t0 = System.nanoTime()
                var btBackoffMs = 2000L
                while (running.get() && !Thread.currentThread().isInterrupted) {
                    try {
                        val kind: String?
                        val myGen: Long
                        val isOverridden: Boolean
                        synchronized(streamLock) {
                            kind = activePreset
                            myGen = presetGen.get()
                            isOverridden = overrideActive
                        }
                        if (kind == null || isOverridden) {
                            Thread.sleep(100)
                            continue
                        }
                        val t = (System.nanoTime() - t0) / 1_000_000_000.0
                        val isLiveAudio = kind in ProceduralVisuals.LIVE_AUDIO_KINDS
                        val px = if (isLiveAudio) {
                            val (c, l, r) = audioMeter.getLevels(t)
                            ProceduralVisuals.renderLiveAudioKind(kind, t, c, l, r, kittMode = kittMode)
                        } else {
                            ProceduralVisuals.renderKind(kind, t)
                        }
                        if (presetGen.get() != myGen || overrideActive) {
                            continue
                        }
                        livePixels = px
                        liveState = "PLAYING"
                        liveLabel = kind

                        var frameDelay = if (isLiveAudio) 95L else 150L
                        val tSend0 = System.nanoTime()
                        val canSendBt = bt.isConnected ||
                            (bt.selectedMac != null && !bt.isReconnectCoolingDown(btBackoffMs))
                        if (canSendBt) {
                            try {
                                if (!bt.isConnected) {
                                    bt.connect()
                                }
                                if (bt.isConnected && presetGen.get() == myGen && !overrideActive) {
                                    if (bt.trySendPacket(DitooProtocol.encode16x16Frame(px))) {
                                        btBackoffMs = 2000L
                                    }
                                }
                            } catch (_: Exception) {
                                btBackoffMs = minOf(10_000L, btBackoffMs * 2)
                                frameDelay = maxOf(frameDelay, 250L)
                            }
                        }
                        val sendMs = (System.nanoTime() - tSend0) / 1_000_000L
                        val sleepMs = if (sendMs > 120L) maxOf(80L, frameDelay) else maxOf(25L, frameDelay - sendMs)
                        Thread.sleep(sleepMs)
                    } catch (_: InterruptedException) {
                        Thread.currentThread().interrupt()
                        break
                    } catch (e: Exception) {
                        Log.w(TAG, "Stream loop error", e)
                        try {
                            Thread.sleep(250L)
                        } catch (_: InterruptedException) {
                            Thread.currentThread().interrupt()
                            break
                        }
                    }
                }
            }.apply {
                isDaemon = true
                name = "DitooStream"
                start()
            }
            streamThread = th
        }
    }

    private fun startPreset(kind: String) {
        synchronized(streamLock) {
            presetGen.incrementAndGet()
            activePreset = kind
            lastPreset = kind
            overrideActive = false
            if (kind in ProceduralVisuals.LIVE_AUDIO_KINDS) audioMeter.start() else audioMeter.stop()
            ensureStreamThread()
        }
    }

    private fun stopPreset() {
        synchronized(streamLock) {
            presetGen.incrementAndGet()
            activePreset = null
            audioMeter.stop()
        }
    }

    private fun round3(v: Double): Double {
        if (!v.isFinite()) return 0.0
        return (v * 1000.0).roundToInt() / 1000.0
    }

    private fun ensureSlotsLoaded() {
        if (slotsLoaded) return
        synchronized(slotsLock) {
            if (slotsLoaded) return
            // 1. Seed bundled default slot thumbnails & labels (e.g. Xmas 0xB7 slots)
            try {
                val text = assets.open("custom_viz_defaults.json").use {
                    it.readBytes().toString(StandardCharsets.UTF_8)
                }
                val raw = JSONObject(text)
                val keys = raw.keys()
                while (keys.hasNext()) {
                    val k = keys.next()
                    val vid = k.toIntOrNull() ?: continue
                    val obj = raw.optJSONObject(k) ?: continue
                    customVizSlots[vid] = obj
                }
            } catch (_: Exception) {
            }
            // 2. Overlay any user-uploaded slot metadata saved locally on this phone
            if (customVizFile.isFile) {
                try {
                    val raw = JSONObject(customVizFile.readText(StandardCharsets.UTF_8))
                    val keys = raw.keys()
                    while (keys.hasNext()) {
                        val k = keys.next()
                        val vid = k.toIntOrNull() ?: continue
                        val obj = raw.optJSONObject(k) ?: continue
                        customVizSlots[vid] = obj
                    }
                } catch (_: Exception) {
                }
            }
            slotsLoaded = true
        }
    }

    private fun saveCustomVizSlot(vizId: Int, slot: Int, label: String, pixels: IntArray) {
        ensureSlotsLoaded()
        val entry = JSONObject()
            .put("slot", slot)
            .put("viz_id", vizId)
            .put("label", label)
            .put("pixels", pixelsToJsonArray(pixels))
        synchronized(slotsLock) {
            customVizSlots[vizId] = entry
            try {
                val root = JSONObject()
                for ((k, v) in customVizSlots) {
                    root.put(k.toString(), v)
                }
                customVizFile.parentFile?.mkdirs()
                customVizFile.writeText(root.toString(), StandardCharsets.UTF_8)
            } catch (_: Exception) {
            }
        }
    }

    private fun handleClient(socket: Socket) {
        var out: OutputStream? = null
        try {
            socket.use { sock ->
                sock.soTimeout = 10_000
                val ins = BufferedInputStream(sock.getInputStream())
                val sockOut = sock.getOutputStream()
                out = sockOut

                val requestLine = readLine(ins) ?: return
                val parts = requestLine.split(" ")
                if (parts.size < 2) return
                val method = parts[0].uppercase()
                val rawTarget = parts[1]

                var contentLength = 0
                var badLength = false
                var expectContinue = false
                var headerCount = 0
                while (headerCount < MAX_HEADERS) {
                    val h = readLine(ins) ?: break
                    if (h.isEmpty()) break
                    headerCount++
                    val colon = h.indexOf(':')
                    if (colon > 0) {
                        val key = h.substring(0, colon).trim().lowercase()
                        val value = h.substring(colon + 1).trim()
                        when (key) {
                            "content-length" -> {
                                val parsed = value.toIntOrNull()
                                if (parsed == null || parsed < 0) {
                                    badLength = true
                                } else {
                                    contentLength = parsed
                                }
                            }
                            "expect" -> {
                                if ("100-continue" in value.lowercase()) {
                                    expectContinue = true
                                }
                            }
                        }
                    }
                }

                if (badLength) {
                    sendJson(sockOut, 400, JSONObject().put("ok", false).put("error", "Invalid Content-Length"))
                    return
                }
                if (contentLength > MAX_CONTENT_LENGTH) {
                    sendJson(sockOut, 413, JSONObject().put("ok", false).put("error", "Payload too large"))
                    return
                }

                if (expectContinue && contentLength > 0) {
                    sockOut.write("HTTP/1.1 100 Continue\r\n\r\n".toByteArray(StandardCharsets.US_ASCII))
                    sockOut.flush()
                }

                val bodyBytes = if (contentLength > 0) readExact(ins, contentLength) else ByteArray(0)
                val bodyStr = String(bodyBytes, StandardCharsets.UTF_8)

                val qIdx = rawTarget.indexOf('?')
                val path = if (qIdx >= 0) rawTarget.substring(0, qIdx) else rawTarget
                val query = if (qIdx >= 0) rawTarget.substring(qIdx + 1) else ""

                if (method == "OPTIONS") {
                    sendRaw(sockOut, 204, "text/plain", ByteArray(0))
                    return
                }

                if (method == "GET") {
                    handleGet(path, query, sockOut)
                    return
                }

                if (method == "POST") {
                    handlePost(path, bodyStr, sockOut)
                    return
                }

                sendJson(sockOut, 405, JSONObject().put("ok", false).put("error", "Method not allowed"))
            }
        } catch (_: SocketTimeoutException) {
        } catch (_: IOException) {
        } catch (e: Exception) {
            Log.w(TAG, "Unhandled HTTP exception", e)
            val o = out
            if (o != null) {
                try {
                    sendJson(o, 500, JSONObject().put("ok", false).put("error", e.message ?: "Internal server error"))
                } catch (_: Exception) {
                }
            }
        }
    }

    private fun handleGet(path: String, query: String, out: OutputStream) {
        when (path) {
            "/", "/index.html", "/guide" -> sendAsset(out, "index.html")
            "/controls", "/controls.html", "/alarms" -> sendAsset(out, "controls.html")
            "/bruce", "/bruce.html" -> sendAsset(out, "bruce.html")
            "/fire", "/fire.html" -> sendAsset(out, "fire.html")
            "/kitt", "/kitt.html" -> sendAsset(out, "kitt.html")
            "/23q", "/23q.html" -> sendAsset(out, "23q.html")
            "/vj", "/vj.html" -> sendAsset(out, "vj.html")
            "/xmas", "/xmas.html" -> sendAsset(out, "xmas.html")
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
            "/api/custom_viz" -> {
                ensureSlotsLoaded()
                val slotsObj = JSONObject()
                synchronized(slotsLock) {
                    for ((vid, entry) in customVizSlots) {
                        slotsObj.put(vid.toString(), entry)
                    }
                }
                sendJson(
                    out,
                    200,
                    JSONObject()
                        .put("ok", true)
                        .put("max_slot", CUSTOM_VIZ_MAX_SLOT)
                        .put("slots", slotsObj),
                )
            }
            "/api/kitt" -> {
                val t = elapsedSec()
                val (c, l, r) = audioMeter.getLevels(t)
                sendJson(
                    out,
                    200,
                    JSONObject()
                        .put("ok", true)
                        .put("active", activePreset == "kitt" && !overrideActive)
                        .put("source_mode", audioMeter.sourceMode)
                        .put("active_source", audioMeter.activeSource)
                        .put("cruise_mode", kittMode)
                        .put("gain", audioMeter.gain)
                        .put("levels", JSONArray().put(round3(c)).put(round3(l)).put(round3(r))),
                )
            }
            "/api/live" -> {
                val sb = StringBuilder(4200)
                sb.append("{\"ok\":true")
                sb.append(",\"connected\":").append(bt.isConnected)
                sb.append(",\"channel\":\"SPP\"")
                sb.append(",\"mode\":\"android\"")
                sb.append(",\"state\":").append(JSONObject.quote(liveState))
                sb.append(",\"label\":").append(JSONObject.quote(liveLabel))
                sb.append(",\"override\":").append(overrideActive)
                val px = livePixels
                if (px != null) {
                    sb.append(",\"pixels\":")
                    appendPixelsJson(sb, px)
                } else {
                    sb.append(",\"pixels\":null")
                }
                sb.append('}')
                sendRaw(out, 200, "application/json", sb.toString().toByteArray(StandardCharsets.UTF_8))
            }
            "/api/modes_preview" -> {
                val now = monoMs()
                val bytes = synchronized(modesPreviewLock) {
                    val cached = modesPreviewCacheBytes
                    if (cached != null && (now - modesPreviewCacheMs) < MODES_PREVIEW_CACHE_MS) {
                        cached
                    } else {
                        val t = elapsedSec()
                        val sb = StringBuilder(74_000)
                        sb.append("{\"ok\":true,\"frames\":{")
                        var first = true
                        for (kind in ProceduralVisuals.ALL_PREVIEW_KINDS) {
                            if (!first) sb.append(',')
                            first = false
                            sb.append(JSONObject.quote(kind)).append(':')
                            appendPixelsJson(sb, ProceduralVisuals.renderKind(kind, t))
                        }
                        sb.append("}}")
                        val fresh = sb.toString().toByteArray(StandardCharsets.UTF_8)
                        modesPreviewCacheBytes = fresh
                        modesPreviewCacheMs = now
                        fresh
                    }
                }
                sendRaw(out, 200, "application/json", bytes)
            }
            "/api/preview" -> {
                val kind = parseQueryParam(query, "kind") ?: "dingir"
                val t = elapsedSec()
                val sb = StringBuilder(4200)
                sb.append("{\"ok\":true,\"kind\":").append(JSONObject.quote(kind)).append(",\"pixels\":")
                appendPixelsJson(sb, ProceduralVisuals.renderKind(kind, t))
                sb.append('}')
                sendRaw(out, 200, "application/json", sb.toString().toByteArray(StandardCharsets.UTF_8))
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
                    synchronized(streamLock) {
                        presetGen.incrementAndGet()
                        overrideActive = false
                    }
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
                stopPreset()
                sendJson(out, 200, JSONObject().put("ok", true))
            }
            "/api/frame" -> {
                val arr = data.optJSONArray("pixels")
                val pixels = try {
                    if (arr == null || arr.length() != 256) {
                        throw IllegalArgumentException("Expected 256 RGB pixels")
                    }
                    jsonArrayToPixels(arr)
                } catch (e: Exception) {
                    sendJson(out, 400, JSONObject().put("ok", false).put("error", e.message ?: "Invalid pixel array"))
                    return
                }
                val fState = data.optString("state", "STUDIO").ifBlank { "STUDIO" }
                val fLabel = data.optString("label", "Pixel Studio").ifBlank { "Pixel Studio" }
                synchronized(streamLock) {
                    if (activePreset != null) stopPreset()
                    overrideActive = true
                    livePixels = pixels
                    liveState = fState
                    liveLabel = fLabel
                }
                if (!bt.isConnected) {
                    if (bt.selectedMac == null || bt.isReconnectCoolingDown(4000L)) {
                        sendJson(out, 200, JSONObject().put("ok", true).put("dropped", true))
                        return
                    }
                    try {
                        bt.connect()
                    } catch (_: Exception) {
                        sendJson(out, 200, JSONObject().put("ok", true).put("dropped", true))
                        return
                    }
                }
                val sent = bt.trySendPacket(DitooProtocol.encode16x16Frame(pixels))
                sendJson(out, 200, JSONObject().put("ok", true).put("dropped", !sent))
            }
            "/api/anim" -> {
                val framesIn = data.optJSONArray("frames")
                val durMs = data.optInt("duration_ms", 180)
                if (framesIn == null || framesIn.length() == 0) {
                    sendJson(out, 400, JSONObject().put("ok", false).put("error", "No frames provided"))
                    return
                }
                val frames = try {
                    val parsed = ArrayList<Pair<IntArray, Int>>(framesIn.length())
                    for (i in 0 until framesIn.length()) {
                        parsed.add(jsonArrayToPixels(framesIn.getJSONArray(i)) to durMs)
                    }
                    parsed
                } catch (e: Exception) {
                    sendJson(out, 400, JSONObject().put("ok", false).put("error", e.message ?: "Invalid frame payload"))
                    return
                }
                synchronized(streamLock) {
                    stopPreset()
                    overrideActive = true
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
            "/api/sound_reactive" -> {
                val preset = data.optString("preset", "").trim()
                val slot = data.optInt("slot", 2).coerceIn(1, CUSTOM_VIZ_MAX_SLOT)
                val durMs = data.optInt("duration_ms", 500)
                var label = data.optString("label", "").trim()
                val named = ProceduralVisuals.buildNamedSoundReactiveFrames(preset)
                val frames: List<Pair<IntArray, Int>> = if (named != null) {
                    if (label.isEmpty()) label = named.first
                    named.second
                } else {
                    val framesIn = data.optJSONArray("frames")
                    if (framesIn == null || framesIn.length() == 0) {
                        sendJson(out, 400, JSONObject().put("ok", false).put("error", "No frames or preset provided"))
                        return
                    }
                    if (label.isEmpty()) label = "Custom"
                    try {
                        val parsed = ArrayList<Pair<IntArray, Int>>(framesIn.length())
                        for (i in 0 until framesIn.length()) {
                            parsed.add(jsonArrayToPixels(framesIn.getJSONArray(i)) to durMs)
                        }
                        parsed
                    } catch (e: Exception) {
                        sendJson(out, 400, JSONObject().put("ok", false).put("error", e.message ?: "Invalid frame payload"))
                        return
                    }
                }
                synchronized(streamLock) {
                    stopPreset()
                    overrideActive = true
                }
                val vizId = 11 + slot
                val previewPx = frames[minOf(frames.size - 1, 10)].first
                try {
                    val totalBytes = bt.uploadSoundReactive(frames, slot = slot, activateVizId = vizId)
                    saveCustomVizSlot(vizId, slot, label, previewPx)
                    sendJson(
                        out,
                        200,
                        JSONObject()
                            .put("ok", true)
                            .put("frames", frames.size)
                            .put("bytes", totalBytes)
                            .put("slot", slot)
                            .put("viz_id", vizId)
                            .put("label", label)
                            .put("preview", pixelsToJsonArray(previewPx)),
                    )
                } catch (e: Exception) {
                    sendJson(out, 500, JSONObject().put("ok", false).put("error", e.message ?: "Upload failed"))
                }
            }
            "/api/kitt" -> {
                val src = if (data.has("source_mode") && !data.isNull("source_mode")) data.optString("source_mode") else null
                val gainVal = if (data.has("gain") && !data.isNull("gain")) {
                    data.optDouble("gain", Double.NaN).takeIf { it.isFinite() }
                } else {
                    null
                }
                if (data.has("cruise_mode") && !data.isNull("cruise_mode")) {
                    val cm = data.optString("cruise_mode", "").trim().lowercase()
                    if (cm in setOf("dynamic", "normal", "auto", "pursuit")) {
                        kittMode = cm
                    }
                }
                audioMeter.setConfig(sourceMode = src, gain = gainVal)
                if (data.opt("active") == true) {
                    startPreset("kitt")
                } else if (data.opt("active") == false && activePreset == "kitt") {
                    stopPreset()
                }
                val t = elapsedSec()
                val (c, l, r) = audioMeter.getLevels(t)
                sendJson(
                    out,
                    200,
                    JSONObject()
                        .put("ok", true)
                        .put("active", activePreset == "kitt" && !overrideActive)
                        .put("source_mode", audioMeter.sourceMode)
                        .put("active_source", audioMeter.activeSource)
                        .put("cruise_mode", kittMode)
                        .put("gain", audioMeter.gain)
                        .put("levels", JSONArray().put(round3(c)).put(round3(l)).put(round3(r))),
                )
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
                        "time_mode" -> DitooProtocol.cmdTimeMode(data.optBoolean("is_24h", true))
                        "clock" -> {
                            synchronized(streamLock) {
                                stopPreset()
                                overrideActive = true
                            }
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
                            synchronized(streamLock) {
                                stopPreset()
                                overrideActive = true
                            }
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
                            synchronized(streamLock) {
                                stopPreset()
                                overrideActive = true
                            }
                            DitooProtocol.cmdVjEffect(data.optInt("effect_id", 0))
                        }
                        "viz" -> {
                            synchronized(streamLock) {
                                stopPreset()
                                overrideActive = true
                            }
                            val vid = data.optInt("viz_id", 0)
                            if (vid >= 12) DitooProtocol.cmdVisualizerExt(vid) else DitooProtocol.cmdVisualizer(vid)
                        }
                        "scoreboard" -> {
                            synchronized(streamLock) {
                                stopPreset()
                                overrideActive = true
                            }
                            val r = data.optInt("red", 0)
                            val b = data.optInt("blue", 0)
                            bt.sendPacketWithReconnect(DitooProtocol.cmdScoreboard(r, b))
                            Thread.sleep(50)
                            DitooProtocol.cmdScoreboardTool(r, b)
                        }
                        "weather" -> {
                            synchronized(streamLock) {
                                stopPreset()
                                overrideActive = true
                            }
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
                        "keyboard" -> DitooProtocol.cmdKeyboard(data.optString("mode", "next"))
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

    private fun jsonArrayToPixels(arr: JSONArray): IntArray {
        if (arr.length() != 256) {
            throw IllegalArgumentException("Expected 256 RGB pixels, got ${arr.length()}")
        }
        return IntArray(256) { i ->
            val p = arr.getJSONArray(i)
            DitooProtocol.rgb(p.getInt(0), p.getInt(1), p.getInt(2))
        }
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

    private fun appendPixelsJson(sb: StringBuilder, pixels: IntArray) {
        sb.append('[')
        for (i in pixels.indices) {
            if (i > 0) sb.append(',')
            val c = pixels[i]
            sb.append('[')
                .append((c ushr 16) and 0xFF)
                .append(',')
                .append((c ushr 8) and 0xFF)
                .append(',')
                .append(c and 0xFF)
                .append(']')
        }
        sb.append(']')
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
            413 -> "Payload Too Large"
            503 -> "Service Unavailable"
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
            if (buf.length >= MAX_HEADER_LINE_LEN) {
                throw IOException("HTTP header line too long")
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
        return try {
            for (pair in query.split('&')) {
                val idx = pair.indexOf('=')
                val k = if (idx >= 0) pair.substring(0, idx) else pair
                if (URLDecoder.decode(k, "UTF-8") == key) {
                    val v = if (idx >= 0) pair.substring(idx + 1) else ""
                    return URLDecoder.decode(v, "UTF-8")
                }
            }
            null
        } catch (_: IllegalArgumentException) {
            null
        }
    }
}
