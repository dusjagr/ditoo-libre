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
import android.view.ViewGroup
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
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
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {

    private lateinit var bt: DitooBluetooth
    private lateinit var server: LocalHubServer
    private lateinit var webView: WebView
    private lateinit var deviceSpinner: Spinner
    private lateinit var connectBtn: Button
    private lateinit var refreshBtn: Button
    private lateinit var btStatusDot: TextView
    private var mediaSession: MediaSession? = null

    private val bgExec = Executors.newSingleThreadExecutor()
    private var pairedDevices: List<PairedDitoo> = emptyList()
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

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        bt = DitooBluetooth(applicationContext)
        server = LocalHubServer(applicationContext, assets, bt)
        val port = server.start()

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.parseColor("#080710"))
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT,
            )
        }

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
        }

        refreshBtn = styledButton("↻", "#1B1736", "#EAE6F7").apply {
            setOnClickListener { ensureBtPermissionThenRefresh(autoConnect = false) }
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

        webView = WebView(this).apply {
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                0,
                1f,
            )
            setBackgroundColor(Color.parseColor("#080710"))
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.mediaPlaybackRequiresUserGesture = false
            webViewClient = WebViewClient()
            webChromeClient = WebChromeClient()
        }

        root.addView(topBar)
        root.addView(webView)
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            v.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            insets
        }
        setContentView(root)

        onBackPressedDispatcher.addCallback(
            this,
            object : OnBackPressedCallback(true) {
                override fun handleOnBackPressed() {
                    if (webView.canGoBack()) webView.goBack() else finish()
                }
            },
        )

        webView.loadUrl("http://127.0.0.1:$port/")
        setupMediaSession()
        ensureBtPermissionThenRefresh(autoConnect = true)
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

    private fun ensureBtPermissionThenRefresh(autoConnect: Boolean) {
        val needed = mutableListOf<String>()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S && !bt.hasConnectPermission()) {
            needed.add(Manifest.permission.BLUETOOTH_CONNECT)
        }
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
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
        pairedDevices = bt.listPairedDitoos()
        val labels = if (pairedDevices.isEmpty()) {
            listOf("Pair Ditoo-audio / DitooPro-Audio in BT Settings")
        } else {
            pairedDevices.map { "${it.name} (${it.mac})" }
        }
        val adapter = ArrayAdapter(this, android.R.layout.simple_spinner_item, labels).apply {
            setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
        }
        deviceSpinner.adapter = adapter

        if (pairedDevices.isNotEmpty()) {
            bt.selectedMac = pairedDevices.first().mac
            if (autoConnect && "ditoo" in pairedDevices.first().name.lowercase()) {
                connectSelectedDevice(silent = true)
            }
        } else {
            updateBtUi(connected = false, label = "No paired Ditoo")
        }
    }

    private fun onConnectClicked() {
        if (bt.isConnected) {
            bt.close()
            updateBtUi(connected = false, label = "Connect")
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
                    updateBtUi(connected = true, label = "Disconnect")
                }
            } catch (e: Exception) {
                runOnUiThread {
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
    }

    private fun dp(v: Int): Int = (v * resources.displayMetrics.density).toInt()

    override fun onDestroy() {
        super.onDestroy()
        mediaSession?.isActive = false
        mediaSession?.release()
        mediaSession = null
        server.stop()
        bt.close()
        bgExec.shutdownNow()
    }
}
