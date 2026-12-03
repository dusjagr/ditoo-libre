package org.sgmk.ditoolibre

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.media.audiofx.Visualizer
import android.util.Log
import androidx.core.content.ContextCompat
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt

class AndroidAudioMeter(private val context: Context) {

    companion object {
        private const val TAG = "DitooAudioMeter"
        private const val ATTACK = 0.68
        private const val DECAY = 0.38

        private fun monoMs(): Long = System.nanoTime() / 1_000_000L

        private fun mapLevel(valRms: Double, punch: Double, gain: Double): Double {
            val scaled = max(0.0, (valRms * 2.4 + punch * 0.85) * gain)
            return if (scaled <= 1e-4) 0.0 else min(1.0, scaled.pow(0.58))
        }

        fun demoKittLevels(t: Double): Triple<Double, Double, Double> {
            val syllable = abs(sin(t * 7.8) * 0.65 + sin(t * 13.4) * 0.35)
            val phraseGate = 0.25 + 0.75 * max(0.0, sin(t * 1.9 + 0.4 * sin(t * 0.7)))
            val center = (syllable * phraseGate).coerceIn(0.05, 1.0)
            val left = (center * (0.64 + 0.16 * sin(t * 9.5))).coerceIn(0.03, 1.0)
            val right = (center * (0.64 + 0.16 * cos(t * 8.9))).coerceIn(0.03, 1.0)
            return Triple(center, left, right)
        }

        fun computePcm16Levels(
            samples: ShortArray,
            count: Int = samples.size,
            gain: Double = 1.35,
            stereo: Boolean = false,
        ): Triple<Double, Double, Double> {
            val n = min(count, samples.size)
            if (n <= 0) return Triple(0.0, 0.0, 0.0)

            var sumL2 = 0.0
            var sumR2 = 0.0
            var diffSum = 0.0
            var prevM = 0.0
            val frames: Int

            if (stereo && n >= 2) {
                val pairs = n / 2
                frames = pairs
                for (i in 0 until pairs) {
                    val lf = samples[i * 2] / 32768.0
                    val rf = samples[i * 2 + 1] / 32768.0
                    sumL2 += lf * lf
                    sumR2 += rf * rf
                    val m = 0.5 * (lf + rf)
                    if (i > 0) diffSum += abs(m - prevM)
                    prevM = m
                }
            } else {
                frames = n
                for (i in 0 until n) {
                    val m = samples[i] / 32768.0
                    sumL2 += m * m
                    sumR2 += m * m
                    if (i > 0) diffSum += abs(m - prevM)
                    prevM = m
                }
            }

            if (frames <= 0) return Triple(0.0, 0.0, 0.0)
            val rmsL = sqrt(sumL2 / frames)
            val rmsR = sqrt(sumR2 / frames)
            val rmsM = 0.5 * (rmsL + rmsR)
            val punch = diffSum / max(1, frames - 1)
            return Triple(
                mapLevel(rmsM, punch, gain),
                mapLevel(rmsL, punch, gain),
                mapLevel(rmsR, punch, gain),
            )
        }

        fun computeUnsigned8WaveLevels(wave: ByteArray, gain: Double = 1.35): Triple<Double, Double, Double> {
            if (wave.isEmpty()) return Triple(0.0, 0.0, 0.0)
            var sum2 = 0.0
            var diffSum = 0.0
            var prev = 0.0
            for (i in wave.indices) {
                val s = ((wave[i].toInt() and 0xFF) - 128) / 128.0
                sum2 += s * s
                if (i > 0) diffSum += abs(s - prev)
                prev = s
            }
            val rms = sqrt(sum2 / wave.size)
            val punch = diffSum / max(1, wave.size - 1)
            val c = mapLevel(rms, punch, gain)
            val side = min(1.0, c * 0.94)
            return Triple(c, side, side)
        }
    }

    private val lock = Any()
    private val running = AtomicBoolean(false)
    private val restartRequested = AtomicBoolean(false)
    private val sessionGen = AtomicLong(0L)
    private var captureThread: Thread? = null

