package com.bubbletreehouse.app

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

class ApiException(val status: Int, message: String) : Exception(message)

class ApiClient(private val baseUrl: String, private val token: String = "") {
    private val client = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS).readTimeout(100, TimeUnit.SECONDS)
        .callTimeout(110, TimeUnit.SECONDS).build()

    fun call(method: String, path: String, payload: JSONObject? = null): JSONObject {
        val body = if (method in listOf("POST", "PUT")) {
            (payload ?: JSONObject()).toString().toRequestBody("application/json; charset=utf-8".toMediaType())
        } else null
        val builder = Request.Builder().url(baseUrl.trimEnd('/') + path).method(method, body)
        if (token.isNotEmpty()) builder.header("Authorization", "Bearer " + token)
        client.newCall(builder.build()).execute().use { response ->
            val text = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                val detail = runCatching { JSONObject(text).optString("detail") }.getOrDefault("")
                throw ApiException(response.code, detail.ifBlank { "服务返回错误，请稍后重试" })
            }
            return if (text.isBlank()) JSONObject() else JSONObject(text)
        }
    }
}
