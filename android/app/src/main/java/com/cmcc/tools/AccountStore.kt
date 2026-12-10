package com.cmcc.tools

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

data class Account(
    val phone: String,
    val name: String = "",
    val cookie: String = "",
    val status: String = "active", // active | login_required
    val message: String = "已登录"
) {
    val phoneMasked: String
        get() = if (phone.length == 11) "${phone.take(3)}****${phone.takeLast(4)}" else phone
}

data class RunLog(
    val time: String,
    val phoneMasked: String,
    val task: String,
    val ok: Boolean,
    val detail: String
)

class AccountStore(context: Context) {
    private val prefs = context.getSharedPreferences("cmcc_store", Context.MODE_PRIVATE)

    fun getAccounts(): List<Account> {
        val raw = prefs.getString("accounts", "[]") ?: "[]"
        val arr = JSONArray(raw)
        return (0 until arr.length()).map { i ->
            val o = arr.getJSONObject(i)
            Account(
                phone = o.optString("phone"),
                name = o.optString("name"),
                cookie = o.optString("cookie"),
                status = o.optString("status", "active"),
                message = o.optString("message", "")
            )
        }
    }

    fun saveAccounts(list: List<Account>) {
        val arr = JSONArray()
        list.forEach { a ->
            arr.put(JSONObject().apply {
                put("phone", a.phone)
                put("name", a.name)
                put("cookie", a.cookie)
                put("status", a.status)
                put("message", a.message)
            })
        }
        prefs.edit().putString("accounts", arr.toString()).apply()
    }

    fun upsertAccount(acc: Account) {
        val list = getAccounts().toMutableList()
        val idx = list.indexOfFirst { it.phone == acc.phone }
        if (idx >= 0) list[idx] = acc else list.add(acc)
        saveAccounts(list)
    }

    fun removeAccount(phone: String) {
        saveAccounts(getAccounts().filter { it.phone != phone })
    }

    fun markStatus(phone: String, status: String, message: String) {
        val list = getAccounts().map {
            if (it.phone == phone) it.copy(status = status, message = message) else it
        }
        saveAccounts(list)
    }

    fun appendLog(phoneMasked: String, task: String, ok: Boolean, detail: String) {
        val now = SimpleDateFormat("MM-dd HH:mm:ss", Locale.CHINA).format(Date())
        val logs = getLogs().toMutableList()
        logs.add(0, RunLog(now, phoneMasked, task, ok, detail))
        if (logs.size > 100) logs.subList(100, logs.size).clear()
        val arr = JSONArray()
        logs.forEach { l ->
            arr.put(JSONObject().apply {
                put("time", l.time)
                put("phoneMasked", l.phoneMasked)
                put("task", l.task)
                put("ok", l.ok)
                put("detail", l.detail)
            })
        }
        prefs.edit().putString("run_logs", arr.toString()).apply()
    }

    fun getLogs(): List<RunLog> {
        val raw = prefs.getString("run_logs", "[]") ?: "[]"
        val arr = JSONArray(raw)
        return (0 until arr.length()).map { i ->
            val o = arr.getJSONObject(i)
            RunLog(
                time = o.optString("time"),
                phoneMasked = o.optString("phoneMasked"),
                task = o.optString("task"),
                ok = o.optBoolean("ok", true),
                detail = o.optString("detail")
            )
        }
    }

    fun clearLogs() {
        prefs.edit().remove("run_logs").apply()
    }
}
