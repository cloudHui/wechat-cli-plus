# -*- coding: utf-8 -*-
"""灵犀工作台 CustomTkinter 主窗口框架。"""
from __future__ import annotations

import datetime
import os
import queue
import threading
import time
import webbrowser
import customtkinter as ctk

from runtime_paths import ROOT, VERSION
from gui_app.backend import EmbeddedServerManager
from gui_app.views_core import AccountsView, DashboardView, FONT_MAIN
from gui_app.views_extra import ChatView, ModulesView, SettingsView, TasksView

NAV_ITEMS = [
    ("dashboard", "📊 工作台总览"),
    ("accounts", "👤 账号管理"),
    ("chat", "💬 灵犀 AI 对话"),
    ("tasks", "⏰ 自动任务调度"),
    ("modules", "🧩 移动业务中心"),
    ("settings", "⚙️ 数据与设置"),
]


class LingxiWorkbenchGUI(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(f"灵犀工作台 v{VERSION} · 中国移动本地工具台")
        self.geometry("1080x720")
        self.minsize(960, 640)

        self.log_queue: queue.Queue[str] = queue.Queue()
        self.chat_queue: queue.Queue[tuple[str, str]] = queue.Queue()
        self.accounts: list[dict] = []
        self.server = EmbeddedServerManager(self.log)

        self._apply_icon()
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        self._build_sidebar()
        self.views = {
            "dashboard": DashboardView(self, self),
            "accounts": AccountsView(self, self),
            "chat": ChatView(self, self),
            "tasks": TasksView(self, self),
            "modules": ModulesView(self, self),
            "settings": SettingsView(self, self),
        }

        self.select_view("dashboard")
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        threading.Thread(target=self._boot, daemon=True).start()
        self.after(100, self._poll_queues)
        self.after(1000, self._tick)

    def _apply_icon(self):
        ico = str(ROOT / "desktop_assets" / "app.ico")
        if os.path.exists(ico):
            for delay in (0, 150):
                self.after(delay, lambda: self.iconbitmap(ico))

    def _build_sidebar(self):
        bar = ctk.CTkFrame(self, width=200, corner_radius=0)
        bar.grid(row=0, column=0, sticky="nsew")
        bar.grid_rowconfigure(7, weight=1)

        ctk.CTkLabel(bar, text="⚡ 灵犀工作台", font=ctk.CTkFont(family=FONT_MAIN, size=19, weight="bold")).grid(row=0, column=0, padx=20, pady=(20, 15))
        self.nav_btns = {}
        for idx, (vid, title) in enumerate(NAV_ITEMS, start=1):
            btn = ctk.CTkButton(
                bar, text=title, height=38, corner_radius=8, font=ctk.CTkFont(family=FONT_MAIN, size=14),
                fg_color="transparent", text_color=("gray10", "gray90"), hover_color=("gray75", "gray25"),
                anchor="w", command=lambda v=vid: self.select_view(v),
            )
            btn.grid(row=idx, column=0, padx=12, pady=4, sticky="ew")
            self.nav_btns[vid] = btn

        ctk.CTkButton(bar, text="🌐 浏览器打开完整页", height=34, corner_radius=8, font=ctk.CTkFont(family=FONT_MAIN, size=13, weight="bold"), command=lambda: self.open_web("/")).grid(
            row=8, column=0, padx=16, pady=(10, 6), sticky="ew"
        )
        ctk.CTkLabel(bar, text="主题模式:", font=ctk.CTkFont(family=FONT_MAIN, size=12)).grid(row=9, column=0, padx=20, pady=(6, 0), sticky="w")
        ctk.CTkOptionMenu(bar, values=["Dark", "Light", "System"], command=ctk.set_appearance_mode).grid(row=10, column=0, padx=20, pady=(4, 18), sticky="ew")

    def select_view(self, name: str):
        for vid, btn in self.nav_btns.items():
            btn.configure(fg_color=("gray75", "gray30") if vid == name else "transparent")
        for vid, frame in self.views.items():
            if vid == name:
                frame.grid(row=0, column=1, sticky="nsew", padx=15, pady=15)
                if hasattr(frame, "on_show"):
                    frame.on_show()
            else:
                frame.grid_forget()

    def log(self, msg: str):
        self.log_queue.put(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {msg}\n")

    def open_web(self, path: str = "/"):
        url = self.server.base_url + path
        webbrowser.open(url)
        self.log(f"已在浏览器打开：{url}")

    def _boot(self):
        self.server.start()
        self.after(200, self.refresh_all_data)

    def refresh_all_data(self):
        def _work():
            if not self.server.running:
                return
            try:
                lg = self.server.api("/api/logins")
                ck = self.server.api("/api/checkin/status")
                sd = self.server.api("/api/star-day/status")
                lx = self.server.api("/api/lingxi/tasks")
                self.after(0, lambda: self._apply_data(lg, ck, sd, lx))
            except Exception as exc:
                self.log(f"[刷新] 暂未就绪：{exc}")

        threading.Thread(target=_work, daemon=True).start()

    def _apply_data(self, lg, ck, sd, lx):
        self.accounts = lg.get("accounts") or []
        self.views["dashboard"].update_summary(lg, ck, sd, lx)
        self.views["accounts"].render_accounts(self.accounts)
        self.views["chat"].sync_accounts(self.accounts)

    def trigger_task(self, path: str, payload: dict, label: str, timeout: int = 25):
        self.log(f"[{label}] 正在执行...")

        def _work():
            try:
                res = self.server.api(path, payload, timeout=timeout)
                self.log(f"[{label}] {res.get('message', '完成')}")
                time.sleep(1.0)
                self.refresh_all_data()
            except Exception as exc:
                self.log(f"[{label}] 失败：{exc}")

        threading.Thread(target=_work, daemon=True).start()

    def _poll_queues(self):
        txt_logs = self.views["dashboard"].txt_logs
        while not self.log_queue.empty():
            txt_logs.insert("end", self.log_queue.get_nowait())
            txt_logs.see("end")
        txt_chat = self.views["chat"].txt
        while not self.chat_queue.empty():
            kind, text = self.chat_queue.get_nowait()
            if kind == "clear":
                txt_chat.delete("1.0", "end")
            txt_chat.insert("end", text)
            txt_chat.see("end")
        self.after(100, self._poll_queues)

    def _tick(self):
        self.views["accounts"].tick_cooldown()
        self.after(1000, self._tick)

    def _on_close(self):
        self.server.stop()
        self.destroy()
