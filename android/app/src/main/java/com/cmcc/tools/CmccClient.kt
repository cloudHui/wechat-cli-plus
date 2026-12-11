package com.cmcc.tools

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.net.URL
import java.security.SecureRandom
import java.util.TreeMap
import java.util.concurrent.TimeUnit

class CmccApiException(message: String, val code: String = "") : Exception(message)

object CmccClient {
    private val jsonType = "application/json; charset=utf-8".toMediaType()
    private val plainType = "text/plain; charset=utf-8".toMediaType()
    private val client = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(25, TimeUnit.SECONDS)
        .followRedirects(false)
        .build()

    private const val BASE_APP = "https://client.app.coc.10086.cn"
    private const val INIT_PATH = "/biz-orange/DN/init/startInit"
    private const val SEND_SMS_PATH = "/biz-orange/LN/uamrandcode/sendMsgLoginNew"
    private const val LOGIN_PATH = "/biz-orange/LN/uamsmscode/login"
    private const val CV = "12.5.6"
    private const val SV = "16"
    private const val UA = "Mozilla/5.0 (Linux; Android 14; Mobile) AppleWebKit/537.36 Chrome/124.0.0.0 Mobile Safari/537.36"

    private val random = SecureRandom()
    private var deviceId: String = List(16) { "0123456789abcdef"[random.nextInt(16)] }.joinToString("")
    private var numericDeviceId: String = (1..13).map { random.nextInt(10) }.joinToString("")
    private var xk: String = "null"
    private var sessionCookie: String = ""

    private fun clientId(): String = CmccCrypto.md5(deviceId).take(16)

    private fun sortedJson(obj: JSONObject): String {
        val map = TreeMap<String, Any?>()
        obj.keys().forEach { k ->
            val v = obj.get(k)
            map[k] = when (v) {
                is JSONObject -> sortedJson(v)
                else -> v
            }
        }
        val sb = StringBuilder("{")
        map.entries.forEachIndexed { idx, (k, v) ->
            if (idx > 0) sb.append(",")
            sb.append(JSONObject.quote(k)).append(":")
            when (v) {
                is String -> if (v.startsWith("{") && v.endsWith("}")) sb.append(v) else sb.append(JSONObject.quote(v))
                is JSONArray -> sb.append(v.toString())
                null, JSONObject.NULL -> sb.append("null")
                else -> sb.append(v.toString())
            }
        }
        return sb.append("}").toString()
    }

    private fun buildEnvelope(reqBody: JSONObject, loginComponent: Boolean): JSONObject {
        val cid = clientId()
        return JSONObject().apply {
            put("ak", "F4AA34B89513F0D087CA0EF11A3277469DC74905")
            put("cid", cid)
            put("ctid", cid)
            put("city", "")
            put("prov", "")
            put("cv", CV)
            put("en", "0")
            put("imei", "")
            put("nt", "3")
            put("packageName", "com.greenpoint.android.mc10086.activity")
            put("reqBody", reqBody)
            put("sb", "Xiaomi")
            put("sn", "2210132C")
            put("sp", "1080x2250")
            put("st", "1")
            put("sv", SV)
            put("t", if (sessionCookie.isNotBlank()) CmccCrypto.md5(sessionCookie) else "")
            put("tel", "99999999999")
            put("xc", "A2081")
            put("xk", xk)
            if (loginComponent) {
                put("appKey", "00000159")
                put("baseFrameVersion", "0.0.1")
                put("componentID", "BI2021SA000055")
                put("componentVersion", "2.0.0")
            }
        }
    }

