package com.cmcc.tools

import android.util.Base64
import java.math.BigInteger
import java.security.KeyFactory
import java.security.MessageDigest
import java.security.spec.RSAPublicKeySpec
import javax.crypto.Cipher
import javax.crypto.spec.IvParameterSpec
import javax.crypto.spec.SecretKeySpec

object CmccCrypto {
    const val REQUEST_KEY = "bAIgvwAuA4tbDr9d"
    const val RESPONSE_KEY = "GS7VelkJl5IT1uwQ"
    const val IV = "9791027341711819"
    const val REQUEST_KEY_14 = "tVkdaRWRY0ZkV1Vr"
    const val RESPONSE_KEY_14 = "RYV0hCV1lV25KYVJ"
    const val IV_14 = "VjFSQ1ZtVkQxRTlQ"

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

    fun aesEncrypt(text: String, key: String = REQUEST_KEY, iv: String = IV): String {
        val cipher = Cipher.getInstance("AES/CBC/PKCS5Padding")
        cipher.init(
            Cipher.ENCRYPT_MODE,
            SecretKeySpec(key.toByteArray(Charsets.UTF_8), "AES"),
            IvParameterSpec(iv.toByteArray(Charsets.UTF_8))
        )
        return Base64.encodeToString(cipher.doFinal(text.toByteArray(Charsets.UTF_8)), Base64.NO_WRAP)
    }

    fun aesDecrypt(b64Text: String, key: String = RESPONSE_KEY, iv: String = IV): String {
        val cipher = Cipher.getInstance("AES/CBC/PKCS5Padding")
        cipher.init(
            Cipher.DECRYPT_MODE,
            SecretKeySpec(key.toByteArray(Charsets.UTF_8), "AES"),
            IvParameterSpec(iv.toByteArray(Charsets.UTF_8))
        )
        return String(cipher.doFinal(Base64.decode(b64Text, Base64.DEFAULT)), Charsets.UTF_8)
    }
}
