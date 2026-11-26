# -*- coding: utf-8 -*-
"""扩展视图：灵犀对话、自动任务调度、10 大移动业务中心、数据与设置。"""
from __future__ import annotations

import json
import os
import threading
import urllib.error
import customtkinter as ctk
from tkinter import messagebox

from runtime_paths import DATA_DIR, ROOT, VERSION

FONT_MAIN = "Microsoft YaHei UI"
FONT_MONO = "Consolas"

MODULES = [
    ("📊 信息查询（余量/账单/退订）", "/information", "查流量通话余量明细、近12个月账单，支持核对并退订已订业务。"),
    ("💬 灵犀定时并发发送", "/lingxi/tasks", "预约单次或每周重复发送（支持 1~1024 并发队列与回复记录）。"),
    ("📅 签到有礼 & 每周/月末秒杀", "/checkin", "每日 08:00 自动签到，12:00 毫秒级并发秒杀话费券，支持组队领奖。"),
    ("🟢 微信渠道独立签到", "/checkin/wechat", "独立手机号列表与纯 Python 短信认证，自动执行微信渠道签到。"),
    ("⚡ 周三充值日 & 7天打卡", "/recharge/", "每周三 07:55 自动准备凭据、08:00 抢充值优惠券；每日 7 天打卡。"),
    ("⭐ 星动日（签到/抢购/赠送）", "/star-day", "00:01 自动签到、09:30 准备凭据、10:00 抢购或赠送当月权益。"),
    ("🎟 我的卡券 & 充值下单", "/coupons", "查可用券与折扣，兑换流量/话费或生成最优档位官方收银台二维码。"),
    ("🎁 我的权益（瑞幸/AI豆/会员）", "/mobile-rights", "查领本月权益、新青年瑞幸咖啡券、AI 豆及已开通会员礼包福袋。"),
    ("🌱 网龄专区 & 惊喜礼抽奖", "/net-age", "月月领权益、网龄等级、生日礼，每日自动检查惊喜礼并抽奖。"),
    ("🎫 贵州移动 · 每月话费券", "/monthly-coupon", "查看当月直接领券、浏览任务进度与额外领券，每日 08:05 自动检查。"),
]


