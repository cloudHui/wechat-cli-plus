package com.cmcc.tools

import android.util.Base64
import java.math.BigInteger
import java.security.KeyFactory
import java.security.MessageDigest
import java.security.spec.RSAPublicKeySpec
import javax.crypto.Cipher

object CmccCrypto {
    // 真实中国移动 APP 登录公钥（来自 lingxi/app_login_public_key.json）
    private const val LOGIN_MODULUS =
        "105724755743020042322846340890004926414793340450335916036636705230548712494364364067155854876597972747543388769622322460686560294522980246680346695350313539451730434045235944675945922563868874703731428057324840481069143458869573359983241771570807317451211716844407038770600497722009079707999727688660303649771"
    private const val LOGIN_EXPONENT = "65537"

    fun md5(input: String): String {
        val bytes = MessageDigest.getInstance("MD5").digest(input.toByteArray(Charsets.UTF_8))
        return bytes.joinToString("") { "%02x".format(it) }
    }

    fun rsaEncryptBase64(plain: String): String {
        val spec = RSAPublicKeySpec(BigInteger(LOGIN_MODULUS), BigInteger(LOGIN_EXPONENT))
        val pubKey = KeyFactory.getInstance("RSA").generatePublic(spec)
        val cipher = Cipher.getInstance("RSA/ECB/PKCS1Padding")
        cipher.init(Cipher.ENCRYPT_MODE, pubKey)
        return Base64.encodeToString(cipher.doFinal(plain.toByteArray(Charsets.UTF_8)), Base64.NO_WRAP)
    }
}