    private fun callApp(path: String, reqBody: JSONObject): JSONObject {
        val url = "$BASE_APP$path"
        val envelope = buildEnvelope(reqBody, path.contains("/LN/"))
        val bodyStr = sortedJson(envelope)
        val stamp = System.currentTimeMillis().toString()
        val nonce = (10_000_000 + random.nextInt(90_000_000)).toString()
        val urlPath = URL(url).path
        val token = CmccCrypto.aesEncrypt("${xk.ifBlank { "null" }}_${urlPath}_${stamp}_$nonce")

        var jsessionId = "null"
        for (part in sessionCookie.split(";")) {
            val kv = part.trim().split("=", limit = 2)
            if (kv.size == 2 && kv[0].equals("jsessionid", ignoreCase = true)) {
                jsessionId = kv[1].trim()
                break
            }
        }

        val xs = CmccCrypto.md5("${url}_${bodyStr}_Leadeon/SecurityOrganization")
        val xSign = CmccCrypto.md5("${token}_${stamp}_${nonce}_$jsessionId")
        val encryptedBody = CmccCrypto.aesEncrypt(bodyStr, CmccCrypto.REQUEST_KEY_14, CmccCrypto.IV_14)

        val reqBuilder = Request.Builder()
            .url(url)
            .header("Content-Type", "application/json; charset=utf-8")
            .header("x-qen", "14")
            .header("x-time", stamp)
            .header("x-nonce", nonce)
            .header("x-token", token)
            .header("xs", xs)
            .header("x-sign", xSign)
            .header("User-Agent", "okhttp/3.14.9 ChinaMobile/$CV (Linux; Android $SV; 2210132C)")
            .post(encryptedBody.toRequestBody(plainType))
        if (sessionCookie.isNotBlank()) reqBuilder.header("Cookie", sessionCookie)

        client.newCall(reqBuilder.build()).execute().use { resp ->
            if (resp.code != 200) {
                throw CmccApiException("APP 登录网关返回 HTTP ${resp.code}")
            }
            var text = resp.body?.string().orEmpty()
            val pen = resp.header("x-pen", "")
            if (pen == "2") text = CmccCrypto.aesDecrypt(text)
            else if (pen == "14") text = CmccCrypto.aesDecrypt(text, CmccCrypto.RESPONSE_KEY_14, CmccCrypto.IV_14)

            val json = runCatching { JSONObject(text) }.getOrElse {
                throw CmccApiException("APP 网关响应解析失败")
            }
            val setCookies = resp.headers("Set-Cookie")
                .mapNotNull { it.substringBefore(";").takeIf { kv -> kv.contains("=") } }
                .joinToString("; ")
            if (setCookies.isNotBlank() && json.optString("retCode") == "000000") {
                sessionCookie = mergeCookies(sessionCookie, setCookies)
            }
            return json
        }
    }

    private fun ensureInitialized() {
        if (xk != "null" && xk.isNotBlank()) return
        val initBody = JSONObject().apply {
            put("ssk", clientId())
            put("imei", "")
            put("provinceCode", "")
            put("cityCode", "")
            put("channelCode", "A2081")
            put("pkgName", "com.greenpoint.android.mc10086.activity")
            put("appName", "中国移动")
            put("androidId", deviceId.take(16))
            put("oaid", "")
            put("supportAppStore", 1)
            put("supportDeepLink", 1)
            put("supportQuickApp", 1)
            put("mac", "00:00:00:00:00:00")
            put("deviceType", "1")
            put("deviceWidth", "1080")
            put("deviceHeight", "2400")
            put("density", "440")
            put("deviceId", numericDeviceId)
            put("appVersion", CV)
            put("cellNums", "99999999999")
            put("cellNum", "99999999999")
            put("reqNumber", "1")
            put("networkType", "3")
            put("preloadNetworkType", "2")
            put("recordFrequency", JSONArray())
        }
        val res = callApp(INIT_PATH, initBody)
        if (res.optString("retCode") != "000000") {
            throw CmccApiException(res.optString("retDesc", "初始化失败"))
        }
        val rspBody = res.opt("rspBody")
        val bodyObj = when (rspBody) {
            is JSONObject -> rspBody
            is String -> runCatching { JSONObject(rspBody) }.getOrNull()
            else -> null
        }
        val ssv = bodyObj?.optString("ssv").orEmpty()
        if (ssv.isNotBlank() && ssv != "null") xk = ssv
    }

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

    private fun resetDevice() {
        deviceId = List(16) { "0123456789abcdef"[random.nextInt(16)] }.joinToString("")
        numericDeviceId = (1..13).map { random.nextInt(10) }.joinToString("")
        xk = "null"
        sessionCookie = ""
    }

    fun sendSms(phone: String) {
        resetDevice()
        ensureInitialized()
        val payload = JSONObject().apply {
            put("cellNum", phone)
            put("pageUrl", "LL0001")
            put("channelId", "1")
        }
        val res = callApp(SEND_SMS_PATH, payload)
        val code = res.optString("retCode")
        if (code != "000000") {
            throw CmccApiException(res.optString("retDesc", res.optString("retMsg", "发送验证码失败 ($code)")), code)
        }
    }

    fun login(phone: String, code: String, sliderToken: String = ""): String {
        ensureInitialized()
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
        val res = callApp(LOGIN_PATH, payload)
        val retCode = res.optString("retCode")
        if (retCode == "214100") {
            throw CmccApiException("需要完成官方滑块验证", "214100")
        }
        if (retCode != "000000" || !sessionCookie.contains("JSESSIONID=")) {
            throw CmccApiException(res.optString("retDesc", res.optString("retMsg", "登录失败 ($retCode)")), retCode)
        }
        return sessionCookie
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
