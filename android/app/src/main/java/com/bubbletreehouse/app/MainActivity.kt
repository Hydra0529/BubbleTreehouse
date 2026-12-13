package com.bubbletreehouse.app

import android.app.Activity
import android.app.AlertDialog
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.widget.*
import kotlinx.coroutines.*
import org.json.JSONObject
import java.net.URI
import java.util.UUID

class MainActivity : Activity() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private val prefs by lazy { getSharedPreferences("treehouse", MODE_PRIVATE) }
    private var conversationId: String? = null
    private var busy = false
    private var pendingId: String? = null
    private var pendingMessage = ""
    private var mode = "mock"
    private var screen = "login"
    private var lastDraft = ""
    private val messages = mutableListOf<Pair<String, String>>()
    private val baseUrl get() = prefs.getString("server", "http://10.0.2.2:8000")!!
    private val token get() = prefs.getString("token", "")!!
    private fun api() = ApiClient(baseUrl, token)
    private fun <T : View> widget(id: Int): T = findViewById(id)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        conversationId = savedInstanceState?.getString("cid")
        pendingId = savedInstanceState?.getString("pendingId")
        pendingMessage = savedInstanceState?.getString("pendingMessage").orEmpty()
        lastDraft = savedInstanceState?.getString("draft").orEmpty()
        widget<Button>(R.id.menu_button).setOnClickListener { drawer(true) }
        widget<View>(R.id.drawer_shade).setOnClickListener { drawer(false) }
        widget<Button>(R.id.new_chat).setOnClickListener {
            findViewById<EditText>(R.id.message_input)?.text?.clear()
            conversationId = null; pendingId = null; lastDraft = ""; messages.clear(); showChat()
        }
        listOf(R.id.nav_chat, R.id.nav_history, R.id.nav_profile, R.id.nav_subscription).forEach { id ->
            widget<Button>(id).setOnClickListener {
                drawer(false)
                when (id) {
                    R.id.nav_chat -> showChat()
                    R.id.nav_history -> showHistory()
                    R.id.nav_profile -> showProfile()
                    R.id.nav_subscription -> page(R.layout.page_subscription, "订阅服务", "subscription")
                }
            }
        }
        showLogin()
        if (savedInstanceState?.getBoolean("inside") == true && token.isNotEmpty()) {
            request {
                mode = withContext(Dispatchers.IO) { api().call("GET", "/health").getString("mode") }
                restoreConversation()
                showChat()
            }
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putString("cid", conversationId)
        outState.putString("pendingId", pendingId)
        outState.putString("pendingMessage", pendingMessage)
        outState.putBoolean("inside", screen != "login")
        outState.putString("draft", findViewById<EditText>(R.id.message_input)?.text?.toString() ?: lastDraft)
        super.onSaveInstanceState(outState)
    }

    override fun onDestroy() { scope.cancel(); super.onDestroy() }

    @Deprecated("Compatibility with the original Android navigation")
    override fun onBackPressed() {
        if (busy) { toast("正在处理，请稍候"); return }
        if (widget<View>(R.id.drawer).visibility == View.VISIBLE) drawer(false)
        else if (screen != "chat" && screen != "login") showChat()
        else super.onBackPressed()
    }

    private fun toast(text: String) = Toast.makeText(this, text, Toast.LENGTH_LONG).show()
    private fun drawer(open: Boolean) {
        widget<View>(R.id.drawer).visibility = if (open) View.VISIBLE else View.GONE
        widget<View>(R.id.drawer_shade).visibility = if (open) View.VISIBLE else View.GONE
    }
    private fun page(layout: Int, title: String, name: String) {
        findViewById<EditText>(R.id.message_input)?.let { lastDraft = it.text.toString() }
        screen = name
        val container = widget<FrameLayout>(R.id.page)
        container.removeAllViews()
        layoutInflater.inflate(layout, container, true)
        widget<TextView>(R.id.page_title).text = title
        widget<View>(R.id.toolbar).visibility = if (name == "login") View.GONE else View.VISIBLE
        widget<View>(R.id.new_chat).visibility = if (name == "chat") View.VISIBLE else View.GONE
    }
    private fun setBusy(value: Boolean) {
        busy = value
        widget<View>(R.id.menu_button).isEnabled = !value
        widget<View>(R.id.new_chat).isEnabled = !value
        findViewById<Button>(R.id.send_button)?.isEnabled = !value
        findViewById<EditText>(R.id.message_input)?.isEnabled = !value
        findViewById<Button>(R.id.enter_demo)?.isEnabled = !value
    }
    private fun request(action: suspend () -> Unit) {
        if (busy) return
        setBusy(true)
        scope.launch {
            try { action() }
            catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                val message = if (e is ApiException) e.message.orEmpty() else "连接失败。请确认后端已启动、地址正确，再重试。"
                findViewById<TextView>(R.id.login_status)?.text = message
                findViewById<TextView>(R.id.chat_status)?.text = message + " 原消息已保留，可重新发送。"
                toast(message)
                if (e is ApiException && e.status == 401) {
                    prefs.edit().remove("token").apply()
                    showLogin()
                }
            } finally { setBusy(false) }
        }
    }

    private fun showLogin() {
        page(R.layout.page_login, "泡泡树屋", "login")
        widget<EditText>(R.id.server_url).setText(baseUrl)
        widget<Button>(R.id.enter_demo).setOnClickListener {
            if (!widget<CheckBox>(R.id.consent).isChecked) { toast("请先阅读并勾选服务说明"); return@setOnClickListener }
            val url = widget<EditText>(R.id.server_url).text.toString().trim().trimEnd('/')
            val valid = runCatching { val uri = URI(url); uri.scheme in listOf("http", "https") &&
                !uri.host.isNullOrBlank() && uri.userInfo == null && uri.query == null && uri.fragment == null &&
                uri.path.orEmpty() in listOf("", "/") }.getOrDefault(false)
            if (!valid) { toast("请输入完整的 http 或 https 服务地址，不包含 /v1 路径"); return@setOnClickListener }
            if (url != baseUrl) {
                prefs.edit().putString("server", url).remove("token").apply()
                conversationId = null; messages.clear(); pendingId = null
            }
            request {
                widget<TextView>(R.id.login_status).text = "正在连接树屋…"
                val health = withContext(Dispatchers.IO) { ApiClient(url).call("GET", "/health") }
                mode = health.getString("mode")
                if (token.isEmpty()) {
                    val identity = withContext(Dispatchers.IO) { ApiClient(url).call("POST", "/v1/demo/session") }
                    prefs.edit().putString("token", identity.getString("token")).apply()
                }
                restoreConversation()
                showChat()
            }
        }
    }

    private fun showChat() {
        page(R.layout.page_chat, "新对话", "chat")
        widget<TextView>(R.id.mode_banner).text =
            if (mode == "mock") "规则演示 · 当前未连接训练模型" else "模型服务 · 服务器推理"
        widget<EditText>(R.id.message_input).setText(lastDraft)
        renderMessages()
        widget<Button>(R.id.send_button).setOnClickListener { sendMessage() }
    }

    private fun renderMessages() {
        val container = widget<LinearLayout>(R.id.messages)
        container.removeAllViews()
        if (messages.isEmpty()) {
            val logo = ImageView(this).apply {
                setImageResource(R.drawable.treehouse_logo); contentDescription = getString(R.string.logo)
            }
            val size = (72 * resources.displayMetrics.density).toInt()
            container.addView(logo, LinearLayout.LayoutParams(size, size).apply { gravity = Gravity.CENTER_HORIZONTAL; topMargin = 16 })
            container.addView(TextView(this).apply {
                text = "你好，我是泡泡。\n想和我聊聊今天发生的事吗？"
                gravity = Gravity.CENTER; textSize = 15f; setPadding(8, 28, 8, 8)
            })
        } else messages.forEach { (role, text) ->
            val row = layoutInflater.inflate(R.layout.row_message, container, false) as LinearLayout
            row.gravity = if (role == "user") Gravity.END else Gravity.START
            row.findViewById<TextView>(R.id.speaker).text = if (role == "user") "你" else "泡泡"
            row.findViewById<TextView>(R.id.message_text).apply {
                this.text = text
                setBackgroundResource(if (role == "user") R.drawable.bubble_user else R.drawable.bubble_assistant)
            }
            container.addView(row)
        }
        widget<ScrollView>(R.id.chat_scroll).post { findViewById<ScrollView>(R.id.chat_scroll)?.fullScroll(View.FOCUS_DOWN) }
    }

    private fun sendMessage() {
        val input = widget<EditText>(R.id.message_input)
        val text = input.text.toString().trim()
        if (text.isEmpty()) return
        lastDraft = text
        if (pendingMessage != text || pendingId == null) {
            pendingMessage = text; pendingId = UUID.randomUUID().toString()
        }
        request {
            widget<TextView>(R.id.chat_status).text = "泡泡正在回应…"
            if (conversationId == null) {
                val created = withContext(Dispatchers.IO) { api().call("POST", "/v1/conversations") }
                conversationId = created.getString("id")
            }
            val payload = JSONObject().put("conversation_id", conversationId).put("request_id", pendingId).put("message", text)
            val result = withContext(Dispatchers.IO) { api().call("POST", "/v1/chat", payload) }
            messages.add("user" to text)
            messages.add("assistant" to result.getString("reply"))
            input.text.clear(); lastDraft = ""; pendingId = null; pendingMessage = ""
            renderMessages()
            val emotion = mapOf("sad" to "低落", "anxious" to "焦虑", "angry" to "烦闷", "happy" to "开心", "neutral" to "未见明确情绪", "crisis" to "优先关注安全")
            widget<TextView>(R.id.chat_status).text =
                if (result.getBoolean("crisis")) "请优先寻求现实中的陪伴与紧急帮助。"
                else "情绪参考：" + (emotion[result.getString("emotion")] ?: "未见明确情绪") + " · 非心理诊断"
        }
    }

    private fun readMessages(saved: JSONObject) {
        messages.clear()
        if (pendingId != null && saved.optString("last_request_id") == pendingId) {
            pendingId = null; pendingMessage = ""; lastDraft = ""
        }
        val entries = saved.getJSONArray("messages")
        for (index in 0 until entries.length()) {
            val m = entries.getJSONObject(index)
            messages.add(m.getString("role") to m.getString("content"))
        }
    }

    private suspend fun restoreConversation() {
        if (conversationId == null) return
        try {
            val saved = withContext(Dispatchers.IO) { api().call("GET", "/v1/conversations/" + conversationId) }
            readMessages(saved)
        } catch (e: ApiException) {
            if (e.status != 404) throw e
            conversationId = null; messages.clear(); pendingId = null
        }
    }

    private fun showHistory() {
        page(R.layout.page_history, "历史记录", "history")
        val container = widget<LinearLayout>(R.id.history_items)
        request {
            val items = withContext(Dispatchers.IO) { api().call("GET", "/v1/conversations").getJSONArray("items") }
            if (items.length() == 0) container.addView(TextView(this@MainActivity).apply { text = "还没有历史记录。开启一次新的对话吧。" })
            for (i in 0 until items.length()) {
                val item = items.getJSONObject(i)
                val cid = item.getString("id")
                val row = layoutInflater.inflate(R.layout.row_history, container, false)
                row.findViewById<Button>(R.id.open_history).apply {
                    text = item.getString("title") + "\n" + item.getString("updated_at").take(16).replace("T", " ") + " UTC"
                    setOnClickListener {
                        if (busy) return@setOnClickListener
                        request {
                            val saved = withContext(Dispatchers.IO) { api().call("GET", "/v1/conversations/" + cid) }
                            conversationId = cid; pendingId = null; lastDraft = ""
                            readMessages(saved); showChat()
                            widget<TextView>(R.id.page_title).text = saved.getString("title")
                        }
                    }
                }
                row.findViewById<Button>(R.id.delete_history).setOnClickListener {
                    if (busy) return@setOnClickListener
                    AlertDialog.Builder(this@MainActivity).setTitle("删除这段对话？")
                        .setMessage("删除后无法恢复。").setNegativeButton("取消", null)
                        .setPositiveButton("删除") { _, _ ->
                            request {
                                withContext(Dispatchers.IO) { api().call("DELETE", "/v1/conversations/" + cid) }
                                container.removeView(row)
                                if (conversationId == cid) { conversationId = null; messages.clear(); pendingId = null }
                                if (container.childCount == 0) container.addView(TextView(this@MainActivity).apply { text = "历史记录已清空。" })
                            }
                        }.show()
                }
                container.addView(row)
            }
        }
    }

    private fun showProfile() {
        page(R.layout.page_profile, "个人中心", "profile")
        widget<TextView>(R.id.profile_server).text = "当前服务\n" + baseUrl + "\n\n连接方式\n" + if (mode == "mock") "规则演示" else "真实模型服务"
        widget<Button>(R.id.change_server).setOnClickListener { showLogin() }
    }
}
