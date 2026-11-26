# -*- coding: utf-8 -*-
"""灵犀工作台 - 原生桌面端启动入口。"""
import ctypes
import os
import sys

if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")
if sys.stdin is None:
    sys.stdin = open(os.devnull, "r", encoding="utf-8")

if os.name == "nt":
    os.system("chcp 65001 >nul 2>&1")
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("pppyl.lingxi.workspace.desktop.v1")
    except Exception:
        pass

import customtkinter as ctk

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

from gui_app.window import LingxiWorkbenchGUI

if __name__ == "__main__":
    LingxiWorkbenchGUI().mainloop()
