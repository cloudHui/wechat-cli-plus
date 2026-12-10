package com.cmcc.tools

import android.annotation.SuppressLint
import android.app.Dialog
import android.content.Context
import android.webkit.JavascriptInterface
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.LinearLayout
import android.widget.TextView

class SliderDialog(
    context: Context,
    private val appId: String = "e1f92650d20263d38dbe327e7237f516",
    private val onToken: (String) -> Unit
) : Dialog(context) {

    @SuppressLint("SetJavaScriptEnabled")
    override fun onStart() {
        super.onStart()
        val root = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(24, 24, 24, 24)
        }
        val title = TextView(context).apply {
            text = "请拖动完成中国移动安全滑块"
            textSize = 15f
            setPadding(0, 0, 0, 16)
        }
        val webView = WebView(context).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            addJavascriptInterface(object {
                @JavascriptInterface
                fun onSuccess(token: String) {
                    post {
                        dismiss()
                        onToken(token)
                    }
                }
            }, "AndroidBridge")
            webViewClient = WebViewClient()
            loadDataWithBaseURL(
                "https://app.10086.cn/",
                buildSliderHtml(appId),
                "text/html",
                "utf-8",
                null
            )
        }
        root.addView(title)
        root.addView(webView, LinearLayout.LayoutParams(900, 520))
        setContentView(root)
    }

    private fun buildSliderHtml(appId: String) = """
        <!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
        <body style="margin:0;padding:10px;"><div id="verify"></div>
        <script src="https://app.10086.cn/coupon-verification/mgt/decision-captcha/zw-captcha/index.js"></script>
        <script>
          window._zw && window._zw.Captcha(document.getElementById('verify'), {
            appId: '$appId',
            style: 'embed',
            width: 300,
            success: function(token) { AndroidBridge.onSuccess(token); }
          });
        </script></body></html>
    """.trimIndent()
}