    @Volatile private var activeVisualizer: Visualizer? = null
    @Volatile private var activeRecord: AudioRecord? = null

    @Volatile var sourceMode: String = "bt"
        private set

    @Volatile var activeSource: String = "demo"
        private set

    @Volatile var gain: Double = 1.35
        private set

    private var smoothC = 0.0
    private var smoothL = 0.0
    private var smoothR = 0.0
    private var lastSampleAtMs = 0L

    fun hasRecordPermission(): Boolean =
        ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED

    private fun wakeActiveHandles() {
        try {
            activeRecord?.stop()
        } catch (_: Exception) {
        }
        try {
            activeVisualizer?.setEnabled(false)
        } catch (_: Exception) {
        }
    }

    fun setConfig(sourceMode: String? = null, gain: Double? = null) {
        var needRestart = false
        synchronized(lock) {
            if (sourceMode != null) {
                val m = sourceMode.trim().lowercase()
                if (m in setOf("bt", "mic", "demo") && m != this.sourceMode) {
                    this.sourceMode = m
                    smoothC = 0.0
                    smoothL = 0.0
                    smoothR = 0.0
                    lastSampleAtMs = 0L
                    needRestart = true
                }
            }
            if (gain != null && gain.isFinite()) {
                this.gain = gain.coerceIn(0.2, 4.0)
            }
        }
        if (needRestart && running.get()) {
            restartRequested.set(true)
            wakeActiveHandles()
        }
    }

    fun start() {
        synchronized(lock) {
            if (running.get() && captureThread?.isAlive == true) return
            val gen = sessionGen.incrementAndGet()
            running.set(true)
            restartRequested.set(false)
            val th = Thread { captureLoop(gen) }.apply {
                isDaemon = true
                name = "DitooAudioMeter-$gen"
                start()
            }
            captureThread = th
        }
    }

    fun stop() {
        val th: Thread?
        synchronized(lock) {
            sessionGen.incrementAndGet()
            running.set(false)
            restartRequested.set(true)
            th = captureThread
            captureThread = null
        }
        wakeActiveHandles()
        th?.interrupt()
        activeSource = "demo"
    }

    fun getLevels(t: Double): Triple<Double, Double, Double> {
        if (sourceMode == "demo" || activeSource == "demo") {
            return demoKittLevels(t)
        }
        val now = monoMs()
        synchronized(lock) {
            if (lastSampleAtMs == 0L || (now - lastSampleAtMs) > 1200L) {
                return demoKittLevels(t)
            }
            return Triple(smoothC, smoothL, smoothR)
        }
    }

    private fun pushRawLevels(raw: Triple<Double, Double, Double>) {
        synchronized(lock) {
            val (c, l, r) = raw
            smoothC = smoothC + (c - smoothC) * (if (c > smoothC) ATTACK else DECAY)
            smoothL = smoothL + (l - smoothL) * (if (l > smoothL) ATTACK else DECAY)
            smoothR = smoothR + (r - smoothR) * (if (r > smoothR) ATTACK else DECAY)
            lastSampleAtMs = monoMs()
        }
    }

    private fun isCurrentSession(gen: Long): Boolean =
        running.get() && sessionGen.get() == gen && !Thread.currentThread().isInterrupted

    private fun captureLoop(gen: Long) {
        var failStreak = 0
        while (isCurrentSession(gen)) {
            restartRequested.set(false)
            val mode = sourceMode
            if (mode == "demo" || !hasRecordPermission()) {
                if (gen == sessionGen.get()) activeSource = "demo"
                failStreak = 0
                try {
                    Thread.sleep(200L)
                } catch (_: InterruptedException) {
                    Thread.currentThread().interrupt()
                    break
                }
                continue
            }

            val captured: Boolean
            if (mode == "bt") {
                val okVis = runVisualizerCapture(gen)
                if (!isCurrentSession(gen)) break
                if (restartRequested.get()) {
                    failStreak = 0
                    continue
                }
                if (okVis) {
                    captured = true
                } else {
                    val okMic = runMicCapture(gen)
                    if (!isCurrentSession(gen)) break
                    if (restartRequested.get()) {
                        failStreak = 0
                        continue
                    }
                    captured = okMic
                }
            } else {
                val okMic = runMicCapture(gen)
                if (!isCurrentSession(gen)) break
                if (restartRequested.get()) {
                    failStreak = 0
                    continue
                }
                captured = okMic
            }

            if (captured) {
                failStreak = 0
            } else {
                if (gen == sessionGen.get()) activeSource = "demo"
                val backoffMs = minOf(5000L, 500L shl minOf(failStreak, 3))
                failStreak = minOf(failStreak + 1, 10)
                try {
                    Thread.sleep(backoffMs)
                } catch (_: InterruptedException) {
                    Thread.currentThread().interrupt()
                    break
                }
            }
        }
    }