class ChatView(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(self, corner_radius=10)
        top.grid(row=0, column=0, sticky="ew", padx=5, pady=(0, 8))
        ctk.CTkLabel(top, text="对话账号:", font=ctk.CTkFont(family=FONT_MAIN, size=13, weight="bold")).grid(row=0, column=0, padx=(14, 8), pady=10)
        self.opt_acc = ctk.CTkOptionMenu(top, values=["暂无账号"], width=190)
        self.opt_acc.grid(row=0, column=1, padx=6, pady=10)
        ctk.CTkButton(top, text="🆕 新建会话", width=100, height=30, command=self._new_chat).grid(row=0, column=2, padx=6, pady=10)

        self.txt = ctk.CTkTextbox(self, font=ctk.CTkFont(family=FONT_MAIN, size=13), wrap="word")
        self.txt.grid(row=1, column=0, sticky="nsew", padx=5, pady=(0, 8))
        self.txt.insert("end", "🤖 灵犀助手：请选择已登录账号，在下方输入消息开始对话。\n\n")

        bottom = ctk.CTkFrame(self, corner_radius=10)
        bottom.grid(row=2, column=0, sticky="ew", padx=5)
        bottom.grid_columnconfigure(0, weight=1)
        self.ent = ctk.CTkEntry(bottom, placeholder_text="输入发送给灵犀的消息（回车发送）...", height=38)
        self.ent.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        self.ent.bind("<Return>", lambda _e: self._send())
        self.btn_send = ctk.CTkButton(bottom, text="发送", width=100, height=38, font=ctk.CTkFont(family=FONT_MAIN, size=13, weight="bold"), command=self._send)
        self.btn_send.grid(row=0, column=1, padx=(0, 10), pady=10)

    def sync_accounts(self, accs: list[dict]):
        opts = [f"{a.get('name') or a['phone_masked']} ({a['id'][:6]})" for a in accs] or ["暂无账号"]
        self.opt_acc.configure(values=opts)
        if self.opt_acc.get() not in opts:
            self.opt_acc.set(opts[0])

    def _selected_id(self) -> str:
        sel = self.opt_acc.get()
        for a in self.app.accounts:
            if f"{a.get('name') or a['phone_masked']} ({a['id'][:6]})" == sel:
                return a["id"]
        return self.app.accounts[0]["id"] if self.app.accounts else ""

    def _new_chat(self):
        if lid := self._selected_id():
            self.app.trigger_task("/api/conversation/new", {"login_id": lid}, "新建会话")
            self.app.chat_queue.put(("clear", "🆕 已开启新的灵犀对话上下文。\n\n"))

    def _send(self):
        lid = self._selected_id()
        if not lid:
            return messagebox.showwarning("提示", "请先在「账号管理」中添加并登录中国移动账号。")
        msg = self.ent.get().strip()
        if not msg:
            return
        self.ent.delete(0, "end")
        self.btn_send.configure(state="disabled", text="接收中...")
        self.app.chat_queue.put(("append", f"🧑 我：{msg}\n🤖 灵犀："))

        def _work():
            try:
                for evt in self.app.server.stream_chat(lid, msg):
                    t = evt.get("type")
                    if t == "delta":
                        self.app.chat_queue.put(("append", evt.get("text", "")))
                    elif t == "card":
                        self.app.chat_queue.put(("append", f"\n[卡片] {json.dumps(evt.get('content'), ensure_ascii=False)}\n"))
                    elif t == "error":
                        self.app.chat_queue.put(("append", f"\n❌ {evt.get('message')}\n"))
            except urllib.error.HTTPError as exc:
                self.app.chat_queue.put(("append", f"\n❌ HTTP {exc.code}\n"))
            except Exception as exc:
                self.app.chat_queue.put(("append", f"\n❌ {exc}\n"))
            finally:
                self.app.chat_queue.put(("append", "\n\n"))
                self.after(0, lambda: self.btn_send.configure(state="normal", text="发送"))

        threading.Thread(target=_work, daemon=True).start()


class TasksView(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(self, corner_radius=10)
        top.grid(row=0, column=0, sticky="ew", padx=5, pady=(0, 8))
        ctk.CTkLabel(top, text="⏰ 自动任务调度与实时进度", font=ctk.CTkFont(family=FONT_MAIN, size=16, weight="bold")).grid(row=0, column=0, padx=15, pady=12, sticky="w")
        ctk.CTkButton(top, text="🔄 刷新", width=80, command=self.on_show).grid(row=0, column=1, padx=6)
        ctk.CTkButton(top, text="📅 立即签到", width=96, command=lambda: app.trigger_task("/api/checkin/run", {"kind": "signin"}, "签到")).grid(row=0, column=2, padx=4)
        ctk.CTkButton(top, text="⭐ 星动日", width=90, command=lambda: app.trigger_task("/api/star-day/signin", {}, "星动日")).grid(row=0, column=3, padx=4)
        ctk.CTkButton(top, text="🎫 话费券", width=90, command=lambda: app.trigger_task("/api/monthly-coupon/run", {}, "每月话费券")).grid(row=0, column=4, padx=4)

        self.txt = ctk.CTkTextbox(self, font=ctk.CTkFont(family=FONT_MAIN, size=13), wrap="word")
        self.txt.grid(row=1, column=0, sticky="nsew", padx=5)

    def on_show(self):
        def _work():
            if not self.app.server.running:
                return
            try:
                c = self.app.server.api("/api/checkin/status")
                s = self.app.server.api("/api/star-day/status")
                m = self.app.server.api("/api/monthly-coupon/status")
                lx = self.app.server.api("/api/lingxi/tasks")
                lines = [
                    "=== 自动任务调度中心 ===\n",
                    f"1. 【签到有礼 & 秒杀】 每日 {c.get('settings', {}).get('signin_time', '08:00')}",
                    *[f"   • {a.get('name') or a.get('phone_masked')}: {a.get('signin_message', '—')} | 本月 {a.get('month_count', '—')} 天 | 秒杀 {a.get('flash_message', '—')}" for a in (c.get("accounts") or [])],
                    f"\n2. 【星动日】 签到 {s.get('settings', {}).get('signin_time', '00:01')} · 准备 {s.get('settings', {}).get('prepare_time', '09:30')} · 抢购 10:00",
                    *[f"   • {a.get('name') or a.get('phone_masked')}: 签到={a.get('signin_message', '—')} | 权益={a.get('claim_message', '—')}" for a in (s.get("accounts") or [])],
                    f"\n3. 【每月话费券（贵州）】 每日 {m.get('settings', {}).get('daily_time', '08:05')}",
                    *[f"   • {a.get('name') or a.get('phone_masked')}: {a.get('summary') or a.get('message') or '待检查'}" for a in (m.get("accounts") or [])],
                    f"\n4. 【灵犀定时发送】 共 {len(lx.get('tasks') or [])} 项",
                    *[f"   • [{t.get('id', '')[:8]}] {t.get('content', '')[:28]} | {t.get('run_at', '')} | {t.get('status', '')}" for t in (lx.get("tasks") or [])],
                    "\n5. 【周三充值日 & 网龄惊喜礼】\n   • 周三 07:55 准备 / 08:00 抢券，每日 00:01 连续打卡；网龄惊喜礼每日自动检查抽奖。",
                ]
                out = "\n".join(lines) + "\n"
                self.after(0, lambda: (self.txt.delete("1.0", "end"), self.txt.insert("end", out)))
            except Exception as exc:
                self.app.log(f"[任务] 刷新失败：{exc}")

        threading.Thread(target=_work, daemon=True).start()


class ModulesView(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure((0, 1), weight=1)
        ctk.CTkLabel(self, text="🧩 移动业务中心（点击卡片打开对应完整页面）", font=ctk.CTkFont(family=FONT_MAIN, size=16, weight="bold")).grid(
            row=0, column=0, columnspan=2, padx=10, pady=(4, 12), sticky="w"
        )
        for idx, (title, path, desc) in enumerate(MODULES):
            card = ctk.CTkFrame(self, corner_radius=10)
            card.grid(row=(idx // 2) + 1, column=idx % 2, sticky="nsew", padx=6, pady=6)
            card.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(card, text=title, font=ctk.CTkFont(family=FONT_MAIN, size=14, weight="bold")).grid(row=0, column=0, padx=14, pady=(10, 2), sticky="w")
            ctk.CTkLabel(card, text=desc, font=ctk.CTkFont(family=FONT_MAIN, size=12), text_color=("gray35", "gray70"), wraplength=320, justify="left").grid(row=1, column=0, padx=14, pady=(0, 10), sticky="w")
            ctk.CTkButton(card, text="打开 →", width=74, height=28, command=lambda p=path: app.open_web(p)).grid(row=0, column=1, rowspan=2, padx=12, pady=10)


class SettingsView(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        card = ctk.CTkFrame(self, corner_radius=10)
        card.grid(row=0, column=0, sticky="ew", padx=5, pady=5)
        card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(card, text="⚙️ 平台管理与本地数据", font=ctk.CTkFont(family=FONT_MAIN, size=16, weight="bold")).grid(row=0, column=0, columnspan=2, padx=16, pady=(16, 8), sticky="w")

        for i, (k, v) in enumerate([
            ("版本：", f"v{VERSION}"),
            ("服务地址：", app.server.base_url),
            ("加密数据库：", str(DATA_DIR / "accounts.sqlite3")),
            ("充值日目录：", str(ROOT / "recharge" / ".local")),
        ], start=1):
            ctk.CTkLabel(card, text=k, font=ctk.CTkFont(family=FONT_MAIN, size=13, weight="bold")).grid(row=i, column=0, padx=16, pady=6, sticky="w")
            ctk.CTkLabel(card, text=v, font=ctk.CTkFont(family=FONT_MONO, size=12)).grid(row=i, column=1, padx=8, pady=6, sticky="w")

        bar = ctk.CTkFrame(card, fg_color="transparent")
        bar.grid(row=5, column=0, columnspan=2, padx=16, pady=16, sticky="w")
        ctk.CTkButton(bar, text="📂 打开数据目录", command=lambda: os.startfile(DATA_DIR)).grid(row=0, column=0, padx=(0, 10))
        ctk.CTkButton(bar, text="🔧 平台管理（功能开关 / 局域网密码 / 更新）", command=lambda: app.open_web("/platforms")).grid(row=0, column=1)
