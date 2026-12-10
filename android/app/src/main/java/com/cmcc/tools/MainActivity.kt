package com.cmcc.tools

import android.os.Bundle
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class MainActivity : AppCompatActivity() {
    private lateinit var store: AccountStore
    private lateinit var accountsContainer: LinearLayout
    private lateinit var logsText: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = AccountStore(this)
        TaskWorker.scheduleDaily(this)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(36, 48, 36, 36)
        }

        val title = TextView(this).apply {
            text = "📱 移动多账号助手（每日自动运行）"
            textSize = 18f
            setPadding(0, 0, 0, 20)
        }
        root.addView(title)

        // 添加账号区
        val entPhone = EditText(this).apply { hint = "11位手机号" }
        val entCode = EditText(this).apply { hint = "6位短信验证码" }
        val btnRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        val btnSms = Button(this).apply { text = "发验证码" }
        val btnLogin = Button(this).apply { text = "登录添加" }
        val btnRunAll = Button(this).apply { text = "▶ 立即跑全部" }
        btnRow.addView(btnSms)
        btnRow.addView(btnLogin)
        btnRow.addView(btnRunAll)

        root.addView(entPhone)
        root.addView(entCode)
        root.addView(btnRow)

        accountsContainer = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(0, 24, 0, 16)
        }
        root.addView(accountsContainer)

        val logHeader = TextView(this).apply {
            text = "📋 今日执行记录（掉线自动跳过）"
            textSize = 15f
            setPadding(0, 12, 0, 8)
        }
        root.addView(logHeader)

        logsText = TextView(this).apply { textSize = 12f }
        val scroll = ScrollView(this).apply { addView(logsText) }
        root.addView(scroll, LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f
        ))

        setContentView(root)
        refreshUi()

        btnSms.setOnClickListener {
            val phone = entPhone.text.toString().trim()
            if (phone.length != 11) return@setOnClickListener toast("请输入11位手机号")
            CoroutineScope(Dispatchers.IO).launch {
                try {
                    CmccClient.sendSms(phone)
                    withContext(Dispatchers.Main) { toast("验证码已发送") }
                } catch (e: Exception) {
                    withContext(Dispatchers.Main) { toast(e.message ?: "发送失败") }
                }
            }
        }

        btnLogin.setOnClickListener {
            val phone = entPhone.text.toString().trim()
            val code = entCode.text.toString().trim()
            if (phone.length != 11 || code.length != 6) return@setOnClickListener toast("请填手机号和6位验证码")
            doLogin(phone, code, "")
        }

        btnRunAll.setOnClickListener {
            toast("正在执行全部有效账号...")
            CoroutineScope(Dispatchers.IO).launch {
                TaskWorker.runAllAccounts(this@MainActivity)
                withContext(Dispatchers.Main) {
                    refreshUi()
                    toast("执行完成")
                }
            }
        }
    }

    private fun doLogin(phone: String, code: String, sliderToken: String) {
        CoroutineScope(Dispatchers.IO).launch {
            try {
                val cookie = CmccClient.login(phone, code, sliderToken)
                store.upsertAccount(Account(phone = phone, cookie = cookie, status = "active", message = "已登录"))
                withContext(Dispatchers.Main) {
                    refreshUi()
                    toast("登录成功")
                }
            } catch (e: CmccApiException) {
                withContext(Dispatchers.Main) {
                    if (e.code == "214100") {
                        SliderDialog(this@MainActivity) { token -> doLogin(phone, code, token) }.show()
                    } else {
                        toast(e.message ?: "登录失败")
                    }
                }
            } catch (e: Exception) {
                withContext(Dispatchers.Main) { toast(e.message ?: "登录异常") }
            }
        }
    }

    private fun refreshUi() {
        accountsContainer.removeAllViews()
        val accs = store.getAccounts()
        if (accs.isEmpty()) {
            accountsContainer.addView(TextView(this).apply { text = "暂无账号，请在上方添加（支持多个号）" })
        } else {
            accs.forEach { a ->
                val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
                val badge = if (a.status == "active") "🟢" else "🟠"
                val lbl = TextView(this).apply {
                    text = "$badge ${a.phoneMasked}  [${a.message}]"
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                }
                val btnDel = Button(this).apply {
                    text = "删除"
                    setOnClickListener {
                        store.removeAccount(a.phone)
                        refreshUi()
                    }
                }
                row.addView(lbl)
                row.addView(btnDel)
                accountsContainer.addView(row)
            }
        }
        val logs = store.getLogs()
        logsText.text = if (logs.isEmpty()) "暂无执行记录" else logs.joinToString("\n") {
            val icon = if (it.ok) "✔" else "❌"
            "[${it.time}] ${it.phoneMasked} · ${it.task} $icon ${it.detail}"
        }
    }

    private fun toast(msg: String) = Toast.makeText(this, msg, Toast.LENGTH_SHORT).show()
}
