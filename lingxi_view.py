# -*- coding: utf-8 -*-
"""
自动工具 (移动灵犀工作台) 嵌入式面板模块。
封装服务管理、多标签视图与状态同步。
"""
from __future__ import annotations

import os
import sys
import time
import queue
import datetime
import threading
import webbrowser
from pathlib import Path
import customtkinter as ctk

# 动态确保 lingxi 目录在 sys.path 首位
LINGXI_DIR = Path(__file__).resolve().parent / "lingxi"
if str(LINGXI_DIR) not in sys.path:
    sys.path.insert(0, str(LINGXI_DIR))

from runtime_paths import ROOT, VERSION
from gui_app.backend import EmbeddedServerManager
from gui_app.views_core import AccountsView, DashboardView, FONT_MAIN
from gui_app.views_extra import ChatView, ModulesView, SettingsView, TasksView

SUB_NAV_ITEMS = [
    ("dashboard", "📊 任务总览"),
    ("accounts", "👤 账号管理"),
    ("chat", "💬 灵犀对话"),
    ("tasks", "⏰ 自动调度"),
    ("modules", "🧩 业务中心"),
    ("settings", "⚙️ 数据设置"),
]


class AutoToolsFrame(ctk.CTkFrame):
    def __init__(self, master, app_root):
        super().__init__(master, fg_color="transparent")
        self.app_root = app_root
        self.log_queue: queue.Queue[str] = queue.Queue()
        self.chat_queue: queue.Queue[tuple[str, str]] = queue.Queue()
        self.accounts: list[dict] = []
        self.data_queue: queue.Queue = queue.Queue()
        self.ui_queue: queue.Queue = queue.Queue()
        self.server = EmbeddedServerManager(self.log)

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._build_top_bar()
        self._build_sub_views()

        # 启动后台服务与轮询
        threading.Thread(target=self._boot, daemon=True, name="autotool-boot").start()
        self.after(100, self._poll_queues)
        self.after(800, self.refresh_all_data)
        self.after(1000, self._tick)

    def _build_top_bar(self):
        self.top_bar = ctk.CTkFrame(self, height=44, corner_radius=8)
        self.top_bar.grid(row=0, column=0, sticky="ew", padx=10, pady=(0, 10))
        self.top_bar.grid_columnconfigure(0, weight=1)

        # 顶部标签页切换条
        self.sub_nav_segmented = ctk.CTkSegmentedButton(
            self.top_bar,
            values=[title for _, title in SUB_NAV_ITEMS],
            command=self._on_sub_nav_changed,
            font=ctk.CTkFont(family=FONT_MAIN, size=13, weight="bold"),
            height=32,
        )
        self.sub_nav_segmented.set("📊 任务总览")
        self.sub_nav_segmented.grid(row=0, column=0, sticky="w", padx=10, pady=6)

        # 右侧快捷按钮：仅保留刷新
        btn_box = ctk.CTkFrame(self.top_bar, fg_color="transparent")
        btn_box.grid(row=0, column=1, sticky="e", padx=10, pady=6)

        self.btn_refresh = ctk.CTkButton(
            btn_box,
            text="🔄 刷新",
            width=70,
            height=30,
            corner_radius=6,
            font=ctk.CTkFont(family=FONT_MAIN, size=12),
            command=self.refresh_all_data,
        )
        self.btn_refresh.pack(side="left", padx=4)

    def _build_sub_views(self):
        self.view_container = ctk.CTkFrame(self, fg_color="transparent")
        self.view_container.grid(row=1, column=0, sticky="nsew", padx=10, pady=0)
        self.view_container.grid_rowconfigure(0, weight=1)
        self.view_container.grid_columnconfigure(0, weight=1)

        self.views = {
            "dashboard": DashboardView(self.view_container, self),
            "accounts": AccountsView(self.view_container, self),
            "chat": ChatView(self.view_container, self),
            "tasks": TasksView(self.view_container, self),
            "modules": ModulesView(self.view_container, self),
            "settings": SettingsView(self.view_container, self),
        }

        # 默认显示 dashboard
        self.select_sub_view("dashboard")

    def _on_sub_nav_changed(self, selected_title: str):
        for vid, title in SUB_NAV_ITEMS:
            if title == selected_title:
                self.select_sub_view(vid)
                break

    def select_sub_view(self, name: str):
        for vid, title in SUB_NAV_ITEMS:
            if vid == name:
                self.sub_nav_segmented.set(title)
                break
        for vid, frame in self.views.items():
            if vid == name:
                frame.grid(row=0, column=0, sticky="nsew")
                if hasattr(frame, "on_show"):
                    frame.on_show()
            else:
                frame.grid_forget()

    def select_view(self, name: str):
        self.select_sub_view(name)

    def ui_call(self, fn):
        """线程安全投递 UI 主线程任务"""
        self.ui_queue.put(fn)

    def log(self, msg: str):
        self.log_queue.put(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {msg}\n")

    def open_web(self, path: str = "/"):
        url = self.server.base_url + path
        webbrowser.open(url)
        self.log(f"已在浏览器打开：{url}")

    def _boot(self):
        self.server.start()

    def refresh_all_data(self):
        def _work():
            for _ in range(15):
                if self.server.running:
                    break
                time.sleep(0.4)
            if not self.server.running:
                return
            try:
                lg = self.server.api("/api/logins")
                ck = self.server.api("/api/checkin/status")
                sd = self.server.api("/api/star-day/status")
                lx = self.server.api("/api/lingxi/tasks")
                self.data_queue.put((lg, ck, sd, lx))
            except Exception as exc:
                self.log(f"[刷新] 暂未就绪：{exc}")

        threading.Thread(target=_work, daemon=True, name="autotool-refresh").start()

    def _apply_data(self, lg, ck, sd, lx):
        self.accounts = lg.get("accounts") or []
        if "dashboard" in self.views:
            self.views["dashboard"].update_summary(lg, ck, sd, lx)
        if "accounts" in self.views:
            self.views["accounts"].render_accounts(self.accounts)
        if "chat" in self.views:
            self.views["chat"].sync_accounts(self.accounts)

    def active_login_ids(self) -> list[str]:
        """获取当前所有有效账号 ID，若内存为空则实时拉取一次"""
        accs = self.accounts
        if not accs and self.server.running:
            try:
                accs = self.server.api("/api/logins").get("accounts") or []
                self.accounts = accs
            except Exception:
                accs = []
        return [a["id"] for a in accs if a.get("id") and a.get("status") == "active"]

    def trigger_task(self, path: str, payload: dict, label: str, timeout: int = 25, all_accounts: bool = False):
        self.log(f"[{label}] 正在执行...")

        def _work():
            try:
                body = dict(payload or {})
                if all_accounts:
                    ids = self.active_login_ids()
                    if not ids:
                        self.log(f"[{label}] 跳过：共享账号池中暂无有效账号，请先在「账号管理」登录。")
                        return
                    body["login_ids"] = ids
                res = self.server.api(path, body, timeout=timeout)
                self.log(f"[{label}] {res.get('message', '完成')}")
                time.sleep(1.0)
                self.refresh_all_data()
            except Exception as exc:
                self.log(f"[{label}] 失败：{exc}")

        threading.Thread(target=_work, daemon=True, name="autotool-task").start()

    def _poll_queues(self):
        while not self.ui_queue.empty():
            try:
                fn = self.ui_queue.get_nowait()
                fn()
            except Exception:
                pass
        while not self.data_queue.empty():
            self._apply_data(*self.data_queue.get_nowait())
        if "dashboard" in self.views and hasattr(self.views["dashboard"], "txt_logs"):
            txt_logs = self.views["dashboard"].txt_logs
            while not self.log_queue.empty():
                txt_logs.insert("end", self.log_queue.get_nowait())
                try:
                    txt_logs.see("end")
                except Exception:
                    pass

        if "chat" in self.views and hasattr(self.views["chat"], "txt"):
            txt_chat = self.views["chat"].txt
            while not self.chat_queue.empty():
                kind, text = self.chat_queue.get_nowait()
                if kind == "clear":
                    txt_chat.delete("1.0", "end")
                txt_chat.insert("end", text)
                try:
                    txt_chat.see("end")
                except Exception:
                    pass

        self.after(100, self._poll_queues)

    def _tick(self):
        if "accounts" in self.views and hasattr(self.views["accounts"], "tick_cooldown"):
            self.views["accounts"].tick_cooldown()
        self.after(1000, self._tick)

    def on_close(self):
        try:
            self.server.stop()
        except Exception:
            pass
