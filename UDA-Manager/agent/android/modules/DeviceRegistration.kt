package com.uda.agent.modules

import android.content.Context
import android.os.Handler
import android.os.Looper
import java.io.OutputStream
import java.net.HttpURLConnection
import java.net.URL

class DeviceRegistration(private val context: Context) {

    private val serverUrl: String by lazy {
        context.getString(R.string.uda_server_url)
    }

    private val enrollmentToken: String by lazy {
        context.getString(R.string.uda_enrollment_token)
    }

    data class RegisterRequest(
        val name: String,
        val platform: String = "android",
        val osVersion: String,
        val agentVersion: String = "1.0.0",
        val publicKey: String
    )

    data class RegisterResponse(
        val deviceId: String,
        val deviceKey: String,
        val status: String
    )

    fun register(request: RegisterRequest, callback: (RegisterResponse?) -> Unit) {
        val thread = Thread {
            try {
                val url = URL("$serverUrl/api/v1/devices/register")
                val connection = url.openConnection() as HttpURLConnection
                connection.requestMethod = "POST"
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json")
                connection.setRequestProperty("X-Enrollment-Token", enrollmentToken)
                connection.connectTimeout = 15000
                connection.readTimeout = 15000

                val json = """{"name":"${request.name}","platform":"${request.platform}","os_version":"${request.osVersion}","agent_version":"${request.agentVersion}","public_key":"${request.publicKey}"}"""
                val os: OutputStream = connection.outputStream
                os.write(json.toByteArray())
                os.flush()
                os.close()

                if (connection.responseCode == HttpURLConnection.HTTP_CREATED) {
                    val response = connection.inputStream.bufferedReader().readText()
                    // Simple JSON parse - in production use Gson/Moshi
                    val deviceId = extractJsonField(response, "device_id")
                    val deviceKey = extractJsonField(response, "device_key")
                    val status = extractJsonField(response, "status")
                    Handler(Looper.getMainLooper()).post {
                        callback(RegisterResponse(deviceId, deviceKey, status))
                    }
                } else {
                    Handler(Looper.getMainLooper()).post { callback(null) }
                }
            } catch (e: Exception) {
                Handler(Looper.getMainLooper()).post { callback(null) }
            }
        }
        thread.start()
    }

    private fun extractJsonField(json: String, field: String): String {
        val pattern = "\"$field\"\\s*:\\s*\"([^\"]+)\"".toRegex()
        val match = pattern.find(json)
        return match?.groupValues?.getOrNull(1) ?: ""
    }
}