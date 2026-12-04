# -*- coding: utf-8 -*-
"""核心视图：工作台总览 (DashboardView) 与 账号管理 (AccountsView)。"""
from __future__ import annotations

import threading
import time
import customtkinter as ctk
from tkinter import messagebox

from runtime_paths import VERSION

FONT_MAIN = "Microsoft YaHei UI"
FONT_MONO = "Consolas"


class DashboardView(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        card = ctk.CTkFrame(self, corner_radius=10)
        card.grid(row=0, column=0, sticky="ew", pady=(0, 10), padx=5)
        card.grid_columnconfigure((0, 1, 2), weight=1)
        self.lbl_srv = ctk.CTkLabel(card, text="🟢 服务状态: 启动中...", font=ctk.CTkFont(family=FONT_MAIN, size=13, weight="bold"))
        self.lbl_srv.grid(row=0, column=0, padx=15, pady=12, sticky="w")
        self.lbl_acc = ctk.CTkLabel(card, text="👤 共享账号池: 0 个", font=ctk.CTkFont(family=FONT_MAIN, size=13))
        self.lbl_acc.grid(row=0, column=1, padx=15, pady=12, sticky="w")
        ctk.CTkLabel(card, text="⏰ 9 大后台调度运行中", font=ctk.CTkFont(family=FONT_MAIN, size=13), text_color=("green", "lightgreen")).grid(
            row=0, column=2, padx=15, pady=12, sticky="e"
        )

        bar = ctk.CTkFrame(self, corner_radius=10)
        bar.grid(row=1, column=0, sticky="ew", pady=(0, 10), padx=5)
        actions = [
            ("🔄 刷新状态", app.refresh_all_data, None),
            ("📅 每日签到", lambda: app.trigger_task("/api/checkin/run", {"kind": "signin"}, "签到"), "#1f6aa5"),
            ("⭐ 星动日签到", lambda: app.trigger_task("/api/star-day/signin", {}, "星动日"), "#1f6aa5"),
            ("🎫 每月话费券", lambda: app.trigger_task("/api/monthly-coupon/run", {}, "每月话费券"), None),
            ("➕ 管理账号", lambda: app.select_view("accounts"), "#2b8a3e"),
        ]
        for idx, (text, cmd, color) in enumerate(actions):
            ctk.CTkButton(bar, text=text, height=34, font=ctk.CTkFont(family=FONT_MAIN, size=13), command=cmd, **({"fg_color": color} if color else {})).grid(
                row=0, column=idx, padx=8, pady=10
            )

        ctk.CTkLabel(
            self, text="💡 凭据由 Windows DPAPI 加密存于本机 .local/accounts.sqlite3，免抓包直接短信登录。",
            font=ctk.CTkFont(family=FONT_MAIN, size=12), text_color=("gray40", "gray70"), anchor="w"
        ).grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 6))

        tabs = ctk.CTkTabview(self, corner_radius=10)
        tabs.grid(row=3, column=0, sticky="nsew", padx=5)
        t_ov, t_log = tabs.add("📋 账号与任务概览"), tabs.add("🖥 实时运行日志")
        for t in (t_ov, t_log):
            t.grid_columnconfigure(0, weight=1)
            t.grid_rowconfigure(0, weight=1)
        self.txt_overview = ctk.CTkTextbox(t_ov, font=ctk.CTkFont(family=FONT_MAIN, size=13), wrap="word")
        self.txt_overview.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        self.txt_logs = ctk.CTkTextbox(t_log, font=ctk.CTkFont(family=FONT_MONO, size=12), wrap="word")
        self.txt_logs.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)

    def on_show(self):
        self.app.refresh_all_data()

    def update_summary(self, logins_data: dict, checkin_data: dict, star_data: dict, lingxi_data: dict):
        accs = logins_data.get("accounts") or []
        ok = sum(1 for a in accs if a.get("status") == "active")
        self.lbl_srv.configure(text=f"🟢 运行中 ({self.app.server.base_url})")
        self.lbl_acc.configure(text=f"👤 账号池: {len(accs)} 个 ({ok} 正常)")

        lines = [f"=== 灵犀工作台 v{VERSION} · 运行总览 ===", f"地址：{self.app.server.base_url}\n", f"【共享账号池】({len(accs)} 个)"]
        if not accs:
            lines.append("  暂未添加账号，请切到「👤 账号管理」短信登录。")
        for a in accs:
            st = "● 自动维护中" if a.get("status") == "active" else "○ 需重新验证"
            lines.append(f"  • {a['phone_masked']} {a.get('name') or ''}  |  {st}  |  {a.get('message') or '正常'}")

        lines.append(f"\n【每日签到】每日 {checkin_data.get('settings', {}).get('signin_time', '08:00')}")
        for row in checkin_data.get("accounts") or []:
            lines.append(f"  • {row.get('name') or row.get('phone_masked')}: {row.get('signin_message') or '待查'} | 秒杀: {row.get('flash_message') or '—'}")

        s_set = star_data.get("settings") or {}
        lines.append(f"\n【星动日】签到 {s_set.get('signin_time', '00:01')} · 准备 {s_set.get('prepare_time', '09:30')}")
        lines.append(f"【灵犀定时任务】已配置 {len(lingxi_data.get('tasks') or [])} 项")

        self.txt_overview.delete("1.0", "end")
        self.txt_overview.insert("end", "\n".join(lines) + "\n")


