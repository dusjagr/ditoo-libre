package org.sgmk.ditoolibre

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.media.session.MediaSession
import android.media.session.PlaybackState
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.view.KeyEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.webkit.PermissionRequest
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.LinearLayout
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {

    private lateinit var bt: DitooBluetooth
    private lateinit var server: LocalHubServer
    private lateinit var rootLayout: LinearLayout
    private var webView: WebView? = null
    private lateinit var deviceSpinner: Spinner
    private lateinit var connectBtn: Button
    private lateinit var refreshBtn: Button
    private lateinit var btStatusDot: TextView
    private var mediaSession: MediaSession? = null

    private val bgExec = Executors.newSingleThreadExecutor()
    private var pairedDevices: List<PairedDitoo> = emptyList()
    private var hubPort: Int = 0
    private var askedRecordAudio: Boolean = false
    @Volatile private var pendingAutoConnect: Boolean = true

    private val permLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { _ ->
        if (bt.hasConnectPermission()) {
            refreshPairedDevices(autoConnect = pendingAutoConnect)
        } else {
            updateBtUi(connected = false, label = "BT permission needed")
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)

        bt = DitooBluetooth(applicationContext)
        server = LocalHubServer(applicationContext, assets, bt)
        hubPort = server.start()

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.parseColor("#080710"))
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT,
            )
        }
        rootLayout = root

        val topBar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setBackgroundColor(Color.parseColor("#131124"))
            val padH = dp(10)
            val padV = dp(8)
            setPadding(padH, padV, padH, padV)
        }

        btStatusDot = TextView(this).apply {
            text = "●"
            textSize = 14f
            setTextColor(Color.parseColor("#988FB8"))
            setPadding(0, 0, dp(6), 0)
        }

        deviceSpinner = Spinner(this).apply {
            layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
                marginEnd = dp(6)
            }
            onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
                override fun onItemSelected(parent: AdapterView<*>?, view: View?, position: Int, id: Long) {
                    val mac = pairedDevices.getOrNull(position)?.mac
                    if (!mac.isNullOrBlank()) {
                        bt.selectedMac = mac
                    }
                }

                override fun onNothingSelected(parent: AdapterView<*>?) {}
            }
        }

        refreshBtn = styledButton("↻", "#1B1736", "#EAE6F7").apply {
            setOnClickListener { ensureBtPermissionThenRefresh(autoConnect = false, askMic = false) }
        }

        connectBtn = styledButton("Connect", "#00C4B4", "#051618").apply {
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
            ).apply {
                marginStart = dp(6)
            }
            setOnClickListener { onConnectClicked() }
        }

        topBar.addView(btStatusDot)
        topBar.addView(deviceSpinner)
        topBar.addView(refreshBtn)
        topBar.addView(connectBtn)

        root.addView(topBar)
        attachNewWebView(hubPort)

        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val bars = insets.getInsets(
                WindowInsetsCompat.Type.systemBars() or
                    WindowInsetsCompat.Type.displayCutout() or
                    WindowInsetsCompat.Type.ime()
            )
            v.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            insets
        }
        setContentView(root)
        WindowInsetsControllerCompat(window, root).apply {
            isAppearanceLightStatusBars = false
            isAppearanceLightNavigationBars = false
        }

        onBackPressedDispatcher.addCallback(
            this,
            object : OnBackPressedCallback(true) {
                override fun handleOnBackPressed() {
                    val wv = webView
                    if (wv != null && wv.canGoBack()) wv.goBack() else finish()
                }
            },
        )

        setupMediaSession()
        ensureBtPermissionThenRefresh(autoConnect = true, askMic = true)
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun attachNewWebView(port: Int) {
        val old = webView
        if (old != null) {
            try {
                old.stopLoading()
                (old.parent as? ViewGroup)?.removeView(old)
                old.destroy()
            } catch (_: Exception) {
            }
            webView = null
        }

        val wv = WebView(this).apply {
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                0,
                1f,
            )
            setBackgroundColor(Color.parseColor("#080710"))
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.mediaPlaybackRequiresUserGesture = false
            webViewClient = object : WebViewClient() {
                override fun onRenderProcessGone(view: WebView?, detail: RenderProcessGoneDetail?): Boolean {
                    if (isFinishing || isDestroyed) return true
                    rootLayout.post {
                        if (!isFinishing && !isDestroyed && hubPort > 0) {
                            attachNewWebView(hubPort)
                        }
                    }
                    return true
                }
            }
            webChromeClient = object : WebChromeClient() {
                override fun onPermissionRequest(request: PermissionRequest?) {
                    if (request == null) return
                    val originStr = request.origin?.toString().orEmpty()
                    val isLocal = originStr.startsWith("http://127.0.0.1:$port") ||
                        originStr.startsWith("http://localhost:$port")
                    val wantsAudio = PermissionRequest.RESOURCE_AUDIO_CAPTURE in (request.resources ?: emptyArray())
                    val hasMic = ContextCompat.checkSelfPermission(
                        this@MainActivity,
                        Manifest.permission.RECORD_AUDIO,
                    ) == PackageManager.PERMISSION_GRANTED
                    if (isLocal && wantsAudio && hasMic) {
                        request.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE))
                    } else {
                        request.deny()
                    }
                }
            }
        }
        webView = wv
        rootLayout.addView(wv)
        wv.loadUrl("http://127.0.0.1:$port/")
    }

    private fun setupMediaSession() {
        val ms = MediaSession(this, "DitooLibreButtons")
        ms.setCallback(
            object : MediaSession.Callback() {
                override fun onSkipToPrevious() {
                    bt.pushButtonEvent("prev")
                }

                override fun onSkipToNext() {
                    bt.pushButtonEvent("next")
                }

                override fun onPlay() {
                    bt.pushButtonEvent("lever")
                }

                override fun onPause() {
                    bt.pushButtonEvent("lever")
                }

                @Suppress("DEPRECATION")
                override fun onMediaButtonEvent(mediaButtonIntent: Intent): Boolean {
                    val ke = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                        mediaButtonIntent.getParcelableExtra(Intent.EXTRA_KEY_EVENT, KeyEvent::class.java)
                    } else {
                        mediaButtonIntent.getParcelableExtra(Intent.EXTRA_KEY_EVENT)
                    }
                    if (ke != null && ke.action == KeyEvent.ACTION_DOWN) {
                        return handleMediaKeyCode(ke.keyCode)
                    }
                    return super.onMediaButtonEvent(mediaButtonIntent)
                }
            }
        )
        val state = PlaybackState.Builder()
            .setActions(
                PlaybackState.ACTION_PLAY or
                    PlaybackState.ACTION_PAUSE or
                    PlaybackState.ACTION_PLAY_PAUSE or
                    PlaybackState.ACTION_SKIP_TO_NEXT or
                    PlaybackState.ACTION_SKIP_TO_PREVIOUS
            )
            .setState(PlaybackState.STATE_PLAYING, 0L, 1.0f)
            .build()
        ms.setPlaybackState(state)
        ms.isActive = true
        mediaSession = ms
    }

    private fun handleMediaKeyCode(keyCode: Int): Boolean {
        return when (keyCode) {
            KeyEvent.KEYCODE_MEDIA_PREVIOUS -> {
                bt.pushButtonEvent("prev")
                true
            }
            KeyEvent.KEYCODE_MEDIA_NEXT -> {
                bt.pushButtonEvent("next")
                true
            }
            KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE,
            KeyEvent.KEYCODE_MEDIA_PLAY,
            KeyEvent.KEYCODE_MEDIA_PAUSE -> {
                bt.pushButtonEvent("lever")
                true
            }
            else -> false
        }
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        if (event.action == KeyEvent.ACTION_DOWN && handleMediaKeyCode(event.keyCode)) {
            return true
        }
        return super.dispatchKeyEvent(event)
    }

    private fun styledButton(label: String, bgHex: String, fgHex: String): Button {
        return Button(this).apply {
            text = label
            isAllCaps = false
            textSize = 13f
            setTextColor(Color.parseColor(fgHex))
            setPadding(dp(12), dp(6), dp(12), dp(6))
            minHeight = 0
            minimumHeight = 0
            background = GradientDrawable().apply {
                setColor(Color.parseColor(bgHex))
                cornerRadius = dp(8).toFloat()
                setStroke(dp(1), Color.parseColor("#2C2652"))
            }
        }
    }

    private fun ensureBtPermissionThenRefresh(autoConnect: Boolean, askMic: Boolean) {
        val needed = mutableListOf<String>()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S && !bt.hasConnectPermission()) {
            needed.add(Manifest.permission.BLUETOOTH_CONNECT)
        }
        if (askMic && !askedRecordAudio &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED
        ) {
            askedRecordAudio = true
            needed.add(Manifest.permission.RECORD_AUDIO)
        }
        if (needed.isNotEmpty()) {
            pendingAutoConnect = autoConnect
            permLauncher.launch(needed.toTypedArray())
        } else {
            refreshPairedDevices(autoConnect = autoConnect)
        }
    }

    private fun refreshPairedDevices(autoConnect: Boolean) {
        bgExec.execute {
            val found = bt.listPairedDitoos()
            runOnUiThread {
                if (isFinishing || isDestroyed) return@runOnUiThread
                pairedDevices = found
                val labels = if (found.isEmpty()) {
                    listOf("Pair Ditoo-audio / DitooPro-Audio in BT Settings")
                } else {
                    found.map {
                        if (it.active) "● ${it.name} (${it.mac})" else "${it.name} (${it.mac})"
                    }
                }
                val adapter = ArrayAdapter(this, android.R.layout.simple_spinner_item, labels).apply {
                    setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
                }
                deviceSpinner.adapter = adapter

                if (found.isNotEmpty()) {
                    val curMac = bt.selectedMac?.uppercase()
                    val curIdx = if (!autoConnect && curMac != null && !found.first().active) {
                        found.indexOfFirst { it.mac.uppercase() == curMac }
                    } else {
                        -1
                    }
                    val chosenIdx = if (curIdx >= 0) curIdx else 0
                    deviceSpinner.setSelection(chosenIdx)
                    bt.selectedMac = found[chosenIdx].mac
                    val firstLow = found.first().name.lowercase()
                    if (autoConnect && ("ditoo" in firstLow || "divoom" in firstLow)) {
                        connectSelectedDevice(silent = true)
                    }
                } else {
                    updateBtUi(connected = false, label = "No paired Ditoo")
                }
            }
        }
    }

    private fun onConnectClicked() {
        if (bt.isConnected) {
            updateBtUi(connected = false, label = "Connect")
            bgExec.execute {
                bt.close()
            }
            return
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S && !bt.hasConnectPermission()) {
            pendingAutoConnect = true
            permLauncher.launch(arrayOf(Manifest.permission.BLUETOOTH_CONNECT))
            return
        }
        connectSelectedDevice(silent = false)
    }

    private fun connectSelectedDevice(silent: Boolean) {
        val idx = deviceSpinner.selectedItemPosition
        val dev = pairedDevices.getOrNull(idx)
        if (dev == null) {
            if (!silent) {
                Toast.makeText(this, "Pair Ditoo-audio / DitooPro-Audio in Android Bluetooth settings first", Toast.LENGTH_LONG).show()
            }
            return
        }
        connectBtn.isEnabled = false
        connectBtn.text = "…"
        bgExec.execute {
            try {
                bt.connect(dev.mac)
                runOnUiThread {
                    if (isFinishing || isDestroyed) return@runOnUiThread
                    updateBtUi(connected = true, label = "Disconnect")
                }
            } catch (e: Exception) {
                runOnUiThread {
                    if (isFinishing || isDestroyed) return@runOnUiThread
                    updateBtUi(connected = false, label = "Connect")
                    if (!silent) {
                        Toast.makeText(this, e.message ?: "Connection failed", Toast.LENGTH_LONG).show()
                    }
                }
            }
        }
    }

    private fun updateBtUi(connected: Boolean, label: String) {
        connectBtn.isEnabled = true
        connectBtn.text = label
        btStatusDot.setTextColor(Color.parseColor(if (connected) "#38FF7A" else "#988FB8"))
        if (connected && bt.hasConnectPermission()) {
            DitooStreamService.start(applicationContext, "Connected to Ditoo")
        } else if (!connected) {
            DitooStreamService.stop(applicationContext)
        }
    }

    private fun dp(v: Int): Int = (v * resources.displayMetrics.density).toInt()

    override fun onStart() {
        super.onStart()
        server.onAppForeground()
    }

    override fun onResume() {
        super.onResume()
        webView?.onResume()
        mediaSession?.isActive = true
        if (!bt.isConnected && bt.hasConnectPermission()) {
            refreshPairedDevices(autoConnect = false)
        }
    }

    override fun onPause() {
        mediaSession?.isActive = false
        if (!bt.isConnected) {
            webView?.onPause()
        }
        super.onPause()
    }

    override fun onStop() {
        if (!bt.isConnected) {
            server.onAppBackground()
        }
        super.onStop()
    }

    override fun onDestroy() {
        super.onDestroy()
        DitooStreamService.stop(applicationContext)
        mediaSession?.isActive = false
        mediaSession?.release()
        mediaSession = null
        val wv = webView
        webView = null
        if (wv != null) {
            try {
                wv.stopLoading()
                (wv.parent as? ViewGroup)?.removeView(wv)
                wv.destroy()
            } catch (_: Exception) {
            }
        }
        bt.close()
        server.stop()
        bgExec.shutdownNow()
    }
}
