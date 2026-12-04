# -*- coding: utf-8 -*-
"""内嵌灵犀工作台后台服务与 HTTP/SSE 客户端封装。"""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

from runtime_paths import DATA_DIR, VERSION


class ApiException(RuntimeError):
    def __init__(self, message: str, code: str | None = None, data: dict | None = None):
        super().__init__(message)
        self.code = str(code) if code else ""
        self.data = data or {}


class EmbeddedServerManager:
    def __init__(self, log_fn):
        self.log = log_fn
        self.port = 5500
        self.server = None
        self.app = None
        self.running = False
        self.external = False
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def probe_existing(self) -> bool:
        for p in (self.port, 5500):
            try:
                with self._opener.open(f"http://127.0.0.1:{p}/api/logins", timeout=1.2) as r:
                    if isinstance(json.loads(r.read().decode("utf-8", "replace")), dict):
                        self.port, self.running, self.external = p, True, True
                        return True
            except Exception:
                pass
        return False

    def start(self):
        if self.probe_existing():
            self.log(f"[服务] 复用本机已运行服务：{self.base_url}")
            return
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            from app import app as flask_app
            from network_access import create_http_server

            self.app = flask_app
            self.server = create_http_server(flask_app, fallback_if_occupied=True)
            self.port = self.server.effective_port
            threading.Thread(target=self.server.run, daemon=True, name="lingxi-http").start()

            for name in (
                "update_checker", "session_maintenance", "lingxi_scheduler",
                "checkin_scheduler", "monthly_coupon_scheduler", "star_day_scheduler",
                "net_age_surprise_scheduler", "platform_manager",
            ):
                if ext := flask_app.extensions.get(name):
                    ext.start()
            if recharge := flask_app.extensions.get("recharge_app"):
                recharge.extensions["scheduler"].start()

            self.running, self.external = True, False
            self.log(f"[服务] 灵犀工作台 v{VERSION} 已启动：{self.base_url}")
        except Exception as exc:
            self.log(f"[错误] 启动后台服务失败：{exc}")

    def stop(self):
        if not self.running or self.external or not self.app:
            return
        for name, method in (
            ("update_checker", "shutdown"), ("session_maintenance", "stop"),
            ("lingxi_scheduler", "shutdown"), ("checkin_scheduler", "shutdown"),
            ("monthly_coupon_scheduler", "shutdown"), ("star_day_scheduler", "shutdown"),
            ("net_age_surprise_scheduler", "shutdown"), ("platform_manager", "shutdown"),
        ):
            try:
                getattr(self.app.extensions[name], method)()
            except Exception:
                pass
        try:
            self.app.extensions["recharge_app"].extensions["scheduler"].stop()
            if self.server:
                self.server.close()
        except Exception:
            pass
        self.running = False

    def api(self, path: str, payload: dict | None = None, timeout: int = 25) -> dict:
        headers = {"Origin": self.base_url}
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(self.base_url + path, data=data, headers=headers, method="POST" if data else "GET")
        try:
            with self._opener.open(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            body = {}
            try:
                raw_err = exc.read().decode("utf-8", "replace")
                if raw_err:
                    body = json.loads(raw_err)
            except Exception:
                pass
            msg = body.get("error") if isinstance(body, dict) else None
            code = body.get("code") if isinstance(body, dict) else None
            raise ApiException(msg or f"HTTP {exc.code}", code=code, data=body if isinstance(body, dict) else {}) from exc
        except Exception as exc:
            raise RuntimeError(f"请求失败：{exc}") from exc

    def stream_chat(self, login_id: str, message: str):
        req = urllib.request.Request(
            self.base_url + "/api/chat",
            data=json.dumps({"login_id": login_id, "message": message}, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "Origin": self.base_url},
            method="POST",
        )
        with self._opener.open(req, timeout=90) as resp:
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if line.startswith("data:") and (body := line[5:].strip()):
                    yield json.loads(body)