    private fun runVisualizerCapture(gen: Long): Boolean {
        var vis: Visualizer? = null
        return try {
            val created = Visualizer(0)
            vis = created
            activeVisualizer = created
            val range = Visualizer.getCaptureSizeRange()
            if (range.size < 2 || range[1] <= 0) return false
            val capSize = range[0].coerceIn(minOf(128, range[1]), minOf(1024, range[1]))
            if (created.setCaptureSize(capSize) != Visualizer.SUCCESS) return false
            if (created.setEnabled(true) != Visualizer.SUCCESS) return false

            val wave = ByteArray(capSize)
            if (gen == sessionGen.get()) activeSource = "android_output_mix"
            var badReads = 0
            while (isCurrentSession(gen) && !restartRequested.get()) {
                val rc = created.getWaveForm(wave)
                if (rc == Visualizer.SUCCESS) {
                    badReads = 0
                    pushRawLevels(computeUnsigned8WaveLevels(wave, gain = gain))
                } else {
                    badReads++
                    if (rc == Visualizer.ERROR_DEAD_OBJECT || badReads >= 5) {
                        return false
                    }
                }
                Thread.sleep(35L)
            }
            true
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt()
            true
        } catch (e: Exception) {
            Log.w(TAG, "Visualizer capture unavailable: ${e.message}")
            false
        } finally {
            if (activeVisualizer === vis) activeVisualizer = null
            try {
                vis?.setEnabled(false)
            } catch (_: Exception) {
            }
            try {
                vis?.release()
            } catch (_: Exception) {
            }
        }
    }

    @SuppressLint("MissingPermission")
    private fun runMicCapture(gen: Long): Boolean {
        if (!hasRecordPermission()) return false
        var rec: AudioRecord? = null
        return try {
            val sr = 16000
            val minBuf = AudioRecord.getMinBufferSize(
                sr,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
            )
            if (minBuf <= 0) return false
            val bufBytes = max(minBuf * 2, 2048)
            val created = AudioRecord(
                MediaRecorder.AudioSource.MIC,
                sr,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
                bufBytes,
            )
            if (created.state != AudioRecord.STATE_INITIALIZED) {
                created.release()
                return false
            }
            rec = created
            activeRecord = created
            created.startRecording()
            if (created.recordingState != AudioRecord.RECORDSTATE_RECORDING) {
                return false
            }
            val samples = ShortArray(512)
            if (gen == sessionGen.get()) activeSource = "android_mic"
            while (isCurrentSession(gen) && !restartRequested.get()) {
                val n = created.read(samples, 0, samples.size, AudioRecord.READ_NON_BLOCKING)
                if (n > 0) {
                    pushRawLevels(computePcm16Levels(samples, count = n, gain = gain, stereo = false))
                } else if (n == 0) {
                    Thread.sleep(20L)
                } else {
                    Log.w(TAG, "AudioRecord.read error code: $n")
                    return false
                }
            }
            true
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt()
            true
        } catch (e: Exception) {
            Log.w(TAG, "Mic capture unavailable: ${e.message}")
            false
        } finally {
            if (activeRecord === rec) activeRecord = null
            try {
                rec?.stop()
            } catch (_: Exception) {
            }
            try {
                rec?.release()
            } catch (_: Exception) {
            }
        }
    }
}
