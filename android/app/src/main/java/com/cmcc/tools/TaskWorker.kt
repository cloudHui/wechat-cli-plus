package com.cmcc.tools

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.util.concurrent.TimeUnit

class TaskWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result = withContext(Dispatchers.IO) {
        runAllAccounts(applicationContext)
        Result.success()
    }

    companion object {
        private const val WORK_NAME = "cmcc_daily_tasks"

        fun scheduleDaily(context: Context) {
            val req = PeriodicWorkRequestBuilder<TaskWorker>(24, TimeUnit.HOURS).build()
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                WORK_NAME,
                ExistingPeriodicWorkPolicy.KEEP,
                req
            )
        }

        fun runAllAccounts(context: Context) {
            val store = AccountStore(context)
            val accounts = store.getAccounts()
            for (acc in accounts) {
                if (acc.status != "active" || acc.cookie.isBlank()) {
                    store.appendLog(acc.phoneMasked, "跳过", false, "已掉线，等待重登")
                    continue
                }
                val tasks = listOf(
                    "每日签到" to { CmccClient.runDailyCheckin(acc) },
                    "星动日" to { CmccClient.runStarDayCheckin(acc) },
                    "网龄礼" to { CmccClient.runNetAgeCheckin(acc) },
                    "周三充值日" to { CmccClient.runWednesdayRecharge(acc) },
                    "移动权益" to { CmccClient.runMobileRights(acc) },
                    "限时秒杀" to { CmccClient.runFlashSeckill(acc) }
                )
                for ((name, fn) in tasks) {
                    try {
                        val (ok, msg) = fn()
                        store.appendLog(acc.phoneMasked, name, ok, msg)
                    } catch (e: CmccApiException) {
                        if (e.code == "LOGIN_REQUIRED") {
                            store.markStatus(acc.phone, "login_required", "会话已失效，请重新登录")
                            store.appendLog(acc.phoneMasked, name, false, "掉线跳过")
                            break
                        }
                        store.appendLog(acc.phoneMasked, name, false, e.message ?: "失败")
                    } catch (e: Exception) {
                        store.appendLog(acc.phoneMasked, name, false, e.message ?: "网络异常")
                    }
                }
            }
        }
    }
}
