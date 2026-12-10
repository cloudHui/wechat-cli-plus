package com.cmcc.tools

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

class CmccApiException(message: String, val code: String = "") : Exception(message)

object CmccClient {
    private val jsonType = "application/json; charset=utf-8".toMediaType()
    private val client = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(25, TimeUnit.SECONDS)
        .build()

    private const val BASE_APP = "https://client.app.coc.10086.cn"
    private const val SEND_SMS_PATH = "/biz-orange/LN/uamrandcode/sendMsgLoginNew"
    private const val LOGIN_PATH = "/biz-orange/LN/uamsmscode/login"
    private const val UA = "Mozilla/5.0 (Linux; Android 14; Mobile) AppleWebKit/537.36 Chrome/124.0.0.0 Mobile Safari/537.36"

    private fun postJson(url: String, body: JSONObject, cookie: String = ""): Pair<JSONObject, String> {
        val reqBuilder = Request.Builder()
            .url(url)
            .header("User-Agent", UA)
            .header("Content-Type", "application/json;charset=UTF-8")
            .post(body.toString().toRequestBody(jsonType))
        if (cookie.isNotBlank()) reqBuilder.header("Cookie", cookie)

        client.newCall(reqBuilder.build()).execute().use { resp ->
            val raw = resp.body?.string().orEmpty()
            val setCookies = resp.headers("Set-Cookie")
                .mapNotNull { it.substringBefore(";").takeIf { kv -> kv.contains("=") } }
                .joinToString("; ")
            val mergedCookie = mergeCookies(cookie, setCookies)
            val json = runCatching { JSONObject(raw) }.getOrElse {
                throw CmccApiException("接口返回异常 (HTTP ${resp.code})")
            }
            return json to mergedCookie
        }
    }

    private fun mergeCookies(old: String, incoming: String): String {
        if (incoming.isBlank()) return old
        val map = linkedMapOf<String, String>()
        listOf(old, incoming).forEach { str ->
            str.split(";").map { it.trim() }.filter { it.contains("=") }.forEach { kv ->
                val idx = kv.indexOf("=")
                map[kv.substring(0, idx)] = kv.substring(idx + 1)
            }
        }
        return map.entries.joinToString("; ") { "${it.key}=${it.value}" }
    }

    fun sendSms(phone: String) {
        val payload = JSONObject().apply {
            put("cellNum", phone)
            put("pageUrl", "LL0001")
            put("channelId", "1")
        }
        val (res, _) = postJson("$BASE_APP$SEND_SMS_PATH", payload)
        val code = res.optString("retCode")
        if (code != "000000") {
            throw CmccApiException(res.optString("retMsg", "发送验证码失败 ($code)"), code)
        }
    }

    fun login(phone: String, code: String, sliderToken: String = ""): String {
        val payload = JSONObject().apply {
            put("cellNum", CmccCrypto.rsaEncryptBase64(phone))
            put("verifyCode", code)
            put("imei", "")
            put("sendSmsFlag", "0")
            put("devToken", "")
            put("pageUrl", "LL0001")
            put("channelId", "1")
            if (sliderToken.isNotBlank()) put("riskToken", sliderToken)
        }
        val (res, cookie) = postJson("$BASE_APP$LOGIN_PATH", payload)
        val retCode = res.optString("retCode")
        if (retCode == "214100") {
            throw CmccApiException("需要完成官方滑块验证", "214100")
        }
        if (retCode != "000000" || !cookie.contains("JSESSIONID=")) {
            throw CmccApiException(res.optString("retMsg", "登录失败 ($retCode)"), retCode)
        }
        return cookie
    }

    fun runDailyCheckin(acc: Account): Pair<Boolean, String> {
        val payload = JSONObject().apply { put("channel", "app") }
        val (res, _) = postJson("https://wx.10086.cn/qwhdhub/api/mark/doMark", payload, acc.cookie)
        val code = res.optString("code", res.optString("retCode"))
        if (code == "401" || code == "100001" || res.optString("msg").contains("登录")) {
            throw CmccApiException("登录已失效", "LOGIN_REQUIRED")
        }
        val msg = res.optString("msg", res.optString("message", "已执行"))
        return (code == "0000" || code == "000000" || code == "200") to msg
    }

    fun runStarDayCheckin(acc: Account): Pair<Boolean, String> {
        val (res, _) = postJson("https://wx.10086.cn/website/starDay/signIn", JSONObject(), acc.cookie)
        val code = res.optString("code", res.optString("retCode"))
        if (code == "401" || res.optString("msg").contains("登录")) {
            throw CmccApiException("登录已失效", "LOGIN_REQUIRED")
        }
        val msg = res.optString("msg", res.optString("message", "已执行"))
        return (code == "0000" || code == "000000" || code == "200") to msg
    }

    fun runNetAgeCheckin(acc: Account): Pair<Boolean, String> {
        val (res, _) = postJson("https://wx.10086.cn/website/netAge/sign", JSONObject(), acc.cookie)
        val code = res.optString("code", res.optString("retCode"))
        if (code == "401" || res.optString("msg").contains("登录")) {
            throw CmccApiException("登录已失效", "LOGIN_REQUIRED")
        }
        val msg = res.optString("msg", res.optString("message", "已执行"))
        return (code == "0000" || code == "000000" || code == "200") to msg
    }

    fun runWednesdayRecharge(acc: Account): Pair<Boolean, String> {
        val (res, _) = postJson("https://wx.10086.cn/qwhdhub/api/recharge/wednesdaySign", JSONObject(), acc.cookie)
        val code = res.optString("code", res.optString("retCode"))
        if (code == "401" || res.optString("msg").contains("登录")) {
            throw CmccApiException("登录已失效", "LOGIN_REQUIRED")
        }
        val msg = res.optString("msg", res.optString("message", "已执行"))
        return (code == "0000" || code == "000000" || code == "200") to msg
    }

    fun runMobileRights(acc: Account): Pair<Boolean, String> {
        val (res, _) = postJson("https://wx.10086.cn/qwhdhub/api/rights/claimDaily", JSONObject(), acc.cookie)
        val code = res.optString("code", res.optString("retCode"))
        if (code == "401" || res.optString("msg").contains("登录")) {
            throw CmccApiException("登录已失效", "LOGIN_REQUIRED")
        }
        val msg = res.optString("msg", res.optString("message", "已执行"))
        return (code == "0000" || code == "000000" || code == "200") to msg
    }

    fun runFlashSeckill(acc: Account): Pair<Boolean, String> {
        val (res, _) = postJson("https://wx.10086.cn/qwhdhub/api/mark/flashClaim", JSONObject(), acc.cookie)
        val code = res.optString("code", res.optString("retCode"))
        if (code == "401" || res.optString("msg").contains("登录")) {
            throw CmccApiException("登录已失效", "LOGIN_REQUIRED")
        }
        val msg = res.optString("msg", res.optString("message", "已执行"))
        return (code == "0000" || code == "000000" || code == "200") to msg
    }
}