class AccountsView(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.sms_request_id = ""
        self.sms_cooldown_until = 0.0
        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=2)
        self.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(self, corner_radius=10)
        left.grid(row=0, column=0, sticky="nsew", padx=(5, 8), pady=5)
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(1, weight=1)

        head = ctk.CTkFrame(left, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        head.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(head, text="共享账号池", font=ctk.CTkFont(family=FONT_MAIN, size=16, weight="bold")).grid(row=0, column=0, sticky="w")

        self.acc_scroll = ctk.CTkScrollableFrame(left, corner_radius=8)
        self.acc_scroll.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))
        self.acc_scroll.grid_columnconfigure(0, weight=1)

        right = ctk.CTkFrame(self, corner_radius=10)
        right.grid(row=0, column=1, sticky="nsew", padx=(4, 5), pady=5)
        right.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(right, text="免抓包短信登录", font=ctk.CTkFont(family=FONT_MAIN, size=16, weight="bold")).grid(row=0, column=0, padx=16, pady=(16, 4), sticky="w")
        ctk.CTkLabel(right, text="自动初始化设备指纹与 xk，所有功能共享会话。", font=ctk.CTkFont(family=FONT_MAIN, size=12), text_color=("gray40", "gray70")).grid(row=1, column=0, padx=16, pady=(0, 10), sticky="w")

        self.ent_name = self._field(right, 2, "账号备注（可选）", "例如：主卡 / 副卡")
        self.ent_phone = self._field(right, 4, "中国移动手机号", "11 位中国移动手机号")

        ctk.CTkLabel(right, text="短信验证码", font=ctk.CTkFont(family=FONT_MAIN, size=13)).grid(row=6, column=0, padx=16, pady=(4, 2), sticky="w")
        row = ctk.CTkFrame(right, fg_color="transparent")
        row.grid(row=7, column=0, padx=16, pady=(0, 14), sticky="ew")
        row.grid_columnconfigure(0, weight=1)
        self.ent_code = ctk.CTkEntry(row, placeholder_text="6 位验证码", height=34)
        self.ent_code.grid(row=0, column=0, padx=(0, 8), sticky="ew")
        self.btn_sms = ctk.CTkButton(row, text="获取验证码", width=110, height=34, command=self._send_sms)
        self.btn_sms.grid(row=0, column=1)

        self.btn_login = ctk.CTkButton(right, text="✅ 登录并加入账号池", height=38, fg_color="#2b8a3e", hover_color="#237032", font=ctk.CTkFont(family=FONT_MAIN, size=14, weight="bold"), command=self._submit_login)
        self.btn_login.grid(row=8, column=0, padx=16, pady=(4, 10), sticky="ew")
        self.lbl_fb = ctk.CTkLabel(right, text="", font=ctk.CTkFont(family=FONT_MAIN, size=12), wraplength=300, justify="left")
        self.lbl_fb.grid(row=9, column=0, padx=16, pady=(2, 12), sticky="w")

        # 输入发生变动或获得焦点时立即抹去历史报错
        for ent in (self.ent_name, self.ent_phone, self.ent_code):
            ent.bind("<Key>", lambda e: self.lbl_fb.configure(text=""))
            ent.bind("<FocusIn>", lambda e: self.lbl_fb.configure(text=""))

    def _ui(self, fn):
        if hasattr(self.app, "ui_call"):
            self.app.ui_call(fn)
        else:
            self.after(0, fn)

    @staticmethod
    def _field(parent, row, label, placeholder):
        ctk.CTkLabel(parent, text=label, font=ctk.CTkFont(family=FONT_MAIN, size=13)).grid(row=row, column=0, padx=16, pady=(4, 2), sticky="w")
        ent = ctk.CTkEntry(parent, placeholder_text=placeholder, height=34)
        ent.grid(row=row + 1, column=0, padx=16, pady=(0, 10), sticky="ew")
        return ent

    def on_show(self):
        self.app.refresh_all_data()

    def render_accounts(self, accs: list[dict]):
        for child in self.acc_scroll.winfo_children():
            child.destroy()
        if not accs:
            ctk.CTkLabel(self.acc_scroll, text="暂无账号，请在右侧输入手机号获取验证码登录。", font=ctk.CTkFont(family=FONT_MAIN, size=13), text_color=("gray40", "gray70")).grid(row=0, column=0, pady=20)
            return
        for idx, acc in enumerate(accs):
            card = ctk.CTkFrame(self.acc_scroll, corner_radius=8)
            card.grid(row=idx, column=0, sticky="ew", padx=4, pady=5)
            card.grid_columnconfigure(0, weight=1)
            badge = "🟢 已登录" if acc.get("status") == "active" else "🟠 需验证"
            ctk.CTkLabel(card, text=f"{badge}  {acc['phone_masked']} {acc.get('name') or ''}".strip(), font=ctk.CTkFont(family=FONT_MAIN, size=14, weight="bold")).grid(row=0, column=0, padx=12, pady=(8, 2), sticky="w")
            ctk.CTkLabel(card, text=acc.get("message") or "后台自动维护", font=ctk.CTkFont(family=FONT_MAIN, size=12), text_color=("gray35", "gray70")).grid(row=1, column=0, padx=12, pady=(0, 8), sticky="w")
            btns = ctk.CTkFrame(card, fg_color="transparent")
            btns.grid(row=0, column=1, rowspan=2, padx=10, pady=8)
            ctk.CTkButton(btns, text="校验重连", width=74, height=28, command=lambda a=acc: self._check(a)).grid(row=0, column=0, padx=3)
            ctk.CTkButton(btns, text="退出", width=58, height=28, fg_color="#c92a2a", hover_color="#a61e1e", command=lambda a=acc: self._logout(a)).grid(row=0, column=1, padx=3)

    def tick_cooldown(self):
        rem = int(self.sms_cooldown_until - time.time())
        if rem > 0:
            self.btn_sms.configure(state="disabled", text=f"{rem}s 后重发")
        elif self.btn_sms.cget("text") != "获取验证码":
            self.btn_sms.configure(state="normal", text="获取验证码")

    def _feedback(self, text: str, color=None):
        self.lbl_fb.configure(text=text, text_color=color or ("gray30", "gray80"))

    def _send_sms(self):
        phone = self.ent_phone.get().strip()
        if len(phone) != 11 or not phone.isdigit() or not phone.startswith("1"):
            return self._feedback("❌ 请输入正确的 11 位手机号。", "#ff6b6b")
        self.btn_sms.configure(state="disabled", text="发送中...")
        self._feedback("正在请求验证码...")

        def _work():
            try:
                res = self.app.server.api("/api/logins/sms", {"phone": phone})
                if res.get("reused"):
                    self._ui(lambda: (
                        self._feedback("✔ 该号码已登录且有效，已直接复用。", "lightgreen"),
                        self.app.refresh_all_data()
                    ))
                    return
                self.sms_request_id = res.get("sms_request_id") or ""
                self.sms_cooldown_until = time.time() + int(res.get("retry_after") or 60)
                msg = f"✔ 验证码已发至 {res.get('phone_masked', phone)}"
                self.app.log(f"[短信] {msg}")
                self._ui(lambda: self._feedback(msg, "lightgreen"))
            except Exception as exc:
                self.app.log(f"[短信] 失败：{exc}")
                self._ui(lambda e=str(exc): self._feedback(f"❌ {e}", "#ff6b6b"))
            finally:
                self._ui(self.tick_cooldown)

        threading.Thread(target=_work, daemon=True).start()

    def _clear_inputs(self):
        """登录成功后清空右侧表单输入与倒计时状态"""
        self.ent_phone.delete(0, "end")
        self.ent_code.delete(0, "end")
        self.ent_name.delete(0, "end")
        self.sms_request_id = ""
        self.sms_cooldown_until = 0.0
        self.btn_sms.configure(state="normal", text="获取验证码")

    def _submit_login(self):
        phone, code, name = self.ent_phone.get().strip(), self.ent_code.get().strip(), self.ent_name.get().strip()
        if len(phone) != 11 or len(code) != 6:
            return self._feedback("❌ 请填写 11 位手机号与 6 位验证码。", "#ff6b6b")
        self.btn_login.configure(state="disabled", text="登录中...")

        def _work():
            try:
                payload = {"phone": phone, "code": code, "name": name}
                if self.sms_request_id:
                    payload["sms_request_id"] = self.sms_request_id
                res = self.app.server.api("/api/logins/login", payload, timeout=35)
                msg = res.get("message") or "登录成功！"
                self.app.log(f"[账号] {phone[:3]}****{phone[-4:]} {msg}")
                self._ui(lambda: (
                    self._feedback(f"✔ {msg}（已安全存入本地账号池）", "lightgreen"),
                    self._clear_inputs(),
                    self.app.refresh_all_data()
                ))
            except Exception as exc:
                err = str(exc)
                err_code = getattr(exc, "code", "")
                err_data = getattr(exc, "data", {})
                self.app.log(f"[账号] 登录失败：{err}")
                if err_code == "214100" or "滑块" in err or "214100" in err:
                    try:
                        challenge = err_data.get("slider_challenge") or {}
                        t_res = self.app.server.api("/api/logins/slider-ticket", {
                            "phone": phone, "code": code, "name": name,
                            "sms_request_id": self.sms_request_id,
                            "challenge": challenge
                        })
                        ticket = t_res.get("ticket")
                        if ticket:
                            self._ui(lambda: self._feedback("⏳ 已弹出专属验证滑块，请在网页拖动滑块完成验证…", "#38bdf8"))
                            self._ui(lambda t=ticket: self.app.open_web(f"/slider-verify?ticket={t}"))
                            self._start_slider_polling(ticket)
                            return
                    except Exception as e:
                        self.app.log(f"[滑块] 创建验证会话失败：{e}")
                self._ui(lambda e=err: self._feedback(f"❌ {e}", "#ff6b6b"))
            finally:
                self._ui(lambda: self.btn_login.configure(state="normal", text="✅ 登录并加入账号池"))

        threading.Thread(target=_work, daemon=True).start()

    def _start_slider_polling(self, ticket: str, count: int = 75):
        if count <= 0:
            return

        def _poll():
            try:
                res = self.app.server.api(f"/api/logins/slider-ticket/{ticket}")
                st = res.get("status")
                if st == "success":
                    self._ui(lambda: (
                        self._feedback("✔ 登录成功！（已安全存入本地账号池）", "lightgreen"),
                        self._clear_inputs(),
                        self.app.refresh_all_data()
                    ))
                    return
                elif st == "failed":
                    self._ui(lambda: self._feedback(f"❌ {res.get('error', '滑块验证未通过')}", "#ff6b6b"))
                    return
            except Exception:
                pass
            self._ui(lambda: self.after(800, lambda: self._start_slider_polling(ticket, count - 1)))

        threading.Thread(target=_poll, daemon=True).start()

    def _check(self, acc: dict):
        self.app.trigger_task("/api/logins/check", {"id": acc["id"]}, f"校验 {acc['phone_masked']}", timeout=35)

    def _logout(self, acc: dict):
        if messagebox.askyesno("确认退出", f"确定退出账号 {acc['phone_masked']} 吗？"):
            self.app.trigger_task("/api/logins/logout", {"id": acc["id"]}, f"退出 {acc['phone_masked']}")
